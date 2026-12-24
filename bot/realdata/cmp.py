"""Paired comparison of acceptance runs on the games they share.  python cmp.py DIR BASE OTHER ..."""
import json, os, sys
import numpy as np
K = 26 / 23; RUNUP = 230
def load(p): return {r['game']: r for r in json.load(open(p))['runs'] if r.get('game')}
def main():
    d, names = sys.argv[1], sys.argv[2:]; R = {n: load(os.path.join(d, n + '.json')) for n in names}; b = names[0]; rng = np.random.default_rng(0)
    for n in names:
        g = sorted(set(R[b]) & set(R[n])); H = np.array([[R[b][i]['hits'], R[n][i]['hits']] for i in g], float); D = np.array([[max(1, (R[q][i]['dist'] - RUNUP) / K / 1000) for q in (b, n)] for i in g])
        rate = H.sum(0) / D.sum(0); bs = [(lambda k: (H[k, 1].sum() / D[k, 1].sum()) / max(1e-9, H[k, 0].sum() / D[k, 0].sum()))(rng.integers(0, len(g), len(g))) for _ in range(2000)]
        kinds = {}
        for i in g:
            for x in R[n][i].get('hit_list', []): kinds[x[0]] = kinds.get(x[0], 0) + 1
        print(f'{n:14s} games {len(g)} km {D[:, 1].sum():.1f} hits {int(H[:, 1].sum())} = {rate[1]:.2f}/km  vs {b}: x{rate[1] / max(rate[0], 1e-9):.2f} (95% {np.percentile(bs, 2.5):.2f}-{np.percentile(bs, 97.5):.2f})  distance p10/50/90 m', np.percentile(D[:, 1] * 1000, [10, 50, 90]).round().astype(int).tolist(), kinds)
main()
