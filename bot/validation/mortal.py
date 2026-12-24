"""Mortal acceptance, paired by game (= course). Distance = (bench units - run-up) / K, as in realdata/accept.py;
+890 m (opening dash, not simulated) gives the reading the App would show.  python mortal.py OFF NEW"""
import json, os, sys, collections
import numpy as np
K = 26 / 23; RUNUP = 230; DASH = 890
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'runs', 'pc')
A, B = ({r['game']: r for r in json.load(open(f'{P}/{n}.json'))['runs']} for n in sys.argv[1:3])
g = sorted(set(A) & set(B)); rng = np.random.default_rng(0)
def rep(n, R):
    after = np.array([(R[i]['dist'] - RUNUP) / K for i in g]); d = after + DASH; km = after.sum() / 1e3
    dead = sum(R[i]['reason'] != 'cap' for i in g)
    print(n, 'games', len(g), 'ends', dict(collections.Counter(R[i]['reason'] for i in g)))
    print('  after the dash:  worst %d P10 %d P50 %d P90 %d best %d' % (after.min(), *np.percentile(after, [10, 50, 90]), after.max()))
    print('  +890 m:          worst %d P10 %d P50 %d P90 %d best %d' % (d.min(), *np.percentile(d, [10, 50, 90]), d.max()))
    for t, v in (('after the dash', after), ('+890 m', d)): print('  reach,', t, {k: '%d/%d' % ((v >= k).sum(), len(g)) for k in (1000, 2000, 3000, 5000, 10000)})
    print('  %.1f km, %d ended before the cap = %.3f per km' % (km, dead, dead / km))
    return d
a, b = rep(sys.argv[1], A), rep(sys.argv[2], B)
print('same course: new further %d, equal %d, shorter %d' % ((b > a + 5).sum(), (abs(b - a) <= 5).sum(), (b < a - 5).sum()))
m = [np.median(b[k]) - np.median(a[k]) for k in rng.integers(0, len(g), (5000, len(g)))]
print('difference of the medians %d m, 95%% %d to %d (paired bootstrap; games at the cap count as the cap)' % (np.median(b) - np.median(a), *np.percentile(m, [2.5, 97.5])))
