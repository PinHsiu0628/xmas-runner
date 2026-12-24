"""Frame by frame before the hits of a recorded App game: the obstacles as they really were, where Santa really
was, every danger map, every wish (planner and imitation, at the same horizon) and the mouse command sent.
  python deaths.py GAME T0 T1 [--brain ../backups/x.py] [--set XR_X=1]     -> validation/deaths/GAME[-TAG].csv + a table
Open loop: the picture sequence is the recorded one, so a brain that would have steered elsewhere is judged
only on what it wants in the situation the old one got into. Obstacle truth: the top-down map of the same game
(realdata/maps, metres) and the metres on the screen; which row he touches is geometry, not hand-labelled."""
import argparse, csv, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE); sys.path[:0] = [BOT, HERE]
import hud, apptest
OFF = 12.0       # metres from the map's scan line to Santa's feet (slit.py: 10.5-13.4 at the clean hits, so +-0.07 s)
BODY = 0.13       # half his body, road half widths (hits: see js/entities.js, ~0.7 units of 5.78)
def objs(n):
    p = os.path.join(HERE, 'objects_all.json'); D = json.load(open(p)) if os.path.exists(p) else {}
    if n not in D:
        import objects; D[n] = objects.objects(n); json.dump(D, open(p, 'w'))
    return [o for o in D[n] if o[0] not in ('can', 'skate')]
def meters(n):
    d = hud.load(n); ok = np.isfinite(d['m']); t, m = d['t'][ok], d['m'][ok]
    def at(x):
        k = np.abs(t - x) < 0.8
        if k.sum() < 3: return np.nan, 23.0
        a, b = np.polyfit(t[k] - x, m[k], 1); return b, a
    return at, d
def pts(n):
    """video time of every picture: the clock the HUD readings use"""
    import subprocess
    o = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'packet=pts_time', '-of', 'csv=p=0', os.path.join(BOT, 'recordings', n, 'video.mp4')], capture_output=True, text=True).stdout
    return np.sort([float(x.strip(',')) for x in o.split()])
def imitation(n, brain):
    """what the imitation network wants, picture by picture (its own replay)"""
    d = apptest.collect_cached(os.path.join(BOT, 'recordings', n), brain, {'XR_IMIT': '1', 'XR_IMIT_PT': os.path.join(BOT, 'imitate', 'imit2_full.pt')}); os.environ.pop('XR_IMIT', None)    # the model those games were played with
    return {r['v']: r.get('tu') for r in d['rows']}
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('game'); ap.add_argument('t0', type=float); ap.add_argument('t1', type=float)
    ap.add_argument('--brain', default=os.path.join(BOT, 'brain.py')); ap.add_argument('--set', action='append', default=[]); ap.add_argument('--tag', default='')
    a = ap.parse_args(); n = a.game; env = dict(kv.split('=', 1) for kv in a.set); env.setdefault('XR_IMIT', '0')
    im = imitation(n, a.brain); d = apptest.collect_cached(os.path.join(BOT, 'recordings', n), a.brain, env)
    Z = np.load(os.path.join(HERE, 'santa', n + '.npz')) if os.path.exists(os.path.join(HERE, 'santa', n + '.npz')) else None
    V = pts(n); O = objs(n); at, H = meters(n); col = lambda u: int(np.clip(round((u - d['U0']) / d['DU']), 0, d['NC'] - 1)); out = []
    for r in d['rows']:
        if not a.t0 <= r['t'] <= a.t1 or 'u' not in r: continue
        vt = V[min(r['v'], len(V) - 1)]; m, sp = at(vt); lat = r['lat']; tu = Z is not None and r['v'] < len(Z['x']) and np.isfinite(Z['x'][r['v']]); su = float((Z['x'][r['v']] - .509) / .497) if tu else np.nan
        near = [(o[0], round((o[1] + OFF - m) / sp, 2), o[2], o[3]) for o in O if -0.15 < (o[1] + OFF - m) / sp < 1.1]
        hz, st = r.get('hz'), r.get('pst'); f = lambda u: '' if hz is None or u is None else round(float(hz[1:9, col(u)].max()), 2)     # the merged map, worst of the next ~0.5 s
        blk = lambda u: ' '.join(f'{k}@{s:.2f}s' for k, s, x0, x1 in near if s > lat - .05 and u is not None and x0 - BODY < u < x1 + BODY)
        g = lambda s: None if not r.get('pu') or not st else float(np.interp(s, st, r['pu']))
        e = H['e'][np.argmin(np.abs(H['t'] - vt))]; x = im.get(r['v'])
        out.append({'t': round(r['t'], 2), 'm': round(float(m), 1), 'battery': None if not np.isfinite(e) else int(e), 'santa_true': round(su, 2), 'santa_ai': round(r['u'], 2),
                    'obstacles(kind,s to hit,u0,u1)': '; '.join(f'{k} {s:+.2f}s [{x0:+.2f},{x1:+.2f}]' for k, s, x0, x1 in near),
                    'plan@.4s': None if g(.4 - lat) is None else round(g(.4 - lat), 2), 'plan_target': None if r.get('tu') is None else round(r['tu'], 2), 'imit@.4s': None if x is None else round(x, 2),
                    'map@here': f(r['u']), 'map@plan': f(r.get('tu')), 'map@imit': f(x), 'true@plan': blk(g(.4 - lat)), 'true@imit': blk(x), 'sent_dx': None if r.get('dx') is None else round(r['dx'], 1), 'lat': round(lat, 3)})
    os.makedirs(os.path.join(BOT, 'validation', 'deaths'), exist_ok=True); p = os.path.join(BOT, 'validation', 'deaths', n + ('-' + a.tag if a.tag else '') + '.csv')
    with open(p, 'w', newline='') as fo: w = csv.DictWriter(fo, out[0].keys()); w.writeheader(); w.writerows(out)
    for o in out: print(*[f'{k.split("(")[0]}={v}' for k, v in o.items() if k not in ('lat', 'm')], sep=' | ')
if __name__ == '__main__': main()
