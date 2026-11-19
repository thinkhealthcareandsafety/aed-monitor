#!/bin/bash
# Backup of everything that is NOT in GitHub: settings (alert keys, dashboard password, camera box, calibration),
# the history database, snapshots, saved Wi-Fi networks and the boot config.
#
#   ./backup.sh                    make a backup in ~/aed-backups (keeps the newest 7)
#   ./backup.sh --to /some/folder  put it somewhere else (a USB drive, a mounted share ...)
#   ./backup.sh --no-wifi          leave the Wi-Fi networks out (also what the daily timer does: it has no sudo)
#   ./backup.sh --keep 14          keep the newest 14 backups
#
# The file holds passwords and keys: never put it in GitHub. A backup on the same card or drive does NOT protect you
# when that card dies: copy it to your laptop too (see COMMANDS.md, "Backup and restore").
set -e
cd "$(dirname "$0")"
HERE="$PWD"
OUT="${AED_BACKUP_DIR:-$HOME/aed-backups}"; KEEP=7; WIFI=1
while [ $# -gt 0 ]; do
  case "$1" in
    --to) OUT="$2"; shift ;;
    --keep) KEEP="$2"; shift ;;
    --no-wifi) WIFI=0 ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)"; exit 1 ;;
  esac
  shift
done
[ -f aedmon_config.json ] || [ -f data/aedmon.db ] || { echo "Nothing to back up here (no aedmon_config.json and no data/aedmon.db). Run it inside the aed-monitor folder."; exit 1; }
mkdir -p "$OUT"; chmod 700 "$OUT"
STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT
NAME="aed-backup-$(hostname)-$(date +%F-%H%M%S)"
D="$STAGE/$NAME"; mkdir -p "$D"
[ -f aedmon_config.json ] && cp -p aedmon_config.json "$D/"
if [ -f data/aedmon.db ]; then       # a consistent copy of the live database (not a plain file copy)
  python3 - "$HERE/data/aedmon.db" "$D/aedmon.db" <<'PY'
import sqlite3, sys
s = sqlite3.connect(sys.argv[1]); d = sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()
PY
fi
[ -d data/snapshots ] && cp -a data/snapshots "$D/"
[ -f data/expiry_state.json ] && cp -p data/expiry_state.json "$D/"
if [ "$WIFI" = 1 ] && command -v sudo >/dev/null; then
  if sudo -n true 2>/dev/null || [ -t 0 ]; then
    mkdir -p "$D/wifi"
    sudo sh -c 'cp -a /etc/netplan/*.yaml /etc/NetworkManager/system-connections/*.nmconnection "$1" 2>/dev/null; chown -R "$2" "$1"' sh "$D/wifi" "$(id -u):$(id -g)" || true
  fi
fi
[ -r /boot/firmware/config.txt ] && cp /boot/firmware/config.txt "$D/boot-config.txt"
{ echo "host: $(hostname)"; echo "date: $(date -Is)"; echo "folder: $HERE"
  echo "version: $(sed -n 's/^VERSION = "\(.*\)"/\1/p' aedmon.py 2>/dev/null | head -1)"
  echo "commit: $(git rev-parse --short HEAD 2>/dev/null)"; } > "$D/MANIFEST.txt"
FILE="$OUT/$NAME.tgz"
tar czf "$FILE" -C "$STAGE" "$NAME"; chmod 600 "$FILE"
ls -1t "$OUT"/aed-backup-*.tgz 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm -f
echo "Backup written: $FILE ($(du -h "$FILE" | cut -f1))"
echo "Copy it OFF this Pi too. From your laptop (PowerShell):"
echo "  scp $(id -un)@$(hostname -I | awk '{print $1}'):$FILE ."
