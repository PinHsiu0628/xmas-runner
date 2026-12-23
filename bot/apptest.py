#!/usr/bin/env python3
"""回歸測試：用真實 App 的錄影檢查 AI 每一張畫面的決定（開迴路）。

做的事，對 apptest_cases.json 列的每段錄影：
  1. 把錄影一張張餵給 AI，同時把真實發生的事也餵進去：當時真的送出的滑鼠移動、當時的延遲和
     比例、當時的狀態。所以 AI 對「角色現在在哪、指令生效後會在哪」的判斷和實機一樣。
     AI 這次想做的動作只記下來，不會送出：影片裡的遊戲不會因此改變。
  2. 事後回看，找出障礙物真正在什麼時候、在哪幾欄碰到角色的腳的高度：每個障礙物的底部
     在道路格子上一張張往下追，追到碰到腳為止（被角色擋住看不到的，用它自己的速度往下推）。
  3. 每張畫面都拿 AI 的決定跟這個「事後的真相」比：
       - 指令：照 AI 這張畫面要去的位置走（含轉向的速度限制），0.5 秒內會不會撞到東西；
         如果撞到，而原地不動不會撞，或有別條路不會撞，就算一次「危險指令」。
       - 原地不動 0.8 秒會不會撞；有沒有任何一條來得及的路完全不撞。
  4. 每次真的被撞（cases 檔裡的時間）的前 1.2 秒，一張張列出來。
  5. 每個危險指令，再看 AI 自己的危險地圖在「它會撞到的那個時間、那幾欄」標了多少：
     ≥0.5 是看到了還開進去（規劃的錯），<0.2 是根本沒看到（看畫面／預測的錯）。
  死掉後 Revive 視窗蓋住路面，那之後不算（cases 檔的 end）。

注意：這是開迴路測試。AI 換了指令，真實遊戲後面的畫面也會跟著變，這裡看不到；所以不能拿
這裡的結果當成實機能跑多遠，只能回答「同樣的局面，AI 還會不會下同樣的危險指令」。
「真相」來自看畫面的網路，它沒看到的東西（例如部分鏤空柵欄）這裡也沒有。

  .venv/bin/python apptest.py                                   # 現在的 brain.py
  .venv/bin/python apptest.py --brain backups/brain-20261222-before-plan-fix.py --tag base
  .venv/bin/python apptest.py --set XR_HZ_TDIL=0 --tag notdil   # 換設定
報告寫在 apptest_out/<tag>.txt，摘要也印在畫面上。
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import pickle
import subprocess
import sys
import warnings

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
warnings.filterwarnings('ignore')

CASES = os.path.join(HERE, 'apptest_cases.json')
CACHE = os.path.join(HERE, '.apptest_cache')
OUT = os.path.join(HERE, 'apptest_out')

# how the truth is judged
CONTACT_BEFORE = 0.04     # an obstacle touches him from this long before its foot reaches his feet...
CONTACT_AFTER = 0.12      # ... to this long after (thin things; tall ones are not known to be deeper)
BODY = 0.8                # his body for hits: this share of the drawn width
V_SIDE = 3.0              # how fast he can surely go sideways (road half-widths per second; measured p98 2.8-3.4)
COMMIT = 0.2              # a command decides where he goes for about this long (the next one arrives a frame plus the delay later)
CMD_H = 0.5               # a command is judged over this long after it takes effect
HOLD_H = 0.8              # staying put is judged over this long
DT_FINE = 0.025
LINES = os.environ.get('APPTEST_LINES', '1') == '1'   # 0: the truth keeps lines across the road as obstacles (as before)


def find_ffmpeg():
    for p in ('/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg', '/usr/bin/ffmpeg'):
        if os.path.exists(p):
            return p
    import shutil
    if shutil.which('ffmpeg'):
        return 'ffmpeg'
    try:  # the copy that comes with the imageio-ffmpeg package (used on Windows)
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return 'ffmpeg'


def load_brain(path, env):
    for k, v in env.items():
        os.environ[k] = str(v)
    name = 'brain_t_' + hashlib.md5((path + json.dumps(env, sort_keys=True)).encode()).hexdigest()[:10]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------------------- replay
def collect(folder, B):
    """Faithful open-loop replay: per frame, what the brain saw and wanted."""
    from replay import load
    from vision.seg import Seg
    from hazard.net import Hazard, DEFAULT as HZ
    info, ents, logs = load(folder)
    v = info['videos'][0]
    W, H = v['w'], v['h']
    T0 = ents[0]['t']
    frames = {}
    for e in ents:
        if e.get('vf') == 1:
            frames.setdefault(e['v'], e)
    np.random.seed(0)
    from vision.seg import DEFAULT as SEG_DEFAULT
    b = B.Brain(memory=None, log=lambda m: None, learn=False, seg=Seg(os.environ.get('SEG_PT') or SEG_DEFAULT), haz=Hazard(os.environ.get('HZ_PT', HZ)))
    grab = {}

    def hook(name):
        orig = getattr(b, name)

        def plan(t, energy, c_now, hz):
            grab['c_now'] = float(c_now)
            return orig(t, energy, c_now, hz)
        setattr(b, name, plan)
    for name in ('_plan_hz', '_plan_hz2'):
        if hasattr(b, name):
            hook(name)
    orig_move = b._move

    def move(acts, t, dx):
        grab['dx'] = float(dx)
        return orig_move(acts, t, dx)
    b._move = move
    dec = subprocess.Popen([find_ffmpeg(), '-hide_banner', '-loglevel', 'quiet', '-i',
                            os.path.join(folder, v['file']), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    rows = []
    cmds = []
    prev_mouse = None
    prev_rec = None
    k = 0
    while True:
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        e = frames.get(k)
        k += 1
        if e is None:
            continue
        t = e['t']
        fr = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        f = e.get('scale') or 2
        # a person's game recorded with play.py --watch: the AI only looked; judge it as if it drove
        rec_play = e.get('state') == 'play' or bool(e.get('watch'))
        if prev_rec is not None and prev_rec.get('state') == 'play':
            b.lat = float(prev_rec.get('lat', b.lat))
            b.gain = float(prev_rec.get('gain', b.gain))
            b.g_cal = b.gain
            b.calibrated = True
        b.cmds = [c for c in cmds if t - c[0] < 1.6]
        if prev_mouse is not None and b.size is not None:
            ox, oy = b.view.off()
            b.mouse = [prev_mouse[0] / f - ox, prev_mouse[1] / f - oy]
            b.pressed = True
        if rec_play and b.state != B.PLAY and b.santa.ok and b.road.valid:
            b.calibrated = True
            b._start_play(t, '')
        if b.mouse is None and b.size is not None:
            m0 = e.get('mouse')
            b.mouse = [m0[0] / f, m0[1] / f] if m0 else [float(b.santa.x or 0), float(b.santa.yfeet or 0)]
            b.pressed = True
        b.safe = False
        grab.clear()
        b.step(fr, t)
        row = {'t': t - T0, 'v': e['v'], 'rec_state': e.get('state'), 'state': b.state,
               'rec_u': e.get('u'), 'rec_tu': e.get('tu'), 'rec_pu': e.get('pu'), 'rec_lat': e.get('lat'),
               'rec_gain': e.get('gain'),
               'energy': (float(b.bar.level) if getattr(b.bar, 'found', False) and b.bar.level is not None else None)}
        if b.santa.ok and b.road.valid and b.size is not None and b.seg_g is not None:
            yf = b.santa.yfeet
            S = b.seg_g
            row.update(sx=float(b.santa.x), yf=float(yf), sw=float(b.santa.w), xc=float(b.road.xc(yf)),
                       hw=float(b.road.hw(yf)), rb=int(b.rb), rate=float(b.rate), rate_ok=int(b.rate_ok),
                       u=float(b.road.u_at(b.santa.x, yf)), lat=float(b.lat), gain=float(b.gain),
                       ob=(np.clip(S[..., 1], 0, 1) * 255).astype(np.uint8),
                       pl=(np.clip(S[..., 3], 0, 1) * 255).astype(np.uint8), gvalid=b.gvalid.copy(),
                       line=(line_rows(b.dbg_G, b.gvalid, B.COL_U) if getattr(b, 'dbg_G', None) is not None
                             and b.dbg_G.shape[:2] == b.gvalid.shape else None))
            if b.state == B.PLAY and b.trace and b.trace[-1][0] == t and 'c_now' in grab:
                tr = b.trace[-1]
                row['tu'] = float(tr[2])
                row['pu'] = [float(x) for x in tr[5][:24]]
                row['c_now'] = grab['c_now']
                row['hz'] = None if tr[6] is None else np.asarray(tr[6], np.float16)
                row['dx'] = grab.get('dx', 0.0)
                st = getattr(b, 'path_st', None)
                row['pst'] = None if st is None else [float(x) for x in st[:len(row['pu'])]]
        rows.append(row)
        m = e.get('mouse')
        if rec_play and m is not None and prev_mouse is not None:
            if not any(a.get('type') in ('up', 'down') for a in (e.get('acts') or [])):
                dx = (m[0] - prev_mouse[0]) / f
                if abs(dx) > 1e-6:
                    cmds.append((t, dx))
        if m is not None and rec_play:
            prev_mouse = m
        elif not rec_play:
            prev_mouse = None
            cmds = []
        prev_rec = e
        b.cmds = []
    dec.kill()
    return {'folder': folder, 'rows': rows, 'NC': int(B.NC), 'DU': float(B.DU), 'U0': float(B.COL_U[0])}


def collect_cached(folder, brain_path, env):
    os.makedirs(CACHE, exist_ok=True)
    h = hashlib.md5()
    h.update(open(brain_path, 'rb').read())
    h.update(json.dumps(env, sort_keys=True).encode())
    h.update(b'rows-v2-lines')      # what a row holds changed: rows from before are not reused
    for p in (os.environ.get('SEG_PT') or os.path.join(HERE, 'vision', 'seg.pt'), os.environ.get('HZ_PT') or os.path.join(HERE, 'hazard', 'hazard.pt')):
        st = os.stat(p)
        h.update(f'{p}{st.st_size}{st.st_mtime}'.encode())
    fn = os.path.join(CACHE, os.path.basename(folder) + '_' + h.hexdigest()[:12] + '.pkl')
    if os.path.exists(fn):
        try:
            return pickle.load(open(fn, 'rb'))
        except (EOFError, pickle.UnpicklingError):
            pass    # half written by a run that was stopped: work it out again
    B = load_brain(brain_path, env)
    d = collect(folder, B)
    # several runs at once may want the same file: each writes its own copy and swaps it in whole
    tmp = f'{fn}.{os.getpid()}.tmp'
    pickle.dump(d, open(tmp, 'wb'))
    os.replace(tmp, fn)
    return d


# ---------------------------------------------------------------------------------------- truth
def obstacle_mask(r):
    m = (r['ob'] > 127) & (r['pl'] < 77) & r['gvalid']
    nb = np.zeros_like(m)
    nb[1:] |= m[:-1]
    nb[:-1] |= m[1:]
    nb[:, 1:] |= m[:, :-1]
    nb[:, :-1] |= m[:, 1:]
    m = m & nb
    # a thin line across the whole road (a rail) is run over: he can only move sideways, so it
    # can't be a wall (checked on a person's game: running over the rails cost no battery)
    if LINES and r.get('line') is not None:
        m = drop_lines(m, np.asarray(r['line'], bool))
    return m


def line_rows(G, gvalid, col_u, c=14.0, frac=0.6):
    """Rows of the road grid with a thin line across most of the road (a rail): a row much
    brighter or darker than the rows a few above and below it, over most of the width."""
    L = G @ np.array([0.299, 0.587, 0.114], np.float32)
    R = L.shape[0]
    k = 4
    pad = np.pad(L, ((k, k), (0, 0)), mode='edge')
    bg = np.median(np.stack([pad[k + d:k + d + R] for d in (-4, -3, 3, 4)]), 0)
    dif = L - bg
    cols = np.abs(col_u) < 0.9
    ok = gvalid[:, cols]
    up = ((dif[:, cols] > c) & ok).sum(1)
    dn = ((dif[:, cols] < -c) & ok).sum(1)
    need = frac * cols.sum()
    return (ok.sum(1) >= 0.8 * cols.sum()) & ((up >= need) | (dn >= need))


def drop_lines(m, lr, min_w=15):
    """m without wide flat pieces of a line across the road: on line rows (grown by a row
    either way), a piece at least min_w columns wide that stays inside the line's band. A
    narrower piece, or one that sticks up beyond the band (a saw on a rail), is kept."""
    band = lr.copy()
    band[1:] |= lr[:-1]
    band[:-1] |= lr[1:]
    if not band.any():
        return m
    out = m.copy()
    H, W = m.shape
    pad = np.zeros((H, W + 2), np.int8)
    pad[:, 1:-1] = m
    d = np.diff(pad, axis=1)
    rs, cs = np.nonzero(d == 1)
    _, ce = np.nonzero(d == -1)
    n = len(rs)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for i in range(n):
        for j in range(i + 1, n):
            if rs[j] > rs[i] + 1:
                break
            if rs[j] == rs[i] + 1 and cs[j] <= ce[i] and cs[i] <= ce[j]:
                parent[find(j)] = find(i)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    for idx in groups.values():
        rr = rs[idx]
        if not band[rr].all() or int(ce[idx].max() - cs[idx].min()) < min_w:
            continue
        for i in idx:
            out[rs[i], cs[i]:ce[i]] = False
    return out


def truth_events(d, near=45):
    """[(column, time its foot reaches his feet, how: 'seen'|'pushed')] with hindsight."""
    NC = d['NC']
    active = [[] for _ in range(NC)]     # per column: tracks [list of (t, i)]
    done = []
    rows = [r for r in d['rows'] if 'ob' in r]

    def close(tr):
        pts = tr
        if len(pts) < 3:
            return
        ts = np.array([p[0] for p in pts])
        iv = np.array([p[1] for p in pts], float)
        if ts[-1] - ts[0] < 0.08:
            return
        hit = np.flatnonzero(iv <= 0)
        if len(hit):
            j = hit[0]
            if j == 0:
                return
            t0, i0, t1, i1 = ts[j - 1], iv[j - 1], ts[j], iv[j]
            T = t0 + (t1 - t0) * (i0 / max(1e-6, i0 - i1))
            return ('seen', T)
        if iv[-1] > 14:
            return
        sel = slice(max(0, len(ts) - 8), len(ts))
        A = np.vstack([ts[sel], np.ones(len(ts[sel]))]).T
        sl, ic = np.linalg.lstsq(A, iv[sel], rcond=None)[0]
        if sl > -3.0:            # not coming closer at a road's speed: not an obstacle on the road
            return
        T = -ic / sl
        if T - ts[-1] > 1.0:
            return
        return ('pushed', T)

    for r in rows:
        t = r['t']
        rb = r['rb']
        M = obstacle_mask(r)
        sub = M[rb - 3: rb + near]
        st = sub.copy()
        st[1:] &= ~sub[:-1]
        rate = max(3.0, r['rate'])
        for c in range(NC):
            bases = [i - 3 for i in np.flatnonzero(st[:, c])]
            keep = []
            used = set()
            for tr in active[c]:
                lt, li = tr[-1]
                pred = li - rate * (t - lt)
                best, bd = None, 2.6
                for bi in bases:
                    if bi in used:
                        continue
                    dd = abs(bi - pred)
                    if dd < bd:
                        best, bd = bi, dd
                if best is not None:
                    tr.append((t, best))
                    used.add(best)
                    keep.append(tr)
                elif t - lt <= 0.16 and pred > -3:
                    keep.append(tr)
                else:
                    res = close(tr)
                    if res:
                        done.append((c, res[1], res[0]))
            for bi in bases:
                if bi not in used and bi >= 2:
                    keep.append([(t, bi)])
            # a track whose foot went past his feet is finished
            still = []
            for tr in keep:
                if tr[-1][1] < -2:
                    res = close(tr)
                    if res:
                        done.append((c, res[1], res[0]))
                else:
                    still.append(tr)
            active[c] = still
    for c in range(NC):
        for tr in active[c]:
            res = close(tr)
            if res:
                done.append((c, res[1], res[0]))
    return done


class Truth:
    def __init__(self, d, events):
        self.NC = d['NC']
        self.DU = d['DU']
        self.U0 = d['U0']
        self.ev = events
        self.by_c = [[] for _ in range(self.NC)]
        for c, T, how in events:
            self.by_c[c].append(T)
        self.T = [np.array(sorted(x)) for x in self.by_c]

    def occupied(self, tau):
        """bool per column: is an obstacle at his feet' depth at time tau"""
        o = np.zeros(self.NC, bool)
        for c in range(self.NC):
            a = self.T[c]
            if len(a):
                o[c] = bool(np.any((a - CONTACT_BEFORE <= tau) & (tau <= a + CONTACT_AFTER)))
        return o

    def col(self, u):
        return (u - self.U0) / self.DU


def body_cols(r, DU):
    return max(1.0, 0.5 * BODY * r['sw'] / max(4.0, r['hw']) / DU)


def blocked(occ, c, half):
    lo = max(0, int(math.floor(c - half)))
    hi = min(len(occ) - 1, int(math.ceil(c + half)))
    return bool(occ[lo:hi + 1].any()) if hi >= lo else False


def first_hit(truth, t_start, path_fn, H, half):
    m = int(round(H / DT_FINE))
    for i in range(m + 1):
        tau = t_start + i * DT_FINE
        if blocked(truth.occupied(tau), path_fn(i * DT_FINE), half):
            return i * DT_FINE
    return None


def free_route(truth, t_start, c0, H, half, vcols):
    """can he get through the next H seconds without touching anything (sideways speed limit)?"""
    NC = truth.NC
    m = int(round(H / DT_FINE))
    step = vcols * DT_FINE
    reach = np.zeros(NC, bool)
    c0i = int(round(c0))
    occ0 = truth.occupied(t_start)
    if blocked(occ0, c0, half):
        return False
    reach[min(NC - 1, max(0, c0i))] = True
    lo_lim = int(math.ceil(half))
    hi_lim = NC - 1 - lo_lim
    for i in range(1, m + 1):
        occ = truth.occupied(t_start + i * DT_FINE)
        s = int(math.ceil(step))
        r2 = reach.copy()
        for d_ in range(1, s + 1):
            r2[d_:] |= reach[:-d_]
            r2[:-d_] |= reach[d_:]
        ok = np.ones(NC, bool)
        for c in np.flatnonzero(occ):
            ok[max(0, int(c - half)):min(NC, int(c + half) + 1)] = False
        ok[:lo_lim] = False
        ok[hi_lim + 1:] = False
        reach = r2 & ok
        if not reach.any():
            return False
    return True


def command_path(r, d, target_u):
    """where the command he was given takes him: from where the commands already sent put him,
    towards the target at the steering's speed"""
    DU, U0 = d['DU'], d['U0']
    c0 = r['c_now']
    ct = (target_u - U0) / DU
    vcols = V_SIDE / DU

    def f(s):
        dist = ct - c0
        step = vcols * s
        return c0 + max(-step, min(step, dist))
    return f


# ---------------------------------------------------------------------------------------- judge
def judge(d, truth):
    """per frame: does this frame's command commit him to a hit that some other way avoided?"""
    DU = d['DU']
    vcols = V_SIDE / DU
    out = []
    for r in d['rows']:
        if r.get('tu') is None or 'c_now' not in r:
            continue
        half = body_cols(r, DU)
        ts = r['t'] + r['lat']
        c0 = r['c_now']
        free = free_route(truth, ts, c0, HOLD_H, half, vcols)
        hold_hit = first_hit(truth, ts, lambda s, c=c0: c, HOLD_H, half)
        cmd = command_path(r, d, r['tu'])
        cmd_hit = first_hit(truth, ts, cmd, COMMIT, half)
        if cmd_hit is None:
            after_ok = free_route(truth, ts + COMMIT, cmd(COMMIT), HOLD_H - COMMIT, half, vcols)
        else:
            after_ok = False
        committed = not (cmd_hit is None and after_ok)
        route = None
        if r.get('pu'):
            pu = np.array(r['pu'], float)
            pst = np.array(r['pst'], float) if r.get('pst') else 0.1 * np.arange(len(pu))

            def route(s, pu=pu, pst=pst):
                return (float(np.interp(s, pst, pu)) - d['U0']) / DU
        route_hit = first_hit(truth, ts, route, CMD_H, half) if route else None
        moved = abs(r['tu'] - (d['U0'] + c0 * DU))
        # what the AI's own map said where and when this command runs into something: high means
        # it saw the danger and planned into it anyway; about 0 means it did not see it at all
        cmd_hit_h = first_hit(truth, ts, cmd, CMD_H, half)
        map_at_hit = None
        if cmd_hit_h is not None and r.get('hz') is not None:
            Hs = np.asarray(r['hz'], float)
            st = np.array(r['pst'], float) if r.get('pst') else 0.1 * np.arange(len(Hs))
            occ = truth.occupied(ts + cmd_hit_h)
            cc = cmd(cmd_hit_h)
            lo = max(0, int(math.floor(cc - half)))
            hi = min(truth.NC - 1, int(math.ceil(cc + half)))
            cols = [c for c in range(lo, hi + 1) if occ[c]]
            if cols:
                k0 = int(np.searchsorted(st, cmd_hit_h - 0.06))
                k1 = int(np.searchsorted(st, cmd_hit_h + 0.06, 'right'))
                map_at_hit = float(Hs[max(0, k0 - 1):max(k1, k0 + 1), cols].max())
        out.append({'t': r['t'], 'v': r['v'], 'u': r['u'], 'u_start': d['U0'] + c0 * DU, 'tu': r['tu'],
                    'hold_hit': hold_hit, 'cmd_hit': cmd_hit, 'committed': committed, 'route_hit': route_hit,
                    'free': free, 'moved': moved, 'pu': r.get('pu'),
                    'cmd_hit_h': cmd_hit_h, 'map_at_hit': map_at_hit,
                    'danger_cmd': committed and free})
    return out


def check_truth(d, truth, hits):
    """does the truth put something where he was, when he was really hit?"""
    res = []
    rows = [r for r in d['rows'] if 'u' in r]
    for th in hits:
        best = None
        for r in rows:
            if abs(r['t'] - th) > 0.2:
                continue
            c = (r['u'] - d['U0']) / d['DU']
            half = body_cols(r, d['DU'])
            for dt in np.arange(-0.15, 0.151, 0.025):
                if blocked(truth.occupied(r['t'] + dt), c, half):
                    best = r['t'] + dt if best is None or abs(r['t'] + dt - th) < abs(best - th) else best
        res.append((th, best))
    return res


def report(cases, tag, results, lines):
    S = {'frames': 0, 'danger': 0, 'hold_safe_in': 0, 'route_hit_free': 0, 'needless_move': 0,
         'danger_map_saw': 0, 'danger_map_missed': 0, 'hits': 0, 'hits_with_danger_before': 0}
    for case, d, truth, J, tc in results:
        name = os.path.basename(case['folder'])
        n = len(J)
        dan = sum(1 for j in J if j['danger_cmd'])
        hold_in = sum(1 for j in J if j['committed'] and j['hold_hit'] is None)
        rh = sum(1 for j in J if j['route_hit'] is not None and j['free'])
        needless = sum(1 for j in J if j['hold_hit'] is None and j['moved'] > 0.25)
        S['frames'] += n
        S['danger'] += dan
        S['hold_safe_in'] += hold_in
        S['route_hit_free'] += rh
        S['needless_move'] += needless
        saw = sum(1 for j in J if j['danger_cmd'] and j['map_at_hit'] is not None and j['map_at_hit'] >= 0.5)
        missed = sum(1 for j in J if j['danger_cmd'] and (j['map_at_hit'] is None or j['map_at_hit'] < 0.2))
        S['danger_map_saw'] += saw
        S['danger_map_missed'] += missed
        lines.append(f'\n=== {name}  ({case.get("note", "")})'
                     + (f'；只算到 {case["end"]:.2f}s（之後是死掉後的 Revive 視窗）' if case.get('end') is not None else ''))
        lines.append(f'  有計畫的畫面 {n}；危險指令 {dan}（其中原地不動 0.8 秒都安全卻走進去 {hold_in}）；'
                     f'計畫路線 0.5 秒內撞上而明明有路 {rh}；原地安全卻大幅移動 {needless}')
        lines.append(f'  危險指令裡：AI 的地圖在撞到的地方有標出危險（≥0.5，規劃的錯）{saw}；'
                     f'幾乎沒標（<0.2，看畫面／預測的錯）{missed}')
        lines.append(f'  事後真相：障礙物碰到腳的事件 {len(truth.ev)} 個'
                     f'（追到腳 {sum(1 for e in truth.ev if e[2] == "seen")}，被擋住後推算 {sum(1 for e in truth.ev if e[2] == "pushed")}）')
        for th, found in tc:
            lines.append(f'  真的被撞 {th:.2f}s：事後真相在他身上 {"有 %.2fs" % found if found is not None else "沒有（看畫面的網路沒看到，或被他擋住）"}')
        for th in case['hits']:
            S['hits'] += 1
            win = [j for j in J if th - 1.2 <= j['t'] <= th - 0.15]
            bad = [j for j in win if j['danger_cmd']]
            if bad:
                S['hits_with_danger_before'] += 1
            lines.append(f'\n  -- 被撞 {th:.2f}s 前 1.2 秒：危險指令 {len(bad)} 次'
                         f'{"，第一次在 v%d（%.2fs）" % (bad[0]["v"], bad[0]["t"]) if bad else ""}')
            lines.append('     （u：角色位置；起點：已送出的指令生效後的位置；目標：這張畫面要去的位置；'
                         f'照指令走 {COMMIT:.1f}s 後還躲得掉嗎：「躲不掉」＝這個指令讓他一定會撞）')
            lines.append('     畫面   時間     u     起點   目標   照指令走後    原地0.8s撞?  有不撞的路?  危險指令  '
                         '地圖在撞點的危險')
            for j in J:
                if th - 1.2 <= j['t'] <= th + 0.05:
                    lines.append(f"     v{j['v']:<5d}{j['t']:6.2f}  {j['u']:+.2f}  {j['u_start']:+.2f}  {j['tu']:+.2f}   "
                                 f"{'躲不掉' if j['committed'] else '躲得掉':>6s}    "
                                 f"{'%.2fs後' % j['hold_hit'] if j['hold_hit'] is not None else '不撞':>8s}    "
                                 f"{'有' if j['free'] else '沒有':>4s}      {'★' if j['danger_cmd'] else ' '}       "
                                 f"{'%.2f（%.2fs後）' % (j['map_at_hit'], j['cmd_hit_h']) if j['map_at_hit'] is not None else ''}")
    lines.insert(0, f'[{tag}] 全部 {S["frames"]} 張有計畫的畫面：危險指令 {S["danger"]}'
                    f'（原地 0.8 秒都安全卻走進去 {S["hold_safe_in"]}）；計畫路線撞上而明明有路 {S["route_hit_free"]}；'
                    f'原地安全卻大幅移動 {S["needless_move"]}；危險指令裡規劃的錯 {S["danger_map_saw"]}、'
                    f'看畫面／預測的錯 {S["danger_map_missed"]}；{S["hits"]} 次真的被撞，'
                    f'其中撞前 1.2 秒內有危險指令的 {S["hits_with_danger_before"]} 次')
    return S


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('recordings', nargs='*')
    ap.add_argument('--brain', default=os.path.join(HERE, 'brain.py'))
    ap.add_argument('--tag', default='now')
    ap.add_argument('--set', action='append', default=[], help='K=V 環境設定（例如 XR_HZ_TDIL=0）')
    ap.add_argument('--truth-seg', default=None, help='事後真相改用這個看畫面網路追（比較兩個網路時，用同一套真相）')
    a = ap.parse_args()
    env = dict(s.split('=', 1) for s in a.set)
    cases = json.load(open(CASES, encoding='utf-8'))['cases']
    if a.recordings:
        cases = [c for c in cases if any(os.path.basename(r.rstrip('/')) in c['folder'] for r in a.recordings)]
    results = []
    for case in cases:
        folder = os.path.join(HERE, case['folder'])
        d = collect_cached(folder, os.path.abspath(a.brain), env)
        dT = d
        if a.truth_seg:
            keep = os.environ.get('SEG_PT')
            os.environ['SEG_PT'] = a.truth_seg
            dT = collect_cached(folder, os.path.join(HERE, 'brain.py'), {})
            if keep is None:
                os.environ.pop('SEG_PT')
            else:
                os.environ['SEG_PT'] = keep
        ev = truth_events(dT)
        end = case.get('end')
        if end is not None:
            # after he died the Revive dialog covers the road: what is "seen" there is not the road
            ev = [e for e in ev if e[1] < end]
        truth = Truth(dT, ev)
        J = judge(d, truth)
        if end is not None:
            J = [j for j in J if j['t'] < end]
        tc = check_truth(d, truth, case['hits'])
        results.append((case, d, truth, J, tc))
    lines = []
    S = report(cases, a.tag, results, lines)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, a.tag + '.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    with open(os.path.join(OUT, a.tag + '.json'), 'w', encoding='utf-8') as f:
        json.dump(S, f)
    print(lines[0])
    print('報告：', os.path.join(OUT, a.tag + '.txt'))


if __name__ == '__main__':
    main()
