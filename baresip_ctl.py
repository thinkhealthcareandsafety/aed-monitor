"""Talks to baresip over its local control port (module ctrl_tcp, 127.0.0.1 only).

Messages are netstrings with JSON inside:  b'37:{"response":true,"ok":true,"data":""},'
Verified on the Pi (baresip 1.1.0): connect, send {"command":"listcalls"}, get an ok reply.
NOT yet verified on the Pi: the commands "dial" and "hangup" and the event names below.
Every number goes through callmgr.check_target() first, so an emergency number can never be dialled.
"""
import json
import socket
import time

import callmgr

HOST, PORT = "127.0.0.1", 4444


def encode(obj):
    m = json.dumps(obj).encode()
    return b"%d:%s," % (len(m), m)


class NetstringReader:
    """Collects bytes and returns whole JSON messages."""

    def __init__(self):
        self.buf = b""

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            i = self.buf.find(b":")
            if i < 0 or not self.buf[:i].isdigit():
                if i >= 0:
                    self.buf = b""        # garbage: start again
                return out
            n = int(self.buf[:i])
            end = i + 1 + n
            if len(self.buf) < end + 1:
                return out
            body, self.buf = self.buf[i + 1:end], self.buf[end + 1:]
            try:
                out.append(json.loads(body.decode()))
            except ValueError:
                pass


class Baresip:
    def __init__(self, host=HOST, port=PORT, extra_blocked=(), connect=None):
        self.host, self.port, self.extra = host, port, tuple(extra_blocked)
        self._connect = connect or (lambda: socket.create_connection((self.host, self.port), 3))
        self.sock, self.reader, self.events = None, NetstringReader(), []

    def open(self):
        self.sock = self._connect()
        self.sock.settimeout(1)

    def close(self):
        try:
            if self.sock:
                self.sock.close()
        finally:
            self.sock = None

    def _pump(self, wait):
        """Read for up to `wait` seconds; keep events, return the first command reply (or None)."""
        reply, end = None, time.monotonic() + wait
        while time.monotonic() < end:
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                continue
            if not data:
                raise ConnectionError("baresip closed the control port")
            for m in self.reader.feed(data):
                if m.get("event"):
                    self.events.append(m)
                elif m.get("response") and reply is None:
                    reply = m
            if reply is not None:
                return reply
        return reply

    def wait(self, seconds):
        """Listen for `seconds` without sending anything; events are kept (see take_events)."""
        self._pump(seconds)

    def command(self, name, params="", wait=3):
        msg = {"command": name}
        if params:
            msg["params"] = params
        self.sock.sendall(encode(msg))
        return self._pump(wait)

    def dial(self, target):
        """Start a call. Returns (ok, reason). Refuses emergency and short numbers."""
        ok, why = callmgr.check_target(target, self.extra)
        if not ok:
            return False, why
        r = self.command("dial", target)
        if r and r.get("ok"):
            return True, ""
        return False, "baresip refused the call: %s" % (r or "no reply")

    def hangup(self):
        r = self.command("hangup")
        return bool(r and r.get("ok"))

    def take_events(self):
        ev, self.events = self.events, []
        return ev
