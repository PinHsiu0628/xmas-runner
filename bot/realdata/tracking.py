"""Was Santa where the AI thought he was? For every App game: the place it read while playing (recorded in
ai.jsonl) and the place today's version reads from the same pictures, against realdata/santa (picture network,
whole-body middle, checked by eye at the hits). Error in road half widths.  python tracking.py -> table"""
import gzip, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE); sys.path[:0] = [BOT, HERE]
import apptest, deaths
HITS = {'20261222-021237': (23.43, 26.72), '20261222-021323': (22.94, 24.24, 24.92), '20261222-050824': (14.75, 17.06), '20261222-223801': (18.73, 20.84), '20261222-223833': (33.03, 33.95, 35.94),
        '20261222-224349': (16.96, 18.74, 21.14), '20261223-003605': (18.65, 19.49), '20261223-012326': (16.45, 17.28)}
def lerp(e, y):
    (x0, y0), (x1, y1) = e; return x0 + (x1 - x0) * (y - y0) / (y1 - y0)
for g, hs in (HITS.items() if __name__ == "__main__" else ()):
    if not os.path.exists(os.path.join(HERE, 'santa', g + '.npz')): continue
    d = os.path.join(BOT, 'recordings', g); L = [json.loads(l) for l in gzip.open(d + '/ai.jsonl.gz', 'rt')]; Z = np.load(os.path.join(HERE, 'santa', g + '.npz')); W = 435.0; t0 = L[0]['t']
    new = {r['v']: r for r in apptest.collect_cached(d, os.path.join(BOT, 'brain.py'), {'XR_IMIT': '0'})['rows'] if 'u' in r}
    R = []; VT = deaths.pts(g)          # the video's own clock, the one the hits are given in
    for l in L:
        if not l.get('santa') or not l.get('edges') or l['v'] >= min(len(Z['x']), len(VT)) or l.get('state') != 'play': continue
        y = l['santa'][3]; a, b = lerp(l['edges'][0], y), lerp(l['edges'][1], y); c, h = (a + b) / 2, (b - a) / 2; x = Z['x'][l['v']] * W
        n = new.get(l['v']); R.append((VT[l['v']], ((l['santa'][0] + l['santa'][2]) / 2 - c) / h, (x - c) / h, n['u'] if n else np.nan))
    R = np.array(R); ok = np.isfinite(R[:, 2]); E = np.abs(R[:, 1] - R[:, 2]); N = np.abs(R[:, 3] - R[:, 2]); on = ok & (R[:, 0] > hs[0] - 5)
    print(g, 'last part: then median %.2f, share off by >.3: %.0f%% | today median %.2f, >.3: %.0f%%' % (np.median(E[on]), 100 * np.mean(E[on] > .3), np.nanmedian(N[on]), 100 * np.nanmean(N[on] > .3)))
    for q in hs:
        k = ok & (R[:, 0] > q - .6) & (R[:, 0] < q - .05)
        if k.sum(): print('   hit %.2f: off then %s | today %s' % (q, ' '.join('%+.2f' % v for v in (R[k, 1] - R[k, 2])[::2]), ' '.join('%+.2f' % v for v in (R[k, 3] - R[k, 2])[::2])))
