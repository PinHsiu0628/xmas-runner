#!/bin/bash
# 雙擊這個檔案：用通過測試場驗收的版本玩 App（尚未實機驗證）。會花掉一次遊玩機會！
# 開始前會核對程式、模型、設定跟驗收版完全一致，不一致就不開始。全程無損錄影，存在 recordings/
# 退回舊版：改用「開始AI-App版.command」，兩邊的檔案互不影響
cd "$(dirname "$0")"
source ./app_final.env
./.venv/bin/python play.py --memory memory_app.json --crf 0 --expect "$XR_BRAIN_DIR/expect.json" "$@"
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
