"""Plays the runner in the iPhone Mirroring window with the real mouse: eyes.py looks, brain.py decides, this moves.
  play.py            you press Start in the game and let the mouse go; it takes over once he runs
  play.py --check    permissions, window and one test picture; never touches the mouse
Move the mouse and it lets go at once.  Pointer into the top-left corner, or Ctrl+C: quit."""
import argparse, collections, json, os, sys, threading, time
import numpy as np
from eyes import Eyes, u_of_x
from brain import Planner
HERE = os.path.dirname(os.path.abspath(__file__))
DELAY, GAIN = .085, 1.765    # the delay is only the first guess: Pilot.measure corrects it while playing
#                               # a mouse move shows in the captured picture after this long; window widths he moves per width of the mouse
U_PER_X = GAIN / ((.0044 + 1.4196 * .735) / 2)               # road units he moves per window width of the mouse
PRESS_Y = .62
class Pilot:
    """Follows the newest plan with the mouse 120 times a second, on its own thread."""
    def __init__(self, mouse, bounds, clock=time.perf_counter):
        self.m, self.b, self.clock = mouse, bounds, clock; self.lock = threading.RLock(); self.down = False; self.cmd = collections.deque(maxlen=1800); self.off = 0.0; self.odd = 0; self.fresh = 0; self.plan = None; self.x0 = .5; self.u0 = 0.0; self.quit = False; self.n = 0; self.hand = 0; self.t_press = 0.0; self.delay = DELAY; self.g = 1.0; self.away = []; self.hist = collections.deque(maxlen=800); self.t_meas = 0.0
        self.th = threading.Thread(target=self.follow, daemon=True); self.th.start()
    def at(self, t):
        with self.lock:
            last = self.cmd[0][1]
            for a, c in reversed(self.cmd):
                if a <= t: return c
            return last
    def press(self, u):
        """Put the finger where the whole road stays inside the window."""
        with self.lock:
            x = float(np.clip(.5 + u / U_PER_X, .14, .86)); X, Y = self.b[0] + x * self.b[2], self.b[1] + PRESS_Y * self.b[3]
            self.m.press(X, Y); self.down = True; self.hand = 0; self.t_press = self.clock(); self.x0, self.u0 = x, u; self.cmd.clear(); self.hist.clear(); self.cmd.append((self.clock(), u)); self.off = 0.0; self.odd = 0; self.fresh = 12; self.plan = None
    def release(self, at=None):
        with self.lock:
            if self.down: self.m.release_at(*at) if at else self.m.release()
            self.down = False; self.plan = None
    def user(self, x, y, tol=30):
        """Has the person taken the mouse?  All our own places of the last moment lie on one level line."""
        with self.lock:
            t = self.clock(); own = [c for a, c in self.cmd if t - a < .3] or [self.cmd[-1][1]]; own.append(self.cmd[-1][1]); X = [self.b[0] + (self.x0 + (c - self.u0) / U_PER_X) * self.b[2] for c in own]
            far = abs(y - (self.b[1] + PRESS_Y * self.b[3])) > tol or not min(X) - tol < x < max(X) + tol
            self.hand = self.hand + 1 if far and t - self.t_press > .15 else 0; return self.hand >= 2
    def measure(self, t):
        """The delay under which the pictures of the last 12 s agree best with what the mouse did."""
        H = [h for h in self.hist if t - h[0] < 12]
        if len(H) < 90 or len(self.cmd) < 40: return
        T, U = np.array(H).T; C = np.array(self.cmd); ok = T > C[0, 0] + .3; T, U = T[ok], U[ok]
        if len(T) < 90: return
        D = np.arange(.06, .2601, .005); E = np.empty(len(D))
        for i, d in enumerate(D):
            r = U - C[np.clip(np.searchsorted(C[:, 0], T - d, 'right') - 1, 0, len(C) - 1), 1]; r = np.abs(r - np.median(r)); E[i] = np.minimum(r, .25).mean()
        i = int(E.argmin())
        if not 0 < i < len(D) - 1 or np.median(E) < E[i] + .02 or E[i] > .06: return       # too little movement to tell, or no clear answer
        a, b, c = E[i - 1:i + 2]; best = D[i] + .005 * .5 * (a - c) / max(1e-6, a - 2 * b + c); self.delay += float(np.clip(.5 * (best - self.delay), -.01, .01))
        x = C[np.clip(np.searchsorted(C[:, 0], T - D[i], 'right') - 1, 0, len(C) - 1), 1]; w = np.ones(len(x))
        if x.std() < .15: return
        for _ in range(6): k, o = np.polyfit(x, U, 1, w=w); w = 1 / np.sqrt(np.maximum(np.abs(U - k * x - o), .01))
        new = self.g + .3 * (min(1.35, max(.75, k)) - self.g); self.off += (self.g - new) * self.cmd[-1][1]; self.g = new      # how far he goes for a move of the mouse
    def seen(self, u, t, sure):
        """Where the picture taken at t shows him, against where the mouse had sent him by then."""
        with self.lock:
            r = u - (self.g * self.at(t - self.delay) + self.off)
            if not sure: return
            self.hist.append((t, u))
            if t - self.t_meas > .7: self.t_meas = t; self.measure(t)
            if self.fresh > 0: self.fresh -= 1; self.off += .4 * r; return
            if abs(r) < .12: self.off += .12 * r; self.odd = 0
            else:
                self.odd += 1
                self.away = (self.away + [r])[-7:]
                if self.odd > 6 and max(self.away) - min(self.away) < .1: self.off += .5 * r          # seven pictures agree: he really is elsewhere
    def set(self, path, t0, dt):
        with self.lock: self.plan = ((np.asarray(path, float) - self.off) / self.g, t0, np.arange(len(path)) * dt)
    def follow(self):
        while not self.quit:
            t = self.clock()
            with self.lock:
                if self.down and self.plan is not None:
                    P, t0, T = self.plan; q = t + self.delay + .004 - t0
                    if q < .45:                                   # an old plan is held, not followed
                        u = float(np.interp(q, T, P)); x = self.x0 + (u - self.u0) / U_PER_X; x = min(.95, max(.05, x)); u = self.u0 + (x - self.x0) * U_PER_X
                        if abs(u - self.cmd[-1][1]) > .002: self.m.move(self.b[0] + x * self.b[2], self.b[1] + PRESS_Y * self.b[3]); self.cmd.append((t, u)); self.n += 1
            time.sleep(max(.001, 1 / 125 - (self.clock() - t)))
class Player:
    def __init__(self, pilot, say=print): self.e, self.pl, self.p, self.say = Eyes(), Planner(), pilot, say; self.ok = 0; self.last = None; self.z = None; self.gone = None; self.mass = 0; self.start = None
    def look(self, im, t):
        """-> the scene, or None when the picture is the same as the one before"""
        k = im[::16, ::16].tobytes()
        if k == self.last and t - (self.z.t if self.z else 0) < .25: return None
        self.last = k; self.z = self.e.look(im, t); e = self.e
        good = e.run and self.z.moving and e.mass > 2 and t - e.energy_t < .5 and 18 < e.v < 40
        self.ok = min(60, self.ok + 1) if good else max(0, self.ok - 2); return self.z
    def drive(self, t):
        """One decision on the last scene. Presses only while a game is clearly running."""
        z, p = self.z, self.p
        if not p.down:
            if self.ok < 9: return None
            self.pl = Planner(); p.press(z.u); self.gone = None; self.start = (t, z.s); self.say('路面在動：開始控制')
        if not self.e.run or t - self.e.energy_t > 1.2:           # the end screen, a menu, a pause
            self.gone = self.gone or t
            if t - self.gone > .4: self.say('跑步停了（約 %.0f 公尺後），放開滑鼠' % (z.s - self.start[1])); p.release(); self.ok = 0; self.e.reset(); return None
        else: self.gone = None
        p.seen(z.u, z.t, self.e.mass > 2)
        if not z.moving: return None
        t0 = z.t + p.delay; u0 = float(np.clip(p.g * p.cmd[-1][1] + p.off, -.95, .95)); z.u = p.g * p.at(z.t - p.delay) + p.off; path = self.pl(z, u0, max(t0, self.p.clock() + p.delay)); p.set(path, self.pl.prev[0], self.pl.par.dt); return path
def check(mac, record=None):
    cap, post = mac.permissions(); print(f'螢幕錄製權限：{"有" if cap else "沒有"}；控制滑鼠權限（輔助使用）：{"有" if post else "沒有"}')
    if not (cap and post): mac.request_permissions(); print('  請到「系統設定 > 隱私權與安全性」打開「終端機」的這兩項權限，再把終端機完全結束（⌘Q）重開。')
    w = mac.find_window()
    if w is None: print('找不到 iPhone 鏡像輸出的視窗，請先打開它。'); return 1
    im = mac.Capture(w['id']).grab()
    if mac.looks_blank(im): print('抓到的畫面是空的：多半是還沒有螢幕錄製權限。'); return 1
    t = time.perf_counter(); e = Eyes(); [e.look(im, t + i / 30) for i in range(20)]; print(f'視窗 {w["w"]:.0f}×{w["h"]:.0f}，畫面 {im.shape[1]}×{im.shape[0]}，每張分析 {(time.perf_counter() - t) / 20 * 1e3:.1f} 毫秒'); print('檢查完成，可以玩。' if cap and post else '權限還沒齊，先不要開始。'); return 0 if cap and post else 1
def main(mac=None, argv=None, clock=time.perf_counter, hook=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--check', action='store_true'); ap.add_argument('--idle', type=float, default=.8); ap.add_argument('--no-record', action='store_true'); ap.add_argument('--fps', type=float, default=60); ap.add_argument('--out', default=os.path.join(HERE, 'runs', 'live')); a = ap.parse_args(argv)
    if mac is None: import mac
    if a.check: return check(mac)
    if not all(mac.permissions()): return check(mac)
    w = mac.find_window()
    if w is None: print('找不到 iPhone 鏡像輸出的視窗，請先打開它，再執行一次。'); return 1
    grab, mouse = mac.Capture(w['id']), mac.Mouse(); rec = None; pilot = Pilot(mouse, (w['x'], w['y'], w['w'], w['h']), clock)
    def say(m):
        print(time.strftime('%H:%M:%S ') + m, flush=True)
        if rec: rec.log(clock(), m)
    if not a.no_record:
        from record import Recorder
        rec = Recorder(os.path.join(a.out, time.strftime('%Y%m%d-%H%M%S')), log=say, fps=30, crf=18, info={'player': 'algo', 'window': {k: w[k] for k in ('w', 'h')}, 'planner': Planner().o})
    pl = Player(pilot, say)
    if hook: hook(pl, pilot)
    say('請你在遊戲裡按「開始」，然後放開滑鼠。聖誕老人跑起來後，程式會自己接手。'); say('要它停手：動一下滑鼠。要結束：把滑鼠推到螢幕左上角，或在這裡按 Ctrl+C。')
    last = mac.mouse_pos(); touched = -9.0; n = 0; tm = []
    try:
        while True:
            t = clock(); x, y = mac.mouse_pos()
            if x < 4 and y < 4: say('滑鼠在左上角：結束'); break
            user = pilot.user(x, y) if pilot.down else abs(x - last[0]) + abs(y - last[1]) > 3
            last = (x, y)
            if user:
                if pilot.down: pilot.release((x, y)); mouse.forget(); say('你在用滑鼠，程式先停手')
                touched = t
            if n % 30 == 0:
                b = mac.window_bounds(w['id'])
                if b is None or b[2] < 50: say('遊戲視窗不見了，結束'); break
                if not pilot.down: pilot.b = b
                elif any(abs(p - q) > 3 for p, q in zip(b, pilot.b)): say('視窗被移動了，重新按住'); pilot.release(); pilot.b = b
            n += 1; im = grab.grab()
            if im is None:
                if grab.fails > 60: say('一直抓不到畫面，結束'); break
                time.sleep(.01); continue
            z = pl.look(im, t); path = None
            if z is not None and t - touched > a.idle: path = pl.drive(t)
            t1 = clock(); tm.append(t1 - t)
            if rec and z is not None:
                f = lambda v: round(float(v), 3)
                rec.frame(im, t, dict(s=f(z.s), u=f(z.u), e=z.energy and f(z.energy), sh=f(z.shield_left), run=bool(pl.e.run), mass=f(pl.e.mass), down=pilot.down, off=f(pilot.off), delay=f(pilot.delay), g=f(pilot.g), speed=f(z.v), skates=z.skates, fast_in=z.fast_in and f(z.fast_in), fast_left=z.fast_left and f(z.fast_left), cmd=f(pilot.cmd[-1][1]) if pilot.cmd else None, ms=round(1e3 * (t1 - t), 1), hit=pl.pl.hit,
                    path=None if path is None else [f(q) for q in path[::8]], solid=[[f(q) for q in o] for o in z.solid], saws=[[f(q) for q in o] for o in z.saws], fires=[[f(o[0]), f(o[1]), f(o[2][-1][1]) if o[2] else None] for o in z.fires], picks=[[int(o[0]), f(o[1]), f(o[2])] for o in z.picks]))
            time.sleep(max(.0005, 1 / a.fps - (clock() - t)))
    except KeyboardInterrupt: say('收到停止，結束')
    finally:
        pilot.quit = True; pilot.release()
        if tm: say('量到的滑鼠延遲 %.0f 毫秒，靈敏度 %.2f 倍' % (1e3 * pilot.delay, pilot.g)); say('看了 %d 張畫面，每張處理 %.1f 毫秒（最慢 1%% %.1f 毫秒）' % (len(tm), 1e3 * np.mean(tm), 1e3 * np.percentile(tm, 99)))
        if rec: rec.close(); say('錄影存在 ' + rec.folder)
    return 0
if __name__ == '__main__': sys.exit(main())
