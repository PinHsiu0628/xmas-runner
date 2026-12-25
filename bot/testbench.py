"""Test bench: serves the game with a capture harness and runs the AI on the frames it sends.

The harness gives the AI only pixels (the 3-D view plus the HUD, banners and hit flash, as a
screen capture would show them) and turns the AI's mouse actions into pointer events. Game
state is read separately and only to report how the AI did.

    bot/.venv/bin/python bot/testbench.py [--port 8766]
    then open  http://127.0.0.1:8766/?bot=1        (add &lag=150 to fake extra input delay)
"""
import argparse
import json
import os
import sys
import time
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLES, SAMPLE_TAG = None, 's'
SEG = None                                         # picture-labelling network, with --nn
HAZ = None                                         # hazard network (needs SEG), unless --no-haz
MEM = os.path.join(HERE, 'memory.json')          # shared with play.py: practice here counts there
REC = None                                         # recording of the session, with --record
# BENCH_PAD=top,bottom (pixels): a test of games seen through a browser or a phone's own bars. The
# AI then gets the game with still bars above and below it (the lower one faintly showing the
# game's colour through it, like a see-through toolbar), and its mouse is moved back onto the game
PAD = tuple(int(v) for v in os.environ.get('BENCH_PAD', '0,0').split(','))
# BENCH_GAIN=1.5: a test of a game whose player moves 1.5 times as far for the same drag (another
# game, same window size): every sideways drag is stretched by this much before the game gets it
GAIN = float(os.environ.get('BENCH_GAIN', '1'))
GX0 = [None]                                       # where the last press went down


HASHLOG = os.environ.get('XR_HASHLOG')
PROF = __import__('cProfile').Profile() if os.environ.get('XR_PROFILE') else None


def stretch(acts):
    out = []
    for a in acts:
        if a.get('type') == 'down' and 'x' in a:
            GX0[0] = a['x']
        elif 'x' in a and GX0[0] is not None:
            a = dict(a, x=GX0[0] + GAIN * (a['x'] - GX0[0]))
        out.append(a)
    return out


def pad_frame(frame):
    top, bot = PAD
    h, w = frame.shape[:2]
    out = np.empty((top + h + bot, w, 4), np.uint8)
    out[:top] = (248, 248, 248, 255)
    out[top:top + h] = frame
    if top >= 30:
        out[top // 2 - 6:top // 2 + 6, 24:64] = (20, 20, 20, 255)          # a clock
        out[top // 2 - 5:top // 2 + 5, w - 60:w - 24] = (20, 20, 20, 255)  # a battery
    if bot:
        see = frame[-40:, :, :3].reshape(-1, 3).mean(0)
        out[top + h:] = np.append(0.94 * np.array([236.0, 236, 238]) + 0.06 * see, 255).astype(np.uint8)
        b0 = top + h
        if bot >= 60:
            out[b0 + 14:b0 + 56, 16:w - 16] = (214, 214, 218, 255)            # the address field
            out[b0 + 30:b0 + 40, w // 2 - 70:w // 2 + 70] = (60, 60, 60, 255)  # its text
        if bot >= 120:
            for k in range(5):                                              # the buttons
                cx = int((k + 0.5) * w / 5)
                out[b0 + 80:b0 + 104, cx - 12:cx + 12] = (0, 122, 255, 255)
    return out
OLD_MEM = os.path.join(HERE, 'memory-testbench.json')
sys.path.insert(0, HERE)
if os.environ.get('XR_BRAIN_DIR'):         # an older version of the AI (hist/): its brain.py, everything else as now
    sys.path.insert(0, os.path.join(HERE, os.environ['XR_BRAIN_DIR']))
from brain import Brain  # noqa: E402
if os.environ.get('XR_FAULT_ROAD'):        # "878,887": until so many App metres (in turns) the road is seen as it was in two real App games
    import brain as _B                     # (realdata/horizon_app.py): horizon 1.14 pictures too high, half width x0.93, centre off -0.055
    _FT = [float(v) for v in os.environ['XR_FAULT_ROAD'].split(',')]; _up, _st = _B.RoadModel.update, _B.Brain.step
    def _update(self, Af, h, w):
        if getattr(self, 'true_p', None) is not None: self.p, self.true_p = self.true_p, None
        _up(self, Af, h, w)
        if self.valid: self.yh = (self.p[2] - self.p[0]) / (self.p[1] - self.p[3]); self.fault(h)
    def _fault(self, h):
        if not self.valid or not getattr(self, 'fault_on', False) or getattr(self, 'true_p', None) is not None: return
        y = .7 * h; hw = self.hw(y); c = self.xc(y) - .055 * hw; hw *= .93; yh = -1.14 * h; m = hw / (y - yh)
        self.true_p = self.p; self.p = np.array([c + m * yh, -m, c - m * yh, m]); self.yh = yh; self.version += 1
    def _step(self, frame, t):
        on = self.state == _B.PLAY and BENCH is not None and ((BENCH.cur or {}).get('dist') or 1e9) * 23 / 26 < _FT[((BENCH.cur or {}).get('game') or 0) % len(_FT)]
        if on != getattr(self.road, 'fault_on', False):
            self.road.fault_on = on
            if on and self.size: self.road.fault(self.size[0])
            elif getattr(self.road, 'true_p', None) is not None:
                r = self.road; r.p, r.true_p = r.true_p, None; r.yh = (r.p[2] - r.p[0]) / (r.p[1] - r.p[3]); r.version += 1
        return _st(self, frame, t)
    _B.RoadModel.update, _B.RoadModel.fault, _B.Brain.step = _update, _fault, _step


def log(msg):
    print(time.strftime('%H:%M:%S'), msg, flush=True)
    if REC is not None and BENCH is not None and BENCH.brain.t_prev is not None:
        REC.log(BENCH.brain.t_prev, msg)


class Bench:
    def __init__(self, fresh=False):
        mem = None
        src = MEM if os.path.exists(MEM) else OLD_MEM
        if not fresh and os.path.exists(src):
            try:
                mem = json.load(open(src))
            except (OSError, ValueError):
                mem = None
        self.mem0 = json.dumps(mem)
        self.brain = Brain(memory=mem, log=log, seg=SEG, haz=HAZ)
        self.runs = []
        self.cur = None
        self.ms = []
        self.frames = 0
        self.last = np.zeros((1, 1, 4), np.uint8)
        self.hits = []
        self.upairs = []           # (true x in the game, AI's u) for checking the AI's aim
        self.xpairs = []           # (true picture x of Santa, AI's, his speed m/s, road half width px, true x m)
        self.hz_cnt = {}           # hazard network vs the true answer while playing: band -> tp, fp, fn
        self.rec_left = 0
        self.rec = []
        self.rec_imgs = {}
        self.t_start = time.time()

    def save(self):
        try:
            tmp = MEM + '.tmp'
            json.dump(self.brain.export(), open(tmp, 'w'))
            os.replace(tmp, MEM)
        except OSError:
            pass

    def telemetry(self, d):
        st = d.get('st')
        if st == 'playing':
            if self.cur is None:
                self.cur = {'start': time.time(), 'dist': 0, 'hits': 0, 'cans': 0}
            self.cur['pieces'] = d.get('pieces')
            self.cur['built'], self.cur['course'] = d.get('built'), d.get('course')
            self.cur['missed'] = d.get('missed')
            self.cur['game'] = d.get('game')
            on, dv = self.brain.state == 'play', self.cur.setdefault('drove', [])      # App metres (with &open=1) at which he took over, let go, took over...
            if on != bool(len(dv) % 2): dv.append(round(float(d.get('dist') or 0) * 23 / 26))
            self.cur.update(dist=d.get('dist', 0), hits=d.get('hits', 0), cans=d.get('cans', 0),
                            energy=d.get('en'), gifts=d.get('gifts', 0))
        elif st in ('over', 'dying') and self.cur is not None:
            if d.get('acct'): self.cur['acct'] = d['acct']
            self.cur.update(dist=d.get('dist', self.cur['dist']), hits=d.get('hits', self.cur['hits']),
                            reason=d.get('reason', ''), secs=round(time.time() - self.cur['start'], 1))
            self.runs.append(self.cur)
            self.claim = None
            r = self.cur
            log(f"第 {len(self.runs)} 局結束：{r['dist']:.0f} 公尺，被撞 {r['hits']} 次，吃電池 {r.get('cans', 0)}，"
                f"原因 {r.get('reason', '')}，記憶 {len(self.brain.mem.L)} 筆")
            self.cur = None
            self.save()

    def before_hit(self, h):
        """What the planner thought 0.8-0.1 s before a hit: [[s before, danger it saw at his planned place at that moment, danger it saw at the place he was
        hit, its target u], ...], and which batteries its way led over (chase: s from the hit, u; from the game's own list)."""
        try:
            th, out, ch = h['now'], [], {}; st = np.asarray(self.brain.path_st, float)
            U = np.asarray(sys.modules['brain'].COL_U, float); cans = [(d / max(1.0, h.get('speed') or 26.0), x / h['rw']) for d, x in (h.get('cans') or []) + (h.get('took') or [])]
            for e in self.brain.trace:
                q = th - e[0]
                if not 0.1 <= q <= 0.8 or e[6] is None or not len(e[5]): continue
                g = np.asarray(e[6], float); p = np.asarray(e[5], float); n = min(len(p), len(st), len(g)); ts = st[:n] + e[7]; k = int(np.argmin(np.abs(ts - q))); ks = slice(max(0, k - 1), k + 2)
                at = lambda u: round(float(g[ks, int(np.argmin(np.abs(U - u)))].max()), 2)
                out.append([round(q, 2), at(p[k]), at(h['px'] / h['rw']), round(float(e[2]), 2)])
                for s, u in cans:
                    if 0.0 < q + s < ts[-1] and abs(float(np.interp(q + s, ts, p[:n])) - u) < 0.15: ch[(round(s, 1), round(u, 1))] = ch.get((round(s, 1), round(u, 1)), 0) + 1
            return {'plan': out[::max(1, len(out) // 6)], 'chase': [[*k, v, len(out)] for k, v in ch.items()]}
        except Exception as e: return {'error': repr(e)[:120]}

    def hit(self, h):
        """Explain a hit from the AI's recent decisions: seen too late, judged harmless, planned
        through it, or steered too slowly."""
        th = h['now']
        if self.cur is not None:
            self.cur.setdefault('hit_list', []).append([h['kind'], round(float(self.cur.get('dist', 0))), round(float(h['px']), 2), round(float(h['x']), 2), round(float(h['hw']), 2), [round(float(v), 2) for v in h.get('sh') or []], None if h.get('energy') is None else round(float(h['energy']), 1), self.before_hit(h)])      # then: battery after it, what the AI meant to do
        if ESC:
            import pickle
            with open(f'{ESC}.{os.getpid()}.pkl', 'ab') as hf: pickle.dump({'h': dict(h), 'game': (self.cur or {}).get('game'), 'dist': (self.cur or {}).get('dist'), 'fr': getattr(self, 'esc', [])}, hf)
        u0, u1 = (h['x'] - h['hw']) / h['rw'], (h['x'] + h['hw']) / h['rw']
        tr_ = [e for e in self.brain.trace if th - 2.0 <= e[0] <= th]
        if not tr_:
            log(f"撞到 {h['kind']}（u {u0:+.2f}…{u1:+.2f}）：AI 沒在駕駛")
            return
        if os.environ.get('XR_HITDUMP'):       # every hit's last 2 s of plans, for hitlook.py
            import pickle
            with open(os.environ['XR_HITDUMP'], 'ab') as hf:
                pickle.dump({'ice': getattr(SEG, 'ice', None), 'pics': getattr(self, 'pics', []), 'h': dict(h), 'trace': [tuple(e[:4]) + (e[5], e[6], e[7]) + tuple(e[8:]) for e in tr_], 'fit': np.polyfit(np.array(self.upairs[-600:])[:, 0], np.array(self.upairs[-600:])[:, 1], 1).tolist() if len(self.upairs) > 50 else None}, hf)
        first = None
        pb = None
        for e_ in tr_:
            t, su, tu, rate, tl, path = e_[:6]
            ttc = th - t
            for (tid, r0, r1, a, b, pbad, conf, kind) in tl:
                if not conf or b < u0 - 0.05 or a > u1 + 0.05:
                    continue
                if abs(r0 / max(rate, 1) - ttc) < 0.2 + 0.1 * ttc:
                    if first is None:
                        first = ttc
                    pb = pbad
        def at(dt):
            e = min(tr_, key=lambda e: abs(e[0] - (th - dt)))
            return e
        e5, e2, e0 = at(0.5), at(0.25), at(0.0)
        santa = (h['px'] / h['rw'])
        hzs = []
        if len(self.upairs) > 50:
            # what the hazard network said about that spot, 0.5 s and 0.25 s before (AI u from metres
            # by the running fit of true position against the AI's own reading)
            P_ = np.array(self.upairs[-600:])
            ka, kb = np.polyfit(P_[:, 0], P_[:, 1], 1)
            ua, ub = ka * (h['x'] - h['hw'] - 0.5) + kb, ka * (h['x'] + h['hw'] + 0.5) + kb
            for e_ in (e5, e2):
                if len(e_) > 6 and e_[6] is not None:
                    g, lat_ = e_[6].astype(np.float32), e_[7]
                    k = int(round((th - e_[0] - lat_) / 0.1))
                    ca = int(np.clip((min(ua, ub) + 1.25) / (2.5 / 120), 0, 119))
                    cb = int(np.clip((max(ua, ub) + 1.25) / (2.5 / 120), 0, 119))
                    hzs.append(float(g[max(0, k - 1):min(g.shape[0], k + 2), ca:cb + 1].max()) if 0 <= k < g.shape[0] else -1.0)
        msg = (f"撞到 {h['kind']}（u {u0:+.2f}…{u1:+.2f}）角色 u {santa:+.2f}（AI 以為 {e0[1]:+.2f}）；"
               + (f"網路預測那裡危險：撞前0.5s {hzs[0]:.2f}" + (f"、0.25s {hzs[1]:.2f}" if len(hzs) > 1 else "") if hzs
                  else (f"撞前 {first:.2f}s 確認，危險度 {pb:.2f}" if first is not None else "沒有確認到"))
               + f"；目標 u：撞前0.5s {e5[2]:+.2f}、0.25s {e2[2]:+.2f}；flow {e0[3]:.1f}")
        log(msg)
        # what the planner had in front of him a quarter second before: every confirmed box
        # near his depth, and the path it chose
        boxes = [(round(a, 2), round(b, 2), round(r0, 1), round(r1, 1), round(p_, 2), k_)
                 for (tid, r0, r1, a, b, p_, conf, k_) in e2[4] if conf and r1 > -3 and r0 < 10]
        log(f"    撞前0.25s 的框：{boxes}；路線 {[round(c, 2) for c in e2[5][:12:2]]}")
        self.hits.append(dict(h, first=first, pbad=pb, boxes=boxes))

    def record(self, t, q, truth, frame):
        """One frame of a recording: the truth from the game next to what the AI made of it."""
        b = self.brain
        self.rec_left -= 1
        ent = {'t': t, 'px': float(q.get('px', ['nan'])[0]), 'state': b.state, 'rate': b.rate,
               'truth': json.loads(truth) if truth else None}
        if b.road.valid and b.santa.ok:
            ent['santa_u'] = float(b.road.u_at(b.santa.x, b.santa.yfeet))
            ent['santa_wu'] = float(b.santa_wu)
            tl = []
            for tr in b.tracks:
                e = tr.extents(t)
                tl.append([tr.id, tr.ref + e[0], tr.ref + e[1], float(-1.25 + (e[2] - 0.5) * (2.5 / 120)),
                           float(-1.25 + (e[3] + 0.5) * (2.5 / 120)), tr.pbad, int(tr.conf), tr.kind,
                           round(float(tr.born), 1), int(tr.hits), int(tr.missed), int(bool(tr.static)),
                           [[round(a_ - t, 3), round(float(b_), 1)] for a_, b_ in tr.r0s[-8:]],
                           None if tr.q is None else [round(float(v), 2) for v in tr.q]])
            ent['tracks'] = tl
            ent['path'] = [[int(r), float(-1.25 + c * (2.5 / 120))] for r, c in (b.path or [])[:40]]
            ent['geo'] = {'p': [float(v) for v in b.road.p], 'yh': float(b.road.yh), 'qc': float(b.qc),
                          'dq': float(b.dq), 'yfeet': float(b.santa.yfeet), 'sx': float(b.santa.x),
                          'sw': float(b.santa.w), 'H': float(b.santa.H)}
        fg = getattr(b, 'dbg_fg', None)
        if fg is not None and fg.ndim == 2:
            ent['fg'] = [len(self.rec), int(fg.shape[0]), int(fg.shape[1]), int(b.rb)]
            self.rec_imgs['f%d' % len(self.rec)] = np.packbits(fg)
        if len(self.rec) % 15 == 0:
            ent['img'] = len(self.rec)
            self.rec_imgs[len(self.rec)] = frame[..., :3].copy()
        self.rec.append(ent)

    def hz_check(self, t, hx):
        """The hazard network's answer for this frame against the true one (on the road only)."""
        hp = getattr(self.brain, 'hz_pred', None)
        if hp is None or abs(hp[2] - t) > 1e-6:
            return
        try:
            raw = np.frombuffer(bytes.fromhex(hx), np.uint8)
        except ValueError:
            return
        nb = 20 * 64 // 8
        Ht = np.unpackbits(raw[:nb], bitorder='little').reshape(20, 64).astype(bool)
        ja, jb = int(raw[nb]), int(raw[nb + 1])
        if jb <= ja:
            return
        P = hp[0][:, ja:jb + 1] > 0.5
        T = Ht[:, ja:jb + 1]
        for name, k0, k1 in (('0.1-0.5s', 0, 5), ('0.6-1.0s', 5, 10), ('1.1-2.0s', 10, 20)):
            c = self.hz_cnt.setdefault(name, np.zeros(3))
            p, tt = P[k0:k1], T[k0:k1]
            c += (np.sum(p & tt), np.sum(p & ~tt), np.sum(~p & tt))
        # per row (0.1 s steps ahead): tp, fp, fn, and danger that the network put one or two
        # columns off (fn cells with a predicted danger cell within 2 columns)
        near = np.zeros_like(P)
        for d in (-2, -1, 1, 2):
            near |= np.roll(P, d, axis=1)
        r = np.stack([np.sum(P & T, 1), np.sum(P & ~T, 1), np.sum(~P & T, 1), np.sum(~P & T & near, 1)], 1)
        self.hz_rows = r if getattr(self, 'hz_rows', None) is None else self.hz_rows + r

    def stats(self):
        ms = self.ms[-300:]
        fit = None
        if len(self.upairs) > 50:
            P = np.array(self.upairs)
            a, b0 = np.polyfit(P[:, 0], P[:, 1], 1)
            res = P[:, 1] - (a * P[:, 0] + b0)
            fit = {'u_per_m': round(float(a), 3), 'offset': round(float(b0), 3), 'res_std_u': round(float(res.std()), 3),
                   'res_p95_u': round(float(np.percentile(np.abs(res), 95)), 3), 'n': len(P)}
        xs = None
        if len(self.xpairs) > 50:
            X = np.array(self.xpairs)
            err = (X[:, 1] - X[:, 0]) / X[:, 3]                 # AI minus truth, in AI u
            sgn = np.sign(X[:, 4])                               # outwards positive
            v = X[:, 2]
            k = float(np.polyfit(v, err, 1)[0]) if v.std() > 0.1 else 0.0
            xs = {'mean_u': round(float(err.mean()), 4), 'outward_mean_u': round(float((err * sgn).mean()), 4),
                  'std_u': round(float(err.std()), 4), 'per_mps_u': round(k, 4),
                  'p95_u': round(float(np.percentile(np.abs(err), 95)), 4), 'n': len(X)}
            if X.shape[1] > 6:
                for nm, col in (('raw', 5), ('pred', 6)):
                    e2 = (X[:, col] - X[:, 0]) / X[:, 3]
                    e2 = e2[np.isfinite(e2)]
                    if len(e2) > 50:
                        xs[nm + '_std_u'] = round(float(e2.std()), 4)
                        xs[nm + '_mean_u'] = round(float(e2.mean()), 4)
                        xs[nm + '_p95_u'] = round(float(np.percentile(np.abs(e2 - e2.mean()), 95)), 4)
        hzq = {}
        for name, (tp, fp, fn) in self.hz_cnt.items():
            hzq['iou_' + name] = round(float(tp / max(1, tp + fp + fn)), 3)
            hzq['rec_' + name] = round(float(tp / max(1, tp + fn)), 3)
        return {'runs': self.runs, 'current': self.cur, 'frames': self.frames, 'aim': fit, 'xaim': xs, 'hz_live': hzq,
                'ms_avg': round(float(np.mean(ms)), 2) if ms else None,
                'ms_p95': round(float(np.percentile(ms, 95)), 2) if ms else None,
                'hz_used': getattr(self.brain, 'hz_used', 0), 'hz_missed': getattr(self.brain, 'hz_missed', 0),
                'memory': len(self.brain.mem.L),
                'labels': self.brain.mem.counts(), 'setups': self.brain.setups,
                'learn_log': self.brain.learn_log[-60:]}


BENCH = None
# XR_HZ_ORACLE=1: plan from the game's true danger map instead of the hazard network's (a test of
# the planner and the steering alone; the AI never gets this outside the bench)
ESC = os.environ.get('XR_ESC')
ORACLE = os.environ.get('XR_HZ_ORACLE') == '1'
ORACLE_BLUR = float(os.environ.get('XR_ORACLE_BLUR', 0))
ORACLE_TERR = float(os.environ.get('XR_ORACLE_TERR', 0))   # the true map, but its times wrong by so many s (std, slow wander)
TERR = [0.0, np.random.RandomState(5)]
SANTA_ORACLE = os.environ.get('XR_SANTA_ORACLE') == '1'   # and his true place in the picture


def truth_grid(hx):
    if not hx:
        return None
    try:
        raw = np.frombuffer(bytes.fromhex(hx), np.uint8)
    except ValueError:
        return None
    nb = 20 * 64 // 8
    H = np.unpackbits(raw[:nb], bitorder='little').reshape(20, 64).astype(np.float32)
    if ORACLE_TERR > 0:
        TERR[0] = 0.9 * TERR[0] + 0.436 * TERR[1].normal()
        x = np.clip(np.arange(20) + TERR[0] * ORACLE_TERR / 0.1, 0, 19); i = np.floor(x).astype(int); j = np.minimum(i + 1, 19); f = (x - i)[:, None].astype(np.float32)
        H = H[i] * (1 - f) + H[j] * f
    if ORACLE_BLUR > 0:                      # as unsure as a network: cells next to danger (a column, 0.1 s) are partly dangerous too
        P = np.pad(H, 1, mode='edge')
        near = np.maximum.reduce([P[1:-1, :-2], P[1:-1, 2:], P[:-2, 1:-1], P[2:, 1:-1]])
        H = np.maximum(H, ORACLE_BLUR * near)
    return H


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ('/', '/index.html') and 'bot' in parse_qs(u.query):
            html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
            v = int(os.path.getmtime(os.path.join(HERE, 'harness.js')))
            html = html.replace('</body>', f'<script type="module" src="/bot/harness.js?v={v}"></script>\n</body>')
            body = html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == '/bot/stats':
            return self._json(BENCH.stats())
        if u.path == '/bot/rec':
            BENCH.rec = []
            BENCH.rec_imgs = {}
            BENCH.rec_left = int(parse_qs(u.query).get('n', ['900'])[0])
            return self._json({'ok': True})
        if u.path == '/bot/rec_save':
            out = parse_qs(u.query).get('path', [os.path.join(HERE, 'rec.json')])[0]
            json.dump(BENCH.rec, open(out, 'w'))
            np.savez_compressed(out.replace('.json', '_img.npz'), **{f'i{k}': v for k, v in BENCH.rec_imgs.items()})
            return self._json({'ok': True, 'frames': len(BENCH.rec), 'left': BENCH.rec_left})
        if u.path == '/bot/snaps':
            out = parse_qs(u.query).get('path', [os.path.join(HERE, 'snaps.npz')])[0]
            sn = BENCH.brain.snaps
            np.savez_compressed(out, **{f'A{i}': x['A'] for i, x in enumerate(sn)},
                                meta=json.dumps([{k: v for k, v in x.items() if k != 'A'} for x in sn]))
            return self._json({'ok': True, 'n': len(sn)})
        if u.path == '/bot/dump':
            # what the AI saw last, for offline inspection
            b = BENCH.brain
            out = parse_qs(u.query).get('path', [os.path.join(HERE, 'dump.npz')])[0]
            tracks = []
            for tr in b.tracks:
                if tr.conf:
                    dmin, dmax, cmin, cmax = tr.extents(b.t_prev)
                    tracks.append([tr.ref + dmin, tr.ref + dmax, cmin, cmax, tr.pbad, 1 if tr.kind == 'line' else 0]
                                  + list(getattr(tr, 'why', (0, 0, 0, 0, 0, 0))))
            np.savez_compressed(out, frame=BENCH.last, G=getattr(b, 'dbg_G', np.zeros(1)),
                                fg=getattr(b, 'dbg_fg', np.zeros(1)), gvalid=getattr(b, 'gvalid', np.zeros(1)),
                                rb=b.rb if hasattr(b, 'rb') else 0, tracks=np.array(tracks, np.float32).reshape(-1, 12),
                                path=np.array(b.path or [], np.float32).reshape(-1, 2),
                                cost=getattr(b, 'dbg_cost', np.zeros((1, 1))),
                                reach=np.array(b.soft + b.hard), lat=b.lat, rate=b.rate,
                                mark=getattr(b, 'mark', np.zeros(1)))
            return self._json({'ok': True, 'path': out})
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n) if n else b''
        if u.path == '/bot/frame':
            q = parse_qs(u.query)
            w, h, t = int(q['w'][0]), int(q['h'][0]), float(q['t'][0])
            if len(body) != w * h * 4:
                return self._json({'error': 'size'}, 400)
            frame = np.frombuffer(body, np.uint8).reshape(h, w, 4)
            if PAD != (0, 0):
                frame = pad_frame(frame)
            BENCH.last = frame
            if os.environ.get('XR_HITDUMP'):
                BENCH.pics = getattr(BENCH, 'pics', [])[-29:] + [(t, frame[..., :3].copy())]
            if ORACLE:
                BENCH.brain.hz_oracle = truth_grid(self.headers.get('X-Hz'))
            if SANTA_ORACLE and 'sx' in q:
                BENCH.brain.santa_oracle = float(q['sx'][0])
            ice_as_app(self.headers.get('X-Ice'))
            t0 = time.perf_counter()
            if PROF is not None:
                PROF.enable()
            acts, info = BENCH.brain.step(frame, t)
            if PROF is not None:
                PROF.disable()
                if len(BENCH.ms) == 700:
                    PROF.dump_stats(os.environ['XR_PROFILE'])
            if HASHLOG:      # XR_HASHLOG=file: to find where two runs of the same game part
                import zlib
                with open(HASHLOG, 'a') as hf:
                    hf.write(f"{t:.4f} {zlib.crc32(body):08x} {q.get('px', ['?'])[0]} {BENCH.brain.santa.x:.4f} {acts}\n")
                if len(BENCH.ms) < 40: np.save(f'{HASHLOG}.{len(BENCH.ms)}.npy', frame)
            if PAD != (0, 0):
                acts = [dict(a, y=min(h - 1.0, max(0.0, a['y'] - PAD[0]))) if 'y' in a else a for a in acts]
            if GAIN != 1.0:
                acts = stretch(acts)
            if REC is not None:
                snap = BENCH.brain.snapshot(info)
                snap['acts'] = acts
                cur = BENCH.cur
                if cur and cur.get('energy') is not None:
                    # the real battery (our test game only: 50 = full), to check the AI's reading
                    snap['game_en'] = round(float(cur['energy']) / 50.0, 3)
                REC.frame(frame[..., :3], t, snap)
            if ESC:                                  # the last 2.5 s before every hit, for realdata/esc.py
                b = BENCH.brain; pv = getattr(b, 'path_prev_hz', None)
                BENCH.esc = getattr(BENCH, 'esc', [])[-59:] + [dict(t=t, px=float(q.get('px', [0])[0]), hx=self.headers.get('X-Hz'), truth=self.headers.get('X-Truth'), w=w, lat=b.lat,
                    plan=None if pv is None or pv[0] != t else (np.array(pv[1]), np.array(pv[2])), H=getattr(b, 'hz_grid', None) if getattr(b, 'hz_t', None) == t else None,
                    us=[float(b.road.u_at((j + .5) * w / 64, b.santa.yfeet)) for j in range(64)] if b.road.valid else None, u=float(b.road.u_at(b.santa.x, b.santa.yfeet)) if b.road.valid else None, st=b.state, xs=b.santa.x, sx=float(q.get('sx', [0])[0]))]
            if BENCH.rec_left > 0:
                BENCH.record(t, q, self.headers.get('X-Truth'), frame)
            hx = self.headers.get('X-Hz')
            if hx and BENCH.brain.state == 'play':
                BENCH.hz_check(t, hx)
            if 'px' in q and BENCH.brain.state == 'play' and BENCH.brain.sx_hist and BENCH.brain.sx_hist[-1][0] == t:
                b = BENCH.brain
                BENCH.upairs.append((float(q['px'][0]), float(b.road.u_at(b.santa.x, b.santa.yfeet))))
                BENCH.upairs = BENCH.upairs[-3000:]
                if 'sx' in q and b.size is not None:
                    # picture x: where the AI thinks Santa is vs where his body centre is drawn,
                    # in road half widths (as the AI reads them), with his sideways speed
                    f = b.size[2]
                    hw = max(1.0, b.road.hw(b.santa.yfeet))
                    sx_raw = getattr(b, 'santa_seen_x', None)
                    BENCH.xpairs.append((float(q['sx'][0]) / f, float(b.santa.x), float(q.get('vx', ['0'])[0]), hw,
                                         float(q['px'][0]), float('nan') if sx_raw is None else float(sx_raw),
                                         float(getattr(b, 'santa_pred_x', float('nan')))))
                    BENCH.xpairs = BENCH.xpairs[-6000:]
            BENCH.ms.append((time.perf_counter() - t0) * 1000)
            BENCH.frames += 1
            dbg = BENCH.brain.debug() if q.get('dbg', ['1'])[0] == '1' else {}
            return self._json({'a': acts, 'd': dbg, 'i': {k: v for k, v in info.items() if isinstance(v, (int, float, str, type(None)))}})
        if u.path == '/bot/telemetry':
            try:
                BENCH.telemetry(json.loads(body or b'{}'))
            except ValueError:
                pass
            return self._json({'ok': True})
        if u.path == '/bot/hit':
            try:
                BENCH.hit(json.loads(body or b'{}'))
            except (ValueError, KeyError) as e:
                log(f'hit report error {e!r}')
            return self._json({'ok': True})
        if u.path == '/bot/sample':
            # a labelled picture from data mode (?data=1): RGBA frame, then one class byte per pixel
            q = parse_qs(u.query)
            w, h = int(q['w'][0]), int(q['h'][0])
            if not SAMPLES or len(body) != w * h * 5:
                return self._json({'error': 'size or no --samples'}, 400)
            from PIL import Image
            rgb = np.frombuffer(body[:w * h * 4], np.uint8).reshape(h, w, 4)[..., :3]
            lab = np.frombuffer(body[w * h * 4:], np.uint8).reshape(h, w)
            BENCH.nsample = getattr(BENCH, 'nsample', 0) + 1
            name = f'{SAMPLE_TAG}_{BENCH.nsample:06d}'
            Image.fromarray(rgb).save(os.path.join(SAMPLES, name + '.png'), compress_level=3)
            Image.fromarray(lab).save(os.path.join(SAMPLES, name + '_l.png'), compress_level=3)
            with open(os.path.join(SAMPLES, 'index.jsonl'), 'a') as f:
                f.write(json.dumps({'n': name, 'w': w, 'h': h, 'skin': q.get('skin', [''])[0], 'st': q.get('st', [''])[0],
                                    'sh': q.get('sh', ['0'])[0], 'obs': int((lab == 1).sum()), 'pick': int((lab == 2).sum()),
                                    'pl': int((lab == 3).sum())}) + '\n')
            return self._json({'ok': True, 'n': BENCH.nsample})
        if u.path == '/bot/reset':
            BENCH.save()
            BENCH.cur = None                 # a page loaded again plays its game from the start
            np.random.seed(0)                # the road finder draws at random: the same numbers every game
            # XR_MEM_FIXED=1: every game starts with the same memory, not with what this worker's earlier games left
            BENCH.brain = Brain(memory=json.loads(BENCH.mem0) if os.environ.get('XR_MEM_FIXED') == '1' else BENCH.brain.export(), log=log, seg=SEG, haz=HAZ)
            return self._json(dict({'ok': True}, **(next_game() if 'next=1' in u.query else {})))
        self.send_error(404)


def ice_as_app(boxes):
    """The picture network takes the bench's drawing of an ice block for a blue pickup, but reads the
    App's own right (12/24: every one looked at on 3 recordings, realdata). So that the bench tests what
    happens in the App, 'pickup' counts as 'obstacle' where the game says an ice block stands. Only in
    this bench; XR_ICE_RAW=1 switches it off."""
    if SEG is None or os.environ.get('XR_ICE_RAW') == '1':
        return
    if not hasattr(SEG, 'run_raw'):
        SEG.run_raw = SEG.run
        def run(rgb):
            P, sy, sx = SEG.run_raw(rgb)
            for x0, y0, x1, y1 in SEG.ice:
                a, b = max(0, int((y0 + PAD[0]) * sy)), max(0, int((y1 + PAD[0]) * sy) + 1)
                c, d = max(0, int(x0 * sx)), max(0, int(x1 * sx) + 1)
                P[a:b, c:d, 1] += P[a:b, c:d, 2]
                P[a:b, c:d, 2] = 0
            return P, sy, sx
        SEG.run = run
    SEG.ice = json.loads(boxes or '[]')


def next_game():
    """XR_GAMES=folder:N  several benches share games 1..N: each takes the next one nobody has."""
    g = os.environ.get('XR_GAMES')
    if not g:
        return {}
    if getattr(BENCH, 'claim', None):          # the page was loaded again before that game ended
        return {'game': BENCH.claim}
    d, n = g.rsplit(':', 1)
    for i in range(1, int(n) + 1):
        try:
            os.close(os.open(os.path.join(d, str(i)), os.O_CREAT | os.O_EXCL))
            BENCH.claim = i
            return {'game': i}
        except FileExistsError:
            pass
    BENCH.no_more = True
    return {'done': True}


def main():
    global BENCH
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8766)
    ap.add_argument('--fresh', action='store_true', help='start without the saved memory')
    ap.add_argument('--memory', default=None, help='memory file to read and write (default bot/memory.json)')
    ap.add_argument('--samples', default=None, help='folder for labelled pictures from data mode (?data=1)')
    ap.add_argument('--nn', default=None, help='network file (default bot/vision/seg.pt, used when it exists)')
    ap.add_argument('--no-nn', action='store_true', help='see with the hand-written rules only')
    ap.add_argument('--haz', default=None, help='hazard network file (default bot/hazard/hazard.pt, used when it exists)')
    ap.add_argument('--no-haz', action='store_true', help='plan from the tracked boxes, not the hazard network')
    ap.add_argument('--record', default=None, help='folder to record the session in (video + what the AI made '
                                                   'of each picture, as play.py does; see bot/replay.py)')
    ap.add_argument('--minutes', type=float, default=0, help='stop by itself after this long (0: never)')
    ap.add_argument('--stats-out', default=None, help='write the final stats (runs, hits) to this JSON file on exit')
    a = ap.parse_args()
    if not a.no_nn:
        global SEG
        try:
            from vision.seg import Seg, DEFAULT
            path = a.nn or os.environ.get('XR_SEG_PT') or DEFAULT
            if os.path.exists(path):
                SEG = Seg(path)
                log(f'用神經網路看畫面：{SEG.path}（{SEG.dev}）')
        except ImportError:
            log('沒有安裝 PyTorch，改用手寫規則看畫面')
    if SEG is not None and not a.no_haz:
        global HAZ
        from hazard.net import Hazard, DEFAULT as HZ_DEFAULT
        hp = a.haz or os.environ.get('XR_HAZ_PT') or HZ_DEFAULT
        if os.path.exists(hp):
            HAZ = Hazard(hp)
            log(f'用危險預測網路規劃路線：{hp}')
    if a.samples:
        global SAMPLES, SAMPLE_TAG
        SAMPLES = os.path.abspath(a.samples)
        os.makedirs(SAMPLES, exist_ok=True)
        SAMPLE_TAG = f'p{a.port}_{int(time.time()) % 100000}'
    if a.memory:
        global MEM
        MEM = os.path.abspath(a.memory)
    BENCH = Bench(fresh=a.fresh)
    if a.record:
        global REC
        from recorder import Recorder
        REC = Recorder(os.path.abspath(a.record), log=log, info={'testbench': a.port})
        log(f'錄影存在 {REC.folder}')
    # stopped from outside (kill, closing the window): save what was learnt first
    import signal
    def _stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _stop)
    if hasattr(signal, 'SIGHUP'):
        signal.signal(signal.SIGHUP, _stop)
    # a page asks for its dozen files all at once: with the default queue of 5 waiting connections
    # macOS turns the rest away, and the page never starts (headless.py then reloads it)
    HTTPServer.request_queue_size = 128
    srv = HTTPServer(('127.0.0.1', a.port), Handler)
    log(f'測試台已啟動：http://127.0.0.1:{a.port}/?bot=1')
    if a.minutes > 0:
        import threading
        threading.Timer(a.minutes * 60, srv.shutdown).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        BENCH.save()
        if a.stats_out:
            st = BENCH.stats()
            st = {k: st[k] for k in ('runs', 'current', 'frames', 'ms_avg', 'aim', 'xaim')}
            st['dt_avg'] = getattr(BENCH.brain, 'dt_avg', None)
            st['hz_live'] = BENCH.stats().get('hz_live')
            hr = getattr(BENCH, 'hz_rows', None)
            st['hz_rows'] = None if hr is None else hr.tolist()
            st['hits'] = [{k: v for k, v in h.items() if k in ('kind', 'now', 'x', 'hw', 'px')} for h in BENCH.hits]
            with open(a.stats_out, 'w', encoding='utf-8') as f:
                json.dump(st, f, ensure_ascii=False, default=float)
        if REC is not None:
            REC.close()
            log(f'錄影存好了：{REC.folder}（{REC.size_mb():.0f} MB）')


if __name__ == '__main__':
    main()
