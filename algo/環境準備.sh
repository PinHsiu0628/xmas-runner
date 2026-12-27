#!/bin/bash
# 第一次使用時建立 algo 自己的 Python 環境（numpy 和 macOS 的 Quartz；沒有 ffmpeg 時一起裝）
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] && .venv/bin/python -c "import numpy, Quartz, AppKit" 2>/dev/null && exit 0
say() { case "$XMAS_LANG" in en*) echo "$2";; *) echo "$1";; esac; }
say "第一次使用：準備環境（約 1 分鐘）…" "First use: setting up (about a minute)…"
PKG="numpy pyobjc-framework-Quartz pyobjc-framework-Cocoa"
command -v ffmpeg >/dev/null || [ -x /opt/homebrew/bin/ffmpeg ] || [ -x /usr/local/bin/ffmpeg ] || PKG="$PKG imageio-ffmpeg"
for PY in python3.12 python3.13 python3.11; do                 # Mac 內建的 3.9 太舊，裝不起來
  command -v $PY >/dev/null && $PY -m venv --clear .venv && .venv/bin/pip install -q --disable-pip-version-check $PKG && exit 0
done
# 沒有夠新的 Python：用 uv 抓一份，只放在這個資料夾的 .tools 裡
export UV_CACHE_DIR="$PWD/.tools/cache" UV_PYTHON_INSTALL_DIR="$PWD/.tools/python"
[ -x .tools/uv ] || curl -fsSL https://astral.sh/uv/install.sh | UV_UNMANAGED_INSTALL="$PWD/.tools" sh >/dev/null 2>&1
[ -x .tools/uv ] || { say "下載 Python 失敗，請檢查網路後再試一次。" "Could not download Python. Check the network and try again."; exit 1; }
.tools/uv venv -q --clear --managed-python --python 3.12 .venv && .tools/uv pip install -q --python .venv/bin/python $PKG
