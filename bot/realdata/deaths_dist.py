"""Where games end, by the App's metres: python deaths_dist.py RUN.json ..."""
import json, sys
import numpy as np
Z = ((800, 900), (900, 950), (950, 1050), (1050, 1500), (1500, 3000), (3000, 99999)); K = 26 / 23
for p in sys.argv[1:]:
    J = json.load(open(p)); R = J['runs']; m = np.array([r['app_m'] for r in R]); op = 'open=1' in J['summary']['query']; at = lambda x: x / K if op else (x - 230) / K + 890
    H = [at(h[1]) for r in R for h in r.get('hit_list', [])]; end = [r['reason'] != 'cap' for r in R]
    print(f"{J['summary']['name']}: games {len(R)}  P10/50/90 {np.percentile(m, [10, 50, 90]).round().astype(int).tolist()}  worst {m.min():.0f}  dead by 1057 m: {np.mean(m <= 1057):.0%}  ends {dict((k, sum(r['reason'] == k for r in R)) for k in {r['reason'] for r in R})}")
    for a, b in Z:
        km = np.clip(np.minimum(m, b) - a, 0, None).sum() / 1e3; n = sum(a <= h < b for h in H); al = (m > a).sum(); d = sum(a <= x < b and e for x, e in zip(m, end))
        if al: print(f"   {a}-{b if b < 9e4 else ''} m: alive {al}, hits {n} = {n / max(km, .001):.1f}/km, died {d} = {d / al:.0%}")
