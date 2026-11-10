#!/usr/bin/env python3
"""
Beep calibration for the AED monitor: measures what the AED's beep really sounds like and
computes the detector settings from it.

    sudo systemctl stop aed-monitor           # the microphone can only be used by one program
    python3 beepcal.py                        # listen for 3 minutes (AED must be beeping, microphone close)
    python3 beepcal.py 5                      # listen for 5 minutes
    python3 beepcal.py --file day.wav         # analyse an existing recording (WAV, mono) instead
    python3 beepcal.py --write                # also save the settings into aedmon_config.json
    sudo systemctl start aed-monitor          # then restart the monitor to use them

What it does: records the microphone, finds loud narrow tones (candidate beeps), finds the one
that repeats at a regular interval (the AED beep), and measures its pitch (start and end of a
rising chirp), length, loudness above the noise and rhythm. From that it proposes the audio
settings (frequency band, strength, rise, loudness, longest beep) and estimates how many
false beeps per hour those settings would give. The list of events is saved as a CSV file in data/.
Needs python3-numpy and alsa-utils.
"""
import argparse
import csv
import json
import os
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
WIN = 0.05                      # seconds per analysis window
MONITOR_MAX_HZ = 3900           # the monitor listens at 8 kHz and can use pitches up to this


def record(device, rate, seconds):
    cmd = ["arecord", "-q", "-D", device, "-f", "S16_LE", "-r", str(rate), "-c", "1",
           "-d", str(int(seconds)), "-t", "raw"]
    print("Listening for %d s ... keep the AED beeping next to the microphone." % seconds)
    try:
        out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=seconds + 30)
    except FileNotFoundError:
        sys.exit("arecord is missing: sudo apt install -y alsa-utils")
    except subprocess.TimeoutExpired:
        sys.exit("The microphone did not answer.")
    if out.returncode != 0 or not out.stdout:
        sys.exit("Could not record from '%s': %s" % (device, out.stderr.decode(errors="replace").strip()[:200]))
    return np.frombuffer(out.stdout, dtype="<i2").astype(np.float64), rate


def load_wav(path):
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            sys.exit("Only 16-bit WAV files are supported.")
        ch, rate = w.getnchannels(), w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64)
    if ch > 1:
        x = x[::ch]
    return x, rate


def analyse(x, rate, lo=800, hi=None):
    """Return (floor_rms, events). An event is a run of windows with a narrow loud tone."""
    n = int(rate * WIN)
    hi = hi or min(rate // 2 - 100, 7500)
    hann = np.hanning(n)
    nwin = len(x) // n
    if nwin < 20:
        sys.exit("Too little sound to analyse (need at least a few seconds).")
    w = x[:nwin * n].reshape(nwin, n)
    w = w - w.mean(axis=1, keepdims=True)
    rms = np.sqrt((w * w).mean(axis=1))
    floor = float(np.median(rms))
    k0, k1 = int(lo * n / rate), int(hi * n / rate) + 1
    sp = np.abs(np.fft.rfft(w * hann, axis=1)) ** 2
    band = sp[:, k0:k1]
    bg = band[:20].mean(axis=0) + 1e-9
    cand, ratio, pk = np.zeros(nwin, bool), np.zeros(nwin), np.zeros(nwin)
    for i in range(nwin):
        k = int(np.argmax(band[i]))
        a0, a1 = max(k - 2, 0), k + 3
        ratio[i] = band[i, a0:a1].sum() / (bg[a0:a1].sum() + 1e-9)
        pk[i] = (k0 + k) * rate / n
        cand[i] = ratio[i] >= 5 and rms[i] >= 1.5 * floor
        if not cand[i]:
            bg = 0.97 * bg + 0.03 * band[i]
    events, i = [], 0
    while i < nwin:
        if not cand[i]:
            i += 1
            continue
        j = i
        while j + 1 < nwin and (cand[j + 1] or (j + 2 < nwin and cand[j + 2])):
            j += 1
        idx = [m for m in range(i, j + 1) if cand[m]]
        best = max(idx, key=lambda m: ratio[m])
        pad = np.abs(np.fft.rfft(w[best] * hann, 8 * n)) ** 2
        f = np.arange(len(pad)) * rate / (8 * n)
        mk = (f >= lo) & (f <= hi)
        fine = float(f[mk][int(np.argmax(pad[mk]))])
        events.append({"t": i * WIN, "dur": (idx[-1] - idx[0] + 1) * WIN, "f_first": float(pk[idx[0]]),
                       "f_last": float(pk[idx[-1]]), "f_peak": fine, "rms": float(rms[best]),
                       "loud": float(rms[best] / floor) if floor else 0.0, "ratio": float(ratio[best])})
        i = j + 1
    return floor, events


def find_period(events):
    """The beep is the set of events that repeat at a regular interval. Returns (period, members)."""
    if len(events) < 4:
        return None, []
    t = np.array([e["t"] for e in events])
    diffs = []
    for a in range(len(t)):
        for b in range(a + 1, len(t)):
            d = t[b] - t[a]
            if d > 150:
                break
            if d >= 0.5:
                diffs.append(d)
    if not diffs:
        return None, []
    diffs = np.array(diffs)
    hist, edges = np.histogram(diffs, bins=np.arange(0.5, 150.2, 0.2))
    p0 = (edges[int(np.argmax(hist))] + edges[int(np.argmax(hist)) + 1]) / 2
    near = diffs[np.abs(diffs - p0) <= 0.3]
    period = float(np.median(near)) if len(near) else float(p0)
    best = []
    for e in events:
        mem = [x for x in events
               if abs((x["t"] - e["t"]) / period - round((x["t"] - e["t"]) / period)) * period <= 0.3]
        if len(mem) > len(best):
            best = mem
    return period, best


def pct(v, p):
    return float(np.percentile(v, p))


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def passes(e, s):
    rise = e["f_last"] - e["f_first"]
    return (e["ratio"] >= s["snr"] and e["loud"] >= s["loud_x"] and e["dur"] <= s["max_len"]
            and (not s["sweep"] or rise >= s["sweep"]) and s["freq_min"] <= e["f_peak"] <= s["freq_max"])


def main():
    ap = argparse.ArgumentParser(description="Calibrate the beep detector on the real AED beep")
    ap.add_argument("minutes", nargs="?", type=float, default=3, help="minutes to listen (default 3)")
    ap.add_argument("--device", default="plughw:1,0")
    ap.add_argument("--rate", type=int, default=16000, help="sample rate for listening (default 16000)")
    ap.add_argument("--file", help="analyse a WAV recording instead of listening")
    ap.add_argument("--write", action="store_true", help="save the settings into aedmon_config.json")
    a = ap.parse_args()

    if a.file:
        x, rate = load_wav(a.file)
    else:
        try:
            busy = subprocess.run(["systemctl", "is-active", "--quiet", "aed-monitor"]).returncode == 0
        except FileNotFoundError:
            busy = False
        if busy:
            sys.exit("The monitor is using the microphone. Stop it first:\n  sudo systemctl stop aed-monitor\n"
                     "and start it again afterwards:\n  sudo systemctl start aed-monitor")
        x, rate = record(a.device, a.rate, a.minutes * 60)
    total = len(x) / rate
    floor, events = analyse(x, rate)
    print("\nRecording: %d s at %d Hz.  Noise level (rms): %d.  Loud tone events found: %d" % (
        total, rate, floor, len(events)))

    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(HERE, "data", "beepcal_%s.csv" % stamp)
    with open(path, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["second", "length_s", "pitch_start_hz", "pitch_end_hz", "pitch_peak_hz", "loudness_rms",
                     "times_noise", "strength"])
        for e in events:
            wr.writerow([round(e["t"], 2), round(e["dur"], 2), round(e["f_first"]), round(e["f_last"]),
                         round(e["f_peak"]), round(e["rms"]), round(e["loud"], 1), round(e["ratio"], 1)])
    print("Event list saved: %s" % path)

    period, mem = find_period(events)
    cover = len(mem) / max(1, total / period) if period else 0
    if not period or len(mem) < 4 or cover < 0.25:
        print("\nNo regular beep found.")
        print("Check: is the AED beeping during the recording (it beeps in bursts, then is silent for about 30 minutes)?")
        print("Is the microphone a few centimetres from the AED beeper? Is the gain about 25% "
              "(amixer -c 1 sset 'Mic' 25%)? Then run this again, or listen longer (python3 beepcal.py 10).")
        for e in events[:8]:
            print("  at %6.1f s  %.2f s  %4d -> %4d Hz  %5.1fx noise  strength %.1f" % (
                e["t"], e["dur"], e["f_first"], e["f_last"], e["loud"], e["ratio"]))
        return
    others = [e for e in events if e not in mem]
    ff, fl = [e["f_first"] for e in mem], [e["f_last"] for e in mem]
    fp, dur = [e["f_peak"] for e in mem], [e["dur"] for e in mem]
    rise = [e["f_last"] - e["f_first"] for e in mem]
    loud, ratio = [e["loud"] for e in mem], [e["ratio"] for e in mem]
    gaps = [b["t"] - a["t"] for a, b in zip(mem, mem[1:])]
    print("\nTHE AED BEEP (%d beeps found, %d%% of the expected ones):" % (len(mem), round(100 * min(1, cover))))
    print("  repeats every      %.1f s   (gaps %.1f to %.1f s)" % (period, min(gaps), max(gaps)))
    print("  length             %.2f s   (up to %.2f s)" % (statistics.median(dur), max(dur)))
    print("  pitch              %d Hz at the start -> %d Hz at the end   (loudest part %d Hz)" % (
        statistics.median(ff), statistics.median(fl), statistics.median(fp)))
    print("  loudness           %.1fx the noise (weakest %.1fx)" % (statistics.median(loud), min(loud)))
    print("  tone strength      %.1f (weakest %.1f)" % (statistics.median(ratio), min(ratio)))
    print("  other loud sounds  %d (not on the beat: voices, clicks, noise)" % len(others))

    lowest, highest = min(ff + fl + fp), max(ff + fl + fp)
    s = {"freq_min": int(clamp(round((lowest - 300) / 50) * 50, 200, 3800)),
         "freq_max": int(clamp(round((highest + 300) / 50) * 50, 400, MONITOR_MAX_HZ)),
         "snr": round(clamp(0.8 * pct(ratio, 10), 3, 30), 1),
         "loud_x": round(clamp(0.7 * pct(loud, 10), 1.5, 20), 1),
         "sweep": int(round(clamp(0.5 * pct(rise, 10), 200, 1500) / 50) * 50) if statistics.median(rise) >= 400 else 0,
         "max_len": round(clamp(1.5 * max(dur), 0.3, 3.0), 1)}
    s["freq_max"] = max(s["freq_max"], s["freq_min"] + 200)
    false = sum(1 for e in others if passes(e, s))
    print("\nPROPOSED SETTINGS (audio):")
    for k in ("freq_min", "freq_max", "snr", "sweep", "loud_x", "max_len"):
        print("  %-9s %s" % (k, s[k]))
    print("  expected false beeps with these settings: about %.1f per hour (%d in this recording)" % (
        false * 3600.0 / total, false))
    miss = sum(1 for e in mem if not passes(e, s))
    print("  real beeps these settings would miss in this recording: %d of %d" % (miss, len(mem)))
    if highest > MONITOR_MAX_HZ - 100:
        print("  WARNING: the beep reaches %d Hz. The monitor listens up to %d Hz, so it may not hear it." % (
            highest, MONITOR_MAX_HZ))
    if a.write:
        try:
            with open(CONFIG) as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            sys.exit("aedmon_config.json was not found, nothing saved.")
        cfg.setdefault("audio", {}).update(s)
        tmp = CONFIG + ".tmp"
        with open(tmp, "w") as f:
            json.dump(cfg, f, indent=2)
        os.replace(tmp, CONFIG)
        print("\nSaved into aedmon_config.json. Start the monitor to use them:  sudo systemctl start aed-monitor")
    else:
        print("\nTo save these settings run it again with --write (or paste the lines above to me).")


if __name__ == "__main__":
    main()
