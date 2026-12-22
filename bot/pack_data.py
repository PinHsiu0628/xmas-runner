#!/usr/bin/env python3
"""把訓練要用、但沒放上 GitHub 的資料打包成一個 .tar 檔，拿去另一台電腦（例如有 RTX 3090 的那台）訓練。

    .venv/bin/python pack_data.py --out /Volumes/隨身碟/xmas-data.tar          # 全部（約 7.6 GB）
    .venv/bin/python pack_data.py --out ~/Desktop/xmas-data.tar --only vision   # 只要看畫面網路的資料
    .venv/bin/python pack_data.py --list                                       # 只列出會打包什麼、多大

在另一台電腦上，於 clone 下來的 xmas-runner 資料夾裡解開（路徑會放回原位）：

    python -m tarfile -e xmas-data.tar .

只讀不改：打包不會動到任何原本的檔案。.npz 本來就壓縮過了，所以 .tar 不再壓縮。
"""
import argparse
import os
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PARTS = {
    'vision': ['bot/vision/data'],                       # 看畫面網路的訓練資料
    'hazard': ['bot/hazard/data', 'bot/hazard/test'],     # 危險預測網路的訓練資料
    'recordings': ['bot/recordings'],                     # App 錄影（之後用 App 畫面訓練要用）
}


def size_of(path):
    n = 0
    for d, _, fs in os.walk(path):
        for f in fs:
            try:
                n += os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', help='要寫出的 .tar 檔路徑')
    ap.add_argument('--only', nargs='+', choices=sorted(PARTS), help='只打包這幾部分（預設全部）')
    ap.add_argument('--list', action='store_true', help='只列出內容和大小，不打包')
    a = ap.parse_args()
    parts = a.only or sorted(PARTS)
    paths = [p for k in parts for p in PARTS[k] if os.path.isdir(os.path.join(ROOT, p))]
    total = 0
    for p in paths:
        s = size_of(os.path.join(ROOT, p))
        total += s
        print(f'{p:28s} {s / 1e9:6.2f} GB')
    print(f'{"合計":26s} {total / 1e9:6.2f} GB')
    if a.list:
        return 0
    if not a.out:
        print('要給 --out 檔案路徑（或用 --list 只看大小）')
        return 1
    out = os.path.abspath(os.path.expanduser(a.out))
    if out.startswith(ROOT + os.sep):
        print('別把 .tar 寫在專案資料夾裡（會被打包進自己，也可能被 git 看到）：換個地方，例如桌面或隨身碟')
        return 1
    if os.path.exists(out):
        print(f'{out} 已經存在，不覆蓋。換個檔名，或先自己移走它')
        return 1
    free = os.statvfs(os.path.dirname(out))
    if free.f_bavail * free.f_frsize < total * 1.05:
        print(f'目的地空間不夠：需要約 {total / 1e9:.1f} GB')
        return 1
    done = 0
    with tarfile.open(out, 'w') as tf:
        for p in paths:
            for d, _, fs in os.walk(os.path.join(ROOT, p)):
                for f in sorted(fs):
                    if f == '.DS_Store':
                        continue
                    full = os.path.join(d, f)
                    tf.add(full, arcname=os.path.relpath(full, ROOT))
                    done += os.path.getsize(full)
                print(f'\r{done / 1e9:6.2f} / {total / 1e9:.2f} GB', end='', flush=True)
    print(f'\n寫好了：{out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
