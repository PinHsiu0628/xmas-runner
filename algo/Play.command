#!/bin/bash
# Double-click to play. Open iPhone Mirroring first, press Start in the game yourself, then let go of the mouse
export XMAS_LANG=en; cd "$(dirname "$0")"
./環境準備.sh || { echo "Setup failed, see the messages above."; read -n 1 -s -r; exit 1; }
if ! ./.venv/bin/python calm.py; then
  echo; read -n 1 -s -r -p "Press y to start anyway, any other key to stop here (this uses no attempt)…" k; echo
  [ "$k" = y ] || [ "$k" = Y ] || exit 0
fi
./.venv/bin/python play.py "$@"
echo
read -n 1 -s -r -p "Press any key to finish…"
