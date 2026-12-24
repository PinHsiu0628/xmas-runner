"""How the App's Santa really answers the mouse: fit pure delay + first-order lag + top speed to the
recorded mouse moves and the place he was then seen at. Run: python realdata/motion.py"""
import gzip, itertools, json, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); REC = os.path.join(HERE, '..', 'recordings')
NAMES = ['20261222-021237', '20261222-021323', '20261222-050824', '20261222-224349', '20261223-003605', '20261223-012326']
def series(n):
    """stretches of driving: t, mouse x, Santa x (window px), road half width at his feet"""
    segs, cur = [], []
    Z = np.load(os.path.join(HERE, 'santa', n + '.npz')); info = json.load(open(os.path.join(REC, n, 'info.json'))); VW = info['videos'][0]['w']
    for l in gzip.open(os.path.join(REC, n, 'ai.jsonl.gz'), 'rt'):
        r = json.loads(l)
        v = r.get('v'); ok = v is not None and v < len(Z['x']) and np.isfinite(Z['x'][v]) and r.get('state') == 'play' and r.get('santa') and r.get('mouse') and r.get('u') is not None and (r.get('energy') is None or r['energy'] > 0.02)
        jump = ok and any(a.get('type') in ('up', 'down') for a in r.get('acts') or [])
        if not ok or jump or (cur and r['t'] - cur[-1][0] > 0.15):
            if len(cur) > 25: segs.append(np.array(cur))
            cur = []
        if ok:
            # the mouse after this frame's own move: r['acts'] carries it
            mv = [a for a in r.get('acts') or [] if a.get('type') == 'move']
            xx = float(Z['x'][v]); cur.append((r['t'], mv[-1]['x'] if mv else r['mouse'][0], xx * VW, (xx - 0.50) / 0.4954, r['u']))
    if len(cur) > 25: segs.append(np.array(cur))
    return segs
def sim(t, m, x0, gain, lat, tau, vmax, xlo, xhi):
    """target = where the mouse says (delay lat), he follows with lag tau and top speed vmax (px/s)"""
    h = 0.005; T = np.arange(t[0], t[-1], h)
    mi = m[np.clip(np.searchsorted(t, T - lat, side='right') - 1, 0, len(t) - 1)]
    goal, x, out, prev = x0, x0, np.empty(len(T)), mi[0]
    for i in range(len(T)):
        goal = min(xhi, max(xlo, goal + gain * (mi[i] - prev))); prev = mi[i]
        v = (goal - x) / max(tau, h); v = max(-vmax, min(vmax, v)); x += v * h; out[i] = x
    return np.interp(t, T, out)
if __name__ == '__main__':
    A = [(n, s) for n in NAMES for s in series(n)]
    er = np.concatenate([s[:, 4] - s[:, 3] for _, s in A]); print('where the AI then thought he was minus where he was (u): mean %.3f std %.3f p95 %.3f' % (np.median(er), er.std(), np.percentile(np.abs(er), 95)))
    print('stretches', [(n[4:], len(s), round(s[-1, 0] - s[0, 0], 1)) for n, s in A])
    hw = 0.5 * 1.42 * 0.70 * 435        # half the road at his feet, px
    def windows(s):                       # short windows, so one mistake does not run on
        for a in range(0, len(s) - 20, 12): yield s[a:a + 24]
    W = [w for _, s in A for w in windows(s) if np.ptp(w[:, 1]) > 12]
    print('windows with real moves', len(W))
    def err(p, W=W):
        gain, lat, tau, vm = p; e = []
        for w in W:
            y = sim(w[:, 0], w[:, 1], w[0, 2], gain, lat, tau, vm * hw, 0.0, 435.0); d = (y - w[:, 2])[5:]; e.append(np.abs(d - np.median(d)) / hw)    # where he starts from is free: moves already on their way are not known
        return float(np.mean(np.concatenate(e)))
    best = (9, None)
    for p in itertools.product((1.3, 1.5, 1.7), (0.04, 0.07, 0.10, 0.13), (0.005, 0.03, 0.06), (3.5, 5, 8, 30)):
        e = err(p); best = min(best, (e, p))
    e, p = best; step = [0.1, 0.015, 0.015, 1.0]
    for _ in range(3):
        for i in range(4):
            for d in (-1, 1):
                q = list(p); q[i] = max(0.002, q[i] + d * step[i]); eq = err(q)
                if eq < e: e, p = eq, tuple(q)
        step = [s / 1.5 for s in step]
    print('best: gain %.2f, delay %.3f s, lag %.3f s, top speed %.1f u/s; mean error %.3f u' % (*p, e))
    for vm in (3.5, 5, 8, 30): print('  top speed %4.1f -> error %.3f' % (vm, err((p[0], p[1], p[2], vm))))
    for lt in (0.05, 0.08, 0.11, 0.14): print('  delay %.2f -> error %.3f' % (lt, err((p[0], lt, p[2], p[3]))))
    v = np.concatenate([np.diff(s[:, 3]) / np.diff(s[:, 0]) for _, s in A]); print('seen speed u/s p50/90/98/99.5/max', np.percentile(np.abs(v), [50, 90, 98, 99.5, 100]).round(2))
    for nm, sg in (('right', 1), ('left', -1)):
        print(' ', nm, 'p98', np.percentile(np.maximum(sg * v, 0)[sg * v > 0.3], 98).round(2))
    for n in NAMES:
        ws = [w for nn, s in A if nn == n for w in windows(s) if np.ptp(w[:, 1]) > 12]
        if ws: print('  ', n, 'windows', len(ws), 'error %.3f' % err(p, ws))
