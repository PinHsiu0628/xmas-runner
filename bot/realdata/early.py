"""Hits in the App's first metres: python early.py RESULT.json... -> share of games hit by 939 m and dead (3 hits / battery) by 1,057 m.
The App (6 games that he steered): first hit at 901-939 m in 6 of 6, second by 995 m in 6 of 6."""
import json, sys, numpy as np
for f in sys.argv[1:]:
    J = json.load(open(f)); R = J['runs']; off = J['summary'].get('hudoff', 0)      # older runs: hudoff 0, the road map's metres
    H = [[round(x[1] * 23 / 26 + off) for x in r.get('hit_list', [])] for r in R]; n = len(R)
    a = [any(m <= 939 for m in h) for h in H]; b = [sum(m <= 995 for m in h) >= 2 for h in H]; d = [r['app_m'] < 1057 for r in R]; t = [r['drove'][0] for r in R if r.get('drove')]
    print('%-28s games %d | hit by 939 m: %2.0f%% | twice by 995 m: %2.0f%% | dead by 1,057 m: %2.0f%% | hits by 1,057 m per game %.2f |' % (f.split('/')[-1][:-5], n, 100 * np.mean(a), 100 * np.mean(b), 100 * np.mean(d), np.mean([sum(m <= 1057 for m in h) for h in H])), 'took over at %d-%d m' % (min(t), max(t)) if t else '')
