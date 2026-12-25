"""For each collision in the simulator: when did the plan still avoid it?  why.py SEED GAMES CAP [k=v ...]"""
import sys, os; sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from sim import *; from multiprocessing import Pool
def one(a):
    seed, g, cap, opt = a; tr = []; w = play(seed, g, cap, opt, trace=tr, file=os.environ.get('ROAD', 'course.json')); out = []
    for h in w.hits:
        th = next((q[0] for q in tr if q[1] >= h[0]), None)
        if th is None: th = tr[-1][0]
        L = [q for q in tr if th - 1.6 < q[0] <= th + .05]; o = [f"== game {g} hit {h}"]
        near = [r for r in w.R if abs(r[1] - h[0]) < 14]; o.append('   road: ' + ' '.join(f"{r[0]}@{r[1] - h[0]:+.1f}[{','.join('%.2f' % x for x in r[2:])}]" for r in near))
        for q in L[::4]: o.append('   -%.2fs s%+.1f v %.1f u %.2f plan-start %.2f hits %d sh %d | way %s' % (th - q[0], q[1] - h[0], q[2].v, q[2].u, q[3], q[5], q[2].shield, ' '.join('%.2f' % x for x in q[4][:48:4])))
        out.append('\n'.join(o))
    return out
if __name__ == '__main__':
    opt = {k: float(v) for k, v in (x.split('=') for x in sys.argv[4:])}
    with Pool(6) as P:
        for r in P.imap(one, [(int(sys.argv[1]), g, float(sys.argv[3]), opt) for g in range(int(sys.argv[2]))]):
            for x in r: print(x)
