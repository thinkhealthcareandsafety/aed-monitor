"""Cabinet temperature and humidity sensor (SHT4x / SHT3x on the Pi's I2C bus).

Standard library only. The I2C bus is opened as /dev/i2c-N with the I2C_SLAVE ioctl, so no extra
Python package is needed. Everything that can be tested without hardware (checksum, conversion,
dew point, the alert judge) lives here; the monitor only calls these functions.
"""
import fcntl
import math
import os
import select
import struct
import subprocess
import time

I2C_SLAVE = 0x0703


class ClimateError(Exception):
    """A reading could not be taken or was not trustworthy."""


def crc8(data):
    """Sensirion CRC-8 (polynomial 0x31, start value 0xFF) over a byte string."""
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x31) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def _words(raw):
    """Check and split the 6 bytes both chips answer with: T(2) CRC H(2) CRC."""
    if len(raw) != 6:
        raise ClimateError("sensor answered %d bytes instead of 6" % len(raw))
    if crc8(raw[0:2]) != raw[2] or crc8(raw[3:5]) != raw[5]:
        raise ClimateError("checksum mismatch (loose wire or noise)")
    return (raw[0] << 8) | raw[1], (raw[3] << 8) | raw[4]


def decode_sht4x(raw):
    """SHT4x: T = -45 + 175 * raw / 65535, RH = -6 + 125 * raw / 65535 (clamped to 0..100)."""
    t_raw, h_raw = _words(raw)
    return -45.0 + 175.0 * t_raw / 65535.0, min(100.0, max(0.0, -6.0 + 125.0 * h_raw / 65535.0))


def decode_sht3x(raw):
    """SHT3x: T = -45 + 175 * raw / 65535, RH = 100 * raw / 65535."""
    t_raw, h_raw = _words(raw)
    return -45.0 + 175.0 * t_raw / 65535.0, 100.0 * h_raw / 65535.0


# sensor name -> (measure command bytes, wait seconds, decoder)
SENSORS = {
    "sht4x": (bytes([0xFD]), 0.012, decode_sht4x),            # high precision, no heater
    "sht3x": (bytes([0x24, 0x00]), 0.020, decode_sht3x),      # single shot, high repeatability
}


KINDS = tuple(SENSORS) + ("dht22",)        # every sensor type the settings accept


def plausible(t, h):
    """The chips answer exactly 125 C and 100 % (or similar) when nothing is connected."""
    if not (math.isfinite(t) and math.isfinite(h)):
        return False
    if t >= 124.9 or t <= -39.9:
        return False
    return True


def dew_point(t, h):
    """Dew point in C (Magnus formula), None when the humidity is 0."""
    if h is None or h <= 0:
        return None
    a, b = 17.62, 243.12
    g = math.log(h / 100.0) + a * t / (b + t)
    return b * g / (a - g)


class I2CSensor:
    """One SHT4x or SHT3x on /dev/i2c-<bus>. read() returns (temperature C, humidity %)."""

    def __init__(self, kind="sht4x", bus=1, address=0x44, t_offset=0.0, h_offset=0.0):
        if kind not in SENSORS:
            raise ClimateError("unknown sensor type %r" % kind)
        self.kind, self.bus, self.address = kind, int(bus), int(address)
        self.t_offset, self.h_offset = float(t_offset), float(h_offset)

    def read(self):
        cmd, wait, decode = SENSORS[self.kind]
        path = "/dev/i2c-%d" % self.bus
        try:
            fd = os.open(path, os.O_RDWR)
        except OSError as e:
            raise ClimateError("cannot open %s (%s). Is I2C switched on?" % (path, e.strerror or e))
        try:
            fcntl.ioctl(fd, I2C_SLAVE, self.address)
            os.write(fd, cmd)
            time.sleep(wait)
            raw = os.read(fd, 6)
        except OSError as e:
            raise ClimateError("no answer from the sensor at address 0x%02X (%s)" % (self.address, e.strerror or e))
        finally:
            os.close(fd)
        t, h = decode(raw)
        if not plausible(t, h):
            raise ClimateError("the sensor answered %.1f C / %.0f %%, which means a wiring or address fault" % (t, h))
        return round(t + self.t_offset, 2), round(min(100.0, max(0.0, h + self.h_offset)), 2)


class Minute:
    """Collects the readings of one minute into average, lowest and highest."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.n, self.ts, self.th, self.t_min, self.t_max, self.h_min, self.h_max = 0, 0.0, 0.0, 1e9, -1e9, 1e9, -1e9

    def add(self, t, h):
        self.n += 1
        self.ts += t
        self.th += h
        self.t_min, self.t_max = min(self.t_min, t), max(self.t_max, t)
        self.h_min, self.h_max = min(self.h_min, h), max(self.h_max, h)

    def result(self):
        if not self.n:
            return None
        return (round(self.ts / self.n, 2), round(self.t_min, 2), round(self.t_max, 2),
                round(self.th / self.n, 2), round(self.h_min, 2), round(self.h_max, 2))


class Judge:
    """Decides when a reading is a problem: out of range for long enough, with a margin to clear.

    check(now, t, h) returns a dict {key: (level, title, detail) or None} for the notices
    'climatetemp', 'climatehum' and 'climatedew'. A problem is only reported after it has lasted
    delay_s seconds (so a short spike does not alarm) and is cleared once the value is back
    inside the limit by a margin (so it does not flap)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.since = {}         # key -> (level, first time seen at that level)
        self.active = {}        # key -> level currently reported

    def _eval(self, key, now, level, delay_s):
        if level is None:
            self.since.pop(key, None)
            return None
        seen = self.since.get(key)
        if not seen or seen[0] != level:
            seen = self.since[key] = (level, now)
        return level if now - seen[1] >= delay_s else None

    def check(self, now, t, h):
        c = self.cfg
        delay = max(0, float(c.get("alert_delay_minutes", 10))) * 60
        hyst_t, hyst_h = 1.0, 2.0
        out = {}
        # temperature
        tl = None
        prev = self.active.get("climatetemp")
        hi_c, hi_w, lo_c, lo_w = c["temp_high_crit"], c["temp_high_warn"], c["temp_low_crit"], c["temp_low_warn"]
        if prev:       # already reported: stay at that level until back inside by the margin
            hi_c, hi_w, lo_c, lo_w = hi_c - hyst_t, hi_w - hyst_t, lo_c + hyst_t, lo_w + hyst_t
        if t >= c["temp_high_crit"] or t <= c["temp_low_crit"]:
            tl = "critical"
        elif t >= c["temp_high_warn"] or t <= c["temp_low_warn"]:
            tl = "warning"
        elif prev and (t >= hi_w or t <= lo_w):
            tl = prev
        lvl = self._eval("climatetemp", now, tl, delay)
        if lvl:
            hot = t >= c["temp_high_warn"] - (hyst_t if prev else 0)
            out["climatetemp"] = (lvl, "Cabinet too hot" if hot else "Cabinet too cold",
                                  ("%.1f C inside the cabinet. The AED works between %g and %g C. Move it out of the "
                                   "sun or heat, or check the cooling." if hot else
                                   "%.1f C inside the cabinet. The AED works between %g and %g C. Check the heating "
                                   "or move the AED somewhere warmer.") % (t, c["temp_low_crit"], c["temp_high_crit"]))
        else:
            out["climatetemp"] = None
        # humidity
        hl = None
        prevh = self.active.get("climatehum")
        hw, hc = c["hum_high_warn"], c["hum_high_crit"]
        if prevh:
            hw, hc = hw - hyst_h, hc - hyst_h
        if h >= c["hum_high_crit"]:
            hl = "critical"
        elif h >= c["hum_high_warn"]:
            hl = "warning"
        elif prevh and h >= hw:
            hl = prevh
        lvl = self._eval("climatehum", now, hl, delay)
        out["climatehum"] = (lvl, "Cabinet too damp",
                             "%.0f %% humidity inside the cabinet. The AED allows up to %g %% without condensation. "
                             "Check for leaks, add silica gel, or a small heater." % (h, c["hum_high_crit"])) if lvl else None
        # condensation risk: the air is close to the dew point
        dp = dew_point(t, h)
        dl = "warning" if dp is not None and t - dp <= 2.0 else None
        if self.active.get("climatedew") and dp is not None and t - dp <= 3.0:
            dl = "warning"
        lvl = self._eval("climatedew", now, dl, delay)
        out["climatedew"] = (lvl, "Condensation risk",
                             "The air is only %.1f C above its dew point, so water can form on the AED." % (t - dp)) if lvl else None
        for k, v in out.items():
            if v:
                self.active[k] = v[0]
            else:
                self.active.pop(k, None)
        return out


# --------------------------------------------------------------------------
# DHT22 / AM2302: one data wire, timing based. Read through the kernel's GPIO character device
# (uAPI v2, standard library only): the kernel stamps every edge, so Python's own timing jitter
# does not matter. The edge listener is armed first, then pinctrl pulls the line low for a few ms and lets go.
# --------------------------------------------------------------------------
GPIO_V2_GET_LINE_IOCTL = 0xC250B407        # _IOWR(0xB4, 0x07, struct gpio_v2_line_request)  (592 bytes)
GPIO_V2_LINE_SET_CONFIG_IOCTL = 0xC110B40D  # _IOWR(0xB4, 0x0D, struct gpio_v2_line_config)   (272 bytes)
FLAG_INPUT, FLAG_OUTPUT = 1 << 2, 1 << 3
FLAG_EDGE_RISING, FLAG_EDGE_FALLING, FLAG_BIAS_PULL_UP = 1 << 4, 1 << 5, 1 << 8
EVENT_RISING, EVENT_FALLING = 1, 2
REQUEST_FMT = "<64I32sQI5I240sII5Ii"       # offsets, consumer, config(flags, num_attrs, pad, attrs), lines, buffer, pad, fd
CONFIG_FMT = "<QI5I240s"
EVENT_FMT = "<QIIII6I"
EVENT_SIZE = struct.calcsize(EVENT_FMT)    # 48


def decode_dht22(data):
    """The 5 bytes a DHT22 sends: humidity (2, tenths of a %), temperature (2, tenths of a C, top bit = minus), checksum."""
    if len(data) != 5:
        raise ClimateError("DHT22 sent %d bytes instead of 5" % len(data))
    if (data[0] + data[1] + data[2] + data[3]) & 0xFF != data[4]:
        raise ClimateError("checksum mismatch (noise or a loose wire)")
    h = ((data[0] << 8) | data[1]) / 10.0
    t = (((data[2] & 0x7F) << 8) | data[3]) / 10.0
    return (-t if data[2] & 0x80 else t), h


def bits_from_events(events):
    """events: (timestamp_ns, rising) pairs. A 0 bit is a high pulse of about 27 us, a 1 bit about 70 us.
    The sensor also sends one high pulse of about 80 us before the data, and our release can add a short one,
    so only the LAST 40 high pulses count; this also works when the first edges were missed."""
    ev = sorted(events)
    widths = []
    for (t0, r0), (t1, r1) in zip(ev, ev[1:]):
        if r0 and not r1:
            widths.append((t1 - t0) / 1000.0)          # microseconds
    if len(widths) < 40:
        raise ClimateError("DHT22 answered with only %d bits (check the wiring and the pin)" % len(widths))
    bits = widths[-40:]
    if any(w < 10 or w > 120 for w in bits):
        raise ClimateError("DHT22 signal is distorted (noise or a long cable)")
    value = 0
    for w in bits:
        value = (value << 1) | (1 if w > 50 else 0)
    return value.to_bytes(5, "big")


def _decode_intervals(times, lo=50.0, hi=150.0, split=98.5):
    """Bit period (a falling edge to the next falling edge, or a rising edge to the next): about 77 us for a 0
    and 120 us for a 1. Only the last 40 count. Works even when the opposite kind of edge was lost."""
    gaps = [(b - a) / 1000.0 for a, b in zip(times, times[1:])]
    if len(gaps) < 40:
        raise ClimateError("too few edges (%d)" % len(gaps))
    bits = gaps[-40:]
    if any(g < lo or g > hi for g in bits):
        raise ClimateError("DHT22 timing is distorted")
    value = 0
    for g in bits:
        value = (value << 1) | (1 if g > split else 0)
    return value.to_bytes(5, "big")


def frames_from_events(events):
    """Up to three readings of the same signal, best first: from the high pulses, from the falling edges and from the
    rising edges. A DHT22 pulse of 27 us is sometimes merged by the Pi's interrupt, so one decoder alone fails now and then."""
    ev = sorted(events)
    frames, error = [], None
    for how in (lambda: bits_from_events(ev),
                lambda: _decode_intervals([t for t, r in ev if not r]),
                lambda: _decode_intervals([t for t, r in ev if r])):
        try:
            frames.append(how())
        except ClimateError as e:
            error = error or e
    if not frames:
        raise error or ClimateError("no signal from the DHT22 (check the wiring and the pin)")
    return frames


def decode_events(events):
    """(temperature, humidity) from the recorded edges: the first of the three decodings whose checksum is right."""
    error = None
    for frame in frames_from_events(events):
        try:
            return decode_dht22(frame)
        except ClimateError as e:
            error = error or e
    raise error


def parse_events(buf):
    out = []
    for off in range(0, len(buf) - EVENT_SIZE + 1, EVENT_SIZE):
        ts, eid = struct.unpack_from("<QI", buf, off)
        if eid in (EVENT_RISING, EVENT_FALLING):
            out.append((ts, eid == EVENT_RISING))
    return out


def capture_events(fd, first_wait=0.15, quiet=0.02):
    """Read edge events from a GPIO line fd until the line has been quiet for a while."""
    buf, wait = b"", first_wait
    while True:
        r, _, _ = select.select([fd], [], [], wait)
        if not r:
            return parse_events(buf)
        buf += os.read(fd, EVENT_SIZE * 64)
        wait = quiet


class DHT22Sensor:
    """A DHT22 / AM2302 on one GPIO pin (default GPIO22, physical pin 15). read() returns (temperature C, humidity %)."""

    def __init__(self, gpio=22, chip=0, t_offset=0.0, h_offset=0.0, tries=4):
        self.gpio, self.chip, self.tries = int(gpio), int(chip), int(tries)
        self.t_offset, self.h_offset = float(t_offset), float(h_offset)

    def start_cmd(self):
        """Shell line that gives the DHT22 its start signal: pull the data pin low for a few ms, then let it go.
        Uses 'pinctrl' (part of Raspberry Pi OS, the monitor uses it for the door sensor and call button too)."""
        return "pinctrl set %d op dl && sleep 0.002 && pinctrl set %d ip pu" % (self.gpio, self.gpio)

    def _once(self):
        """Arm the edge listener FIRST, then send the start signal, so no edge of the answer is missed
        (the first version released the pin and only then asked the kernel to listen: it lost the first bits)."""
        path = "/dev/gpiochip%d" % self.chip
        try:
            cfd = os.open(path, os.O_RDWR)
        except OSError as e:
            raise ClimateError("cannot open %s (%s). Is the monitor allowed to use GPIO?" % (path, e.strerror or e))
        lfd = -1
        try:
            flags = FLAG_INPUT | FLAG_EDGE_RISING | FLAG_EDGE_FALLING | FLAG_BIAS_PULL_UP
            req = bytearray(struct.pack(REQUEST_FMT, self.gpio, *([0] * 63), b"aedmon-dht22".ljust(32, b"\0"),
                                        flags, 0, 0, 0, 0, 0, 0, bytes(240), 1, 128, 0, 0, 0, 0, 0, 0))
            fcntl.ioctl(cfd, GPIO_V2_GET_LINE_IOCTL, req, True)       # listening for edges from now on
            lfd = struct.unpack_from("<i", req, len(req) - 4)[0]
            try:
                subprocess.run(["sh", "-c", self.start_cmd()], capture_output=True, timeout=3)
            except (OSError, subprocess.SubprocessError) as e:
                raise ClimateError("cannot run 'pinctrl' (%s)" % e)
            return capture_events(lfd)
        except OSError as e:
            raise ClimateError("cannot use GPIO%d (%s). Is another program using that pin?" % (self.gpio, e.strerror or e))
        finally:
            if lfd >= 0:
                os.close(lfd)
            os.close(cfd)

    def read(self):
        last = None
        for attempt in range(max(1, self.tries)):
            if attempt:
                time.sleep(2.2)                 # a DHT22 needs 2 s between readings
            try:
                t, h = decode_events(self._once())
            except ClimateError as e:
                last = e
                continue
            if not plausible(t, h) or t > 80 or h > 100:
                last = ClimateError("the DHT22 answered %.1f C / %.0f %%, which is not believable" % (t, h))
                continue
            return round(t + self.t_offset, 2), round(min(100.0, max(0.0, h + self.h_offset)), 2)
        raise last
