"""What steering lead was really in force, picture by picture: python lead.py   (lead = HZ_LEAD + 1.1 * (dt_avg - 0.09), brain.py)
Real App games: the recorded picture times; dt_avg as brain.py keeps it (0.95/0.05). -> validation/lead.csv and a table"""
import csv, gzip, json, os
import numpy as np
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); rows = []
def show(n, D, note=''):
    L = lambda h: np.maximum(0, h + 1.1 * (D - 0.09)) * 1000
    print('%-34s pictures %4d  interval ms P5/50/95 %3.0f %3.0f %3.0f | lead ms old 0.16: %3.0f %3.0f %3.0f | new 0.10: %3.0f %3.0f %3.0f %s' % ((n, len(D), *np.percentile(D * 1000, [5, 50, 95]), *np.percentile(L(.16), [5, 50, 95]), *np.percentile(L(.10), [5, 50, 95]), note)))
for g in ('20261222-021237', '20261222-021323', '20261222-050824', '20261222-224349', '20261223-003605', '20261223-012326'):
    E = [json.loads(l) for l in gzip.open(f'{B}/recordings/{g}/ai.jsonl.gz', 'rt')]; t0 = E[0]['t']; P = [e for e in E if e.get('state')]; avg = None; last = None; out = []
    for e in P:
        if last is not None:
            dt = min(0.4, max(0.005, e['t'] - last)); avg = dt if avg is None else 0.95 * avg + 0.05 * dt
            if e.get('tu') is not None: out.append((e['t'] - t0, avg)); rows.append([g, round(e['t'] - t0, 3), round(dt, 4), round(avg, 4), round(0.10 + 1.1 * (avg - 0.09), 4)])
        last = e['t']
    D = np.array(out); s = D[0, 0]; show(g + ' first 3 s', D[D[:, 0] < s + 3, 1]); show(g + ' later', D[D[:, 0] >= s + 3, 1])
rng = np.random.default_rng(0); d = 0.05 + 0.01 * (2 * rng.random(4000) - 1); a = [0.05]
for x in d: a.append(.95 * a[-1] + .05 * x)
show('bench, 50 +-10 ms', np.array(a))
for fps in (15, 20, 25, 30, 60): show(f'steady {fps} pictures/s', np.full(10, 1 / fps))
csv.writer(open(B + '/validation/lead.csv', 'w')).writerows([['game', 't', 'dt', 'dt_avg', 'lead_new']] + rows)
