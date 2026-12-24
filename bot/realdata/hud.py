"""HUD numbers read from the App's own screen -> clean time series.
load(name) -> dict t (s), m (meters shown), e (battery shown, max 90); nan where not readable."""
import json, os, re
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
def load(name):
    T, M, E = [], [], []
    for l in open(os.path.join(HERE, 'hud', name + '.jsonl')):
        r = json.loads(l); m = e = np.nan
        for x in sorted(r['o'], key=lambda x: x['y']):
            s = x['s'].replace(' ', '').replace(',', '').replace('O', '0').replace('o', '0')
            g = re.fullmatch(r'(\d{1,3})[/1|]?/?(90|50)', s)
            if '/' in s and g: e = float(g.group(1)) if float(g.group(1)) <= 90 else np.nan
            elif re.fullmatch(r'\d{1,5}m?', s) and x['y'] > 0.4: m = float(s.rstrip('m'))
        T.append(r['t']); M.append(m); E.append(e)
    T, M, E = map(np.array, (T, M, E))
    # a reading far from what its neighbours say is a misreading
    ok = np.flatnonzero(np.isfinite(M))
    for i in ok:
        nb = ok[(np.abs(T[ok] - T[i]) < 0.8) & (ok != i)]
        if len(nb) >= 3 and abs(M[i] - np.median(M[nb])) > 40: M[i] = np.nan
    return {'t': T, 'm': M, 'e': E}
if __name__ == '__main__':
    import glob
    for f in sorted(glob.glob(os.path.join(HERE, 'hud', '*.jsonl'))):
        n = os.path.basename(f)[:-6]; d = load(n); ok = np.isfinite(d['m'])
        if ok.sum() < 5: print(n, 'no meters'); continue
        print(n, 'len %.0f s' % d['t'][-1], 'meters read %.0f%%' % (100 * ok.mean()), 'max', np.nanmax(d['m']), 'battery read %.0f%%' % (100 * np.isfinite(d['e']).mean()))
