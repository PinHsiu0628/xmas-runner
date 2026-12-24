"""How right is the danger map on the real App's pictures? Truth: when each object of the game's own top-down
map (realdata/maps) reached Santa, by the metres on the screen. The map comes from the same picture network, so
what that network never sees is missing from both: this grades the timing and place, not the seeing.
  python apphz.py GAME ... [--set XR_X=1]"""
import argparse, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE); sys.path[:0] = [BOT, HERE]
import apptest, deaths
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('games', nargs='+'); ap.add_argument('--set', action='append', default=[]); a = ap.parse_args()
    env = dict(kv.split('=', 1) for kv in a.set); env.setdefault('XR_IMIT', '0'); S = {}
    for n in a.games:
        d = apptest.collect_cached(os.path.join(BOT, 'recordings', n), os.path.join(BOT, 'brain.py'), env); V = deaths.pts(n); O = deaths.objs(n); at, H = deaths.meters(n)
        ok = np.isfinite(H['m']); t, m = H['t'][ok], np.maximum.accumulate(H['m'][ok]); k = np.r_[True, np.diff(m) > 0]; TH = [float(np.interp(o[1] + deaths.OFF, m[k], t[k], left=np.nan, right=np.nan)) for o in O]
        U = d['U0'] + d['DU'] * np.arange(d['NC']); ins = np.abs(U) < .88; nf = 0
        for r in d['rows']:
            if r.get('hz') is None or r.get('pst') is None: continue
            vt = V[min(r['v'], len(V) - 1)]; hz = np.asarray(r['hz'], float); st = np.array(r['pst']); q = min(len(st), hz.shape[0]); hz, st = hz[:q], st[:q]; T = np.zeros_like(hz, bool); N = np.zeros_like(hz, bool); mm, _ = at(vt)
            if not np.isfinite(mm) or mm < 890: continue
            nf += 1
            for o, th in zip(O, TH):
                s = th - vt - r['lat']
                if not -.3 < s < 2.3: continue
                c = (U > o[2] - deaths.BODY) & (U < o[3] + deaths.BODY); cw = (U > o[2] - deaths.BODY - .12) & (U < o[3] + deaths.BODY + .12)
                T |= (np.abs(st - s) <= .06)[:, None] & c[None]; N |= (np.abs(st - s) <= .2)[:, None] & cw[None]
            for lo, hi in ((.05, .3), (.3, .6), (.6, 1.0)):
                rr = (st >= lo) & (st < hi); x = S.setdefault((n, lo), [0, 0, 0, 0]); tt = T[rr][:, ins]; h = hz[rr][:, ins]; fr = ~N[rr][:, ins]
                x[0] += tt.sum(); x[1] += (h[tt] >= .5).sum(); x[2] += fr.sum(); x[3] += (h[fr] >= .5).sum()
        print(n, 'pictures', nf, ' | '.join('%.2f+ s: found %.0f%%, false alarm %.1f%%' % (lo, 100 * x[1] / max(1, x[0]), 100 * x[3] / max(1, x[2])) for (g, lo), x in S.items() if g == n), flush=True)
main()
