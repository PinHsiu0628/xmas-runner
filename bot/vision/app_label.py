#!/usr/bin/env python3
"""Label frames of real App recordings for the picture-labelling network, with two large ready-made
models (run this on a machine with a big NVIDIA card; on the Mac it is very slow):

  OWLv2 (google/owlv2-*)  finds things from a few words ("circular saw blade", "battery", ...)
  SAM   (facebook/sam-*)  traces the outline inside each box it found

Writes, per picture, NAME.png (the frame scaled the way vision/model.py's prep scales it) and
NAME_l.png (0 background, 1 obstacle, 2 pickup, 3 player, 255 not sure), plus index.jsonl, in the
format vision/train.py reads. --sheet also writes overlay pictures for checking by eye.

    python vision/app_label.py --rec recordings/20261222-154509 --out D:/xmas-cache/appseg/h1 \
        --every 0.4 --start 7 --end 278 [--limit 20 --sheet]

Nothing here is tied to one game: the words in QUERIES are what to look for.
"""
import argparse
import json
import os
import sys

import numpy as np
import torch
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from vision.model import AREA  # noqa: E402

# class -> words to look for. Things you can run over (rails, lines on the road, shadows) and
# things drawn over the picture (banners, the HUD) are left out on purpose: they are background.
QUERIES = {
    1: ['circular saw blade', 'saw blade', 'gear', 'cog wheel', 'row of metal spikes', 'spiked barrier', 'fence', 'road barrier',
        'snow covered barrier', 'jet of fire', 'flamethrower', 'ice block', 'traffic cone', 'wall'],
    2: ['battery', 'ice skate', 'shield badge', 'magnet', 'gift box', 'coin'],
    3: ['santa claus'],
}
THR = {1: 0.14, 2: 0.18, 3: 0.1}       # box score needed (checked by eye on App frames)
UNSURE = 0.08                          # boxes between this and THR: "not sure" (255), not background
WORD_THR = {'gear': 0.15, 'cog wheel': 0.12}   # a half-buried saw scores best as a "gear" (checked on App frames)
LINE_ASPECT = 5.0                      # a box this many times wider than tall and wider than
LINE_W = 0.3                           # this share of the screen is a line across the road: background
COLORS = {1: (255, 40, 40), 2: (40, 220, 255), 3: (60, 255, 60), 255: (255, 255, 0)}


def frames(path, every, start, end):
    import imageio_ffmpeg
    rd = imageio_ffmpeg.read_frames(path)
    meta = next(rd)
    w, h = meta['size']
    fps = meta.get('fps') or 30.0
    nxt = start
    for i, buf in enumerate(rd):
        t = i / fps
        if end is not None and t > end:
            break
        if t + 1e-6 < nxt:
            continue
        nxt = t + every
        yield t, np.frombuffer(buf, np.uint8).reshape(h, w, 3)


def prep_size(h, w):
    s = (AREA / float(h * w)) ** 0.5
    return max(16, int(round(h * s / 16)) * 16), max(16, int(round(w * s / 16)) * 16)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--rec', required=True, help='recording folder (has video.mp4)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--every', type=float, default=0.4, help='seconds between labelled frames')
    ap.add_argument('--start', type=float, default=0.0)
    ap.add_argument('--end', type=float, default=None)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--sheet', action='store_true', help='also write overlays for checking')
    ap.add_argument('--owl', default='google/owlv2-base-patch16-ensemble')
    ap.add_argument('--sam', default='facebook/sam-vit-huge')
    a = ap.parse_args()
    from transformers import Owlv2ForObjectDetection, Owlv2Processor, SamModel, SamProcessor
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    op = Owlv2Processor.from_pretrained(a.owl)
    om = Owlv2ForObjectDetection.from_pretrained(a.owl).to(dev).eval()
    sp = SamProcessor.from_pretrained(a.sam)
    sm = SamModel.from_pretrained(a.sam).to(dev).eval()
    words, wcls = [], []
    for c, ws in QUERIES.items():
        words += ws
        wcls += [c] * len(ws)
    os.makedirs(a.out, exist_ok=True)
    if a.sheet:
        os.makedirs(os.path.join(a.out, 'check'), exist_ok=True)
    tag = os.path.basename(os.path.normpath(a.rec))
    idx = open(os.path.join(a.out, 'index.jsonl'), 'a', encoding='utf-8')
    n = 0
    for t, fr in frames(os.path.join(a.rec, 'video.mp4'), a.every, a.start, a.end):
        img = Image.fromarray(fr)
        H, W = fr.shape[:2]
        with torch.no_grad():
            inp = op(text=[words], images=img, return_tensors='pt').to(dev)
            out = om(**inp)
        # OWLv2 pads to a square: boxes come back relative to the padded square
        S = max(H, W)
        pp = getattr(op, 'post_process_grounded_object_detection', None) or op.post_process_object_detection
        res = pp(out, threshold=UNSURE, target_sizes=torch.tensor([[S, S]]))[0]
        boxes = res['boxes'].cpu().numpy()
        scores = res['scores'].cpu().numpy()
        labels = res['labels'].cpu().numpy()
        keep = []
        for i in np.argsort(-scores):
            b = boxes[i]
            b = np.array([max(0, b[0]), max(0, b[1]), min(W, b[2]), min(H, b[3])])
            if b[2] - b[0] < 3 or b[3] - b[1] < 3:
                continue
            area = (b[2] - b[0]) * (b[3] - b[1])
            if area > 0.25 * W * H:
                continue                       # a box over a quarter of the screen is not one thing
            dup = False
            for kb, _, _ in keep:
                ix = max(0, min(b[2], kb[2]) - max(b[0], kb[0])) * max(0, min(b[3], kb[3]) - max(b[1], kb[1]))
                if ix > 0.6 * min(area, (kb[2] - kb[0]) * (kb[3] - kb[1])):
                    dup = True
                    break
            if not dup:
                wd, ht = b[2] - b[0], b[3] - b[1]
                if wd > LINE_ASPECT * ht and wd > LINE_W * W:
                    continue                       # a rail or a line on the road: run over, not an obstacle
                c = wcls[labels[i]]
                sc = float(scores[i])
                w_thr = WORD_THR.get(words[labels[i]])
                if w_thr is not None and sc >= w_thr:
                    sc = max(sc, THR[c])           # sure enough for this word
                keep.append((b, c, sc))
        L = np.zeros((H, W), np.uint8)
        if keep:
            with torch.no_grad():
                si = sp(img, input_boxes=[[k[0].tolist() for k in keep]], return_tensors='pt').to(dev)
                so = sm(**si, multimask_output=True)
            masks = sp.image_processor.post_process_masks(so.pred_masks.cpu(), si['original_sizes'].cpu(),
                                                          si['reshaped_input_sizes'].cpu())[0]
            iou = so.iou_scores.cpu()[0]
            # paint unsure first, then obstacles, pickups, the player on top
            order = sorted(range(len(keep)), key=lambda j: (keep[j][2] >= THR[keep[j][1]], keep[j][1]))
            for j in order:
                b, c, s_ = keep[j]
                m = masks[j][int(iou[j].argmax())].numpy().astype(bool)
                x0, y0, x1, y1 = [int(round(v)) for v in b]
                box = np.zeros_like(m)
                box[y0:y1, x0:x1] = True
                m &= box
                L[m] = c if s_ >= THR[c] else 255
        nh, nw = prep_size(H, W)
        name = f'{tag}_{int(round(t * 1000)):07d}'
        img.resize((nw, nh), Image.BILINEAR).save(os.path.join(a.out, name + '.png'))
        Image.fromarray(L).resize((nw, nh), Image.NEAREST).save(os.path.join(a.out, name + '_l.png'))
        cnt = {k: int((L == k).sum()) for k in (1, 2, 3, 255)}
        idx.write(json.dumps({'n': name, 'w': nw, 'h': nh, 'skin': 'app-' + tag, 'st': 'playing', 't': round(t, 2),
                              'obs': cnt[1], 'pick': cnt[2], 'pl': cnt[3], 'unsure': cnt[255],
                              'boxes': [[round(float(v), 1) for v in k[0]] + [k[1], round(k[2], 3)] for k in keep]}) + '\n')
        idx.flush()
        if a.sheet:
            ov = fr.astype(np.float32).copy()
            for c, col in COLORS.items():
                mm = L == c
                ov[mm] = 0.45 * ov[mm] + 0.55 * np.array(col, np.float32)
            im = Image.fromarray(ov.astype(np.uint8))
            d = ImageDraw.Draw(im)
            for b, c, s_ in keep:
                d.rectangle([float(v) for v in b], outline=COLORS[c] if s_ >= THR[c] else COLORS[255], width=2)
                d.text((b[0] + 2, b[1] + 1), f'{s_:.2f}', fill=(255, 255, 255))
            im.save(os.path.join(a.out, 'check', name + '.jpg'), quality=85)
        n += 1
        print(f'{name}  {len(keep)} things  obs {cnt[1]} pick {cnt[2]} player {cnt[3]} unsure {cnt[255]}', flush=True)
        if a.limit and n >= a.limit:
            break
    idx.close()


if __name__ == '__main__':
    main()
