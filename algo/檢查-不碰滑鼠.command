#!/bin/bash
# 雙擊：檢查權限、視窗和畫面，不會動滑鼠
cd "$(dirname "$0")"
./環境準備.sh || { echo "環境準備失敗，請看上面的訊息"; read -n 1 -s -r; exit 1; }
./.venv/bin/python play.py --check
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
