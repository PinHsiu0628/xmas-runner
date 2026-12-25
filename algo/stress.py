"""Nothing but burners, one after the other as close as the App ever puts them, with batteries and skates as bait; the battery never
runs out, so every game runs the whole way.  Hits per km, apart for normal and skating speed.   stress.py GAMES SEED [planner k=v ...]"""
import collections, sys
from multiprocessing import Pool
from sim import *
def one(a):
    seed, g, o, kw = a; T, H = collections.Counter(), collections.Counter(); real = World.step
    def step(self, dt, u):
        n = len(self.hits); s = self.s; real(self, dt, u); k = 'skating' if self.rush > 0 else 'normal'; T[k] += (self.s - s) / 1000; H[k] += len(self.hits) - n
    World.step = step
    try: play(seed, g, 4000, o, imm=90, file='burners', **kw)
    finally: World.step = real
    return T, H
if __name__ == '__main__':
    n, seed = int(sys.argv[1]), int(sys.argv[2]); o = {k: float(v) for k, v in (x.split('=') for x in sys.argv[3:])}; W = {'normal test': {}, 'noise x1.5': dict(noise=1.5), '20 ms later than believed': dict(late=.02)}
    with Pool(3) as P: R = P.map(one, [(seed, g, o, kw) for kw in W.values() for g in range(n)], chunksize=1)
    for i, nm in enumerate(W):
        Q = R[i * n:(i + 1) * n]; T, H = (sum((r[j] for r in Q), collections.Counter()) for j in (0, 1)); print('%-26s' % nm, ' | '.join('%s speed %.0f km, %d hits, %.2f per km' % (k, T[k], H[k], H[k] / T[k]) for k in T))
