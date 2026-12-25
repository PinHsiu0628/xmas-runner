"""Everything needed to find out afterwards why a real run went wrong, read from outside the AI (its code stays the accepted one).

versions(...)  -> for info.json: git commit, fingerprints of every file that decides how it plays, all XR_ settings, computer
expect(path)   -> [] or what differs from the accepted version (play.py --expect FILE refuses to start then)
extra(...)     -> per picture, added to brain.snapshot() (which has the danger map 'hz', the plan 'pu'/'pst', target 'tu', edges, boxes, battery):
  dt        s since the picture before            rate_raw, wide  road speed: this picture's readings that disagreed (FLOW_FIX)
  x_seen    where the picture shows Santa (px of the AI's small picture), x_pred where the moves sent put him, x_used what it steered from,
  x_raw     the reading before the outward/speed correction;  feet = his feet's row;  road = [half width there, middle there, horizon row]
  road_doubt, road_n   the road model's last fit disagreed; how often it was replaced
  shields   [[s until it reaches him, u from, u to, times seen, in front of a wall 0-1, s since last seen], ...]
  safe      the safety layer's decision (null: layer off)
  lead      the steering lead in force, s;  dt_avg what it was worked out from;  ff  the feed-forward was allowed to act
  cmd       mouse move decided on this picture (AI px);  open [[age s, dx], ...] moves sent whose effect is not visible yet
  lat, gain, hard   answer time believed, mouse ratio, how far out he can go;  hit  s since the last red flash
  mp        real pointer place;  prev = the picture before: [picture taken, decided, moves sent, record made] in ms after its t"""
import hashlib, json, os, platform, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ('play.py', 'macio.py', 'recorder.py', 'flightrec.py', 'safety.py', 'hazard/net.py', 'hazard/hazard.pt', 'vision/seg.py', 'vision/seg.pt')
PLAYS = ('brain', 'safety.py', 'hazard/net.py', 'hazard/hazard.pt', 'vision/seg.py', 'vision/seg.pt')      # these decide where he goes
def md5(p):
    try: return hashlib.md5(open(p, 'rb').read().replace(b'\r\n', b'\n') if p.endswith('.py') else open(p, 'rb').read()).hexdigest()
    except OSError: return None
def settings(): return {k: v for k, v in sorted(os.environ.items()) if k.startswith('XR_') or k == 'HZ_PT'}
def prints(brain_file):
    d = {f: md5(os.path.join(HERE, f)) for f in FILES}; d['brain'] = md5(brain_file); return d
def versions(brain_file, memory=None, args=None, seg=None, haz=None):
    def git(*a):
        try: return subprocess.run(['git', '-C', HERE, *a], capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception: return None
    try: import torch; tv = torch.__version__
    except ImportError: tv = None
    return {'commit': git('rev-parse', 'HEAD'), 'changed_files': (git('status', '--porcelain', '--untracked-files=no') or '').splitlines()[:40], 'brain_file': os.path.relpath(brain_file, HERE),
            'md5': prints(brain_file), 'settings': settings(), 'memory': memory, 'args': args, 'device': [str(getattr(seg, 'dev', None)), str(getattr(haz, 'dev', None))],
            'python': sys.version.split()[0], 'torch': tv, 'mac': platform.mac_ver()[0], 'cpu': platform.machine()}
def expect(path, brain_file):
    E = json.load(open(path)); P = prints(brain_file); S = settings(); bad = [f'{f}：是 {str(P.get(f))[:8]}，驗收版是 {E["md5"].get(f, "?")[:8]}' for f in PLAYS if P.get(f) != E['md5'].get(f)]
    for k in sorted(set(S) | set(E['settings'])):
        if k not in ('XR_BRAIN_DIR',) and S.get(k) != E['settings'].get(k): bad.append(f'設定 {k}：是 {S.get(k)}，驗收版是 {E["settings"].get(k)}')
    return bad
def r(v, n=3):
    try: return round(float(v), n)
    except (TypeError, ValueError): return None
class Flight:
    def __init__(self, mod): self.B, self.t, self.prev = mod, None, None
    def done(self, *ms): self.prev = [round(1000 * m, 1) for m in ms]
    def extra(self, b, info, t, mp=None):
        try: return self._extra(b, info or {}, t, mp)
        except Exception as e: return {'flight_error': repr(e)[:200]}          # never stop the game for a note
    def _extra(self, b, info, t, mp):
        B, g = self.B, getattr; s, rd = b.santa, b.road; out = {'dt': r(t - self.t, 4) if self.t else None}; self.t = t
        out['prev'] = self.prev; out['mp'] = [r(v, 1) for v in mp] if mp else None
        if s.ok:
            out.update(x_seen=r(g(b, 'santa_seen_x', None), 2), x_pred=r(g(b, 'santa_pred_x', None), 2), x_used=r(s.x, 2), x_raw=r(g(b, 'santa_raw_x', None), 2), feet=r(s.yfeet, 1))
        if rd.valid and s.ok: out['road'] = [r(rd.hw(s.yfeet), 2), r(rd.x_at(0.0, s.yfeet), 2), r(rd.yh, 2)]
        out['road_doubt'] = int(bool(g(rd, 'doubt', False))); out['road_n'] = rd.version
        out['wide'] = [[r(t - p[0], 2), r(p[1], 1)] for p in g(b, 'wide', [])] or None
        out['shields'] = [[r(e[0] - t), r(e[1]), r(e[2]), int(e[3]), r(e[5], 2), r(t - e[4], 2)] for e in g(b, 'shields', []) or []]
        out['safe'] = info.get('safe'); da = g(b, 'dt_avg', B.HZ_LEAD_DT0); out['dt_avg'] = r(da, 4)
        out['lead'] = r(max(0.0, B.HZ_LEAD + B.HZ_LEAD_K * (da - B.HZ_LEAD_DT0)), 4); out['ff'] = r(g(B, 'STEER_FF', 0), 2)
        c = b.cmds; out['cmd'] = r(c[-1][1], 2) if c and c[-1][0] == t else 0.0; out['open'] = [[r(t - a, 3), r(d, 2)] for a, d in c if a > t - b.lat]
        out['lat'], out['gain'], out['hit'] = r(b.lat, 3), r(b.gain, 3), r(t - b.bar.flash_t, 2) if t - b.bar.flash_t < 30 else None
        return out
if __name__ == '__main__':      # python flightrec.py make BRAIN_DIR   (with the settings to be accepted set): writes BRAIN_DIR/expect.json
    d = os.path.join(HERE, sys.argv[2]); P = prints(os.path.join(d, 'brain.py')); json.dump({'md5': {k: P[k] for k in PLAYS}, 'settings': {k: v for k, v in settings().items() if k != 'XR_BRAIN_DIR'}}, open(os.path.join(d, 'expect.json'), 'w'), indent=1); print(open(os.path.join(d, 'expect.json')).read())
