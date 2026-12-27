"""Does the program notice the speed upgrade?  A recording's pictures, handed over faster than they were made.  faster.py NAME T0 SECONDS"""
import sys, os; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import numpy as np
from vid import frames
from eyes import Eyes
B = float(os.environ.get('BASE', 23))                   # his running speed in that recording
n, a, d = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
for up in [float(x) for x in sys.argv[4:]] or (1.0, 1.2, 1.37, 1.5):
    e = Eyes(); L = []; V = []; first = None
    for t, f in frames(n, a, d):
        z = e.look(f, t / up); L.append(z.moving); V.append((z.rush, z.v)); first = first or (z.base != 23.0 and t / up - a / up) or None
    r = [v for q, v in V if q]; print('x%.2f  base %.1f (true %.1f, noticed after %s s)  skating %.1f (true %.1f)  running recognised %.0f%%  skating pictures %d of %d, top %.1f m/s' % (up, e.base, B * up, first and round(first, 1), e.fastv, 1.5 * B * up, 100 * np.mean(L), len(r), len(V), max(v for _, v in V)))
