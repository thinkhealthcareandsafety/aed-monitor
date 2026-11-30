#!/bin/bash
# One-time set-up of a fresh Raspberry Pi for the AED monitor (Pi Zero W, 3A+, 3B+, 4 ...).
#
#   git clone <this repository> ~/aed-monitor && cd ~/aed-monitor
#   (optional) copy your saved settings here first:  aedmon_config.json   <- never stored in GitHub
#   ./install-pi.sh                      # run as your normal user: it asks for sudo itself
#
# Options:
#   --power-guard         refuse "poweroff" and "halt" (only "reboot" works): for Pis nobody can reach to switch on again
#   --hardware-watchdog   the Pi's own watchdog chip reboots the Pi if it freezes completely (test on the bench first)
#   --no-apt              skip installing packages
#   --i2s-mic             set up the INMP441 I2S microphone (boot config; settings only if you have none yet)
#   --climate             switch on I2C for the temperature and humidity sensor (SHT40/SHT31 on pins 3 and 5) and install i2c-tools
#   --daily-backup        install a daily backup timer (backup.sh, newest 7 kept in ~/aed-backups)
#   --calls               set up the call system: baresip as a service (runs ./setup-calls.sh; the SIP login is entered with ./set-sip-account.sh)
#   --dry-run             only show what would be done
#
# It is safe to run again: if your SSH window drops, log in and run it again (add --no-apt once the packages are in).
# (A background mode was tried and removed: sudo remembers the password per terminal, so a background job cannot use it.)
#
# What it does: installs packages, puts our Pi-only system files (folder pi-files/) in place, sets the CPU limit
# from the number of cores, starts the Wi-Fi watchdog timer, and installs the monitor service and the
# Wi-Fi setup mode. It does NOT touch Tailscale, passwords, alert keys or Wi-Fi networks (see the end of the output).
set -e
cd "$(dirname "$0")"
HERE="$(pwd)"
DRY=0; POWER=0; HWDOG=0; APT=1; I2S=0; DBK=0; CALLS=0; CLIMATE=0
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --power-guard) POWER=1 ;;
    --hardware-watchdog) HWDOG=1 ;;
    --no-apt) APT=0 ;;
    --i2s-mic) I2S=1 ;;
    --daily-backup) DBK=1 ;;
    --calls) CALLS=1 ;;
    --climate) CLIMATE=1 ;;
    -h|--help) sed -n '2,/^set -e/p' "$0" | sed '$d'; exit 0 ;;
    *) echo "Unknown option: $a (try --help)"; exit 1 ;;
  esac
done
run() { if [ "$DRY" = 1 ]; then echo "  [dry-run] $*"; else "$@"; fi; }
say() { echo; echo "== $*"; }

if [ "$(id -u)" = 0 ]; then
  echo "Run this as your normal user, without sudo in front (it asks for sudo itself)."; exit 1
fi
[ -f aedmon.py ] && [ -d pi-files ] || { echo "Run it from inside the aed-monitor folder."; exit 1; }


say "1. Packages"
if [ "$APT" = 1 ]; then
  run sudo apt-get update
  run sudo apt-get install -y git python3-pil python3-numpy alsa-utils network-manager
  run sudo apt-get install -y rpicam-apps || echo "  (rpicam-apps could not be installed: install the camera tools by hand)"
else
  echo "  skipped (--no-apt)"
fi

say "2. Folders"
run mkdir -p "$HERE/data"

say "3. System files from pi-files/"
D=/etc/systemd/system/aed-monitor.service.d
run sudo mkdir -p "$D" /etc/systemd/journald.conf.d
run sudo rm -f "$D/wifi-first.conf"          # replaced by network-first.conf (Wi-Fi, Ethernet or 4G)
run sudo install -m 644 pi-files/etc/systemd/system/aed-monitor.service.d/priority.conf "$D/priority.conf"
run sudo install -m 644 pi-files/etc/systemd/system/aed-monitor.service.d/network-first.conf "$D/network-first.conf"
CORES=$(nproc)
case "$CORES" in 1) Q=70 ;; 2) Q=120 ;; 3) Q=200 ;; *) Q=$((CORES * 100 - 150)) ;; esac
echo "  CPU limit for the monitor: ${Q}% of one core ($CORES core(s) on this Pi)"
if [ "$DRY" = 1 ]; then
  echo "  [dry-run] write $D/cpu-limit.conf (CPUQuota=${Q}%)"
else
  printf '[Service]\n# always leave CPU for Wi-Fi, SSH and the system\nCPUQuota=%s%%\n' "$Q" | sudo tee "$D/cpu-limit.conf" >/dev/null
fi
run sudo install -m 644 pi-files/etc/systemd/journald.conf.d/50-persistent.conf /etc/systemd/journald.conf.d/50-persistent.conf
run sudo install -m 755 pi-files/usr/local/bin/wifi-watchdog /usr/local/bin/wifi-watchdog
run sudo install -m 644 pi-files/etc/systemd/system/wifi-watchdog.service /etc/systemd/system/wifi-watchdog.service
run sudo install -m 644 pi-files/etc/systemd/system/wifi-watchdog.timer /etc/systemd/system/wifi-watchdog.timer

if [ "$HWDOG" = 1 ]; then
  say "3b. Hardware watchdog (optional)"
  if [ -e /dev/watchdog ] || [ "$DRY" = 1 ]; then
    run sudo mkdir -p /etc/systemd/system.conf.d
    run sudo install -m 644 pi-files/etc/systemd/system.conf.d/hardware-watchdog.conf /etc/systemd/system.conf.d/hardware-watchdog.conf
    echo "  Active after the next reboot. Test it on the bench first: a wrong setting can cause reboot loops."
    echo "  To remove it: sudo rm /etc/systemd/system.conf.d/hardware-watchdog.conf and reboot."
  else
    echo "  /dev/watchdog was not found on this Pi: not installed."
  fi
fi

if [ "$POWER" = 1 ]; then
  say "3c. Power guard"
  run sudo systemctl mask poweroff.target halt.target
  echo "  Done: 'poweroff' and 'halt' do nothing now, 'sudo reboot' still works."
  echo "  Real power-off with someone on site: sudo systemctl unmask poweroff.target halt.target && sudo poweroff"
fi

if [ "$CLIMATE" = 1 ]; then
  say "3e. Temperature and humidity sensor (I2C)"
  C=/boot/firmware/config.txt; [ -f "$C" ] || C=/boot/config.txt
  if [ "$APT" = 1 ]; then run sudo apt-get install -y i2c-tools; fi
  if grep -q '^dtparam=i2c_arm=on' "$C" 2>/dev/null; then
    echo "  I2C already enabled in $C"
  elif [ "$DRY" = 1 ]; then
    echo "  [dry-run] back up $C and append: dtparam=i2c_arm=on"
  else
    sudo cp "$C" "$C.bak"
    printf '\n# Temperature and humidity sensor (I2C)\ndtparam=i2c_arm=on\n' | sudo tee -a "$C" >/dev/null
    echo "  added to $C (backup: $C.bak). It works after the next reboot (sudo reboot)."
  fi
  echo "  After the reboot, with the sensor wired:  i2cdetect -y 1   (the SHT40 shows 44), then switch it on in Settings, Climate sensor."
fi

if [ "$I2S" = 1 ]; then
  say "3d. I2S microphone (INMP441)"
  C=/boot/firmware/config.txt; [ -f "$C" ] || C=/boot/config.txt
  if grep -q '^dtoverlay=googlevoicehat-soundcard' "$C" 2>/dev/null; then
    echo "  already enabled in $C"
  elif [ "$DRY" = 1 ]; then
    echo "  [dry-run] back up $C and append: dtparam=i2s=on, dtoverlay=googlevoicehat-soundcard"
  else
    sudo cp "$C" "$C.bak"
    printf '\n# INMP441 I2S microphone\ndtparam=i2s=on\ndtoverlay=googlevoicehat-soundcard\n' | sudo tee -a "$C" >/dev/null
    echo "  added to $C (backup: $C.bak). It works after the next reboot."
  fi
  if [ ! -f aedmon_config.json ]; then
    if [ "$DRY" = 1 ]; then echo "  [dry-run] write aedmon_config.json with the microphone settings"
    else
      python3 - <<'PY'
import json, os
c = {"audio": {"enabled": True, "device": "plughw:CARD=sndrpigooglevoi,DEV=0", "min_rms": 30}}
fd = os.open("aedmon_config.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f: json.dump(c, f, indent=2)
PY
      echo "  wrote aedmon_config.json: sound on, device plughw:CARD=sndrpigooglevoi,DEV=0, min_rms 30 (calibrate later with beepcal.py)"
    fi
  else
    echo "  your aedmon_config.json already exists and was not changed: set audio.device to plughw:CARD=sndrpigooglevoi,DEV=0"
  fi
fi

if [ "$DBK" = 1 ]; then
  say "3e. Daily backup timer"
  for u in service timer; do
    if [ "$DRY" = 1 ]; then echo "  [dry-run] install aed-backup.$u"
    else sed -e "s#@USER@#$(id -un)#" -e "s#@DIR@#$HERE#" "pi-files/etc/systemd/system/aed-backup.$u" | sudo tee "/etc/systemd/system/aed-backup.$u" >/dev/null; fi
  done
  run sudo systemctl daemon-reload
  run sudo systemctl enable --now aed-backup.timer
  echo "  a backup is made every night at about 03:30 in ~/aed-backups. Copy them to your laptop too (see COMMANDS.md)."
fi

if [ "$CALLS" = 1 ]; then
  say "3f. Call system (baresip)"
  EXTRA=""; [ "$APT" = 0 ] && EXTRA="--no-apt"; [ "$DRY" = 1 ] && EXTRA="$EXTRA --dry-run"
  ./setup-calls.sh $EXTRA
fi

say "4. Helpers (journal, Wi-Fi watchdog timer)"
run sudo systemctl daemon-reload
run sudo systemctl enable --now wifi-watchdog.timer
run sudo systemctl restart systemd-journald

say "5. Monitor service and Wi-Fi setup mode"
echo "  (the monitor waits for the network and then 30 s before it starts: this step can take about a minute)"
run sudo python3 "$HERE/aedmon.py" --install-service
run sudo python3 "$HERE/aed_setup.py" --install

say "Done. What is left for you to do by hand"
cat <<'EOF'
  1. Tailscale (remote access):  curl -fsSL https://tailscale.com/install.sh | sh   then   sudo tailscale up --hostname=<name>
     Give every Pi its own name. Do NOT copy the Tailscale identity from another Pi.
  2. Settings: put your saved aedmon_config.json here (before step 5 next time), or enter them in the dashboard
     (alert keys, the sound device, calibrated beep values). They are never stored in GitHub. Address sound cards by NAME, e.g.
     plughw:CARD=sndrpigooglevoi,DEV=0 (I2S microphone, see --i2s-mic) or plughw:CARD=Device,DEV=0 (USB microphone): numbers change.
  3. USB microphone only: set its gain (card name from: arecord -l):   amixer -c Device sset 'Mic' 25%   then   sudo alsactl store
  4. Wi-Fi: add the site's network if needed:   sudo nmcli dev wifi connect "NAME" password "PASSWORD"
  5. Check:   systemctl is-active aed-monitor ; uptime ; python3 aedmon.py --dashboard   (see COMMANDS.md)
  6. Backup:  ./backup.sh makes a file with your settings, history and Wi-Fi; copy it OFF this Pi. ./restore.sh puts it back.
     (--daily-backup makes one every night; --i2s-mic prepares the INMP441 microphone, then reboot.)
EOF
