#!/usr/bin/env python3
"""
Live camera test for the AED monitor (nothing else runs: no detection, no alerts, no database).

    sudo systemctl stop aed-monitor           # the camera can only be used by one program
    python3 camtest.py                        # 10 minutes, 640x480, 10 fps
    python3 camtest.py 30 --size 320x240 --fps 15
    sudo systemctl start aed-monitor          # when finished

Open the address it prints (any user name + the printed password). It shows the live picture
exactly as the monitor sees it (same flip and brightness settings from aedmon_config.json) and
stops by itself after the given minutes. Only needs python3 and rpicam-apps.
"""
import argparse
import base64
import hmac
import http.server
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = b"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>AED camera test</title>
<body style="margin:0;background:#111;color:#ddd;font:16px sans-serif;text-align:center">
<p id=t style="margin:8px">Live camera test</p>
<img src="/stream" style="max-width:100%;border:2px solid #444">
<p><a style="color:#8cf" href="/snap.jpg" download="aed_snapshot.jpg">Save one photo</a></p>
<script>
setInterval(()=>fetch('/info').then(r=>r.json()).then(i=>{
 document.getElementById('t').textContent='Live camera test  |  '+i.fps+' fps  |  '+i.size+'  |  stops in '+i.left+' min'}).catch(()=>{
 document.getElementById('t').textContent='Stopped.'}),2000)
</script>"""


def camera_settings():
    try:
        with open(os.path.join(HERE, "aedmon_config.json")) as f:
            return json.load(f).get("camera", {})
    except (OSError, ValueError):
        return {}


class Camera:
    """Runs rpicam-vid (MJPEG) and keeps the newest complete JPEG picture."""

    def __init__(self, width, height, fps, quality):
        c = camera_settings()
        cmd = ["rpicam-vid", "-t", "0", "-n", "--width", str(width), "--height", str(height),
               "--framerate", str(fps), "--codec", "mjpeg", "--quality", str(quality),
               "--ev", str(c.get("ev", -1.0)), "-o", "-"]
        if c.get("flip", True):
            cmd += ["--hflip", "--vflip"]
        if c.get("shutter"):
            cmd += ["--shutter", str(int(c["shutter"]))]
        self.cmd = cmd
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.frame, self.seq, self.fps = None, 0, 0.0
        self.cond = threading.Condition()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buf, n, t0 = b"", 0, time.time()
        while True:
            chunk = self.proc.stdout.read1(65536)     # whatever has arrived (read() would wait for 64 KB)
            if not chunk:
                break
            buf += chunk
            while True:                       # a JPEG starts with FFD8 and ends with FFD9
                a = buf.find(b"\xff\xd8")
                if a < 0:
                    buf = b""
                    break
                b = buf.find(b"\xff\xd9", a + 2)
                if b < 0:
                    buf = buf[a:]
                    break
                jpg, buf = buf[a:b + 2], buf[b + 2:]
                with self.cond:
                    self.frame, self.seq = jpg, self.seq + 1
                    self.cond.notify_all()
                n += 1
                if time.time() - t0 >= 2:
                    self.fps, n, t0 = round(n / (time.time() - t0), 1), 0, time.time()
        with self.cond:                       # camera program ended
            self.frame = None
            self.cond.notify_all()

    def alive(self):
        return self.proc.poll() is None

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def make_handler(cam, password, size, end_time):
    expected = base64.b64encode(b"x:" + password.encode()).decode()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def setup(self):
            super().setup()
            self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def _ok(self):
            h = self.headers.get("Authorization", "")
            given = h[6:] if h.startswith("Basic ") else ""
            try:                              # any user name, only the password counts
                given = base64.b64encode(
                    b"x:" + base64.b64decode(given).decode("utf-8", "replace").split(":", 1)[1].encode()).decode()
            except (ValueError, IndexError):
                given = ""
            if hmac.compare_digest(given, expected):
                return True
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="AED camera test"')
            self.end_headers()
            return False

        def do_GET(self):
            try:
                if not self._ok():
                    return
                if self.path == "/":
                    self._send(200, "text/html; charset=utf-8", PAGE)
                elif self.path == "/info":
                    self._send(200, "application/json", json.dumps(
                        {"fps": cam.fps, "size": size, "left": max(0, round((end_time - time.time()) / 60, 1))}).encode())
                elif self.path.startswith("/snap.jpg"):
                    with cam.cond:
                        cam.cond.wait_for(lambda: cam.frame is not None, 5)
                        jpg = cam.frame
                    if jpg is None:
                        self._send(503, "text/plain", b"no picture yet")
                    else:
                        self._send(200, "image/jpeg", jpg)
                elif self.path.startswith("/stream"):
                    self._stream()
                else:
                    self._send(404, "text/plain", b"not found")
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass

        def _send(self, code, ctype, body):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            last = 0
            while time.time() < end_time:
                with cam.cond:
                    cam.cond.wait_for(lambda: cam.seq != last or not cam.alive(), 5)
                    jpg, last = cam.frame, cam.seq
                if jpg is None:
                    break
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpg)
                                 + jpg + b"\r\n")        # one write per picture (no 40 ms delay)
    return H


def addresses():
    out = []
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=5).stdout.split()
    except (OSError, subprocess.SubprocessError):
        pass
    return [a for a in out if ":" not in a]


def main():
    ap = argparse.ArgumentParser(description="Live camera test (nothing else runs)")
    ap.add_argument("minutes", nargs="?", type=float, default=10, help="stop after this many minutes (default 10)")
    ap.add_argument("--size", default="640x480", help="picture size, e.g. 640x480 or 320x240")
    ap.add_argument("--fps", type=int, default=10, help="pictures per second (default 10)")
    ap.add_argument("--quality", type=int, default=60, help="JPEG quality 1-100 (default 60)")
    ap.add_argument("--port", type=int, default=8081)
    a = ap.parse_args()
    try:
        w, h = (int(v) for v in a.size.lower().split("x"))
    except ValueError:
        sys.exit("--size must look like 640x480")
    w, h = w - w % 64, h - h % 16

    try:
        busy = subprocess.run(["systemctl", "is-active", "--quiet", "aed-monitor"]).returncode == 0
    except FileNotFoundError:
        busy = False
    if busy:
        sys.exit("The monitor is using the camera. Stop it first:\n"
                 "  sudo systemctl stop aed-monitor\n"
                 "and start it again afterwards:\n"
                 "  sudo systemctl start aed-monitor")

    try:
        cam = Camera(w, h, a.fps, a.quality)
    except FileNotFoundError:
        sys.exit("rpicam-vid is not installed (sudo apt install -y rpicam-apps).")
    time.sleep(3)
    if not cam.alive():
        sys.exit("The camera did not start. Check the ribbon cable: rpicam-hello --list-cameras")

    password = secrets.token_urlsafe(6)
    end_time = time.time() + a.minutes * 60
    size = "%dx%d" % (w, h)
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", a.port), make_handler(cam, password, size, end_time))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    print("Live camera test for %g minutes (%s, %d fps). Open one of:" % (a.minutes, size, a.fps))
    print("  http://%s:%d" % (socket.gethostname(), a.port))
    for ip in addresses():
        print("  http://%s:%d" % (ip, a.port))
    print("User name: anything.  Password: %s" % password)
    print("Press Ctrl+C to stop. Afterwards: sudo systemctl start aed-monitor")
    try:
        while time.time() < end_time and cam.alive():
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        cam.stop()
    print("Stopped. Start the monitor again:  sudo systemctl start aed-monitor")


if __name__ == "__main__":
    main()
