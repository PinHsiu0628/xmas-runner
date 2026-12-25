"""Is there as much on the bench's roads as on the App's?  python density.py MANIFEST...   things per km after 900 m: the two long recordings,
the pieces cut from them, and the made roads (metres of the App). Batteries that lie on one another (< 1 m, same place) count once."""
import json, collections, glob, os, sys, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); K = 26 / 23; C = json.load(open(f'{H}/course.json')); n = C['n']; P = json.load(open(f'{H}/objects.json')); KS = ('can', 'skate', 'wall', 'spikes', 'ice', 'fence', 'flame', 'saw', 'shield')
def show(nm, c, km): print('%-34s %6.1f km ' % (nm, km), '  '.join('%s %4.1f' % (k, c[k] / km) for k in KS))
def dup(O): c = [o for o in O if o[0] == 'can']; return sum(any(abs(a[1] - b[1]) < 1 and abs(a[2] - b[2]) < .12 for b in c[i + 1:i + 4]) for i, a in enumerate(c))
for g, O in P.items():
    O = [o for o in O if o[1] > 900]; end = max(o[1] for o in O); show('recording ' + g, collections.Counter(o[0] for o in O), (end - 900) / 1e3)
    cov = [(float(p['from'].split('@')[1]), p['len'], p) for p in C['pieces'][:n] if p['from'].split('@')[0] == g]; L = sum(l for _, l, _ in cov); ins = [o for o in O if any(a <= o[1] < a + l for a, l, _ in cov)]
    show('  same, only where pieces are', collections.Counter(o[0] for o in ins), L / 1e3); show('  its pieces', collections.Counter(o[0] for _, _, p in cov for o in p['objects']), L / 1e3); print('   batteries counted twice', dup(O), 'of', sum(o[0] == 'can' for o in O))
for m in sys.argv[1:]:
    c, km, had, orig = collections.Counter(), 0, collections.Counter(), 0
    for f in glob.glob(f'{H}/manifests/{m}/[0-9]*.json'):
        M = json.load(open(f))
        for p in M.get('pieces', []) if isinstance(M, dict) else []:
            if isinstance(p['id'], str) or p['d0'] < 1000 * K: continue
            c.update(o['k'] for o in p['objs']); km += p['len'] / K / 1e3; had.update(o[0] for o in C['pieces'][p['id']]['objects']); orig += C['pieces'][p['id']]['len'] / 1e3
    show('made roads ' + m, c, km); show('  the same pieces unstretched', had, orig)
