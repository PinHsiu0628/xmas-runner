"""The whole live program (play.py) in real time, without the phone and without the mouse: the pictures come from a recording at their
real pace, the 'mouse' moves a virtual Santa through the App's delay and gain, and what he touches is judged at the end (replay.py).
  fakephone.py NAME T0 SECONDS [play.py arguments]"""
import sys, os, types, time, threading, queue, random; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import numpy as np
from vid import frames, size, path
import play, eyes
from replay import truth, touch, running
name, T0, secs = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]); PH = name.startswith('phone'); W, H = (402, 874) if PH else size(path(name)); Q = queue.Queue(maxsize=60); rng = random.Random(1); delay = float(os.environ.get('LAG', .08)); gain = float(os.environ.get('GAIN', 1.765))
def reader():
    for q in frames(name, T0, secs, *((30, (402, 874)) if PH else ())): Q.put(q)
    Q.put(None)
def person():                                            # HAND=20,22: the person holds the mouse from second 20 to 22
    a, b = map(float, os.environ['HAND'].split(','))
    while st['t0'] is None or time.perf_counter() - st['t0'] + T0 < b:
        if st['t0'] and time.perf_counter() - st['t0'] + T0 > a: st['hand'] = (150 + 60 * rng.random(), 400 + 60 * rng.random())
        time.sleep(.01)
    Mouse.last = st.pop('hand')
threading.Thread(target=reader, daemon=True).start()
time.sleep(1.0); N = dict(press=0, move=0, release=0, outside=0); st = dict(t0=None, cur=None, next=None, end=False); moves = []; R = []; way = []
if os.environ.get('HAND'): threading.Thread(target=person, daemon=True).start()
class Capture:
    fails = 0
    def __init__(self, wid, retina=False): pass
    def grab(self):
        t = time.perf_counter(); st['t0'] = st['t0'] or t; time.sleep(.006)
        while not st['end']:
            if st['next'] is None:
                st['next'] = Q.get()
                if st['next'] is None: raise KeyboardInterrupt
            if st['next'][0] - T0 <= t - st['t0'] or st['cur'] is None: st['cur'], st['next'] = st['next'][1], None
            else: break
        return st['cur'].copy()
class Mouse:
    pos = None; down = False; last = (300., 600.)
    def note(self, x, y): Mouse.last = (x, y); N['outside'] += not (100 + .04 * W < x < 100 + .96 * W); moves.append((time.perf_counter(), (x - 100) / W))
    def press(self, x, y): print('  press at %.2f s' % (time.perf_counter() - st['t0'] + T0)); self.down = True; self.pos = (x, y); N['press'] += 1; st['ref'] = (time.perf_counter(), (x - 100) / W, virt(time.perf_counter())); moves.clear(); self.note(x, y)
    def move(self, x, y): self.pos = (x, y); N['move'] += 1; self.note(x, y)
    def release(self): print('  release at %.2f s' % (time.perf_counter() - st['t0'] + T0)); self.down = False; N['release'] += 1
    def release_at(self, x, y): self.release()
    def forget(self): pass
    def moved_by_user(self): return False
def virt(t):
    r = st.get('ref')
    if r is None: return st.get('u', 0.0)
    x = next((x for a, x in reversed(list(moves)) if a <= t - delay), r[1]); return float(np.clip(r[2] + (x - r[1]) * gain / play.GAIN * play.U_PER_X, -.97, .97))
mac = types.SimpleNamespace(Capture=Capture, Mouse=Mouse, permissions=lambda: (True, True), request_permissions=lambda: (True, True), find_window=lambda app=None: dict(id=1, pid=1, x=100., y=50., w=float(W), h=float(H)), window_bounds=lambda i: (100., 50., float(W), float(H)), mouse_pos=lambda: st.get('hand') or Mouse.last, looks_blank=lambda im: False)
def hook(pl, pilot):
    if PH: pl.e.view = np.array((-.0236, -.0419, 1.0446, 1.0526), np.float32)
    real = pl.e.look
    def look(im, t):
        z = real(im, t); add = st.get('add', 0.0)
        if z.s + add < st.get('top', 0.0) - 20: st['add'] = add = st['top'] + 100          # the eyes began a new count
        st['top'] = z.s + add; st['u'] = z.u if 'ref' not in st else st['u']
        if 'ref' in st: z.u = virt(t) + rng.gauss(0, .012); way.append((t, z.s + add, virt(t)))
        R.append(dict(t=t, s=z.s + add, v=z.v, u=z.u, e=z.energy, q=z.q, solid=[[a, b, c + add, d + add] for a, b, c, d in z.solid], saws=[(a, b + add, c) for a, b, c in z.saws], rails=z.rails, picks=[(k, a, b + add, n) for k, a, b, n in z.picks], fires=[(a, b + add, c[-1] if c else None, d) for a, b, c, d in z.fires])); return z
    pl.e.look = look
play.main(mac, sys.argv[4:] + ['--out', os.path.join(play.HERE, 'runs', 'fake')], hook=hook)
T_, S_ = np.array([(a, b) for a, b, _ in way]).T                                  # a picture's time is up to 10 ms off: judge him by the smooth way
way = [(t, float(np.polyval(np.polyfit(T_[k] - t, S_[k], 1), 0)) if 4 < i < len(way) - 5 else s, u) for i, (t, s, u) in enumerate(way) for k in [slice(max(0, i - 4), i + 5)]]
W2 = []
for (a, s0, u0), (b, s1, u1) in zip(way, way[1:]):
    for q in range(4): x = a + (b - a) * q / 4; W2.append((x, s0 + (s1 - s0) * q / 4, u0 + (u1 - u0) * q / 4))
A, got = touch(truth([r for r in R if 18 < r['v'] < 50]), W2, running([r['v'] for r in R])); km = (way[-1][1] - way[0][1]) / 1000 if way else 0
print(N, 'km %.2f touches %d pickups %s' % (km, len(A), got)); [print('  %.2f' % (x[0] - st['t0'] + T0), x[1:]) for x in A]
