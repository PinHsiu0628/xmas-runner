"""Why one touch in the replay: what the eyes said in the second before.  look1.py SCAN TIME"""
import sys, os; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from replay import *
def tell(f, tt, R=None, T=None, way=None, step=4, span=1.1):
    R = R or [r for r in pickle.load(open(f, 'rb')) if 15 < r['v'] < 40]; T = T or truth(R); way = way or drive(R, {}); s0 = next(b for a, b, c in way if a >= tt)
    print('=====', f[10:-4], tt, 's0 %.1f' % s0, 'truth', [[round(float(x), 2) - (round(s0, 2) if 1 < i < 4 else 0) for i, x in enumerate(w)] for w in T[0] if abs(w[2] - s0) < 12], 'fires', [(round(float(a), 2), round(float(b - s0), 1)) for a, b, *_ in T[1] if abs(b - s0) < 12])
    for r in [r for r in R if tt - span < r['t'] < tt + .1][::step]:
        u = next(c for a, b, c in way if a >= r['t']); print('  %+.2f s %+.1f v %.1f q %.2f u %.2f |' % (r['t'] - tt, r['s'] - s0, r['v'], r['q'], u), ' '.join('%.2f..%.2f@%+.1f' % (o[0], o[1], o[2] - s0) for o in r['solid'] if abs(o[2] - s0) < 12), '| saw', [(round(float(a), 2), round(float(b - s0), 1)) for a, b, c in r['saws'] if abs(b - s0) < 12], 'fire', [(round(float(a), 2), round(float(b - s0), 1), round(math.degrees(c[1] + OMEGA * (tt - c[0])) % 180) if c else None) for a, b, c, d in r['fires'] if abs(b - s0) < 12], 'pick', [(k, round(float(a), 2), round(float(b - s0), 1)) for k, a, b, n in r['picks'] if abs(b - s0) < 12])
if __name__ == '__main__':
    f = f'runs/{sys.argv[1]}.pkl' if sys.argv[1].startswith('held') else f'runs/scan-{sys.argv[1]}.pkl'; R = [r for r in pickle.load(open(f, 'rb')) if 15 < r['v'] < 40]; T = truth(R); w = drive(R, {})
    for x in sys.argv[2:]: tell(f, float(x), R, T, w)
