"""Time brain.step on frames of a recording (where the AI's time goes): python prof.py REC_DIR [N]"""
import cProfile, json, os, pstats, subprocess, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE); sys.path.insert(0, BOT)
from brain import Brain
from vision.seg import Seg, DEFAULT
from hazard.net import Hazard, DEFAULT as HZ
from recorder import find_ffmpeg
rec, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 400
v = json.load(open(os.path.join(rec, 'info.json'), encoding='utf-8'))['videos'][0]
W, H = v['w'], v['h']
dec = subprocess.Popen([find_ffmpeg(), '-loglevel', 'quiet', '-i', os.path.join(rec, v['file']), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
frames = []
while len(frames) < n:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    frames.append(np.frombuffer(b, np.uint8).reshape(H, W, 3))
dec.kill()
b = Brain(memory=None, log=lambda m: None, learn=False, seg=Seg(DEFAULT), haz=Hazard(HZ))
print('frames', len(frames), W, H)
for i, f in enumerate(frames[:30]): b.step(f, i / 15)
pr = cProfile.Profile(); t0 = time.time(); pr.enable()
for i, f in enumerate(frames[30:]): b.step(f, 2 + i / 15)
pr.disable(); dt = (time.time() - t0) / max(1, len(frames) - 30)
print(f'{dt*1000:.1f} ms per step')
st = pstats.Stats(pr).sort_stats(sys.argv[3] if len(sys.argv) > 3 else 'cumulative')
st.print_stats(30)
if len(sys.argv) > 4:
    st.print_callers(sys.argv[4])
