"""Is a recording enough to repeat a run exactly?  Gives the same program the recorded pictures, times and memory again and compares what it
decides.   python recheck.py RECORDING     (settings and program are taken from the recording itself)"""
import gzip, json, os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); d = sys.argv[1]; I = json.load(open(d + '/info.json')); V = I['version']
for k in [k for k in os.environ if k.startswith('XR_')]: del os.environ[k]
os.environ.update(V['settings']); sys.path[:0] = [os.path.dirname(os.path.join(HERE, V['brain_file'])), HERE]
from brain import Brain
from vision.seg import Seg
from hazard.net import Hazard
E = []
for l in gzip.open(d + '/ai.jsonl.gz', 'rt'):
    e = json.loads(l)
    if 'log' not in e: E.append(e)
b = Brain(memory=V['memory'], log=lambda m: None, learn=True, seg=Seg(os.path.join(HERE, 'vision/seg.pt')), haz=Hazard(os.path.join(HERE, 'hazard/hazard.pt'))); b.safe = True; b.wait_user = not V['args']['auto_start']; b._responsive = lambda t: True
f = I['videos'][0]; n = f['w'] * f['h'] * 3; np.random.seed(I.get('np_seed', 0)); p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', os.path.join(d, f['file']), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); k = -1; D = []
for e in E:
    while k < e['v']: buf = p.stdout.read(n); k += 1
    b.step(np.frombuffer(buf, np.uint8).reshape(f['h'], f['w'], 3).copy(), e['t']); s = b.snapshot({})
    if e.get('tu') is not None: D.append((abs(s['tu'] - e['tu']) if s.get('tu') is not None else np.nan, abs(s['u'] - e['u']) if s.get('u') is not None else np.nan))
D = np.array(D); ok = np.isfinite(D[:, 0]); print('pictures %d, driven %d, driven again %d | target differs: median %.4f p95 %.4f u, same to 0.02 on %.1f%% | place p95 %.4f u | pictures sharing a video frame: %d' % (len(E), len(D), ok.sum(), np.median(D[ok, 0]), np.percentile(D[ok, 0], 95), 100 * np.mean(D[ok, 0] < .02), np.percentile(D[ok, 1], 95), len(E) - len({(e.get('vf'), e.get('v')) for e in E})))
p.kill()
