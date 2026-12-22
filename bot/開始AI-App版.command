#!/bin/bash
# 雙擊這個檔案：讓 AI 玩 source/ 那款 App（先打開 iPhone 鏡像輸出並進入遊戲的開始畫面）
# 跟「開始AI.command」一樣，只是經驗另外存在 memory_app.json：兩款遊戲學到的東西和滑鼠比例不會混在一起
cd "$(dirname "$0")"
./.venv/bin/python play.py --memory memory_app.json "$@"
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
