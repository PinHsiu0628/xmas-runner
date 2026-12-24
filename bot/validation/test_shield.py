"""What the planner may believe about a shield. python validation/test_shield.py   (no game, no network)
A wall across the whole road 0.35 s behind a shield. Only while the shield can still be had may the way lead through that wall."""
import os, sys
os.environ.update(XR_SHIELD='400', XR_SHIELD_EARLY='0.1', XR_SHIELD_V='3.5', XR_HZ2_VLAT='7', XR_SHIELD_SURE=os.environ.get('SURE', '1'))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, brain as B
st = np.concatenate([np.arange(0, .8 + 1e-9, .05), np.arange(.9, 2.01, .1)]); n = len(st); LAT = .13; T = 100.0
col = lambda u: int(np.argmin(np.abs(B.COL_U - u)))
def way(eta, u_shield, u_he, seen=8, drift=0.0, wall_after=.35, last=T):
    b = object.__new__(B.Brain); b.lat = LAT; b.shields = [[T + eta, u_shield - .12, u_shield + .12, seen, last, 1.0, T - .8, T + eta, drift]]
    H = np.zeros((n, B.NC), np.float32); w0 = eta + wall_after - LAT; H[(st >= w0) & (st < w0 + .1)] = 1; km = np.maximum(1, np.round(7 * np.diff(st) / B.DU)).astype(int)
    c = 1000.0 * H; return b._shield_way(T, st, H, c, c, np.zeros_like(c), c, .12, km, None, col(u_he))
CASES = [('seen well, reachable: go for it', way(.9, .5, 0), True), ('straight ahead, about to touch', way(.10, .1, .1), True),
 ('beside him, moves already sent decide: too late', way(.10, .6, 0), False), ('brushed past (0.35 u off as it passes)', way(.02, .45, .1), False),
 ('passed 0.05 s ago, not known to be taken, he is elsewhere', way(-.05, .6, 0), False), ('seen twice only (could be anything)', way(.9, .5, 0, seen=2), False),
 ('gold sign that stays put on the screen', way(.9, .5, 0, drift=1.0), False), ('too far off for the time left', way(.3, .8, -.8), False)]
bad = 0
for name, r, want in CASES: ok = (r is not None) == want; bad += not ok; print('ok  ' if ok else 'FAIL', name, '->', 'counts on it' if r else 'walls count')
# the entry is gone soon after it passed, taken or not: nothing is ever remembered as "I have a shield"
b = object.__new__(B.Brain); b.shields = [[T - .11, 0, .2, 9, T - .12, 1, T - 1, T - .11, 0]]; b.rate_ok = 0; b.rate = 0; b._shield_find(T, None); ok = not b.shields; bad += not ok
print('ok  ' if ok else 'FAIL', 'forgotten 0.1 s after it passed'); sys.exit(bool(bad))
