#!/bin/zsh
# 雙擊這個檔案：停止「訓練AI.command」開始的訓練（還沒練完的網路不會換上）。
cd "$(dirname "$0")"
if [[ ! -f .train.pid ]]; then
  echo "現在沒有在訓練"
  exit 0
fi
read -A P < .train.pid
kill ${P[1]} 2>/dev/null
sleep 2
kill ${P[@]:1} 2>/dev/null
rm -f .train.pid
echo "已停止訓練，bot/hazard/hazard.pt 沒有變動"
