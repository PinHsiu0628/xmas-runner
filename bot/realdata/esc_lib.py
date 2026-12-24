"""Shared by esc.py and esc_show.py: reading the last seconds before a hit (testbench XR_ESC)."""
import pickle
import numpy as np
NC = 120; COL = -1.25 + (np.arange(NC) + .5) * 2.5 / NC
def load(fn):
    out = []; f = open(fn, 'rb')
    while True:
        try: out.append(pickle.load(f))
        except EOFError: return out
def truth(f):
    """rows 0.1..2.0 s from the picture, columns as the planner's; True = danger"""
    raw = np.frombuffer(bytes.fromhex(f['hx']), np.uint8); H = np.unpackbits(raw[:160], bitorder='little').reshape(20, 64)
    j = np.clip(np.round(np.interp(COL, f['us'], np.arange(64))).astype(int), 0, 63); return H[:, j] > 0
def tu(d, px):
    """true place in the AI's units: the picture column of his true x"""
    F = [y for y in d['fr'] if y['us']]; y = F[-1]; x = np.polyval(np.polyfit([a['px'] for a in F], [a['sx'] for a in F], 1), px); return float(np.interp(x / y['w'] * 64 - .5, np.arange(64), y['us']))
