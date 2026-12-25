"""Hits right after a shield he passed without taking: python shmiss.py MANIFEST DUMP.*.pkl ..."""
import json, sys, glob
from esc_lib import *
U = 5.95; ed = lambda o: (round(o.get('a', o.get('x', 0) - o.get('w', 0) / 2) / U, 2), round(o.get('b', o.get('x', 0) + o.get('w', 0) / 2) / U, 2))
for pat in sys.argv[2:]:
    for g in sorted(glob.glob(pat)):
        for d in load(g):
            sh = d['h'].get('sh')
            if not sh or sh[1] or not .3 < sh[0] < 3.6: continue
            D = d['dist']; O = [o for p in json.load(open(f'realdata/manifests/{sys.argv[1]}/{d["game"]}.json'))['pieces'] for o in p['objs']]
            print(g.split('esc_')[1][:8], 'game', d['game'], 'at', round(D), d['h']['kind'], 'missed by %.2f u, %.1f s before' % (sh[2] / U, sh[0]), '| shields (m, u)', [(round((o['d'] - D) / 1.13, 1), round(o['x'] / U, 2)) for o in O if o['k'] == 'shield' and D - 110 < o['d'] < D + 3], '| rows', [(round((o['d'] - D) / 1.13), o['k'][:2]) + ed(o) for o in O if abs(o['d'] - D) < 8 and o['k'] not in ('can', 'skate', 'shield')], 'he %.2f' % (d['h']['px'] / U))
