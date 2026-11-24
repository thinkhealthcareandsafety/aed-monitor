#!/bin/bash
# Enter the SIP account for the call button. The password is typed hidden and is only written to
# ~/.baresip/accounts (mode 600) on this unit. It is never stored in GitHub and never printed.
#
#   ./set-sip-account.sh               ask for user name, server (default sip.linphone.org), transport (default udp) and password
#   ./set-sip-account.sh --no-restart  only write the file
set -e
cd "$(dirname "$0")"
RESTART=1
[ "$1" = "--no-restart" ] && RESTART=0
[ "$(id -u)" = 0 ] && { echo "Run this as your normal user, without sudo in front."; exit 1; }
BDIR="${BARESIP_DIR:-$HOME/.baresip}"
[ -d "$BDIR" ] || { echo "Run ./setup-calls.sh first ($BDIR does not exist)."; exit 1; }
read -rp "SIP user name (for example aedpi01): " U
read -rp "SIP server [sip.linphone.org]: " DOM
DOM="${DOM:-sip.linphone.org}"
read -rp "Transport, udp or tls [udp]: " TP
TP="${TP:-udp}"
read -rsp "SIP password (typing is hidden): " P; echo
if ! [[ "$U" =~ ^[A-Za-z0-9._-]+$ ]]; then echo "The user name may only have letters, digits . _ -"; exit 1; fi
if ! [[ "$DOM" =~ ^[A-Za-z0-9.-]+$ ]]; then echo "The server name looks wrong."; exit 1; fi
if [ "$TP" != "udp" ] && [ "$TP" != "tls" ] && [ "$TP" != "tcp" ]; then echo "Transport must be udp, tls or tcp."; exit 1; fi
if [ -z "$P" ] || [[ "$P" =~ [\;\<\>\"\\[:space:]] ]]; then
  echo "The password is empty or has a space or one of ; < > \" \\ . Change the password on the provider's site to one without them."; exit 1
fi
umask 077
printf '<sip:%s@%s;transport=%s>;auth_pass=%s;mediaenc=srtp-mand\n' "$U" "$DOM" "$TP" "$P" > "$BDIR/accounts"
chmod 600 "$BDIR/accounts"
unset P
echo "Saved to $BDIR/accounts (mode 600)."
if [ "$RESTART" = 1 ] && systemctl list-unit-files aed-baresip.service >/dev/null 2>&1; then
  sudo systemctl restart aed-baresip.service
  echo "Restarted aed-baresip. Checking the registration in 8 seconds..."
  sleep 8
  python3 - <<'PY'
import baresip_ctl
try:
    c = baresip_ctl.Baresip(); c.open()
    r = c.command("reginfo")
    txt = (r or {}).get("data", "")
    print(txt.strip() or "no answer from baresip")
    print("REGISTERED: yes" if "OK" in txt and "\x1b[32m" in txt else "REGISTERED: not yet (wrong password, or no internet?)")
except Exception as e:
    print("Could not reach baresip:", e)
PY
fi
