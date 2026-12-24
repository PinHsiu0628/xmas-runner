#!/bin/bash
# 雙擊這個檔案：用 12/24 的新設定玩 App（模擬器撞擊明顯較少；尚未實機驗證）
# 設定寫在 app_new.env。想回到舊版：改用「開始AI-App版.command」，兩邊的檔案互不影響
cd "$(dirname "$0")"
source ./app_new.env
./.venv/bin/python play.py --memory memory_app.json "$@"
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
