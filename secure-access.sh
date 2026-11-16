#!/bin/bash
# Makes the dashboard reachable ONLY through Tailscale, encrypted (HTTPS), instead of plain HTTP on the whole network.
#
#   ./secure-access.sh on       dashboard listens only inside the Pi; Tailscale gives it https://<name>.<tailnet>.ts.net
#   ./secure-access.sh off      back to the old way: http://aedpi:8080 on the local network
#   ./secure-access.sh status   show what is set now
#
# Needs: Tailscale installed and signed in on this Pi, and HTTPS switched on for your tailnet
# (admin page: https://login.tailscale.com/admin/dns  ->  "Enable HTTPS"). Run as your normal user (it asks for sudo).
set -e
cd "$(dirname "$0")"
CFG="$PWD/aedmon_config.json"
PORT=$(python3 -c "import json;print(json.load(open('$CFG'))['web'].get('port',8080))" 2>/dev/null || echo 8080)
setHost() { # $1 = new web.host value
  sudo systemctl stop aed-monitor
  python3 - "$CFG" "$1" <<'PY'
import json, os, sys
p, h = sys.argv[1], sys.argv[2]
c = json.load(open(p)); c.setdefault("web", {})["host"] = h
t = p + ".tmp"; fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f: json.dump(c, f, indent=2)
os.replace(t, p)
PY
  sudo systemctl start aed-monitor
}
case "$1" in
  on)
    command -v tailscale >/dev/null || { echo "Tailscale is not installed. See COMMANDS.md (Tailscale)."; exit 1; }
    tailscale status >/dev/null 2>&1 || { echo "Tailscale is not signed in. Run: sudo tailscale up"; exit 1; }
    [ -f "$CFG" ] || { echo "No $CFG yet: start the monitor once first."; exit 1; }
    echo "1. Tailscale HTTPS front door for port $PORT ..."
    sudo tailscale serve --bg --https=443 "http://127.0.0.1:$PORT" || { echo "Failed. Is HTTPS enabled for your tailnet? (admin page > DNS > Enable HTTPS)"; exit 1; }
    echo "2. Dashboard now listens only inside this Pi (127.0.0.1) ..."
    setHost 127.0.0.1
    echo; echo "Done. Open it (from a device on your Tailscale) at:"
    tailscale serve status | head -3
    echo "To go back: ./secure-access.sh off" ;;
  off)
    sudo tailscale serve --https=443 off 2>/dev/null || sudo tailscale serve reset 2>/dev/null || true
    setHost ""
    echo "Done. Back to http://$(hostname):$PORT on the local network (not encrypted)." ;;
  status)
    python3 -c "import json;h=json.load(open('$CFG'))['web'].get('host','');print('dashboard listens on:', h or 'ALL networks (plain HTTP)')"
    tailscale serve status 2>/dev/null || echo "(Tailscale serve is not set)" ;;
  *) sed -n 2,10p "$0"; exit 1 ;;
esac
