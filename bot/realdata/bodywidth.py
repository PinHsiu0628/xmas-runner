"""How wide is Santa for the App?  Every obstacle he passed at its side: distance from his middle to its nearest edge (road half widths u),
the least of it while its row lies at his feet, and whether the battery fell then.  python realdata/bodywidth.py"""
import os, sys, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import deaths
PASS, HIT = [], []
for g in ('20261222-154509', '20261222-021237', '20261222-021323', '20261222-050824', '20261222-224349', '20261223-003605', '20261223-012326'):
    at, H = deaths.meters(g); O = [o for o in deaths.objs(g) if o[0] in ('wall', 'spikes', 'fence')]; V = deaths.pts(g); X = np.load(os.path.join(HERE, 'santa', g + '.npz'))['x']; n = min(len(V), len(X)); V, X = V[:n], X[:n]
    ok = np.isfinite(H['m']); T, M = H['t'][ok], np.maximum.accumulate(H['m'][ok]); up = np.r_[True, np.diff(M) > 0]; T, M = T[up], M[up]
    e = np.isfinite(H['e']); te, E = H['t'][e], H['e'][e]; drop = [(te[i - 1] + te[i]) / 2 for i in range(1, len(E)) if E[i - 1] - E[i] >= 25 and te[i] - te[i - 1] < .5]
    U = (X - .509) / .497
    for o in O:
        tc = np.interp(o[1] + deaths.OFF, M, T, left=np.nan, right=np.nan)
        if not np.isfinite(tc) or np.min(np.abs(T - tc)) > .6: continue
        k = (np.abs(V - tc) < .05) & np.isfinite(U)
        if k.sum() < 2: continue
        c = float(np.min(np.maximum(o[2] - U[k], U[k] - o[3])))
        (HIT if any(-.12 < d - tc < .2 for d in drop) else PASS).append((c, g[-6:], o[0], round(o[1] + 12)))
b = np.arange(-.05, .31, .03); p = np.histogram([x[0] for x in PASS], b)[0]; h = np.histogram([x[0] for x in HIT], b)[0]
print('distance u     hit  not hit'); [print('%+.2f..%+.2f  %4d %6d' % (b[i], b[i + 1], h[i], p[i])) for i in range(len(p))]
print('hits:', sorted((round(x[0], 2), *x[1:]) for x in HIT)); print('closest passes without a hit:', sorted((round(x[0], 2), *x[1:]) for x in PASS if x[0] > -.03)[:25]); print('bench: 0.087')
