#!/bin/bash
# 第一次使用時建立 algo 自己的 Python 環境（只需要 numpy 和 macOS 的 Quartz）
cd "$(dirname "$0")"
[ -x .venv/bin/python ] && .venv/bin/python -c "import numpy, Quartz, AppKit" 2>/dev/null && exit 0
echo "第一次使用：準備環境…"
PY=$(command -v python3.12 || command -v python3.13 || command -v python3.11 || command -v python3)
"$PY" -m venv .venv && .venv/bin/pip install -q numpy pyobjc-framework-Quartz pyobjc-framework-Cocoa
