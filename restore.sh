#!/bin/bash
# Put a backup made by backup.sh back on this Pi.
#
#   ./restore.sh aed-backup-....tgz            settings, history database, snapshots
#   ./restore.sh aed-backup-....tgz --wifi     also the saved Wi-Fi networks (then reboot)
#
# Run it inside the aed-monitor folder of the NEW Pi, after ./install-pi.sh. It stops the monitor, keeps a copy of what
# was there (aedmon_config.json.before-restore), puts the files back and starts the monitor. It does not touch
# Tailscale or the boot config (the old boot config is kept in the backup as boot-config.txt for reference).
set -e
cd "$(dirname "$0")"
HERE="$PWD"
FILE=""; WIFI=0
for a in "$@"; do
  case "$a" in
    --wifi) WIFI=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    -*) echo "Unknown option: $a (try --help)"; exit 1 ;;
    *) FILE="$a" ;;
  esac
done
[ -n "$FILE" ] && [ -f "$FILE" ] || { echo "Give the backup file:  ./restore.sh aed-backup-....tgz"; exit 1; }
[ -f aedmon.py ] || { echo "Run it from inside the aed-monitor folder."; exit 1; }
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
tar xzf "$FILE" -C "$T"
SRC="$(find "$T" -mindepth 1 -maxdepth 1 -type d | head -1)"
[ -n "$SRC" ] || { echo "That file does not look like a backup."; exit 1; }
[ -f "$SRC/MANIFEST.txt" ] && { echo "Backup contents:"; cat "$SRC/MANIFEST.txt"; echo; }
HAVE_SERVICE=0
if [ -z "$SKIP_SERVICE" ] && command -v systemctl >/dev/null && systemctl list-unit-files aed-monitor.service 2>/dev/null | grep -q aed-monitor; then
  HAVE_SERVICE=1; echo "Stopping the monitor ..."; sudo systemctl stop aed-monitor
fi
mkdir -p data
if [ -f "$SRC/aedmon_config.json" ]; then
  [ -f aedmon_config.json ] && cp -p aedmon_config.json aedmon_config.json.before-restore
  cp "$SRC/aedmon_config.json" aedmon_config.json; chmod 600 aedmon_config.json; echo "Restored: settings"
fi
if [ -f "$SRC/aedmon.db" ]; then
  [ -f data/aedmon.db ] && cp -p data/aedmon.db data/aedmon.db.before-restore
  rm -f data/aedmon.db-wal data/aedmon.db-shm
  cp "$SRC/aedmon.db" data/aedmon.db; echo "Restored: history database"
fi
[ -d "$SRC/snapshots" ] && { mkdir -p data/snapshots; cp -a "$SRC/snapshots/." data/snapshots/; echo "Restored: snapshots"; }
[ -f "$SRC/expiry_state.json" ] && cp "$SRC/expiry_state.json" data/ && echo "Restored: reminder state"
if [ "$WIFI" = 1 ] && [ -d "$SRC/wifi" ]; then
  for f in "$SRC"/wifi/*.yaml; do [ -f "$f" ] && sudo install -m 600 "$f" /etc/netplan/; done
  for f in "$SRC"/wifi/*.nmconnection; do [ -f "$f" ] && sudo install -m 600 "$f" /etc/NetworkManager/system-connections/; done
  echo "Restored: Wi-Fi networks (they apply after a reboot)"
fi
if [ "$HAVE_SERVICE" = 1 ]; then echo "Starting the monitor (takes 1 to 2 minutes) ..."; sudo systemctl start aed-monitor; fi
echo "Done. Check:  systemctl is-active aed-monitor ;  python3 aedmon.py --dashboard 60"
if [ -f "$SRC/boot-config.txt" ]; then echo "Note: the old boot config is in the backup (boot-config.txt). For the I2S microphone use ./install-pi.sh --i2s-mic."; fi
exit 0
