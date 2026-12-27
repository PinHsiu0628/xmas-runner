"""The real App's pictures, a virtual Santa: the camera never moves, so what the pictures show does not depend on where he runs.
The eyes read a recording picture by picture; the planner drives a virtual Santa through the App's own delay; what he touches is
judged afterwards with everything's place as it was seen from close by.  The human's own way is judged the same way, as a check.
  replay.py [k=v ...]   (needs runs/scan-*.pkl from scan.py)"""
import sys, os, glob, pickle, math; sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import numpy as np
from brain import Planner, OMEGA
from eyes import Scene
HOLD = 3.9                                             # a shield picked up protects this long
def truth(R):
    W, F, S, P = [], [], [], []
    for r in R:
        for o in r['solid']:
            D = o[2] - r['s']
            if 1.5 < D < 1.5 + .175 * max(23, r['v']):               # about the same number of pictures at every speed
                w = next((w for w in W if abs(np.median(w[2]) - o[2]) < 1.3 and min(np.median(w[1]), o[1]) - max(np.median(w[0]), o[0]) > .3 * min(o[1] - o[0], np.median(w[1]) - np.median(w[0]))), None)
                if w is None: w = [[], [], [], []]; W.append(w)
                for a, b in zip(w, o): a.append(b)
        for u, s, l, _ in r['fires']:
            if s - r['s'] < 25 and l:
                f = next((f for f in F if abs(f[1] - s) < 3 and abs(f[0] - u) < .3), None)
                if f is None: F.append([u, s, [], 0]); f = F[-1]
                f[0], f[1] = u, s; f[2].append(l)
        for u, s, vu in r['saws']:
            if 1 < s - r['s'] < 12: S.append((r['t'], u, s, vu))
        for k, u, s, n in r['picks']:
            if 1 < s - r['s'] < 6 and not any(abs(q[2] - s) < 1.5 and abs(q[1] - u) < .15 for q in P): P.append((k, u, s))
    W = [[float(np.median(a)) for a in w] + [len(w[0])] for w in W if len(w[0]) >= 3]; return W, F, S, P
def running(V): return max(23.0, float(np.percentile(V, 25)))      # his running speed in this recording (it can be upgraded)
def touch(T, way, base=23.0):
    """way: list of (t, s, u). -> [(t, kind, s)]"""
    W, F, S, P = T; out = {}; got = {}; sh = []
    for (t0, s0, a), (t, s, b) in zip(way, way[1:]):
        fast = s - s0 > 1.26 * base * (t - t0)                       # skating, obstacles reach further back (measured in our own games)
        lo, hi = min(a, b) - .09, max(a, b) + .09
        for i, w in enumerate(W):
            if (-.5 if fast else -.8) < s - w[2] < (2.9 if fast else 2.0) and hi > w[0] + .02 and lo < w[1] - .02: out.__setitem__(('wall', i), (round(t, 2), 'solid' if s - w[2] < 1.2 or not fast else 'rear', [round(x, 2) for x in w], round(b, 2))) if ('wall', i) not in out or out['wall', i][1] == 'rear' else None
        for i, (u, sf, L, _) in enumerate(F):
            d = sf - s
            if abs(d) > 6.1: continue
            t1, an = L[len(L) * 3 // 4][:2]; th = an + OMEGA * (t - t1)
            bad = abs(d) < 1.0 and lo < u + .07 and hi > u - .07
            for sg in (-1, 1):
                for q in range(11):
                    r = .8 + q * .43
                    if abs(d + sg * r * math.sin(th)) < .9: x = u + sg * r * math.cos(th) / 5.1; bad |= lo - .04 - .012 * r < x < hi + .04 + .012 * r
            if bad: out.setdefault(('fire', i), (round(t, 2), 'fire', [round(u, 2), round(sf, 1)], round(b, 2)))
        for ts, u, ss, vu in S:
            if abs(ts - t) < .6 and -.6 < s - ss < 1.4 and lo < u + vu * (t - ts) + .13 and hi > u + vu * (t - ts) - .13: out.setdefault(('saw', round(ss / 4)), (round(t, 2), 'saw', [round(u, 2), round(ss, 1)], round(b, 2)))
        for i, (k, u, sp) in enumerate(P):
            if -.6 < s - sp < 1.5 and lo - .27 < u < hi + .27:
                if k == 1 and i not in got: sh.append(t)
                got[i] = k
    return [x for x in out.values() if not any(-.05 < x[0] - a < HOLD for a in sh)], [sum(1 for k in got.values() if k == q) for q in range(4)]
def drive(R, opt, delay=.085):
    base = running([r['v'] for r in R]); pl = Planner(**opt); u = R[0]['u']; cm = [(-9, u)]; way = []; path = None; until = -9.0
    for i, r in enumerate(R):
        t = r['t']; at = lambda x: next((c for a, c in reversed(cm) if a <= x), cm[0][1]); u = at(t - delay); z = Scene(); z.t, z.s, z.v, z.u, z.energy, z.shield, z.q = t, r['s'], r['v'], u, r['e'], False, r['q']; z.shield_left = until - t if until - t < HOLD - .7 else 0.0
        if any(k == 1 and abs(q - u) < .33 and -.6 < r['s'] - s < 1 for k, q, s, n in r['picks']) and until - t < HOLD - .4: until = t + HOLD
        z.solid, z.saws, z.rails, z.picks = r['solid'], r['saws'], r['rails'], r['picks']; z.fires = [(a, b, [c] if c else [], d) for a, b, c, d in r['fires']]; z.base = base; z.fastv = 1.5 * base; z.rush = r['v'] > 1.26 * base; z.moving = True; z.skates, z.fast_in, z.fast_left = r.get('skates', 0), r.get('fast_in'), r.get('fast_left')
        t0 = t + delay; path = pl(z, cm[-1][1], t0); tn = R[i + 1]['t'] if i + 1 < len(R) else t + .033; x = t + .012        # thinking takes about 12 ms
        x0 = x
        while x < tn + .012: cm.append((x, float(np.interp(x + delay - t0, np.arange(len(path)) * pl.par.dt, path)))); x += 1 / 120
        cm = cm[-80:]; sn = R[i + 1]['s'] if i + 1 < len(R) else r['s']
        for q in range(4): x = t + (tn - t) * q / 4; way.append((x, r['s'] + (sn - r['s']) * q / 4, at(x - delay)))
    return way
if __name__ == '__main__':
    opt = {k: float(v) for k, v in (x.split('=') for x in sys.argv[1:] if '=' in x)}; os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); tot = [0, 0, 0, 0, 0]
    for f in sorted(glob.glob('runs/held-*.pkl' if '--held' in sys.argv else 'runs/scan-*.pkl')):
        R = [r for r in pickle.load(open(f, 'rb')) if 15 < r['v'] < 50]
        if len(R) < 60: continue
        T = truth(R); base = running([r['v'] for r in R]); h = [(r['t'], r['s'], r['u']) for r in R]; H, hp = touch(T, h, base); w = drive(R, opt); A, ap = touch(T, w, base); km = (R[-1]['s'] - R[0]['s']) / 1000; tot[0] += km; tot[1] += len(H); tot[2] += len(A); tot[3] += sum(x[1] == 'rear' for x in H); tot[4] += sum(x[1] == 'rear' for x in A)
        print(f"{f[10:-4]} {km:.2f} km solids {len(T[0])} fires {len(T[1])} | recorded way: {len(H)} touches, pickups {hp} | planner: {len(A)} touches, pickups {ap}, moved {sum(abs(b[2] - a[2]) for a, b in zip(w, w[1:])) / km:.0f} vs {sum(abs(b[2] - a[2]) for a, b in zip(h, h[1:])) / km:.0f} per km")
        for x in A: print('     planner', x)
        if '-v' in sys.argv or 1:
            for x in H: print('     recorded', x)
    print('km %.2f recorded %d planner %d; of these behind an obstacle while skating (one in four is a hit): %d, %d' % tuple(tot))
