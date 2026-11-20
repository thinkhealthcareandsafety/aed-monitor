"""Tests for the door sensor logic (no Raspberry Pi needed):  python3 -m unittest tests.test_door -v"""
import os
import stat
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import aedmon  # noqa: E402


class FakeStore:
    def __init__(self):
        self.events = []

    def event(self, level, status, message, snapshot=""):
        self.events.append((level, status, message))


class FakeAlerter:
    def __init__(self):
        self.sent = []

    def notice(self, key, level, title, detail):
        self.sent.append(key)


def make_monitor(door_cfg):
    m = aedmon.Monitor.__new__(aedmon.Monitor)          # no camera, no threads: only the door logic
    m.cfg = {"door": door_cfg}
    m.door = {"state": None, "since": 0.0, "since_wall": 0.0, "last_open": None, "last_close": None}
    m.notices, m.lock, m.store, m.alerter = {}, threading.Lock(), FakeStore(), FakeAlerter()
    return m


class Debounce(unittest.TestCase):
    def test_needs_two_equal_reads(self):
        d = aedmon.DoorDebounce(2)
        self.assertIsNone(d.feed("closed"))
        self.assertEqual(d.feed("closed"), "closed")

    def test_bounce_is_ignored(self):
        d = aedmon.DoorDebounce(2)
        d.feed("closed"); d.feed("closed")
        for v in ("open", "closed", "open", "closed"):    # a bouncing contact never gives 2 in a row
            self.assertIsNone(d.feed(v))
        self.assertEqual(d.state, "closed")

    def test_reports_each_change_once(self):
        d = aedmon.DoorDebounce(2)
        out = [d.feed(v) for v in ("closed", "closed", "closed", "open", "open", "open", "closed", "closed")]
        self.assertEqual([x for x in out if x], ["closed", "open", "closed"])


class ReadPin(unittest.TestCase):
    def run_with_fake(self, line):
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, "pinctrl")
            with open(exe, "w") as f:
                f.write("#!/bin/sh\necho '%s'\n" % line)
            os.chmod(exe, os.stat(exe).st_mode | stat.S_IEXEC)
            old = os.environ["PATH"]
            os.environ["PATH"] = d + os.pathsep + old
            try:
                return aedmon.Monitor._read_pin(17)
            finally:
                os.environ["PATH"] = old

    def test_low(self):
        self.assertEqual(self.run_with_fake("17: ip    pu | lo // GPIO17 = input"), "lo")

    def test_high(self):
        self.assertEqual(self.run_with_fake("17: ip    pu | hi // GPIO17 = input"), "hi")

    def test_unreadable(self):
        self.assertIsNone(self.run_with_fake("something unexpected"))


class DoorEvents(unittest.TestCase):
    def test_first_reading_is_not_an_alert(self):
        m = make_monitor({"enabled": True})
        m._door_changed("closed")
        self.assertEqual(m.door["state"], "closed")
        self.assertEqual(m.store.events[0][1], "DOOR_STATE")

    def test_open_close_events(self):
        m = make_monitor({"enabled": True})
        m._door_changed("closed"); m._door_changed("open"); m._door_changed("closed")
        self.assertEqual([e[1] for e in m.store.events], ["DOOR_STATE", "DOOR_OPEN", "DOOR_CLOSED"])
        self.assertIsNotNone(m.door["last_open"]); self.assertIsNotNone(m.door["last_close"])

    def test_left_open_warns_and_closing_clears(self):
        m = make_monitor({"enabled": True, "open_alert_minutes": 5})
        m._door_changed("closed"); m._door_changed("open")
        t0 = m.door["since"]
        m._door_check(t0 + 299)
        self.assertNotIn("dooropen", m.notices)              # not yet 5 minutes
        m._door_check(t0 + 301)
        self.assertIn("dooropen", m.notices)
        self.assertIn("dooropen", m.alerter.sent)            # an alert goes out
        m._door_changed("closed")
        self.assertNotIn("dooropen", m.notices)

    def test_disabled_never_warns(self):
        m = make_monitor({"enabled": False, "open_alert_minutes": 1})
        m.door.update(state="open", since=0.0, since_wall=1.0)
        m._door_check(10_000)
        self.assertNotIn("dooropen", m.notices)


if __name__ == "__main__":
    unittest.main()
