"""Fast game without pictures: the App's measured rules, the planner's real code, and eyes that err the way ours do.
  sim.py --games 60 --seed 1 [--cap 12000] [--set body=.11 vmax=6]     -> distances, hits per km"""
import argparse, json, math, os, random, subprocess, sys, time
import numpy as np
from brain import Planner, OMEGA, LIT, FULL
from eyes import Scene, V0, VR
from lag import Lag, Probe
LAGS = {'jumps': lambda t, g: .085 + (0, .03, -.02, .045, .01, -.015)[int(t / 25 + g) % 6], 'swing': lambda t, g: .09 + .02 * math.sin(t * .6 + g), 'jitter': lambda t, g: .09 + .012 * math.sin(t * 37) + .01 * math.sin(t * 3.1)}      # delays that change on the way
HERE = os.path.dirname(os.path.abspath(__file__))
def road(seed, g, length=13000, file='course.json'):
    d = f"{HERE}/runs/roads/{file.replace('.json', '')}-{seed}/{g}.json"
    if not os.path.exists(d): subprocess.run(['node', HERE + '/roads.js', str(seed), str(g), str(g + 1), str(length), file], check=True)
    return pairs(json.load(open(d)), random.Random(seed * 31 + g))
def pairs(R, rng):
    """A wall that leaves one edge free and a second one across that edge: 56 of them in the recordings, always 4.5 to 4.84 m apart; the course file has them at 3 to 5.5 m."""
    W = [o for o in R if o[0] == 'wall']
    for i, o in enumerate(W):
        l, r = o[2] < -.9, o[3] > .9
        if o[3] - o[2] < 1.2 or l == r: continue
        q = next((q for q in W[i + 1:i + 5] if 1.5 < q[1] - o[1] < 6.6 and q[3] - q[2] < 1.2 and (q[3] > .9 if l else q[2] < -.9)), None)
        if q: d = o[1] + rng.uniform(4.5, 4.84) - q[1]; [x.__setitem__(1, x[1] + d) for x in W[i + 1:i + 6] if abs(x[1] - d - q[1]) < 5 and x is not q and abs(x[1] - q[1]) < .6]; q[1] += d
    return sorted(R, key=lambda o: o[1])
class World:
    """Santa's feet at s (App metres)."""
    def __init__(self, R, rng, body=.09, front=-.7, back=2.2, up=1.0):
        self.V, self.VR = V0 * up, VR * up; self.R = sorted(R, key=lambda o: o[1]); self.rng = rng; self.s = 800.0; self.cap = 90.0; self.tail = 0.0; self.u = 0.0; self.v = self.V; self.e = 88.0; self.sh = 90 / 23; self.mag = self.rush = 0.0; self.skates = 0; self.full = None; self.t = 0.0; self.i = 0
        self.body, self.front, self.back = body, front, back; self.done = set(); self.gone = set(); self.hits = []; self.lit = {}; self.dead = None; self.cans = 0; self.missed = 0; self.saw0 = {}
    def ahead(self, a, b):
        while self.i < len(self.R) and self.R[self.i][1] < self.s - 12: self.i += 1
        j = self.i
        while j < len(self.R) and self.R[j][1] < self.s + b:
            if self.R[j][1] > self.s + a: yield j, self.R[j]
            j += 1
    def ang(self, j, o):
        if j not in self.lit: self.lit[j] = self.t
        return math.pi + OMEGA * (self.t - self.lit[j])
    def saw(self, j, o):
        if j not in self.saw0: self.saw0[j] = self.t
        u = o[2] + o[3] * (self.t - self.saw0[j]); return 1.94 - u if u > .97 else -1.94 - u if u < -.97 else u
    def step(self, dt, u):
        lo, hi = min(self.u, u) - self.body, max(self.u, u) + self.body; self.u = u; want = self.VR if self.rush > 0 else self.V; self.v += (want - self.v) * (1 - math.exp(-dt * 25)); self.s += self.v * dt; self.t += dt; self.e -= 1.9 * dt
        if self.full is not None:
            self.full -= dt
            if self.full <= 0: self.full = None; self.skates = 0; self.rush = 5.0; self.nrush = getattr(self, 'nrush', 0) + 1
        self.tail = .3 if self.rush > 0 else self.tail - dt
        for k in ('sh', 'mag', 'rush'): setattr(self, k, max(0.0, getattr(self, k) - dt))
        for j, o in self.ahead(-7, 50):
            d = o[1] - self.s; k = o[0]
            if k == 'flame' and d < LIT: self.ang(j, o)
            if k == 'saw' and d < 49: self.saw(j, o)
            if j in self.done: continue
            hit = False
            if k in ('wall', 'spikes', 'fence', 'ice'): hit = self.front + (.2 if self.tail > 0 else 0) < -d < (self.back if self.tail <= 0 else 2.9 if (j * 7919) % 100 < 15 else max(1.2, .036 * self.v)) and hi > o[2] and lo < o[3]      # skating: up to .036 s of way behind its front it always caught him (3 of 3 at +37 %: 1.4-1.6 m), from there to 2.9 m seldom
            elif k == 'saw': hit = -.6 < -d < 1.4 and abs(self.saw(j, o) - (lo + hi) / 2) < (.35 if self.rush > 0 and (j * 7919) % 100 < 35 else .17) + (hi - lo) / 2
            elif k == 'flame':
                if abs(d) < 1.0: hit = abs(o[2] - (lo + hi) / 2) < .07 + (hi - lo) / 2
                if not hit and abs(d) < 6.1:
                    th = self.ang(j, o)
                    for sg in (-1, 1):
                        for q in range(11):
                            r = .8 + q * .43
                            if abs(d + sg * r * math.sin(th)) < .9: x = o[2] + sg * r * math.cos(th) / 5.1; hit |= lo - .04 - .012 * r < x < hi + .04 + .012 * r
            elif -1.5 < d < 1.2:
                r = .27              # with his body .36: measured on some 700 of them in the App
                if (hi + r > o[2] and lo - r < o[2] and d < .6): self.take(j, k)
                continue
            elif k == 'can' and (self.mag > 0) and d < 13: self.take(j, k); continue
            else: continue
            if hit:
                self.done.add(j)
                if self.sh <= 0: self.e -= .4 * self.cap; self.hits.append((round(self.s), k, round(self.u, 2), o[1:], round(self.e), self.rush > 0))
        if self.e <= 0 and not self.dead: self.dead = 'hit' if self.hits and self.s - self.hits[-1][0] < 5 else 'empty'
    def take(self, j, k):
        self.done.add(j); self.gone.add(j)
        if k == 'can': self.e = min(self.cap, self.e + 5); self.cans += 1
        elif k == 'skate':
            self.skates += 1
            if self.skates == FULL: self.full = .07
        elif k == 'shield': self.sh = max(self.sh, 3.9)
        else: self.mag = 8.0
class SimEyes:
    """What the eyes would report: later, noisier far away, blind behind the gift that pops up at a goal."""
    def __init__(self, w, rng, noise=1.0): self.w, self.rng, self.n, self.seen, self.goal, self.gift = w, rng, noise, {}, w.s + 100, -9
    def look(self):
        w, g, n = self.w, self.rng.gauss, self.n; z = Scene(); z.t, z.s, z.v, z.u = w.t, w.s, w.v * (1 + n * g(0, .012)), w.u + n * g(0, .012); z.base, z.fastv = w.V, w.VR; z.energy, z.shield, z.moving, z.q = w.e * 90 / w.cap, w.sh > 0, True, 1; z.shield_left = max(0.0, w.sh - .2) if 0 < w.sh < 3.1 else 0.0; z.rush = w.rush > 0; z.skates = min(FULL, w.skates); z.fast_in = w.full; z.fast_left = max(0.0, w.rush + g(0, .03)) if w.rush > 0 else None; z.rails = []; z.base, z.fastv = w.V, w.VR
        z.solid, z.saws, z.fires, z.picks = [], [], [], []
        if w.s > self.goal: self.goal += 350; self.gift = w.t
        for j, o in w.ahead(-3, 62):
            d = o[1] - w.s; k = o[0]; uc = (o[2] + o[3]) / 2 if k in ('wall', 'spikes', 'fence', 'ice') else o[2]
            if j in w.gone: continue
            if abs(uc) < .2 and d > 55: continue
            if d > (24 if w.t - self.gift < .85 else 35 if w.t - self.gift < 1.3 else 99) and abs(uc) < .5 and j not in self.seen: continue      # the gift covers the far road only
            q = self.seen.get(j)
            if q is None:
                if self.rng.random() < .25: q = self.seen[j] = [w.t, g(0, .35) * n, g(0, .02) * n, g(0, .02) * n]
                else: continue
            if w.t - q[0] < .08: continue
            f = max(.25, min(1, d / 40)); ds, a, b = q[1] * f, q[2] * f, q[3] * f
            if k in ('wall', 'spikes', 'fence', 'ice'): z.solid.append([max(-1.04, o[2] + a), min(1.04, o[3] + b), o[1] + ds, o[1] + ds + .8 + (2.5 * max(0, d - 35) / 30)])
            elif k == 'saw': z.saws.append((w.saw(j, o) + 2 * a, o[1] + ds, (o[3] if d < 49 else 0) + 2.5 * b))
            elif k == 'flame': z.fires.append((o[2] + a, o[1] + ds, [(w.t, w.ang(j, o) + g(0, .03) * n, d)] if d < 29 else [], None))
            else: z.picks.append(({'skate': 0, 'shield': 1, 'can': 2, 'magnet': 3}[k], o[2] + a, o[1] + ds, 9))
        return z
def burners(seed, g, cap):
    """Nothing but burners, one after the other as close as the App ever puts them, with bait (batteries, skates) in front of them."""
    r = random.Random(seed * 7919 + g); s = 880.0; side = r.choice((-1, 1)); R = []
    while s < cap + 700:
        s += r.choice((r.uniform(9, 16), r.uniform(16, 30), r.uniform(30, 45))); side = -side if r.random() < .7 else side; u = side * r.uniform(.45, .92) if r.random() < .88 else r.uniform(-.4, .4); R.append(['flame', s, u, 0])
        for q in range(r.choice((0, 2, 2))): a = u if r.random() < .35 else r.uniform(-.8, .8); k = r.choice(('can', 'can', 'skate', 'skate', 'skate')); R += [[k, s + r.uniform(-9, 9), a, 0]]
    return R
def desert(R, rng, at):
    """Both long recordings of the App have hardly a battery left on the road beyond 14,000 m."""
    return [o for o in R if o[0] != 'can' or o[1] < at - 250 or (o[1] < at + 250 and rng.random() < .4)]
def play(seed, g, cap, opt, noise=1.0, lat=.085, fps=30, trace=None, file='course.json', imm=0, late=0.0, adapt=1, probe=1, lags=None, dry=0, up=1.0, start=0, cap_e=90, stall=0.0):
    rng = random.Random(seed * 1000 + g); R = burners(seed, g, cap) if file == 'burners' else road(seed, g, cap + 700, file); w = World(desert(R, rng, dry) if dry else R, rng, up=up); w.s = start or w.s; w.cap = cap_e; w.e = cap_e - 2.0; w.skates = 4 if file == 'burners' else 0; ey = SimEyes(w, rng, noise); pl = Planner(**opt); cmds = [(-1, 0.0)]; path = None; froz = None; until = 0.0; nxt = rng.expovariate(1 / 20) if stall else 1e9; burst = 0; held = 0.0; tn = 0.0; dt = 1 / 120; belief = lat; est = Lag(lat); pro = Probe() if probe else None
    while not w.dead and w.s < cap:
        if imm: w.e = max(w.e, imm)                         # endless battery: every game runs the whole road, so hits per km compare cleanly
        if w.t >= nxt:                                      # the mirror stands still for a moment, often several times half a second apart (measured 27 December 2026)
            until = w.t + rng.uniform(.7, 1.3) * stall; burst = burst - 1 if burst else rng.choice((0, 0, 2, 4)); nxt = until + (.32 if burst else rng.expovariate(1 / 20)); held = getattr(w, 'shown', 0.0)
        if w.t >= tn and w.t >= until:
            tn = w.t + max(.012, rng.gauss(1 / fps, .15 / fps)); z = ey.look()
            if adapt:
                T, C = np.array(cmds).T; est.add(w.t, z.u, T, C); belief = est.d
            t0 = w.t + belief
            u0 = z.u + (cmds[-1][1] - next(c for t, c in reversed(cmds) if t <= w.t - belief)) if len(cmds) > 1 else z.u
            sw = pro.path(z, u0, t0, pl.par.dt, pl.par.K) if pro else None; path = (t0, pl(z, u0, t0) if sw is None else sw, cmds[-1][1] - u0)
            if trace is not None: trace.append((w.t, w.s, z, u0, path[1].copy(), pl.hit))
        if path:                                           # the mouse follows the way continuously; the App shows it after the delay
            u = float(np.interp(w.t + belief - path[0] + .008, np.arange(len(path[1])) * pl.par.dt, path[1])) + path[2]; cmds.append((w.t, u)); cmds = cmds[-90:]
        L = LAGS[lags](w.t, g) if lags else lat + late + .012 * math.sin(w.t * 3.1) * noise; w.shown = held if w.t < until else float(np.clip(next((c for t, c in reversed(cmds) if t <= w.t - L), cmds[0][1]), -.95, .95)); w.step(dt, w.shown)
    return w
def job(a):
    w = play(*a); return dict(g=a[1], s=w.s, dead=w.dead, hits=w.hits, cans=w.cans, e=w.e)
def run(games, seed, cap, opt, jobs=6, **kw):
    from multiprocessing import Pool
    with Pool(jobs) as P: return P.starmap(_j, [(seed, g, cap, opt, kw) for g in range(games)], chunksize=1)
def _j(seed, g, cap, opt, kw): os.nice(5) if not hasattr(_j, 'n') else 0; _j.n = 1; w = play(seed, g, cap, opt, **kw); return dict(g=g, s=w.s, dead=w.dead, hits=w.hits, cans=w.cans, e=w.e, r=getattr(w, 'nrush', 0))
def show(R, cap, t=0):
    s = np.array([r['s'] for r in R]); km = (s - 800).sum() / 1000; h = [x for r in R for x in r['hits']]; from collections import Counter
    print('games %d  metres min %d p10 %d median %d mean %d | reached %d m: %d%% | hits/km %.3f %s | died: %s | cans/km %.1f rush/km %.2f | %.0f s' % (len(R), s.min(), np.percentile(s, 10), np.median(s), s.mean(), cap, 100 * (s >= cap).mean(), len(h) / km, dict(Counter(x[1] for x in h)), dict(Counter(r['dead'] for r in R if r['dead'])), sum(r['cans'] for r in R) / km, sum(r.get('r', 0) for r in R) / km, t), flush=True)
if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--games', type=int, default=24); ap.add_argument('--seed', type=int, default=1); ap.add_argument('--cap', type=float, default=6000); ap.add_argument('--noise', type=float, default=1); ap.add_argument('--lat', type=float, default=.085); ap.add_argument('--fps', type=float, default=30); ap.add_argument('--jobs', type=int, default=6); ap.add_argument('--file', default='course.json'); ap.add_argument('--set', nargs='*', default=[]); ap.add_argument('--hits', action='store_true'); a = ap.parse_args()
    opt = {k: float(v) for k, v in (x.split('=') for x in a.set)}; opt = {k: int(v) if k == 'K' else v for k, v in opt.items()}; t = time.time(); R = run(a.games, a.seed, a.cap, opt, a.jobs, noise=a.noise, lat=a.lat, fps=a.fps, file=a.file); show(R, int(a.cap), time.time() - t)
    if a.hits:
        for r in R: print(r['g'], round(r['s']), r['dead'], r['hits'])
