"""Play whole games on the measured App courses, with the App's rules, and say how far they go.
  python accept.py NAME --games 30 [--workers 3] [--seed0 100] [--query "&vary=1"] [--set XR_X=1 ...]
Lock-step (&step=50): the computer's speed changes nothing, so several workers may run at once.
Game k of a seed is always the same course; the workers share the games out, so any two
versions with the same --seed0 meet the same courses, whatever the number of workers. Metres are the App's (not played: the dash and
the shield, to ~890 m in the App. Distances count from there; 'reach' adds the 890). -> OUT/NAME.json, and a line of results."""
import argparse, json, os, shutil, subprocess, sys, time, urllib.request
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE)
OUT = r'D:\xmas-cache\accept' if os.name == 'nt' else os.path.join(BOT, 'validation', 'runs'); K = 26 / 23; RUNUP = 230   # C.RUNUP in js/course.js: empty road under the shield
def get(port):
    try: return json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/bot/stats', timeout=10))
    except Exception: return None
def summary(runs):
    d = np.maximum(1, np.array([(r['dist'] - RUNUP) / K for r in runs])); h = sum(r['hits'] for r in runs); kinds = {}
    for r in runs:
        for x in r.get('hit_list', []): kinds[x[0]] = kinds.get(x[0], 0) + 1
    s = {'games': len(d), 'p10': np.percentile(d, 10), 'p50': np.median(d), 'p90': np.percentile(d, 90), 'worst': d.min(), 'best': d.max(), 'mean': d.mean(), 'hits_per_km': h / d.sum() * 1000}
    s = {k: round(float(v), 2) for k, v in s.items()}
    s['reach'] = {str(m): round(float(np.mean(d + 890 >= m)), 2) for m in (1000, 2000, 3000, 5000, 10000)}; s['kinds'] = kinds
    return s
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('name'); ap.add_argument('--games', type=int, default=30); ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--seed0', type=int, default=100); ap.add_argument('--query', default=''); ap.add_argument('--set', action='append', default=[]); ap.add_argument('--port0', type=int, default=8900)
    ap.add_argument('--max-min', type=float, default=120); ap.add_argument('--cap', type=int, default=9200); ap.add_argument('--cfg', default=''); ap.add_argument('--lag', type=int, default=125); ap.add_argument('--record', action='store_true'); ap.add_argument('--only', default='', help='just these games, e.g. 1,6,16')
    a = ap.parse_args(); os.makedirs(OUT, exist_ok=True); env = dict(os.environ, PYTHONIOENCODING='utf-8', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    for kv in a.set: k, v = kv.split('=', 1); env[k] = v
    W = []
    gd = os.path.join(OUT, a.name + '.games'); shutil.rmtree(gd, ignore_errors=True); os.makedirs(gd); env['XR_GAMES'] = f'{gd}:{a.games}'     # who plays which game (names only)
    if a.only:
        want = {int(x) for x in a.only.split(',')}; env['XR_GAMES'] = f'{gd}:{max(want)}'; a.games = len(want)
        for i in range(1, max(want) + 1):
            if i not in want: open(os.path.join(gd, str(i)), 'w').close()
    for k in range(a.workers):
        base = os.path.join(OUT, f'{a.name}.w{k}'); shutil.copyfile(os.path.join(BOT, 'memory.json'), base + '.mem.json'); lf = open(base + '.log', 'w', encoding='utf-8'); port = a.port0 + k
        q = f'skin=orig&app=1&fw=320&course=real&step=50&stepj=10&lag={a.lag}&lagj=15&show=0&cfg=CSEED:{a.seed0},CAP:{round(a.cap * K + RUNUP)}' + (',' + a.cfg if a.cfg else '') + a.query
        tb = subprocess.Popen([sys.executable, 'testbench.py', '--port', str(port), '--memory', base + '.mem.json'] + (['--record', base + '.rec'] if a.record else []), cwd=BOT, env=env, stdout=lf, stderr=subprocess.STDOUT)
        W.append([port, tb, None, None, q, lf])
    for w in W:
        for _ in range(240):
            if get(w[0]): break
            time.sleep(.5)
        port, q, lf = w[0], w[4], w[5]
        w[2] = subprocess.Popen([sys.executable, 'headless.py', '--port', str(port), '--minutes', str(a.max_min), '--width', '440', '--height', '956', '--query', q], cwd=BOT, env=env, stdout=lf, stderr=subprocess.STDOUT)
    t0 = time.time(); seen = [0, t0]
    while time.time() - t0 < a.max_min * 60:
        time.sleep(3)
        for k, w in enumerate(W):
            s = get(w[0]) if w[2].poll() is None else None
            if s: w[3] = s
        if sum(len(w[3]['runs']) for w in W if w[3]) >= a.games: break
        fr = sum(w[3]['frames'] for w in W if w[3])
        if fr != seen[0]: seen = [fr, time.time()]
        elif time.time() - seen[1] > 150 and fr: print('WARNING: no pictures for 150 s', flush=True); break
        if all(w[2].poll() is not None for w in W): break
    for w in W: stop(w)
    runs = [r for k, w in enumerate(W) if w[3] for r in w[3]['runs']]; runs.sort(key=lambda r: r.get('game') or 0)
    md5 = lambda p: __import__('hashlib').md5(open(p, 'rb').read()).hexdigest()[:8]
    if len(runs) < a.games: print('WARNING: only', len(runs), 'of', a.games, 'games finished', flush=True)
    s = summary(runs) if runs else {}
    s.update(name=a.name, set=a.set, query=W[0][4], seed0=a.seed0, wall_min=round((time.time() - t0) / 60, 1), ms=[w[3]['ms_avg'] if w[3] else None for w in W], aim=W[0][3]['aim'] if W[0][3] else None, xaim=W[0][3]['xaim'] if W[0][3] else None, hz=W[0][3]['hz_live'] if W[0][3] else None,
             brain=md5(os.path.join(BOT, 'brain.py')), hazard=md5(env.get('XR_HAZ_PT') or os.path.join(BOT, 'hazard', 'hazard.pt')), seg=md5(os.path.join(BOT, 'vision', 'seg.pt')))
    json.dump({'summary': s, 'runs': runs}, open(os.path.join(OUT, a.name + '.json'), 'w'), indent=0)
    print(json.dumps(s, ensure_ascii=False), flush=True)
def stop(w):
    for p in (w[2], w[1]):
        if p.poll() is None:
            if p is w[1] and '--record' in p.args: p.terminate(); time.sleep(4)
            if os.name == 'nt': subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], capture_output=True)
            else:
                p.terminate()
                try: p.wait(8)
                except subprocess.TimeoutExpired: p.kill()
if __name__ == '__main__': main()
