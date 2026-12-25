import sys, os; sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from vid import *; from eyes import *
e = Eyes(); n, t0, t1 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
for t, f in frames(n, t0, t1 - t0):
    z = e.look(f, t)
A = np.empty((160, 9), np.float32); O = np.zeros((160, 7), np.float32); k = ct.c_int(0); m = C.extract(ct.byref(e.map), ct.c_double(e.s), p(O), 160, p(A), 160, ct.byref(k))
print('map u hw d0 d1 n mid seen r-b'); print(A[:k.value].round(2)); print(O[:m].round(2))
