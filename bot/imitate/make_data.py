"""Turn a recording of someone playing into training data for the imitation network.

    python imitate/make_data.py recordings/20261222-154509 --out D:/xmas-cache/imit/154509.npz
    python imitate/make_data.py --video phone_game1.mov --out D:/xmas-cache/imit/phone1.npz

A recording made by play.py (--watch) or a plain video, such as the phone's own screen
recording of someone playing (the whole picture is the game; times come from the frame rate).

For every recorded frame it keeps what the picture-labelling network (vision/seg.pt) sees,
shrunk to MH x MW (obstacle, pickup and player, 0-255), cut to the game area (the 'view' the
AI found: no window title bar), plus the time and where Santa is. Where Santa goes next is what
the imitation network learns to predict (imitate/train.py).
"""
import argparse
import gzip
import json
import os
import subprocess
import sys

import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)
sys.path.insert(0, BOT)
import torchdev  # noqa: E402
from vision.model import AREA, SegNet  # noqa: E402

MH, MW = 160, 80


def find_ffmpeg():
    import shutil
    if shutil.which('ffmpeg'):
        return 'ffmpeg'
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


@torch.no_grad()
def seg_maps(net, dev, frames):
    x = torch.from_numpy(np.stack(frames)).to(dev).permute(0, 3, 1, 2).float().div_(255.0)
    h, w = x.shape[-2:]
    s = (AREA / float(h * w)) ** 0.5
    nh, nw = max(16, int(round(h * s / 16)) * 16), max(16, int(round(w * s / 16)) * 16)
    x = F.interpolate(x, size=(nh, nw), mode='bilinear', align_corners=False, antialias=True)
    p = net(x).softmax(1)[:, 1:4]
    p = F.interpolate(p, size=(MH, MW), mode='area')
    return (p * 255.0 + 0.5).clamp_(0, 255).to(torch.uint8).cpu().numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('rec', nargs='?')
    ap.add_argument('--video', help='a plain video instead of a play.py recording')
    ap.add_argument('--fps', type=float, default=25.0, help='frames per second kept from --video')
    ap.add_argument('--width', type=int, default=440, help='--video frames are shrunk to this width first')
    ap.add_argument('--out', required=True)
    ap.add_argument('--seg', default=os.path.join(BOT, 'vision', 'seg.pt'))
    a = ap.parse_args()
    if a.video:
        return from_video(a)
    info = json.load(open(os.path.join(a.rec, 'info.json'), encoding='utf-8'))
    v = info['videos'][0]
    W, H = v['w'], v['h']
    rows = [json.loads(l) for l in gzip.open(os.path.join(a.rec, 'ai.jsonl.gz'), 'rt', encoding='utf-8')]
    by_v = {}
    for r in rows:
        if r.get('vf') == 1:
            by_v.setdefault(r['v'], r)
    view = next((r['view'] for r in rows if r.get('view')), [0, 0, W, H])
    x0, y0, x1, y1 = [int(round(c)) for c in view]
    x1, y1 = min(x1, W), min(y1, H)
    dev = torchdev.pick()
    torch.backends.cudnn.benchmark = False
    net = SegNet()
    net.load_state_dict(torch.load(a.seg, map_location='cpu')['state'])
    net.eval().to(dev)
    dec = subprocess.Popen([find_ffmpeg(), '-hide_banner', '-loglevel', 'quiet', '-i', os.path.join(a.rec, v['file']),
                            '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    maps, ts, sx, state = [], [], [], []
    batch, meta = [], []
    k = 0

    def flush():
        if batch:
            maps.append(seg_maps(net, dev, batch))
            batch.clear()
    while True:
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        r = by_v.get(k)
        k += 1
        if r is None:
            continue
        img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)[y0:y1, x0:x1]
        batch.append(np.ascontiguousarray(img))
        ts.append(r['t'])
        b = r.get('santa')
        sx.append(((b[0] + b[2]) / 2 - x0) / (x1 - x0) if b else np.nan)
        state.append(r.get('state') or '')
        if len(batch) == 64:
            flush()
    flush()
    M = np.concatenate(maps)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    np.savez_compressed(a.out, maps=M, t=np.array(ts), santa_x=np.array(sx, np.float32), state=np.array(state),
                        view=np.array([x0, y0, x1, y1]), rec=os.path.basename(a.rec.rstrip('/\\')))
    print(f'{len(M)} frames -> {a.out}', flush=True)


def load_seg(path):
    dev = torchdev.pick()
    torch.backends.cudnn.benchmark = False
    net = SegNet()
    net.load_state_dict(torch.load(path, map_location='cpu')['state'])
    return net.eval().to(dev), dev


def from_video(a):
    """A plain video: every frame is the game; Santa's place comes from the player map."""
    import imageio_ffmpeg
    rd = imageio_ffmpeg.read_frames(a.video, pix_fmt='rgb24',
                                    output_params=['-vf', f'fps={a.fps},scale={a.width}:-2'])
    meta = next(rd)
    W, H = meta['size']
    net, dev = load_seg(a.seg)
    maps, batch = [], []
    n = 0
    for buf in rd:
        batch.append(np.frombuffer(buf, np.uint8).reshape(H, W, 3))
        n += 1
        if len(batch) == 64:
            maps.append(seg_maps(net, dev, batch)); batch = []
    if batch:
        maps.append(seg_maps(net, dev, batch))
    M = np.concatenate(maps)
    t = np.arange(len(M)) / a.fps
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    np.savez_compressed(a.out, maps=M, t=t, santa_x=np.full(len(M), np.nan, np.float32),
                        state=np.array(['video'] * len(M)), view=np.array([0, 0, W, H]),
                        rec=os.path.basename(a.video))
    print(f'{len(M)} frames ({W}x{H}, {len(M) / a.fps:.0f} s) -> {a.out}', flush=True)


if __name__ == '__main__':
    main()
