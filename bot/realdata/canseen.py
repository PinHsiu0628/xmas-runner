"""Does the AI find the App's batteries and tell them from skates on the App's own pictures?  python canseen.py GAME [XR_X=1 ...]
Truth: the game's top-down map (cans/skates with metres and place)."""
import io, json, os, re, sys, contextlib, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); B = os.path.dirname(H); sys.path[:0] = [H, B]
os.environ['XR_PICK_LOG'] = '1'; import apptest, deaths
g = sys.argv[1]; env = dict(kv.split('=', 1) for kv in sys.argv[2:]); env.setdefault('XR_IMIT', '0'); os.environ.update(env)
buf = io.StringIO()
import brain
with contextlib.redirect_stdout(buf): d = apptest.collect(f'{B}/recordings/{g}', brain)
PK = [(float(a), float(u), k) for a, u, k in re.findall(r'PK (\S+) u(\S+) hw\S+ (skate|can)', buf.getvalue())]
V = deaths.pts(g); at, _ = deaths.meters(g); D = json.load(open(H + '/objects_all.json'))[g]; T0 = __import__('replay').load(f'{B}/recordings/{g}')[1][0]['t']; rows = [r for r in d['rows'] if 'u' in r]; t0 = rows[0]['t']; T = np.array([r['t'] for r in rows]); VT = np.array([V[min(r['v'], len(V) - 1)] for r in rows])
seen = []
for a, u, k in PK:
    vt = np.interp(a - T0, T, VT); m, _ = at(vt); seen.append((m - deaths.OFF, u, k))
lo, hi = at(VT[0])[0], np.nanmax([at(v)[0] for v in VT]); n = {}
for o in D:
    if o[0] not in ('can', 'skate') or not 830 < o[1] < hi - 5: continue
    c = [s for s in seen if abs(s[0] - o[1]) < 4 and abs(s[1] - (o[2] + o[3]) / 2) < .25]; k = n.setdefault(o[0], [0, 0, 0]); k[0] += 1; k[1] += bool(c); k[2] += any(s[2] == o[0] for s in c)
print(' seen:', [(round(m), u, k) for m, u, k in seen if 860 < m < 1060][:14]); print(' road:', [(o[0], round(o[1]), round((o[2] + o[3]) / 2, 2)) for o in D if o[0] in ('can', 'skate') and 860 < o[1] < hi][:14])
print(g, 'lines', len(PK), {k: '%d on the road, %d found, %d named right' % tuple(v) for k, v in n.items()})
