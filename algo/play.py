"""Plays the runner in the iPhone Mirroring window with the real mouse: eyes.py looks, brain.py decides, this moves.
  play.py            you press Start in the game and let the mouse go; it takes over once he runs
  play.py --check    permissions, window and one test picture; never touches the mouse
Move the mouse and it lets go at once.  Pointer into the top-left corner, or Ctrl+C: quit."""
import argparse, collections, json, os, sys, threading, time
import numpy as np
from eyes import Eyes, u_of_x
from brain import Planner
from lag import Lag, Probe
from words import w as _
HERE = os.path.dirname(os.path.abspath(__file__))
DELAY, GAIN = .085, 1.765    # the delay is only the first guess: lag.py corrects it while playing
#                               # a mouse move shows in the captured picture after this long; window widths he moves per width of the mouse
U_PER_X = GAIN / ((.0044 + 1.4196 * .735) / 2)               # road units he moves per window width of the mouse
PRESS_Y = .62
class Pilot:
    """Follows the newest plan with the mouse 120 times a second, on its own thread."""
    def __init__(self, mouse, bounds, clock=time.perf_counter):
        self.m, self.b, self.clock = mouse, bounds, clock; self.lock = threading.RLock(); self.down = False; self.cmd = collections.deque(maxlen=1800); self.off = 0.0; self.odd = 0; self.fresh = 0; self.plan = None; self.x0 = .5; self.u0 = 0.0; self.quit = False; self.n = 0; self.hand = 0; self.t_press = 0.0; self.delay = DELAY; self.g = 1.0; self.away = []; self.lag = Lag(DELAY)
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
            self.m.press(X, Y); self.down = True; self.hand = 0; self.t_press = self.clock(); self.x0, self.u0 = x, u; self.cmd.clear(); self.lag.reset(); self.cmd.append((self.clock(), u)); self.off = 0.0; self.odd = 0; self.fresh = 12; self.plan = None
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
    def measure(self, t, u):
        """Each picture teaches a little about the delay and about how far he goes for a move (lag.py)."""
        C = [(self.t_press - 2.0, self.u0)] + [self.cmd[i] for i in range(max(0, len(self.cmd) - 120), len(self.cmd))] if len(self.cmd) < 1800 else list(self.cmd)[-120:]; T, C = np.array(C).T
        self.lag.add(t, u, T, C); self.delay = float(self.lag.d); new = self.lag.k; self.off += (self.g - new) * self.cmd[-1][1]; self.g = new
    def seen(self, u, t, sure):
        """Where the picture taken at t shows him, against where the mouse had sent him by then."""
        with self.lock:
            r = u - (self.g * self.at(t - self.delay) + self.off)
            if not sure: return
            self.measure(t, u)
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
    def __init__(self, pilot, say=print): self.e, self.pl, self.p, self.say = Eyes(), Planner(), pilot, say; self.ok = 0; self.last = None; self.z = None; self.gone = None; self.said = self.told = False; self.mass = 0; self.start = None; self.probe = Probe()
    def look(self, im, t):
        """-> the scene, or None when the picture is the same as the one before"""
        k = im[::16, ::16].tobytes()
        if k == self.last and t - (self.z.t if self.z else 0) < .25: return None
        self.last = k; self.z = self.e.look(im, t); e = self.e
        good = e.run and self.z.moving and e.mass > 2 and t - e.energy_t < .5 and 18 < e.v < 82
        self.ok = min(60, self.ok + 1) if good else max(0, self.ok - 2); return self.z
    def drive(self, t):
        """One decision on the last scene. Presses only while a game is clearly running."""
        z, p = self.z, self.p
        if not p.down:
            if self.ok < 9: return None
            self.pl = Planner(); p.press(z.u); self.gone = None; self.start = (t, z.s); self.say(_('路面在動：開始控制', 'The road is moving: taking control'))
        if not self.e.run or t - self.e.energy_t > 1.2:           # the end screen, a menu, a pause
            self.gone = self.gone or t
            if t - self.gone > .4: self.say(_('跑步停了（約 %.0f 公尺後），放開滑鼠', 'The run stopped (after about %.0f m), letting go of the mouse') % (z.s - self.start[1])); p.release(); self.ok = 0; self.e.reset(); self.probe = Probe(); self.said = self.told = False; return None
        else: self.gone = None
        p.seen(z.u, z.t, self.e.mass > 2)
        if not z.moving: return None
        t0 = z.t + p.delay; u0 = float(np.clip(p.g * p.cmd[-1][1] + p.off, -.95, .95)); z.u = p.g * p.at(z.t - p.delay) + p.off; t1 = max(t0, self.p.clock() + p.delay); path = self.probe.path(z, u0, t1, self.pl.par.dt, self.pl.par.K); n = self.probe.t0 is not None and not self.said
        if n: self.said = True; self.say(_('開局護盾：左右擺動，量滑鼠延遲', 'Starting shield: moving left and right to measure the mouse delay'))
        if path is None:
            if self.said and not self.told: self.told = True; self.say(_('量到延遲 %.0f 毫秒，靈敏度 %.2f 倍', 'Measured delay %.0f ms, sensitivity %.2fx') % (1e3 * p.delay, p.g))
            path = self.pl(z, u0, t1); t1 = self.pl.prev[0]
        else: self.pl.prev = None
        p.set(path, t1, self.pl.par.dt); return path
def check(mac, record=None):
    cap, post = mac.permissions(); yes, no = _('有', 'yes'), _('沒有', 'NO'); print(_('螢幕錄製權限：%s；控制滑鼠權限（輔助使用）：%s', 'Screen Recording permission: %s; mouse control permission (Accessibility): %s') % (yes if cap else no, yes if post else no))
    if not (cap and post): mac.request_permissions(); print(_('  請到「系統設定 > 隱私權與安全性」打開「終端機」的這兩項權限，再把終端機完全結束（⌘Q）重開。', '  Open System Settings > Privacy & Security, turn on both permissions for Terminal, then quit Terminal completely (Cmd+Q) and open it again.'))
    w = mac.find_window()
    if w is None: print(_('找不到 iPhone 鏡像輸出的視窗，請先打開它。', 'Cannot find the iPhone Mirroring window. Please open it first.')); return 1
    im = mac.Capture(w['id']).grab()
    if mac.looks_blank(im): print(_('抓到的畫面是空的：多半是還沒有螢幕錄製權限。', 'The captured picture is empty: most likely the Screen Recording permission is missing.')); return 1
    t = time.perf_counter(); e = Eyes(); [e.look(im, t + i / 30) for i in range(20)]; print(_('視窗 %.0f×%.0f，畫面 %d×%d，每張分析 %.1f 毫秒', 'Window %.0fx%.0f, picture %dx%d, %.1f ms to analyse each') % (w['w'], w['h'], im.shape[1], im.shape[0], (time.perf_counter() - t) / 20 * 1e3)); print(_('檢查完成，可以玩。', 'Check finished, ready to play.') if cap and post else _('權限還沒齊，先不要開始。', 'Permissions are still missing, do not start yet.')); return 0 if cap and post else 1
def main(mac=None, argv=None, clock=time.perf_counter, hook=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--check', action='store_true'); ap.add_argument('--idle', type=float, default=.8); ap.add_argument('--no-record', action='store_true'); ap.add_argument('--fps', type=float, default=60); ap.add_argument('--out', default=os.path.join(HERE, 'runs', 'live')); a = ap.parse_args(argv)
    if mac is None: import mac
    if a.check: return check(mac)
    if not all(mac.permissions()): return check(mac)
    w = mac.find_window()
    if w is None: print(_('找不到 iPhone 鏡像輸出的視窗，請先打開它，再執行一次。', 'Cannot find the iPhone Mirroring window. Please open it, then run this again.')); return 1
    grab, mouse = mac.Capture(w['id']), mac.Mouse(); rec = None; pilot = Pilot(mouse, (w['x'], w['y'], w['w'], w['h']), clock)
    def say(m):
        print(time.strftime('%H:%M:%S ') + m, flush=True)
        if rec: rec.log(clock(), m)
    if not a.no_record:
        from record import Recorder
        rec = Recorder(os.path.join(a.out, time.strftime('%Y%m%d-%H%M%S')), log=say, fps=30, crf=18, info={'player': 'algo', 'window': {k: w[k] for k in ('w', 'h')}, 'planner': Planner().o})
    pl = Player(pilot, say)
    if hook: hook(pl, pilot)
    say(_('請你在遊戲裡按「開始」，然後放開滑鼠。聖誕老人跑起來後，程式會自己接手。', 'Press Start in the game yourself, then let go of the mouse. The program takes over once Santa is running.')); say(_('要它停手：動一下滑鼠。要結束：把滑鼠推到螢幕左上角，或在這裡按 Ctrl+C。', 'To pause it: move the mouse. To quit: push the mouse into the top left corner of the screen, or press Ctrl+C here.'))
    last = mac.mouse_pos(); touched = -9.0; n = 0; tm = []
    try:
        while True:
            t = clock(); x, y = mac.mouse_pos()
            if x < 4 and y < 4: say(_('滑鼠在左上角：結束', 'Mouse in the top left corner: quitting')); break
            user = pilot.user(x, y) if pilot.down else abs(x - last[0]) + abs(y - last[1]) > 3
            last = (x, y)
            if user:
                if pilot.down: pilot.release((x, y)); mouse.forget(); say(_('你在用滑鼠，程式先停手', 'You are using the mouse, so the program lets go'))
                touched = t
            if n % 30 == 0:
                b = mac.window_bounds(w['id'])
                if b is None or b[2] < 50: say(_('遊戲視窗不見了，結束', 'The game window is gone, quitting')); break
                if not pilot.down: pilot.b = b
                elif any(abs(p - q) > 3 for p, q in zip(b, pilot.b)): say(_('視窗被移動了，重新按住', 'The window was moved, pressing again')); pilot.release(); pilot.b = b
            n += 1; im = grab.grab()
            if im is None:
                if grab.fails > 60: say(_('一直抓不到畫面，結束', 'Cannot capture any picture, quitting')); break
                time.sleep(.01); continue
            z = pl.look(im, t); path = None
            if z is not None and t - touched > a.idle: path = pl.drive(t)
            t1 = clock(); tm.append(t1 - t)
            if rec and z is not None:
                f = lambda v: round(float(v), 3)
                rec.frame(im, t, dict(s=f(z.s), u=f(z.u), e=z.energy and f(z.energy), sh=f(z.shield_left), run=bool(pl.e.run), mass=f(pl.e.mass), down=pilot.down, off=f(pilot.off), delay=f(pilot.delay), g=f(pilot.g), sd=round(float(pilot.lag.sd), 4), speed=f(z.v), skates=z.skates, fast_in=z.fast_in and f(z.fast_in), fast_left=z.fast_left and f(z.fast_left), cmd=f(pilot.cmd[-1][1]) if pilot.cmd else None, ms=round(1e3 * (t1 - t), 1), hit=pl.pl.hit,
                    path=None if path is None else [f(q) for q in path[::8]], solid=[[f(q) for q in o] for o in z.solid], saws=[[f(q) for q in o] for o in z.saws], fires=[[f(o[0]), f(o[1]), f(o[2][-1][1]) if o[2] else None] for o in z.fires], picks=[[int(o[0]), f(o[1]), f(o[2])] for o in z.picks]))
            time.sleep(max(.0005, 1 / a.fps - (clock() - t)))
    except KeyboardInterrupt: say(_('收到停止，結束', 'Stopped, quitting'))
    finally:
        pilot.quit = True; pilot.release()
        if tm: say(_('量到的滑鼠延遲 %.0f 毫秒，靈敏度 %.2f 倍', 'Mouse delay %.0f ms, sensitivity %.2fx') % (1e3 * pilot.delay, pilot.g)); say(_('看了 %d 張畫面，每張處理 %.1f 毫秒（最慢 1%% %.1f 毫秒）', 'Looked at %d pictures, %.1f ms each (slowest 1%% %.1f ms)') % (len(tm), 1e3 * np.mean(tm), 1e3 * np.percentile(tm, 99)))
        if rec: rec.close(); say(_('錄影存在 ', 'Recording saved in ') + rec.folder)
    return 0
if __name__ == '__main__': sys.exit(main())
