"""Cabinet temperature and humidity sensor (SHT4x / SHT3x on the Pi's I2C bus).

Standard library only. The I2C bus is opened as /dev/i2c-N with the I2C_SLAVE ioctl, so no extra
Python package is needed. Everything that can be tested without hardware (checksum, conversion,
dew point, the alert judge) lives here; the monitor only calls these functions.
"""
import fcntl
import math
import os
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
