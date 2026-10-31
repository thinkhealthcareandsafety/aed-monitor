#!/usr/bin/env python3
"""
AED Monitor - Think Health Care and Safety
==========================================

Watches the Active Status Indicator (ASI) of a Defibtech Lifeline AED
(DDU-100 / DDU-120 family) with a Raspberry Pi camera mounted above the
handle, optionally listens for warning beeps, records everything and sends
alerts. Includes a web dashboard with live video.

How a Defibtech shows its state (from the Defibtech user manuals, and
measured on a real DDU-100: flash ~35-70 ms long, every ~5 s):
  * short GREEN flash every few seconds   -> passed self-test, ready
  * short RED flash (+ periodic beep)     -> needs attention: battery low or
                                             expired, pads, failed self-test
  * RED on continuously                    -> error, service required
  * no flash at all                        -> battery pack removed, 9 V status
                                             battery flat, AED missing/defective
  * light on continuously                  -> AED switched on (in use / test)

Because the flash is so short, the camera runs at 25 frames/s in raw YUV
(no JPEG work on the Pi) and every frame is analysed for a brightness jump
inside the box, then the colour of the jump is read.

One file, no OpenCV / numpy. Needs:  python3, python3-pil, rpicam-apps
(and alsa-utils for the optional microphone).

    python3 aedmon.py                     run (the dashboard is off until you ask for it)
    python3 aedmon.py --demo              simulated AED, no camera needed
    python3 aedmon.py --dashboard         switch the dashboard on for 30 minutes (off, always, or N minutes)
    python3 aedmon.py --show-password     print the dashboard password
    python3 aedmon.py --update            install the newest version from GitHub
    python3 aedmon.py --rollback          go back to the version before the last update
    sudo python3 aedmon.py --install-service   start automatically on boot

Open the dashboard at  http://<pi-address>:8080
"""
import argparse
import base64
import collections
import copy
import fcntl
import hmac
import io
import json
import logging
import logging.handlers
import math
import os
import queue
import re
import secrets
import shutil
import smtplib
import socket
import sqlite3
import statistics
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from PIL import Image, ImageChops, ImageDraw
except ImportError:
    sys.exit("Pillow is missing. Install it with:  sudo apt install -y python3-pil")

VERSION = "3.5.0"
HERE = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger("aedmon")
mono = time.monotonic   # for durations: immune to clock jumps (the Pi has no RTC)

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "site": {"name": "AED 1", "location": ""},
    "camera": {
        "format": "yuv",          # yuv (fast, recommended) or mjpeg (fallback)
        "width": 640, "height": 480,
        "fps": 25,                # the status flash lasts only ~50 ms
        "ev": -1.0,               # darker picture keeps the flash colour readable
        "shutter": 0,             # microseconds, 0 = automatic
        "flip": True,             # camera mounted upside down
        "crop": [0.0, 0.0, 1.0, 1.0],  # digital zoom on the sensor (Zoom button)
        "quality": 80,            # JPEG quality of the live view
    },
    "detection": {
        "roi": None,              # [x, y, w, h] box around the status window
        "flash_delta": 35,        # brightness jump (0-255) that counts as a flash
        "min_sat": 0.5,           # colour strength 0-1 to call red/green (measured: lit LED > 0.5)
        "min_bright": 160,        # 0-255: a lit LED is >= 170; the dark window and skin stay below
        "min_frac": 0.03,         # share of box that must light up
        "flash_timeout": 30,      # detection window: no green flash for 30 s = problem (6 x 5 s)
        "steady_seconds": 3,      # light on this long = steady (not a flash)
        "period_min": 2.0,        # normal flash period range (s)
        "period_max": 10.0,
        "confirm_seconds": 20,    # a new status must last this long
        "find_seconds": 30,       # auto-find duration (catches ~6 flashes)
        "auto_refind": True,      # search again if the flash is lost
        "refind_after": 60,       # seconds of "no flash" before searching
    },
    "audio": {"enabled": False, "device": "default", "freq_min": 1000,
              "freq_max": 3800, "tone_ratio": 0.5, "min_rms": 300,
              "beeps_for_alert": 2},
    "alerts": {
        "min_level": "warning",   # warning or critical
        "repeat_hours": 4,        # remind while the problem continues (0 = never)
        "send_recovery": True,
        "heartbeat_hour": 9,      # daily "still running" message (-1 = off)
        "max_per_hour": 10,       # flood protection
        "ping_url": "",           # dead-man's switch, e.g. healthchecks.io
        "telegram": {"enabled": False, "token": "", "chat_id": ""},
        "whatsapp": {"enabled": False, "phone": "", "apikey": ""},
        "email": {"enabled": False, "host": "", "port": 587, "tls": True,
                  "user": "", "password": "", "sender": "", "to": ""},
        "webhook": {"enabled": False, "url": ""},
    },
    "web": {"host": "", "port": 8080, "password": "",    # host "" = all IPv4 + IPv6 addresses
            "on_demand": True},       # dashboard only after: python3 aedmon.py --dashboard
    "storage": {"retention_days": 90, "max_snapshots": 300},
}
RANGES = {
    "camera.width": (320, 1920), "camera.height": (240, 1080), "camera.fps": (5, 40),
    "camera.ev": (-8, 8), "camera.shutter": (0, 100000), "camera.quality": (30, 95),
    "detection.flash_delta": (8, 200), "detection.min_sat": (0.05, 1.0),
    "detection.min_bright": (0, 255), "detection.min_frac": (0.005, 0.9),
    "detection.flash_timeout": (6, 600), "detection.steady_seconds": (1, 60),
    "detection.period_min": (0.5, 60), "detection.period_max": (1, 120),
    "detection.confirm_seconds": (0, 600), "detection.find_seconds": (6, 120),
    "detection.refind_after": (10, 3600),
    "audio.freq_min": (200, 3900), "audio.freq_max": (200, 3900),
    "audio.tone_ratio": (0.05, 1), "audio.min_rms": (1, 30000),
    "audio.beeps_for_alert": (1, 100),
    "alerts.repeat_hours": (0, 168), "alerts.heartbeat_hour": (-1, 23),
    "alerts.max_per_hour": (1, 120), "alerts.email.port": (1, 65535),
    "web.port": (1024, 65535), "storage.retention_days": (1, 3650),
    "storage.max_snapshots": (10, 20000),
}
SECRET_KEYS = {"token", "apikey", "password"}
SECRET_MASK = "__set__"

# status -> (level, title, help text)
STATUS = {
    "STARTING": ("info", "Starting", "Watching for the status flash."),
    "FINDING": ("info", "Locating light", "Searching the picture for the flashing status window."),
    "NO_ROI": ("warning", "Light not located", "Use Auto-find or adjust the box around the status window."),
    "READY": ("ok", "Ready", "Green flash: the AED passed its self-test and is ready for use."),
    "ATTENTION": ("critical", "AED needs attention",
                  "Red flash: battery low or expired, pads expired or missing, or a self-test failed. "
                  "Switch the AED on and listen to its voice prompt."),
    "SERVICE": ("critical", "Service required",
                "Red light on continuously: the AED found an internal error."),
    "IN_USE": ("critical", "AED switched on",
               "The status light is on continuously: the AED is on, in use or being tested."),
    "DARK": ("critical", "No status flash",
             "No flash seen: battery pack removed, 9 V status battery flat, AED missing or defective."),
    "IRREGULAR": ("warning", "Irregular flashing", "The flash rhythm is not normal."),
    "UNCLEAR": ("warning", "Flash colour unclear",
                "A flash is seen but its colour cannot be read. Adjust the box, focus or exposure."),
    "OVEREXPOSED": ("warning", "Picture too bright", "Lower the exposure or re-aim the camera."),
    "BEEPING": ("critical", "AED beeping", "Repeated warning beeps heard."),
    "CAMERA_ERROR": ("critical", "Camera error", "No new pictures from the camera."),
}
LEVEL_RANK = {"ok": 0, "info": 1, "warning": 2, "critical": 3}
QUICK_STATUS = {"STARTING", "FINDING", "NO_ROI"}


def clamp_path(path, v):
    r = RANGES.get(path)
    if r and isinstance(v, (int, float)) and not isinstance(v, bool):
        v = min(max(v, r[0]), r[1])
    return v


def coerce(value, ref):
    """Convert value to the type of the default ref."""
    try:
        if isinstance(ref, bool):
            return value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
        if isinstance(ref, int):
            return int(float(value))
        if isinstance(ref, float):
            f = float(value)
            return f if math.isfinite(f) else ref
        if isinstance(ref, str):
            return str(value)[:500]
        if isinstance(ref, list):
            if isinstance(value, list) and len(value) == len(ref):
                return [coerce(v, r) for v, r in zip(value, ref)]
            return ref
    except (TypeError, ValueError, OverflowError):
        return ref
    return value


def deep_merge(base, over, path=""):
    out = copy.deepcopy(base)
    if not isinstance(over, dict):
        return out
    for k, v in over.items():
        if k not in out:
            continue
        p = path + k
        if isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v, p + ".")
        elif k == "roi":
            out[k] = valid_roi(v)
        elif k == "crop":
            out[k] = valid_crop(v)
        elif k == "format":
            out[k] = v if v in ("yuv", "mjpeg") else out[k]
        else:
            out[k] = clamp_path(p, coerce(v, out[k]))
    if path == "alerts." and out.get("min_level") not in ("warning", "critical"):
        out["min_level"] = "warning"
    return out


def valid_roi(v):
    try:
        x, y, w, h = [float(a) for a in v]
        if not all(math.isfinite(a) for a in (x, y, w, h)):
            return None
    except (TypeError, ValueError):
        return None
    x, y = min(max(x, 0.0), 0.98), min(max(y, 0.0), 0.98)
    w, h = min(max(w, 0.01), 1.0 - x), min(max(h, 0.01), 1.0 - y)
    return [round(x, 4), round(y, 4), round(w, 4), round(h, 4)]


def valid_crop(v):
    r = valid_roi(v)
    if not r or r[2] < 0.1 or r[3] < 0.1:
        return [0.0, 0.0, 1.0, 1.0]
    return r


def masked(cfg):
    out = copy.deepcopy(cfg)

    def walk(d):
        for k, v in d.items():
            if isinstance(v, dict):
                walk(v)
            elif k in SECRET_KEYS and v:
                d[k] = SECRET_MASK
    walk(out)
    return out


def unmask(new, old):
    if not isinstance(new, dict):
        return {}
    for k, v in list(new.items()):
        if isinstance(v, dict) and isinstance(old.get(k), dict):
            unmask(v, old[k])
        elif k in SECRET_KEYS and v == SECRET_MASK:
            new[k] = old.get(k, "")
    return new


def secret_values(cfg):
    out = []

    def walk(d):
        for k, v in d.items():
            if isinstance(v, dict):
                walk(v)
            elif k in SECRET_KEYS and isinstance(v, str) and len(v) >= 4:
                out.append(v)
    walk(cfg)
    return out


def fmt_dur(s):
    s = int(max(s, 0))
    if s < 60:
        return "%d s" % s
    if s < 3600:
        return "%d min" % (s // 60)
    if s < 86400:
        return "%d h %d min" % (s // 3600, s % 3600 // 60)
    return "%d d %d h" % (s // 86400, s % 86400 // 3600)


def sd_notify(msg):
    """Tell systemd we are alive (used by the watchdog). No-op outside systemd."""
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.connect(addr)
            s.sendall(msg.encode())
    except OSError:
        pass


# --------------------------------------------------------------------------
# Storage
# --------------------------------------------------------------------------
class Store:
    def __init__(self, path):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY, ts REAL, level TEXT, status TEXT,
                message TEXT, snapshot TEXT);
            CREATE TABLE IF NOT EXISTS minutes(
                ts REAL PRIMARY KEY, status TEXT, green REAL, red REAL,
                bright REAL, period REAL, beeps INTEGER);
            CREATE INDEX IF NOT EXISTS events_ts ON events(ts);
        """)
        self.db.commit()

    def _run(self, sql, args=(), fetch=False):
        with self.lock:
            try:
                cur = self.db.execute(sql, args)
                if fetch:
                    return cur.fetchall()
                self.db.commit()
            except sqlite3.Error as e:      # disk full, corrupt file ...
                log.error("database error: %s", e)
                return [] if fetch else None

    def event(self, level, status, message, snapshot=""):
        self._run("INSERT INTO events(ts,level,status,message,snapshot) VALUES(?,?,?,?,?)",
                  (time.time(), level, status, message, snapshot))

    def minute(self, ts, status, green, red, bright, period, beeps):
        self._run("INSERT OR REPLACE INTO minutes VALUES(?,?,?,?,?,?,?)",
                  (ts, status, green, red, bright, period, beeps))

    def events(self, limit=100):
        rows = self._run("SELECT ts,level,status,message,snapshot FROM events "
                         "ORDER BY ts DESC LIMIT ?", (limit,), fetch=True)
        return [dict(zip(("ts", "level", "status", "message", "snapshot"), r)) for r in rows]

    def minutes(self, since):
        rows = self._run("SELECT ts,status,green,red,period FROM minutes WHERE ts>=? ORDER BY ts",
                         (since,), fetch=True)
        return [list(r) for r in rows]

    def ready_share(self, since):
        rows = self._run("SELECT status, COUNT(*) FROM minutes WHERE ts>=? GROUP BY status",
                         (since,), fetch=True)
        total = sum(n for _, n in rows)
        return (sum(n for s, n in rows if s == "READY") / total) if total else None

    def purge(self, days):
        cutoff = time.time() - days * 86400
        self._run("DELETE FROM events WHERE ts<?", (cutoff,))
        self._run("DELETE FROM minutes WHERE ts<?", (cutoff,))


# --------------------------------------------------------------------------
# Alerts
# --------------------------------------------------------------------------
def http_request(url, data=None, headers=None, timeout=20):
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("URL must start with http:// or https://")
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(500)


def multipart(fields, files):
    boundary = "aedmon" + secrets.token_hex(12)
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                   % (boundary, k, v)).encode())
    for k, (name, data, ctype) in files.items():
        out.write(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
                   "Content-Type: %s\r\n\r\n" % (boundary, k, name, ctype)).encode())
        out.write(data + b"\r\n")
    out.write(("--%s--\r\n" % boundary).encode())
    return out.getvalue(), "multipart/form-data; boundary=" + boundary


class Alerter:
    RETRY = (5, 30, 120, 600)      # keeps trying for ~12 minutes (Wi-Fi drop-outs)

    def __init__(self, monitor):
        self.m = monitor
        self.q = queue.Queue(maxsize=200)
        self.active = None          # status we last alerted about
        self.last_alert = 0.0       # monotonic
        self.last_heartbeat_day = None
        self.sent_times = collections.deque()
        self.suppressed = 0
        self.notice_times = {}
        self.results = collections.deque(maxlen=20)
        threading.Thread(target=self._worker, name="alerts", daemon=True).start()

    def channels(self):
        a = self.m.cfg["alerts"]
        return [k for k in ("telegram", "whatsapp", "email", "webhook") if a[k]["enabled"]]

    def on_change(self, old, new, detail, snapshot):
        a = self.m.cfg["alerts"]
        level = STATUS[new][0]
        if LEVEL_RANK[level] >= LEVEL_RANK[a["min_level"]]:
            self.active, self.last_alert = new, mono()
            self.send(new, detail, snapshot, "ALERT")
        elif new == "READY" and self.active:
            if a["send_recovery"]:
                self.send(new, detail, snapshot, "RECOVERED")
            self.active = None

    def tick(self, now, status, detail):
        a = self.m.cfg["alerts"]
        if self.active and a["repeat_hours"] > 0 and now - self.last_alert >= a["repeat_hours"] * 3600:
            self.last_alert = now
            self.send(status, detail, None, "REMINDER")
        lt = time.localtime()
        if a["heartbeat_hour"] == lt.tm_hour and self.last_heartbeat_day != lt.tm_yday:
            self.last_heartbeat_day = lt.tm_yday
            self.send(status, detail, None, "DAILY CHECK")

    def send(self, status, detail, snapshot, kind):
        level, title, _ = STATUS[status]
        self.queue(kind, level, title, detail, snapshot, status)

    def notice(self, key, level, title, detail, cooldown=6 * 3600):
        now = mono()
        if now - self.notice_times.get(key, -1e9) < cooldown:
            return
        self.notice_times[key] = now
        self.queue("NOTICE", level, title, detail, None, key)

    def queue(self, kind, level, title, detail, snapshot, status):
        if not self.channels():
            return
        now = mono()
        while self.sent_times and now - self.sent_times[0] > 3600:
            self.sent_times.popleft()
        if len(self.sent_times) >= self.m.cfg["alerts"]["max_per_hour"] and kind != "TEST":
            self.suppressed += 1
            log.warning("alert flood protection: %s %s not sent", kind, title)
            return
        self.sent_times.append(now)
        if self.suppressed:
            detail += "\n(%d earlier alerts were held back by flood protection)" % self.suppressed
            self.suppressed = 0
        site = self.m.cfg["site"]
        icon = {"ok": "✅", "info": "ℹ️", "warning": "⚠️",
                "critical": "\U0001f6a8"}[level]
        where = site["name"] + (" - " + site["location"] if site["location"] else "")
        text = "%s %s: %s\n%s\n%s\n%s" % (icon, kind, title, detail, where,
                                          time.strftime("%d %b %Y %H:%M"))
        try:
            self.q.put_nowait({"status": status, "level": level, "kind": kind, "title": title,
                               "detail": detail, "site": site["name"],
                               "location": site["location"], "text": text,
                               "snapshot": snapshot, "ts": time.time()})
        except queue.Full:
            log.error("alert queue full, dropping %s", title)

    def _clean(self, err):
        for s in secret_values(self.m.cfg):
            err = err.replace(s, "***")
        return err[:200]

    def _worker(self):
        while True:
            msg = self.q.get()
            for ch in self.channels():
                ok, err = False, ""
                for attempt, wait in enumerate((0,) + self.RETRY):
                    time.sleep(wait)
                    try:
                        getattr(self, "_send_" + ch)(self.m.cfg["alerts"][ch], msg)
                        ok = True
                        break
                    except Exception as e:
                        err = self._clean(str(e))
                        log.warning("alert via %s failed (try %d): %s", ch, attempt + 1, err)
                self.results.appendleft({"ts": time.time(), "channel": ch, "ok": ok,
                                         "kind": msg["kind"], "error": err})
                if ok:
                    log.info("alert %s via %s: sent", msg["kind"], ch)
                else:
                    self.m.store.event("warning", "ALERT_FAILED",
                                       "Could not send %s alert via %s: %s" % (msg["kind"], ch, err))

    def _snap_bytes(self, msg):
        p = msg.get("snapshot")
        if p and os.path.exists(p):
            with open(p, "rb") as f:
                return f.read()
        return None

    def _send_telegram(self, c, msg):
        base = "https://api.telegram.org/bot%s/" % c["token"]
        img = self._snap_bytes(msg)
        if img:
            body, ctype = multipart({"chat_id": c["chat_id"], "caption": msg["text"][:1000]},
                                    {"photo": ("aed.jpg", img, "image/jpeg")})
            http_request(base + "sendPhoto", body, {"Content-Type": ctype})
        else:
            body = urllib.parse.urlencode({"chat_id": c["chat_id"], "text": msg["text"]}).encode()
            http_request(base + "sendMessage", body)

    def _send_whatsapp(self, c, msg):
        q = urllib.parse.urlencode({"phone": c["phone"], "text": msg["text"], "apikey": c["apikey"]})
        http_request("https://api.callmebot.com/whatsapp.php?" + q)

    def _send_webhook(self, c, msg):
        body = json.dumps({k: v for k, v in msg.items() if k != "snapshot"}).encode()
        http_request(c["url"], body, {"Content-Type": "application/json"})

    def _send_email(self, c, msg):
        em = EmailMessage()
        em["Subject"] = "[AED] %s: %s - %s" % (msg["kind"], msg["title"], msg["site"])
        em["From"] = c["sender"] or c["user"]
        em["To"] = c["to"]
        em.set_content(msg["text"])
        img = self._snap_bytes(msg)
        if img:
            em.add_attachment(img, maintype="image", subtype="jpeg", filename="aed.jpg")
        with smtplib.SMTP(c["host"], int(c["port"]), timeout=30) as s:
            if c["tls"]:
                s.starttls()
            if c["user"]:
                s.login(c["user"], c["password"])
            s.send_message(em)



# --------------------------------------------------------------------------
# Frames and frame sources
# --------------------------------------------------------------------------
class Frame:
    """One camera picture as Y (full size) + U, V (half size) planes."""
    __slots__ = ("t", "w", "h", "y", "u", "v", "jpeg")

    def __init__(self, t, w, h, y, u, v, jpeg=None):
        self.t, self.w, self.h, self.y, self.u, self.v, self.jpeg = t, w, h, y, u, v, jpeg


def planes_from_image(img):
    """PIL image -> (w, h, Y, U, V) with U/V at half resolution."""
    w, h = img.size
    w, h = w - w % 2, h - h % 2
    if img.size != (w, h):
        img = img.crop((0, 0, w, h))
    yy, cb, cr = img.convert("YCbCr").split()
    half = (w // 2, h // 2)
    return w, h, yy.tobytes(), cb.resize(half).tobytes(), cr.resize(half).tobytes()


def frame_to_jpeg(f, quality=80):
    if f.jpeg:
        return f.jpeg
    yy = Image.frombytes("L", (f.w, f.h), f.y)
    u = Image.frombytes("L", (f.w // 2, f.h // 2), f.u).resize((f.w, f.h))
    v = Image.frombytes("L", (f.w // 2, f.h // 2), f.v).resize((f.w, f.h))
    bio = io.BytesIO()
    Image.merge("YCbCr", (yy, u, v)).convert("RGB").save(bio, "JPEG", quality=quality)
    return bio.getvalue()


MAX_BUF = 8 * 1024 * 1024


def split_jpegs(stream, stop):
    buf = b""
    while not stop.is_set():
        chunk = stream.read(16384)
        if not chunk:
            return
        buf += chunk
        if len(buf) > MAX_BUF:          # garbage stream: never let memory grow
            log.warning("camera stream out of sync, resetting buffer")
            buf = b""
            continue
        while True:
            a = buf.find(b"\xff\xd8")
            b = buf.find(b"\xff\xd9", a + 2) if a >= 0 else -1
            if a < 0 or b < 0:
                if a > 0:
                    buf = buf[a:]
                break
            yield buf[a:b + 2]
            buf = buf[b + 2:]


def yuv_frames(stream, w, h, stop):
    y_size, c_size = w * h, (w // 2) * (h // 2)
    size = y_size + 2 * c_size
    while not stop.is_set():
        data = stream.read(size)
        if not data or len(data) < size:
            return
        yield Frame(mono(), w, h, data[:y_size], data[y_size:y_size + c_size], data[y_size + c_size:])


def mjpeg_frames(stream, stop):
    for j in split_jpegs(stream, stop):
        img = Image.open(io.BytesIO(j))
        img.draft("YCbCr", (img.width // 2, img.height // 2))
        w, h, yy, u, v = planes_from_image(img)
        yield Frame(mono(), w, h, yy, u, v, j)


DEMO_SCRIPT = (   # (seconds, what the simulated AED does)
    (70, "green"), (30, "red"), (15, "red_on"), (25, "off"), (15, "green_on"), (25, "green"))


def demo_frames(stop, fps=25):
    """Simulated Defibtech handle seen from above, cycling through its states."""
    W, H = 640, 480
    base = Image.new("RGB", (W, H), (70, 74, 80))
    d = ImageDraw.Draw(base)
    d.rounded_rectangle((90, 120, 560, 420), 60, fill=(228, 196, 20))       # yellow handle
    d.rounded_rectangle((150, 60, 490, 160), 40, fill=(45, 45, 48))         # grip
    d.rounded_rectangle((380, 250, 440, 280), 14, fill=(110, 92, 70))       # status window
    d.text((180, 330), "DEMO  defibtech LIFELINE", fill=(60, 50, 10))
    cycle = sum(s for s, _ in DEMO_SCRIPT)
    t0 = time.time()
    n = 0
    while not stop.is_set():
        t = (time.time() - t0) % cycle
        for secs, mode in DEMO_SCRIPT:
            if t < secs:
                break
            t -= secs
        flash = (t % 5.0) < 0.06
        colour = None
        if mode == "green" and flash or mode == "green_on":
            colour = (60, 255, 90)
        elif mode == "red" and flash or mode == "red_on":
            colour = (255, 40, 60)
        img = base.copy()
        dd = ImageDraw.Draw(img)
        if colour:
            dd.rounded_rectangle((380, 250, 440, 280), 14, fill=colour)
            dd.rounded_rectangle((398, 258, 424, 272), 7, fill=(255, 255, 255))
        dd.line([(0, 470 + n % 7), (W, 470 + n % 7)], fill=(90, 90, 90))   # sensor noise
        n += 1
        w, h, yy, u, v = planes_from_image(img)
        yield Frame(mono(), w, h, yy, u, v)
        time.sleep(1.0 / fps)


def pixel_colour(yv, u, v, min_sat, min_bright):
    """Return 'R', 'G', 'W' (white/overexposed) or None for one YUV sample."""
    r = yv + 1.402 * v
    g = yv - 0.344 * u - 0.714 * v
    b = yv + 1.772 * u
    mx = max(r, g, b)
    mn = min(r, g, b)
    if mx <= 0:
        return None
    sat = (mx - mn) / mx
    if yv >= 235 and sat < 0.25:
        return "W"
    if sat < min_sat or mx < min_bright:
        return None
    d = mx - mn
    if mx == r:
        hue = (60 * (g - b) / d) % 360
    elif mx == g:
        hue = 60 * (b - r) / d + 120
    else:
        hue = 60 * (r - g) / d + 240
    if hue < 15 or hue > 335:        # measured on a DDU-100: lit red ASI; skin/brown window excluded
        return "R"
    if 80 <= hue <= 170:
        return "G"
    return None


# --------------------------------------------------------------------------
# Monitor
# --------------------------------------------------------------------------
class Monitor:
    def __init__(self, cfg_path, data_dir, demo=False):
        self.cfg_path, self.data_dir, self.demo = cfg_path, data_dir, demo
        self.snap_dir = os.path.join(data_dir, "snapshots")
        os.makedirs(self.snap_dir, exist_ok=True)
        self.cfg = self.load_config()
        self.store = Store(os.path.join(data_dir, "aedmon.db"))
        self.lock = threading.RLock()
        self.frames = queue.Queue(maxsize=30)      # every frame is analysed
        self.latest = None                         # newest Frame (live view)
        self.flash_frame = None                    # last frame with a flash
        self.frame_t, self.frame_hash, self.frame_count = 0.0, None, 0
        self.dropped = 0
        self.jpeg_cond = threading.Condition()
        self.jpeg, self.jpeg_id = None, 0
        self.fps = 0.0
        self.started, self.started_wall = mono(), time.time()
        self.analyze_alive = mono()
        self.cam_restart = threading.Event()
        self.audio_restart = threading.Event()
        self.stream_lock = threading.Lock()
        self.web_off = threading.Event()         # set while the dashboard is switched off
        self.stream_clients = 0
        self.children = {}
        self.cam_kicked, self.cam_kicks = 0.0, 0
        self.updater = Updater(data_dir)
        self.alerter = Alerter(self)
        self._reset_detection()
        self.status, self.detail = "STARTING", STATUS["STARTING"][2]
        self.status_since, self.status_since_wall = mono(), time.time()
        self.cand, self.cand_since = "STARTING", mono()
        self.find_until, self.find_manual, self.find_acc = 0.0, False, None
        self.find_prev_roi, self.find_result, self.last_refind = None, "", -1e9
        self.beeps = collections.deque(maxlen=200)
        self.audio_rms, self.audio_tone = 0.0, None
        self.notices = {}
        self.system = {}
        self.minute_mark = int(time.time() // 60)
        self.purge_day = None
        self.last_health = self.last_ping = -1e9
        self.store.event("info", "STARTING", "Monitor started (v%s%s)" % (VERSION, ", demo" if demo else ""))

    # ---- config ----
    def load_config(self):
        data = {}
        if os.path.exists(self.cfg_path):
            try:
                with open(self.cfg_path) as f:
                    data = json.load(f)
            except (OSError, ValueError) as e:
                log.error("config %s unreadable (%s), using defaults", self.cfg_path, e)
                try:
                    shutil.copy(self.cfg_path, self.cfg_path + ".broken")
                except OSError:
                    pass
        cfg = deep_merge(DEFAULT_CONFIG, data)
        if data.get("version") != 3:
            # settings from v2 were tuned for a steady light at 5 fps: start fresh
            cfg["camera"] = copy.deepcopy(DEFAULT_CONFIG["camera"])
            cfg["camera"]["flip"] = deep_merge(DEFAULT_CONFIG, data)["camera"]["flip"]
            cfg["detection"] = copy.deepcopy(DEFAULT_CONFIG["detection"])
        return cfg

    def save_config(self):
        tmp = self.cfg_path + ".tmp"
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(dict(self.cfg, version=3), f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.cfg_path)
        except OSError as e:
            log.error("could not save config: %s", e)

    def update_config(self, incoming):
        with self.lock:
            old = self.cfg
            new = deep_merge(old, unmask(incoming, old))
            new["detection"]["roi"] = old["detection"]["roi"]   # box only via /api/roi
            new["camera"]["crop"] = old["camera"]["crop"]       # zoom only via /api/zoom
            self.cfg = new
            self.save_config()
        if new["camera"] != old["camera"]:
            self.cam_restart.set()
            with self.lock:
                self._reset_detection()
        if new["audio"] != old["audio"]:
            self.audio_restart.set()
        self.store.event("info", "CONFIG", "Settings changed")

    def set_roi(self, roi, why="Box adjusted by hand"):
        with self.lock:
            self.cfg["detection"]["roi"] = valid_roi(roi) if roi else None
            self.save_config()
            self._reset_detection()
            self.find_result = ""
        self.clear_notice("view")
        self.store.event("info", "BOX", "%s: %s" % (why, self.cfg["detection"]["roi"]))

    def zoom(self, zoom_in):
        """Digital zoom on the sensor around the box (more pixels on the light)."""
        with self.lock:
            crop = self.cfg["camera"]["crop"]
            roi = self.cfg["detection"]["roi"]
            if zoom_in:
                if not roi:
                    return False, "Set the box first."
                # box in sensor coordinates
                sx, sy = crop[0] + roi[0] * crop[2], crop[1] + roi[1] * crop[3]
                sw, sh = roi[2] * crop[2], roi[3] * crop[3]
                size = min(max(sw, sh) * 4, 1.0)
                size = max(size, 0.15)
                cx, cy = sx + sw / 2, sy + sh / 2
                nx, ny = min(max(cx - size / 2, 0), 1 - size), min(max(cy - size / 2, 0), 1 - size)
                new_crop = [round(nx, 4), round(ny, 4), round(size, 4), round(size, 4)]
                new_roi = [(sx - nx) / size, (sy - ny) / size, sw / size, sh / size]
            else:
                new_crop = [0.0, 0.0, 1.0, 1.0]
                new_roi = None
                if roi:
                    new_roi = [crop[0] + roi[0] * crop[2], crop[1] + roi[1] * crop[3],
                               roi[2] * crop[2], roi[3] * crop[3]]
            self.cfg["camera"]["crop"] = new_crop
        self.set_roi(new_roi, "Zoom %s" % ("in" if zoom_in else "out"))
        self.cam_restart.set()
        return True, ""

    def _reset_detection(self):
        self.samples = collections.deque()       # (t, kind) per frame
        self.flashes = collections.deque()       # (t_start, colour, duration)
        self.flash_on, self.flash_start, self.flash_votes = False, 0.0, {}
        self.run_colour, self.run_start, self.run_last = None, None, 0.0
        self.base = None
        self.roi_key, self.roi_idx = None, []
        self.light = None
        self.analysis_start = mono()
        self.view_ref, self.view_corr, self.view_bad_since = None, None, None
        self.view_mean = self.view_std = None
        self.view_frames = 0

    def stop_children(self):
        """Stop rpicam-vid / arecord so a restarted copy can use the camera."""
        for proc in list(self.children.values()):
            try:
                proc.kill()
                proc.wait(timeout=5)
            except Exception:
                pass

    def restart(self, delay=2.0):
        """Restart this program (after an update). Under systemd, exit and let it restart us."""
        def go():
            time.sleep(delay)
            log.info("restarting to load the new version")
            self.stop_children()
            logging.shutdown()
            if os.environ.get("INVOCATION_ID"):          # running as a systemd service
                os._exit(3)
            os.execv(sys.executable, [sys.executable] + sys.argv)
        threading.Thread(target=go, daemon=True).start()

    # ---- notices (problems that are not the AED status) ----
    def set_notice(self, key, level, title, detail, alert=True):
        with self.lock:
            new = key not in self.notices
            self.notices[key] = {"level": level, "title": title, "detail": detail,
                                 "since": self.notices.get(key, {}).get("since", time.time())}
        if new:
            log.warning("notice %s: %s - %s", key, title, detail)
            self.store.event(level, key.upper(), "%s. %s" % (title, detail))
            if alert:
                self.alerter.notice(key, level, title, detail)

    def clear_notice(self, key):
        with self.lock:
            gone = self.notices.pop(key, None)
        if gone:
            self.store.event("info", key.upper(), "Resolved: " + gone["title"])

    # ---- threads ----
    def start(self):
        for target, name in ((self._camera_loop, "camera"), (self._analyze_loop, "analyze"),
                             (self._jpeg_loop, "jpeg"), (self._tick_loop, "tick"),
                             (self._audio_loop, "audio")):
            threading.Thread(target=target, name=name, daemon=True).start()
        if not self.cfg["detection"]["roi"]:
            self.start_find(manual=True)

    def _camera_cmd(self):
        c = self.cfg["camera"]
        w, h = c["width"] - c["width"] % 64, c["height"] - c["height"] % 16   # no row padding
        cmd = ["rpicam-vid", "-t", "0", "-n", "--width", str(w), "--height", str(h),
               "--framerate", str(c["fps"]), "--ev", str(c["ev"]), "-o", "-"]
        cmd += ["--codec", "yuv420"] if c["format"] == "yuv" else ["--codec", "mjpeg", "--quality", str(c["quality"])]
        if c["shutter"]:
            cmd += ["--shutter", str(c["shutter"])]
        if c["flip"]:
            cmd += ["--hflip", "--vflip"]
        if c["crop"] != [0.0, 0.0, 1.0, 1.0]:
            cmd += ["--roi", ",".join("%.4f" % v for v in c["crop"])]
        return cmd, w, h

    def _camera_loop(self):
        backoff = 2
        while True:
            self.cam_restart.clear()
            stop = self.cam_restart
            proc = None
            try:
                if self.demo:
                    source = demo_frames(stop, self.cfg["camera"]["fps"])
                else:
                    cmd, w, h = self._camera_cmd()
                    log.info("camera: %s", " ".join(cmd))
                    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            bufsize=1 << 20)
                    self.children["camera"] = proc
                    source = (yuv_frames(proc.stdout, w, h, stop) if self.cfg["camera"]["format"] == "yuv"
                              else mjpeg_frames(proc.stdout, stop))
                n, t0 = 0, mono()
                for f in source:
                    now = f.t
                    hsh = hash(f.y[::97])
                    self.latest = f
                    if hsh != self.frame_hash:          # identical picture = frozen camera
                        self.frame_hash, self.frame_t = hsh, now
                    try:
                        self.frames.put_nowait(f)
                    except queue.Full:                  # analysis too slow: drop the oldest
                        try:
                            self.frames.get_nowait()
                        except queue.Empty:
                            pass
                        self.frames.put_nowait(f)
                        self.dropped += 1
                    n += 1
                    if now - t0 >= 5:
                        self.fps, n, t0 = round(n / (now - t0), 1), 0, now
                    backoff = 2
                    if stop.is_set():
                        break
                if proc and not stop.is_set():
                    err = proc.stderr.read(3000).decode(errors="replace").strip().splitlines()
                    log.warning("camera stopped: %s", err[-1] if err else "no output")
            except FileNotFoundError:
                log.error("rpicam-vid not found - install rpicam-apps")
            except Exception:
                log.exception("camera loop error")
            finally:
                if proc:
                    proc.kill()
                    proc.wait()
            if not stop.is_set():
                time.sleep(backoff)
                backoff = min(backoff * 2, 30)

    def _jpeg_loop(self):
        """Encode the live view (up to 5 fps, flashes first), only while someone watches it.
        Snapshots and alerts encode their own picture, so nothing is lost when nobody watches."""
        last_t, last_flash = 0.0, None
        while True:
            if self.stream_clients <= 0:
                time.sleep(0.5)
                continue
            time.sleep(0.05)
            f, fl = self.latest, self.flash_frame
            if f is None:
                continue
            now = mono()
            show_flash = fl is not None and fl is not last_flash
            if not (show_flash or now - last_t >= 0.2):
                continue
            if show_flash:
                f, last_flash = fl, fl
            try:
                j = frame_to_jpeg(f, self.cfg["camera"]["quality"])
            except Exception:
                log.exception("jpeg encode")
                continue
            last_t = now
            with self.jpeg_cond:
                self.jpeg, self.jpeg_id = j, self.jpeg_id + 1
                self.jpeg_cond.notify_all()

    def _analyze_loop(self):
        while True:
            self.analyze_alive = mono()
            try:
                f = self.frames.get(timeout=2)
            except queue.Empty:
                continue
            try:
                self._analyze(f)
            except Exception:
                log.exception("analysis error")

    # ---- per-frame analysis: brightness jump inside the box + its colour ----
    def _roi_index(self, roi, w, h):
        key = (tuple(roi), w, h)
        if key != self.roi_key:
            cw, ch = w // 2, h // 2
            bx0, by0 = int(roi[0] * cw), int(roi[1] * ch)
            bx1 = min(max(bx0 + 1, int((roi[0] + roi[2]) * cw)), cw)
            by1 = min(max(by0 + 1, int((roi[1] + roi[3]) * ch)), ch)
            step = 1
            while ((bx1 - bx0) // step) * ((by1 - by0) // step) > 900:
                step += 1
            self.roi_idx = [(by * cw + bx, 2 * by * w + 2 * bx)
                            for by in range(by0, by1, step) for bx in range(bx0, bx1, step)]
            self.roi_key, self.base = key, None
        return self.roi_idx

    def _analyze(self, f):
        with self.lock:
            d = copy.deepcopy(self.cfg["detection"])
            finding = self.find_until > 0
        self.frame_count += 1
        if finding:
            self._find_step(f, d)
            if self.find_manual:
                return
        if self.frame_count % 25 == 0:
            self._view_check(f)
        roi = d["roi"]
        if not roi:
            return
        idx = self._roi_index(roi, f.w, f.h)
        n = len(idx)
        if not n:
            return
        Y, U, V = f.y, f.u, f.v
        base = self.base
        first = base is None
        if first:
            base = self.base = [float(Y[li]) for _, li in idx]
        delta, ms, mb = d["flash_delta"], d["min_sat"], d["min_bright"]
        min_chroma = ms * mb / 2.12      # below this |u|+|v| no pixel can reach LED colour
        lit = lit_r = lit_g = lit_w = abs_r = abs_g = white = 0
        ysum = 0
        for k, (ci, li) in enumerate(idx):
            yv = Y[li]
            if Y[li + 1] > yv:
                yv = Y[li + 1]
            ysum += yv
            u, v = U[ci] - 128, V[ci] - 128
            c = abs(u) + abs(v)
            if yv < 235 and (c < min_chroma or yv + 1.78 * c < mb):
                col = None                   # cheap reject: most pixels are dark or grey
            else:
                col = pixel_colour(yv, u, v, ms, mb)
            if col == "R":
                abs_r += 1
            elif col == "G":
                abs_g += 1
            elif col == "W":
                white += 1
            b = base[k]
            if yv - b >= delta or (yv >= 235 and b < 200):
                lit += 1
                if col == "R":
                    lit_r += 1
                elif col == "G":
                    lit_g += 1
                elif col == "W":
                    lit_w += 1
        need = max(2, d["min_frac"] * n)
        # a real LED flash brightens pixels to LED red/green or white-hot; a hand, a shadow,
        # the cabinet door or the room light only changes brightness without LED colour
        coloured = lit_r + lit_g + lit_w
        flash = lit >= need and coloured >= max(1, 0.25 * need) and not first
        if lit >= need and not flash:
            for k, (ci, li) in enumerate(idx):       # lighting changed: follow it quickly
                base[k] += (Y[li] - base[k]) * 0.3
        if flash:
            kind = "R" if lit_r > lit_g and lit_r >= 1 else "G" if lit_g >= 1 else "U"
        elif abs_r >= need and abs_r >= abs_g:
            kind = "r"                        # lit red without a jump (was already on)
        elif abs_g >= need:
            kind = "g"
        elif white > 0.5 * n:
            kind = "W"
        else:
            kind = "D"
        if not flash and self.frame_count % 4 == 0:   # slowly follow the "off" picture
            for k, (ci, li) in enumerate(idx):
                base[k] += (Y[li] - base[k]) * 0.185      # = 4 steps of 0.05
        t = f.t
        with self.lock:
            if self.cfg["detection"]["roi"] != roi:
                return
            self.light = {"kind": kind, "lit": round(lit / n, 3), "red": round(abs_r / n, 3),
                          "green": round(abs_g / n, 3), "bright": round(ysum / n)}
            self.samples.append((t, kind))
            while self.samples and t - self.samples[0][0] > 120:
                self.samples.popleft()
            # group flash frames into flash events
            if flash:
                if not self.flash_on:
                    self.flash_on, self.flash_start, self.flash_votes = True, t, {}
                self.flash_votes[kind] = self.flash_votes.get(kind, 0) + 1
                self.flash_frame = f
            elif self.flash_on:
                self.flash_on = False
                dur = t - self.flash_start
                v = self.flash_votes
                colour = ("R" if v.get("R", 0) >= max(v.get("G", 0), 1) else
                          "G" if v.get("G", 0) >= 1 else "U")
                if dur < d["steady_seconds"]:
                    self.flashes.append((self.flash_start, colour, round(dur, 3)))
                    log.debug("flash %s %.0f ms", colour, dur * 1000)
            while self.flashes and t - self.flashes[0][0] > 300:
                self.flashes.popleft()
            # continuous light (steady) tracking: flash frames or already-lit frames
            col = {"R": "R", "r": "R", "G": "G", "g": "G"}.get(kind)
            if col:
                if self.run_colour != col or t - self.run_last > 0.5:
                    self.run_colour, self.run_start = col, t
                self.run_last = t
            elif t - self.run_last > 0.5:
                self.run_colour, self.run_start = None, None

    # ---- camera view watch: covered, moved, too dark ----
    def _view_check(self, f):
        th = Image.frombytes("L", (f.w, f.h), f.y).resize((32, 24)).tobytes()
        n = len(th)
        mean = sum(th) / n
        std = math.sqrt(sum((v - mean) ** 2 for v in th) / n)
        with self.lock:
            self.view_mean, self.view_std = mean, std
            if self.view_ref is None:
                if self.cfg["detection"]["roi"] and mono() - self.analysis_start > 3:
                    self.view_ref = (th, mean, std)
                return
            ref, rm, rs = self.view_ref
            corr = None
            if mean >= 25 and rm >= 25 and std >= 4 and rs >= 4:
                corr = sum((a - mean) * (b - rm) for a, b in zip(th, ref)) / (n * std * rs)
            self.view_corr = corr
            if corr is not None and corr < 0.6:
                self.view_bad_since = self.view_bad_since or f.t
            else:
                self.view_bad_since = None

    def rebase_view(self):
        with self.lock:
            self.view_ref, self.view_bad_since = None, None
        self.clear_notice("view")

    # ---- auto-find: the small area that flashes (jumps in brightness) ----
    GW, GH = 128, 96

    def start_find(self, manual=True, seconds=None):
        with self.lock:
            if self.find_until:
                return False
            secs = seconds or self.cfg["detection"]["find_seconds"]
            self.find_until, self.find_manual = mono() + secs, manual
            self.find_prev_roi = self.cfg["detection"]["roi"]
            self.find_acc = None
            if manual:
                self.find_result = ""
        log.info("auto-find started (%ss, %s)", secs, "manual" if manual else "automatic")
        return True

    def _find_step(self, f, d):
        # The whole picture is shrunk to a GW x GH grid of cell averages and compared with
        # its "off" picture by Pillow (C code); Python only looks at the few cells that jumped.
        GW, GH = self.GW, self.GH
        size = GW * GH
        delta, ms, mb = d["flash_delta"], d["min_sat"], d["min_bright"]
        g = Image.frombytes("L", (f.w, f.h), f.y).resize((GW, GH), Image.BOX)
        acc = self.find_acc
        if acc is None or acc["size"] != (f.w, f.h):
            level = lambda n: Image.new("L", (GW, GH), n)
            acc = self.find_acc = {
                "size": (f.w, f.h), "n": 0, "cn": 0, "base": g, "prev": set(),
                "spk": [0] * size, "ons": [0] * size, "col": [0] * size,
                "234": level(234), "200": level(200), "mb": level(mb - 1)}
            return
        base = acc["base"]
        # masks are "non-zero where true": a - b - (k - 1) > 0  <=>  a - b >= k
        jumped = ImageChops.lighter(          # brighter by delta, or newly white-hot
            ImageChops.subtract(g, base, 1.0, 1 - delta),
            ImageChops.darker(ImageChops.subtract(g, acc["234"]),
                              ImageChops.subtract(acc["200"], base)))
        cand = self._cells(jumped)
        sample = acc["n"] % 3 == 0            # steadily lit red/green cells (sampled)
        bright = self._cells(ImageChops.subtract(g, acc["mb"])) if sample else []
        if cand or bright:                    # colour is only needed for these few cells
            cs = (f.w // 2, f.h // 2)
            u = Image.frombytes("L", cs, f.u).resize((GW, GH), Image.BOX).tobytes()
            v = Image.frombytes("L", cs, f.v).resize((GW, GH), Image.BOX).tobytes()
            gb = g.tobytes()
        hits = set()
        if len(cand) < 0.25 * size:           # more = room light or a hand, not a status flash
            for i in cand:
                if pixel_colour(gb[i], u[i] - 128, v[i] - 128, ms, mb) is not None:
                    hits.add(i)
        spk, ons, prev = acc["spk"], acc["ons"], acc["prev"]
        for i in hits:
            spk[i] += 1
            if i not in prev:
                ons[i] += 1
        acc["prev"] = hits
        if sample and len(bright) < 0.25 * size:
            acc["cn"] += 1
            col = acc["col"]
            for i in bright:
                if pixel_colour(gb[i], u[i] - 128, v[i] - 128, ms, mb) in ("R", "G"):
                    col[i] += 1
        follow = Image.blend(base, g, 0.1)    # follow the "off" picture, except where it flashed
        if hits:
            mask = bytearray(size)
            for i in hits:
                mask[i] = 255
            follow = Image.composite(base, follow, Image.frombytes("L", (GW, GH), bytes(mask)))
        acc["base"] = follow
        acc["n"] += 1
        if f.t >= self.find_until:
            roi, how = self._find_finish(acc)
            with self.lock:
                manual, prev = self.find_manual, self.find_prev_roi
                self.find_until, self.find_manual = 0, False
            if roi:
                moved = not prev or abs(roi[0] - prev[0]) + abs(roi[1] - prev[1]) > 0.05
                self.set_roi(roi, "Light found (%s)" % how)
                self.find_result = "Light found (%s)." % how
                if not manual and moved:
                    self.set_notice("moved", "warning", "Box moved automatically",
                                    "The status light was found at a new position (%s). "
                                    "The AED or camera was probably moved. Please check." % how)
            else:
                self.find_result = ("No flashing light found. Check that the status window is in the "
                                    "picture and in focus, or adjust the box by hand.")
                if manual:
                    self.store.event("warning", "FINDING", self.find_result)
            log.info("auto-find: %s roi=%s", self.find_result if roi or manual else "nothing found", roi)

    def _cells(self, mask):
        """Grid indices of the set cells of a 0/255 mask (only its bounding box is scanned)."""
        box = mask.getbbox()
        if not box:
            return []
        x0, y0, x1, y1 = box
        w = x1 - x0
        return [(y0 + k // w) * self.GW + x0 + k % w
                for k, m in enumerate(mask.crop(box).tobytes()) if m]

    def _grow(self, grid, thresh):
        GW, GH = self.GW, self.GH
        peak = max(grid)
        start = grid.index(peak)
        seen, todo = {start}, [start]
        while todo:
            i = todo.pop()
            x, y = i % GW, i // GW
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                j = ny * GW + nx
                if 0 <= nx < GW and 0 <= ny < GH and j not in seen and grid[j] >= thresh:
                    seen.add(j)
                    todo.append(j)
        xs = [i % GW for i in seen]
        ys = [i // GW for i in seen]
        return min(xs), min(ys), max(xs), max(ys)

    def _find_finish(self, acc):
        GW, GH = self.GW, self.GH
        n = acc["n"]
        if n < 10:
            return None, ""
        prev = self.find_prev_roi
        cx = cy = None
        if prev:
            cx, cy = (prev[0] + prev[2] / 2) * GW, (prev[1] + prev[3] / 2) * GH
        # 1) cells that flashed repeatedly (a status flash every few seconds)
        score = []
        for i in range(GW * GH):
            s = 0.0
            if acc["ons"][i] >= 2 and acc["spk"][i] <= 0.5 * n:     # flashes, not a moving object
                s = acc["ons"][i]
                if cx is not None and math.hypot(i % GW - cx, i // GW - cy) <= GW / 6:
                    s *= 1.5
            score.append(s)
        how = None
        if max(score) > 0:
            x0, y0, x1, y1 = self._grow(score, 1)
            how = "flashing status light"
        else:
            # 2) a steadily lit red/green light (steady red = service, steady green = on)
            need = max(1, 0.6 * acc["cn"])
            colr = [c if c >= need else 0 for c in acc["col"]]
            if max(colr) > 0:
                x0, y0, x1, y1 = self._grow(colr, need)
                how = "steady coloured light"
        if not how:
            return None, ""
        if (x1 - x0) > GW * 0.4 or (y1 - y0) > GH * 0.4:     # too big to be a status window
            return None, ""
        pad = 2
        x0, y0 = max(x0 - pad, 0), max(y0 - pad, 0)
        x1, y1 = min(x1 + pad, GW - 1), min(y1 + pad, GH - 1)
        return valid_roi([x0 / GW, y0 / GH, (x1 - x0 + 1) / GW, (y1 - y0 + 1) / GH]), how

    # ---- audio (optional beep detection with the Goertzel algorithm) ----
    def _audio_loop(self):
        while True:
            self.audio_restart.clear()
            a = dict(self.cfg["audio"])
            if not a["enabled"]:
                self.audio_restart.wait(5)
                continue
            rate, n = 8000, 800
            lo, hi = sorted((a["freq_min"], a["freq_max"]))
            freqs = list(range(lo, hi + 1, 250)) or [2000]
            coefs = [(f, 2 * math.cos(2 * math.pi * f / rate)) for f in freqs]
            cmd = ["arecord", "-q", "-D", a["device"], "-f", "S16_LE", "-r", str(rate),
                   "-c", "1", "-t", "raw"]
            proc = None
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                self.children["audio"] = proc
                was_on = False
                self.clear_notice("mic")
                while not self.audio_restart.is_set():
                    raw = proc.stdout.read(2 * n)
                    if len(raw) < 2 * n:
                        self.set_notice("mic", "warning", "Microphone stopped",
                                        "No sound from device '%s'. Check the USB microphone." % a["device"])
                        break
                    x = struct.unpack("<%dh" % n, raw)
                    mean = sum(x) / n
                    x = [v - mean for v in x]
                    energy = sum(v * v for v in x)
                    rms = math.sqrt(energy / n)
                    on, tone = False, None
                    if rms >= a["min_rms"]:
                        best, bf = 0.0, 0
                        for fq, c in coefs:
                            s1 = s2 = 0.0
                            for v in x:
                                s1, s2 = v + c * s1 - s2, s1
                            p = s1 * s1 + s2 * s2 - c * s1 * s2
                            if p > best:
                                best, bf = p, fq
                        ratio = best / (energy * n / 2) if energy else 0
                        tone = (bf, round(ratio, 2))
                        on = ratio >= a["tone_ratio"]
                    if on and not was_on:
                        self.beeps.append(mono())
                    was_on = on
                    self.audio_rms, self.audio_tone = rms, tone
            except FileNotFoundError:
                self.set_notice("mic", "warning", "Microphone software missing",
                                "Install it with: sudo apt install -y alsa-utils")
                self.audio_restart.wait(60)
            except Exception:
                log.exception("audio error")
                time.sleep(10)
            finally:
                if proc:
                    proc.kill()
                    proc.wait()
            time.sleep(2)

    def beeps_in(self, now, secs=120):
        return sum(1 for b in list(self.beeps) if now - b <= secs)

    # ---- decision ----
    @staticmethod
    def period_of(times):
        diffs = [b - a for a, b in zip(times, times[1:]) if b - a > 0.3]
        return round(statistics.median(diffs), 1) if diffs else None

    def flash_summary(self, now, secs):
        recent = [e for e in self.flashes if now - e[0] <= secs]
        out = {"R": [], "G": [], "U": []}
        for e in recent:
            out[e[1]].append(e[0])
        return out

    def _evaluate(self, now):
        d = self.cfg["detection"]
        ft = d["flash_timeout"]
        if self.find_until and self.find_manual:
            return "FINDING", "Searching for the flashing light, %d s left." % max(self.find_until - now, 0)
        if now - self.frame_t > 15:
            if not self.frame_t:
                if now - self.started < 45:
                    return "STARTING", "Waiting for the camera..."
                return "CAMERA_ERROR", "Camera has not delivered any picture yet."
            return "CAMERA_ERROR", "No new picture from the camera for %s." % fmt_dur(now - self.frame_t)
        if not d["roi"]:
            return "NO_ROI", self.find_result or STATUS["NO_ROI"][2]
        fl = self.flash_summary(now, ft)
        steady = self.run_colour if self.run_start and now - self.run_start >= d["steady_seconds"] else None
        if steady == "R":
            return "SERVICE", "Red light on for %s." % fmt_dur(now - self.run_start)
        if len(fl["R"]) >= 2 or (fl["R"] and len(fl["R"]) >= len(fl["G"]) and now - self.analysis_start > ft):
            p = self.period_of(fl["R"])
            return "ATTENTION", ("Red flash every %.1f s." % p if p else "Red flash seen.") + \
                (" %d beeps heard." % self.beeps_in(now) if self.cfg["audio"]["enabled"] and self.beeps_in(now) else "")
        if self.cfg["audio"]["enabled"] and self.beeps_in(now) >= self.cfg["audio"]["beeps_for_alert"]:
            return "BEEPING", "%d beeps in the last 2 minutes." % self.beeps_in(now)
        if steady == "G":
            return "IN_USE", "Green light on for %s." % fmt_dur(now - self.run_start)
        win = [s for s in self.samples if now - s[0] <= 5]
        if win and sum(1 for s in win if s[1] == "W") > 0.8 * len(win):
            return "OVEREXPOSED", "The status window is washed out. Lower exposure (EV) or the box."
        if fl["G"]:
            longer = self.flash_summary(now, 60)["G"]
            p = self.period_of(longer)
            if p and len(longer) >= 4 and not (d["period_min"] <= p <= d["period_max"]):
                return "IRREGULAR", "Green flash every %.1f s (normal is %g-%g s)." % (p, d["period_min"], d["period_max"])
            return "READY", ("Green flash every %.1f s." % p) if p else "Green flash seen."
        if len(fl["U"]) >= 2:
            return "UNCLEAR", "%d flashes in %d s but the colour is unclear." % (len(fl["U"]), ft)
        if now - self.analysis_start < ft:
            return "STARTING", "Watching for the status flash (up to %d s)..." % ft
        last = self.flashes[-1][0] if self.flashes else None
        why = ("No flash for %s." % fmt_dur(now - last)) if last else "No flash seen since monitoring started."
        if self.view_std is not None and self.view_std < 5:
            why += " The camera picture is almost uniform: lens covered, camera knocked or room dark."
        elif self.view_bad_since:
            why += " The camera view has changed: AED or camera may have been moved."
        return "DARK", why

    def _tick_loop(self):
        sd_notify("READY=1")
        while True:
            time.sleep(1)
            try:
                self._tick(mono())
            except Exception:
                log.exception("tick error")
            if mono() - self.analyze_alive < 30:      # only feed the watchdog if healthy
                sd_notify("WATCHDOG=1")

    def _tick(self, now):
        change = None
        with self.lock:
            cand, detail = self._evaluate(now)
            if cand != self.cand:
                self.cand, self.cand_since = cand, now
            if self.status in QUICK_STATUS or cand in QUICK_STATUS:
                need = 2
            elif cand == "IN_USE":
                need = 5          # someone may be using the AED: tell people quickly
            else:
                need = self.cfg["detection"]["confirm_seconds"]
            if cand == self.status:
                self.detail = detail
            elif now - self.cand_since >= need:
                change = (self.status, cand, detail)
                self.status, self.detail = cand, detail
                self.status_since, self.status_since_wall = now, time.time()
            status, detail_now, since = self.status, self.detail, self.status_since
            view_bad = self.view_bad_since
        if change:
            self._on_change(*change)
        self.alerter.tick(now, status, detail_now)

        # camera stuck (no or identical pictures): kill rpicam-vid, the camera loop starts a new one
        last = self.frame_t or self.started
        if not self.demo and now - last > 20:
            if now - self.cam_kicked > 60:
                self.cam_kicked = now
                self.cam_kicks += 1
                proc = self.children.get("camera")
                log.warning("no new picture for %.0f s: restarting the camera", now - last)
                if proc and proc.poll() is None:
                    proc.kill()
                else:
                    self.cam_restart.set()
            if self.cam_kicks >= 3:
                self.set_notice("camstuck", "critical", "Camera stuck",
                                "The camera gives no pictures even after restarting it. Restart the "
                                "Pi (sudo reboot). If that does not help, check the camera cable.")
        elif self.cam_kicks and now - last < 5:
            self.cam_kicks = 0
            self.clear_notice("camstuck")

        if view_bad and now - view_bad > 60:
            self.set_notice("view", "warning", "Camera view changed",
                            "The picture looks different from when the box was set. "
                            "The camera or AED may have been moved or blocked.")
            if status == "READY" and now - since > 600:
                self.rebase_view()
        elif not view_bad and "view" in self.notices and status == "READY":
            self.clear_notice("view")

        d = self.cfg["detection"]
        if (d["auto_refind"] and status == "DARK" and not self.find_until
                and now - since >= d["refind_after"] and now - self.last_refind >= 600):
            self.last_refind = now
            self.start_find(manual=False)
        if status == "READY" and "moved" in self.notices and now - since > 300:
            self.clear_notice("moved")

        m = int(time.time() // 60)
        if m != self.minute_mark:
            self.minute_mark = m
            self._record_minute(now, status)
        if self.updater.pending() and now - self.started > 90 and now - self.frame_t < 15:
            self.updater.confirm()
            self.store.event("info", "UPDATE", "New version %s is running fine" % VERSION)
        if now - self.last_health >= 60:
            self.last_health = now
            self._health_check()
        ping = self.cfg["alerts"]["ping_url"]
        if ping and now - self.last_ping >= 300 and status != "CAMERA_ERROR":
            self.last_ping = now
            threading.Thread(target=self._ping, args=(ping,), daemon=True).start()
        day = time.localtime().tm_yday
        if day != self.purge_day:
            self.purge_day = day
            self.store.purge(self.cfg["storage"]["retention_days"])
            self._prune_snapshots(self.cfg["storage"]["max_snapshots"])

    def _ping(self, url):
        try:
            http_request(url, timeout=15)
        except Exception as e:
            log.warning("ping failed: %s", self.alerter._clean(str(e)))

    def _on_change(self, old, new, detail):
        level = STATUS[new][0]
        snap = self.save_snapshot(new, prefer_flash=True) if level != "info" else ""
        log.info("status %s -> %s: %s", old, new, detail)
        self.store.event(level, new, "%s. %s" % (STATUS[new][1], detail),
                         os.path.basename(snap) if snap else "")
        self.alerter.on_change(old, new, detail, snap)

    def _record_minute(self, now, status):
        with self.lock:
            fl = self.flash_summary(now, 60)
            period = self.period_of(fl["G"] or fl["R"])
            bright = self.light["bright"] if self.light else None
        self.store.minute((time.time() // 60) * 60, status, len(fl["G"]), len(fl["R"]),
                          bright, period, self.beeps_in(now, 60))

    # ---- Pi health: power, heat, disk, memory, speed ----
    def _health_check(self):
        s = {}
        try:
            with open("/sys/class/thermal/thermal_zone0/temp") as f:
                s["temp"] = round(int(f.read()) / 1000, 1)
        except (OSError, ValueError):
            pass
        try:
            out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True,
                                 text=True, timeout=5).stdout
            s["throttled"] = int(out.strip().split("=")[1], 16)
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            pass
        try:
            s["disk_free_mb"] = shutil.disk_usage(self.data_dir).free // (1024 * 1024)
        except OSError:
            pass
        try:
            with open("/proc/meminfo") as f:
                mem = dict(l.split(":", 1) for l in f)
            s["mem_free_mb"] = int(mem["MemAvailable"].split()[0]) // 1024
        except (OSError, KeyError, ValueError):
            pass
        s["dropped"] = self.dropped
        self.dropped = 0
        self.system = s
        th = s.get("throttled", 0)
        if th & 0x1:
            self.set_notice("power", "warning", "Power supply too weak",
                            "The Pi reports under-voltage now. Use a good 5 V 2.5 A supply and cable.")
        elif th & 0x10000:
            self.set_notice("power", "warning", "Power dropped earlier",
                            "The Pi had under-voltage since boot. Check the power supply.", alert=False)
        else:
            self.clear_notice("power")
        if s.get("temp", 0) >= 75:
            self.set_notice("heat", "warning", "Pi is overheating",
                            "CPU at %.0f C. Improve ventilation of the enclosure." % s["temp"])
        elif s.get("temp", 0) < 70:
            self.clear_notice("heat")
        free = s.get("disk_free_mb")
        if free is not None and free < 200:
            self._prune_snapshots(max(10, self.cfg["storage"]["max_snapshots"] // 4))
            self.set_notice("disk", "warning", "Storage almost full",
                            "Only %d MB free on the SD card. Old photos were deleted." % free)
        elif free is not None and free > 400:
            self.clear_notice("disk")
        # more than 10% of frames skipped = short flashes can be missed
        fps = self.cfg["camera"]["fps"]
        if s["dropped"] > 0.1 * fps * 60:
            self.set_notice("slow", "warning", "Pi too slow for this frame rate",
                            "%d frames skipped in the last minute. Lower 'Frames per second' "
                            "or make the box smaller." % s["dropped"])
        elif s["dropped"] == 0:
            self.clear_notice("slow")

    # ---- snapshots ----
    def current_jpeg(self, prefer_flash=False):
        f = self.flash_frame if prefer_flash and self.flash_frame is not None and \
            mono() - self.flash_frame.t < 10 else self.latest
        if f is None:
            return None
        try:
            return frame_to_jpeg(f, 90)
        except Exception:
            log.exception("snapshot encode")
            return None

    def save_snapshot(self, tag, prefer_flash=False):
        j = self.current_jpeg(prefer_flash)
        if not j:
            return ""
        path = os.path.join(self.snap_dir, "%s_%s.jpg" % (time.strftime("%Y%m%d-%H%M%S"),
                                                          re.sub("[^A-Za-z_]", "", tag)))
        try:
            with open(path, "wb") as f:
                f.write(j)
        except OSError as e:
            log.error("could not save snapshot: %s", e)
            return ""
        return path

    def snapshots(self, limit=60):
        try:
            names = sorted((n for n in os.listdir(self.snap_dir) if n.endswith(".jpg")), reverse=True)
        except OSError:
            return []
        return names[:limit]

    def _prune_snapshots(self, keep):
        for n in self.snapshots(1000000)[keep:]:
            try:
                os.remove(os.path.join(self.snap_dir, n))
            except OSError:
                pass

    # ---- state for the dashboard ----
    def state(self):
        now = mono()
        with self.lock:
            live = ["N"] * 120
            rank = "NDWgrUGR"
            for t, k in self.samples:
                age = now - t
                if age < 60:
                    i = 119 - int(age * 2)
                    if rank.index(k) > rank.index(live[i]):
                        live[i] = k
            level, title, helptext = STATUS[self.status]
            fl = self.flash_summary(now, 60)
            last = self.flashes[-1] if self.flashes else None
            st = {
                "now": time.time(), "version": VERSION, "demo": self.demo,
                "site": self.cfg["site"], "status": self.status, "level": level,
                "title": title, "help": helptext, "detail": self.detail,
                "since": self.status_since_wall, "for": round(now - self.status_since),
                "pending": None if self.cand == self.status else {
                    "status": self.cand, "title": STATUS[self.cand][1],
                    "for": round(now - self.cand_since)},
                "period": self.period_of(fl["G"] or fl["R"] or fl["U"]),
                "flashes_min": {"G": len(fl["G"]), "R": len(fl["R"]), "U": len(fl["U"])},
                "last_flash": {"colour": last[1], "ago": round(now - last[0], 1),
                               "ms": round(last[2] * 1000)} if last else None,
                "light": self.light,
                "roi": self.cfg["detection"]["roi"],
                "zoomed": self.cfg["camera"]["crop"] != [0.0, 0.0, 1.0, 1.0],
                "finding": round(max(self.find_until - now, 0)) if self.find_until else 0,
                "finding_manual": self.find_manual,
                "find_result": self.find_result,
                "fps": self.fps, "frame_age": round(now - self.frame_t, 1) if self.frame_t else None,
                "uptime": now - self.started,
                "view": {"corr": None if self.view_corr is None else round(self.view_corr, 2),
                         "std": None if self.view_std is None else round(self.view_std, 1)},
                "audio": {"enabled": self.cfg["audio"]["enabled"],
                          "rms": round(self.audio_rms), "tone": self.audio_tone,
                          "beeps": self.beeps_in(now)},
                "alerts": {"channels": self.alerter.channels(), "active": self.alerter.active,
                           "results": list(self.alerter.results)[:5]},
                "notices": [dict(v, key=k) for k, v in self.notices.items()],
                "system": self.system,
                "live": "".join(live),
            }
        if not st["alerts"]["channels"]:
            st["notices"].append({"key": "noalert", "level": "warning", "title": "No alerts set up",
                                  "detail": "Nobody will be told about problems. Add Telegram, "
                                            "WhatsApp or email in Settings.", "since": None})
        st["ready_24h"] = self.store.ready_share(time.time() - 86400)
        return st


# --------------------------------------------------------------------------
# Software update from GitHub - only when someone asks for it
# --------------------------------------------------------------------------
class Updater:
    """git-based update of the folder this file lives in, with automatic rollback."""
    BRANCH = "main"

    def __init__(self, data_dir):
        self.dir = HERE
        self.prev_file = os.path.join(data_dir, "update_prev")
        self.pending_file = os.path.join(data_dir, "update_pending")
        self.lock = threading.RLock()
        self.last_check = None

    def available(self):
        if not shutil.which("git"):
            return False, "git is not installed (sudo apt install -y git)"
        if not os.path.isdir(os.path.join(self.dir, ".git")):
            return False, "this folder is not a copy of the GitHub repository"
        return True, ""

    def git(self, *args, timeout=60):
        r = subprocess.run(["git", "-C", self.dir] + list(args), capture_output=True,
                           text=True, timeout=timeout)
        if r.returncode != 0:
            msg = (r.stderr or r.stdout).strip().splitlines()
            raise RuntimeError(msg[-1] if msg else "git %s failed" % args[0])
        return r.stdout.rstrip()          # keep leading spaces: "git status" columns

    def info(self):
        ok, why = self.available()
        if not ok:
            return {"available": False, "reason": why, "version": VERSION}
        try:
            return {"available": True, "version": VERSION, "commit": self.git("rev-parse", "--short", "HEAD"),
                    "date": self.git("log", "-1", "--format=%cd", "--date=format:%d %b %Y %H:%M"),
                    "subject": self.git("log", "-1", "--format=%s"),
                    "undo": os.path.exists(self.prev_file), "last_check": self.last_check}
        except Exception as e:
            return {"available": False, "reason": str(e), "version": VERSION}

    def check(self):
        with self.lock:
            ok, why = self.available()
            if not ok:
                raise RuntimeError(why)
            self.git("fetch", "--quiet", "origin", self.BRANCH, timeout=180)
            ref = "origin/" + self.BRANCH
            behind = int(self.git("rev-list", "--count", "HEAD.." + ref) or 0)
            changes = self.git("log", "--format=%h  %s  (%cr)", "HEAD.." + ref).splitlines()[:30] if behind else []
            local = self.git("status", "--porcelain", "--untracked-files=no").splitlines()
            self.last_check = {"ts": time.time(), "behind": behind, "changes": changes,
                               "local_changes": local}
            return self.last_check

    def _verify(self):
        r = subprocess.run([sys.executable, "-m", "py_compile", os.path.join(self.dir, "aedmon.py")],
                           capture_output=True, text=True, timeout=180)
        if r.returncode:
            err = (r.stderr or "").strip().splitlines()
            raise RuntimeError("the new version has an error: " + (err[-1] if err else "compile failed"))

    def _switch(self, target):
        prev = self.git("rev-parse", "HEAD")
        self.git("reset", "--hard", target)
        try:
            self._verify()
        except Exception:
            self.git("reset", "--hard", prev)
            raise
        return prev

    def apply(self, force=False):
        with self.lock:
            st = self.check()
            if not st["behind"]:
                return None
            if st["local_changes"] and not force:
                raise RuntimeError("files were edited on the Pi (%s). They would be overwritten. "
                                   "Run on the Pi: python3 aedmon.py --update --force"
                                   % ", ".join(l[3:] for l in st["local_changes"]))
            prev = self._switch("origin/" + self.BRANCH)
            with open(self.prev_file, "w") as f:
                f.write(prev)
            with open(self.pending_file, "w") as f:
                json.dump({"prev": prev, "tries": 0}, f)
            return self.git("log", "-1", "--format=%h  %s")

    def undo(self):
        with self.lock:
            if not os.path.exists(self.prev_file):
                raise RuntimeError("there is no earlier version to go back to")
            with open(self.prev_file) as f:
                prev = f.read().strip()
            self._switch(prev)
            os.remove(self.prev_file)
            if os.path.exists(self.pending_file):
                os.remove(self.pending_file)
            return self.git("log", "-1", "--format=%h  %s")

    def pending(self):
        return os.path.exists(self.pending_file)

    def confirm(self):
        try:
            os.remove(self.pending_file)
        except OSError:
            pass

    def guard_startup(self):
        """Called at start. If a fresh update failed to come up twice, go back."""
        if not self.pending():
            return False
        try:
            with open(self.pending_file) as f:
                d = json.load(f)
        except (OSError, ValueError):
            self.confirm()
            return False
        d["tries"] = d.get("tries", 0) + 1
        if d["tries"] > 2:
            self.rollback_to(d["prev"])
            return True
        with open(self.pending_file, "w") as f:
            json.dump(d, f)
        return False

    def rollback_to(self, prev):
        log.error("new version did not start properly, going back to %s", prev[:7])
        self.git("reset", "--hard", prev)
        self.confirm()
        try:
            os.remove(self.prev_file)
        except OSError:
            pass


# --------------------------------------------------------------------------
# Web server
# --------------------------------------------------------------------------
class AuthGuard:
    """Slows down password guessing: 10 failures from one address = 5 min lock."""

    def __init__(self):
        self.lock = threading.Lock()
        self.fails = {}

    def blocked(self, ip):
        with self.lock:
            n, until = self.fails.get(ip, (0, 0))
            return until > mono()

    def failed(self, ip):
        with self.lock:
            n, until = self.fails.get(ip, (0, 0))
            n += 1
            self.fails[ip] = (0, mono() + 300) if n >= 10 else (n, until)
            if n >= 10:
                log.warning("too many wrong passwords from %s, blocked for 5 min", ip)

    def ok(self, ip):
        with self.lock:
            self.fails.pop(ip, None)


def make_handler(mon):
    guard = AuthGuard()

    class Handler(BaseHTTPRequestHandler):
        server_version = "aedmon"
        sys_version = ""
        timeout = 60

        def log_message(self, fmt, *args):
            pass

        def _authorized(self):
            pw = mon.cfg["web"]["password"]
            if not pw:
                return True
            ip = self.client_address[0]
            if guard.blocked(ip):
                self._send(429, "text/plain", b"Too many wrong passwords. Try again in 5 minutes.")
                return False
            h = self.headers.get("Authorization", "")
            given = ""
            if h.startswith("Basic "):
                try:
                    given = base64.b64decode(h[6:]).decode("utf-8", "replace").split(":", 1)[1]
                except (ValueError, IndexError):
                    given = ""
            if given and hmac.compare_digest(given.encode(), pw.encode()):
                guard.ok(ip)
                return True
            if h:
                guard.failed(ip)
                time.sleep(1)
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="AED Monitor", charset="UTF-8"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False

        def _send(self, code, ctype, data, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _json(self, obj, code=200):
            self._send(code, "application/json", json.dumps(obj).encode())

        def _body(self):
            n = int(self.headers.get("Content-Length", 0) or 0)
            if n > 100000:
                raise ValueError("body too large")
            data = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(data, dict):
                raise ValueError("expected an object")
            return data

        def do_GET(self):
            try:
                if self._authorized():
                    self._get()
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass
            except Exception:
                log.exception("web GET %s", self.path)
                try:
                    self._send(500, "text/plain", b"internal error")
                except OSError:
                    pass

        def _get(self):
            u = urllib.parse.urlparse(self.path)
            p, qs = u.path, urllib.parse.parse_qs(u.query)

            def num(name, default, lo, hi):
                try:
                    return min(max(float(qs.get(name, [default])[0]), lo), hi)
                except ValueError:
                    return default
            if p == "/":
                self._send(200, "text/html; charset=utf-8", PAGE.encode(), {
                    "Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; "
                    "style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'"})
            elif p == "/api/update/info":
                self._json(mon.updater.info())
            elif p == "/api/state":
                self._json(mon.state())
            elif p == "/api/config":
                self._json(masked(mon.cfg))
            elif p == "/api/history":
                since = time.time() - num("hours", 24, 1, 24 * 31) * 3600
                self._json({"since": since, "minutes": mon.store.minutes(since)})
            elif p == "/api/events":
                self._json(mon.store.events(int(num("limit", 100, 1, 2000))))
            elif p == "/api/snapshots":
                self._json(mon.snapshots())
            elif p.startswith("/snapshots/"):
                name = p.rsplit("/", 1)[1]
                path = os.path.join(mon.snap_dir, name)
                if re.fullmatch(r"[\w-]+\.jpg", name) and os.path.isfile(path):
                    with open(path, "rb") as f:
                        self._send(200, "image/jpeg", f.read())
                else:
                    self._send(404, "text/plain", b"not found")
            elif p == "/snapshot.jpg":
                j = mon.current_jpeg()
                if j:
                    self._send(200, "image/jpeg", j, {"Content-Disposition":
                               'attachment; filename="aed_%s.jpg"' % time.strftime("%Y%m%d-%H%M%S")})
                else:
                    self._send(503, "text/plain", b"no picture yet")
            elif p == "/stream.mjpg":
                self._stream()
            elif p == "/healthz":
                age = mono() - mon.frame_t
                self._send(200 if age < 30 else 503, "text/plain",
                           ("%s frame_age=%.0fs" % (mon.status, age)).encode())
            else:
                self._send(404, "text/plain", b"not found")

        def _stream(self):
            with mon.stream_lock:
                if mon.stream_clients >= 3:
                    return self._send(503, "text/plain", b"too many viewers")
                mon.stream_clients += 1
            try:
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                seen = -1
                while not mon.web_off.is_set():
                    with mon.jpeg_cond:
                        mon.jpeg_cond.wait_for(lambda: mon.jpeg_id != seen, timeout=10)
                        if mon.jpeg_id == seen or not mon.jpeg:
                            continue
                        seen, j = mon.jpeg_id, mon.jpeg
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
                                     % len(j) + j + b"\r\n")
            finally:
                with mon.stream_lock:
                    mon.stream_clients -= 1

        def do_POST(self):
            try:
                if self._authorized():
                    self._post()
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass
            except Exception:
                log.exception("web POST %s", self.path)
                try:
                    self._send(500, "text/plain", b"internal error")
                except OSError:
                    pass

        def _post(self):
            # custom header: browsers cannot send it cross-site without permission (CSRF)
            if self.headers.get("X-AED") != "1":
                return self._json({"error": "forbidden"}, 403)
            p = urllib.parse.urlparse(self.path).path
            try:
                body = self._body()
            except ValueError:
                return self._json({"error": "bad request"}, 400)
            if p == "/api/config":
                mon.update_config(body)
                self._json({"ok": True, "config": masked(mon.cfg)})
            elif p == "/api/roi":
                roi = valid_roi(body.get("roi"))
                if not roi:
                    return self._json({"ok": False, "error": "invalid box"}, 400)
                mon.set_roi(roi)
                self._json({"ok": True, "roi": mon.cfg["detection"]["roi"]})
            elif p == "/api/find":
                started = mon.start_find(manual=True)
                self._json({"ok": started, "error": "" if started else "Already searching."})
            elif p in ("/api/update/check", "/api/update/apply", "/api/update/undo"):
                try:
                    if p.endswith("check"):
                        return self._json(dict(mon.updater.check(), ok=True))
                    done = mon.updater.apply() if p.endswith("apply") else mon.updater.undo()
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)})
                if not done:
                    return self._json({"ok": True, "message": "Already up to date."})
                mon.store.event("info", "UPDATE", "%s: now at %s" % (
                    "Updated" if p.endswith("apply") else "Went back", done))
                self._json({"ok": True, "message": "Now at %s. Restarting..." % done, "restart": True})
                mon.restart()
            elif p == "/api/zoom":
                ok, err = mon.zoom(bool(body.get("in")))
                self._json({"ok": ok, "error": err})
            elif p == "/api/rebase":
                mon.rebase_view()
                self._json({"ok": True})
            elif p == "/api/test-alert":
                ch = mon.alerter.channels()
                if not ch:
                    return self._json({"ok": False, "error": "No alert channel is enabled."})
                snap = mon.save_snapshot("TEST")
                with mon.lock:
                    st, det = mon.status, mon.detail
                mon.alerter.send(st, det, snap, "TEST")
                self._json({"ok": True, "channels": ch})
            else:
                self._json({"error": "not found"}, 404)

    return Handler


# --------------------------------------------------------------------------
# Dashboard page
# --------------------------------------------------------------------------
PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AED Monitor</title>
<style>
:root{--bg:#0f1216;--panel:#171b21;--panel2:#1e232b;--line:#2a3039;--text:#e8ebef;--muted:#8d96a3;
--ok:#16a34a;--warning:#d97706;--critical:#dc2626;--info:#2563eb;--accent:#3b82f6;--radius:14px}
@media (prefers-color-scheme:light){:root{--bg:#f4f6f9;--panel:#fff;--panel2:#f0f2f5;--line:#dde2e8;
--text:#14181d;--muted:#5f6b7a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{display:flex;align-items:center;gap:14px;padding:12px 20px;background:var(--panel);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}
.brand{display:flex;align-items:center;gap:9px;font-weight:700;font-size:17px;white-space:nowrap}
.brand svg{width:26px;height:26px}
.site{color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.spacer{flex:1}
.conn{display:flex;align-items:center;gap:7px;font-size:13px;color:var(--muted);white-space:nowrap}
.conn i{width:9px;height:9px;border-radius:50%;background:var(--ok)}
.conn.off i{background:var(--critical)}
nav{display:flex;gap:4px;padding:10px 20px 0;max-width:1400px;margin:0 auto;overflow-x:auto}
nav button{background:none;border:0;color:var(--muted);font:inherit;font-weight:600;padding:9px 14px;border-radius:9px;cursor:pointer;white-space:nowrap}
nav button.on{background:var(--panel2);color:var(--text)}
main{max-width:1400px;margin:0 auto;padding:14px 20px 40px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:16px}
.card h3{margin:0 0 12px;font-size:14px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
.hero{display:flex;align-items:center;gap:22px;padding:22px;border-left:6px solid var(--lvl,var(--info))}
.lamp{width:74px;height:74px;border-radius:50%;flex:none;background:var(--lvl,var(--info));box-shadow:0 0 0 8px color-mix(in srgb,var(--lvl,var(--info)) 22%,transparent)}
.hero.critical .lamp{animation:pulse 1.2s infinite}
@keyframes pulse{50%{box-shadow:0 0 0 18px color-mix(in srgb,var(--lvl) 5%,transparent)}}
.htitle{font-size:32px;font-weight:800;line-height:1.1}
.hdetail{font-size:16px;margin-top:4px}
.hsub{color:var(--muted);font-size:13px;margin-top:6px}
.pending{margin-left:auto;text-align:right;font-size:13px;color:var(--muted)}
.ok{--lvl:var(--ok)}.warning{--lvl:var(--warning)}.critical{--lvl:var(--critical)}.info{--lvl:var(--info)}
.notices{display:grid;gap:8px;margin-top:12px}
.notice{display:flex;gap:12px;align-items:flex-start;padding:11px 14px;border-radius:11px;border:1px solid var(--lvl);background:color-mix(in srgb,var(--lvl) 10%,var(--panel))}
.notice b{display:block}
.notice .x{margin-left:auto}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:14px 0}
.metric{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.metric b{display:block;font-size:20px;margin-top:2px}
.metric span{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.grid{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:14px}
@media (max-width:980px){.grid{grid-template-columns:1fr}.hero{flex-wrap:wrap}.pending{margin-left:0;text-align:left}}
@media (max-width:560px){.site{display:none}.htitle{font-size:26px}}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;align-items:center}
.toolbar h3{margin:0;flex:1}
.btn{background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:9px;padding:8px 13px;font:inherit;font-size:14px;font-weight:600;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:6px}
.btn:hover{border-color:var(--accent)}
.btn:disabled{opacity:.5;cursor:default}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.active{background:var(--warning);border-color:var(--warning);color:#fff}
.video{position:relative;background:#000;border-radius:10px;overflow:hidden;aspect-ratio:4/3}
.video img{width:100%;height:100%;object-fit:contain;display:block}
.video canvas{position:absolute;inset:0;width:100%;height:100%}
.video.edit canvas{cursor:crosshair;touch-action:none}
.video .msg{position:absolute;inset:0;display:none;align-items:center;justify-content:center;color:#ccc;font-size:15px}
.boxbar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-top:10px;padding:10px;border:1px dashed var(--warning);border-radius:10px}
.boxbar .btn{padding:6px 10px;min-width:38px;justify-content:center}
.boxbar .grp{display:flex;gap:4px;align-items:center;margin-right:8px}
.boxbar .grp span{font-size:12px;color:var(--muted);margin-right:2px}
.boxbar .end{margin-left:auto;display:flex;gap:6px}
.hint{font-size:13px;color:var(--muted);margin-top:8px;min-height:20px}
.strip,.day{width:100%;display:block;border-radius:8px;background:var(--panel2)}
.strip{height:34px}.day{height:56px}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:8px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.axis{display:flex;justify-content:space-between;font-size:11px;color:var(--muted);margin-top:4px}
.events{list-style:none;margin:0;padding:0}
.events li{display:flex;gap:10px;padding:9px 0;border-bottom:1px solid var(--line);font-size:14px}
.events li:last-child{border:0}
.dot{width:10px;height:10px;border-radius:50%;margin-top:6px;flex:none;background:var(--lvl)}
.events .t{color:var(--muted);font-size:12px}
.tablewrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.05em}
.badge{display:inline-block;padding:2px 9px;border-radius:20px;font-size:12px;font-weight:700;color:#fff;background:var(--lvl)}
.snaps{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px}
.snaps a{color:var(--text);text-decoration:none;font-size:13px}
.snaps img{width:100%;border-radius:9px;display:block;margin-bottom:4px;aspect-ratio:4/3;object-fit:cover;background:#000}
.settings{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px}
@media (max-width:400px){.settings{grid-template-columns:1fr}}
.field{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:7px 0}
.field label{font-size:14px}
.field small{display:block;color:var(--muted);font-size:12px}
.field input[type=text],.field input[type=number],.field input[type=password],.field select{width:170px;max-width:50vw;padding:7px 9px;border-radius:8px;border:1px solid var(--line);background:var(--panel2);color:var(--text);font:inherit;font-size:14px}
.field input[type=checkbox]{width:20px;height:20px}
.savebar{position:sticky;bottom:0;display:flex;gap:10px;justify-content:flex-end;padding:14px 0;background:linear-gradient(transparent,var(--bg) 35%)}
#toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:var(--panel2);border:1px solid var(--line);padding:11px 18px;border-radius:10px;opacity:0;transition:.25s;pointer-events:none;z-index:9;max-width:90vw}
#toast.show{opacity:1}
.hidden{display:none!important}
.muted{color:var(--muted)}
</style></head><body>
<header>
 <div class="brand"><svg viewBox="0 0 24 24" fill="none" stroke="#ef4444" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8z"/><path d="M3.5 12h5l1.5-3 3 6 1.5-3h6"/></svg>AED Monitor</div>
 <div class="site" id="site"></div><div class="spacer"></div>
 <div class="conn" id="conn"><i></i><span>Live</span></div>
</header>
<nav id="tabs"><button data-t="overview" class="on">Overview</button><button data-t="events">Events</button><button data-t="snaps">Snapshots</button><button data-t="settings">Settings</button></nav>
<main>
<section id="t-overview">
 <div class="card hero info" id="hero"><div class="lamp"></div>
  <div><div class="htitle" id="htitle">Connecting...</div><div class="hdetail" id="hdetail"></div><div class="hsub" id="hsub"></div></div>
  <div class="pending" id="pending"></div></div>
 <div class="notices" id="notices"></div>
 <div class="metrics">
  <div class="metric"><span>Last flash</span><b id="m-last">-</b></div>
  <div class="metric"><span>Flash period</span><b id="m-period">-</b></div>
  <div class="metric"><span>Flashes / min</span><b id="m-fpm">-</b></div>
  <div class="metric"><span>Ready (24 h)</span><b id="m-ready">-</b></div>
  <div class="metric"><span>Camera</span><b id="m-cam">-</b></div>
  <div class="metric"><span>Sound</span><b id="m-audio">-</b></div>
  <div class="metric"><span>Alerts</span><b id="m-alerts">-</b></div>
  <div class="metric"><span>Pi health</span><b id="m-sys">-</b></div>
 </div>
 <div class="grid">
  <div class="card">
   <div class="toolbar"><h3>Live camera</h3>
    <button class="btn" id="b-find">Auto-find light</button>
    <button class="btn" id="b-zoom">Zoom in</button>
    <button class="btn" id="b-edit">Adjust box</button>
    <button class="btn" id="b-live">Show live camera</button>
    <a class="btn" href="/snapshot.jpg">Save photo</a></div>
   <div class="video" id="video"><img id="stream" alt="" style="visibility:hidden"><canvas id="ov"></canvas><div class="msg" id="vmsg">No picture from camera</div><div class="msg" id="vpaused" style="display:flex">Live camera is off to save power.<br>Press Show live camera.</div></div>
   <div class="boxbar hidden" id="boxbar">
    <div class="grp"><span>Move</span><button class="btn" data-k="ArrowLeft" title="Left">&larr;</button><button class="btn" data-k="ArrowUp" title="Up">&uarr;</button><button class="btn" data-k="ArrowDown" title="Down">&darr;</button><button class="btn" data-k="ArrowRight" title="Right">&rarr;</button></div>
    <div class="grp"><span>Width</span><button class="btn" data-k="w-">&minus;</button><button class="btn" data-k="w+">+</button></div>
    <div class="grp"><span>Height</span><button class="btn" data-k="h-">&minus;</button><button class="btn" data-k="h+">+</button></div>
    <div class="end"><button class="btn" id="b-cancel">Cancel</button><button class="btn primary" id="b-savebox">Save box</button></div>
   </div>
   <div class="hint" id="hint"></div>
   <h3 style="margin-top:14px">Status light, last 60 seconds</h3>
   <canvas class="strip" id="strip"></canvas>
   <div class="axis"><span>60 s ago</span><span>now</span></div>
   <div class="legend"><span><i style="background:#22c55e"></i>Green flash</span><span><i style="background:#ef4444"></i>Red flash</span><span><i style="background:#a855f7"></i>Flash, colour unclear</span><span><i style="background:#86efac"></i>Green on</span><span><i style="background:#fca5a5"></i>Red on</span><span><i style="background:#3a414c"></i>Off</span></div>
  </div>
  <div class="card">
   <h3>Last 24 hours</h3>
   <canvas class="day" id="day"></canvas>
   <div class="axis" id="dayaxis"></div>
   <div class="legend"><span><i style="background:var(--ok)"></i>Ready</span><span><i style="background:var(--warning)"></i>Warning</span><span><i style="background:var(--critical)"></i>Problem</span><span><i style="background:var(--info)"></i>Setup</span></div>
   <h3 style="margin-top:18px">Recent events</h3>
   <ul class="events" id="recent"></ul>
  </div>
 </div>
</section>
<section id="t-events" class="hidden"><div class="card"><div class="toolbar"><h3>Event log</h3><button class="btn" id="b-csv">Download CSV</button></div>
 <div class="tablewrap"><table><thead><tr><th>Time</th><th>Status</th><th>Details</th><th>Photo</th></tr></thead><tbody id="evbody"></tbody></table></div></div></section>
<section id="t-snaps" class="hidden"><div class="card"><h3>Snapshots (taken on every status change)</h3><div class="snaps" id="snaps"></div></div></section>
<section id="t-settings" class="hidden">
 <div class="card" style="margin-bottom:14px"><div class="toolbar"><h3>Software</h3>
  <button class="btn" id="b-ucheck">Check for updates</button>
  <button class="btn primary hidden" id="b-uapply">Update now</button>
  <button class="btn hidden" id="b-uundo">Undo last update</button></div>
  <div id="u-info" class="muted"></div><ul class="events" id="u-changes"></ul></div>
 <div class="settings" id="settings"></div>
 <div class="savebar"><button class="btn" id="b-test">Send test alert</button><button class="btn primary" id="b-save">Save settings</button></div></section>
</main>
<div id="toast"></div>
<script>
const $=id=>document.getElementById(id);
const CV={ok:'#16a34a',warning:'#d97706',critical:'#dc2626',info:'#2563eb'};
const SL={READY:'ok',IRREGULAR:'warning',UNCLEAR:'warning',OVEREXPOSED:'warning',NO_ROI:'warning',DARK:'critical',ATTENTION:'critical',SERVICE:'critical',IN_USE:'critical',BEEPING:'critical',CAMERA_ERROR:'critical',STARTING:'info',FINDING:'info'};
const CN={G:'green',R:'red',U:'unclear'};
let S=null, CFG=null, edit=null, act=null, tab='overview';
const dur=s=>{s=Math.round(s);if(s<60)return s+' s';if(s<3600)return Math.floor(s/60)+' min';if(s<86400)return Math.floor(s/3600)+' h '+Math.floor(s%3600/60)+' min';return Math.floor(s/86400)+' d '+Math.floor(s%86400/3600)+' h'};
const tm=t=>new Date(t*1000).toLocaleString([], {day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit'});
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function toast(m){const t=$('toast');t.textContent=m;t.classList.add('show');clearTimeout(t._h);t._h=setTimeout(()=>t.classList.remove('show'),3500)}
async function api(p,body){const o=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-AED':'1'},body:JSON.stringify(body)};
 const r=await fetch(p,o);if(!r.ok&&r.status!==400)throw new Error(r.status);return r.json()}

// tabs
$('tabs').onclick=e=>{const b=e.target.closest('button');if(!b)return;tab=b.dataset.t;
 document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('on',x===b));
 document.querySelectorAll('main>section').forEach(s=>s.classList.toggle('hidden',s.id!=='t-'+tab));
 if(tab==='events')loadEvents(); if(tab==='snaps')loadSnaps(); if(tab==='settings')loadSettings();};

// live state
async function poll(){
 try{S=await api('/api/state');$('conn').classList.remove('off');$('conn').lastChild.textContent=S.demo?'Live (demo)':'Live';render();}
 catch(e){$('conn').classList.add('off');$('conn').lastChild.textContent='Offline - check the Pi';
  $('hero').className='card hero critical';$('htitle').textContent='Dashboard offline';$('hdetail').textContent='Cannot reach the monitor. It may be switched off or the network is down.';}
 setTimeout(poll,document.hidden?15000:2000);}
function render(){
 $('site').textContent=S.site.name+(S.site.location?' · '+S.site.location:'');
 $('hero').className='card hero '+S.level;
 $('htitle').textContent=S.title;$('hdetail').textContent=S.detail;
 $('hsub').textContent='Since '+tm(S.since)+' ('+dur(S.for)+')';
 $('pending').innerHTML=S.pending?'Changing to <b>'+esc(S.pending.title)+'</b><br>for '+S.pending.for+' s, confirming...':'';
 document.title=(S.level==='critical'?'⚠ ':'')+S.title+' - AED Monitor';
 $('notices').innerHTML=S.notices.map(n=>'<div class="notice '+esc(n.level)+'"><div><b>'+esc(n.title)+'</b>'+esc(n.detail)+'</div>'+
   (n.key==='view'?'<button class="btn x" data-rebase>View is fine</button>':'')+(n.key==='noalert'?'<button class="btn x" data-go="settings">Set up</button>':'')+'</div>').join('');
 $('m-last').textContent=S.last_flash?CN[S.last_flash.colour]+', '+dur(S.last_flash.ago)+' ago':'none yet';
 $('m-period').textContent=S.period?S.period+' s':'-';
 $('m-fpm').textContent=S.flashes_min.G+' green · '+S.flashes_min.R+' red';
 $('b-zoom').textContent=S.zoomed?'Zoom out':'Zoom in';
 $('m-ready').textContent=S.ready_24h==null?'-':Math.round(S.ready_24h*100)+'%';
 $('m-cam').textContent=S.frame_age==null||S.frame_age>15?'No picture':S.fps+' fps';
 $('m-audio').textContent=S.audio.enabled?S.audio.beeps+' beeps (2 min)':'Off';
 $('m-alerts').textContent=S.alerts.channels.length?S.alerts.channels.join(', '):'Not set';
 const sy=S.system||{},parts=[];if(sy.temp!=null)parts.push(sy.temp+'°C');if(sy.disk_free_mb!=null)parts.push((sy.disk_free_mb/1024).toFixed(1)+' GB free');
 $('m-sys').textContent=parts.join(' · ')||'-';
 $('vmsg').style.display=live&&(S.frame_age==null||S.frame_age>15)?'flex':'none';
 if(!edit){$('hint').textContent=S.finding?'Searching for the light... '+S.finding+' s. Keep the camera still.':
   (S.find_result||(S.roi?'The box shows where the status light is watched.':'Press Adjust box and drag around the AED status light, or press Auto-find.'));}
 $('b-find').disabled=!!S.finding||!!edit;
 drawOverlay();drawStrip();}
$('notices').onclick=async e=>{if(e.target.dataset.rebase!==undefined){await api('/api/rebase',{});toast('OK. The current view is now the reference.');}
 if(e.target.dataset.go)document.querySelector('nav button[data-t='+e.target.dataset.go+']').click();};

// video
// the live picture costs the Pi CPU: only on request, off after 2 min or when the tab is hidden
let live=false,liveTimer=null;
function liveOn(){live=true;clearTimeout(liveTimer);liveTimer=setTimeout(()=>edit?liveOn():liveOff(),120000);
 $('stream').src='/stream.mjpg?'+Date.now();$('stream').style.visibility='visible';$('vpaused').style.display='none';$('b-live').textContent='Hide live camera';}
function liveOff(){live=false;clearTimeout(liveTimer);$('stream').removeAttribute('src');$('stream').style.visibility='hidden';
 $('vpaused').style.display='flex';$('vmsg').style.display='none';$('b-live').textContent='Show live camera';}
$('b-live').onclick=()=>live?liveOff():liveOn();
document.addEventListener('visibilitychange',()=>{if(document.hidden&&live)liveOff();});
$('stream').onerror=()=>{if(live)setTimeout(()=>{if(live)$('stream').src='/stream.mjpg?'+Date.now()},3000);};
$('stream').onload=()=>drawOverlay();
function imgRect(){const v=$('video'),img=$('stream');const W=v.clientWidth,H=v.clientHeight;
 const iw=img.naturalWidth||4,ih=img.naturalHeight||3;const s=Math.min(W/iw,H/ih);
 return {x:(W-iw*s)/2,y:(H-ih*s)/2,w:iw*s,h:ih*s};}

// box overlay + editor: drag inside = move, drag a corner = resize, drag outside = new box
const HS=12;
function boxPx(roi){const r=imgRect();return {x:r.x+roi[0]*r.w,y:r.y+roi[1]*r.h,w:roi[2]*r.w,h:roi[3]*r.h};}
function drawOverlay(){const c=$('ov'),v=$('video');const dpr=devicePixelRatio||1;
 c.width=v.clientWidth*dpr;c.height=v.clientHeight*dpr;const g=c.getContext('2d');g.scale(dpr,dpr);
 const roi=edit||(S&&S.roi);if(!roi)return;const b=boxPx(roi),W=v.clientWidth,H=v.clientHeight;
 const col=edit?'#facc15':(S?CV[S.level]:'#3b82f6');
 g.fillStyle='rgba(0,0,0,.35)';g.fillRect(0,0,W,b.y);g.fillRect(0,b.y+b.h,W,H-b.y-b.h);g.fillRect(0,b.y,b.x,b.h);g.fillRect(b.x+b.w,b.y,W-b.x-b.w,b.h);
 g.strokeStyle=col;g.lineWidth=2.5;g.strokeRect(b.x,b.y,b.w,b.h);
 if(edit){g.fillStyle=col;for(const[px,py]of[[b.x,b.y],[b.x+b.w,b.y],[b.x,b.y+b.h],[b.x+b.w,b.y+b.h]])g.fillRect(px-HS/2,py-HS/2,HS,HS);}
 const lab=edit?'Adjusting':(S&&S.light?({G:'GREEN FLASH',R:'RED FLASH',U:'FLASH',g:'GREEN ON',r:'RED ON',D:'OFF',W:'WASHED OUT'}[S.light.kind]):'');
 if(lab){g.font='600 12px system-ui';const tw=g.measureText(lab).width+10;const ly=b.y>22?b.y-20:b.y+b.h+2;g.fillStyle=col;g.fillRect(b.x,ly,tw,18);g.fillStyle=edit?'#000':'#fff';g.fillText(lab,b.x+5,ly+13);}}
function pos(e){const r=imgRect(),b=$('ov').getBoundingClientRect();
 return [Math.min(Math.max((e.clientX-b.left-r.x)/r.w,0),1),Math.min(Math.max((e.clientY-b.top-r.y)/r.h,0),1)];}
function fix(r){let[x,y,w,h]=r;w=Math.min(Math.max(w,0.01),1);h=Math.min(Math.max(h,0.01),1);x=Math.min(Math.max(x,0),1-w);y=Math.min(Math.max(y,0),1-h);return[x,y,w,h];}
function startEdit(){edit=(S&&S.roi)?S.roi.slice():[0.42,0.4,0.16,0.2];$('video').classList.add('edit');$('boxbar').classList.remove('hidden');
 $('b-edit').classList.add('active');$('hint').textContent='Drag the box to move it, drag a corner to resize, or drag anywhere else to draw a new box. Arrow keys move it (Shift + arrows resize). Enter saves, Esc cancels.';drawOverlay();}
function endEdit(){edit=null;act=null;$('video').classList.remove('edit');$('boxbar').classList.add('hidden');$('b-edit').classList.remove('active');drawOverlay();}
async function saveBox(){if(!edit)return;const r=await api('/api/roi',{roi:edit});if(r.ok){endEdit();toast('Box saved. Watching the new area.');}else toast(r.error||'Could not save the box.');}
$('b-edit').onclick=()=>{if(!edit&&!live)liveOn();edit?endEdit():startEdit();};
$('b-cancel').onclick=endEdit;$('b-savebox').onclick=saveBox;
function nudge(k,big){if(!edit)return;const s=big?0.02:0.005;let[x,y,w,h]=edit;
 if(k==='ArrowLeft')x-=s;else if(k==='ArrowRight')x+=s;else if(k==='ArrowUp')y-=s;else if(k==='ArrowDown')y+=s;
 else if(k==='w+'){x-=s/2;w+=s}else if(k==='w-'){x+=s/2;w-=s}else if(k==='h+'){y-=s/2;h+=s}else if(k==='h-'){y+=s/2;h-=s}
 edit=fix([x,y,w,h]);drawOverlay();}
$('boxbar').onclick=e=>{const k=e.target.closest('button')?.dataset.k;if(k)nudge(k,e.shiftKey);};
document.addEventListener('keydown',e=>{if(!edit||/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName))return;
 const map={ArrowLeft:'w-',ArrowRight:'w+',ArrowUp:'h+',ArrowDown:'h-'};
 if(e.key in map){e.preventDefault();nudge(e.shiftKey?map[e.key]:e.key,false);}
 else if(e.key==='Enter'){e.preventDefault();saveBox();}else if(e.key==='Escape')endEdit();});
$('ov').onpointerdown=e=>{if(!edit)return;e.preventDefault();$('ov').setPointerCapture(e.pointerId);
 const p=pos(e),b=boxPx(edit),bb=$('ov').getBoundingClientRect(),mx=e.clientX-bb.left,my=e.clientY-bb.top;
 const corners={nw:[b.x,b.y],ne:[b.x+b.w,b.y],sw:[b.x,b.y+b.h],se:[b.x+b.w,b.y+b.h]};
 for(const k in corners){if(Math.abs(mx-corners[k][0])<=HS&&Math.abs(my-corners[k][1])<=HS){act={mode:'resize',k,r0:edit.slice()};return;}}
 if(mx>=b.x&&mx<=b.x+b.w&&my>=b.y&&my<=b.y+b.h){act={mode:'move',p0:p,r0:edit.slice()};return;}
 act={mode:'new',p0:p};edit=[p[0],p[1],0.01,0.01];drawOverlay();};
$('ov').onpointermove=e=>{if(!act)return;const p=pos(e);
 if(act.mode==='move'){const r=act.r0;edit=fix([r[0]+p[0]-act.p0[0],r[1]+p[1]-act.p0[1],r[2],r[3]]);}
 else{let ax,ay;if(act.mode==='new'){[ax,ay]=act.p0;}else{const r=act.r0;ax=act.k.includes('w')?r[0]+r[2]:r[0];ay=act.k.includes('n')?r[1]+r[3]:r[1];}
  edit=fix([Math.min(ax,p[0]),Math.min(ay,p[1]),Math.abs(p[0]-ax),Math.abs(p[1]-ay)]);}
 drawOverlay();};
$('ov').onpointerup=()=>{act=null;};
$('b-find').onclick=async()=>{if(!live)liveOn();const r=await api('/api/find',{});toast(r.ok?'Searching for the flashing light for about '+((CFG&&CFG.detection.find_seconds)||30)+' s. Keep the camera still.':r.error);};
$('b-zoom').onclick=async()=>{const r=await api('/api/zoom',{in:!(S&&S.zoomed)});toast(r.ok?'Camera restarting with the new zoom...':r.error);};
window.addEventListener('resize',()=>{drawOverlay();drawStrip();drawDay();});

// charts
function canvasCtx(c){const d=devicePixelRatio||1;c.width=c.clientWidth*d;c.height=c.clientHeight*d;const g=c.getContext('2d');g.scale(d,d);return g}
function drawStrip(){if(!S)return;const c=$('strip'),g=canvasCtx(c),W=c.clientWidth,H=c.clientHeight;const n=S.live.length,w=W/n;
 const col={G:'#22c55e',R:'#ef4444',U:'#a855f7',g:'#86efac',r:'#fca5a5',D:'#3a414c',W:'#e5e7eb',N:'transparent'};
 for(let i=0;i<n;i++){g.fillStyle=col[S.live[i]];g.fillRect(i*w,4,Math.ceil(w),H-8);}}
let DAY=null;
async function loadDay(){try{DAY=await api('/api/history?hours=24');drawDay();}catch(e){} setTimeout(loadDay,60000);}
function drawDay(){if(!DAY)return;const c=$('day'),g=canvasCtx(c),W=c.clientWidth,H=c.clientHeight;
 const t1=Date.now()/1000,t0=t1-86400,x=t=>(t-t0)/86400*W;
 for(const m of DAY.minutes){g.fillStyle=CV[SL[m[1]]||'info'];g.fillRect(x(m[0]),6,Math.max(W/1440,1)+0.5,H-12);}
 const ax=[];for(let i=0;i<=4;i++){const d=new Date((t0+i*21600)*1000);ax.push('<span>'+d.toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})+'</span>')}
 $('dayaxis').innerHTML=ax.join('');}
async function loadRecent(){try{const ev=await api('/api/events?limit=8');
 $('recent').innerHTML=ev.map(e=>'<li class="'+esc(e.level)+'"><span class="dot"></span><div><div>'+esc(e.message)+'</div><div class="t">'+tm(e.ts)+'</div></div></li>').join('')||'<li class="muted">No events yet</li>';}catch(e){}
 setTimeout(loadRecent,10000);}

// events + snapshots
let EV=[];
async function loadEvents(){EV=await api('/api/events?limit=1000');
 $('evbody').innerHTML=EV.map(e=>'<tr class="'+esc(e.level)+'"><td>'+tm(e.ts)+'</td><td><span class="badge">'+esc(e.status)+'</span></td><td>'+esc(e.message)+'</td><td>'+(e.snapshot?'<a href="/snapshots/'+encodeURIComponent(e.snapshot)+'" target="_blank" rel="noopener">view</a>':'')+'</td></tr>').join('');}
const cell=v=>{v=String(v??'');if(/^[=+\-@\t\r]/.test(v))v="'"+v;return '"'+v.replace(/"/g,'""')+'"'};
$('b-csv').onclick=()=>{const rows=[['time','level','status','message','snapshot']].concat(EV.map(e=>[new Date(e.ts*1000).toISOString(),e.level,e.status,e.message,e.snapshot]));
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.map(r=>r.map(cell).join(',')).join('\n')],{type:'text/csv'}));a.download='aed_events.csv';a.click();};
async function loadSnaps(){const s=await api('/api/snapshots');
 $('snaps').innerHTML=s.map(n=>{const m=n.match(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)_(\w+)/);const lab=m?m[3]+'/'+m[2]+' '+m[4]+':'+m[5]+' · '+m[7]:n;const u='/snapshots/'+encodeURIComponent(n);
  return '<a href="'+u+'" target="_blank" rel="noopener"><img loading="lazy" src="'+u+'">'+esc(lab)+'</a>'}).join('')||'<p class="muted">No snapshots yet.</p>';}

// settings
const F=[
 ['Site',[['site.name','Name','text','Shown in alerts'],['site.location','Location','text','e.g. Reception, 1st floor']]],
 ['Camera',[['camera.format','Picture format','sel',null,['yuv','mjpeg']],['camera.fps','Frames per second','num','25 catches the 50 ms flash. Lower only if the Pi is too slow'],['camera.ev','Exposure (EV)','num','Lower = darker. -1 to -2 keeps the flash colour readable'],['camera.shutter','Shutter (µs)','num','0 = automatic'],['camera.flip','Rotate picture 180°','bool'],['camera.width','Width (px)','num','multiple of 64'],['camera.height','Height (px)','num'],['camera.quality','Live view JPEG quality','num','30-95']]],
 ['Detection',[['detection.flash_timeout','Detection window (s)','num','Defibtech flashes every ~5 s; 30 s = 6 flashes'],['detection.confirm_seconds','Confirm time (s)','num','Status must hold this long before it changes'],['detection.flash_delta','Flash brightness jump','num','8-200. Lower = more sensitive'],['detection.min_sat','Colour strength (0-1)','num','0.5 = measured on a real DDU-100'],['detection.min_bright','Min brightness of a lit LED','num','0-255, measured 170+'],['detection.min_frac','Share of box that lights','num','0.005-0.9'],['detection.steady_seconds','Steady after (s)','num','Light on this long = steady'],['detection.period_min','Normal period from (s)','num'],['detection.period_max','Normal period to (s)','num'],['detection.find_seconds','Auto-find time (s)','num'],['detection.auto_refind','Search again if light is lost','bool','Finds the light if the AED or camera moved'],['detection.refind_after','Search after (s)','num']]],
 ['Sound (USB microphone)',[['audio.enabled','Listen for beeps','bool'],['audio.device','ALSA device','text','e.g. plughw:1,0 (see: arecord -l)'],['audio.freq_min','Lowest tone (Hz)','num'],['audio.freq_max','Highest tone (Hz)','num','max 3900'],['audio.min_rms','Min loudness','num'],['audio.tone_ratio','Tone purity (0-1)','num'],['audio.beeps_for_alert','Beeps in 2 min = alert','num']]],
 ['Alert rules',[['alerts.min_level','Alert from level','sel',null,['warning','critical']],['alerts.repeat_hours','Repeat every (hours)','num','0 = no reminders'],['alerts.send_recovery','Send "back to ready"','bool'],['alerts.heartbeat_hour','Daily "still running" hour','num','0-23, -1 = off. If it stops arriving, check the Pi.'],['alerts.max_per_hour','Max alerts per hour','num','Flood protection'],['alerts.ping_url','Dead-man\'s switch URL','text','e.g. healthchecks.io ping URL, called every 5 min']]],
 ['Telegram',[['alerts.telegram.enabled','Enabled','bool'],['alerts.telegram.token','Bot token','secret'],['alerts.telegram.chat_id','Chat ID','text']]],
 ['WhatsApp (CallMeBot)',[['alerts.whatsapp.enabled','Enabled','bool'],['alerts.whatsapp.phone','Phone (+91...)','text'],['alerts.whatsapp.apikey','API key','secret']]],
 ['Email',[['alerts.email.enabled','Enabled','bool'],['alerts.email.host','SMTP server','text','e.g. smtp.gmail.com'],['alerts.email.port','Port','num'],['alerts.email.tls','Use TLS','bool'],['alerts.email.user','Username','text'],['alerts.email.password','Password','secret','Gmail: use an app password'],['alerts.email.sender','From','text'],['alerts.email.to','To','text','Comma-separated']]],
 ['Webhook',[['alerts.webhook.enabled','Enabled','bool'],['alerts.webhook.url','URL','text','JSON POST on every alert']]],
 ['Dashboard & storage',[['web.password','Dashboard password','secret','Any user name works. Keep it safe.'],['web.on_demand','Dashboard only when I ask (needs a restart)','bool','On: it is off until you run  python3 aedmon.py --dashboard  on the Pi. Saves power.'],['storage.retention_days','Keep history (days)','num'],['storage.max_snapshots','Max snapshots','num']]],
];
const get=(o,p)=>p.split('.').reduce((a,k)=>a&&a[k],o);
function setp(o,p,v){const k=p.split('.');let a=o;k.slice(0,-1).forEach(x=>a=a[x]=a[x]||{});a[k.at(-1)]=v;}
async function loadUpd(){try{const i=await api('/api/update/info');
 if(!i.available){$('u-info').textContent='Version '+i.version+'. Updates not set up: '+i.reason;$('b-ucheck').disabled=true;return;}
 $('u-info').textContent='Version '+i.version+' · '+i.commit+' · '+i.subject+' ('+i.date+')';$('b-uundo').classList.toggle('hidden',!i.undo);}catch(e){}}
$('b-ucheck').onclick=async()=>{$('b-ucheck').disabled=true;$('u-changes').innerHTML='<li class="muted">Checking GitHub...</li>';
 const r=await api('/api/update/check',{});$('b-ucheck').disabled=false;
 if(!r.ok){$('u-changes').innerHTML='<li>'+esc(r.error)+'</li>';return;}
 if(!r.behind){$('u-changes').innerHTML='<li class="ok"><span class="dot"></span>You have the newest version.</li>';$('b-uapply').classList.add('hidden');return;}
 $('u-changes').innerHTML='<li class="info"><span class="dot"></span><b>'+r.behind+' new change(s):</b></li>'+r.changes.map(c=>'<li class="info"><span class="dot"></span>'+esc(c)+'</li>').join('')+
  (r.local_changes.length?'<li class="warning"><span class="dot"></span>Files were edited on the Pi and would be overwritten: '+esc(r.local_changes.join(', '))+'</li>':'');
 $('b-uapply').classList.remove('hidden');};
async function doUpd(path,question){if(!confirm(question))return;const r=await api(path,{});toast(r.ok?r.message:r.error);
 if(r.restart){$('u-changes').innerHTML='<li class="info"><span class="dot"></span>Restarting with the new version. This page reloads in 30 seconds...</li>';setTimeout(()=>location.reload(),30000);}}
$('b-uapply').onclick=()=>doUpd('/api/update/apply','Install the new version now? The monitor restarts (about 30 s).');
$('b-uundo').onclick=()=>doUpd('/api/update/undo','Go back to the version before the last update?');
async function loadSettings(){loadUpd();CFG=await api('/api/config');
 $('settings').innerHTML=F.map(([title,fields])=>'<div class="card"><h3>'+title+'</h3>'+fields.map(([p,l,t,h,opts])=>{
  const v=get(CFG,p);let inp;
  if(t==='bool')inp='<input type="checkbox" data-p="'+p+'" data-t="bool"'+(v?' checked':'')+'>';
  else if(t==='sel')inp='<select data-p="'+p+'" data-t="text">'+opts.map(o=>'<option'+(o===v?' selected':'')+'>'+o+'</option>').join('')+'</select>';
  else if(t==='secret')inp='<input type="password" autocomplete="new-password" data-p="'+p+'" data-t="secret" data-set="'+(v==='__set__'?1:0)+'" placeholder="'+(v==='__set__'?'saved - type to change':'')+'">';
  else inp='<input type="'+(t==='num'?'number" step="any':'text')+'" data-p="'+p+'" data-t="'+t+'" value="'+esc(v)+'">';
  return '<div class="field"><label>'+l+(h?'<small>'+esc(h)+'</small>':'')+'</label>'+inp+'</div>';}).join('')+'</div>').join('');}
$('b-save').onclick=async()=>{const out={};document.querySelectorAll('[data-p]').forEach(el=>{let v;
  if(el.dataset.t==='bool')v=el.checked;else if(el.dataset.t==='num')v=Number(el.value);
  else if(el.dataset.t==='secret')v=el.value||(el.dataset.set==='1'?'__set__':'');else v=el.value;setp(out,el.dataset.p,v);});
 if(out.web&&out.web.password==='')return toast('The dashboard password cannot be empty.');
 const r=await api('/api/config',out);if(r.ok){CFG=r.config;toast('Settings saved.');loadSettings();}else toast('Could not save settings.');};
$('b-test').onclick=async()=>{const r=await api('/api/test-alert',{});toast(r.ok?'Test alert queued for: '+r.channels.join(', '):r.error);};

poll();loadDay();loadRecent();
</script></body></html>"""


# --------------------------------------------------------------------------
# Service installation
# --------------------------------------------------------------------------
def install_service(cfg_path, data_dir, port):
    if os.geteuid() != 0:
        sys.exit("Run with sudo:  sudo python3 %s --install-service" % os.path.abspath(__file__))
    user = os.environ.get("SUDO_USER") or "root"
    unit = """[Unit]
Description=AED Monitor
After=network-online.target
Wants=network-online.target

[Service]
Type=notify
NotifyAccess=main
User={user}
ExecStart={py} {script} --config {cfg} --data {data}{port}
Restart=always
RestartSec=5
WatchdogSec=90
NoNewPrivileges=yes
# below normal priority: Wi-Fi and SSH must never wait for the camera analysis
Nice=10

[Install]
WantedBy=multi-user.target
""".format(user=user, py=sys.executable, script=os.path.abspath(__file__),
           cfg=os.path.abspath(cfg_path), data=os.path.abspath(data_dir),
           port=(" --port %d" % port) if port else "")
    with open("/etc/systemd/system/aed-monitor.service", "w") as f:
        f.write(unit)
    if user != "root":
        shutil.chown(data_dir, user, user)
        for root, dirs, files in os.walk(data_dir):
            for n in dirs + files:
                shutil.chown(os.path.join(root, n), user, user)
        if os.path.exists(cfg_path):
            shutil.chown(cfg_path, user, user)
    subprocess.run(["systemctl", "disable", "--now", "aedmon"], stderr=subprocess.DEVNULL)
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "enable", "aed-monitor"], check=True)
    subprocess.run(["systemctl", "restart", "aed-monitor"], check=True)
    print("Installed and started aed-monitor.service (old 'aedmon' service turned off).")
    print("  status:  systemctl status aed-monitor")
    print("  logs:    journalctl -u aed-monitor -f")


class DualStackServer(ThreadingHTTPServer):
    """Listens on IPv6 and IPv4 at once (aedpi.local often resolves to IPv6)."""
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (AttributeError, OSError):
            pass
        super().server_bind()


def make_server(host, port, handler):
    if host in ("", "::", "0.0.0.0"):
        try:
            return DualStackServer(("::", port), handler)
        except OSError as e:
            if e.errno == 98:          # port busy: report it, do not hide it
                raise
            log.warning("IPv6 not available (%s), using IPv4 only", e)
            host = "0.0.0.0"
    return ThreadingHTTPServer((host, port), handler)


class WebControl:
    """The dashboard is a switch: off until `python3 aedmon.py --dashboard` asks for it.

    The command writes data/dashboard.json; this class (called once a second) opens or
    closes the web server accordingly and reports back in data/dashboard.state. Monitoring,
    alerts and snapshots never depend on the dashboard."""

    def __init__(self, mon, host, port, data_dir):
        self.mon, self.host, self.port = mon, host, port
        self.cmd_file = os.path.join(data_dir, "dashboard.json")
        self.state_file = os.path.join(data_dir, "dashboard.state")
        self.server, self.until, self.seen, self.error = None, None, None, ""
        cmd = self.read()
        if cmd and cmd.get("mode") != "always":    # an old "N minutes" request from before a restart
            try:
                os.remove(self.cmd_file)
            except OSError:
                pass
        mon.web_off.set()

    def read(self):
        try:
            with open(self.cmd_file) as f:
                cmd = json.load(f)
            return cmd if isinstance(cmd, dict) else None
        except (OSError, ValueError):
            return None

    def open(self):
        try:
            server = make_server(self.host, self.port, make_handler(self.mon))
        except OSError as e:
            self.error = "Cannot open port %d (%s)" % (self.port, e.strerror)
            log.error("dashboard: %s", self.error)
            return False
        server.daemon_threads = True
        self.mon.web_off.clear()
        threading.Thread(target=server.serve_forever, daemon=True, name="web").start()
        self.server, self.error = server, ""
        log.info("dashboard ON (port %d)", self.port)
        return True

    def close(self):
        self.mon.web_off.set()               # open live views end themselves
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
            log.info("dashboard OFF")

    def step(self, now):
        cmd = self.read()
        if cmd and cmd.get("t") != self.seen:
            self.seen = cmd.get("t")
            mode = cmd.get("mode")
            if mode == "off":
                self.close()
                self.until = None
            elif mode in ("on", "always"):
                if self.server or self.open():
                    minutes = min(max(int(cmd.get("minutes") or 30), 1), 24 * 60)
                    self.until = None if mode == "always" else now + 60 * minutes
            self.write_state(now)
        elif self.server and self.until is not None and now >= self.until:
            self.close()
            self.until = None
            self.write_state(now)

    def write_state(self, now):
        left = None if self.until is None else max(0, int((self.until - now) / 60 + 0.99))
        state = {"t": self.seen, "on": bool(self.server), "minutes_left": left,
                 "port": self.port, "error": self.error}
        tmp = self.state_file + ".tmp"
        try:
            with open(tmp, "w") as f:
                json.dump(state, f)
            os.replace(tmp, self.state_file)
        except OSError:
            log.exception("dashboard state")


def dashboard_command(args):
    """python3 aedmon.py --dashboard [N | off | always]"""
    arg = str(args.dashboard).strip().lower()
    if arg in ("off", "always"):
        mode, minutes = arg, 0
    else:
        try:
            mode, minutes = "on", int(arg)
        except ValueError:
            sys.exit("Use:  --dashboard   or   --dashboard 60   or   --dashboard always   or   --dashboard off")
    cmd = {"t": "%.3f-%d" % (time.time(), os.getpid()), "mode": mode, "minutes": minutes}
    path = os.path.join(args.data, "dashboard.json")
    with open(path + ".tmp", "w") as f:
        json.dump(cmd, f)
    os.replace(path + ".tmp", path)
    state = {}
    for _ in range(30):                       # the monitor answers within a second or two
        time.sleep(1)
        try:
            with open(os.path.join(args.data, "dashboard.state")) as f:
                state = json.load(f)
        except (OSError, ValueError):
            continue
        if state.get("t") == cmd["t"]:
            break
    else:
        sys.exit("The monitor did not answer. Is it running?  systemctl status aed-monitor")
    if state.get("error"):
        sys.exit("Could not switch the dashboard on: " + state["error"])
    if not state.get("on"):
        print("Dashboard is OFF.")
        return
    left = state.get("minutes_left")
    print("Dashboard is ON %s." % ("until you switch it off (--dashboard off)" if left is None else
                                   "for %d minutes (then it switches off by itself)" % left))
    names = [socket.gethostname()]
    for cmdline in (["tailscale", "ip", "-4"], ["hostname", "-I"]):
        try:
            out = subprocess.run(cmdline, capture_output=True, text=True, timeout=5).stdout.split()
            names += [a for a in out if "." in a and ":" not in a][:2]
        except (OSError, subprocess.SubprocessError):
            pass
    for n in dict.fromkeys(names):
        print("  http://%s:%d" % (n, state["port"]))
    try:
        with open(args.config) as f:
            print("Password:", json.load(f)["web"]["password"] or "(none)", "  (any user name)")
    except (OSError, ValueError, KeyError):
        pass


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="AED status light monitor")
    ap.add_argument("--config", default=os.path.join(HERE, "aedmon_config.json"))
    ap.add_argument("--data", default=os.path.join(HERE, "data"), help="database, logs, snapshots")
    ap.add_argument("--port", type=int, help="dashboard port (overrides config)")
    ap.add_argument("--demo", action="store_true", help="simulated AED, no camera needed")
    ap.add_argument("--dashboard", nargs="?", const="30", metavar="MINUTES|off|always",
                    help="switch the dashboard on (default 30 minutes), on for good, or off")
    ap.add_argument("--show-password", action="store_true", help="print the dashboard password")
    ap.add_argument("--install-service", action="store_true", help="start on boot (needs sudo)")
    ap.add_argument("--update", action="store_true", help="install the newest version from GitHub")
    ap.add_argument("--rollback", action="store_true", help="go back to the version before the last update")
    ap.add_argument("--force", action="store_true", help="with --update: overwrite files edited on the Pi")
    args = ap.parse_args()

    os.makedirs(args.data, exist_ok=True)
    if args.install_service:
        return install_service(args.config, args.data, args.port)
    if args.update or args.rollback:
        up = Updater(args.data)
        try:
            if args.update:
                st = up.check()
                if not st["behind"]:
                    print("You already have the newest version.")
                    return
                print("%d new change(s):" % st["behind"])
                for c in st["changes"]:
                    print("  " + c)
                done = up.apply(force=args.force)
            else:
                done = up.undo()
        except Exception as e:
            sys.exit("Update failed: %s" % e)
        print("Now at: %s" % done)
        print("Restart the monitor to use it:\n"
              "  service:  sudo systemctl restart aed-monitor\n"
              "  test run: pkill -f aedmon.py; nohup python3 aedmon.py > run.log 2>&1 &")
        return
    if args.dashboard is not None:
        return dashboard_command(args)
    if args.show_password:
        try:
            with open(args.config) as f:
                print("Dashboard password:", json.load(f)["web"]["password"] or "(none)")
        except (OSError, ValueError, KeyError):
            print("No password yet. Start the monitor once to create one.")
        return

    # only one copy may run: two would fight over the camera
    lock = open(os.path.join(args.data, "aedmon.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("AED Monitor is already running (maybe as the aed-monitor service).\n"
                 "Stop it first:  sudo systemctl stop aed-monitor")

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.handlers.RotatingFileHandler(os.path.join(args.data, "aedmon.log"),
                                              maxBytes=1_000_000, backupCount=3)
    sh = logging.StreamHandler()
    for h in (fh, sh):
        h.setFormatter(fmt)
        log.addHandler(h)
    log.setLevel(logging.INFO)

    up = Updater(args.data)
    if up.guard_startup():                     # new version kept failing: old one restored
        lock.close()
        os.execv(sys.executable, [sys.executable] + sys.argv)
    try:
        mon = Monitor(args.config, args.data, demo=args.demo)
    except Exception:
        if up.pending():                       # crashed right after an update: go back
            log.exception("start-up failed after an update")
            with open(up.pending_file) as f:
                up.rollback_to(json.load(f)["prev"])
            lock.close()
            os.execv(sys.executable, [sys.executable] + sys.argv)
        raise
    if not mon.cfg["web"]["password"]:
        alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
        mon.cfg["web"]["password"] = "-".join("".join(secrets.choice(alphabet) for _ in range(4))
                                              for _ in range(3))
        print("\n" + "=" * 60 + "\n  Dashboard password created:  %s\n"
              "  (any user name). Show it again with:  python3 aedmon.py --show-password\n"
              % mon.cfg["web"]["password"] + "=" * 60 + "\n", flush=True)
    mon.save_config()
    port = args.port or mon.cfg["web"]["port"]
    host = mon.cfg["web"]["host"]
    on_demand = mon.cfg["web"]["on_demand"] and not args.demo
    server = None
    if not on_demand:
        try:
            server = make_server(host, port, make_handler(mon))
        except OSError as e:
            sys.exit("Cannot open port %d (%s).\nSomething else is using it. Find it with:  "
                     "sudo ss -ltnp | grep %d\nor start on another port:  python3 aedmon.py --port %d"
                     % (port, e.strerror, port, port + 1))
        server.daemon_threads = True
    mon.start()
    log.info("AED Monitor %s started%s. Dashboard: %s", VERSION, " (demo)" if args.demo else "",
             "http://<this-pi>:%d" % port if server else "off - switch it on with: python3 aedmon.py --dashboard")
    mon.alerter.notice("start", "info", "Monitor started",
                       "AED Monitor is running. If you get this unexpectedly, "
                       "the Pi restarted (power cut or crash).", cooldown=600)
    try:
        if server:
            server.serve_forever()
        else:
            ctl = WebControl(mon, host, port, args.data)
            while True:
                time.sleep(1)
                ctl.step(mono())
    except KeyboardInterrupt:
        log.info("stopped")


if __name__ == "__main__":
    main()
