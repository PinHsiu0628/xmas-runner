"""Road maps (roadmap.py) -> list of the things on the road: kind, metre, left and right edge (u).
  python objects.py  ->  objects.json  {game: [[kind, m, u0, u1], ...]}"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); GAMES = ('phone-20261223', '20261222-154509')
def comps(B):
    """8-connected pieces of a boolean map -> list of (rows, cols)"""
    lab = np.zeros(B.shape, np.int32); out = []; H, W = B.shape
    for r0, c0 in zip(*np.nonzero(B)):
        if lab[r0, c0]: continue
        st = [(r0, c0)]; lab[r0, c0] = len(out) + 1; pr, pc = [], []
        while st:
            r, c = st.pop(); pr.append(r); pc.append(c)
            for a in range(max(0, r - 1), min(H, r + 2)):
                for b in range(max(0, c - 1), min(W, c + 2)):
                    if B[a, b] and not lab[a, b]: lab[a, b] = len(out) + 1; st.append((a, b))
        out.append((np.array(pr), np.array(pc)))
    return out
def split(r, c, cm):
    """two obstacles close behind each other make one piece on the map: cut where, at least 2 m on, the
    row's shape changes (new feet: other columns, or wider)"""
    rows = range(r.min(), r.max() + 1); prev = None; cuts = []; start = r.min()
    if np.mean(cm[r, c][:, 0] - cm[r, c][:, 2] > 40) > .2: return [(r, c)]
    for k in rows:
        cs = np.zeros(64, bool); cs[c[r == k]] = True
        if prev is not None and k - start >= 5 and (cs & ~prev).sum() >= 4 or prev is not None and k - start >= 7 and (prev & ~cs).sum() >= 14 and r.max() - k >= 5: cuts.append(k); start = k; prev = cs
        elif prev is None or k - start < 4: prev = cs if prev is None else prev | cs
    out = []
    for a, b in zip([r.min()] + cuts, cuts + [r.max() + 1]):
        q = (r >= a) & (r < b); cc = np.unique(c[q])
        for g in np.split(cc, np.flatnonzero(np.diff(cc) > 2) + 1):
            w = q & np.isin(c, g)
            if w.sum() >= 14: out.append((r[w], c[w]))
    return out
def objects(n):
    z = np.load(os.path.join(HERE, 'maps', n + '.npz')); om, cm, us, m0, res = z['om'], z['cm'].astype(int), z['us'], float(z['m0']), float(z['res'])
    R = []; F = []; du = us[1] - us[0]
    inside = np.abs(us) < 1.12
    def one(r, c):
        rgb = cm[r, c]; m = m0 + r.min() * res
        warm = np.mean(rgb[:, 0] - rgb[:, 2] > 40); br = rgb[:, 2] - rgb[:, 0]
        base = r <= r.min() + 3; u0, u1 = us[c[base].min()] - du / 2, us[c[base].max()] + du / 2
        lum = rgb.mean(1); n_ = r.max() - r.min() + 1; wide = np.ptp(c) + 1
        # how uneven each row is along the row (spikes and rails: very; a wall or a spikes' foot: hardly)
        S = np.array([np.abs(np.diff(lum[r == k][np.argsort(c[r == k])])).mean() if (r == k).sum() > 4 else 0 for k in range(r.min(), r.max() + 1)])
        foot = np.min(S[1:4]) if n_ > 4 else 99; body = np.mean(S[2:]) if n_ > 3 else S.max()
        if warm > .2: kind = 'flame'; u0, u1 = us[c.min()], us[c.max()]
        elif np.mean(br > 85) > .15: kind = 'ice'; u0, u1 = us[c.min()], us[c.max()]
        else:
            # a see-through fence shows road between its posts right down to the ground
            dark = min((np.mean(lum[r == k] < 128) for k in range(r.min() + 1, min(r.max(), r.min() + 5)) if (r == k).sum() > 3), default=0)
            if (u1 - u0) < .62 and wide < 18 and body > 9: kind = 'saw'; u0, u1 = us[c.min()], us[c.max()]
            elif dark > .2: kind = 'fence'
            else: kind = 'wall' if body < 13 else 'spikes'
        F.append((kind, m, round(float(foot), 1), round(float(body), 1), round(float(np.mean(br > 85)), 2), wide, n_))
        R.append([kind, round(float(m), 1), round(float(u0), 2), round(float(u1), 2)])
    for r, c in comps((om[:, 0] > 127) & inside):
        if len(r) < 14: continue
        for r, c in split(r, c, cm): one(r, c)
    for r, c in comps((om[:, 1] > 110) & inside):
        if len(r) < 5: continue
        rgb = cm[r, c]; R.append(['skate' if np.mean(rgb[:, 2] - rgb[:, 0]) > 25 else 'can', round(m0 + r.min() * res, 1), *(round(float(us[k]), 2) for k in (c.min(), c.max()))])
    # a narrow end of a fence or spike row is not a saw; the two flames of one burner are one thing
    row = [o for o in R if o[0] in ('fence', 'spikes', 'wall')]
    for o in R:
        if o[0] == 'saw':
            nb = [q for q in row if abs(q[1] - o[1]) < 1.6 and (q[3] - q[2] > .4)]
            if nb: o[0] = nb[0][0]
    fl = sorted((o for o in R if o[0] == 'flame'), key=lambda o: o[1]); R = [o for o in R if o[0] != 'flame']; keep = []
    for o in fl:
        q = next((q for q in keep if 0 <= o[1] - q[1] < 9 and abs(o[2] + o[3] - q[2] - q[3]) < 1.3), None)
        if q: q[2], q[3] = min(q[2], o[2]), max(q[3], o[3])
        else: keep.append(o)
    R += keep
    # two marks on one saw's rail within a moment: one saw
    sw_ = sorted((o for o in R if o[0] == 'saw'), key=lambda o: o[1]); R = [o for o in R if o[0] != 'saw']; k2 = []
    for o in sw_:
        if not k2 or o[1] - k2[-1][1] > 4: k2.append(o)
    R += k2
    R = [[o[0], round(float(o[1]), 1), float(o[2]), float(o[3])] for o in R]
    if os.environ.get('DBG'): print([f for f in F if float(os.environ['DBG']) < f[1] < float(os.environ['DBG']) + 330])
    return sorted(R, key=lambda o: o[1])
if __name__ == '__main__':
    D = {n: objects(n) for n in GAMES}; json.dump(D, open(os.path.join(HERE, 'objects.json'), 'w'))
    from collections import Counter
    for n in GAMES: print(n, len(D[n]), Counter(o[0] for o in D[n]))
    print([o for o in D[GAMES[0]] if 1240 < o[1] < 1560])
