"""Where the AI itself put the horizon while it really played the App (road edges in ai.jsonl, nothing recomputed). The right place is
the median of all games' settled part. python horizon_app.py -> per game: horizon each half second, and how long it was wrong."""
import gzip, json, os, numpy as np
BOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from tracking import HITS
def main():
    G = {}
    for g in HITS:
        L = [json.loads(l) for l in gzip.open(f'{BOT}/recordings/{g}/ai.jsonl.gz', 'rt') if l.strip()]; t0 = L[0]['t']; R = []
        for x in L:
            e = x.get('edges')
            if not e or x.get('state') != 'play' or not x.get('santa'): continue
            (a, ya), (b, yb) = e[0]; (c, _), (d, _) = e[1]; w0, w1 = c - a, d - b                       # road width at the top and the bottom of the picture
            yh = ya - w0 * (yb - ya) / (w1 - w0) if abs(w1 - w0) > 1e-6 else -9e9; y = x['santa'][3]; f = (y - ya) / (yb - ya)
            R.append((x['t'] - t0, yh / (yb - ya), (w0 + (w1 - w0) * f) / 2, (a + c) / 2 + f * ((b + d) - (a + c)) / 2, x.get('rate') or 0))
        G[g] = np.array(R)
    ref = np.median(np.concatenate([r[len(r) // 2:, 1] for r in G.values() if len(r)])); print('horizon, in picture heights above the top: usual %.3f' % ref)
    for g, r in G.items():
        if not len(r): print(g, 'never in play'); continue
        q = r[:, 0] - r[0, 0]; bad = np.abs(r[:, 1] - ref) > .12; hw = np.median(r[~bad, 2]) if (~bad).any() else np.nan; xc = np.median(r[~bad, 3]) if (~bad).any() else np.nan
        print(g, 'first hits %.1f s after it took over |' % (HITS[g][0] - r[0, 0]), 'wrong %.0f%% of pictures, until %.1f s |' % (100 * bad.mean(), q[bad].max() if bad.any() else 0), ' '.join('%.2f' % r[np.argmin(np.abs(q - s)), 1] for s in np.arange(0, min(q[-1], 8), .5)),
              '| while wrong: half width x%.2f, centre off %.2f u' % (np.median(r[bad, 2]) / hw, (np.median(r[bad, 3]) - xc) / hw) if bad.any() else '')
if __name__ == '__main__': main()
