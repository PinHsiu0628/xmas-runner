"""Run the eyes over a recording and keep every scene.  scan.py NAME [T0 T1] -> runs/scan-NAME-T0.pkl"""
import sys, os, pickle, time; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from vid import *; from eyes import *
n = sys.argv[1]; t0 = float(sys.argv[2]) if len(sys.argv) > 2 else 0; t1 = float(sys.argv[3]) if len(sys.argv) > 3 else None
e = Eyes((-.0236, -.0419, 1.0446, 1.0526)) if n.startswith('phone') else Eyes(); R = []; tm = []
for t, f in frames(n, t0, t1 and t1 - t0, *((30, (402, 874)) if n.startswith('phone') else ())):
    a = time.time(); z = e.look(f, t); tm.append(time.time() - a)
    R.append(dict(t=t, s=z.s, v=z.v, u=z.u, q=z.q, e=z.energy, sh=z.shield, mass=e.mass, solid=z.solid, rails=z.rails, saws=z.saws, fires=[(a, b, (c[-1] if c else None), d) for a, b, c, d in z.fires], picks=z.picks, skates=z.skates, fast_in=z.fast_in, fast_left=z.fast_left))
os.makedirs(os.path.join(ROOT, 'algo/runs'), exist_ok=True); pickle.dump(R, open(f'{ROOT}/algo/runs/{"held" if n.startswith("phone") else "scan"}-{n}-{int(t0)}.pkl', 'wb')); print(n, t0, len(R), 'ms %.1f p99 %.1f' % (1e3 * np.mean(tm), 1e3 * np.percentile(tm, 99)))
