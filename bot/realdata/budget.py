"""What decides how far he gets under the App's rules, from the game's own accounts (acct: what really ran out, was filled, lost because full,
hurt - every obstacle, also two in one picture).   python realdata/budget.py RESULT.json ... [--base RESULT.json]
Per km after the dash. Older results have no accounts: marked ~, worked out from batteries x 5, hits x 36 and 82.6 a km.
With --base: the same roads side by side (bootstrap over roads): ratio of metres, net battery, hurts."""
import json, os, sys, numpy as np
A = sys.argv[1:]; base = A[A.index('--base') + 1] if '--base' in A else None; A = [a for a in A if a not in ('--base', base)]
def row(r):
    km = max(.001, (r['app_m'] - 800) / 1000); a = r.get('acct')
    return (km, a['drain'], a['gain'], a['waste'], a['hurt'], a['nhurt'], a['rush']) if a else (km, 82.6 * km, 5 * r['cans'], 0, 36 * r['hits'], r['hits'], np.nan)
def load(f): return {r['game']: r for r in json.load(open(f))['runs']}
for f in ([base] if base else []) + A:
    R = list(load(f).values()); X = np.array([row(r) for r in R]); k = X[:, 0].sum(); p = X.sum(0) / k; m = np.array([r['app_m'] for r in R]); q = [r['reason'] for r in R]; h0 = [x[5] == 0 for x in X]
    print('%-12s%s %2d games | per km: drain %.1f filled %.1f (lost full %.1f) hurt %.1f = %.2f times | net %+.1f | end: hit %2.0f%% empty %2.0f%% (never hurt %d, once %d, more %d) cap %2.0f%% | m worst %d P10/50/90 %d %d %d | past 3,000 / 5,000 / 10,000 m: %.0f / %.0f / %.0f%%' % (os.path.basename(f)[:-5], '' if R[0].get('acct') else '~', len(R), *p[1:6], p[2] - p[1] - p[4],
        100 * np.mean([x == 'hit' for x in q]), 100 * np.mean([x == 'energy' for x in q]), *[sum(x == 'energy' and c(y[5]) for x, y in zip(q, X)) for c in (lambda n: n == 0, lambda n: n == 1, lambda n: n > 1)], 100 * np.mean([x == 'cap' for x in q]), m.min(), *np.percentile(m, [10, 50, 90]), *[100 * np.mean(m >= x) for x in (3000, 5000, 10000)]))
    z = [x for x, o in zip(X, h0) if o]
    if z: z = np.sum(z, 0); print('             games never hurt: %d, net %+.1f a km -> %s' % (sum(h0), (z[2] - z[1]) / z[0], 'lasts for ever' if z[2] >= z[1] else 'empty after %.0f m' % (800 + 90000 / ((z[1] - z[2]) / z[0]))))
if base:
    B = load(base); rng = np.random.default_rng(0)
    for f in A:
        R = load(f); g = sorted(set(B) & set(R)); X, Y = (np.array([row(q[i]) for i in g]) for q in (B, R)); s = rng.integers(0, len(g), (4000, len(g))); ci = lambda v: '%.2f-%.2f' % tuple(np.percentile(v, [2.5, 97.5]))
        net = lambda Z, i: (Z[i, 2] - Z[i, 1] - Z[i, 4]).sum(-1) / Z[i, 0].sum(-1); hr = lambda Z, i: Z[i, 5].sum(-1) / Z[i, 0].sum(-1)
        print('%s against %s, %d roads: metres x%.2f (%s), farther on %d, shorter on %d | net battery %+.1f a km (%s) | hurts x%.2f (%s)' % (os.path.basename(f)[:-5], os.path.basename(base)[:-5], len(g), Y[:, 0].sum() / X[:, 0].sum(), ci(Y[s, 0].sum(1) / X[s, 0].sum(1)), (Y[:, 0] > X[:, 0] + .02).sum(), (Y[:, 0] < X[:, 0] - .02).sum(),
            net(Y, np.arange(len(g))) - net(X, np.arange(len(g))), ci(net(Y, s) - net(X, s)), hr(Y, np.arange(len(g))) / max(1e-9, hr(X, np.arange(len(g)))), ci(hr(Y, s) / np.maximum(1e-9, hr(X, s)))))
