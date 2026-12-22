"""Try the hazard planner offline, much faster than playing: replay recorded runs (collect.py
shards) where the true answer grid says, for every frame, what would hurt where in the next 2 s.
A simulated Santa follows the planner's choices with the AI's own steering law and delay; it
gets hurt when the true grid says so at his position, and picks things up likewise.

    bot/.venv/bin/python bot/hazard/plansim.py --data DIR [DIR ...] [--model bot/hazard/hazard.pt]
        [--grid pred|true] [--set NAME=VALUE ...]

The planner is brain.Brain._plan_hz itself, called on a stand-in for the brain, so what is
measured here is the code that plays. Results: hurts and pickups per km, and the energy balance
per km (+5 per pickup, -10 per hurt, -62.5 for running): above 0 means he can keep going.
"""
import argparse
import os
import sys
import time

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)
sys.path.insert(0, BOT)
import torchdev  # noqa: E402  (bot/torchdev.py: CUDA, else Apple GPU, else CPU)
import brain as B  # noqa: E402
from hazard import net as N  # noqa: E402
from hazard.net import DT, J, K, HazardNet  # noqa: E402
from hazard.train import list_files, load  # noqa: E402

AI_M = 3.4         # metres per AI u (the AI reads the road about this wide: u_AI = 1.48 * x / 5 m in the benchmarks)


class Road:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def xc(self, y):
        return self.b

    def hw(self, y):
        return self.a * AI_M


class Stand:
    """Just enough of a Brain for _plan_hz."""

    def __init__(self, fw, a, b, lat):
        self.size = (0, fw, 1)
        self.santa = type('S', (), {'yfeet': 0.0})()
        self.road = Road(a, b)
        self.lat = lat
        self.soft, self.hard = [0.8, 0.8], [B.U_MAX - 0.03, B.U_MAX - 0.03]
        self.rate = 22.0
        self.tracks = []
        self.path_prev_hz = None


TTA = N.TTA


def predict(net, D, rows, dev, bs=512):
    out_h = np.zeros((len(rows), K, J), np.float16)
    out_q = np.zeros((len(rows), K, J), np.float16)
    maps = torch.from_numpy(D['maps'])
    with torch.no_grad():
        for i in range(0, len(rows), bs):
            r = torch.from_numpy(rows[i:i + bs])
            x = maps.index_select(0, r.reshape(-1)).view(len(r), -1, D['maps'].shape[2], D['maps'].shape[3])
            x = x.to(dev).float().div_(255.0)
            y = torch.sigmoid(net(x))
            if TTA:
                y = 0.5 * (y + torch.sigmoid(net(x.flip(-1))).flip(-1))
            y = y.cpu().numpy()
            out_h[i:i + bs], out_q[i:i + bs] = y[:, 0], y[:, 1]
    return out_h, out_q


def simulate(D, rows, Hp, Qp, meta, lat=0.06, fps=30.0, tau=None, vmax=None, seed=0, max_frames=None, aim=0.04,
             bias=0.0, lean=0.0):
    """bias: the AI reads Santa this much further out than he is (u); lean: and this much further
    along the way he is moving, per u/s of sideways speed."""
    """Runs every recorded run once. Returns totals."""
    tau = B.STEER_TAU if tau is None else tau
    vmax = B.STEER_VMAX if vmax is None else vmax
    rng = np.random.default_rng(seed)
    seqs = D['seq'][rows[:, 0]]
    tot = {'m': 0.0, 'hurt': 0, 'pick': 0, 'frames': 0}
    order = np.lexsort((D['idx'][rows[:, 0]], seqs))
    rows, Hp, Qp, seqs = rows[order], Hp[order], Qp[order], seqs[order]
    starts = np.flatnonzero(np.r_[True, seqs[1:] != seqs[:-1]])
    ends = np.r_[starts[1:], len(seqs)]
    n_done = 0
    for s0, s1 in zip(starts, ends):
        m0 = meta(rows[s0, 0])
        fw = m0['fw']
        st = Stand(fw, m0['a'], m0['b'], lat)
        px = m0['px']                    # metres
        cmds = []                        # (t_effective, du)
        cmd_u = px / AI_M                # where the commands sent so far will put him
        prev_hit = prev_pick = False
        prev_u = px / AI_M
        t = 0.0
        for i in range(s0, s1):
            r = rows[i, 0]
            if i > s0 and D['idx'][r] != D['idx'][rows[i - 1, 0]] + 1:
                break
            m = meta(r)
            st.road = Road(m['a'], m['b'])
            pw = m['pw']
            Htrue, Qtrue = D['H'][r], D['Q'][r]
            # plan from what the network (or the truth) says now
            u_seen = px / AI_M
            vel = (u_seen - prev_u) / DT if i > s0 else 0.0
            prev_u = u_seen
            err = rng.normal(0, aim) + bias * np.sign(u_seen) + lean * vel
            c_pred = (cmd_u + err + 1.25) / B.DU - 0.5
            energy = 0.6
            target, _ = B.Brain._plan_hz(st, t, energy, c_pred, (Hp[i].astype(np.float32), Qp[i].astype(np.float32), t))
            u_t = float(np.clip(B.COL_U[0] + target * B.DU, -st.hard[0], st.hard[1]))
            # steer at fps for 0.1 s; Santa moves by the commands that have arrived. Every
            # sub-step, the columns he swept are checked against the answer for that moment: row 0
            # of this frame covers 0.05 .. 0.15 s after it, earlier moments are row 0 of the last
            Hprev = D['H'][rows[i - 1, 0]] if i > s0 else Htrue
            a_, b_ = m['a'], m['b']
            n_sub = int(round(DT * fps))
            kf = 1.0 - np.exp(-(1.0 / fps) / tau)
            hit = False
            for k in range(n_sub):
                tk = t + (k + 1) / fps
                du = float(np.clip((u_t - cmd_u) * kf, -vmax / fps, vmax / fps))
                cmd_u += du
                cmds.append((tk + lat, du))
                x0 = px
                while cmds and cmds[0][0] <= tk:
                    px = float(np.clip(px + cmds[0][1] * AI_M, -pw, pw))
                    cmds.pop(0)
                cmd_u = float(np.clip(cmd_u, -pw / AI_M, pw / AI_M))
                row = Htrue[0] if (k + 1) / fps >= 0.05 - 1e-9 else Hprev[0]
                ca = ((a_ * min(x0, px) + b_) * J) / fw - 0.5
                cb = ((a_ * max(x0, px) + b_) * J) / fw - 0.5
                ja, jb = int(np.clip(np.floor(ca + 0.5), 0, J - 1)), int(np.clip(np.floor(cb + 0.5), 0, J - 1))
                if row[ja:jb + 1].any():
                    hit = True
            t += DT
            j = int(np.clip(((a_ * px + b_) * J) / fw - 0.5 + 0.5, 0, J - 1))
            if hit and not prev_hit:
                tot['hurt'] += 1
            prev_hit = hit
            pick = bool(Qtrue[0, j])
            if pick and not prev_pick:
                tot['pick'] += 1
            prev_pick = pick
            tot['m'] += m['v'] * DT
            tot['frames'] += 1
            n_done += 1
            if max_frames and n_done >= max_frames:
                return tot
    return tot


def main():
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', nargs='+', required=True)
    ap.add_argument('--model', nargs='+', default=[os.path.join(HERE, 'hazard.pt')], help='several: averaged')
    ap.add_argument('--offs-rows', default=None, help='use the frames that have this much history (to compare models)')
    ap.add_argument('--grid', default='pred', choices=('pred', 'true'))
    ap.add_argument('--limit', type=int, default=20000)
    ap.add_argument('--lat', type=float, default=0.06)
    ap.add_argument('--set', nargs='*', default=[], help='brain constants to change, e.g. HZ_MARGIN=2')
    ap.add_argument('--sweep', nargs='*', default=[], help='NAME=v1,v2,... tried one at a time from the --set values')
    ap.add_argument('--aim', type=float, default=0.04, help='noise in where the AI thinks Santa is (u)')
    ap.add_argument('--tta', type=int, default=None, help='1/0: average in the mirrored answer (default: as playing)')
    ap.add_argument('--bias', type=float, default=0.0, help='the AI reads Santa this much further out (u)')
    ap.add_argument('--lean', type=float, default=0.0, help='... and this much further along his motion per u/s')
    a = ap.parse_args()
    global TTA
    if a.tta is not None:
        TTA = bool(a.tta)
    for kv in a.set:
        k, v = kv.split('=')
        setattr(B, k, conv(k, v))
    files = list_files(a.data)
    D = load(None, files=files, limit=a.limit)
    metas = {}
    raw = []
    for f in files:
        with np.load(f) as z:
            raw.extend(z['meta'].tolist())
            if len(raw) >= len(D['seq']):
                break

    def meta(r):
        if r not in metas:
            mm = json.loads(raw[r])
            # the picture width is not stored; it follows from where Santa's body was drawn
            mm['fw'] = mm.get('fw') or fw_of(mm)
            metas[r] = mm
        return metas[r]
    dev = torchdev.pick()
    cks = [torch.load(m, map_location='cpu') for m in a.model]
    offs_m = [tuple(int(o) for o in ck.get('offs', (0, 1, 2, 4))) for ck in cks]
    offs = tuple(sorted(set(o for om in offs_m for o in om)))
    if a.offs_rows:
        offs = tuple(sorted(set(offs) | set(int(o) for o in a.offs_rows.split(','))))
    from hazard import train as T
    T.OFFS_RUN = offs
    rows = T.samples(D, offs)[0]
    if a.grid == 'pred':
        t0 = time.time()
        Hp = Qp = None
        for ck, om in zip(cks, offs_m):
            net = HazardNet(n_frames=len(om), ch=tuple(ck.get('ch', (32, 48, 64, 96, 128))),
                            hidden=int(ck.get('hidden', 1024)))
            net.load_state_dict(ck['state'])
            net.eval().to(dev)
            h_, q_ = predict(net, D, np.ascontiguousarray(rows[:, [offs.index(o) for o in om]]), dev)
            Hp = h_.astype(np.float32) if Hp is None else Hp + h_
            Qp = q_.astype(np.float32) if Qp is None else Qp + q_
        Hp, Qp = (Hp / len(cks)).astype(np.float16), (Qp / len(cks)).astype(np.float16)
        print(f'predicted {len(rows)} frames in {time.time() - t0:.0f} s', flush=True)
    else:
        Hp, Qp = D['H'][rows[:, 0]].astype(np.float16), D['Q'][rows[:, 0]].astype(np.float16)
    configs = [('base', {})]
    for sw in a.sweep:
        if '+' in sw:                      # A=1+B=2: one setting of several constants together
            cfg = {}
            for kv in sw.split('+'):
                k, v = kv.split('=')
                cfg[k] = conv(k, v)
            configs.append((sw, cfg))
            continue
        k, vs = sw.split('=')
        for v in vs.split(','):
            configs.append((f'{k}={v}', {k: conv(k, v)}))
    base = {k: getattr(B, k) for c in configs for k in c[1]}
    for name, cfg in configs:
        for k, v in base.items():
            setattr(B, k, v)
        for k, v in cfg.items():
            setattr(B, k, v)
        t0 = time.time()
        tot = simulate(D, rows, Hp, Qp, meta, lat=a.lat, aim=a.aim, bias=a.bias, lean=a.lean)
        km = tot['m'] / 1000
        print(json.dumps({'grid': a.grid, 'cfg': name, 'set': a.set, 'km': round(km, 1),
                          'hurt_per_km': round(tot['hurt'] / km, 2), 'pick_per_km': round(tot['pick'] / km, 1),
                          'balance_per_km': round((5 * tot['pick'] - 10 * tot['hurt']) / km - 62.5, 1),
                          'secs': round(time.time() - t0)}), flush=True)


def conv(k, v):
    """A brain constant's new value from text, of the constant's own type (bools as 0/1)."""
    t = type(getattr(B, k))
    return v in ('1', 'true', 'True') if t is bool else t(v)


def fw_of(m):
    # picture width: 72000-pixel pictures keep the window's shape; sx (Santa's x) = a*px + b,
    # and the road centre b sits at the middle of the picture
    return int(round(2 * m['b']))


if __name__ == '__main__':
    main()
