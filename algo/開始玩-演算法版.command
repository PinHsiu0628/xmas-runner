#!/bin/bash
# 雙擊：純演算法版玩真正的 App。先打開 iPhone 鏡像輸出；你自己按開始，放開滑鼠後程式接手
cd "$(dirname "$0")"
./環境準備.sh || { echo "環境準備失敗，請看上面的訊息"; read -n 1 -s -r; exit 1; }
if ! ./.venv/bin/python calm.py; then
  echo; read -n 1 -s -r -p "要照樣開始就按 y；按其他鍵先不開始（不會花掉機會）…" k; echo
  [ "$k" = y ] || [ "$k" = Y ] || exit 0
fi
./.venv/bin/python play.py "$@"
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
