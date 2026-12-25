"""What decides how far he gets under the App's rules: batteries taken (+5) against hits (-36) and the drain (1.9 a second).
python realdata/budget.py RESULT.json ...  -> per km: batteries, hits (moments), net battery; share dead by hit / empty; how far"""
import json, sys, numpy as np
for f in sys.argv[1:]:
    J = json.load(open(f)); R = J['runs']; km = sum(max(1, r['app_m'] - 800) for r in R) / 1000; c = sum(r['cans'] for r in R) / km; h = sum(len({(round(x[1]), x[0], x[3]) for x in r.get('hit_list', [])}) for r in R) / km; m = np.array([r['app_m'] for r in R]); q = [r['reason'] for r in R]
    print('%-14s %3d games | batteries %.1f/km  hits %.2f/km  net %+.0f/km (drain 82.6) | dead: hit %2.0f%% empty %2.0f%% | m P10/50/90 %d %d %d' % (f.split('/')[-1][:-5], len(R), c, h, 5 * c - 36 * h - 82.6, 100 * np.mean([x == 'hit' for x in q]), 100 * np.mean([x == 'energy' for x in q]), *np.percentile(m, [10, 50, 90])))
