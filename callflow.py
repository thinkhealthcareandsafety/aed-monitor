"""The call button logic (no Raspberry Pi needed to test it).

HoldDetector   turns a stream of "pressed / not pressed" readings into events: "down", "short" (released too early)
               and "hold" (held long enough: start the call). A press must be seen on `need` readings in a row
               (debounce), and "hold" fires once per press.
CallSequencer  calls the contacts of the call list one after the other. A contact that does not pick up within
               the ring time, refuses, or drops the call straight away is skipped; the first contact that picks up
               and stays on the line ends the sequence. Every step is written to the log.
The driver is baresip_ctl.Baresip (or a fake in the tests); numbers are checked again inside the driver, so an
emergency number can never be dialled from here either.
"""
import time

ANSWERED = ("CALL_ANSWERED", "CALL_ESTABLISHED")


class HoldDetector:
    def __init__(self, hold=3.0, need=2):
        self.hold, self.need = float(hold), max(1, int(need))
        self.stable, self.cand, self.n = False, False, 0
        self.since, self.fired = None, False

    def feed(self, pressed, now):
        """Give one reading; returns a list of events (usually empty)."""
        out = []
        if pressed == self.cand:
            self.n += 1
        else:
            self.cand, self.n = pressed, 1
        if self.n >= self.need and self.cand != self.stable:
            self.stable = self.cand
            if self.stable:
                self.since, self.fired = now, False
                out.append("down")
            else:
                if self.since is not None and not self.fired:
                    out.append("short")
                self.since = None
        if self.stable and self.since is not None and not self.fired and now - self.since >= self.hold:
            self.fired = True
            out.append("hold")
        return out


class CallSequencer:
    def __init__(self, driver, log, now=time.monotonic, drop_seconds=3.0, max_call_seconds=900):
        self.d, self.log, self.now = driver, log, now
        self.drop_seconds, self.max_call = drop_seconds, max_call_seconds
        self.stop = False

    def _events(self):
        return [(e.get("type"), e.get("param", "")) for e in self.d.take_events()]

    def run(self, contacts, ring_seconds=30):
        """Returns "answered", "nobody" or "none" (empty list)."""
        if not contacts:
            self.log("warning", "CALL_REFUSED", "The call button was held but the call list is empty.")
            return "none"
        for i, c in enumerate(contacts):
            if self.stop:
                break
            name = c.get("name") or c.get("target", "?")
            ok, why = self.d.dial(c["target"])
            if not ok:
                self.log("warning", "CALL_REFUSED", "Could not call %s: %s" % (name, why))
                continue
            self.log("info", "CALL_START", "Calling %s (%d of %d), ringing up to %d s." % (name, i + 1, len(contacts), ring_seconds))
            self._events()                                    # forget old events
            t0, answered_at, closed = self.now(), None, None
            while not self.stop:
                self.d.wait(0.5)
                for typ, param in self._events():
                    if typ in ANSWERED and answered_at is None:
                        answered_at = self.now()
                        self.log("info", "CALL_ANSWERED", "%s answered." % name)
                    elif typ == "CALL_CLOSED":
                        closed = param or "closed"
                if closed is not None:
                    break
                if answered_at is None and self.now() - t0 >= ring_seconds:
                    break
                if answered_at is not None and self.now() - answered_at >= self.max_call:
                    break
            if answered_at is None:
                if closed is None:
                    self.d.hangup()
                    self.log("warning", "CALL_CLOSED", "%s did not answer in %d s." % (name, ring_seconds))
                else:
                    self.log("warning", "CALL_CLOSED", "%s did not take the call (%s)." % (name, closed))
                continue
            talk = self.now() - answered_at
            if closed is None:
                self.d.hangup()
                self.log("info", "CALL_CLOSED", "Call with %s ended after %d s (time limit)." % (name, talk))
                return "answered"
            if talk < self.drop_seconds:
                self.log("warning", "CALL_CLOSED", "%s answered but the call dropped after %.1f s (%s). Trying the next contact." % (name, talk, closed))
                continue
            self.log("info", "CALL_CLOSED", "Call with %s ended after %d s." % (name, talk))
            return "answered"
        self.log("critical", "CALL_NOANSWER", "Nobody answered the call button.")
        return "nobody"
