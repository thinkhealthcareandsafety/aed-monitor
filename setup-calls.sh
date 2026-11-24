#!/bin/bash
# Set up the call system on this unit: baresip (VoIP) as a service, with the settings proven on the bench.
# Safe to run again. It never touches passwords: the SIP login is entered with ./set-sip-account.sh
#
#   ./setup-calls.sh                 install baresip, patch ~/.baresip/config, install and start the service aed-baresip
#   ./setup-calls.sh --iface wlan0   network interface for the call audio (default: the one with the default route)
#   ./setup-calls.sh --no-apt        do not install packages
#   ./setup-calls.sh --no-service    only prepare the settings (no systemd; for tests)
#   ./setup-calls.sh --null-player   throw away the sound that comes from the other side (for a unit with no speaker yet)
#   ./setup-calls.sh --shared-mic    share the I2S microphone between the monitor and calls, with extra loudness for calls
#                                     (writes ~/.asoundrc; then set the monitor's audio.device to aedmic, see docs/calls.md)
#   ./setup-calls.sh --mic-gain 8    loudness factor for calls with --shared-mic (default 8; the INMP441 is very quiet)
#   ./setup-calls.sh --regenerate    start from fresh default settings (use after installing a newer baresip with ./build-baresip.sh;
#                                     the old settings are kept as config.old, the SIP login in accounts is kept)
#   ./setup-calls.sh --dry-run       only show what would be done
#
# What the settings are and why: docs/calls.md.
set -e
cd "$(dirname "$0")"
HERE="$(pwd)"
APT=1; SVC=1; NULLP=0; DRY=0; IFACE=""; REGEN=0; SHARED=0; GAIN=8
while [ $# -gt 0 ]; do
  case "$1" in
    --no-apt) APT=0 ;;
    --no-service) SVC=0 ;;
    --null-player) NULLP=1 ;;
    --regenerate) REGEN=1 ;;
    --shared-mic) SHARED=1 ;;
    --mic-gain) GAIN="$2"; shift ;;
    --dry-run) DRY=1 ;;
    --iface) IFACE="$2"; shift ;;
    -h|--help) sed -n '2,/^set -e/p' "$0" | sed '$d'; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)"; exit 1 ;;
  esac
  shift
done
run() { if [ "$DRY" = 1 ]; then echo "  [dry-run] $*"; else "$@"; fi; }
say() { echo; echo "== $*"; }
[ "$(id -u)" = 0 ] && { echo "Run this as your normal user, without sudo in front."; exit 1; }
BDIR="${BARESIP_DIR:-$HOME/.baresip}"

say "1. baresip package"
if [ "$APT" = 1 ]; then run sudo apt-get install -y baresip; else echo "  skipped (--no-apt)"; fi
command -v baresip >/dev/null 2>&1 || [ "$DRY" = 1 ] || { echo "baresip is not installed."; exit 1; }
BIN="$(command -v baresip || echo /usr/bin/baresip)"
[ -x /usr/local/bin/baresip ] && BIN=/usr/local/bin/baresip        # a newer build from ./build-baresip.sh wins
echo "  using $BIN"

say "2. Settings folder $BDIR"
if [ "$REGEN" = 1 ] && [ -f "$BDIR/config" ]; then
  run mv "$BDIR/config" "$BDIR/config.old"
  echo "  old settings kept as $BDIR/config.old"
fi
if [ ! -f "$BDIR/config" ]; then
  run mkdir -p "$BDIR"
  if [ "$DRY" = 1 ]; then echo "  [dry-run] start baresip for 4 s to write its default settings"; else timeout 4 "$BIN" -f "$BDIR" >/dev/null 2>&1 || true; fi
fi
[ -f "$BDIR/config" ] || [ "$DRY" = 1 ] || { echo "baresip did not write $BDIR/config."; exit 1; }

say "3. Patch the settings"
if [ -z "$IFACE" ]; then IFACE="$(ip route get 1.1.1.1 2>/dev/null | sed -n 's/.* dev \([^ ]*\).*/\1/p' | head -1)"; fi
[ -n "$IFACE" ] || IFACE=wlan0
MIC=""; arecord -l 2>/dev/null | grep -q sndrpigooglevoi && MIC="alsa,plughw:CARD=sndrpigooglevoi,DEV=0"
if [ "$SHARED" = 1 ]; then
  [[ "$GAIN" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "--mic-gain must be a number, for example 8"; exit 1; }
  if [ -z "$MIC" ] && [ "$DRY" != 1 ]; then echo "  --shared-mic needs the I2S microphone card (sndrpigooglevoi): not found, skipped"; SHARED=0
  else MIC="alsa,aedmic_call"; fi
fi
echo "  network interface: $IFACE ; I2S microphone: ${MIC:-not found (audio_source left as it is)}"
if [ "$DRY" = 1 ]; then
  echo "  [dry-run] control port 127.0.0.1:4444, modules g711 g722 srtp ctrl_tcp, net_interface $IFACE"
else
  [ -f "$BDIR/config.orig" ] || cp "$BDIR/config" "$BDIR/config.orig"
  python3 - "$BDIR/config" "$IFACE" "$MIC" "$NULLP" <<'PY'
import re, sys
path, iface, mic, nullp = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == "1"
lines = open(path).read().split("\n")

def setkv(key, value):
    """Make exactly one active line 'key value': change the active one, else uncomment, else append."""
    pat_on = re.compile(r"^%s(\s|$)" % re.escape(key))
    pat_off = re.compile(r"^#\s*%s(\s|$)" % re.escape(key))
    for i, l in enumerate(lines):
        if pat_on.match(l):
            lines[i] = "%s\t\t%s" % (key, value)
            return
    for i, l in enumerate(lines):
        if pat_off.match(l):
            lines[i] = "%s\t\t%s" % (key, value)
            return
    lines.append("%s\t\t%s" % (key, value))

def module(kind, name):
    pat_on = re.compile(r"^%s\s+%s\s*(#.*)?$" % (kind, re.escape(name)))
    pat_off = re.compile(r"^#\s*%s\s+%s\s*(#.*)?$" % (kind, re.escape(name)))
    if any(pat_on.match(l) for l in lines):
        return
    for i, l in enumerate(lines):
        if pat_off.match(l):
            lines[i] = "%s\t\t\t%s" % (kind, name)
            return
    lines.append("%s\t\t\t%s" % (kind, name))

module("module_app", "ctrl_tcp.so")
setkv("ctrl_tcp_listen", "127.0.0.1:4444")        # the default 0.0.0.0 would let the whole network control the phone
setkv("net_interface", iface)                      # else baresip may pick a Tailscale IPv6 address for the audio
for m in ("g711.so", "g722.so", "srtp.so"):        # srtp: the Linphone app refuses calls without encryption
    module("module", m)
if mic:
    setkv("audio_source", mic)
if nullp:
    setkv("audio_player", "alsa,null")
open(path, "w").write("\n".join(lines).rstrip("\n") + "\n")
PY
  echo "  done (the original is kept as $BDIR/config.orig)"
fi

if [ "$SHARED" = 1 ]; then
  say "3b. Shared microphone (~/.asoundrc)"
  AR="${ASOUNDRC:-$HOME/.asoundrc}"
  if [ "$DRY" = 1 ]; then echo "  [dry-run] write $AR with a louder microphone for calls (aedmic_call, gain $GAIN)"
  else
    if [ -f "$AR" ] && ! grep -q "AED monitor shared microphone" "$AR"; then cp "$AR" "$AR.bak"; echo "  your old $AR is kept as $AR.bak"; fi
    HINT="$(python3 - "$AR" "$GAIN" <<'PY'
import re, sys
path, gain = sys.argv[1], sys.argv[2]
begin = "# --- AED monitor shared microphone (begin) ---"
end = "# --- AED monitor shared microphone (end) ---"
try:
    old = open(path).read()
except OSError:
    old = ""
old = re.sub(re.escape(begin) + r".*?" + re.escape(end) + r"\n?", "", old, flags=re.S)
# Only ONE dsnoop may open the I2S card. If the file already has one called mic_shared, build on it
# (the monitor keeps using its own mic_plug, nothing changes for it); otherwise write the base too.
have = re.search(r"^\s*pcm\.mic_shared\b", old, re.M) is not None
base = "mic_shared" if have else "aedmic_raw"
lines = [begin,
         "# The I2S microphone (INMP441) only runs at 48000 Hz, 2 channels, 32 bit, and only the LEFT channel has sound.",
         "# aedmic_call is for calls: the left channel alone, %s times louder. The monitor does not use it." % gain]
if not have:
    lines += ["# aedmic: for the monitor (same level as plughw).",
              "pcm.aedmic_raw {", "    type dsnoop", "    ipc_key 5978293", "    ipc_perm 0666", "    slave {",
              '        pcm "hw:CARD=sndrpigooglevoi,DEV=0"', "        channels 2", "        rate 48000",
              "        format S32_LE", "        period_size 1024", "        buffer_size 8192", "    }", "}",
              "pcm.aedmic {", "    type plug", '    slave.pcm "aedmic_raw"', "}"]
lines += ["pcm.aedmic_call {", "    type plug", "    slave.pcm {", "        type route",
          '        slave.pcm "%s"' % base, "        slave.channels 2", "        ttable.0.0 %s" % gain, "    }", "}", end, ""]
open(path, "w").write((old.rstrip("\n") + "\n\n" if old.strip() else "") + "\n".join(lines))
print("MONITOR_DEVICE=" + ("mic_plug" if have else "aedmic"))
PY
)"
    echo "  written: calls use aedmic_call (gain $GAIN). The monitor keeps using: ${HINT#MONITOR_DEVICE=}"
  fi
fi

say "4. Service aed-baresip"
if [ "$SVC" = 1 ]; then
  if [ "$DRY" = 1 ]; then echo "  [dry-run] install /etc/systemd/system/aed-baresip.service and start it"
  else
    sed -e "s#@USER@#$(id -un)#" -e "s#@HOME@#$HOME#" -e "s#@BIN@#$BIN#" pi-files/etc/systemd/system/aed-baresip.service | sudo tee /etc/systemd/system/aed-baresip.service >/dev/null
    sudo systemctl daemon-reload
    sudo systemctl enable aed-baresip.service
    if [ -s "$BDIR/accounts" ] && grep -q '^<sip:' "$BDIR/accounts"; then sudo systemctl restart aed-baresip.service; echo "  started"
    else echo "  installed and enabled. It starts once there is a SIP account: run ./set-sip-account.sh"; fi
  fi
else
  echo "  skipped (--no-service)"
fi

say "Done"
cat <<'EOF'
  Next:  ./set-sip-account.sh      (asks for the SIP user name and password; the password stays on this unit)
  Then:  in the dashboard, Calls page: add the contacts, switch the call button on, save.
  Check: systemctl is-active aed-baresip ; python3 calltest.py dial sip:SOMEONE@HOST 20
EOF
