#!/usr/bin/env python3
"""
beepwatch: listen to the microphone for hours and show, every 10 seconds, what the microphone heard
(noise level, loudest peak, loudest pitch), plus every sound event with a verdict (BEEP or why not)
and the gap between beeps. Use it to see which sounds are real AED beeps and which are false.

    python3 beepwatch.py                       listen for 2 hours (Ctrl+C stops at any time and prints the summary)
    python3 beepwatch.py 60                    listen for 60 minutes (0 = until you stop it)
    python3 beepwatch.py --device mic_plug     choose the sound device (default: audio.device from aedmon_config.json)
    python3 beepwatch.py --file sound.raw      analyse a recording (8 kHz, 16-bit mono .raw or a WAV) instead
    python3 beepwatch.py 0 --quiet &           keep listening in the background (stop: pkill -INT -f beepwatch.py)
    python3 beepwatch.py --report              summary of the newest run so far, WITHOUT stopping it (or give a _events.csv)

The microphone can be used by one program at a time. Stop the monitor first (sudo systemctl stop aed-monitor)
or use a shared device (see COMMANDS.md). Needs python3-numpy and alsa-utils.

Output files (folder data/): beepwatch_<time>.log (this screen), _events.csv (every sound event), _10s.csv (every
10-second row), and beepsec/beepsec_<date>.csv: ONE LINE PER SECOND, a new file every day, files older than
--keep-days (default 7) are deleted by itself. If the microphone drops out it is reopened every 5 seconds. The detector here follows the same ideas as aedmon.py (narrow pitch peak above the noise, louder
than the noise floor, pitch rises, short) but it is a measuring tool: it never changes any setting.
"""
import argparse
import csv
import datetime
import json
import os
import signal
import statistics
import subprocess
import sys
import time
import wave

try:
    import numpy as np
except ImportError:
    sys.exit("numpy is needed: sudo apt install -y python3-numpy")

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "aedmon_config.json")
RATE, N, HOP = 8000, 400, 200            # 50 ms windows, a new one every 25 ms (as in aedmon.py)
WIN_S, HOP_S = N / RATE, HOP / RATE
ROW_S = 10                               # one summary line per 10 seconds
QUIET_END = 0.2                          # 0.2 s without sound ends an event
WARMUP = 1.5                             # seconds spent learning the noise before judging anything
DEFAULTS = {"device": "plughw:CARD=sndrpigooglevoi,DEV=0", "freq_min": 1800, "freq_max": 3150, "snr": 6,
            "sweep": 300, "loud_x": 1.5, "max_len": 0.4, "min_rms": 0}
STOP = False


def load_audio_cfg():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG) as f:
            cfg.update({k: v for k, v in json.load(f).get("audio", {}).items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return cfg


def on_signal(*_):
    global STOP
    STOP = True


def chunks_from_file(path):
    """Yield HOP-sample pieces from a 16-bit mono .raw or WAV file (8 kHz)."""
    if path.lower().endswith(".wav"):
        w = wave.open(path, "rb")
        if w.getsampwidth() != 2 or w.getframerate() != RATE:
            sys.exit("WAV must be 16-bit at 8000 Hz (mono preferred).")
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        if w.getnchannels() > 1:
            data = data[::w.getnchannels()]
    else:
        data = np.fromfile(path, dtype="<i2")
    for i in range(0, len(data) - HOP + 1, HOP):
        yield data[i:i + HOP]


def chunks_from_mic(device):
    """Yield HOP-sample pieces from the microphone. If it drops out, yield "LOST:<why>" and reopen after 5 s."""
    cmd = ["arecord", "-q", "-D", device, "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw"]
    while not STOP:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            while not STOP:
                raw = proc.stdout.read(HOP * 2)
                if len(raw) < HOP * 2:
                    break
                yield np.frombuffer(raw, dtype="<i2")
            if STOP:
                return                        # Ctrl+C also stops arecord: not an error
            err = proc.stderr.read(2000).decode(errors="replace").strip().splitlines()
            yield "LOST:" + (err[-1] if err else "no sound")
        finally:
            proc.kill()
            proc.wait()
        for _ in range(50):                   # wait 5 s, but react to Ctrl+C quickly
            if STOP:
                return
            time.sleep(0.1)


class SecLog:
    """One line per second, a new file every day (data/beepsec/beepsec_YYYY-MM-DD.csv); old files are deleted."""
    HEAD = ["time", "rms_mean", "rms_max", "peak", "floor", "loudest_hz", "tone_max", "loud_windows", "event"]

    def __init__(self, folder, keep_days, fixed_path=None):
        self.folder, self.keep, self.fixed = folder, keep_days, fixed_path
        self.day, self.f, self.w = None, None, None
        os.makedirs(folder, exist_ok=True)
        self.cleanup()

    def cleanup(self):
        limit = time.time() - self.keep * 86400
        for base in (self.folder, os.path.dirname(self.folder)):
            for name in os.listdir(base):
                path = os.path.join(base, name)
                if (name.startswith(("beepsec_", "beepwatch_")) and os.path.isfile(path)
                        and os.path.getmtime(path) < limit):
                    try:
                        os.remove(path)
                    except OSError:
                        pass

    def write(self, stamp, row, day):
        if self.fixed:
            if self.f is None:
                self.f = open(self.fixed, "w", newline="", buffering=1)
                self.w = csv.writer(self.f)
                self.w.writerow(self.HEAD)
        elif day != self.day:
            if self.f:
                self.f.close()
                self.cleanup()
            self.day = day
            path = os.path.join(self.folder, "beepsec_%s.csv" % day)
            new = not os.path.exists(path)
            self.f = open(path, "a", newline="", buffering=1)     # line by line, flushed at once
            self.w = csv.writer(self.f)
            if new:
                self.w.writerow(self.HEAD)
        self.w.writerow([stamp] + row)

    def close(self):
        if self.f:
            self.f.close()


class Watcher:
    def __init__(self, cfg, live, out_base, minutes, seclog, quiet=False):
        self.cfg, self.live, self.minutes, self.seclog, self.quiet = cfg, live, minutes, seclog, quiet
        self.t_start = time.time()
        self.gap_t = None
        self.log = open(out_base + ".log", "w", buffering=1)
        self.ev_csv = open(out_base + "_events.csv", "w", newline="", buffering=1)
        self.row_csv = open(out_base + "_10s.csv", "w", newline="", buffering=1)
        self.evw, self.roww = csv.writer(self.ev_csv), csv.writer(self.row_csv)
        self.evw.writerow(["time", "length_s", "pitch_start_hz", "pitch_end_hz", "rise_hz", "rms", "peak",
                           "tone_ratio", "times_floor", "verdict", "reasons", "gap_s"])
        self.roww.writerow(["time", "rms_mean", "rms_p95", "rms_max", "peak", "floor", "top_hz",
                            "events", "beeps", "last_gap_s"])
        self.hann = np.hanning(N)
        lo, hi = sorted((cfg["freq_min"], cfg["freq_max"]))
        self.k0, self.k1 = int(lo * N / RATE), int(hi * N / RATE) + 1
        self.lo, self.hi = lo, hi
        self.prev, self.bg, self.floor = None, None, None
        self.t = 0.0                      # audio time of the end of the current window
        self.cur, self.off = None, 0
        self.row_end = ROW_S
        self.sec_end = 1.0
        self.sec = self.new_sec()
        self.row = {"rms": [], "peak": 0, "top": (0.0, 0), "events": 0, "beeps": 0}
        self.rows = []                    # (rms_mean) per row, for the summary
        self.beeps, self.rejected = [], []    # event dicts
        self.last_beep_t0 = None

    # ---- output helpers ----
    @staticmethod
    def new_sec():
        return {"rms": [], "peak": 0, "tone": 0.0, "top": (0.0, 0.0), "loud": 0, "ev": ""}

    def say(self, text=""):
        if not self.quiet:
            print(text, flush=True)
        self.log.write(text + "\n")

    def label(self, sec):
        if self.live:
            return time.strftime("%H:%M:%S", time.localtime(self.t_start + sec))
        return "%02d:%02d" % (sec // 60, sec % 60)

    # ---- per window ----
    def lost(self, why):
        """The microphone dropped out: close any open sound, note it, start over when it comes back."""
        if self.cur is not None:
            self.finish_event()
        self.prev = None
        self.gap_t = time.time()
        self.say("  MICROPHONE LOST (%s), reopening every 5 s ..." % why)
        self.sec["ev"] = ("MIC_LOST " + self.sec["ev"]).strip()

    def feed(self, fresh):
        if isinstance(fresh, str):
            return self.lost(fresh[5:])
        if self.prev is None:
            if self.gap_t:                    # the microphone is back: the audio clock stood still meanwhile
                self.t_start += time.time() - self.gap_t
                self.gap_t = None
            self.prev = fresh
            return
        raw = np.concatenate((self.prev, fresh))
        self.prev = fresh
        self.t += HOP_S
        x = raw.astype(np.float64)
        x -= x.mean()
        rms = float(np.sqrt(x @ x / N))
        peak = int(np.abs(raw).max())
        sp = np.abs(np.fft.rfft(x * self.hann)) ** 2
        band = sp[self.k0:self.k1]
        if self.bg is None:
            self.bg, self.floor = band.copy() + 1e-9, max(rms, 1.0)
        k = int(np.argmax(band))
        a0, a1 = max(k - 2, 0), k + 3
        ratio = float(band[a0:a1].sum() / (self.bg[a0:a1].sum() + 1e-9))
        hz = (self.k0 + k) * RATE / N
        warm = self.t < WARMUP
        # loose candidate on purpose: we want to SEE the doubtful sounds too, then judge them at the end
        cand = (not warm) and ratio >= 2.0 and rms >= 2.0 * self.floor and rms >= 3
        if not cand:
            self.floor = 0.9975 * self.floor + 0.0025 * max(rms, 1.0)
            self.bg = 0.985 * self.bg + 0.015 * band
        sc = self.sec
        sc["rms"].append(rms)
        sc["peak"] = max(sc["peak"], peak)
        sc["tone"] = max(sc["tone"], ratio)
        sc["loud"] += int(cand)
        if rms >= sc["top"][1]:
            sc["top"] = (hz, rms)
        self.row["rms"].append(rms)
        self.row["peak"] = max(self.row["peak"], peak)
        if rms >= self.row["top"][1]:
            self.row["top"] = (hz, rms)
        if cand:
            self.off = 0
            if self.cur is None:
                self.cur = {"t0": self.t - WIN_S, "floor": self.floor, "hz": [], "rms": 0.0, "peak": 0, "ratio": 0.0}
            c = self.cur
            c["t1"] = self.t
            c["hz"].append(hz)
            c["rms"], c["peak"] = max(c["rms"], rms), max(c["peak"], peak)
            c["ratio"] = max(c["ratio"], ratio)
        elif self.cur is not None:
            self.off += 1
            if self.off * HOP_S >= QUIET_END:
                self.finish_event()
        while self.t >= self.sec_end:
            self.flush_sec()
        if self.t >= self.row_end:
            self.flush_row()

    def finish_event(self):
        c, self.cur, self.off = self.cur, None, 0
        length = c["t1"] - c["t0"]
        hz = c["hz"]
        f0 = statistics.median(hz[:2])
        f1 = statistics.median(hz[-2:])
        loud_hz = statistics.median(hz)
        cfg, why = self.cfg, []
        if length < 0.06:
            why.append("too short")
        if length > cfg["max_len"]:
            why.append("too long")
        if not (self.lo <= loud_hz <= self.hi):
            why.append("pitch outside band")
        if cfg["sweep"] > 0 and (f1 - f0) < cfg["sweep"]:
            why.append("pitch does not rise")
        if c["ratio"] < 0.7 * cfg["snr"]:
            why.append("tone too weak")
        times = c["rms"] / max(c["floor"], 1.0)
        if times < cfg["loud_x"]:
            why.append("not louder than the noise")
        if c["rms"] < cfg["min_rms"]:
            why.append("below min_rms")
        verdict = "BEEP" if not why else "no"
        gap = None
        ev = {"t0": c["t0"], "len": length, "f0": f0, "f1": f1, "rms": c["rms"], "peak": c["peak"],
              "ratio": c["ratio"], "times": times, "verdict": verdict, "why": why}
        if verdict == "BEEP":
            if self.last_beep_t0 is not None:
                gap = c["t0"] - self.last_beep_t0
            self.last_beep_t0 = c["t0"]
            ev["gap"] = gap
            self.beeps.append(ev)
            self.row["beeps"] += 1
        else:
            ev["gap"] = None
            self.rejected.append(ev)
        self.row["events"] += 1
        self.sec["ev"] = (self.sec["ev"] + " " + ("BEEP" if verdict == "BEEP" else "sound")).strip()
        self.say("  EVENT %s  %.2f s  %4d -> %4d Hz  rms %5.0f (x%.0f noise)  peak %5d  tone %5.1f  => %s%s%s" % (
            self.label(c["t0"]), length, f0, f1, c["rms"], times, c["peak"], c["ratio"],
            "BEEP" if verdict == "BEEP" else "not a beep",
            "" if not why else " (" + ", ".join(why) + ")",
            "" if gap is None else "  gap %.1f s" % gap))
        self.evw.writerow([self.label(c["t0"]), round(length, 3), round(f0), round(f1), round(f1 - f0),
                           round(c["rms"]), c["peak"], round(c["ratio"], 1), round(times, 1), verdict,
                           "; ".join(why), "" if gap is None else round(gap, 1)])

    def flush_sec(self):
        sc = self.sec
        arr = np.array(sc["rms"]) if sc["rms"] else np.zeros(1)
        if self.live:
            ts = self.t_start + self.sec_end - 1.0
            stamp, day = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)), time.strftime("%Y-%m-%d", time.localtime(ts))
        else:
            stamp, day = self.label(int(self.sec_end - 1)), None
        self.seclog.write(stamp, [round(float(arr.mean())), round(float(arr.max())), sc["peak"], round(self.floor),
                                  round(sc["top"][0]), round(sc["tone"], 1), sc["loud"], sc["ev"]], day)
        self.sec = self.new_sec()
        self.sec_end += 1.0

    def flush_row(self):
        r = self.row
        arr = np.array(r["rms"]) if r["rms"] else np.zeros(1)
        last_gap = (self.t - self.last_beep_t0) if self.last_beep_t0 is not None else None
        self.say("%s  rms mean %5.0f  p95 %5.0f  max %5.0f | peak %5d | floor %5.0f | loudest %4d Hz | events %d | beeps %d | since last beep %s" % (
            self.label(self.row_end - ROW_S), arr.mean(), np.percentile(arr, 95), arr.max(), r["peak"],
            self.floor, r["top"][0], r["events"], r["beeps"],
            "-" if last_gap is None else "%.0f s" % last_gap))
        self.roww.writerow([self.label(self.row_end - ROW_S), round(arr.mean()), round(np.percentile(arr, 95)),
                            round(arr.max()), r["peak"], round(self.floor), round(r["top"][0]), r["events"],
                            r["beeps"], "" if last_gap is None else round(last_gap)])
        self.rows.append((float(arr.mean()), float(arr.max())))
        self.row = {"rms": [], "peak": 0, "top": (0.0, 0), "events": 0, "beeps": 0}
        self.row_end += ROW_S

    # ---- summary ----
    def summary(self):
        if self.cur is not None:
            self.finish_event()
        self.say()
        self.say("=" * 78)
        self.say("SUMMARY: listened %.1f minutes" % (self.t / 60))
        self.say("Noise (10-second averages): lowest %.0f, median %.0f, highest %.0f" % (
            min((r[0] for r in self.rows), default=0), statistics.median([r[0] for r in self.rows] or [0]),
            max((r[0] for r in self.rows), default=0)))
        b, bad = self.beeps, self.rejected
        self.say("Sound events: %d   beeps: %d   not beeps: %d" % (len(b) + len(bad), len(b), len(bad)))
        if b:
            gaps = [e["gap"] for e in b if e["gap"] is not None]
            self.say("Real-looking beeps: length %.2f-%.2f s, pitch start %d-%d Hz, end %d-%d Hz" % (
                min(e["len"] for e in b), max(e["len"] for e in b), min(e["f0"] for e in b), max(e["f0"] for e in b),
                min(e["f1"] for e in b), max(e["f1"] for e in b)))
            rs = sorted(e["rms"] for e in b)
            self.say("  loudness (rms): lowest %.0f, median %.0f, highest %.0f   times the noise: %.0f to %.0f" % (
                rs[0], statistics.median(rs), rs[-1], min(e["times"] for e in b), max(e["times"] for e in b)))
            if gaps:
                near = [g for g in gaps if 9.0 <= g <= 11.0]
                self.say("  gaps between beeps: %d gaps, shortest %.1f s, median %.1f s, longest %.1f s" % (
                    len(gaps), min(gaps), statistics.median(gaps), max(gaps)))
                self.say("  gaps of 9 to 11 s (the AED rhythm): %d of %d" % (len(near), len(gaps)))
                bursts = 1 + sum(1 for g in gaps if g > 60)
                self.say("  bursts (a quiet gap longer than 60 s starts a new burst): %d" % bursts)
            # a real AED beep has a neighbour about 10 s before or after it; a beep-like sound with no such
            # neighbour is probably a false beep
            ok = lambda g: g is not None and 9.0 <= g <= 11.0
            sure = [e for i, e in enumerate(b) if ok(e["gap"]) or (i + 1 < len(b) and ok(b[i + 1]["gap"]))]
            alone = [e for e in b if e not in sure]
            self.say("Rhythm check: %d beeps have a neighbour 9-11 s away (likely real), %d are alone (likely false)" % (
                len(sure), len(alone)))
            if sure:
                self.say("  likely real: rms %.0f to %.0f" % (min(e["rms"] for e in sure), max(e["rms"] for e in sure)))
            if alone:
                self.say("  likely false: rms %.0f to %.0f" % (min(e["rms"] for e in alone), max(e["rms"] for e in alone)))
            if sure and alone:
                top_alone, low_sure = max(e["rms"] for e in alone), min(e["rms"] for e in sure)
                if top_alone < low_sure:
                    self.say("Idea for audio.min_rms: between %.0f and %.0f (try about %.0f)" % (
                        top_alone, low_sure, (top_alone * low_sure) ** 0.5))
                else:
                    self.say("Likely-false beeps are as loud as real ones (%.0f vs %.0f): loudness alone cannot "
                             "separate them." % (top_alone, low_sure))
        if bad:
            reasons = {}
            for e in bad:
                for w in (e["why"] or ["?"]):
                    reasons[w] = reasons.get(w, 0) + 1
            self.say("Why sounds were NOT beeps: " + ", ".join("%s %d" % kv for kv in sorted(
                reasons.items(), key=lambda kv: -kv[1])))
            self.say("  loudest not-a-beep: rms %.0f" % max(e["rms"] for e in bad))
        self.say("Files: " + self.log.name.rsplit(".", 1)[0] + "*")
        self.say("=" * 78)
        for f in (self.log, self.ev_csv, self.row_csv):
            f.close()
        self.seclog.close()


def report(path=None, min_rms=None):
    """Print the summary from the saved events and 10-second files (works while beepwatch is still running)."""
    import glob
    data = os.path.join(HERE, "data")
    if not path or path == "latest":
        found = sorted(glob.glob(os.path.join(data, "beepwatch_*_events.csv")), key=os.path.getmtime)
        if not found:
            sys.exit("No beepwatch_*_events.csv in %s yet." % data)
        path = found[-1]
    with open(path, newline="") as f:
        ev = list(csv.DictReader(f))
    rows = []
    try:
        with open(path.replace("_events.csv", "_10s.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
    except OSError:
        pass
    num = lambda r, k: float(r[k]) if r.get(k) not in (None, "") else None
    if min_rms is not None:
        # judge again with another audio.min_rms: only that one rule changes, the gaps are measured again
        secs = lambda lab: (lambda p: p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0))(
            [0] * (3 - len(lab.split(":"))) + [int(v) for v in lab.split(":")]) if len(lab.split(":")) == 3 else \
            int(lab.split(":")[0]) * 60 + int(lab.split(":")[1])
        prev, day = None, 0
        for r in ev:
            why = [w for w in (r["reasons"].split("; ") if r["reasons"] else []) if w != "below min_rms"]
            if num(r, "rms") < min_rms:
                why.append("below min_rms")
            r["reasons"], r["verdict"], r["gap_s"] = "; ".join(why), ("BEEP" if not why else "no"), ""
            if r["verdict"] == "BEEP":
                t = secs(r["time"]) + day
                if prev is not None and t < prev:
                    day, t = day + 86400, t + 86400
                r["gap_s"] = "" if prev is None else str(t - prev)
                prev = t
        print("(judged again with min_rms = %g)" % min_rms)
    beeps = [r for r in ev if r["verdict"] == "BEEP"]
    bad = [r for r in ev if r["verdict"] != "BEEP"]
    print("REPORT from %s" % os.path.basename(path))
    if rows:
        m = [num(r, "rms_mean") for r in rows]
        print("Listened about %.1f minutes (%d ten-second lines). Noise (10 s averages): lowest %.0f, median %.0f, highest %.0f" % (
            len(rows) / 6.0, len(rows), min(m), statistics.median(m), max(m)))
        print("  quietest-room floor: %.0f to %.0f" % (min(num(r, "floor") for r in rows), max(num(r, "floor") for r in rows)))
    print("Sound events: %d   beeps: %d   not beeps: %d" % (len(ev), len(beeps), len(bad)))
    if beeps:
        rs = sorted(num(r, "rms") for r in beeps)
        print("Beep-like: length %.2f-%.2f s, pitch start %d-%d Hz, end %d-%d Hz" % (
            min(num(r, "length_s") for r in beeps), max(num(r, "length_s") for r in beeps),
            min(num(r, "pitch_start_hz") for r in beeps), max(num(r, "pitch_start_hz") for r in beeps),
            min(num(r, "pitch_end_hz") for r in beeps), max(num(r, "pitch_end_hz") for r in beeps)))
        print("  loudness (rms): lowest %.0f, median %.0f, highest %.0f; times the noise %.0f to %.0f" % (
            rs[0], statistics.median(rs), rs[-1], min(num(r, "times_floor") for r in beeps),
            max(num(r, "times_floor") for r in beeps)))
        gaps = [num(r, "gap_s") for r in beeps if num(r, "gap_s") is not None]
        if gaps:
            near = [g for g in gaps if 9 <= g <= 11]
            print("  gaps between beeps: %d, shortest %.1f s, median %.1f s, longest %.1f s; 9-11 s gaps: %d of %d" % (
                len(gaps), min(gaps), statistics.median(gaps), max(gaps), len(near), len(gaps)))
            hist = {}
            for g in gaps:
                key = "<5 s" if g < 5 else "5-9 s" if g < 9 else "9-11 s" if g <= 11 else "11-60 s" if g <= 60 else ">60 s (new burst)"
                hist[key] = hist.get(key, 0) + 1
            print("  gap sizes: " + ", ".join("%s: %d" % kv for kv in hist.items()))
        okg = lambda g: g is not None and 9 <= g <= 11
        sure = [r for i, r in enumerate(beeps) if okg(num(r, "gap_s")) or (i + 1 < len(beeps) and okg(num(beeps[i + 1], "gap_s")))]
        alone = [r for r in beeps if r not in sure]
        print("Rhythm check: %d beeps have a 9-11 s neighbour (likely real), %d are alone (likely false)" % (len(sure), len(alone)))
        if sure:
            print("  likely real: rms %.0f to %.0f" % (min(num(r, "rms") for r in sure), max(num(r, "rms") for r in sure)))
        if alone:
            print("  likely false: rms %.0f to %.0f" % (min(num(r, "rms") for r in alone), max(num(r, "rms") for r in alone)))
        if sure and alone:
            top, low = max(num(r, "rms") for r in alone), min(num(r, "rms") for r in sure)
            print(("Idea for audio.min_rms: between %.0f and %.0f (try about %.0f)" % (top, low, (top * low) ** 0.5)) if top < low else
                  "Likely-false beeps are as loud as real ones (%.0f vs %.0f): loudness alone cannot separate them." % (top, low))
    if bad:
        why = {}
        for r in bad:
            for w in (r["reasons"].split("; ") if r["reasons"] else ["?"]):
                why[w] = why.get(w, 0) + 1
        print("Why sounds were NOT beeps: " + ", ".join("%s %d" % kv for kv in sorted(why.items(), key=lambda kv: -kv[1])))
        print("  loudest not-a-beep: rms %.0f" % max(num(r, "rms") for r in bad))
    if min_rms is not None and beeps:
        print("Beeps with this min_rms (time, length, pitch, rms, gap to the previous beep):")
        for r in beeps[:40]:
            print("  %s %.2f s %s->%s Hz rms %s gap %s" % (r["time"], num(r, "length_s"), r["pitch_start_hz"],
                                                           r["pitch_end_hz"], r["rms"], r["gap_s"] or "-"))
        if len(beeps) > 40:
            print("  ... %d more" % (len(beeps) - 40))
    print("Last 10 events:")
    for r in ev[-10:]:
        print("  %s %.2f s %s->%s Hz rms %s => %s %s" % (r["time"], num(r, "length_s"), r["pitch_start_hz"], r["pitch_end_hz"],
                                                         r["rms"], r["verdict"], r["reasons"]))


def main():
    ap = argparse.ArgumentParser(description="Show what the microphone hears, every 10 seconds, with beep verdicts.")
    ap.add_argument("minutes", nargs="?", type=float, default=120, help="how long to listen (0 = until you stop it)")
    ap.add_argument("--device", help="sound device (default: audio.device from aedmon_config.json)")
    ap.add_argument("--file", help="analyse a recording instead of listening")
    ap.add_argument("--report", nargs="?", const="latest", metavar="EVENTS_CSV",
                    help="print the summary so far from the saved files (newest run unless a file is given) and exit")
    ap.add_argument("--min-rms", type=float, help="with --report: judge the saved events again with this audio.min_rms")
    ap.add_argument("--quiet", action="store_true", help="no screen output (for the background); files are still written")
    ap.add_argument("--keep-days", type=int, default=7, help="delete beepwatch/beepsec files older than this (default 7)")
    args = ap.parse_args()
    if args.report:
        return report(args.report, args.min_rms)
    cfg = load_audio_cfg()
    if args.device:
        cfg["device"] = args.device
    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    base = os.path.join(HERE, "data", "beepwatch_" + time.strftime("%Y%m%d-%H%M%S"))
    if not args.file:
        try:
            os.nice(10)                       # never take CPU from the monitor
        except OSError:
            pass
    seclog = SecLog(os.path.join(HERE, "data", "beepsec"), args.keep_days,
                    fixed_path=(base + "_sec.csv") if args.file else None)
    w = Watcher(cfg, live=not args.file, out_base=base, minutes=args.minutes, seclog=seclog, quiet=args.quiet)
    w.say("beepwatch: %s | band %d-%d Hz | rise >= %d Hz | length <= %.2f s | tone >= %.1f | louder than noise x%.1f | min_rms %s" % (
        args.file or cfg["device"], w.lo, w.hi, cfg["sweep"], cfg["max_len"], 0.7 * cfg["snr"], cfg["loud_x"], cfg["min_rms"]))
    w.say("Each line = 10 seconds. rms = loudness, peak = loudest single sample, floor = learned noise level.")
    w.say("One line per second goes to data/beepsec/ (new file each day, old ones deleted after %d days)." % args.keep_days)
    w.say("Stop any time with Ctrl+C: the summary is printed then.")
    w.say()
    source = chunks_from_file(args.file) if args.file else chunks_from_mic(cfg["device"])
    limit = args.minutes * 60 if args.minutes else None
    try:
        for piece in source:
            w.feed(piece)
            if STOP or (limit and w.t >= limit):
                break
    finally:
        w.summary()


if __name__ == "__main__":
    main()
