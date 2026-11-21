"""Tests for the baresip driver with a fake connection:  python3 -m unittest tests.test_baresip_ctl -v"""
import json
import os
import socket
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import baresip_ctl as bc  # noqa: E402


class FakeSock:
    def __init__(self, replies):
        self.sent, self.replies = [], list(replies)

    def settimeout(self, t):
        pass

    def sendall(self, b):
        self.sent.append(b)

    def recv(self, n):
        if self.replies:
            return self.replies.pop(0)
        raise socket.timeout()

    def close(self):
        pass


def ns(obj):
    return bc.encode(obj)


def make(replies):
    s = FakeSock(replies)
    b = bc.Baresip(connect=lambda: s)
    b.open()
    return b, s


class Netstring(unittest.TestCase):
    def test_roundtrip_and_split(self):
        r = bc.NetstringReader()
        data = ns({"response": True, "ok": True}) + ns({"event": True, "type": "CALL_CLOSED"})
        out = r.feed(data[:7]) + r.feed(data[7:])
        self.assertEqual(len(out), 2)
        self.assertEqual(out[1]["type"], "CALL_CLOSED")

    def test_real_reply(self):
        self.assertEqual(bc.NetstringReader().feed(b'37:{"response":true,"ok":true,"data":""},')[0]["ok"], True)


class Dial(unittest.TestCase):
    def test_emergency_never_sent(self):
        for t in ("112", "999", "sip:108@host", "1-1-2", "100"):
            b, s = make([])
            ok, why = b.dial(t)
            self.assertFalse(ok, t)
            self.assertEqual(s.sent, [], t)          # nothing reached baresip

    def test_valid_call_sent(self):
        b, s = make([ns({"response": True, "ok": True, "data": ""})])
        ok, _ = b.dial("sip:desk@company.example")
        self.assertTrue(ok)
        self.assertEqual(json.loads(s.sent[0][s.sent[0].index(b"{"):-1]), {"command": "dial", "params": "sip:desk@company.example"})

    def test_events_kept(self):
        b, _ = make([ns({"event": True, "type": "CALL_RINGING"}) + ns({"response": True, "ok": True})])
        self.assertTrue(b.command("listcalls")["ok"])
        self.assertEqual(b.take_events()[0]["type"], "CALL_RINGING")


class Wait(unittest.TestCase):
    def test_wait_keeps_events_and_sends_nothing(self):
        b, s = make([ns({"event": True, "type": "CALL_INCOMING", "param": "x"})])
        b.wait(1)
        self.assertEqual(s.sent, [])
        self.assertEqual(b.take_events()[0]["type"], "CALL_INCOMING")


if __name__ == "__main__":
    unittest.main()
