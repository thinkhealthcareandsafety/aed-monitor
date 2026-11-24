#!/bin/bash
# Build the newest released baresip (and its library libre) from source and install it in /usr/local.
# Why: the baresip 1.1.0 package of Raspberry Pi OS closes every call right after the other side answers
# ("session closed: Function not implemented"), with or without encryption, microphone or speaker.
# It takes about 15 to 25 minutes on a Pi 3B+. Safe to run again.
#
#   ./build-baresip.sh               download, build and install (asks for sudo for the packages and the install)
#   ./build-baresip.sh --jobs 3      parallel compile jobs (default 2: a Pi with 1 GB runs out of memory with more)
#   ./build-baresip.sh --no-apt      do not install packages
#   ./build-baresip.sh --dry-run     only show what would be done
#
# Afterwards:  ./setup-calls.sh --no-apt --regenerate   (new default settings with the same patches, same SIP login)
set -e
cd "$(dirname "$0")"
JOBS=2; APT=1; DRY=0
PREFIX="${PREFIX:-/usr/local}"
SUDO="${SUDO-sudo}"
WORK="${BUILD_DIR:-$HOME/baresip-build}"
while [ $# -gt 0 ]; do
  case "$1" in
    --jobs) JOBS="$2"; shift ;;
    --no-apt) APT=0 ;;
    --dry-run) DRY=1 ;;
    -h|--help) sed -n '2,/^set -e/p' "$0" | sed '$d'; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)"; exit 1 ;;
  esac
  shift
done
run() { if [ "$DRY" = 1 ]; then echo "  [dry-run] $*"; else "$@"; fi; }
say() { echo; echo "== $*"; }
[ "$(id -u)" = 0 ] && [ -z "$ALLOW_ROOT" ] && { echo "Run this as your normal user, without sudo in front."; exit 1; }
latest() {   # newest release tag vX.Y.Z of a baresip GitHub repository
  git ls-remote --tags --refs "https://github.com/baresip/$1.git" 'v*' | sed 's#.*refs/tags/##' | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | tail -1
}

say "1. Packages for building"
if [ "$APT" = 1 ]; then
  run $SUDO apt-get install -y build-essential cmake pkg-config git libssl-dev zlib1g-dev libasound2-dev libopus-dev
else echo "  skipped (--no-apt)"; fi

say "2. Which versions"
RE_TAG="$(latest re)"; BS_TAG="$(latest baresip)"
[ -n "$RE_TAG" ] && [ -n "$BS_TAG" ] || { echo "Could not read the newest version from GitHub (no internet?)."; exit 1; }
echo "  libre $RE_TAG and baresip $BS_TAG"
[ "$DRY" = 1 ] && { echo "  [dry-run] would build both in $WORK and install in $PREFIX"; exit 0; }

mkdir -p "$WORK"
for pair in "re:$RE_TAG" "baresip:$BS_TAG"; do
  n="${pair%%:*}"; t="${pair#*:}"
  say "3. $n $t: download"
  rm -rf "$WORK/$n"
  git clone --quiet --depth 1 --branch "$t" "https://github.com/baresip/$n.git" "$WORK/$n"
  say "4. $n $t: build (a few minutes)"
  ( cd "$WORK/$n"
    cmake -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" -DCMAKE_PREFIX_PATH="$PREFIX" >/dev/null
    cmake --build build -j "$JOBS" )
  say "5. $n $t: install"
  ( cd "$WORK/$n" && $SUDO cmake --install build >/dev/null )
  [ -n "$SUDO" ] && $SUDO ldconfig || true
done

say "Done"
"$PREFIX/bin/baresip" -h 2>&1 | head -2 || true
echo "  installed in $PREFIX. Next: ./setup-calls.sh --no-apt --regenerate"
