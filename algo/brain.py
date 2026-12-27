"""From the scene to the place to be: remembers what was sent, knows where Santa will be when a new move arrives, and asks plan.c."""
import math
import numpy as np
from core import lib, p, ct
P_ = lib('plan'); P_.plan.restype = ct.c_float
class Par(ct.Structure):
    _fields_ = [(n, ct.c_float) for n in 'dt vmax body soft front back chit csoft cmove cacc umax tpad tgrow ppad cen rsaw rback rfront fast ago wrear sure tsure trun wrun vtop cfast'.split()] + [('K', ct.c_int)]
DEF = dict(dt=.0125, vmax=30, body=.10, soft=.16, front=-1.0, back=2.4, chit=120, csoft=8, cmove=.25, cacc=.1, umax=.89, tpad=.05, tgrow=.05, ppad=.02, cen=.5, rsaw=.35, rback=.9, rfront=.4, fast=29.0, ago=9.0, wrear=.25, sure=1.2, tsure=.037, trun=.095, wrun=.6, vtop=60.0, cfast=6.0, K=200)
WORTH = dict(wk=.5, wl=-20.0, wf=10.0, wn=0.0, ws=4.0, wc=8.0, wm=10.0, full=65.0, calm=60.0, least=.06, few=1.5, low=60.0, dk=3.0, quick=29.0, qfew=0.0, wary=3.0, smooth=.12)            # skate, shield, battery, magnet; above `full` a battery is worth less and less
OMEGA = -math.pi / 3                                    # every burner turns at exactly 60 degrees a second
FULL = 9                                               # skates that fill the bar
LIT = 38.0                                             # ... from lying across the road, starting this far away
class Planner:
    def __init__(self, **kw): self.w = dict(WORTH, **{k: v for k, v in kw.items() if k in WORTH}); self.o = dict(DEF, **{k: v for k, v in kw.items() if k in DEF}); self.par = Par(**self.o); self.prev = None; self.hit = 0; self.near = None; self.got = -9.0; self.use = True; self.fire_s = -999.0; self.cans = []; self.s0 = None; self.dry = False; self.rushed = -9.0; self.seen = None; self.stall = -9.0; self.steps = []
    def worth(self, kind, e, nth=0):
        """What a pickup is worth, in the units of a collision step (one collision = about 36 battery = 100)."""
        e = 60 if e is None else e
        w = self.w; need = 1.0 if e < w['full'] else max(w['least'], 1 - (e - w['full']) / (90 - w['full']))
        if e < 25: need = 2.5
        if kind == 0:                                             # the ninth skate makes him fast for 5 s: good for the battery, bad among burners
            last = nth >= FULL - 1 - self.n
            if self.fire: return w['wl'] if last else w['wn']
            return (w['wf'] if self.dry else w['wl']) if last else w['dk'] if self.dry else w['wk']      # where batteries are plenty a rush saves nothing, and 7 of the last 9 hits in the App came while skating
        return {1: w['ws'], 2: w['wc'] * need, 3: w['wm'] * need}[kind]
    def drought(self, z):
        """Hardly a battery on the last 300 m of road?  Or the battery low?  Then a rush is worth its danger: it runs about 57 m further on the same battery."""
        if self.s0 is None or z.s < self.s0: self.s0 = z.s; self.cans = []
        for k, u, s, n in z.picks:
            if k == 2 and s - z.s < 25 and not any(abs(q - s) < 2 for q in self.cans[-8:]) and not any(abs(f[1] - s) < 4 and abs(f[0] - u) < .2 for f in z.fires): self.cans.append(s)
        self.cans = [q for q in self.cans if q > z.s - 300]; quick = (getattr(z, 'base', None) or 23.0) > self.w['quick']      # with a big speed upgrade a rush is too dangerous but where no battery stands at all (88 simulated games at +37 %: hits per km .09 instead of .13)
        self.dry = z.s - self.s0 > 300 and len(self.cans) <= (self.w['qfew'] if quick else self.w['few']) or (not quick and z.energy is not None and z.energy < self.w['low'])
    def way(self, z, t0):
        """-> (metres he runs before t0, metres run at each step from then on).  He is fast for exactly 5 s, and that begins .07 s after the ninth skate;
        the measured speed follows such a change late, so the learned speeds are used around it."""
        n = max(0, int(round((t0 - z.t) / self.par.dt))); v = max(8.0, z.v); a, b = getattr(z, 'fast_in', None), getattr(z, 'fast_left', None); slow, fast = getattr(z, 'base', None) or 23.0, getattr(z, 'fastv', None) or 34.5
        t = np.arange(self.par.K + n + 2) * self.par.dt + self.par.dt / 2
        if b is not None: V = np.where(t < b, fast if v > 1.26 * slow else v, slow); self.rushed = z.t + b if b > 0 else self.rushed
        elif a is not None: V = np.where(t < a, v, fast)
        else: V = np.full(len(t), slow if 0 <= z.t - self.rushed < .5 else v)
        s = np.concatenate([[0], np.cumsum(V)]) * self.par.dt; before = np.interp(t0 - z.t, np.arange(len(s)) * self.par.dt, s); return before, np.interp(t0 - z.t + np.arange(self.par.K + 1) * self.par.dt, np.arange(len(s)) * self.par.dt, s) - before
    def where(self, z):
        """His distance at z.t.  A picture's time is up to 10 ms off (half a metre while skating); the mean of the last few, each carried on at his speed, is not."""
        if self.steps and (z.s < self.steps[-1][1] or z.t - self.steps[-1][0] > .085 or abs(z.v - self.steps[-1][2]) > .1 * z.v): self.steps = []
        self.steps = [q for q in self.steps if z.t - q[0] < self.w['smooth'] and abs(q[2] - z.v) < .06 * z.v] + [(z.t, z.s, z.v)]
        return z.s + float(np.clip(np.mean([s + z.v * (z.t - t) - z.s for t, s, v in self.steps]), -.9, .9))
    def __call__(self, z, u0, t0):
        """u0: where he will be at t0 (when a move sent now arrives). -> path from t0 on, one place every dt."""
        before, S = self.way(z, t0); ds = self.where(z) + before; v = max(8.0, z.v); f = np.float32; S = S.astype(f)
        so = np.array([[a, b, c - ds, d - ds] for a, b, c, d in z.solid if c - ds < 80] or np.zeros((0, 4)), f)
        sw = np.array([[u + vu * (t0 - z.t), s - ds, vu] for u, s, vu in z.saws] or np.zeros((0, 3)), f)
        fi = []
        for u, s, pts, lit in z.fires:
            if pts: th = pts[-1][1] + OMEGA * (t0 - pts[-1][0])
            else: th = math.pi + OMEGA * ((t0 - z.t) - (s - z.s - LIT) / v)
            fi.append([u, s - ds, th, OMEGA])
        self.par.fast = 1.26 * (getattr(z, 'base', None) or 23.0)                     # above this he skates, whatever his speed upgrade
        self.par.ago = max(0.0, t0 - self.rushed) if self.rushed > 0 else 9.0
        if self.seen is not None and z.t - self.seen > .085: self.stall = z.t        # the picture stood still; that often comes several times in a row, so for a while he moves earlier and stays away longer
        self.seen = z.t; k = z.t - self.stall < self.w['wary']; self.par.tpad, self.par.tgrow = (max(self.o['tpad'], .1), max(self.o['tgrow'], .1)) if k else (self.o['tpad'], self.o['tgrow'])
        self.drought(z); self.n = getattr(z, 'skates', 0); self.fire_s = z.s if z.fires else self.fire_s; self.fire = z.s - self.fire_s < self.w['calm']; fi = np.array(fi or np.zeros((0, 4)), f); pk = np.array([[k, u, s - ds, self.worth(k, z.energy, sum(1 for q in z.picks if q[0] == 0 and -.5 + ds < q[2] < s - 1))] for k, u, s, n in z.picks if s - ds > -.5] or np.zeros((0, 4)), f); pk = pk[np.argsort(pk[:, 2])]
        K = self.par.K; out = np.zeros(K + 1, f); hit = ct.c_float(0); prev = None
        if self.prev is not None: q = (t0 - self.prev[0]) / self.par.dt; prev = np.interp(np.arange(K + 1) + q, np.arange(K + 1), self.prev[1]).astype(f)
        # a shield he has just run into protects at once, its icon shows about .2 s later
        if self.near and self.near[1] < z.s + .2:
            if abs(self.near[0] - z.u) < .30: self.got = z.t
            self.near = None
        g = [q for q in z.picks if q[0] == 1 and 0 < q[2] - z.s < 4]
        if g: q = min(g, key=lambda q: q[2]); self.near = (q[1], q[2])
        sh = getattr(z, 'shield_left', None); sh = (1.0 if z.shield else 0) if sh is None else sh
        a = z.t - self.got
        if a < .5: sh = max(sh, 3.75 - a)                       # no icon by then: he missed it
        P_.plan(ct.byref(self.par), ct.c_float(u0), p(S), ct.c_float(sh - (t0 - z.t)), p(so), len(so), p(sw), len(sw), p(fi), len(fi), p(pk), len(pk), p(prev) if prev is not None else None, p(out), ct.byref(hit))
        self.hit = hit.value; self.prev = (t0, out); return out
