"""Find the ready-made pieces the App builds its courses from (maps of the two long games).
A seam is a place where what comes before and what comes after are found elsewhere, but not together.
  python pieces.py -> pieces.json  [{game, m0, m1, objects: [[kind, metres from the start, u0, u1]]}]  one of each"""
import json, os
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as sw
HERE = os.path.dirname(os.path.abspath(__file__)); W = 40
O = json.load(open(os.path.join(HERE, 'objects.json')))
def grid(n):
    z = np.load(os.path.join(HERE, 'maps', n + '.npz')); a = z['om'][:, 0].astype(np.float32) / 255
    a = a[:len(a) // 2 * 2].reshape(-1, 2, 64).max(1); a = np.maximum(a[:, ::2], a[:, 1::2]); a[:200] = 0     # 1 m rows, 32 columns; the opening dash is dropped
    k = np.array([.25, .5, .25]); return np.apply_along_axis(lambda v: np.convolve(v, k, 'same'), 0, a)
G = {n: grid(n) for n in O}; names = list(G); B = np.concatenate([np.vstack([G[n], np.zeros((W, 32), np.float32)]) for n in names]); off = {names[0]: 0, names[1]: len(G[names[0]]) + W}
X = sw(B, W, axis=0).reshape(len(B) - W + 1, -1).astype(np.float32); X = X - X.mean(1, keepdims=True); X /= np.sqrt((X ** 2).sum(1, keepdims=True)) + 1e-3
def near(M):        # a match one metre off still counts
    N = M.copy(); N[:, 1:] |= M[:, :-1]; N[:, :-1] |= M[:, 1:]; return N
n = len(X); keep = np.ones(n) * np.nan
for a in range(W, n, 1000):
    b = min(n, a + 1000); L = near(X[a - W:b - W] @ X.T > .72)[:, :n - W]; R = near(X[a:b] @ X.T > .72)[:, W:]
    i = np.arange(a, b)
    both, any_ = (L & R).sum(1) - 1, np.minimum(L.sum(1), R.sum(1)) - 1
    keep[a:b] = np.where(any_ >= 2, both / np.maximum(any_, 1), np.nan)
res = []
for g in names:
    k = keep[off[g]:off[g] + len(G[g])]; m0 = 700
    lo = np.flatnonzero(k < .5); seams = []
    for grp in np.split(lo, np.flatnonzero(np.diff(lo) > 12) + 1) if len(lo) else []:
        seams.append(int(m0 + grp[np.nanargmin(k[grp])]))
    # cut in the middle of the empty stretch there
    ob = np.array([[o[1], o[1] + 3] for o in O[g] if o[0] not in ('can', 'skate')]); cuts = []
    for s in seams:
        gaps = [(ob[j + 1, 0] - ob[j, 1], (ob[j + 1, 0] + ob[j, 1]) / 2) for j in range(len(ob) - 1) if abs((ob[j + 1, 0] + ob[j, 1]) / 2 - s) < 25]
        if gaps: cuts.append(round(max(gaps)[1]))
    cuts = sorted(set(cuts)); print(g, 'seams', len(cuts), 'spacing', np.diff(cuts)[:60])
    for a, b in zip(cuts[:-1], cuts[1:]):
        if 40 <= b - a <= 420: res.append({'game': g, 'm0': a, 'm1': b, 'objects': [[o[0], round(o[1] - a, 1), o[2], o[3]] for o in O[g] if a <= o[1] < b]})
# one of each
def pic(p): return G[p['game']][p['m0'] - 700:p['m1'] - 700]
lib = []
for p in res:
    A = pic(p)
    for q in lib:
        C = pic(q)
        if abs(len(A) - len(C)) > 25: continue
        L = min(len(A), len(C)) - 14; best = 0
        for s in range(-12, 13):
            x, y = A[max(0, s) :][:L], C[max(0, -s):][:L]; l = min(len(x), len(y)); best = max(best, np.corrcoef(x[:l].ravel(), y[:l].ravel())[0, 1])
        if best > .62: q['n'] += 1; break
    else: p['n'] = 1; lib.append(p)
json.dump(lib, open(os.path.join(HERE, 'pieces.json'), 'w'))
# the courses for the test game: every piece as often as it was met; plus the places where the AI died
from objects import objects
named = {}; P = [{'len': p['m1'] - p['m0'], 'from': f"{p['game']}@{p['m0']}", 'objects': p['objects']} for p in res]
for nm, g, a, b in (('921', '20261222-021237', 884, 1000), ('974', '20261222-050824', 925, 974), ('997', '20261222-021323', 862, 996)):
    named[nm] = len(P) + len(named); P_ = {'len': b - a + 12, 'from': f'{g}@{a}', 'objects': [[o[0], round(o[1] - a, 1), o[2], o[3]] for o in objects(g) if a <= o[1] < b]}; named[nm] = P_
n0 = len(P)
def passable(p, half=.10, v=8.0, sp=23.0):
    """is there a way through what stands still, for a body this wide, moving at most v u/s"""
    us = np.linspace(-.93, .93, 63); ok = np.ones(63, bool); r = int(v * (.5 / sp) / (us[1] - us[0])) + 1
    for m in np.arange(0, p['len'], .5):
        w = np.zeros(63, bool)
        for d in range(-r, r + 1): w |= np.roll(ok, d) if d == 0 else np.concatenate([np.zeros(max(d, 0), bool), ok[max(0, -d):63 - max(d, 0)], np.zeros(max(-d, 0), bool)])
        for k, om_, a, b in p['objects']:
            if k in ('wall', 'spikes', 'fence', 'ice') and om_ - .6 <= m <= om_ + .6: w &= ~((us > a - half) & (us < b + half))
        ok = w
        if not ok.any(): return m
    return None
bad = [(p['from'], passable(p)) for p in P if passable(p) is not None]; print('no way through:', bad)
P = [p for p in P if passable(p) is None]
out = P + list(named.values())
json.dump({'units_per_m': 26 / 23, 'units_per_u': 5.78, 'n': len(P), 'named': {k: len(P) + i for i, k in enumerate(named)}, 'pieces': out}, open(os.path.join(HERE, 'course.json'), 'w'))
for k, v in named.items(): print(k, passable(v), [o for o in v['objects'] if o[0] not in ('can', 'skate')])
print('pieces', len(res), 'different', len(lib)); 
for p in lib: print(p['game'][-6:], p['m0'], p['m1'] - p['m0'], 'm seen', p['n'], {k: sum(o[0] == k for o in p['objects']) for k in ('wall', 'spikes', 'fence', 'ice', 'flame', 'saw', 'can', 'skate')})
