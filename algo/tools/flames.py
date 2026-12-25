"""How far and how wide do the jets really burn?  Every pass of a burner in the recordings, against the moments the battery lost 36.
For each picture near a burner: `along` = metres along the jet from the can, `side` = metres beside it (feet, Santa as a point)."""
import sys, os, glob, pickle, math; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import numpy as np
from brain import OMEGA
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def drops(R):
    out = []; last = -9
    for i, r in enumerate(R):
        if r['e'] is None or r['t'] - last < .8: continue
        b = [q['e'] for q in R[i:i + 25] if q['t'] - r['t'] < .5 and q['e'] is not None]
        if len(b) > 5 and r['e'] - min(b) > min(24, .8 * r['e']) and r['e'] > 8:
            j = next(k for k in range(i, len(R)) if R[k]['e'] is not None and r['e'] - R[k]['e'] > 5); last = R[j]['t']; out.append((R[j]['t'], r['e'], min(b)))
    return out
def passes(R):
    F = {}
    for r in R:
        for u, s, l, _ in r['fires']:
            k = next((k for k in F if abs(k - s) < 3 and abs(F[k][-1][1] - u) < .3), None)
            if k is None: k = s; F[k] = []
            F[k].append((r['t'], u, s, l, r))
    return F
def rel(u, sf, an, s, us):
    y, x = sf - s, (us - u) * 5.1; al = x * math.cos(an) - y * math.sin(an); sd = x * math.sin(an) + y * math.cos(an); return al, sd        # his place seen from the can, turned into the jet's own direction
if __name__ == '__main__':
    H = []; N = []
    for f in sorted(glob.glob(ROOT + '/runs/scan-*.pkl')) + sorted(glob.glob(ROOT + '/runs/held-*.pkl')):
        R = [r for r in pickle.load(open(f, 'rb')) if 15 < r['v'] < 40 ]; U = np.array([r['u'] for r in R]); Q = [r['mass'] > 4 and i > 2 and np.abs(U[i - 2:i + 3] - U[i]).max() < .25 for i, r in enumerate(R)]; dr = [d for d in drops(R)]; by = {round(d[0], 3): [] for d in dr}; F = passes(R); T = np.array([r['t'] for r in R]); sh = np.array([r['sh'] for r in R])
        for k, L in F.items():
            L2 = [q for q in L if q[3]]
            if not L2: continue
            t1, an, _ = L2[len(L2) * 3 // 4][3]; u, s = np.median([q[1] for q in L]), L[-1][2]
            for r, ok in zip(R, Q):
                if abs(s - r['s']) > 9 or not ok: continue
                al, sd = rel(u, s, an + OMEGA * (r['t'] - t1), r['s'], r['u']); g = [d for d in dr if -.28 < r['t'] - d[0] < .06]
                if g: by[round(g[0][0], 3)].append((abs(al), abs(sd), s - r['s'], r['t'] - g[0][0], u))
                elif not ((sh) & (T > r['t'] - .1) & (T < r['t'] + .35)).any() and not any(0 <= r['t'] - d[0] < .8 for d in dr) and r['s'] > 0: N.append((abs(al), abs(sd), f[-26:-4], r['t'], s - r['s'], k))
        for t, L in by.items():
            b = min(L, key=lambda q: q[1] + max(0, q[0] - 7)) if L else None; print(os.path.basename(f)[:-4], 't %.2f' % t, 'closest: along %.1f side %.2f  can %.1f m ahead, %.2f s before' % (b[0], b[1], b[2], b[3]) if b else 'no burner near')
            if b: H.append(b)
    NN = N; N = np.array([(a, b) for a, b, *_ in N]); print('pictures without a hit, by along (rows, m) and side (columns 0-.3-.6-.9-1.2-1.5 m)')
    for a in range(0, 9): m = N[(N[:, 0] >= a) & (N[:, 0] < a + 1)]; print(a, np.histogram(m[:, 1], [0, .3, .6, .9, 1.2, 1.5])[0])
    if '-v' in sys.argv:
        G = {}
        # one line for each clean pass that the model would call a hit
        for a, b, f, t, d, k in NN:
            if .5 < a < 6.5 and b < .5: G.setdefault((f, k), []).append((round(t, 2), round(a, 1), round(b, 2), round(d, 1)))
        for k, L in G.items(): print(k[0], '%.0f' % k[1], len(L), L[::max(1, len(L) // 5)])
