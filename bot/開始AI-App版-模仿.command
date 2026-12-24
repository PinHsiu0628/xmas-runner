#!/bin/bash
# ⚠️ 不建議：實機兩局都因它太早離開缺口而在 921 m 死亡。保留只為比較，請改用「開始AI-App新版.command」
# 雙擊這個檔案：讓 AI 用「模仿網路」玩 source/ 那款 App（學自真人玩 App 的錄影；尚未實機驗證）
# 跟「開始AI-App版.command」一樣，只是往哪走改由 imitate/imit2_full.pt 決定
cd "$(dirname "$0")"
echo "⚠️ 模仿版在實機兩局都於 921 m 死亡，不建議使用。5 秒後開始，按 Ctrl+C 取消。"; sleep 5
XR_IMIT=1 XR_IMIT_PT=imitate/imit2_full.pt ./.venv/bin/python play.py --memory memory_app.json "$@"
echo
read -n 1 -s -r -p "按任意鍵關閉這個視窗…"
