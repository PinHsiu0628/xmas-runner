"""Same roads, many settings: sweep.py GAMES SEED CAP "name:body=.11,vmax=8" ..."""
import sys, os, time
from multiprocessing import Pool
from sim import _j, show, road
if __name__ == '__main__':
    n, seed, cap = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]); S = []
    for a in sys.argv[4:]: nm, _, r = a.partition(':'); r = r.split(','); lg = [x[5:] for x in r if x.startswith('lags=')]; o = {k: float(v) for k, v in (x.split('=') for x in r if x and not x.startswith('lags='))}; kw = {k: o.pop(k) for k in ('noise', 'lat', 'fps', 'imm', 'late', 'adapt', 'probe', 'dry', 'up', 'start', 'cap_e') if k in o}; kw.update(lags=lg[0]) if lg else None; kw['file'] = os.environ.get('ROAD', 'course.json'); o = {k: int(v) if k == 'K' else v for k, v in o.items()}; S.append((nm, o, kw))
    for g in range(n if os.environ.get('ROAD') != 'burners' else 0): road(seed, g, cap + 700, os.environ.get('ROAD', 'course.json'))
    with Pool(4) as P: R = P.starmap(_j, [(seed, g, cap, o, kw) for _, o, kw in S for g in range(n)], chunksize=1)
    for i, (nm, o, kw) in enumerate(S): print('%-14s' % nm, end=' '); show(R[i * n:(i + 1) * n], int(cap))
