"""The last word on where to steer. Whatever proposes a target (planner, geometry, imitation, pickups, a
fallback), this plays the next moments through for it before the mouse moves, and refuses it when that ends in
something while another way does not.

What it plays through: the moves already sent have landed (state = where that puts him, time 0 = when a move
sent now arrives), then he answers a target the way the steering loop really drives him (it closes the gap with
time constant STEER_TAU, never faster than the top speed), for COMMIT s; from there the best way anybody could
still take (backward pass over the danger map, at the speed he really has, inside the limits he can reach).
Each is judged with his position wrong by +-POS_ERR and the arrival times wrong by +-T_ERR.
Risk = mean over those errors of the worst danger met.

Candidates: the proposal, hold, the last target that passed, the planner's, the imitation's, a row of other places,
and the same places started later. Nothing here knows a game, a place or a distance."""
import math, os
import numpy as np
F = lambda k, d: float(os.environ.get(k, d))
COMMIT = F('XR_SF_COMMIT', 0.20)     # a target is followed for about this long before a new one can act (picture interval + jitter + a bit)
LOOK = F('XR_SF_LOOK', 0.9)          # how far ahead danger counts, s
POS_ERR = F('XR_SF_POS', 0.06)       # his place is read wrong by about this (App: std 0.061 u)
T_ERR = F('XR_SF_T', 0.05)           # an obstacle comes this much sooner or later than the map says
OK_RISK = F('XR_SF_OK', 0.25)        # a proposal below this passes as it is
GAIN = F('XR_SF_GAIN', 0.12)         # a replacement must be at least this much safer
STEP = 0.025


def togo(Hs, st, kmax, wall):
    """W[k, c]: the least 'worst danger' on any way from column c at moment k to the end of LOOK."""
    n = int((st <= LOOK + 1e-6).sum()); W = np.empty((n, Hs.shape[1])); W[n - 1] = np.maximum(Hs[n - 1], wall)
    for k in range(n - 2, -1, -1):
        m = int(kmax[k]); p = np.pad(W[k + 1], m, constant_values=9.0)
        b = np.lib.stride_tricks.sliding_window_view(p, 2 * m + 1).min(1); W[k] = np.maximum(np.maximum(Hs[k], wall), b)
    return W


class Safety:
    def __init__(self):
        self.last_ok = None; self.n = self.rejected = 0; self.log = None

    def check(self, src, u_prop, u0, Hs, st, hard, vlat, tau, vmax, colu, others=()):
        """src: who proposes u_prop. u0: where he will be when a move sent now arrives. hard: how far out he
        can go (left, right). others: {name: target}. Returns the target to steer to."""
        du = float(colu[1] - colu[0]); nc = len(colu); lo, hi = -hard[0], hard[1]
        u0 = min(hi, max(lo, u0)); Hs = np.asarray(Hs, np.float64); Hs = Hs.copy(); wall = np.where((colu < lo - du) | (colu > hi + du), 2.0, 0.0)
        W = togo(Hs, st, np.maximum(1, np.round(vlat * np.diff(st) / du)).astype(int), wall)
        names, tg, dl = [], [], []
        def add(n, u, d=0.0):
            if u is not None and np.isfinite(u): names.append(n); tg.append(min(hi, max(lo, u))); dl.append(d)
        add(src, u_prop); add('hold', u0); add('last', self.last_ok)
        for n, u in dict(others).items(): add(n, u)
        for u in np.arange(lo, hi + 1e-6, 0.12): add('place', u); add('place', u, 0.1); add('place', u, 0.2)
        for d in (0.05, 0.1, 0.15, 0.2, 0.3): add('later', u_prop, d)
        tg = np.array(tg); dl = np.array(dl); m = int(round(COMMIT / STEP)); long = np.maximum(m, np.round((dl + COMMIT) / STEP).astype(int)); M = int(long.max())
        X = np.empty((len(tg), M + 1)); X[:, 0] = u0; kf = 1 - math.exp(-STEP / max(tau, 1e-3))
        for i in range(M):
            go = (i * STEP >= dl - 1e-9); X[:, i + 1] = X[:, i] + go * np.clip((tg - X[:, i]) * kf, -vmax * STEP, vmax * STEP)
        ts = np.arange(M + 1) * STEP; R = np.zeros(len(tg)); first = np.full(len(tg), np.nan)
        err = [(0, 0), (POS_ERR, 0), (-POS_ERR, 0), (0, T_ERR), (0, -T_ERR)]
        for pe, te in err:
            k = np.clip(np.searchsorted(st, ts + te - 0.5 * STEP), 0, W.shape[0] - 1)
            c = np.clip(np.rint((np.clip(X + pe, lo, hi) - colu[0]) / du).astype(int), 0, nc - 1)
            D = Hs[k[None, :], c]; D = np.where(np.arange(M + 1)[None, :] <= long[:, None], D, 0.0)
            if pe == 0 and te == 0:
                bad = D >= 0.5; first = np.where(bad.any(1), ts[bad.argmax(1)], np.nan)
            e = W[np.minimum(k[long], W.shape[0] - 1), c[np.arange(len(tg)), long]]
            R += np.maximum(D.max(1), np.minimum(e, 1.0)) / len(err)
        self.n += 1; r0 = float(R[0]); b = int(np.argmin(R + 0.02 * np.abs(tg - u_prop) + 0.01 * dl)); out, why, who = float(u_prop), 'ok', src
        if r0 > OK_RISK and R[b] < r0 - GAIN:
            self.rejected += 1; why = 'hit@%.2f' % first[0] if np.isfinite(first[0]) else 'no way on from there'
            who = names[b]; out = float(u0) if dl[b] > 0 else float(tg[b])
        elif r0 > OK_RISK: why = 'risky, nothing safer'
        safe = R <= max(OK_RISK, float(R.min()) + 0.05)
        later = [dl[i] for i in range(len(names)) if (names[i] == 'later' or i == 0) and safe[i]]
        if safe[0] or who != src: self.last_ok = out
        self.log = {'src': src, 'want': round(float(u_prop), 3), 'risk': round(r0, 3), 'why': why, 'take': who, 'u': round(out, 3), 'risk2': round(float(R[b]), 3), 'hit': None if not np.isfinite(first[0]) else round(float(first[0]), 3),
                    'cand': {n: [round(float(tg[i]), 2), round(float(R[i]), 2), None if not np.isfinite(first[i]) else round(float(first[i]), 2)] for i, n in enumerate(names) if n not in ('place', 'later')},
                    'ways': int(sum(safe[i] for i in range(len(names)) if names[i] == 'place' and dl[i] == 0)), 'turn': [min(later), max(later)] if later else None}
        return out
