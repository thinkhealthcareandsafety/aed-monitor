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


if __name__ == "__main__":
    unittest.main()
