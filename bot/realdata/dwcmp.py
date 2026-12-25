"""Hits on the double-wall roads, game by game: python dwcmp.py BASE.json[+more] OTHER.json[+more] ...   paired bootstrap of the hits; where: first row (cut too early) or second (turned too late)"""
import json, sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from doublewall import pairs
H = os.path.dirname(os.path.abspath(__file__)); D = lambda s: {r['game']: r for f in s.split('+') for r in json.load(open(f))['runs']}; A = [(os.path.basename(s.split('+')[0])[:-5], D(s)) for s in sys.argv[1:]]
for nm, R in A:
    n = hit = ea = la = 0
    for g, r in R.items():
        P = [o for p in json.load(open(f'{H}/manifests/dw56/{g}.json'))['pieces'] for o in p['objs']]
        for d, gp, w in pairs(P):
            if not (gp <= 6.3 and 1 < w < 2.2 and d < r['dist'] - 5): continue
            hs = [h for h in r.get('hit_list', []) if -2 < h[1] - d < gp + 2.5]; n += 1; hit += bool(hs)
            if hs: long_ = 2 * hs[0][4] > 7 or abs(hs[0][3]) < 1.2; ea += long_; la += not long_       # which row by its width: the list's distance is up to a picture old
    G = sorted(set(R) & set(A[0][1])); x = np.array([R[g]['hits'] for g in G]); y = np.array([A[0][1][g]['hits'] for g in G]); i = np.random.default_rng(0).integers(0, len(G), (10000, len(G))); q = np.percentile(x[i].sum(1) / np.maximum(1, y[i].sum(1)), [2.5, 97.5])
    print('%-12s games %2d hits %3d | on the same %d games x%.2f (%.2f-%.2f) of the first | tight pairs met %d hit %d = %.0f%% (too early %d, too late %d)' % (nm, len(R), sum(r['hits'] for r in R.values()), len(G), x.sum() / y.sum(), *q, n, hit, 100 * hit / n, ea, la))
