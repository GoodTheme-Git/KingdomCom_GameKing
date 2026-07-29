#!/usr/bin/env bash
# GAME KING — installer
#
#   ./install.sh                 install to ~/gameking, then run graphical setup
#   ./install.sh -d /opt/gk      install somewhere else
#   ./install.sh --no-oobe       install only, skip first-time setup
#   ./install.sh --oobe-only     skip installing, just run setup again
#   ./install.sh --extras        also install cage + chromium (kiosk browsing)
#
# Deliberately small: it installs what the GUI can't install itself (python
# and pygame), copies the firmware, and hands over to oobe.py for everything
# a person should be asked about.

set -euo pipefail

DEST="${HOME}/gameking"
RUN_OOBE=1
INSTALL_ONLY=0
OOBE_ONLY=0
EXTRAS=0
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_USER="${SUDO_USER:-${USER:-$(id -un)}}"
export PYGAME_HIDE_SUPPORT_PROMPT=1

# Privileged steps go through $SUDO; empty when already root, and if sudo
# isn't installed at all we say so once and carry on unprivileged.
if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
elif command -v sudo >/dev/null 2>&1; then
  SUDO="sudo"
else
  SUDO=""
  NO_SUDO=1
fi
NO_SUDO="${NO_SUDO:-0}"

C_OK=$'\033[32m'; C_WARN=$'\033[33m'; C_ERR=$'\033[31m'
C_DIM=$'\033[2m';  C_B=$'\033[1m';    C_0=$'\033[0m'

say()  { printf '%s\n' "$*"; }
ok()   { printf '  %s✓%s %s\n' "$C_OK" "$C_0" "$*"; }
warn() { printf '  %s!%s %s\n' "$C_WARN" "$C_0" "$*"; }
die()  { printf '%serror:%s %s\n' "$C_ERR" "$C_0" "$*" >&2; exit 1; }
step() { printf '\n%s==>%s %s%s%s\n' "$C_OK" "$C_0" "$C_B" "$*" "$C_0"; }

while [ $# -gt 0 ]; do
  case "$1" in
    -d|--dest)   DEST="${2:?--dest needs a path}"; shift 2 ;;
    --no-oobe)   RUN_OOBE=0; INSTALL_ONLY=1; shift ;;
    --oobe-only) OOBE_ONLY=1; shift ;;
    --extras)    EXTRAS=1; shift ;;
    -h|--help)   sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *)           die "unknown option: $1 (try --help)" ;;
  esac
done

if [ "$(id -u)" -eq 0 ] && [ -z "${SUDO_USER:-}" ]; then
  warn "running as real root — the console will be installed for root"
fi

cat <<'BANNER'

   ▄▄ ▄▄▄ ▄▄  ▄▄▄   ▄▄  ▄ ▄ ▄ ▄▄ ▄  ▄▄
  ██ ██▄█ ███ ██▄▄  ██▄▄█ ██ ██ ██▄▄██     GAME KING
  ▀███ ██ ██ ██ ▀▀  ██ ██ ██ ██ ██  ██     KingdomCom® Limited
                                           firmware installer
BANNER

if [ "$OOBE_ONLY" -eq 0 ]; then
  step "Checking the machine"
  command -v python3 >/dev/null 2>&1 || die "python3 not found"
  PYV="$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
  ok "python $PYV"
  python3 - <<'PY' || die "python 3.7 or newer required"
import sys; sys.exit(0 if sys.version_info >= (3, 7) else 1)
PY
  if [ -r /proc/device-tree/model ]; then
    ok "$(tr -d '\0' < /proc/device-tree/model)"
  else
    warn "not a Raspberry Pi — installing anyway, some setup steps will skip"
  fi

  if [ "$NO_SUDO" -eq 1 ]; then
    warn "sudo not installed — dependency and group steps will be skipped"
  fi

  step "Installing dependencies"
  NEED=()
  python3 -c 'import pygame' 2>/dev/null && ok "pygame present" || NEED+=(python3-pygame)
  python3 -c 'import numpy'  2>/dev/null && ok "numpy present"  || NEED+=(python3-numpy)
  if [ "$EXTRAS" -eq 1 ]; then
    command -v cage >/dev/null 2>&1 && ok "cage present" || NEED+=(cage)
    command -v chromium-browser >/dev/null 2>&1 || command -v chromium >/dev/null 2>&1 \
      && ok "chromium present" || NEED+=(chromium-browser)
  fi
  if [ ${#NEED[@]} -gt 0 ]; then
    if [ "$NO_SUDO" -eq 1 ]; then
      die "missing ${NEED[*]} and no sudo — install them by hand, then rerun"
    elif command -v apt-get >/dev/null 2>&1; then
      say "  installing: ${NEED[*]}"
      $SUDO apt-get update -qq || warn "apt update failed, trying anyway"
      $SUDO apt-get install -y "${NEED[@]}" || die "could not install: ${NEED[*]}"
      ok "installed ${NEED[*]}"
    else
      die "missing ${NEED[*]} and no apt-get — install them by hand"
    fi
  fi
  python3 -c 'import pygame' 2>/dev/null || die "pygame still not importable"

  step "Installing firmware to $DEST"
  [ "$SRC" = "$DEST" ] && die "source and destination are the same directory"
  mkdir -p "$DEST"

  if [ -f "$DEST/gameking.py" ]; then
    BK="$DEST/backup-$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$BK"
    for f in gameking.py gkchipset.py oobe.py; do
      [ -f "$DEST/$f" ] && cp -p "$DEST/$f" "$BK/"
    done
    ok "existing firmware backed up to $(basename "$BK")"
  fi

  [ -f "$SRC/gameking.py" ] || die "no gameking.py beside install.sh"
  for f in gameking.py gkchipset.py oobe.py README.md DEVELOPING.md \
           Dotrice-Bold-Expanded.otf Dotrice-Bold-Expanded.ttf \
           start.mp3 boot_alt.mp3; do
    [ -f "$SRC/$f" ] && cp -p "$SRC/$f" "$DEST/" && ok "$f"
  done
  for d in games apps extras; do
    if [ -d "$SRC/$d" ]; then
      mkdir -p "$DEST/$d"
      cp -rp "$SRC/$d/." "$DEST/$d/"
      ok "$d/"
    fi
  done
  mkdir -p "$DEST/games" "$DEST/apps"
  chmod +x "$DEST/gameking.py" "$DEST/oobe.py" 2>/dev/null || true

  # Verify against the release manifest when one shipped alongside.
  if [ -f "$SRC/manifest.json" ] && command -v sha256sum >/dev/null 2>&1; then
    step "Verifying release"
    python3 - "$SRC/manifest.json" "$DEST" <<'PY'
import hashlib, json, sys, os
man, dest = json.load(open(sys.argv[1])), sys.argv[2]
files = man.get("files") or [{"name": man.get("file"), "sha256": man.get("sha256")}]
bad = 0
for spec in files:
    name = spec.get("name")
    path = os.path.join(dest, os.path.basename(name or ""))
    if not name or not os.path.isfile(path):
        print("  ! missing %s" % name); bad += 1; continue
    got = hashlib.sha256(open(path, "rb").read()).hexdigest()
    if spec.get("sha256") and got != spec["sha256"]:
        print("  ! checksum mismatch: %s" % name); bad += 1
    else:
        print("  \u2713 %s" % name)
print("  build %s" % man.get("build", "?"))
sys.exit(1 if bad else 0)
PY
  fi

  step "Checking your groups"
  MISSING=""
  for g in video input render; do
    if getent group "$g" >/dev/null 2>&1; then
      id -nG | tr ' ' '\n' | grep -qx "$g" || MISSING="$MISSING $g"
    fi
  done
  if [ -n "$MISSING" ] && [ "$NO_SUDO" -eq 0 ]; then
    warn "adding you to:$MISSING (log out and back in to take effect)"
    for g in $MISSING; do $SUDO usermod -aG "$g" "$RUN_USER" || true; done
  else
    ok "video, input and render groups"
  fi
fi

if [ "$RUN_OOBE" -eq 1 ]; then
  step "Starting first-time setup"
  cd "$DEST" 2>/dev/null || cd "$SRC"
  if [ -f "./oobe.py" ]; then
    say "  ${C_DIM}a graphical wizard is opening — use the pad, touch or keyboard${C_0}"
    python3 ./oobe.py || warn "setup exited early — rerun with: $0 --oobe-only"
  else
    warn "oobe.py not found, skipping setup"
  fi
fi

step "Done"
if [ "$INSTALL_ONLY" -eq 1 ]; then
  say "  Installed to $DEST. Run setup any time with:"
  say "    cd $DEST && python3 oobe.py"
fi
say "  Start the console with:  cd $DEST && python3 gameking.py"
say ""
