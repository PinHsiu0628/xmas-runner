#!/bin/bash
# 雙擊這個檔案：檢查「螢幕錄製」「輔助使用」權限，並試抓一張遊戲畫面（bot/check.png）
cd "$(dirname "$0")"
./.venv/bin/python play.py --check "$@"
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
