"""When does the danger map say an obstacle touches him, on the App's pictures?  python hzcurve.py GAME... --set XR_X=1 ...
Mean danger in the obstacle's own columns (middle part), by the moment planned for less the moment its row reached him (game's own map)."""
import argparse, os, sys, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE); sys.path[:0] = [BOT, HERE]
import apptest, deaths
ap = argparse.ArgumentParser(); ap.add_argument('games', nargs='+'); ap.add_argument('--set', action='append', default=[]); a = ap.parse_args(); env = dict(kv.split('=', 1) for kv in a.set); env.setdefault('XR_IMIT', '0')
B = np.arange(-.30, .31, .04); A = {z: [[] for _ in B] for z in ('near .05-.3', 'far .3-.6')}
for n in a.games:
    d = apptest.collect_cached(os.path.join(BOT, 'recordings', n), os.path.join(BOT, 'brain.py'), env); V = deaths.pts(n); O = deaths.objs(n); at, H = deaths.meters(n)
    ok = np.isfinite(H['m']); t, m = H['t'][ok], np.maximum.accumulate(H['m'][ok]); k = np.r_[True, np.diff(m) > 0]; TH = [float(np.interp(o[1] + deaths.OFF, m[k], t[k], left=np.nan, right=np.nan)) for o in O]; U = d['U0'] + d['DU'] * np.arange(d['NC'])
    rows = [o[1] for o in O if o[0] in ('wall', 'spikes', 'fence', 'ice')]
    for r in d['rows']:
        if r.get('hz') is None or r.get('pst') is None: continue
        vt = V[min(r['v'], len(V) - 1)]; hz = np.asarray(r['hz'], float); st = np.array(r['pst']); q = min(len(st), hz.shape[0]); hz, st = hz[:q], st[:q]; mm = np.interp(vt, t, m)
        if mm < 890: continue
        for o, th in zip(O, TH):
            if o[0] not in ('wall', 'spikes', 'fence', 'ice') or not np.isfinite(th) or any(3 < abs(x - o[1]) < 9 for x in rows): continue      # alone, so that no other row blurs it
            s = th - vt - r['lat']; c = (U > o[2] + .05) & (U < o[3] - .05) & (np.abs(U) < .88)
            if not c.any(): continue
            z = 'near .05-.3' if .05 <= s < .3 else 'far .3-.6' if .3 <= s < .6 else None
            if z is None: continue
            for i, b in enumerate(B):
                kk = np.flatnonzero(np.abs(st - (s + b)) <= .0251)
                if len(kk) and s + b > .02: A[z][i].append(hz[kk[0]][c].mean())
for z, L in A.items(): print(z, ' '.join('%+.2f:%2.0f' % (b, 100 * np.mean(x)) if x else '%+.2f: -' % b for b, x in zip(B, L)), 'n', max(map(len, L)))
