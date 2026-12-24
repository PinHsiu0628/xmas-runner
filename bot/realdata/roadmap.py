"""Unroll an App recording into a top-down map of the road, metre by metre.

The camera never moves, so one thin line across the picture at a fixed height sees each metre of the
road exactly once; with the metres read from the HUD that line's history is a map (rows = metres,
columns = across the road, u -1..1). Obstacle = the picture network's class there. Maps of two games
can then be laid over each other: same course or not.

  python roadmap.py NAME [NAME...] [--to SECONDS]     ->  maps/NAME.npz
"""
import argparse, os, subprocess, sys, glob
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE)
sys.path.insert(0, BOT); sys.path.insert(0, HERE)
NU = 64; US = np.linspace(-1.15, 1.15, NU); YS = 0.50          # the line's height (share of the picture)
RES = 0.5                                                       # metres per map row
def edges(y): return 0.5066 - 0.694 * y, 0.5110 + 0.7256 * y    # the road's edges, shares of the width
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('names', nargs='+'); ap.add_argument('--to', type=float, default=1e9); a = ap.parse_args()
    import torch, torchdev
    from vision.model import SegNet
    from imitate.make_data import seg_maps
    from hud import load
    dev = torchdev.pick(); net = SegNet(); net.load_state_dict(torch.load(os.path.join(BOT, 'vision', 'seg.pt'), map_location='cpu')['state']); net.eval().to(dev)
    os.makedirs(os.path.join(HERE, 'maps'), exist_ok=True)
    for n in a.names:
        src = os.path.join(BOT, 'recordings', n, 'video.mp4') if not n.startswith('phone') else glob.glob(os.path.join(BOT, '..', 'source', 'ScreenRecording_12-23-2026*.MP4'))[0]
        W, H, FPS = 432, 952, 30
        p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', src, '-t', str(min(a.to, 1e5)), '-vf', f'fps={FPS},scale={W}:{H}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
        d = load(n); ok = np.isfinite(d['m']); T, M = d['t'][ok], d['m'][ok]
        keep = np.r_[True, np.diff(np.maximum.accumulate(M)) > 0]; T, M = T[keep], np.maximum.accumulate(M)[keep]
        l, r = edges(YS); xs = (l + r) / 2 + US * (r - l) / 2
        rows, rgb, ts, k, buf = [], [], [], 0, []
        def flush():
            if not buf: return
            S = np.asarray(seg_maps(net, dev, buf))       # n x 3 x MH x MW, 0-255 (obstacle, pickup, player)
            mh, mw = S.shape[2:]; jy = int(YS * mh); jx = np.clip((xs * mw).astype(int), 0, mw - 1); vis = (xs > 0) & (xs < 1)
            for s, f in zip(S, buf):
                rows.append(np.where(vis, s[:, jy - 1:jy + 2][:, :, jx].max(1), 0)); rgb.append(f[int(YS * H), np.clip((xs * W).astype(int), 0, W - 1)])
            buf.clear()
        while True:
            b = p.stdout.read(W * H * 3)
            if len(b) < W * H * 3: break
            buf.append(np.frombuffer(b, np.uint8).reshape(H, W, 3)); ts.append(k / FPS); k += 1
            if len(buf) == 16: flush()
        flush()
        ts = np.array(ts); ms = np.interp(ts, T, M, left=np.nan, right=np.nan)
        R = np.stack(rows); C = np.stack(rgb); m0 = 700.0
        nb = int((np.nanmax(ms) - m0) / RES) + 1
        om = np.zeros((nb, 3, NU), np.uint8); cm = np.zeros((nb, NU, 3), np.uint8); seen = np.zeros(nb, bool)
        for i in range(len(ts)):
            if not np.isfinite(ms[i]) or ms[i] < m0: continue
            j0 = int((ms[i] - m0) / RES); j1 = int((ms[i + 1] - m0) / RES) if i + 1 < len(ts) and np.isfinite(ms[i + 1]) else j0
            for j in range(j0, min(nb, max(j0 + 1, min(j1, j0 + 6)))): om[j] = np.maximum(om[j], R[i]); cm[j] = C[i]; seen[j] = True
        np.savez_compressed(os.path.join(HERE, 'maps', n + '.npz'), om=om, cm=cm, seen=seen, m0=m0, res=RES, us=US, t=ts, m=ms)
        print(n, len(ts), 'pictures, metres', m0, '-', round(float(np.nanmax(ms))), flush=True)
if __name__ == '__main__': main()
