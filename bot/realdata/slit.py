"""How many metres after an obstacle crosses the map's scan line it reaches Santa: from the battery drops
in the App games (the drop comes when he touches it). Prints the offset; deaths.py uses it."""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import deaths, hud
E = []
for n in '20261222-021237 20261222-021323 20261222-050824 20261222-224349 20261223-003605 20261223-012326'.split():
    at, H = deaths.meters(n); O = deaths.objs(n); V = deaths.pts(n); Z = np.load(os.path.join(HERE, 'santa', n + '.npz'))
    ok = np.isfinite(H['e']); t, e = H['t'][ok], H['e'][ok]
    for i in range(1, len(e)):
        if e[i - 1] - e[i] < 25 or t[i] - t[i - 1] > .3: continue
        m, sp = at(t[i]); k = [j for j in range(len(Z['x'])) if 0 <= t[i] - V[j] < .15 and np.isfinite(Z['x'][j])]
        if not k or not np.isfinite(m): continue
        u = [(Z['x'][j] - .509) / .497 for j in k]; c = [(round(m - o[1], 1), o[0]) for o in O if 2 < m - o[1] < 22 and o[2] - .15 < max(u) and min(u) < o[3] + .15]
        E.append(c); print(n, 'drop at %.2f s, %.0f m' % (t[i], m), 'u %.2f' % np.mean(u), 'things under him, metres after the scan line:', c)
g = np.arange(4, 20, .25); s = [sum(any(abs(c[0] - x) < 1.2 for c in L) for L in E) for x in g]; b = g[np.array(s) == max(s)]; print('offset %.1f m explains %d of %d drops' % (b.mean(), max(s), len(E)))
