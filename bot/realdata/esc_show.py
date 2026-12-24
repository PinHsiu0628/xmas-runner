"""python esc_show.py DUMP.pkl K : one hit picture by picture: where he is, his plan, the free stretches in truth and on his map"""
import pickle, sys, glob, numpy as np
from esc_lib import *
L = [d for g in glob.glob(sys.argv[1]) for d in load(g)]; d = L[int(sys.argv[2])]; th = d['h']['now']; print(d['h'], 'game', d['game'], 'dist', d['dist'])
def spans(b): e = np.flatnonzero(np.diff(np.r_[0, b.astype(int), 0])); return ' '.join('%+.2f..%+.2f' % (COL[a], COL[z - 1]) for a, z in zip(e[::2], e[1::2])) or 'none'
for x in d['fr']:
    q = th - x['t']
    if not 0 <= q < float(sys.argv[3] if len(sys.argv) > 3 else .9) or not x['us']: continue
    D = truth(x); k = int(np.clip(round(q / .1) - 1, 0, 19)); s = '-%.2f s u%+.2f (true %+.2f) lat %.3f' % (q, x['u'], tu(d, x['px']), x['lat'])
    if x['plan'] is not None: st, pa = x['plan']; s += ' plan ' + ' '.join('%+.2f' % COL[int(p)] for p in pa[:10]); i = int(np.argmin(np.abs(st + x['lat'] - q))); s += ' | map at the hit, free %s' % (spans(x['H'][i] < .5) if x['H'] is not None else '?')
    print(s, '| truth free', spans(~D[k]))
