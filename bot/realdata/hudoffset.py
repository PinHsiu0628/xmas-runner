"""How far apart are the App's counter and the metres of the road map (course.json)?  Contact seen in the App: the battery drops by 36
or 72; the counter shown around that moment is compared with where the bench would touch the same obstacle (its front, minus his depth).
python realdata/hudoffset.py"""
import json, os, numpy as np, hud
H = os.path.dirname(os.path.abspath(__file__)); C = json.load(open(H + '/course.json')); P = C['pieces'][C['named']['921']]['objects']
DEPTH = {'wall': 0.6, 'spikes': 1.1, 'fence': 0.5}; PD = 0.6
ob = [(k, 884 + m, a, b) for k, m, a, b in P if k in DEPTH]; D = []
for g in ('20261222-021237', '20261222-021323', '20261222-050824', '20261222-224349', '20261223-003605', '20261223-012326'):
    d = hud.load(g); ok = np.isfinite(d['m']) & (d['m'] > 800); T, M = d['t'][ok], d['m'][ok]; e = np.isfinite(d['e']); t, E = d['t'][e], d['e'][e]
    A = np.polyfit(T, M, 1) if len(T) > 5 else None
    for i in range(1, len(E)):
        if E[i - 1] - E[i] < 25 or t[i] - t[i - 1] > .5: continue
        tc = (t[i] + t[i - 1]) / 2; near = np.abs(T - tc) < 1.5; m = np.polyval(np.polyfit(T[near], M[near], 1), tc)
        c = min(ob, key=lambda o: abs(m - 11.5 - o[1])); off = m - (c[1] - DEPTH[c[0]] - PD); D.append(off)
        print(g, 'battery %d->%d at %.1f m on the counter; %s of the map at %.1f -> offset %.1f' % (E[i - 1], E[i], m, c[0], c[1], off))
D = np.array(D); print('offset: median %.1f, from %.1f to %.1f, %d contacts' % (np.median(D), D.min(), D.max(), len(D)))
