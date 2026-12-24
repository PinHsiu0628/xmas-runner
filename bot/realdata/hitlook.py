"""python hitlook.py DUMP [n]: the plans in the last 0.8 s before each hit (testbench XR_HITDUMP=file).
Per picture: time to the hit, where he is (AI u), target, delay used, the danger at the obstacle's column by time, the plan."""
import pickle, sys
import numpy as np
f = open(sys.argv[1], 'rb'); k = 0
while True:
    try: d = pickle.load(f)
    except EOFError: break
    k += 1
    if len(sys.argv) > 2 and k > int(sys.argv[2]): break
    h = d['h']; a, b = d['fit'] or (0.176, 0); u0, u1 = sorted((a * (h['x'] - h['hw'] - .5) + b, a * (h['x'] + h['hw'] + .5) + b)); print('\nHIT %s blocks AI-u %.2f..%.2f, he was at %.2f' % (h['kind'], u0, u1, a * h['px'] + b))
    for e in d['trace']:
        t, u, tu, rate, path, H, lat = e[:7]; q = h['now'] - t
        if q > .75 or H is None: continue
        H = np.asarray(H, float); col = lambda x: int(np.clip(round((x + 1.25) / 2.5 * 120 - .5), 0, 119)); c = col(np.clip(a * h['px'] + b, u0 + .02, u1 - .02))
        print(' -%.2fs u %+.2f -> %+.2f lat %.3f v %.0f | hit is at st %.2f | danger there st0.. %s | plan %s' % (q, u, tu, lat, rate, q - lat, ' '.join('%2.0f' % (99 * v) for v in H[:14, c]), ' '.join('%+.2f' % x for x in path[:10])))
