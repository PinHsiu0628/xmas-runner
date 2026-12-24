"""How many batteries could be had?  python cans.py MANIFEST RUN.json   A player who sees everything, never touches an obstacle (saws and
burners left out), moves at most V u/s: the most batteries on each course as far as the AI got, against what it took."""
import json, os, sys
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); UX, K = 5.78, 26 / 23; NX = 81; X = np.linspace(-5.4, 5.4, NX); DX = X[1] - X[0]; ST = 0.5
HD = {'wall': .55, 'spikes': .6, 'fence': .45, 'ice': .7}
def best(m, lo, hi, V, mg=0.0):
    n = int((hi - lo) / ST) + 1; blk = np.zeros((n, NX), bool); val = np.zeros((n, NX)); tot = 0; sh = 904.35 + 89 * K
    for p in m['pieces']:
        for o in p['objs']:
            d = o['d']
            if not lo < d < hi: continue
            if o['k'] in HD and d > sh:
                a, b = (o['x'] - o['w'] / 2, o['x'] + o['w'] / 2) if 'w' in o else (o['a'], o['b'])
                q0, q1 = int((d - HD[o['k']] - .3 - lo) / ST), int((d + HD[o['k']] + .3 - lo) / ST) + 1
                blk[max(0, q0):q1 + 1] |= (X > a - .5 - mg) & (X < b + .5 + mg)
            elif o['k'] == 'can': tot += 1; val[int((d - lo) / ST)] += np.abs(X - o['x']) < 1.2
    J = np.zeros(NX); mv = V * UX * ST / 26 / DX; acc = 0
    for q in range(n - 1, -1, -1):
        acc += mv; w = int(acc); acc -= w; P = np.pad(J, w, constant_values=-1e9)
        J = np.max([P[i:i + NX] for i in range(2 * w + 1)], 0) + val[q] - 50.0 * blk[q] * (ST / 1.7)
    v = J[NX // 2]; return tot, v
if __name__ == '__main__':
    J = json.load(open(sys.argv[2])); T = np.zeros(5); km = 0
    for r in J['runs']:
        m = json.load(open(f'{H}/manifests/{sys.argv[1]}/{r["game"]}.json')); lo, hi = 904.0, r['dist']
        t, v7 = best(m, lo, hi, 7); _, v35 = best(m, lo, hi, 3.5); _, vm = best(m, lo, hi, 3.5, .35)
        T += (t, max(0, v7), max(0, v35), max(0, vm), r['cans']); km += (hi - lo) / K / 1e3
        if len(J['runs']) <= 10: print(r['game'], 'm %d' % r['app_m'], 'on road', t, 'possible at 7 u/s %.0f, 3.5 u/s %.0f, with 0.06 u to spare %.0f' % (v7, v35, vm), 'took', r['cans'])
    print(J['summary']['name'], 'per km: on road %.1f, possible 7 u/s %.1f, 3.5 u/s %.1f, 3.5 with room %.1f, taken %.1f; needed without hits %.1f' % (*(T / km), 1.9 / 23 * 1000 / 5))
