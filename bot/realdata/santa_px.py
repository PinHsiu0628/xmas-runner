"""Where Santa really is in every recorded picture, measured again from the video (the player class of
the picture network: middle of his body, share of the width) -> santa/<name>.npz (video frame no., x, row)."""
import os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); BOT = os.path.dirname(HERE); sys.path.insert(0, BOT)
def main():
    import torch, torchdev
    from vision.model import SegNet
    from imitate.make_data import seg_maps
    dev = torchdev.pick(); net = SegNet(); net.load_state_dict(torch.load(os.path.join(BOT, 'vision', 'seg.pt'), map_location='cpu')['state']); net.eval().to(dev)
    os.makedirs(os.path.join(HERE, 'santa'), exist_ok=True)
    for n in sys.argv[1:]:
        W, H = 432, 952
        p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', os.path.join(BOT, 'recordings', n, 'video.mp4'), '-vf', f'scale={W}:{H}', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
        X, Y, Q, buf = [], [], [], []
        def flush():
            if not buf: return
            for s in np.asarray(seg_maps(net, dev, buf)):
                a = s[2].astype(float); a[:int(.55 * 160)] = 0; a[int(.86 * 160):] = 0; a[a < 90] = 0      # his part of the picture
                if a.sum() < 255 * 12: X.append(np.nan); Y.append(np.nan); Q.append(0); continue
                c = a.sum(0); k = int(np.argmax(np.convolve(c, np.ones(9), 'same'))); lo, hi = max(0, k - 7), min(80, k + 8)
                X.append((c[lo:hi] * (np.arange(lo, hi) + .5)).sum() / c[lo:hi].sum() / 80); r = a[:, lo:hi].sum(1); Y.append(np.flatnonzero(r > r.max() * .3)[-1] / 160); Q.append(a.sum() / 255)
            buf.clear()
        while True:
            b = p.stdout.read(W * H * 3)
            if len(b) < W * H * 3: break
            buf.append(np.frombuffer(b, np.uint8).reshape(H, W, 3))
            if len(buf) == 16: flush()
        flush(); np.savez(os.path.join(HERE, 'santa', n + '.npz'), x=np.array(X), y=np.array(Y), q=np.array(Q)); print(n, len(X), 'found %.2f' % np.isfinite(X).mean(), 'feet row', np.nanmedian(Y).round(3), flush=True)
main()
