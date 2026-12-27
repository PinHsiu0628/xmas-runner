"""How late does a mouse move show, and how far does he go for it?  Learned while playing, from this game only.
For every possible delay it keeps a running straight-line fit  seen = k * sent(t - delay) + o ; the delay whose line fits best is the
true one, and how much better it fits than its neighbours says how sure that is.  A quick memory notices changes, a slow one is exact."""
import numpy as np
D = np.arange(.03, .3001, .005)
class Lag:
    def __init__(self, d=.085, sd=.025, taus=(.5, 1.5, 6.0), noise=.02):
        self.d, self.sd, self.k, self.taus, self.noise = d, sd, 1.0, taus, noise; self.d0 = d; self.seen = None; self.hold = -9.0; self.reset()
    def reset(self):
        """A new press: the offset is new, what is known about the delay stays."""
        self.S = np.zeros((len(self.taus), len(D), 6)); self.t = None; self.n = 0; self.odd = 0
    def add(self, t, u, T, C, sure=True):
        """u: where the picture taken at t shows him; T, C: when the mouse was sent where (rising times)."""
        if self.seen is not None and t - self.seen > .085: self.hold = t + .35                  # after a stall pictures and moves arrive in heaps: nothing to learn from that
        self.seen = t
        if t < self.hold: return
        if not sure or len(T) < 2 or t - D[-1] < T[0] or (self.t is not None and t <= self.t): return
        x = C[np.clip(np.searchsorted(T, t - D, 'right') - 1, 0, len(C) - 1)]
        if self.n > 20:                                           # one wild reading (a flame for his coat) is left out, several in a row are not
            s = self.S[-1]; i = int(abs(D - self.d).argmin()); r = u - (self.k * (x[i] - s[i, 1] / s[i, 0]) + s[i, 3] / s[i, 0])
            if abs(r) > .3 and self.odd < 4: self.odd += 1; return
            self.odd = 0
        dt = 0 if self.t is None else t - self.t; self.t = t; self.n += 1
        one = np.stack([np.ones(len(D)), x, x * x, np.full(len(D), u), x * u, np.full(len(D), u * u)], 1)
        for i, tau in enumerate(self.taus): self.S[i] = self.S[i] * np.exp(-dt / tau) + one
        if self.n >= 12: self.solve(dt)
    def solve(self, dt):
        best = []
        for s in self.S:
            n, x, xx, y, xy, yy = s.T; vx, cv, vy = xx - x * x / n, xy - x * y / n, yy - y * y / n; pr = .15 * self.noise ** 2 / .1 ** 2 * 40      # a weak belief that k has not changed
            k = np.clip((cv + pr * self.k) / (vx + pr), .7, 1.4); e = np.maximum(vy - 2 * k * cv + k * k * vx, 0); q = max(self.noise ** 2, e.min() / max(4.0, n[0] - 3)); L = -.5 * (e - e.min()) / q * .5      # pictures close together err together
            p = np.exp(L); p /= p.sum(); m = (p * D).sum(); best.append((m, max(.0015, np.sqrt((p * (D - m) ** 2).sum())), float(np.interp(m, D, k)), vx.min()))
        self.sd = min(.03, np.hypot(self.sd, .006 * np.sqrt(dt)))  # it may drift
        b = best[-1]; m, s = b[:2]
        for i in range(len(best) - 2, -1, -1):                    # a shorter memory clearly says something else: it has changed, so the old pictures only mislead
            c = best[i]
            if c[1] < .010 and abs(c[0] - m) > max(.007, 2.5 * np.hypot(c[1], s)): m, s = c[:2]; self.S[i + 1:] = self.S[i]
        if s < .03:
            if abs(m - self.d) > 2.5 * np.hypot(s, self.sd): self.sd = min(.03, max(self.sd, abs(m - self.d)))
            g = min(.6, self.sd ** 2 / (self.sd ** 2 + s * s)); self.d += g * (m - self.d); self.sd = max(.002, s if g > .5 else 0, np.sqrt(1 - g) * self.sd)
        if b[3] > .3: self.k += .06 * (b[2] - self.k)
class Probe:
    """While the opening shield protects him: wide swings from side to side, which show the delay within a second.  Over in time to be safe again."""
    def __init__(self, amp=.5, hz=.9, stop=1.6): self.amp, self.hz, self.stop, self.t0, self.done = amp, hz, stop, None, False
    def path(self, z, u0, t0, dt, K):
        """A way of swings from u0 on, or None when it is time for the planner."""
        if self.done: return None
        if z.shield_left < self.stop:
            if self.t0 is not None: self.done = True
            return None
        if self.t0 is None: self.t0, self.u = t0, u0; self.way = 1 if u0 <= 0 else -1
        t = t0 - self.t0 + np.arange(K + 1) * dt; g = np.clip(t / .3, 0, 1); return (self.u * (1 - np.clip(t / .5, 0, 1)) + self.way * self.amp * g * np.sin(2 * np.pi * self.hz * t)).astype(np.float32)
