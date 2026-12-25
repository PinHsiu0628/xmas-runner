"""The road speed today's brain reads in the recorded App games, picture by picture (nothing is played).
python rate_app.py 0|1 : without / with XR_FLOW_FIX -> how long after the dash the reading stays wrong. 'right' = within 25% of the
running median of the last-but-one part of the game (hazards and skates change it by 1.5, counted as right too)."""
import os, sys, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE); sys.path[:0] = [BOT, HERE]
f = sys.argv[1]; os.environ['XR_FLOW_FIX'] = f; import apptest
E = dict(l.split()[1].split('=') for l in open(BOT + '/app_new.env') if l.startswith('export')); E['XR_FLOW_FIX'] = f; E['XR_STEER_FF'] = '1'; os.environ.update(E)
tot = [0, 0]
for g in sys.argv[2:] or ['20261222-021237', '20261222-021323', '20261222-050824', '20261222-224349', '20261223-003605', '20261223-012326']:
    R = [r for r in apptest.collect_cached(BOT + '/recordings/' + g, BOT + '/brain.py', E)['rows'] if r.get('rec_state') == 'play']
    if not R: print(g, 'no play'); continue
    t = np.array([r['t'] for r in R]) - R[0]['t']; v = np.array([r.get('rate', np.nan) for r in R]); end = t[-1] - 2.5
    ref = np.nanmedian(v[(t > 3) & (t < end)]); ok = (np.abs(v / ref - 1) < .25) | (np.abs(v / ref / 1.5 - 1) < .2) | (np.abs(v / ref * 1.5 - 1) < .15); k = t < end; bad = k & ~ok
    tot[0] += bad.sum(); tot[1] += k.sum()
    print(g, 'fix', f, 'ref %.1f' % ref, 'wrong %d/%d pictures' % (bad.sum(), k.sum()), 'first 3 s: ' + ' '.join('%.0f' % x for x in v[t < 3][::4]), '| last wrong at %.1f s' % (t[bad].max() if bad.any() else 0))
print('all', f, 'wrong %.1f%%' % (100 * tot[0] / tot[1]))
