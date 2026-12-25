"""Road model alone on the App's own pictures (dumped, cut and scaled as the AI saw them), many random seeds, from 4 s before it took over.
python road_test.py DUMP.pkl... -> share of pictures in play, up to the last hit, with a wrong horizon / centre, old and XR_ROAD_FIX"""
import os, pickle, sys, numpy as np
BOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [BOT]; import apptest, json, gzip
sys.path[:0] = [BOT + '/realdata']; from tracking import HITS
B = {f: apptest.load_brain(BOT + '/brain.py', {'XR_ROAD_FIX': f}) for f in '01'}
def run(D, f, seed):
    M = B[f]; np.random.seed(seed); r = None; out = []
    for i, (A, t) in enumerate(zip(D['F'], D['T'])):
        h, w = A.shape[:2]
        if r is None or shp != (h, w): r = M.RoadModel(); shp = (h, w)
        A = A.astype(np.float32); r.observe(A, t)
        if not r.valid or i % (2 if f == '1' and r.doubt else 6) == 0: r.update(A, h, w)
        y = .7 * h; out.append((t - D['p0'], r.yh / h if r.valid else np.nan, (r.xc(y) / w) if r.valid else np.nan, r.hw(y) / w if r.valid else np.nan))
    return np.array(out)
for fn in sys.argv[1:]:
    D = pickle.load(open(fn, 'rb')); R = {f: [run(D, f, s) for s in range(12)] for f in '01'}; a = np.concatenate(R['0'] + R['1']); late = a[a[:, 0] > 0]; ref = np.nanmedian(late[:, 1:], 0)
    g = os.path.basename(fn)[3:-4]; t0 = json.loads(gzip.open(f'{BOT}/recordings/{g}/ai.jsonl.gz', 'rt').readline())['t']; end = HITS[g][-1] - (D['p0'] - t0)
    for f in '01':
        X = np.stack(R[f]); k = (X[0, :, 0] >= 0) & (X[0, :, 0] <= end); Y = X[:, k]; bad = (np.abs(Y[..., 1] - ref[0]) > .12); off = np.abs(Y[..., 2] - ref[1]) / ref[2]; first = Y[0, :, 0] < 5
        print(os.path.basename(fn)[3:-4], 'fix' + f, 'horizon %.3f' % ref[0], 'wrong %.1f%% (first 5 s %.1f%%, worst seed %.0f%%)' % (100 * bad.mean(), 100 * bad[:, first].mean(), 100 * bad.mean(1).max()), 'centre off median %.3f P95 %.3f u' % (np.nanmedian(off), np.nanpercentile(off, 95)), 'no road %.1f%%' % (100 * np.isnan(Y[..., 1]).mean()))
