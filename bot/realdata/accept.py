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
def summary(runs, open_=False, off=0):
    for r in runs: r['app_m'] = round(r['dist'] / K + off if open_ else (r['dist'] - RUNUP) / K + 890, 1)      # what the App's counter would show
    d = np.maximum(1, np.array([r['app_m'] - 890 for r in runs])); h = sum(r['hits'] for r in runs); kinds = {}
    for r in runs:
        for x in r.get('hit_list', []): kinds[x[0]] = kinds.get(x[0], 0) + 1
    s = {'games': len(d), 'p10': np.percentile(d, 10), 'p50': np.median(d), 'p90': np.percentile(d, 90), 'worst': d.min(), 'best': d.max(), 'mean': d.mean(), 'hits_per_km': h / d.sum() * 1000}
    s = {k: round(float(v), 2) for k, v in s.items()}
    s['reach'] = {str(m): round(float(np.mean(d + 890 >= m)), 2) for m in (1000, 2000, 3000, 5000, 10000)}; s['kinds'] = kinds
    return s
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('name'); ap.add_argument('--games', type=int, default=30); ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--seed0', type=int, default=100); ap.add_argument('--query', default=''); ap.add_argument('--set', action='append', default=[]); ap.add_argument('--port0', type=int, default=8900)
    ap.add_argument('--max-min', type=float, default=120); ap.add_argument('--cap', type=int, default=9200); ap.add_argument('--cfg', default=''); ap.add_argument('--lag', type=int, default=125); ap.add_argument('--step', type=int, default=50, help='ms between pictures'); ap.add_argument('--fw', type=int, default=320, help='picture width'); ap.add_argument('--memory', default='', help='what the AI starts with; --open: like in the App, a stored calibration 10% off and nothing else'); ap.add_argument('--open', action='store_true', help="the App's own beginning (dash, shield, fixed first pieces) and its battery drain"); ap.add_argument('--hudoff', type=float, default=0, help="12: the App's counter runs that far ahead of the road map (with --open), see js/course.js"); ap.add_argument('--manifest', default='', help='courses made beforehand by manifest.js'); ap.add_argument('--record', action='store_true'); ap.add_argument('--only', default='', help='just these games, e.g. 1,6,16')
    a = ap.parse_args(); os.chdir(BOT); os.makedirs(OUT, exist_ok=True); env = dict(os.environ, PYTHONIOENCODING='utf-8', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', XR_MEM_FIXED='1')     # every game starts with the same memory
    for kv in a.set: k, v = kv.split('=', 1); env[k] = v
    W = []
    gd = os.path.join(OUT, a.name + '.games'); shutil.rmtree(gd, ignore_errors=True); os.makedirs(gd); env['XR_GAMES'] = f'{gd}:{a.games}'     # who plays which game (names only)
    if a.only:
        want = {int(x) for x in a.only.split(',')}; env['XR_GAMES'] = f'{gd}:{max(want)}'; a.games = len(want)
        for i in range(1, max(want) + 1):
            if i not in want: open(os.path.join(gd, str(i)), 'w').close()
    for k in range(a.workers):
        base = os.path.join(OUT, f'{a.name}.w{k}'); shutil.copyfile(os.path.join(BOT, a.memory or ('validation/memory_open.json' if a.open else 'memory.json')), base + '.mem.json'); lf = open(base + '.log', 'w', encoding='utf-8'); port = a.port0 + k
        q = f'skin=orig&app=1&fw={a.fw}&course=real&step={a.step}&stepj=10&lag={a.lag}&lagj=15&show=0&cfg=CSEED:{a.seed0},CAP:{round((a.cap + 890 - a.hudoff) * K if a.open else a.cap * K + RUNUP)}' + (',' + a.cfg if a.cfg else '') + a.query + ('&open=1' if a.open else '') + (f'&hudoff={a.hudoff:g}' if a.hudoff else '') + (f'&manifest={a.manifest}' if a.manifest else '')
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
    s = summary(runs, a.open, a.hudoff) if runs else {}
    if a.manifest and runs:                       # were these the courses written down?
        H = json.load(open(os.path.join(HERE, 'manifests', a.manifest, 'index.json')))['hash']; bad = [r['game'] for r in runs if r.get('course') != H[str(r['game'])]]
        s['course_check'] = 'ok' if not bad else f'WRONG COURSE in games {bad}'; print('courses:', s['course_check'], flush=True)
    s.update(name=a.name, hudoff=a.hudoff, set=a.set, query=W[0][4], seed0=a.seed0, wall_min=round((time.time() - t0) / 60, 1), ms=[w[3]['ms_avg'] if w[3] else None for w in W], aim=W[0][3]['aim'] if W[0][3] else None, xaim=W[0][3]['xaim'] if W[0][3] else None, hz=W[0][3]['hz_live'] if W[0][3] else None,
             brain=md5(os.path.join(BOT, env.get('XR_BRAIN_DIR', ''), 'brain.py')), hazard=md5(env.get('XR_HAZ_PT') or os.path.join(BOT, 'hazard', 'hazard.pt')), seg=md5(env.get('XR_SEG_PT') or os.path.join(BOT, 'vision', 'seg.pt')))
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
