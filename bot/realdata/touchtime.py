"""For how long does a row of obstacles touch Santa in the App?  python touchtime.py    The human's long game (154509): how often his body is over
an obstacle's place, by the time since its front reached his feet, without and with a hit there. Shielded stretches (from a shield on, 5 s) are left out."""
import json, os, sys, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); import hud
g = '20261222-154509'; Z = np.load(f'{H}/santa/{g}.npz'); M = np.load(f'{H}/maps/{g}.npz'); t, m = M['t'], M['m']; ok = np.isfinite(m); mm = np.maximum.accumulate(m[ok]); tt = t[ok]; u = (Z['x'] - .5) / .4954
d = hud.load(g); e = np.isfinite(d['e']); te, E = d['t'][e], d['e'][e]; O = json.load(open(f'{H}/objects.json'))[g]; SH = [float(p['from'].split('@')[1]) + o[1] for p in json.load(open(f'{H}/course.json'))['pieces'] if p['from'].startswith(g) for o in p['objects'] if o[0] == 'shield']; TS = [float(np.interp(s, mm, tt)) for s in SH]
B = np.arange(-.2, 1.0, .03); n = np.zeros(len(B)); hit = np.zeros(len(B)); rows = 0
for hw in (.06,):
    for o in O:
        if o[0] not in ('wall', 'spikes', 'fence', 'ice') or o[1] < 900: continue
        T = float(np.interp(o[1], mm, tt))
        if any(-.3 < T - s < 5.5 for s in TS): continue
        k = (te > T - .3) & (te < T + .9); drop = k.sum() > 3 and E[k].max() - E[k].min() > 25; rows += 1
        for i, b in enumerate(B):
            x = np.interp(T + b, t, u); on = o[2] - hw < x < o[3] + hw; hit[i] += on and drop; n[i] += on and not drop
print('rows', rows); print('s after its front came: over its place, no hit / hit')
for b, a, c in zip(B, n, hit): print('  %+.2f  %3d / %d' % (b, a, c))
