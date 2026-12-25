"""Bird's-eye pictures of what the eyes see.  show.py NAME T0 COUNT STEP OUT.png"""
import sys, os; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from vid import *; from eyes import *
def draw(e, z, d0=-6, d1=72, k=2):
    im = np.clip(e.colour(d0, d1), 0, 255); im = np.repeat(np.repeat(im, k, 0), k, 1).astype(np.uint8)
    def rect(u0, u1, a, b, c):
        X0, X1 = (int((np.clip(u, -1.3, 1.29) + 1.3) / .02 * k) for u in (u0, u1)); Y0, Y1 = (int(np.clip((d1 - (d - z.s)) / .25 * k, 0, im.shape[0] - 1)) for d in (b, a)); im[Y0:Y0 + 2, X0:X1] = c; im[Y1:Y1 + 2, X0:X1] = c; im[Y0:Y1, X0:X0 + 2] = c; im[Y0:Y1, X1:X1 + 2] = c
    for o in z.solid: rect(*o, (255, 0, 0))
    for r in z.saws: rect(r[0] - .16, r[0] + .16, r[1], r[1] + 1, (255, 0, 255))
    for f in z.fires:
        rect(f[0] - .05, f[0] + .05, f[1], f[1] + 1.5, (255, 140, 0))
        if f[2]:
            th = f[2][-1][1]
            for R in np.arange(-5, 5, .3): rect(f[0] + R * math.cos(th) / 5.1, f[0] + R * math.cos(th) / 5.1 + .02, f[1] + R * math.sin(th), f[1] + R * math.sin(th) + .1, (255, 255, 0))
    for q in z.picks: rect(q[1] - .1, q[1] + .1, q[2], q[2] + 2, [(0, 255, 255), (255, 215, 0), (0, 255, 0), (255, 255, 255)][q[0]])
    rect(z.u - .09, z.u + .09, z.s - .3, z.s + .3, (0, 0, 255)); return im
if __name__ == '__main__':
    n, t0, cnt, step, out = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
    e = Eyes(); P = []; nx = t0 + 2.0; import time; tm = []
    for t, f in frames(n, t0, 2.2 + cnt * step):
        a = time.time(); z = e.look(f, t); tm.append(time.time() - a)
        if t >= nx and len(P) < cnt: P.append(np.pad(draw(e, z), ((0, 0), (0, 6), (0, 0)))); nx += step; print('%.1f s=%.1f v=%.1f u=%.2f e=%s sh=%d solid=%d saws=%s q=%.2f' % (t, z.s, z.v, z.u, z.energy, z.shield, len(z.solid), [(round(a, 2), round(c, 2)) for a, b, c in z.saws], z.q))
    save(out, np.concatenate(P, 1)); print('ms %.2f' % (1e3 * np.mean(tm)))
