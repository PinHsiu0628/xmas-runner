"""Collect hazard training data with one collector and several hidden game windows, on any OS.

    python hazard/collect_many.py --out hazard/data/NAME --minutes 60 --windows 6 --seg vision/seg.pt

Same mix of looks as the Mac pipeline: windows cycle through App-like close camera with many
fences, App-like with some fences, and random looks at many window sizes.
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)
PS = '360x780,390x844,430x932,414x896,375x812,393x852,440x968'
ALL = '360x780,390x844,430x932,414x896,600x900,768x1024,1024x768,800x600'
MIX = [('haz=1&show=0&skin=orig&xtra=1&close=0.7&fence=0.6', PS),
       ('haz=1&show=0&skin=orig&xtra=1&close=0.4&fence=0.4', PS),
       ('haz=1&show=0&skin=rand&xtra=1&close=0.4&fence=0.4', ALL)]
# --mix app: the test game's App mode (camera, road width and obstacle density measured from the
# phone recording; see skins.js appCam), in the game's own look and in random looks
MIX_APP = [('haz=1&show=0&skin=orig&xtra=1&app=1&fence=0.5', PS),
           ('haz=1&show=0&skin=orig&xtra=1&app=1&fence=0.2', PS),
           ('haz=1&show=0&skin=rand&xtra=1&app=1&fence=0.4', PS)]

# --mix real: courses built from the pieces measured in the App (js/course.js), at the App's skating speed and spacing
MIX_REAL = [('haz=1&show=0&skin=orig&xtra=1&app=1&course=real&vary=1&cfg=RUNUP:30', PS),
            ('haz=1&show=0&skin=rand&xtra=1&app=1&course=real&vary=1&cfg=RUNUP:30', PS)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--minutes', type=float, default=60)
    ap.add_argument('--windows', type=int, default=6)
    ap.add_argument('--port', type=int, default=8790, help='first port; collector k listens on port+k')
    ap.add_argument('--collectors', type=int, default=1, help='one Python process handles ~150 pictures/s: run several')
    ap.add_argument('--seg', default=os.path.join(BOT, 'vision', 'seg.pt'))
    ap.add_argument('--shard', type=int, default=4000)
    ap.add_argument('--mix', default='default', choices=['default', 'app', 'real'])
    ap.add_argument('--logs', default=None, help='folder for the logs (default: next to --out)')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    logs = a.logs or os.path.dirname(os.path.abspath(a.out))
    py = sys.executable
    cols = [subprocess.Popen([py, os.path.join(HERE, 'collect.py'), '--port', str(a.port + k), '--out', a.out,
                              '--shard', str(a.shard), '--seg', a.seg],
                             stdout=open(os.path.join(logs, f'collect_many_collector{k}.log'), 'w'), stderr=subprocess.STDOUT)
            for k in range(a.collectors)]
    time.sleep(10)
    hl = []
    for i in range(a.windows):
        mix = {'app': MIX_APP, 'real': MIX_REAL}.get(a.mix, MIX)
        q, sizes = mix[i % len(mix)]
        port = a.port + (i % a.collectors)
        hl.append(subprocess.Popen([py, os.path.join(BOT, 'headless.py'), '--port', str(port), '--minutes', str(a.minutes),
                                    '--width', '390', '--height', '844', '--query', q, '--reseed', '75', '--sizes', sizes],
                                   stdout=open(os.path.join(logs, f'collect_many_window{i}.log'), 'w'), stderr=subprocess.STDOUT))
        time.sleep(2)
    for p in hl:
        p.wait()
    time.sleep(5)
    open(os.path.join(a.out, 'STOP'), 'w').close()
    for col in cols:
        try:
            col.wait(timeout=120)
        except subprocess.TimeoutExpired:
            col.terminate()
            col.wait()
    os.remove(os.path.join(a.out, 'STOP'))
    n = len([f for f in os.listdir(a.out) if f.endswith('.npz')])
    print(time.strftime('%H:%M:%S'), f'done: {n} shards in {a.out}', flush=True)


if __name__ == '__main__':
    main()
