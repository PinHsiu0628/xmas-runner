"""Is there always a way through the joined courses? Same joining rules as js/course.js, a perfect player who
sees everything and moves at most V u/s (App: up to ~7 seen). Counts rows nobody could pass, per km."""
import json, os, sys
import numpy as np
D = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'course.json'))); K, UX = D['units_per_m'], D['units_per_u']
BODY = .55; NX = 109; X = np.linspace(-5.4, 5.4, NX); dx = X[1] - X[0]
def run(seed, vary, V, km=20, skate=False):
    r = np.random.default_rng(seed); cur = 0.0; O = []; last = -1
    while cur < km * 1000 * K:
        i = r.integers(D['n']);
        if i == last: continue
        mir = vary and r.random() < .5; sq = r.uniform(.92, 1.2) if vary else 1; sh = r.uniform(-.35, .35) if vary else 0
        for k, m, a, b in D['pieces'][i]['objects']:
            if k in ('can', 'skate', 'flame', 'saw'): continue
            if mir: a, b = -b, -a
            O.append((cur + m * K * sq, np.clip(a * UX + sh, -6.6, 6.6), np.clip(b * UX + sh, -6.6, 6.6), {'wall': .55, 'spikes': .6, 'fence': .45, 'ice': .7}.get(k, .6), i))
        cur += D['pieces'][i]['len'] * K * sq; last = i
    O.sort(); sp = 26 * (1.5 if skate else 1); step = .5; n = int(cur / step); blk = np.zeros((n + 4, NX), bool); who = {}
    for d, a, b, hd, i in O:
        for q in range(max(0, int((d - hd - .3) / step)), min(n, int((d + hd + .3) / step) + 1)): blk[q] |= (X > a - BODY) & (X < b + BODY); who[q] = i
    ok = np.ones(NX, bool); mv = int(np.floor(V * UX * step / sp / dx + 1e-6)); acc = V * UX * step / sp / dx; f = 0.; bad = []
    for q in range(n):
        f += acc; m = int(f); f -= m
        if m: ok = np.convolve(ok, np.ones(2 * m + 1), 'same') > 0
        o2 = ok & ~blk[q]
        if not o2.any(): bad.append(who.get(q)); o2 = np.ones(NX, bool)
        ok = o2
    return len(bad) / km, bad
for v in (0, 1):
    for V in (3.5, 5, 7):
        for sk in (False, True): b = [run(s, v, V, skate=sk) for s in range(3)]; print('vary', v, 'top speed', V, 'skating' if sk else 'running', 'impossible rows per km %.2f' % np.mean([x[0] for x in b]), sorted(set(sum((x[1] for x in b), [])), key=str)[:12])
