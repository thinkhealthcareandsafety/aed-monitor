"""Tests for the cabinet temperature and humidity sensor:  python3 -m unittest tests.test_climate -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import climate  # noqa: E402

CFG = {"temp_low_warn": 5, "temp_low_crit": 0, "temp_high_warn": 45, "temp_high_crit": 50,
       "hum_high_warn": 90, "hum_high_crit": 95, "alert_delay_minutes": 10}


def frame(t_raw, h_raw):
    t, h = bytes([t_raw >> 8, t_raw & 255]), bytes([h_raw >> 8, h_raw & 255])
    return t + bytes([climate.crc8(t)]) + h + bytes([climate.crc8(h)])


class Crc(unittest.TestCase):
    def test_datasheet_value(self):          # Sensirion datasheet example: CRC of 0xBEEF is 0x92
        self.assertEqual(climate.crc8(bytes([0xBE, 0xEF])), 0x92)


class Decode(unittest.TestCase):
    def test_sht4x_known_points(self):
        t, h = climate.decode_sht4x(frame(0x6666, 0x8000))        # 0x6666 = 40 % of full scale
        self.assertAlmostEqual(t, -45 + 175 * 0x6666 / 65535, 3)
        self.assertAlmostEqual(h, -6 + 125 * 0x8000 / 65535, 3)

    def test_sht4x_humidity_is_clamped(self):
        self.assertEqual(climate.decode_sht4x(frame(0x6666, 0))[1], 0.0)
        self.assertEqual(climate.decode_sht4x(frame(0x6666, 0xFFFF))[1], 100.0)

    def test_sht3x_formula(self):
        t, h = climate.decode_sht3x(frame(0x6666, 0x8000))
        self.assertAlmostEqual(h, 100 * 0x8000 / 65535, 3)
        self.assertAlmostEqual(t, -45 + 175 * 0x6666 / 65535, 3)

    def test_bad_checksum_is_rejected(self):
        raw = bytearray(frame(0x6666, 0x8000))
        raw[2] ^= 0x01
        with self.assertRaises(climate.ClimateError):
            climate.decode_sht4x(bytes(raw))

    def test_short_answer_is_rejected(self):
        with self.assertRaises(climate.ClimateError):
            climate.decode_sht4x(b"\x00\x00\x81")

    def test_unplugged_sensor_values_are_not_believable(self):
        self.assertFalse(climate.plausible(125.0, 100.0))
        self.assertFalse(climate.plausible(float("nan"), 50))
        self.assertTrue(climate.plausible(24.5, 55.0))


class Dew(unittest.TestCase):
    def test_known_value(self):              # 25 C at 60 % is a dew point of about 16.7 C
        self.assertAlmostEqual(climate.dew_point(25, 60), 16.7, 1)

    def test_saturated_air(self):
        self.assertAlmostEqual(climate.dew_point(20, 100), 20.0, 1)

    def test_dry_air(self):
        self.assertIsNone(climate.dew_point(20, 0))


class MinuteSummary(unittest.TestCase):
    def test_average_min_max(self):
        m = climate.Minute()
        for t, h in ((20, 40), (22, 50), (24, 60)):
            m.add(t, h)
        self.assertEqual(m.result(), (22.0, 20, 24, 50.0, 40, 60))
        m.reset()
        self.assertIsNone(m.result())


class JudgeTests(unittest.TestCase):
    def run_series(self, readings, step=60):
        j, now, out = climate.Judge(dict(CFG)), 1000.0, []
        for t, h in readings:
            out.append(j.check(now, t, h))
            now += step
        return out

    def test_normal_air_raises_nothing(self):
        for r in self.run_series([(24, 50)] * 30):
            self.assertTrue(all(v is None for v in r.values()))

    def test_short_spike_does_not_alarm(self):
        res = self.run_series([(24, 50)] * 3 + [(47, 50)] * 5 + [(24, 50)] * 3)     # 5 minutes hot
        self.assertTrue(all(r["climatetemp"] is None for r in res))

    def test_long_heat_alarms_after_the_delay(self):
        res = self.run_series([(24, 50)] * 2 + [(47, 50)] * 15)
        first = next(i for i, r in enumerate(res) if r["climatetemp"])
        self.assertGreaterEqual(first - 2, 10)                    # not before 10 minutes
        self.assertEqual(res[-1]["climatetemp"][0], "warning")
        self.assertIn("too hot", res[-1]["climatetemp"][1])

    def test_critical_heat_and_cold(self):
        hot = self.run_series([(52, 50)] * 12)[-1]["climatetemp"]
        cold = self.run_series([(-2, 50)] * 12)[-1]["climatetemp"]
        self.assertEqual(hot[0], "critical")
        self.assertEqual((cold[0], cold[1]), ("critical", "Cabinet too cold"))

    def test_clears_only_with_a_margin(self):
        res = self.run_series([(47, 50)] * 12 + [(44.5, 50)] * 3 + [(43, 50)] * 3)
        self.assertIsNotNone(res[14]["climatetemp"])              # 44.5 is inside the limit but within the margin
        self.assertIsNone(res[-1]["climatetemp"])

    def test_humidity(self):
        res = self.run_series([(24, 92)] * 12)[-1]
        self.assertEqual(res["climatehum"][0], "warning")
        res = self.run_series([(24, 97)] * 12)[-1]
        self.assertEqual(res["climatehum"][0], "critical")

    def test_condensation_risk(self):
        res = self.run_series([(10, 99)] * 12)[-1]                # dew point is about 9.9 C
        self.assertIsNotNone(res["climatedew"])
        res = self.run_series([(24, 50)] * 12)[-1]
        self.assertIsNone(res["climatedew"])


class FakeBus(unittest.TestCase):
    def test_missing_device_gives_a_clear_error(self):
        s = climate.I2CSensor("sht4x", bus=99)
        with self.assertRaises(climate.ClimateError) as cm:
            s.read()
        self.assertIn("/dev/i2c-99", str(cm.exception))

    def test_unknown_sensor_type(self):
        with self.assertRaises(climate.ClimateError):
            climate.I2CSensor("dht22")


# ---- DHT22 -------------------------------------------------------------
def dht_frame(h10, t10):
    """The 5 bytes a DHT22 sends for humidity and temperature in tenths (t10 may be negative)."""
    t = abs(t10) | (0x8000 if t10 < 0 else 0)
    b = [h10 >> 8, h10 & 255, t >> 8, t & 255]
    return bytes(b + [sum(b) & 255])


def dht_events(data, lead=True, start=1_000_000, drop_first=0):
    """Edge events (ns, rising) a real DHT22 produces: release, response, 40 bits, end. Bit 1 = 70 us high, 0 = 27 us."""
    t, ev = start, []
    if lead:
        ev.append((t, True)); t += 30_000                       # our release: pulled high for about 30 us
    ev.append((t, False)); t += 80_000                          # sensor pulls low 80 us
    ev.append((t, True)); t += 80_000                           # then high 80 us
    for byte in data:
        for k in range(7, -1, -1):
            ev.append((t, False)); t += 50_000                  # every bit starts with 50 us low
            ev.append((t, True)); t += 70_000 if (byte >> k) & 1 else 27_000
    ev.append((t, False)); t += 50_000                          # end of transmission
    ev.append((t, True))
    return ev[drop_first:]


class Dht22(unittest.TestCase):
    def test_decode_known_values(self):
        t, h = climate.decode_dht22(dht_frame(652, 351))        # 65.2 % and 35.1 C
        self.assertAlmostEqual(h, 65.2, 3)
        self.assertAlmostEqual(t, 35.1, 3)

    def test_negative_temperature(self):
        self.assertAlmostEqual(climate.decode_dht22(dht_frame(500, -105))[0], -10.5, 3)

    def test_bad_checksum(self):
        bad = bytearray(dht_frame(652, 351))
        bad[4] ^= 1
        with self.assertRaises(climate.ClimateError):
            climate.decode_dht22(bytes(bad))

    def test_from_edges_roundtrip(self):
        data = dht_frame(433, 247)
        self.assertEqual(climate.bits_from_events(dht_events(data)), data)

    def test_missed_first_edges_are_fine(self):
        data = dht_frame(433, 247)
        for drop in (1, 2, 3):                                  # release edge, or release and response missed
            self.assertEqual(climate.bits_from_events(dht_events(data, drop_first=drop)), data)

    def test_too_few_bits(self):
        with self.assertRaises(climate.ClimateError) as cm:
            climate.bits_from_events(dht_events(dht_frame(433, 247))[:30])
        self.assertIn("bits", str(cm.exception))

    def test_nothing_connected(self):
        with self.assertRaises(climate.ClimateError):
            climate.bits_from_events([])

    def test_distorted_pulse(self):
        ev = dht_events(dht_frame(433, 247))
        ev = ev[:-6] + [(t + 200_000, r) for t, r in ev[-6:]]   # one high pulse becomes 200 us longer, far too long
        with self.assertRaises(climate.ClimateError):
            climate.bits_from_events(ev)

    def test_event_buffer_parsing_and_capture_from_a_pipe(self):
        import struct as st
        data = dht_frame(433, 247)
        raw = b"".join(st.pack(climate.EVENT_FMT, ts, 1 if r else 2, 22, i, i, *([0] * 6))
                       for i, (ts, r) in enumerate(dht_events(data)))
        self.assertEqual(len(raw) % climate.EVENT_SIZE, 0)
        rfd, wfd = os.pipe()
        os.write(wfd, raw)
        try:
            got = climate.capture_events(rfd, first_wait=0.2, quiet=0.05)
        finally:
            os.close(rfd)
            os.close(wfd)
        self.assertEqual(climate.bits_from_events(got), data)

    def test_start_signal_command(self):
        cmd = climate.DHT22Sensor(22).start_cmd()
        self.assertEqual(cmd, "pinctrl set 22 op dl && sleep 0.002 && pinctrl set 22 ip pu")

    def test_extra_edges_before_the_answer_are_ignored(self):
        data = dht_frame(433, 247)                              # our own low pulse and release come first
        lead = [(100_000, False), (8_000_000, True)]
        self.assertEqual(climate.bits_from_events(lead + dht_events(data, lead=False, start=8_040_000)), data)

    def test_a_lost_rising_edge_is_recovered(self):
        data = dht_frame(433, 247)
        ev = dht_events(data)
        rises = [i for i, (_, r) in enumerate(ev) if r]
        broken = [e for i, e in enumerate(ev) if i != rises[20]]          # one 27 us pulse was merged by the Pi
        with self.assertRaises(climate.ClimateError):
            climate.decode_dht22(climate.bits_from_events(broken))        # the old decoder alone fails or is wrong
        self.assertEqual(climate.decode_events(broken), climate.decode_dht22(data))

    def test_a_lost_falling_edge_is_recovered(self):
        data = dht_frame(433, 247)
        ev = dht_events(data)
        falls = [i for i, (_, r) in enumerate(ev) if not r]
        broken = [e for i, e in enumerate(ev) if i != falls[15]]
        self.assertEqual(climate.decode_events(broken), climate.decode_dht22(data))

    def test_clean_signal_and_wrong_checksum(self):
        data = dht_frame(433, 247)
        self.assertEqual(climate.decode_events(dht_events(data)), climate.decode_dht22(data))
        bad = bytearray(data)
        bad[4] ^= 1
        with self.assertRaises(climate.ClimateError):
            climate.decode_events(dht_events(bytes(bad)))

    def test_struct_sizes_match_the_kernel(self):
        import struct as st
        self.assertEqual(st.calcsize(climate.REQUEST_FMT), 592)
        self.assertEqual(st.calcsize(climate.CONFIG_FMT), 272)
        self.assertEqual(climate.EVENT_SIZE, 48)

    def test_missing_gpio_device_gives_a_clear_error(self):
        s = climate.DHT22Sensor(22, chip=99, tries=1)
        with self.assertRaises(climate.ClimateError) as cm:
            s.read()
        self.assertIn("/dev/gpiochip99", str(cm.exception))


class ConfigAcceptsDht22(unittest.TestCase):
    def test_sensor_type_is_kept(self):
        import aedmon
        cfg = aedmon.deep_merge(aedmon.DEFAULT_CONFIG, {"climate": {"sensor": "dht22", "gpio": 22}})
        self.assertEqual(cfg["climate"]["sensor"], "dht22")
        cfg = aedmon.deep_merge(aedmon.DEFAULT_CONFIG, {"climate": {"sensor": "rubbish"}})
        self.assertEqual(cfg["climate"]["sensor"], "sht4x")


if __name__ == "__main__":
    unittest.main()
