"""Delay from a picture to the picture that shows the answer, measured the same way in the App and in the bench: which delay best explains
where the AI saw Santa (its own box, both sides) by its own mouse moves.  python realdata/lagfit.py [BENCH_RECORDING_DIR ...]"""
import gzip, json, os, sys, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..', 'recordings')
A = ['20261222-021237', '20261222-021323', '20261222-050824', '20261222-224349', '20261223-003605', '20261223-012326']
def segs(d):
    S, c = [], []
    for l in gzip.open(os.path.join(d, 'ai.jsonl.gz'), 'rt'):
        try: r = json.loads(l)
        except ValueError: break
        ok = r.get('state') == 'play' and r.get('santa') and r.get('mouse') and not r.get('coast') and (r.get('energy') is None or r['energy'] > .02) and not any(a.get('type') in ('up', 'down') for a in r.get('acts') or [])
        if not ok or (c and not 0 < r['t'] - c[-1][0] < .15):
            if len(c) > 25: S.append(np.array(c))
            c = []
        if ok:
            mv = [a for a in r.get('acts') or [] if a.get('type') == 'move']; c.append((r['t'], mv[-1]['x'] if mv else r['mouse'][0], (r['santa'][0] + r['santa'][2]) / 2))
    if len(c) > 25: S.append(np.array(c))
    return S
def fit(S):
    W = [s[a:a + 24] for s in S for a in range(0, len(s) - 24, 12) if np.ptp(s[a:a + 24, 1]) > 12]; L = np.arange(.03, .26, .005); E = []; G = []
    for lat in L:
        X, Y = [], []
        for w in W:
            t = w[:, 0] - lat; k = t >= w[0, 0]
            if k.sum() < 8: continue
            m = w[np.searchsorted(w[:, 0], t[k], side='right') - 1, 1]; X.append(m - m.mean()); Y.append(w[k, 2] - w[k, 2].mean())
        X, Y = np.concatenate(X), np.concatenate(Y); g = (X @ Y) / (X @ X); G.append(g); E.append(np.mean(np.abs(Y - g * X)) / np.mean(np.abs(Y)))
    i = int(np.argmin(E)); n = np.concatenate([np.diff(w[:, 0]) for w in W]); return len(W), L[i], G[i], E[i], np.median(n)
for d in [os.path.join(R, a) for a in A] + sys.argv[1:]:
    S = segs(d); print(d[-22:], 'windows %d  delay %.3f s  gain %.2f  unexplained %.0f%%  picture every %.0f ms' % ((lambda a: (a[0], a[1], a[2], 100 * a[3], 1000 * a[4]))(fit(S))) if S else 'nothing')
S = [s for a in A for s in segs(os.path.join(R, a))]; print('App together: delay %.3f' % fit(S)[1])
