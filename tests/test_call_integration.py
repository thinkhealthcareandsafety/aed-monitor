"""The monitor's call code against a fake baresip control port (no Raspberry Pi, no phone):
   python3 -m unittest tests.test_call_integration -v"""
import json
import os
import socketserver
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import aedmon  # noqa: E402
import baresip_ctl  # noqa: E402


def ns(o):
    return baresip_ctl.encode(o)


class Fake(socketserver.BaseRequestHandler):
    """Pretends to be baresip: every dial rings, then the script for that contact decides what happens."""
    script = {}
    dialled = []

    def handle(self):
        rd = baresip_ctl.NetstringReader()
        sock = self.request
        sock.settimeout(0.2)
        timers = []                                   # (due time, message)
        while True:
            now = time.time()
            for t in [x for x in timers if x[0] <= now]:
                timers.remove(t)
                sock.sendall(ns(t[1]))
            try:
                data = sock.recv(4096)
            except OSError as e:
                if "timed out" in str(e):
                    continue
                return
            if not data:
                return
            for m in rd.feed(data):
                if m.get("command") == "dial":
                    target = m.get("params")
                    Fake.dialled.append(target)
                    sock.sendall(ns({"response": True, "ok": True, "data": ""}))
                    sock.sendall(ns({"event": True, "type": "CALL_RINGING", "param": target}))
                    for at, typ, par in Fake.script.get(target, []):
                        timers.append((time.time() + at, {"event": True, "type": typ, "param": par}))
                else:
                    sock.sendall(ns({"response": True, "ok": True, "data": ""}))


class Srv(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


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


def monitor(contacts, ring=6):
    m = aedmon.Monitor.__new__(aedmon.Monitor)
    m.cfg = {"call": {"enabled": True, "ring_seconds": ring, "list": contacts, "gpio": 27, "hold_seconds": 3}}
    m.callstate = {"state": "idle", "since": 0.0, "pressed": False, "last": None, "last_ts": None}
    m.call_busy = threading.Lock()
    m.notices, m.lock, m.store, m.alerter = {}, threading.Lock(), FakeStore(), FakeAlerter()
    m.call_busy.acquire()                              # _start_call takes it before the thread runs
    return m


class CallRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.srv = Srv(("127.0.0.1", baresip_ctl.PORT), Fake)
        except OSError:
            raise unittest.SkipTest("port %d is in use" % baresip_ctl.PORT)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        Fake.dialled.clear()

    def test_second_contact_answers(self):
        Fake.script = {"sip:a@x.org": [], "sip:b@x.org": [(0.5, "CALL_ANSWERED", ""), (4.5, "CALL_CLOSED", "bye")]}
        m = monitor([{"name": "A", "target": "sip:a@x.org"}, {"name": "B", "target": "sip:b@x.org"}], ring=2)
        m._call_run()
        st = [e[1] for e in m.store.events]
        self.assertEqual(Fake.dialled, ["sip:a@x.org", "sip:b@x.org"])
        self.assertIn("CALL_ANSWERED", st)
        self.assertEqual(m.callstate["last"], "Answered")
        self.assertEqual(m.callstate["state"], "idle")
        self.assertIn("callbutton", m.alerter.sent)           # an alert went out when the button was held
        self.assertNotIn("callbutton", m.notices)             # and it was cleared afterwards
        self.assertFalse(m.call_busy.locked())

    def test_nobody_answers_raises_alert(self):
        Fake.script = {"sip:a@x.org": []}
        m = monitor([{"name": "A", "target": "sip:a@x.org"}], ring=2)
        m._call_run()
        self.assertEqual(m.callstate["last"], "Nobody answered")
        self.assertIn("callnoanswer", m.notices)
        self.assertIn("callnoanswer", m.alerter.sent)

    def test_emergency_number_never_dialled(self):
        Fake.script = {}
        m = monitor([{"name": "Police", "target": "100"}], ring=2)   # bypasses the settings cleaning on purpose
        m._call_run()
        self.assertEqual(Fake.dialled, [])
        self.assertTrue(any(e[1] == "CALL_REFUSED" for e in m.store.events))


class NoBaresip(unittest.TestCase):
    def test_baresip_not_running(self):
        import socket
        probe = socket.socket()
        try:
            probe.bind(("127.0.0.1", baresip_ctl.PORT))
        except OSError:
            self.skipTest("something listens on the control port")
        finally:
            probe.close()
        m = monitor([{"name": "A", "target": "sip:a@x.org"}])
        m._call_run()
        self.assertEqual(m.callstate["last"], "Failed")
        self.assertIn("callerr", m.notices)
        self.assertTrue(any("not running" in e[2] for e in m.store.events))


if __name__ == "__main__":
    unittest.main()
