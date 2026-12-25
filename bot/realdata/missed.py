"""Which batteries does he leave, and could he have had them?  python missed.py MANIFEST RESULT.json ...
By place on the road (half widths); 'free': no obstacle within 12 units before to 6 after at the battery's own place +- his body;
'reachable': from where he was 1.2 s earlier at 5 u/s sideways, straight across, touching nothing standing (flames and saws left out)."""
import json, os, sys, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); UX = 5.78; PH = .5; K = 26 / 23
def ext(o):
    if 'a' in o: return o['a'], o['b']
    if o['k'] == 'saw': return -UX, UX                       # goes from side to side
    w = o.get('w', 1.0) / 2; return o['x'] - w, o['x'] + w
for f in sys.argv[2:]:
    B = {}; km = 0
    for r in json.load(open(f))['runs']:
        P = [o for p in json.load(open(f'{H}/manifests/{sys.argv[1]}/{r["game"]}.json'))['pieces'] for o in p['objs']]; end = r['dist']; km += max(0, (end - 900 * K) / K / 1000)
        obs = [(o['d'], *ext(o), o['k']) for o in P if o['k'] not in ('can', 'skate', 'shield', 'magnet', 'goal')]; mi = {(round(m[0]), round(m[1], 1)): m for m in r.get('missed') or []}
        for o in P:
            if o['k'] != 'can' or not 900 * K < o['d'] < end - 3: continue
            m = next((v for (d, x), v in mi.items() if abs(d - o['d']) < 2 and abs(x - o['x']) < .3), None); z = '%.1f' % (min(1.05, abs(o['x']) / UX) // .15 * .15); b = B.setdefault(z, [0, 0, 0, 0]); b[0] += 1
            if m is None: continue
            b[1] += 1; near = [q for q in obs if -12 < q[0] - o['d'] < 6 and q[1] - PH < o['x'] < q[2] + PH]; b[2] += not near
            x0 = m[2]; t = abs(o['x'] - x0) / 5.0
            if not near and t < 1.2:
                w = [q for q in obs if -31 < q[0] - o['d'] < 6 and q[3] not in ('flame', 'saw')]; b[3] += not any(min(x0, o['x']) - PH < q[2] and q[1] < max(x0, o['x']) + PH for q in w)
    print(os.path.basename(f)[:-5], 'km %.0f' % km); T = np.zeros(4)
    for z in sorted(B): T += B[z]; print('   |u| from %s: on the road %4.1f/km, left %4.1f/km (%2.0f%%), of these free %4.1f, reachable at ease %4.1f' % (z, B[z][0] / km, B[z][1] / km, 100 * B[z][1] / B[z][0], B[z][2] / km, B[z][3] / km))
    print('   together: on the road %.1f, left %.1f, free %.1f, reachable at ease %.1f a km' % tuple(T / km))
