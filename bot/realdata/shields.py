"""Shields on the measured App maps, put into course.json (they were read as batteries at first).
A shield is a gold pickup: on the top-down map R-B > 50 and G-B > 25 on most of its patch; seen in the pictures of
154509 at 1166, 2915, 5022, 6771 m, each just before a double wall that has no other sensible way through (the
human without the shield was hit there both times).   python realdata/shields.py   (safe to run again)"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from objects import comps
p = os.path.join(HERE, 'course.json'); D = json.load(open(p)); M = {}
def shields(n):
    z = np.load(os.path.join(HERE, 'maps', n + '.npz')); om, cm, us, m0, res = z['om'], z['cm'].astype(int), z['us'], float(z['m0']), float(z['res']); out = []
    for r, c in comps((om[:, 1] > 110) & (np.abs(us) < 1.12)):
        x = cm[r, c]
        if len(r) >= 25 and ((x[:, 0] - x[:, 2] > 50) & (x[:, 1] - x[:, 2] > 25)).mean() >= .45: out.append((m0 + r.min() * res, float(us[c].min()), float(us[c].max())))
    return out
n = 0
for q in D['pieces']:
    g, a = q['from'].split('@'); a = float(a)
    if g not in M: M[g] = shields(g); print(g, len(M[g]), 'shields')
    q['objects'] = [o for o in q['objects'] if o[0] != 'shield']
    for m, u0, u1 in M[g]:
        if a <= m < a + q['len']:
            q['objects'] = [o for o in q['objects'] if not (o[0] == 'can' and abs(o[1] - (m - a)) < 3 and o[2] < u1 and o[3] > u0)] + [['shield', round(m - a, 1), round(u0, 2), round(u1, 2)]]; n += 1
json.dump(D, open(p, 'w')); print(n, 'put into', len(D['pieces']), 'pieces')
