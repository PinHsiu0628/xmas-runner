"""From a picture to the things on the road, in metres: no learning, only geometry, colour and time.

Everything on the road stands still in the world while Santa runs over it, so each picture is laid onto one long
map of the road (sight.c). What covers the picture for a moment (banners, gifts, flashes) does not move with the
road and washes out; what stands on the road gets clearer with every picture."""
import math, os
import numpy as np
from core import lib, p, ct
C = lib('sight'); U8 = ct.c_uint8
for f in ('shift', 'santa_x', 'blade'): getattr(C, f).restype = ct.c_float
V0, VR = 23.0, 34.5                                     # the App's running and skating speed, m/s
TOP = 84.0                                              # faster than he can ever be with all upgrades
HALF = 5.1                                              # half the road, m
FEET = .735                                             # height of his feet in the picture

ICON = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shield.npy')).astype(np.float32); ICON -= ICON.mean(); ICON /= np.sqrt((ICON ** 2).sum())      # the shield's icon, 16 x 16
ICON_Y = np.array([.2805 + .0612 * k + d + np.linspace(0, .036, 16) for k in range(3) for d in (-.003, -.0015, 0, .0015, .003)]); ICON_X = np.array([d + np.linspace(.862, .958, 16) for d in (-.004, 0, .004)])
SHIELD = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pickup.npy')).astype(np.float32); GOLD = SHIELD[..., 0] - SHIELD[..., 2] > 60; _g = SHIELD[GOLD] - SHIELD[GOLD].mean(); _g /= np.sqrt((_g ** 2).sum())      # a shield standing on the road, 16 x 16; only its own pixels count, behind it may be road or a white wall
_dy, _sc, _dx = (q.ravel()[:, None] for q in np.meshgrid((-.02, -.01, 0, .01, .02), (.9, 1.08), (-.045, -.035, -.025, -.015, -.0075, 0, .0075, .015, .025, .035, .045), indexing='ij'))
def like_shield(im, view, u, D):
    """Is the golden thing at u, D metres ahead a shield (1) or not (.5)?  Shields are yellow (green/red .77-.88) with sharp edges, flames orange (below .77) and soft."""
    h, w = im.shape[:2]; k = 42.5 / (D + 26.5); y = 20.7 / (D + 26.5) - .045; x = x_of_u(u, y); kk = k * _sc
    ys = ((view[1] + (y + (np.linspace(-.054, -.004, 16) + _dy) * kk) * view[3]) * h).astype(int); xs = ((view[0] + (x + (np.linspace(-.045, .045, 16) + _dx) * kk) * view[2]) * w).astype(int)
    q = im[np.clip(ys, 0, h - 1)[:, :, None], np.clip(xs, 0, w - 1)[:, None, :]].astype(np.float32); f = q[:, GOLD]; f = f - f.mean((1, 2), keepdims=True); r = (f * _g).sum((1, 2)) / np.sqrt((f * f).sum((1, 2)) + 1); b = int(r.argmax()); q = q[b]
    m = (q[..., 0] - q[..., 2] > 60) & (q[..., 0] > 120); edge = np.abs(np.diff(q.mean(-1), axis=1))[:, 1:-1].mean()
    return 1.0 if r[b] > .69 and m.sum() > 8 and np.median(q[..., 1][m] / (q[..., 0][m] + 1)) > .765 and edge > 12.5 and m[~GOLD].mean() < .5 else .5
def u_of_x(x, y=FEET): l, r = .5066 - .694 * y, .5110 + .7256 * y; return (x - (l + r) / 2) / ((r - l) / 2)
def x_of_u(u, y=FEET): l, r = .5066 - .694 * y, .5110 + .7256 * y; return (l + r) / 2 + u * (r - l) / 2

class Scene:
    """What the planner gets. All lengths are metres from the same world origin as s."""
    __slots__ = ('t', 's', 'v', 'u', 'solid', 'rails', 'saws', 'fires', 'picks', 'energy', 'shield', 'moving', 'q', 'rush', 'shield_left', 'skates', 'fast_in', 'fast_left', 'base', 'fastv')

class Eyes:
    def __init__(self, view=(0, 0, 1, 1)):
        self.view = np.array(view, np.float32); self.map = ct.create_string_buffer(C.map_size()); self.reset()
    dark = 0
    def reset(self):
        C.map_clear(self.map); self.old = []; self.s = 0.0; self.base = V0; self.fastv = VR; self.bh = []; self.fh = []; self.known = self.launched = self.covered = False; self.top_t = -9.0; self.run_t = self.odd_t = None; self.v = V0; self.hist = []; self.u = 0.0; self.mass = 0; self.lock = 0; self.saw = {}; self.wall = []; self.run = False; self.still_t = None; self.track = []; self.gg = []; self.fast = False; self.fast_t = self.full_t = None; self.skates = 0; self.burn = {}; self.pk = []; self.energy = None; self.t = None; self.x = .5; self.bad = 0; self.sh_on = None; self.sh_n = 0; self.sh_t = -9.0; self.shield_left = 0.0; self.energy_t = -9.0; self.gift = self.stall_t = -9.0
    # -------------------------------------------------------------- how far he has run
    def odometer(self, im, w, h, t, bx):
        a = np.empty((260, 131), np.float32); C.strip(p(im, U8), w, h, p(self.view), p(a), p(bx), len(bx) // 4); q = ct.c_float(0)
        if not self.old: self.old = [(t, 0.0, a)]; return 0.0
        if self.run and (t - self.t > .085 or self.still_t and t - self.still_t > .085): self.stall_t = t      # the mirror (or the Mac) stood still: distances of these moments are rough
        k = 0
        while k < len(self.old) - 1 and t - self.old[k][0] > .13: k += 1
        t1, s1, a1 = self.old[k]; dt = t - t1; want = self.s + self.v * (t - self.t) - s1
        a0 = self.old[-1][2]; m = (a < 900) & (a0 < 900); froze = t - self.still_t if self.still_t else 0.0
        if np.abs(a[m] - a0[m]).mean() < .6:                      # the same picture again: a hiccup of the mirror (he runs on), or the end of the game
            self.still_t = self.still_t or self.t
            if t - self.still_t < .55: self.s += self.v * (t - self.t) if self.run else 0; return 0.0
            self.run = False; self.lock = 0; self.hist = []; self.v = V0; self.old = [(t, self.s, a)]; return 0.0
        self.still_t = None
        if froze > .1: lo, hi = int((want - self.v * froze - 1.6) / .25), int((want + 2.5) / .25) + 1          # the game may have stood still too
        elif self.run: lo, hi = int((want - 1.2) / .25), int((want + 1.2) / .25) + 1
        elif self.lock > 5: lo, hi = int((want - 1.6) / .25), int((want + 1.6) / .25) + 1
        else: lo, hi = 0, int(TOP * dt / .25) + 4
        d = C.shift(p(a1), p(a), max(0, lo), max(2, hi), ct.c_float(0), ct.byref(q)); q = q.value; s = s1 + d
        good = q > (.05 if self.lock > 5 else .16)
        if good: self.lock = min(20, self.lock + 1); self.bad = 0
        else:
            self.bad += 1; s = self.s + self.v * (t - self.t)
            if self.bad > (45 if t - self.energy_t < .1 else 8): self.lock = 0; self.run = False      # a gift and a banner together can hide the road for half a second; with the battery bar still lit he runs on
        s = max(s, self.s)
        self.hist = [(a_, b_) for a_, b_ in self.hist if t - a_ < .45] + ([(t, s)] if good else [])
        if len(self.hist) > 4 and self.hist[-1][0] - self.hist[0][0] > .15:
            T, S = np.array(self.hist).T; T = T - t; wt = np.exp(T / .22); m, ms = (wt * T).sum() / wt.sum(), (wt * S).sum() / wt.sum(); v = (wt * (T - m) * (S - ms)).sum() / max(1e-9, (wt * (T - m) ** 2).sum())
            if 0 <= v < TOP and q > .08: self.v += .5 * (v - self.v)
        self.run = self.lock > 5 and (self.run or self.v > 20)
        if self.run: self.v = min(TOP - 2, max(20.0, self.v))        # he runs or he skates, nothing slower
        self.old = (self.old + [(t, s, a)])[-9:]; self.s = s; return q
    # -------------------------------------------------------------- the battery, the shield
    def hud(self, im, w, h, t):
        v = self.view; y = int((v[1] + .1392 * v[3]) * h); xs = ((v[0] + np.linspace(.262, .770, 128) * v[2]) * w).astype(int)
        r = im[max(0, y - 3):y + 4, np.clip(xs, 0, w - 1)].astype(np.int16); g = ((r[..., 1] > r[..., 0] + 25) & (r[..., 1] > r[..., 2] + 45)).mean(0) > .35; dark = (r.max(2) < 75).mean(0) > .5
        self.dark = self.dark + 1 if not g.any() and dark.mean() > .8 else 0
        if g.any() and (g | dark).mean() > .5: self.energy_t = t; e = (np.flatnonzero(g)[-1] + 1) / 128 * 90; self.energy = e if self.energy is None or abs(e - self.energy) < 8 else self.energy + .3 * (e - self.energy)
        elif self.run and self.energy is not None and (self.energy < 14 or self.dark > 15) and dark.mean() > .7: self.energy_t = t; self.energy = min(self.energy, 2.0)      # nearly empty: the green is too short to see, he still runs
        # the shield's icon always stands in one of three places and always looks the same; flames, gold trim and banners do not.  It stays 3.73 s
        ys = ((v[1] + ICON_Y * v[3]) * h).astype(int); xs = np.clip(((v[0] + ICON_X * v[2]) * w).astype(int), 0, w - 1); q = im[ys[..., None], xs[:, None, None, :]].astype(np.float32); q -= q.mean((2, 3, 4), keepdims=True)
        on = ((q * ICON).sum((2, 3, 4)) / np.sqrt((q * q).sum((2, 3, 4)) + 1)).max() > .58
        if on: self.sh_n += 1; self.sh_on = self.sh_on if self.sh_on is not None else t; self.sh_t = t
        elif self.sh_on is not None and t - self.sh_t > .12: self.sh_on = None; self.sh_n = 0
        self.shield_left = max(.15, 3.6 - (t - self.sh_on)) if self.sh_on is not None and self.sh_n >= 3 else 0.0
    def gauge(self, im, w, h, t):
        """The bar on the right: how many skates of the 9 it takes (each fills 1.6 of its 14 marks).  Full, he is fast .07 s later, for exactly 5.0 s."""
        v = self.view; ys = ((v[1] + np.linspace(.750, .500, 140) * v[3]) * h).astype(int); x = int((v[0] + .907 * v[2]) * w); c = im[ys][:, x - 3:x + 4].astype(np.int16).mean(1); f = (c[:, 2] > 150) & (c[:, 2] > c[:, 0] + 35) & (c[:, 1] > 110)
        k = np.flatnonzero(f[2:] & f[1:-1] & f[:-2]); self.gg = (self.gg + [(k[-1] + 3) / 10 if len(k) and f[:20].mean() > .5 else 0.0])[-3:]; n = sorted(self.gg)[len(self.gg) // 2]; fast = self.run and self.v > 1.26 * self.base; self.speeds(t)
        if fast and not self.fast: self.fast_t = t - .21; self.full_t = None                                  # the measured speed lags: against the road itself every one of some 100 rushes began this much earlier
        if not fast: self.fast_t = None
        self.fast = fast
        if self.gg[-1] > 13.3: self.top_t = t
        if self.gg[-1] > 13.3 and not fast and self.run: self.full_t = self.full_t or t
        if self.full_t and t - self.full_t > .8: self.full_t = None
        self.skates = 0 if fast and t - self.fast_t < .65 else int(round((n + .3) / 1.6)) if n > .8 else 0
    def speeds(self, t):
        """How fast he runs and how fast he skates: 23 and 34.5 m/s without the speed upgrade, measured in case he has it."""
        if not self.run: self.run_t = None; return
        self.run_t = self.run_t or t
        if self.shield_left > 0 and not self.covered: self.covered = self.launched = True; self.known = False; self.bh = []      # the sprint at the start is over: a shield covers him
        if t - self.run_t > 3.5: self.launched = True
        if self.lock < 15 or self.still_t: return
        a = t - self.fast_t if self.fast_t else None
        # he skates only for the 5 s after a full gauge.  All the rest is running, however fast that is
        if self.launched and t - self.top_t > 5.7 and 20.5 < self.v < 48:
            if not self.known or .86 * self.base < self.v < 1.2 * self.base: self.bh = (self.bh + [self.v])[-240:]; self.odd_t = None
            else:
                self.odd_t = self.odd_t or t
                if t - self.odd_t > 7: self.known = False; self.bh = []; self.fh = []; self.odd_t = None      # longer than any rush: the learned speed was wrong
        if a is not None and self.known and .8 < a < 4.6: self.fh = (self.fh + [self.v])[-240:]
        if len(self.bh) >= 20: b = float(np.median(self.bh)); self.base = b if abs(b - V0) > .5 else V0; self.known = self.known or len(self.bh) >= 60
        self.fastv = float(np.median(self.fh)) if len(self.fh) >= 60 and abs(np.median(self.fh) - 1.5 * self.base) > .8 else 1.5 * self.base
    def boxes(self, im, w, h, t):
        """Screen places that something covers just now: a gift, an animal on its ribbon."""
        v = self.view; out = []
        def cut(x0, y0, x1, y1, st=4): return im[int((v[1] + y0 * v[3]) * h):int((v[1] + y1 * v[3]) * h):st, int((v[0] + x0 * v[2]) * w):int((v[0] + x1 * v[2]) * w):st].astype(np.int16)
        c = cut(.55, .37, .98, .47); flat = (c[..., 0] > 150) & (c[..., 2] < 70) & (c[..., 1] > 40) & (c[..., 1] < 130)
        if flat.mean() > .08: out += [.44, .335, 1, .485]
        c = cut(.36, .14, .64, .28); red = (c[..., 0] > 110) & (c[..., 1] < 75) & (c[..., 2] < 80)
        if red.mean() > .025 and t - self.gift > 1.3: self.gift = t
        a = t - self.gift
        if a < .85: out += [.24, .12, .76, .365]
        if .6 < a < 1.3: out += [.40, .12, .97, .29]
        return np.array(out, np.float32)
    # --------------------------------------------------------------
    def look(self, im, t):
        h, w = im.shape[:2]; im = np.ascontiguousarray(im); P = p(im, U8); V = p(self.view)
        bx = self.bx = self.boxes(im, w, h, t); q = self.odometer(im, w, h, t, np.append(bx, np.array([.30, .12, .70, .365], np.float32)) if t - self.gift < 1.6 else bx); self.hud(im, w, h, t); self.gauge(im, w, h, t)
        m = ct.c_float(0); x = C.santa_x(P, w, h, V, ct.c_float(self.x if self.mass > 2 else -1), ct.byref(m)); self.mass = m.value
        if self.mass > 2: self.x = x
        self.u = u_of_x(self.x)
        C.accum(ct.byref(self.map), P, w, h, V, ct.c_double(self.s), ct.c_float(self.u), p(bx), len(bx) // 4)
        self.t = t; self.track = [x for x in self.track if t - x[0] < 4] + [(t, self.s)]; return self.scene(im, w, h, t, q)
    def scene(self, im, w, h, t, q):
        s = self.s; O = np.zeros((160, 7), np.float32); A = np.empty((160, 9), np.float32); np_ = ct.c_int(0)
        n = C.extract(ct.byref(self.map), ct.c_double(s), p(O), 160, p(A), 160, ct.byref(np_)); O, A = O[:n], A[:np_.value]
        z = Scene(); z.t, z.s, z.v, z.u, z.q = t, s, self.v, self.u, q; z.energy = self.energy; z.shield = self.shield_left > 0; z.shield_left = self.shield_left; z.moving = self.lock > 5; z.rush = self.v > 1.26 * self.base; z.base = self.base; z.fastv = self.fastv; z.skates = self.skates; z.fast_in = max(0.0, .07 - (t - self.full_t)) if self.full_t else None; z.fast_left = max(0.0, 5.0 - (t - self.fast_t)) if self.fast_t else None
        full = lambda o: o[0] == 1 or (o[0] == 0 and o[1] < -.85 and o[2] > .85 and o[4] - o[3] < 1.0)          # nothing solid spans the whole road: that is a rail
        z.rails = [(float(o[3] + s), float(o[4] + s)) for o in O if full(o)]; solid = [[float(o[1]), float(o[2]), float(o[3] + s), float(o[0])] for o in O if not full(o) and not (o[5] > .5 and o[2] - o[1] < .5) and not (o[6] > .5 and o[2] - o[1] < .34)]
        self.saws(im, w, h, t, z); self.burners(im, w, h, t, z, A); self.pickups(im, t, z, A)
        # flames, blades and gold things can look white in the middle: what they explain is no wall
        def mine(o):
            for f in z.fires:
                if f[1] - 6.8 < o[2] < f[1] + 6.5 and o[1] - o[0] < .5 and abs((o[0] + o[1]) / 2 - f[0]) < 1.0: return True
            for r in z.saws:
                if r[1] - 1 < o[2] < r[1] + 5 + .1 * (r[1] - s) and o[1] - o[0] < .8: return True
            for k in z.picks:
                if o[1] - o[0] < .42 and abs((o[0] + o[1]) / 2 - k[1]) < .15 and k[2] - 2.5 < o[2] < k[2] + 3: return True
            return False
        z.solid = self.walls(t, [o for o in solid if not mine(o)] + self.behind, z); return z
    # -------------------------------------------------------------- walls, spikes, fences: remembered while he comes closer
    def walls(self, t, new, z):
        s = self.s; new = sorted(([a, b, c + .028 * max(0, c - s - 5), d] for a, b, c, d in new), key=lambda o: o[2]); hid = [o for o in new if o[3] == 2]; new = [o for o in new if o[3] == 0]; one = []
        for o in new:                                             # pieces of one row side by side are one
            m = next((q for q in one if abs(q[2] - o[2]) < 1.3 and min(q[1], o[1]) - max(q[0], o[0]) > -.14), None)
            if m: m[0], m[1], m[2] = min(m[0], o[0]), max(m[1], o[1]), (m[2] + o[2]) / 2
            else: one.append(list(o))
        for o in hid:                                             # the foot is hidden, so the place is rough: the part of the same row that shows it knows better
            m = next((q for q in one if abs(q[2] - o[2]) < 2.6 and -.14 < min(q[1], o[1]) - max(q[0], o[0]) < .12), None)
            if m: m[0], m[1] = min(m[0], o[0]), max(m[1], o[1])
            elif not any(abs(q[2] - o[2]) < 1.5 and min(q[1], o[1]) - max(q[0], o[0]) > 0 for q in one): one.append(o)
        k = 0                                                     # a hidden piece can join two seen ones (he runs in front of the middle of a wall): again one row
        while k < len(one):
            o = one[k]; m = next((q for q in one[:k] if abs(q[2] - o[2]) < 1.3 and min(q[1], o[1]) - max(q[0], o[0]) > -.14), None)
            if m: m[0], m[1], m[2] = min(m[0], o[0]), max(m[1], o[1]), min(m[2], o[2]); del one[k]; k = 0
            else: k += 1
        rail = lambda c: any(r['n'] >= 5 and -1.3 < c - r['s'] < 2.2 + .03 * max(0, r['s'] - s) for r in self.saw.values())      # a saw runs between two bars: the second one is no wall either
        for k in self.wall: k['hit'] = 0
        for o in one:
            if rail(o[2]): continue
            if o[1] - o[0] < .7 and any(k == 0 and n > 6 and o[0] - .05 < u < o[1] + .05 and abs(ps - o[2]) < 1.4 for k, u, ps, n in z.picks): continue
            best = None; bq = .3
            for k in self.wall:
                if abs(k['s'] - o[2]) < 1.5 and not k['hit']:
                    q = (min(k['b'], o[1]) - max(k['a'], o[0])) / (max(k['b'], o[1]) - min(k['a'], o[0]))
                    if q > bq: best, bq = k, q
            if best is None: self.wall.append(dict(a=o[0], b=o[1], s=o[2], n=1, hit=1, h=[1])); continue
            k = best
            if k['n'] >= 8 and o[2] - s < 14:                      # close by, the far half of one row can seem to stand 1-3 m further back (its bar is seen, its feet are not): it still ends where it ended
                for p_ in new:
                    if .8 < p_[2] - o[2] < 3.2 and o[1] < k['b'] - .1 and p_[0] < o[1] + .15 and abs(p_[1] - k['b']) < .09: o[1] = k['b']
                    if .8 < p_[2] - o[2] < 3.2 and o[0] > k['a'] + .1 and p_[1] > o[0] - .15 and abs(p_[0] - k['a']) < .09: o[0] = k['a']
            k['hit'] = 1; k['n'] += 1; g = max(.25, 1 / k['n']) if o[2] - s > 2.5 else 0; k['a'] += g * (o[0] - k['a']); k['b'] += g * (o[1] - k['b']); k['s'] += g * (o[2] - k['s'])
        keep = []
        for k in self.wall:
            if rail(k['s']) and k['s'] - s > 2: continue
            D = k['s'] - s; k['h'] = (k['h'] + [k['hit']])[-10:] if k['n'] > 1 or not k['hit'] else k['h']
            if D < -4 or (D > 3.5 and sum(k['h']) < .3 * len(k['h'])): continue
            keep.append(k)
        self.wall = keep
        # the top bar of a fence (or the flank of an ice block) looks like a second thing 2.5 m behind its feet; a real second row never stands closer than 3.4 m
        # within the width of the feet it is no wall.  Reaching past them it shows how wide the row at the feet really is (some of its feet were missed): the row gets that width, the bar stays too
        # what was found to be a bar has no bar of its own: else the feet of the next row pass for one
        seen = sorted((k for k in keep if k['n'] >= 3), key=lambda k: k['s']); bars, soft = set(), set(); wide = {}
        for q in seen:
            if id(q) in bars or id(q) in soft or q.get('bar', 0) > 2: continue
            for k in seen:
                if not 1.8 < k['s'] - q['s'] < 3.05: continue
                if k['a'] > q['a'] - .1 and k['b'] < q['b'] + .1: bars.add(id(k)); k['bar'] = k.get('bar', 0) + 1
                elif min(k['b'], q['b']) - max(k['a'], q['a']) > -.14 and q['b'] - q['a'] > .3:
                    if min(k['b'], q['b']) - max(k['a'], q['a']) > .5 * (k['b'] - k['a']): soft.add(id(k)); k['bar'] = k.get('bar', 0) + 1
                    a, b = wide.get(id(q), (q['a'], q['b'])); a, b = min(a, k['a']), max(b, k['b'])
                    if a > -.7 or b < .7: wide[id(q)] = (a, b)
        return [[*wide.get(id(k), (k['a'], k['b'])), k['s'], k['s'] + .8] for k in keep if k['n'] >= 3 and id(k) not in bars and (len(k['h']) < 6 or sum(k['h']) >= .45 * len(k['h']) or k['s'] - s < 3.5)]
    # -------------------------------------------------------------- saws: a blade slides along its rail
    def saws(self, im, w, h, t, z):
        self.behind = []; hide = lambda c: next((k for k in self.wall if k['n'] >= 8 and k['b'] - k['a'] > .8 and 1.5 < c - k['s'] < 5.5 + .05 * max(0, c - self.s)), None)
        for a, b in z.rails:
            k = hide(a)
            if k:                                                  # right behind a wide wall its height and the next row make a white line right across: no rail, but whatever shows beside it is a second wall
                self.behind += [[p, q, a, 0] for p, q in ((k['b'], 1.04), (-1.04, k['a'])) if q - p > .25]; continue
            m = (a + b) / 2; k = min((k for k in self.saw if abs(k - m) < 1.8 or abs(self.saw[k]['s'] - a) < 2.6), key=lambda k: abs(self.saw[k]['s'] - a), default=None)
            if k is None: k = m; self.saw[k] = dict(s=a, pts=[], n=0, t=t)
            r = self.saw[k]; r['n'] += 1; r['t'] = t
            if r['n'] < 5 or a - r['s'] < .6: r['s'] += .2 * (a - r['s'])      # a rail is two bars 1.3 m apart, close by they are seen one by one: the second is no rail of its own (a shield beyond it was taken for its blade)
        z.saws = []
        for k in list(self.saw):
            r = self.saw[k]; D = r['s'] - self.s
            if D < -4 or (t - r['t'] > .35 and 9 < D < 50) or (D > 4 and hide(r['s'])): del self.saw[k]; continue
            if 3 < D < 62:
                b = ct.c_float(0); C.base_at(ct.byref(self.map), ct.c_float(D), ct.byref(b)); q = ct.c_float(0); u = C.blade(p(im, U8), w, h, p(self.view), ct.c_float(D), b, ct.byref(q)); r['pts'] = (r['pts'] + [(t, u, q.value * (1 if D < 30 else .5))])[-40:]
            P = [x for x in r['pts'] if x[2] > .22 and t - x[0] < .9]
            if len(P) >= 4:
                T, U, Q = np.array(P).T; T = T - t; b = np.median(U); ok = np.abs(U - b) < .35; T, U, Q = T[ok], U[ok], Q[ok]
                if len(T) >= 4:
                    m, um = (Q * T).sum() / Q.sum(), (Q * U).sum() / Q.sum(); vv = (Q * (T - m) * (U - um)).sum() / ((Q * (T - m) ** 2).sum() + .02 * Q.sum()); r['u'] = (t, um - vv * m, float(np.clip(vv, -.55, .55)))
            if 'u' in r and r['n'] >= 5: z.saws.append((r['u'][1] + r['u'][2] * (t - r['u'][0]), r['s'], r['u'][2]))
        N = {r['s']: r['n'] for r in self.saw.values()}; z.saws = [x for x in z.saws if not any(0 < abs(q[1] - x[1]) < 3 and (N[q[1]], -q[1]) > (N[x[1]], -x[1]) for q in z.saws)]      # real blades never stand closer than 8 m
    # -------------------------------------------------------------- burners: a can that stands still, two jets that turn
    def burners(self, im, w, h, t, z, A):
        s = self.s
        for a in A:
            if a[0] != 1 or a[2] > .22 or a[7] < 4 or abs(a[1]) > 1.05: continue
            if a[4] - a[3] < 1.0: continue
            bat = any(b[0] == 3 and b[8] < 62 and abs(b[1] - a[1]) < .1 and abs(b[3] - a[3]) < 3 for b in A); sh = a[2] > .085 and any(b[0] == 2 and b[2] > .10 and b[5] > .8 * a[5] and abs(b[1] - a[1]) < .06 and abs(b[3] - a[3]) < 1.6 for b in A)
            if bat or (sh and a[8] > 0):                           # a battery's rim, a shield
                for k in [k for k in self.burn if self.burn[k]['lit'] is None and abs(k - a[3] - s) < 4 and abs(self.burn[k]['u'] - a[1]) < .15]:
                    r = self.burn[k]; r['no'] = r.get('no', 0) + 1      # one such picture does not outweigh a can seen many times (a battery close to it, a banner over its flame)
                    if r.get('cans', 0) < 8 or r['no'] >= .25 * r['cans']: del self.burn[k]
                continue
            if a[8] < 45: continue
            m, u = a[3] + s, float(a[1]); k = next((k for k in self.burn if abs(k - m) < 4 and abs(self.burn[k]['u'] - u) < .35), None)
            if k is None:                                            # a burner known only by its flame gives way to its can
                k = None if a[3] < 14 else next((k for k in self.burn if self.burn[k].get('guess') and abs(self.burn[k]['s'] - m) < 6.5 and abs(self.burn[k]['u'] - u) < .9), None)
                if k is not None: self.burn[k].update(u=u, s=m, guess=False)
            if k is None:
                if a[3] < 14: continue
                if a[3] < 36 and any(abs(b['s'] - m) < 6.5 and abs(b['u'] - u) < .9 and b['n'] >= 3 for b in self.burn.values()): continue      # part of a flame: real cans are seen long before they light
                k = m; self.burn[k] = dict(s=m, u=u, n=0, pts=[], lit=None, vis=0, got=0)
            r = self.burn[k]; r['n'] += 1; r['cans'] = r.get('cans', 0) + 1
            if r['n'] < 40 and abs(m - r['s']) < 1.5: r['s'] += .15 * (m - r['s']); r['u'] += .15 * (u - r['u'])
        z.fires = []
        for k in list(self.burn):
            r = self.burn[k]; D = r['s'] - s
            if D < -9: del self.burn[k]; continue
            if 3 < D < 60:
                S = np.empty(36, np.float32); C.fire(p(im, U8), w, h, p(self.view), ct.c_float(D), ct.c_float(r['u']), p(S)); i = int(S.argmax())
                y = 20.7 / (D + 26.5) - .045; cov = any(b[1] - .075 < y < b[3] + .02 for b in self.bx.reshape(-1, 4)); r['cov'] = r.get('cov', 0) + (cov and 8 < D < 34); vis = self.run and 8 < D < 34 and not cov; r['vis'] += vis      # antlers and flames reach above a banner
                if vis and 't38' in r:                       # the gauge or the road's edge may hide one jet: look where they must be by now
                    j = int(round(math.degrees(math.pi - math.pi / 3 * (t - r['t38'])) / 5)); m = max(S[(j + q) % 36] for q in (-2, -1, 0, 1, 2)); r['weak'] = r.get('weak', 0) + (m > .13 and m > 2 * np.median(S))
                if S[i] > .35 and S[i] > 1.35 * np.median(S) and not cov:
                    ph = np.arange(36) * math.pi / 18; W = S ** 4; an = math.atan2((W * np.sin(ph)).sum(), (W * np.cos(ph)).sum()) / 2; r['pts'] = (r['pts'] + [(t, an, D)])[-60:]; r['got'] += vis
                    if r['lit'] is None: r['lit'] = t
            if r['vis'] >= 10 and max(r['got'], r.get('weak', 0)) < .3 * r['vis'] and not r.get('sure'): continue          # it should burn by now and does not: a battery's rim, a sign
            if r['n'] >= 5 and (r['lit'] is not None or D > 28 or r.get('cov', 0) > r['vis'] or r.get('weak', 0) >= 3 or ('t38' in r and r['n'] >= 10 and r['vis'] < 10)): z.fires.append((r['u'], r['s'], self.clock(r, t, D), r['lit']))
    def clock(self, r, t, D):
        """Its angle now. Every burner lights lying across the road when he is 38 m away and turns at 60 degrees a second, so the moment he
        passed that place gives the angle; what is seen of the jets may only correct it a little (banners and icons can look like fire)."""
        w = -math.pi / 3
        if D > 38: return []
        T, S = zip(*self.track); at = r['s'] - 38.0
        if S[0] <= at and S[-1] >= at:
            r['t38'] = float(np.interp(at, S, T)); r['rough'] = r.get('rough', False) or abs(r['t38'] - self.stall_t) < 1.0
        base = math.pi + w * (t - r['t38']) if 't38' in r else None; good = [(tt, a) for tt, a, d in r['pts'] if 7 < d < 32]
        if base is not None: P = [math.remainder(a + w * (t - tt) - base, math.pi) for tt, a in good]; w_, c_ = (.45, .30) if r.get('rough') else (.22, .06); P = [x for x in P if abs(x) < w_]; return [(t, base + (float(np.clip(np.median(P), -c_, c_)) if len(P) >= (2 if r.get('rough') else 4) else 0.0), D)]      # passed during a stall the moment is only roughly known: then the picture counts more
        if len(good) < 3: return []
        x = [2 * (a + w * (t - tt)) for tt, a in good]; m = max(x, key=lambda q: sum(math.cos(q - y) > .9 for y in x)); x = [math.remainder(y - m, 2 * math.pi) for y in x if math.cos(y - m) > .8]; return [(t, (m + float(np.median(x))) / 2, D)]
    # -------------------------------------------------------------- pickups: kind 0 skate, 1 shield, 2 battery, 3 magnet
    def pickups(self, im, t, z, A):
        s = self.s; new = []
        for a in A:
            c, u, hw, d0, d1, n, dm, seen = (float(v) for v in a[:8])
            if c == 3 and a[8] > 62: continue                         # a burner's can is plain orange, a battery is not
            if c == 1 or seen < 3 or d1 < -1 or abs(u) > 1.0: continue
            L = d1 - d0
            if any(abs(b[1] - (d0 + s)) < 5 + .08 * d0 and abs(b[0] - u) < .75 for b in z.fires): continue
            near = any(-1.5 < d0 + s - r[1] < 6 and abs(r[0] - u) < .35 for r in z.saws)
            if c == 0 and .05 < hw < .24 and L > .7 and not near: new.append((0, u, d0 + s, d1 + s))
            elif c == 2 and .09 < hw < .22 and n > 20 and L > 1.2: new.append((1, u, d0 + s, d1 + s))
            elif c == 3 and .02 < hw < .2 and L > .5: new.append((3 if n > 90 + 200 * (d0 < 10) and hw > .09 else 2, u, d0 + s, d1 + s))
        gold = [k for k in new if k[0] == 1]; new = [k for k in new if k[0] != 2 or not any(abs(k[1] - g[1]) < .2 and abs(k[2] - g[2]) < 3 for g in gold)]
        for k in new:
            m = next((q for q in self.pk if abs(q['s'] - k[2]) < 1.6 and abs(q['u'] - k[1]) < .16), None)
            if m is None: self.pk.append(m := dict(s=k[2], u=k[1], n=0, kind=[0, 0, 0, 0], e=k[3], t=t, like=[]))
            m['n'] += 1; m['kind'][k[0]] += 1; a = max(.12, 1 / m['n']); m['s'] += a * (k[2] - m['s']); m['u'] += a * (k[1] - m['u']); m['e'] += a * (k[3] - m['e']); m['t'] = t
        self.pk = [q for q in self.pk if q['s'] > s - 3 and (t - q['t'] < .35 or q['s'] - s < 8)]
        for q in self.pk:
            D = q['s'] - s
            if q['kind'][1] and q['kind'][1] == max(q['kind']):
                if 4 < D < 42 and q['t'] == t: q['like'] = (q['like'] + [like_shield(im, self.view, q['u'], D)])[-15:]
                m = float(np.median(q['like'])) if len(q['like']) >= 3 else 0.0; q['real'] = m > .71
                # golden and no shield: the inner jet of a burner.  Its can stands .47 further out; a banner may hide it, so remember it from here
                if len(q['like']) >= 4 and m < .69 and 9 < D < 31 and self.run:
                    a, b = q['u'] + math.copysign(.47, q['u']), q['s'] + 1.7
                    near = [r for r in self.burn.values() if abs(r['s'] - b) < 6.5 and abs(r['u'] - a) < .9]
                    for r in near: r['n'] = max(5, r['n']); r['lit'] = r['lit'] or t; r['sure'] = True          # its can was seen only a few times before something covered it
                    if abs(a) < 1.05 and not near: self.burn[b] = dict(s=b, u=a, n=5, pts=[], lit=t, vis=0, got=0, guess=True, sure=True)
        RISE = (.03, .065, 0, .03); z.picks = [(kd := int(np.argmax(q['kind'])), q['u'], q['s'] - RISE[kd] * max(0, q['s'] - s - 5), q['n']) for q in self.pk if q['n'] >= 3 and (q['kind'][1] < max(q['kind']) or q.get('real'))]
    def colour(self, d0=-6, d1=72):
        """The map as a picture (far end on top), for looking at it."""
        i0, n = 7 * 1024 * 131, 3 * 1024 * 131; R = np.frombuffer(self.map, np.float32)[i0:i0 + n].reshape(1024, 131, 3)
        return R[np.arange(int((self.s + d1) / .25), int((self.s + d0) / .25), -1) % 1024]
