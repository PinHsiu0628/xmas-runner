"""Loads the C parts (compiled on first use with the system's clang; no packages needed beyond numpy)."""
import ctypes as ct, hashlib, os, subprocess
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
def lib(name):
    src = os.path.join(HERE, name + '.c'); h = hashlib.sha1(open(src, 'rb').read()).hexdigest()[:10]; out = os.path.join(HERE, 'build', f'{name}-{h}.so')
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True); tmp = f'{out}.{os.getpid()}'
        subprocess.run(['clang', '-O3', '-ffast-math', '-march=native', '-w', '-shared', '-fPIC', '-o', tmp, src], check=True); os.replace(tmp, out)
    return ct.CDLL(out)
def p(a, t=ct.c_float): return a.ctypes.data_as(ct.POINTER(t))
