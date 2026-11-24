"""Tests for the call button logic:  python3 -m unittest tests.test_callflow -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import callflow  # noqa: E402


def run_hold(readings, step=0.2, hold=3.0, need=2):
    d, t, out = callflow.HoldDetector(hold, need), 0.0, []
    for r in readings:
        out += [(round(t, 1), e) for e in d.feed(r, t)]
        t += step
    return out


class Hold(unittest.TestCase):
    def test_hold_fires_once(self):
        ev = run_hold([False] * 3 + [True] * 40 + [False] * 4)
        self.assertEqual([e for _, e in ev], ["down", "hold", ])  # released after the hold: no "short"
        self.assertGreaterEqual(ev[1][0] - ev[0][0], 3.0)

    def test_short_press(self):
        ev = run_hold([False] * 3 + [True] * 8 + [False] * 4)
        self.assertEqual([e for _, e in ev], ["down", "short"])

    def test_bounce_ignored(self):
        ev = run_hold([False, True, False, True, False, False, True, False, False])
        self.assertEqual(ev, [])

    def test_two_presses(self):
        ev = run_hold([True] * 25 + [False] * 4 + [True] * 25 + [False] * 4)
        self.assertEqual([e for _, e in ev], ["down", "hold", "down", "hold"])

    def test_held_from_start(self):
        ev = run_hold([True] * 30)
        self.assertEqual([e for _, e in ev], ["down", "hold"])


class FakeDriver:
    """Plays a script: for each dial, a list of (seconds after dial, event type, param)."""

    def __init__(self, scripts, refuse=()):
        self.scripts, self.refuse, self.t, self.pending, self.dialled, self.hangups, self.start = list(scripts), set(refuse), 0.0, [], [], 0, 0.0

    def now(self):
        return self.t

    def dial(self, target):
        self.dialled.append(target)
        if target in self.refuse:
            return False, "refused: emergency or short number"
        self.start, self.pending = self.t, list(self.scripts.pop(0)) if self.scripts else []
        return True, ""

    def wait(self, s):
        self.t += s

    def take_events(self):
        out = [{"type": ty, "param": p} for (at, ty, p) in self.pending if self.start + at <= self.t]
        self.pending = [x for x in self.pending if self.start + x[0] > self.t]
        return out

    def hangup(self):
        self.hangups += 1
        return True


def seq(scripts, contacts, ring=30, refuse=()):
    d, log = FakeDriver(scripts, refuse), []
    s = callflow.CallSequencer(d, lambda lv, st, m: log.append((lv, st, m)), now=d.now)
    return s.run(contacts, ring), d, log


C = [{"name": "Desk", "target": "sip:desk@x.org"}, {"name": "Lead", "target": "sip:lead@x.org"}, {"name": "Boss", "target": "sip:boss@x.org"}]


class Sequence(unittest.TestCase):
    def test_first_answers(self):
        r, d, log = seq([[(3, "CALL_ANSWERED", ""), (20, "CALL_CLOSED", "bye")]], C)
        self.assertEqual(r, "answered")
        self.assertEqual(d.dialled, ["sip:desk@x.org"])
        self.assertIn("CALL_ANSWERED", [x[1] for x in log])

    def test_skip_no_answer_then_second_answers(self):
        r, d, log = seq([[], [(2, "CALL_ANSWERED", ""), (15, "CALL_CLOSED", "bye")]], C, ring=10)
        self.assertEqual(r, "answered")
        self.assertEqual(d.dialled, ["sip:desk@x.org", "sip:lead@x.org"])
        self.assertEqual(d.hangups, 1)                      # the first one was hung up after the ring time

    def test_declined_goes_to_next(self):
        r, d, log = seq([[(1, "CALL_CLOSED", "486 Busy Here")], [(2, "CALL_ANSWERED", ""), (12, "CALL_CLOSED", "bye")]], C)
        self.assertEqual(r, "answered")
        self.assertEqual(len(d.dialled), 2)

    def test_dropped_right_after_answer_tries_next(self):
        r, d, log = seq([[(2, "CALL_ANSWERED", ""), (2.5, "CALL_CLOSED", "Function not implemented")], [(1, "CALL_ANSWERED", ""), (30, "CALL_CLOSED", "bye")]], C)
        self.assertEqual(r, "answered")
        self.assertEqual(len(d.dialled), 2)
        self.assertTrue(any("dropped" in x[2] for x in log))

    def test_nobody(self):
        r, d, log = seq([[], [], []], C, ring=5)
        self.assertEqual(r, "nobody")
        self.assertEqual(len(d.dialled), 3)
        self.assertEqual(log[-1][:2], ("critical", "CALL_NOANSWER"))

    def test_refused_number_skipped(self):
        r, d, log = seq([[(1, "CALL_ANSWERED", ""), (10, "CALL_CLOSED", "bye")]], [{"name": "Bad", "target": "112"}, C[0]], refuse={"112"})
        self.assertEqual(r, "answered")
        self.assertTrue(any(x[1] == "CALL_REFUSED" for x in log))

    def test_empty_list(self):
        r, d, log = seq([], [])
        self.assertEqual(r, "none")
        self.assertEqual(d.dialled, [])

    def test_time_limit(self):
        r, d, log = seq([[(1, "CALL_ANSWERED", "")]], C[:1])
        self.assertEqual(r, "answered")
        self.assertEqual(d.hangups, 1)


if __name__ == "__main__":
    unittest.main()
