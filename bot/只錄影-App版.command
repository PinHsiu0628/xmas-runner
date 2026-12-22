#!/bin/bash
# 雙擊這個檔案：你自己玩 source/ 那款 App，AI 只看、只錄影，完全不碰滑鼠、不改經驗檔
# 先打開 iPhone 鏡像輸出並進入遊戲。玩完把滑鼠推到螢幕左上角（或在這個視窗按 Ctrl+C）結束並存檔
cd "$(dirname "$0")"
./.venv/bin/python play.py --watch --memory memory_app.json "$@"
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
