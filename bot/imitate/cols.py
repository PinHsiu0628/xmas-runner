"""Obstacle cover by screen column (rows 40..112 of the 160-row maps), per mille: python cols.py NAME=npz ..."""
import sys
import numpy as np
for a in sys.argv[1:]:
    n, p = a.split('=', 1)
    M = np.load(p)['maps'][::5, 0, 40:112]
    v = (M > 127).mean((0, 1)).reshape(20, 4).mean(1) * 1000
    print(f'{n:>6}', ' '.join(f'{int(x):3d}' for x in v))
