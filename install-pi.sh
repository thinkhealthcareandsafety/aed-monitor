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
#   --dry-run             only show what would be done
#
# What it does: installs packages, puts our Pi-only system files (folder pi-files/) in place, sets the CPU limit
# from the number of cores, starts the Wi-Fi watchdog timer, and installs the monitor service and the
# Wi-Fi setup mode. It does NOT touch Tailscale, passwords, alert keys or Wi-Fi networks (see the end of the output).
set -e
cd "$(dirname "$0")"
HERE="$(pwd)"
DRY=0; POWER=0; HWDOG=0; APT=1
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --power-guard) POWER=1 ;;
    --hardware-watchdog) HWDOG=1 ;;
    --no-apt) APT=0 ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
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
     (alert keys, microphone device plughw:1,0, calibrated beep values). They are never stored in GitHub.
  3. Microphone gain (card number may differ, see: arecord -l):   amixer -c 1 sset 'Mic' 25%   then   sudo alsactl store
  4. Wi-Fi: add the site's network if needed:   sudo nmcli dev wifi connect "NAME" password "PASSWORD"
  5. Check:   systemctl is-active aed-monitor ; uptime ; python3 aedmon.py --dashboard   (see COMMANDS.md)
EOF
