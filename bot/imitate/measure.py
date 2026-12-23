"""Measure how a runner game plays, from its seg maps (make_data.py npz), in screen terms, so the
App and our test game can be compared with the same ruler:

    python measure.py phone1.npz [--win 60]

For each time window it prints
  reach   seconds an obstacle takes from a row to Santa's feet (lagged correlation of how much of
          each row is covered), for rows at 1/4, 1/2 and 3/4 of the way from the top to the feet
  first   the highest row (share of the way top->feet) where obstacles are usually seen
  cover   mean share of the feet row's width covered by obstacles
  waves   obstacle rows passing the feet per second (rising edges of the feet row's cover)
  free    median widest free run at the feet row (share of width) while it is covered
"""
import argparse

import numpy as np


def feet_row(maps):
    P = maps[:, 2].astype(np.float32).mean((0, 2))        # player map, by row
    rows = np.nonzero(P > 0.25 * P.max())[0]
    return int(rows.max()) if len(rows) else int(0.7 * maps.shape[2])


def lag_time(a, b, fps, maxlag):
    a = a - a.mean(); b = b - b.mean()
    best, bk = -1, 0
    for k in range(1, maxlag):
        c = float((a[:-k] * b[k:]).mean()) / (a.std() * b.std() + 1e-9)
        if c > best:
            best, bk = c, k
    return bk / fps, best


def widest_free(row):
    free = row < 0.5
    best = cur = 0
    for v in free:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best / len(row)


def measure(M, t, rf):
    O = M[:, 0].astype(np.float32) / 255.0                 # obstacle probability, N x H x W
    occ = (O > 0.5).mean(2)                                # N x H, share of each row covered
    fps = (len(t) - 1) / max(1e-6, t[-1] - t[0])
    out = {}
    feet = occ[:, max(0, rf - 3):rf].mean(1)
    for name, frac in (('q1', 0.25), ('q2', 0.5), ('q3', 0.75)):
        r = int(frac * rf)
        out['reach_' + name], out['corr_' + name] = lag_time(occ[:, r], feet, fps, int(4 * fps))
    seen = occ[:, :rf] > 0.03
    tops = [np.argmax(s) / rf for s in seen if s.any()]
    out['first'] = float(np.percentile(tops, 10)) if tops else np.nan
    out['cover'] = float(feet.mean())
    on = feet > 0.12
    out['waves'] = float(np.sum(on[1:] & ~on[:-1]) / max(1e-6, t[-1] - t[0]))
    rowm = O[:, max(0, rf - 3):rf].mean(1)
    fr = [widest_free(r) for r, o in zip(rowm, on) if o]
    out['free'] = float(np.median(fr)) if fr else np.nan
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('npz', nargs='+')
    ap.add_argument('--win', type=float, default=60)
    a = ap.parse_args()
    for path in a.npz:
        d = np.load(path, allow_pickle=True)
        M, t = d['maps'], d['t'].astype(np.float64)
        rf = feet_row(M)
        print(f'== {path}: {len(M)} frames, {t[-1] - t[0]:.0f} s, feet row {rf}/{M.shape[2]}')
        keys = None
        t0 = t[0]
        while t0 < t[-1] - 5:
            s = (t >= t0) & (t < t0 + a.win)
            if s.sum() > 50:
                r = measure(M[s], t[s], rf)
                if keys is None:
                    keys = list(r)
                    print('   from  ' + ' '.join(f'{k:>8}' for k in keys))
                print(f'{t0 - t[0]:7.0f}s ' + ' '.join(f'{r[k]:8.3f}' for k in keys))
            t0 += a.win
        r = measure(M, t, rf)
        print('   all  ' + ' '.join(f'{r[k]:8.3f}' for k in keys))


if __name__ == '__main__':
    main()
