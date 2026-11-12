#!/usr/bin/env python3
"""
AED Monitor - Wi-Fi setup mode

When the Pi has had no Wi-Fi connection for a few minutes, it opens its own
password-protected network "AED-Setup-<hostname>". Join it with a phone: a
setup page opens (or go to http://10.42.0.1), pick the site's Wi-Fi, type the
password, and the Pi joins that network. If the Wi-Fi it knows comes back
(for example a phone hotspot), it reconnects to it by itself.

Runs as root (switching Wi-Fi needs it), separately from aedmon.py.
  sudo python3 aed_setup.py --install         install and start the service
  sudo python3 aed_setup.py --show-password   show the setup network password
Needs NetworkManager (Raspberry Pi OS Bookworm/Trixie) and nothing else.
"""
import argparse
import html
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

IFACE = "wlan0"
AP_CON = "AED-Setup"
AP_IP = "10.42.0.1"                 # NetworkManager's address in "shared" (hotspot) mode
PASS_FILE = "/etc/aed-setup.pass"
CAPTIVE_CONF = "/etc/NetworkManager/dnsmasq-shared.d/aed-setup-captive.conf"
UNIT_FILE = "/etc/systemd/system/aed-setup.service"
OFFLINE_SECS = 180                  # no connection at all this long (after boot) -> open the setup network
RETRY_SECS = 300                    # in setup mode: try the known Wi-Fi again this often
RETRY_WAIT = 75                     # how long such a try may take

log = logging.getLogger("aed-setup")


def nmcli(*args, timeout=60):
    try:
        r = subprocess.run(["nmcli"] + list(args), capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 1, "timeout"


def split_terse(line):
    """Split one line of `nmcli -t` output (':' separates fields, '\\:' is a literal colon)."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur, esc = cur + ch, False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def wifi_state():
    """(state, connection name) of the Wi-Fi device, e.g. ('connected', 'netplan-wlan0-Nope')."""
    _, out = nmcli("-t", "-f", "DEVICE,STATE,CONNECTION", "dev")
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) >= 3 and f[0] == IFACE:
            return f[1], f[2]
    return "missing", ""


def online():
    state, con = wifi_state()
    return state == "connected" and con != AP_CON


def other_link_up():
    """True when Ethernet or a 4G modem is connected: the Pi is reachable, so no setup network is needed."""
    _, out = nmcli("-t", "-f", "DEVICE,TYPE,STATE", "dev")
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) >= 3 and f[1] in ("ethernet", "gsm", "cdma") and f[2] == "connected":
            return True
    return False


def scan():
    """Visible networks, strongest first: [(ssid, signal, security)]."""
    nmcli("dev", "wifi", "rescan", "ifname", IFACE, timeout=30)
    time.sleep(4)
    _, out = nmcli("-t", "-f", "SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "ifname", IFACE)
    best = {}
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) < 3 or not f[0] or f[0].startswith("AED-Setup"):
            continue
        sig = int(f[1]) if f[1].isdigit() else 0
        if f[0] not in best or sig > best[f[0]][0]:
            best[f[0]] = (sig, f[2])
    return sorted(((s, v[0], v[1]) for s, v in best.items()), key=lambda n: -n[1])


def ap_clients():
    try:
        r = subprocess.run(["iw", "dev", IFACE, "station", "dump"], capture_output=True, text=True,
                           timeout=10)
        return r.stdout.count("Station ")
    except (OSError, subprocess.TimeoutExpired):
        return 0


def setup_password():
    try:
        with open(PASS_FILE) as f:
            pw = f.read().strip()
        if len(pw) >= 8:
            return pw
    except OSError:
        pass
    pw = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))
    with open(os.open(PASS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(pw + "\n")
    return pw


class Setup:
    def __init__(self):
        self.lock = threading.Lock()
        self.networks = []
        self.message = ""
        self.busy = False          # a connection attempt from the page is running
        self.last_web = 0.0        # someone used the page recently: do not drop the network
        self.server = None

    # ---- setup network (access point) ----
    def ap_up(self):
        ssid = "AED-Setup-" + socket.gethostname()
        self.networks = scan()     # scan first: the radio cannot scan well while it is a hotspot
        _, names = nmcli("-t", "-f", "NAME", "con", "show")
        if AP_CON in names.splitlines():
            _, pmf = nmcli("-g", "802-11-wireless-security.pmf", "con", "show", AP_CON)
            if pmf.strip() not in ("1", "disable"):   # made by version 1, which left PMF on
                nmcli("con", "delete", AP_CON, timeout=120)
                names = ""
        if AP_CON not in names.splitlines():   # create once: saving settings is slow on a Pi Zero
            code, out = nmcli("--wait", "120", "con", "add", "type", "wifi", "ifname", IFACE,
                              "con-name", AP_CON, "autoconnect", "no", "ssid", ssid,
                              "802-11-wireless.mode", "ap", "802-11-wireless.band", "bg",
                              "ipv4.method", "shared", "ipv6.method", "disabled",
                              "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.proto", "rsn",
                              "wifi-sec.pairwise", "ccmp", "wifi-sec.group", "ccmp",
                              # the Pi's Wi-Fi chip cannot do PMF as a hotspot ("802.1X
                              # supplicant took too long to authenticate")
                              "wifi-sec.pmf", "disable",
                              "wifi-sec.psk", setup_password(), timeout=150)
            if code:
                log.error("could not create the setup network: %s", out)
                return False
        code, out = nmcli("con", "up", AP_CON, timeout=90)
        if code:
            log.error("could not start the setup network: %s", out)
            return False
        log.info("setup network '%s' is on, page at http://%s", ssid, AP_IP)
        self.start_web()
        return True

    def ap_down(self):
        self.stop_web()
        nmcli("con", "down", AP_CON, timeout=60)

    def ap_active(self):
        return wifi_state()[1] == AP_CON

    # ---- web page (only while the setup network is on, only on its address) ----
    def start_web(self):
        if self.server:
            return
        for _ in range(10):
            try:
                self.server = ThreadingHTTPServer((AP_IP, 80), make_handler(self))
                break
            except OSError:
                time.sleep(2)
        if self.server:
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        else:
            log.error("could not open the setup page on %s:80", AP_IP)

    def stop_web(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def connect(self, ssid, password):
        """Called from the page (in a thread): leave setup mode and join the chosen network."""
        time.sleep(3)              # let the "Connecting..." page reach the phone first
        log.info("joining '%s'", ssid)
        self.ap_down()
        args = ["--wait", "60", "dev", "wifi", "connect", ssid, "ifname", IFACE]
        if password:
            args += ["password", password]
        code, out = nmcli(*args, timeout=90)
        if code == 0 and online():
            con = wifi_state()[1]
            # keep retrying forever after a drop-out; Wi-Fi power saving off (Pi Zero W)
            nmcli("--wait", "180", "con", "modify", con, "connection.autoconnect-retries", "0",
                  "802-11-wireless.powersave", "2", timeout=200)
            log.info("connected to '%s'", ssid)
            with self.lock:
                self.message, self.busy = "", False
            return
        log.warning("could not join '%s': %s", ssid, out)
        nmcli("con", "delete", ssid)   # do not keep a network with a wrong password
        with self.lock:
            self.message = "Could not join \"%s\". Check the password and try again." % ssid
        self.ap_up()
        with self.lock:
            self.busy = False

    # ---- main loop ----
    def run(self):
        offline_since = None
        last_try = time.monotonic()
        while True:
            now = time.monotonic()
            with self.lock:
                busy = self.busy
            if busy:
                time.sleep(5)
                continue
            if self.ap_active():
                self.start_web()       # e.g. after a restart of this service
                # retry the known Wi-Fi now and then, but never while a phone uses the page
                if (now - last_try > RETRY_SECS and ap_clients() == 0
                        and now - self.last_web > RETRY_SECS):
                    last_try = now
                    log.info("trying the known Wi-Fi again")
                    self.ap_down()
                    deadline = time.monotonic() + RETRY_WAIT
                    while time.monotonic() < deadline and not online():
                        time.sleep(5)
                    if online():
                        log.info("back on Wi-Fi '%s', setup network off", wifi_state()[1])
                        offline_since = None
                        continue
                    self.ap_up()
            elif online():
                offline_since = None
                self.stop_web()
            elif other_link_up():          # Ethernet or 4G is up: no setup network needed
                offline_since = None
            else:
                offline_since = offline_since or now
                if now - offline_since >= OFFLINE_SECS and uptime() >= OFFLINE_SECS:
                    log.info("no Wi-Fi for %d s: opening the setup network", OFFLINE_SECS)
                    if self.ap_up():
                        last_try = time.monotonic()
                    else:
                        offline_since = now          # try again later
            time.sleep(15)


def uptime():
    try:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    except OSError:
        return 1e9


PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AED Monitor setup</title>
<style>body{{font-family:system-ui,sans-serif;margin:0;background:#f4f5f7;color:#111}}
main{{max-width:28rem;margin:0 auto;padding:16px}}h1{{font-size:1.3rem}}
.card{{background:#fff;border-radius:10px;padding:14px;margin:12px 0;box-shadow:0 1px 3px #0002}}
label.net{{display:flex;justify-content:space-between;padding:10px 4px;border-bottom:1px solid #eee}}
input[type=text],input[type=password]{{width:100%;box-sizing:border-box;padding:10px;font-size:1rem;margin:6px 0}}
button{{width:100%;padding:12px;font-size:1rem;background:#c62828;color:#fff;border:0;border-radius:8px}}
.err{{background:#fdecea;color:#8a1c1c;padding:10px;border-radius:8px}}small{{color:#666}}</style></head>
<body><main><h1>AED Monitor &ndash; Wi-Fi setup</h1><p><small>Device: {host}</small></p>{msg}
<form method="post" action="/connect"><div class="card"><b>Choose the site's Wi-Fi</b>{nets}
<p><small>Not in the list? Type its name:</small></p>
<input type="text" name="other" placeholder="Wi-Fi name" autocapitalize="off" autocorrect="off"></div>
<div class="card"><b>Wi-Fi password</b>
<input type="password" name="password" placeholder="Leave empty for an open network">
<button type="submit">Connect</button></div></form>
<p><small>Only 2.4 GHz networks work. Office networks with a login page do not work.</small></p>
</main></body></html>"""

DONE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Connecting</title></head>
<body style="font-family:system-ui,sans-serif;max-width:28rem;margin:0 auto;padding:16px">
<h1>Connecting to &ldquo;{ssid}&rdquo;&hellip;</h1>
<p>This setup network will now disappear. That is normal.</p>
<p>If <b>AED-Setup</b> comes back within about 2 minutes, the password was wrong: join it again
and retry.</p><p>Otherwise the monitor is online. Its dashboard is at port 8080 of the address the
site's router gives it.</p></body></html>"""


def make_handler(setup):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, body, code=200):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):      # every address shows the page, so phones open it by themselves
            setup.last_web = time.monotonic()
            with setup.lock:
                nets, msg = list(setup.networks), setup.message
            rows = "".join(
                '<label class="net"><span><input type="radio" name="ssid" value="{v}"{c}> {n}</span>'
                '<small>{s}%{l}</small></label>'.format(
                    v=html.escape(s, True), n=html.escape(s), s=sig, c=" checked" if i == 0 else "",
                    l=" &#128274;" if sec and sec != "--" else "")
                for i, (s, sig, sec) in enumerate(nets)) or "<p><small>No networks found.</small></p>"
            self.send(PAGE.format(host=html.escape(socket.gethostname()), nets=rows,
                                  msg='<p class="err">%s</p>' % html.escape(msg) if msg else ""))

        def do_POST(self):
            setup.last_web = time.monotonic()
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            form = urllib.parse.parse_qs(self.rfile.read(n).decode(errors="replace"))
            ssid = (form.get("other", [""])[0] or form.get("ssid", [""])[0]).strip()[:32]
            password = form.get("password", [""])[0][:63]
            if not ssid or (password and len(password) < 8):
                with setup.lock:
                    setup.message = ("Choose a network." if not ssid else
                                     "A Wi-Fi password has at least 8 characters.")
                self.send_response(303)
                self.send_header("Location", "/")
                self.end_headers()
                return
            with setup.lock:
                if setup.busy:
                    self.send(DONE.format(ssid=html.escape(ssid)))
                    return
                setup.busy, setup.message = True, ""
            self.send(DONE.format(ssid=html.escape(ssid)))
            threading.Thread(target=setup.connect, args=(ssid, password), daemon=True).start()
    return Handler


UNIT = """[Unit]
Description=AED Monitor Wi-Fi setup mode
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
ExecStart={py} {script}
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
"""


def install():
    if os.geteuid() != 0:
        sys.exit("Run with sudo:  sudo python3 %s --install" % os.path.abspath(__file__))
    if subprocess.run(["which", "dnsmasq"], capture_output=True).returncode:
        print("Installing dnsmasq-base (gives phones an address on the setup network)...")
        subprocess.run(["apt-get", "install", "-y", "dnsmasq-base"], check=True)
    os.makedirs(os.path.dirname(CAPTIVE_CONF), exist_ok=True)
    with open(CAPTIVE_CONF, "w") as f:   # every name -> the Pi, so phones show the page by themselves
        f.write("address=/#/%s\n" % AP_IP)
    with open(UNIT_FILE, "w") as f:
        f.write(UNIT.format(py=sys.executable, script=os.path.abspath(__file__)))
    pw = setup_password()
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "enable", "--now", "aed-setup"], check=True)
    print("Wi-Fi setup mode installed.")
    print("  After %d minutes without Wi-Fi the Pi opens:  AED-Setup-%s" % (OFFLINE_SECS // 60,
                                                                          socket.gethostname()))
    print("  Password of that network:  %s   (write it on a sticker on the case)" % pw)
    print("  Status:  systemctl status aed-setup      Log:  journalctl -u aed-setup")


def main():
    ap = argparse.ArgumentParser(description="AED Monitor Wi-Fi setup mode")
    ap.add_argument("--install", action="store_true", help="install and start as a service")
    ap.add_argument("--show-password", action="store_true", help="show the setup network password")
    a = ap.parse_args()
    if a.install:
        install()
        return
    if os.geteuid() != 0:
        sys.exit("Run with sudo.")
    if a.show_password:
        print(setup_password())
        return
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    Setup().run()


if __name__ == "__main__":
    main()
