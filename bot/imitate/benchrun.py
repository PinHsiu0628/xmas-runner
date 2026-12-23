"""Run the AI on the web test game for a while, headless, and report how often it was hit.

    python benchrun.py --name app1 --minutes 4 --query "skin=orig&app=1" [--record] [--env XR_STEER_VMAX=12]

Several can run side by side (each picks its own --port). Everything goes to --out/NAME.*:
NAME.json (runs and hits), NAME.log, and with --record the recording folder NAME/.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)


def up(port):
    try:
        urllib.request.urlopen(f'http://127.0.0.1:{port}/bot/stats', timeout=3).read()
        return True
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', required=True)
    ap.add_argument('--minutes', type=float, default=4)
    ap.add_argument('--query', default='skin=orig&app=1&fw=320')
    ap.add_argument('--size', default='440x956')
    ap.add_argument('--port', type=int, default=8781)
    ap.add_argument('--out', default=r'D:\xmas-cache\bench' if os.name == 'nt' else os.path.join(BOT, 'bench_out'))
    ap.add_argument('--memory', default=os.path.join(BOT, 'memory.json'), help='copied, never written')
    ap.add_argument('--record', action='store_true')
    ap.add_argument('--env', action='append', default=[], help='KEY=VALUE for the AI')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, a.name)
    mem = base + '.mem.json'
    shutil.copyfile(a.memory, mem)
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    for kv in a.env:
        k, v = kv.split('=', 1)
        env[k] = v
    cmd = [sys.executable, os.path.join(BOT, 'testbench.py'), '--port', str(a.port), '--minutes', str(a.minutes + 0.4),
           '--memory', mem, '--stats-out', base + '.json']
    if a.record:
        cmd += ['--record', base]
    logf = open(base + '.log', 'w', encoding='utf-8')
    tb = subprocess.Popen(cmd, cwd=BOT, env=env, stdout=logf, stderr=subprocess.STDOUT)
    for _ in range(120):
        if up(a.port):
            break
        time.sleep(1)
    w, h = a.size.split('x')
    hl = subprocess.Popen([sys.executable, os.path.join(BOT, 'headless.py'), '--port', str(a.port), '--minutes', str(a.minutes),
                           '--width', w, '--height', h, '--query', a.query], cwd=BOT, env=env,
                          stdout=logf, stderr=subprocess.STDOUT)
    hl.wait()
    try:
        tb.wait(timeout=120)
    except subprocess.TimeoutExpired:
        tb.terminate()
    logf.close()
    st = json.load(open(base + '.json', encoding='utf-8'))
    runs = st['runs']
    dist = sum(r['dist'] for r in runs) + (st['current'] or {}).get('dist', 0)
    hits = sum(r['hits'] for r in runs) + (st['current'] or {}).get('hits', 0)
    print(json.dumps({'name': a.name, 'runs': len(runs), 'km': round(dist / 1000, 2), 'hits': hits,
                      'hits_per_km': round(hits / max(dist / 1000, 1e-6), 2),
                      'driving_hits_per_km': round(len(st.get('hits', [])) / max(dist / 1000, 1e-6), 2),
                      'dists': [round(r['dist']) for r in runs], 'ms_avg': st.get('ms_avg'),
                      'xaim': st.get('xaim'), 'aim': st.get('aim')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
