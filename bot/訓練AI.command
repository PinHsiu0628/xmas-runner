#!/bin/zsh
# 雙擊這個檔案：加速訓練「危險預測網路」（bot/hazard/hazard.pt）。
#   1. 用看不見的 Chrome 開 4 個快轉版遊戲（直式原版、直式原版加上別款遊戲常見的畫面元素、
#      隨機外觀加上那些元素 ×2；元素是介面圖示、彈出橫幅、終點線、路邊看板等；後 3 個有一部分
#      換成手機跑酷常見的近距離鏡頭：路面佔滿畫面寬、角色很大、跑得更快），
#      每張畫面都附上「接下來 2 秒，角色在哪裡會被撞、在哪裡吃得到東西」的正確答案。
#      遊戲用自己的時鐘跑，比真的玩快好幾倍。
#   2. 收完後，用這次和以前收的所有資料，接著現在的網路再練幾輪，練好的直接換上（舊的留一份 hazard-prev.pt）。
# 預設收 30 分鐘資料（約 24 萬張畫面），再練 4 輪（現在約 45 分鐘，資料越多越久）。
# 在終端機可以指定分鐘數和訓練輪數：./訓練AI.command 60 10
# 結束：關掉這個視窗、按 Ctrl+C，或雙擊「停止訓練.command」（還沒練完的網路不會換上）。
cd "$(dirname "$0")/.."
MIN=${1:-30}
EPOCHS=${2:-4}
PORT=8790
PY=bot/.venv/bin/python
DATA=bot/hazard/data
OUT=$DATA/$(date +%Y%m%d-%H%M)
LOG=bot/train.log
if [[ -f bot/.train.pid ]] && kill -0 $(cut -d' ' -f1 bot/.train.pid) 2>/dev/null; then
  echo "已經在訓練中了（要停的話雙擊「停止訓練.command」）"
  exit 1
fi
if lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  echo "連接埠 $PORT 已經有程式在用，先把它關掉再訓練"
  exit 1
fi
mkdir -p $OUT
pids=()
stop() {
  kill $pids 2>/dev/null; sleep 2
  rm -f bot/.train.pid
  echo "訓練中止（$(date '+%H:%M')），hazard.pt 沒有變動"
  exit 1
}
trap stop INT TERM HUP
echo "$$" > bot/.train.pid

echo "1/2 收集訓練資料 $MIN 分鐘（$(date '+%H:%M') 開始），存到 $OUT"
$PY bot/hazard/collect.py --port $PORT --out $OUT --shard 4000 >> $LOG 2>&1 &
COL=$!
pids+=($COL)
sleep 5
PORT_SIZES="360x780,390x844,430x932,414x896,375x812,393x852,440x968"
ALL_SIZES="360x780,390x844,430x932,414x896,600x900,768x1024,1024x768,800x600"
hl=()
for i in 1 2 3 4; do
  case $i in
    1) Q="haz=1&show=0"; SZ=$PORT_SIZES ;;
    2) Q="haz=1&show=0&skin=orig&xtra=1&close=0.5"; SZ=$PORT_SIZES ;;
    *) Q="haz=1&show=0&skin=rand&xtra=1&close=0.4"; SZ=$ALL_SIZES ;;
  esac
  $PY bot/headless.py --port $PORT --minutes $MIN --width 390 --height 844 --query "$Q" --reseed 75 --sizes "$SZ" >> $LOG 2>&1 &
  hl+=($!)
  pids+=($!)
  sleep 1
done
echo "$$ ${pids[*]}" > bot/.train.pid
wait $hl
kill -TERM $COL 2>/dev/null       # the collector writes what it still holds before it quits
wait $COL 2>/dev/null
echo "   收到 $(ls $OUT | grep -c '\.npz$') 個檔"

# start from the network in use (same size), so a few rounds are enough; without one, from scratch
INIT=(); LR=2e-3
if [[ -f bot/hazard/hazard.pt ]]; then INIT=(--init bot/hazard/hazard.pt); LR=1e-3; else EPOCHS=${2:-8}; fi
echo "2/2 訓練網路 $EPOCHS 輪（$(date '+%H:%M') 開始），紀錄在 $LOG"
$PY bot/hazard/train.py --data $DATA/*(/) --offs 0,1,2,4,8 --ch 32,48,96,160,256 --hidden 1536 \
    --epochs $EPOCHS --lr $LR $INIT --out bot/hazard/hazard-new.pt >> $LOG 2>&1 &
TR=$!
pids=($TR)
echo "$$ $TR" > bot/.train.pid
wait $TR
if [[ $? -eq 0 && -f bot/hazard/hazard-new.pt ]]; then
  [[ -f bot/hazard/hazard.pt ]] && cp bot/hazard/hazard.pt bot/hazard/hazard-prev.pt
  mv bot/hazard/hazard-new.pt bot/hazard/hazard.pt
  echo "訓練完成（$(date '+%H:%M')），已換上新的 bot/hazard/hazard.pt（舊的是 hazard-prev.pt）"
else
  echo "訓練沒有完成，hazard.pt 沒有變動（看 $LOG）"
fi
rm -f bot/.train.pid
