#!/usr/bin/env python3
"""
Beep report: reads the beep log (data/aedmon.db) and shows, per burst of beeping, how many beeps were
logged and how many were MISSED. The monitor does not store missed beeps, but a missed beep leaves a gap
of 2, 3 ... times the normal beat inside a burst (for example 20 s where 10 s is normal), so they can be
counted from the log.

    python3 beepreport.py                # last 2 days
    python3 beepreport.py --days 7       # last 7 days
    python3 beepreport.py --csv          # also write data/beepreport_<date>.csv

Beeps missed at the very start or end of a burst (before the first or after the last logged beep) cannot be
seen in the log; they are estimated by assuming every burst is as long as the longest one. Needs only python3.
"""
import argparse
import csv
import os
import sqlite3
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "data", "aedmon.db")


def hm(t):
    return time.strftime("%m-%d %H:%M:%S", time.localtime(t))


def main():
    ap = argparse.ArgumentParser(description="Missed-beep report from the beep log")
    ap.add_argument("--days", type=float, default=2, help="how many days back (default 2)")
    ap.add_argument("--burst-gap", type=float, default=300, help="seconds of silence that start a new burst (default 300)")
    ap.add_argument("--csv", action="store_true", help="also save the per-burst table as a CSV file")
    ap.add_argument("--db", default=DB)
    a = ap.parse_args()
    if not os.path.exists(a.db):
        sys.exit("No database found at %s" % a.db)
    d = sqlite3.connect(a.db)
    rows = d.execute("SELECT ts, dur, freq, rms FROM beeplog WHERE ts >= ? ORDER BY ts",
                     (time.time() - a.days * 86400,)).fetchall()
    if len(rows) < 2:
        print("Not enough beeps in the last %g days (%d logged)." % (a.days, len(rows)))
        return
    ts = [r[0] for r in rows]
    bursts, cur = [], [rows[0]]
    for r in rows[1:]:
        if r[0] - cur[-1][0] > a.burst_gap:
            bursts.append(cur)
            cur = []
        cur.append(r)
    bursts.append(cur)
    inner = [b[i + 1][0] - b[i][0] for b in bursts for i in range(len(b) - 1)]
    beat_candidates = [g for g in inner if 5 <= g <= 15]
    if not beat_candidates:
        print("No regular beat found in the last %g days." % a.days)
        return
    beat = statistics.median(beat_candidates)

    print("Beep log, last %g days: %d beeps in %d bursts. Normal beat: %.1f s between beeps." % (
        a.days, len(rows), len(bursts), beat))
    full = round(max(b[-1][0] - b[0][0] for b in bursts) / beat) + 1       # beeps in the longest burst seen
    print("A full burst has about %d beeps (the longest burst seen lasted %d s)." % (
        full, round(max(b[-1][0] - b[0][0] for b in bursts))))
    print("%-15s %-7s %6s %8s %8s %7s   %s" % ("burst start", "length", "logged", "missed", "missed", "caught", "missed inside the burst"))
    print("%-15s %-7s %6s %8s %8s %7s" % ("", "", "", "inside", "at edge*", ""))
    tot_logged = tot_inside = tot_edge = 0
    table = []
    for b in bursts:
        t0, t1 = b[0][0], b[-1][0]
        logged = len(b)
        missed_t = []
        for x, y in zip(b, b[1:]):
            k = round((y[0] - x[0]) / beat)
            for j in range(1, k):
                missed_t.append(x[0] + j * (y[0] - x[0]) / k)
        inside = len(missed_t)
        edge = max(0, full - logged - inside)
        tot_logged += logged
        tot_inside += inside
        tot_edge += edge
        pct = 100.0 * logged / max(1, logged + inside + edge)
        names = ", ".join(time.strftime("%H:%M:%S", time.localtime(m)) for m in missed_t) or "-"
        print("%-15s %-7s %6d %8d %8d %6d%%   %s" % (hm(t0), "%d s" % round(t1 - t0), logged, inside, edge, pct, names))
        table.append([hm(t0), round(t1 - t0), logged, inside, edge, round(pct), names.replace(", ", " ")])
    allm = tot_inside + tot_edge
    print("\nTotal: %d logged, %d missed inside bursts, %d missed at burst edges (estimate*) = %.0f%% caught." % (
        tot_logged, tot_inside, tot_edge, 100.0 * tot_logged / max(1, tot_logged + allm)))
    print("* edge misses are an estimate: they assume every burst has the full %d beeps." % full)
    try:
        kinds = dict(d.execute("SELECT COALESCE(NULLIF(kind,''), 'strict'), COUNT(*) FROM beeplog WHERE ts >= ? GROUP BY 1",
                               (time.time() - a.days * 86400,)).fetchall())
        print("How the beeps were found: %d clear beeps (strict), %d found by the beat (a weaker beep where the series "
              "said one was due), %d found afterwards (earlier beeps of a series, once the beat was known)." % (
                  kinds.get("strict", 0), kinds.get("rhythm", 0), kinds.get("backfill", 0)))
    except sqlite3.OperationalError:
        pass
    if len(bursts) >= 2:
        starts = [b[0][0] for b in bursts]
        sg = [(y - x) / 60 for x, y in zip(starts, starts[1:])]
        print("Time between burst starts (minutes): " + ", ".join("%.1f" % g for g in sg[-12:]))
    if a.csv:
        os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
        path = os.path.join(HERE, "data", "beepreport_%s.csv" % time.strftime("%Y%m%d-%H%M%S"))
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["burst_start", "length_s", "logged", "missed_inside", "missed_at_edge_estimate", "percent_caught", "missed_times"])
            w.writerows(table)
        print("Saved: %s" % path)


if __name__ == "__main__":
    main()
