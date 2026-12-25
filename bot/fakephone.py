"""Run the real play.py without the phone and without the mouse: the pictures come from an old recording at their real pace, the mouse
moves go nowhere (they are counted).  Checks the start file, what gets recorded, and pictures a second with recording on and off.
  python fakephone.py RECORDING SECONDS [play.py arguments]      (settings: XR_... as in the start file)"""
import os, subprocess, sys, time, types
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); src, secs = sys.argv[1], float(sys.argv[2]); sys.argv = ['play.py'] + sys.argv[3:]
import json; I = json.load(open(os.path.join(src, 'info.json')))['videos'][0]; W, H = I['w'], I['h']
raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', os.environ.get('FROM', '0'), '-i', os.path.join(src, 'video.mp4'), '-vf', 'fps=30', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
F = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3); N = {'grab': 0, 'move': 0, 'press': 0}; t0 = [None]
class Capture:
    fails = 0
    def __init__(self, wid, retina=False): pass
    def grab(self):
        now = time.perf_counter(); t0[0] = t0[0] or now; k = int((now - t0[0]) * 30)
        if now - t0[0] > secs: raise KeyboardInterrupt
        N['grab'] += 1; time.sleep(.004); return F[k % len(F)].copy()      # about what a window grab costs
class Mouse:
    pos = None
    def press(self, x, y): self.pos = (x, y); N['press'] += 1
    def move(self, x, y): self.pos = (x, y); N['move'] += 1
    def release(self): self.pos = None
    def release_at(self, x, y): self.pos = None
    def forget(self): self.pos = None
    def moved_by_user(self): return False
win = {'id': 1, 'pid': 1, 'owner': 'fake phone', 'title': 'fake', 'x': 100.0, 'y': 50.0, 'w': float(W), 'h': float(H)}
m = types.ModuleType('macio'); m.Capture, m.Mouse = Capture, Mouse; m.permissions = lambda: (True, True); m.request_permissions = m.permissions
m.find_window = lambda app=None: win; m.window_under_mouse = lambda: win; m.window_bounds = lambda i: (100.0, 50.0, float(W), float(H)); m.activate = lambda pid: None
m.mouse_pos = lambda: (300.0, 600.0); m.list_windows = lambda: [win]; sys.modules['macio'] = m; sys.path.insert(0, HERE)
import play
play.REC_DIR = os.path.join(HERE, 'validation', 'runs', 'fakephone'); play.LOG = os.path.join(play.REC_DIR, 'play.log'); os.makedirs(play.REC_DIR, exist_ok=True); play.save_memory = lambda b: False
S = play.Brain.step; D = []
def step(self, rgb, t):
    a = time.perf_counter(); o = S(self, rgb, t); D.append((t, time.perf_counter() - a, self.state)); return o
play.Brain.step = step; play.Brain._responsive = lambda self, t: True      # the old pictures do not answer the mouse
play.main(); d = [(b[0] - a[0], a[1]) for a, b in zip(D, D[1:]) if a[2] == b[2] == play.brain_mod.PLAY]
if d: d = 1000 * np.array(d); print('driving: %d pictures, from one to the next P5/50/95 %.0f %.0f %.0f ms = %.1f a second; deciding %.0f ms' % (len(d), *np.percentile(d[:, 0], [5, 50, 95]), 1000 / d[:, 0].mean(), np.median(d[:, 1])))
print('pictures %d in %.1f s = %.1f a second | presses %d moves %d' % (N['grab'], secs, N['grab'] / secs, N['press'], N['move']))
