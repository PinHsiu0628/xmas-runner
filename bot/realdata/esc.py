"""python esc.py DUMP.*.pkl : was each hit still avoidable, until when, and what was wrong at that moment?
(testbench XR_ESC=DUMP). For every picture of the last 2.5 s the game's own danger map says from which places a way
through the next 2 s exists (worked backwards from the far end: the viability kernel, sideways speed V half widths/s).
last way out = the last picture from which he, once the commands already sent have arrived, still had one. Then:
  seen wrong  : his map called the cells his plan went through free, the truth says danger
  planned hit : his own map showed the danger and he planned through it all the same
  steered off : the plan was free in truth; he was not where it wanted him"""
import glob, pickle, sys, json, collections
import numpy as np
V = 6.0; NC = 120; COL = -1.25 + (np.arange(NC) + .5) * 2.5 / NC
def truth(f):
    raw = np.frombuffer(bytes.fromhex(f['hx']), np.uint8); H = np.unpackbits(raw[:160], bitorder='little').reshape(20, 64); us = np.array(f['us'])
    j = np.clip(np.round(np.interp(COL, us, np.arange(64))).astype(int), 0, 63); return H[:, j] > 0       # rows: 0.1..2.0 s from the picture
def viable(D, v=V):
    m = int(round(v * .1 / (2.5 / NC))); ok = [None] * 20; nxt = np.ones(NC, bool)
    for k in range(19, -1, -1): ok[k] = nxt & ~D[k]; nxt = np.convolve(ok[k], np.ones(2 * m + 1), 'same') > 0
    return ok
R = []
for fn in [g for a in sys.argv[1:] for g in glob.glob(a)]:
    f = open(fn, 'rb')
    while True:
        try: d = pickle.load(f)
        except EOFError: break
        th = d['h']['now']; F = [x for x in d['fr'] if x['hx'] and x['us'] and 0 <= th - x['t'] < 2.5]; last = None; wide = None
        for x in F:
            D = truth(x); ok = viable(D); k0 = max(0, int(round((x['lat']) / .1)) - 1)       # first row the new commands can change
            later = [y['px'] for y in F if y['t'] >= x['t'] + x['lat'] - .026][:1]; px = later[0] if later else F[-1]['px']
            fit = np.polyfit([y['px'] for y in F], [y['u'] for y in F], 1) if np.ptp([y['px'] for y in F]) > .3 else (.185, 0); u = np.polyval(fit, px)
            c = int(np.clip(round((u + 1.25) / 2.5 * NC - .5), 0, NC - 1)); lo = max(0, c - 1)
            if ok[k0][lo:c + 2].any(): last = (x, D, u, ok)
        e = dict(kind=d['h']['kind'], game=d['game'], dist=round(d['dist'] or 0), sh=d['h'].get('sh'))
        if last is None: e.update(cls='no way out in the last 2.5 s'); R.append(e); continue
        x, D, u, ok = last; e['last'] = round(th - x['t'], 2)
        if x['plan'] is None: e['cls'] = 'no plan'; R.append(e); continue
        st, pa = x['plan']; pa = np.asarray(pa, int); rows = np.clip(np.round((x['lat'] + st) / .1).astype(int) - 1, 0, 19); near = st <= max(.15, th - x['t'] - x['lat'] + .1)
        bad = [k for k in range(1, len(st)) if near[k] and D[rows[k], pa[k]]]; e['u'] = round(float(u), 2); e['plan'] = [round(float(COL[p]), 2) for p in pa[:12:2]]
        if not bad: e['cls'] = 'steered off'
        else:
            s_ = x['H'][bad[0], pa[bad[0]]] if x['H'] is not None else -1; e['his'] = round(float(s_), 2); e['at'] = round(float(st[bad[0]]), 2)
            run = 1
            while bad[0] + run < len(st) and bad[0] + run in bad: run += 1
            e['bad_s'] = round(run * .05, 2); e['cls'] = 'planned hit' if s_ > .5 else 'seen wrong'
        e['free'] = [round(float(COL[c]), 2) for k in [rows[1]] for c in np.flatnonzero(ok[k])[[0, -1]]] if ok[rows[1]].any() else None
        R.append(e)
C = collections.Counter(e['cls'] for e in R); print(len(R), 'hits:', dict(C)); [print(json.dumps(e)) for e in sorted(R, key=lambda e: e['cls'])]
