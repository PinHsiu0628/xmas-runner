#!/bin/bash
# 雙擊這個檔案：在測試場背景跑 6 局短程比較新舊設定（約 5 分鐘）。不碰滑鼠、不碰 App、不花遊玩次數
cd "$(dirname "$0")"
C=(--games 6 --workers 2 --port0 9400 --seed0 500 --max-min 6 --cfg IMMORTAL:1,CAP:1270 --query '&vary=1')
echo "舊設定…"; ./.venv/bin/python realdata/accept.py check_old "${C[@]}" | grep hits_per_km | sed -E 's/.*"hits_per_km": ([0-9.]+).*/每公里撞擊 \1 次/'
source ./app_new.env
echo "新設定…"; ./.venv/bin/python realdata/accept.py check_new "${C[@]}" | grep hits_per_km | sed -E 's/.*"hits_per_km": ([0-9.]+).*/每公里撞擊 \1 次/'
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
