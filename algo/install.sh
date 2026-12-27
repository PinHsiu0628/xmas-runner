#!/bin/bash
# One-line install, paste into Terminal:
#   curl -fsSL https://raw.githubusercontent.com/PinHsiu0628/xmas-runner/main/algo/install.sh | bash
# Everything goes into ~/xmas-runner (XMAS_DIR changes that). No Homebrew needed, the system's Python stays as it is.
set -e
main() {
  export XMAS_LANG=${XMAS_LANG:-en}; URL=${XMAS_URL:-https://github.com/PinHsiu0628/xmas-runner.git}; DIR=${XMAS_DIR:-$HOME/xmas-runner}
  [ "$(uname)" = Darwin ] || { echo "This program only works on a Mac."; exit 1; }
  if ! xcode-select -p >/dev/null 2>&1; then
    echo "1/3 Apple's developer tools are needed: click Install in the window that opens. This continues by itself afterwards…"
    xcode-select --install >/dev/null 2>&1 || true
    until xcode-select -p >/dev/null 2>&1; do sleep 5; done
  fi
  echo "2/3 Downloading to $DIR …"
  if [ -d "$DIR/.git" ]; then git -C "$DIR" pull -q --ff-only || { echo "Could not update $DIR (see the message above)."; exit 1; }
  elif [ -e "$DIR" ]; then echo "$DIR already exists and is not this program. Rename it, or choose another place with XMAS_DIR."; exit 1
  else git clone -q --depth 1 --filter=blob:none --sparse "$URL" "$DIR"; git -C "$DIR" sparse-checkout set algo; fi
  echo "3/3 Setting up Python …"
  "$DIR/algo/環境準備.sh"
  (cd "$DIR/algo" && .venv/bin/python -c "import eyes, brain, play, mac")
  echo; echo "Installed! Next:"
  echo "  1. Open iPhone Mirroring"
  echo "  2. Double-click Check.command and turn on the two permissions it asks for"
  echo "  3. To play, double-click Play.command"
  [ -n "$XMAS_QUIET" ] || open "$DIR/algo"
}
main
