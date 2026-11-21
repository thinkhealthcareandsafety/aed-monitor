"""Bench test for the call feature (needs baresip running with the ctrl_tcp module).

  python3 calltest.py answer [SECONDS]     wait for an incoming call and answer it, hang up after 10 s
  python3 calltest.py dial TARGET [SECONDS]  call TARGET, print the events, hang up after SECONDS (default 20)

Emergency and short numbers are refused (see callmgr.py).
"""
import sys
import time

import baresip_ctl


def show(c):
    for e in c.take_events():
        print(time.strftime("%H:%M:%S"), e.get("type"), e.get("param", ""), flush=True)


def main(argv):
    if not argv or argv[0] not in ("answer", "dial"):
        print(__doc__)
        return 2
    c = baresip_ctl.Baresip()
    c.open()
    if argv[0] == "dial":
        if len(argv) < 2:
            print(__doc__)
            return 2
        secs = int(argv[2]) if len(argv) > 2 else 20
        print("dial:", c.dial(argv[1]), flush=True)
        end = time.time() + secs
        while time.time() < end:
            c.command("listcalls", 1)
            show(c)
        print("hangup:", c.hangup())
        c.command("listcalls", 1)
        show(c)
        return 0
    secs = int(argv[1]) if len(argv) > 1 else 45
    print("Waiting %d s for a call. Call this account now." % secs, flush=True)
    end, answered_at = time.time() + secs, None
    while time.time() < end:
        c.command("listcalls", 1)
        for e in c.take_events():
            print(time.strftime("%H:%M:%S"), e.get("type"), e.get("param", ""), flush=True)
            if e.get("type") == "CALL_INCOMING" and answered_at is None:
                print("accept:", c.command("accept"), flush=True)
                answered_at = time.time()
        if answered_at and time.time() - answered_at > 10:
            print("hangup:", c.hangup(), flush=True)
            break
    show(c)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
