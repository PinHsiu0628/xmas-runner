#!/bin/bash
# Double-click: checks the permissions, the window and the picture. Never touches the mouse
export XMAS_LANG=en; cd "$(dirname "$0")"
./環境準備.sh || { echo "Setup failed, see the messages above."; read -n 1 -s -r; exit 1; }
./.venv/bin/python play.py --check
echo
read -n 1 -s -r -p "Press any key to finish…"
