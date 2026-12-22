#!/bin/bash
# 雙擊這個檔案：打開「終端機」讓 AI 開始玩（先打開 iPhone 鏡像輸出並進入遊戲）
cd "$(dirname "$0")"
./.venv/bin/python play.py "$@"
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
