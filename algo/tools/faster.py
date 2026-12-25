"""Does the program notice the speed upgrade?  A recording's pictures, handed over faster than they were made.  faster.py NAME T0 SECONDS"""
import sys, os; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import numpy as np
from vid import frames
from eyes import Eyes
n, a, d = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
for up in (1.0, 1.05, 1.1, 1.2):
    e = Eyes(); L = []; V = []; first = None
    for t, f in frames(n, a, d):
        z = e.look(f, t / up); L.append(z.moving); V.append((z.rush, z.v)); first = first or (z.base != 23.0 and t / up - a / up) or None
    r = [v for q, v in V if q]; print('x%.2f  base %.1f (true %.1f, noticed after %s s)  skating %.1f (true %.1f)  running recognised %.0f%%  skating pictures %d of %d, top %.1f m/s' % (up, e.base, 23 * up, first and round(first, 1), e.fastv, 34.5 * up, 100 * np.mean(L), len(r), len(V), max(v for _, v in V)))
