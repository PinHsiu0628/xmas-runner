"""Train the picture-labelling network (model.py) on pictures saved by the testbench in data mode.

    bot/.venv/bin/python bot/nn/train.py --data DIR [DIR ...] --out bot/nn/seg.pt --epochs 20

DIR holds NAME.png (the picture) + NAME_l.png (class per pixel, 255 = not graded) + index.jsonl.
Pictures whose look ('skin' in index.jsonl) starts with a name given to --test are kept out of
training and only used to measure how well the network does on looks it has never seen.
"""
import argparse
import io
import json
import math
import os
import random
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import torchdev  # noqa: E402  (bot/torchdev.py: CUDA, else Apple GPU, else CPU)
from vision.model import SegNet, CLASSES  # noqa: E402

CROP = 192


def load_index(dirs):
    items = []
    for d in dirs:
        for line in open(os.path.join(d, 'index.jsonl')):
            it = json.loads(line)
            it['dir'] = d
            if os.path.exists(os.path.join(d, it['n'] + '_l.png')):
                items.append(it)
    return items


class Pics(torch.utils.data.Dataset):
    def __init__(self, items, train):
        self.items, self.train = items, train

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        it = self.items[i]
        img = Image.open(os.path.join(it['dir'], it['n'] + '.png')).convert('RGB')
        lab = Image.open(os.path.join(it['dir'], it['n'] + '_l.png'))
        if not self.train:
            # whole picture, padded to a multiple of 16
            a = np.asarray(img); l = np.asarray(lab)
            h, w = l.shape
            H, W = (h + 15) // 16 * 16, (w + 15) // 16 * 16
            A = np.zeros((H, W, 3), np.uint8); A[:h, :w] = a
            L = np.full((H, W), 255, np.uint8); L[:h, :w] = l
            return torch.from_numpy(A).permute(2, 0, 1).float() / 255, torch.from_numpy(L).long()
        r = random.random
        # size: the same game on a bigger or smaller screen
        s = math.exp(random.uniform(math.log(0.7), math.log(1.35)))
        w, h = img.size
        nw, nh = max(CROP // 2, int(w * s)), max(CROP // 2, int(h * s))
        img = img.resize((nw, nh), Image.BILINEAR)
        lab = lab.resize((nw, nh), Image.NEAREST)
        if r() < 0.25:
            img = img.filter(ImageFilter.GaussianBlur(random.uniform(0.3, 1.2)))
        if r() < 0.35:                      # screen capture / video compression
            buf = io.BytesIO(); img.save(buf, 'JPEG', quality=random.randint(35, 90)); buf.seek(0)
            img = Image.open(buf).convert('RGB')
        a = np.asarray(img, np.float32) / 255
        l = np.asarray(lab).copy()
        if r() < 0.5:
            a = a[:, ::-1]; l = l[:, ::-1]
        # crop (pad if the picture is smaller than the crop)
        H, W = l.shape
        ph, pw = max(0, CROP - H), max(0, CROP - W)
        if ph or pw:
            a = np.pad(a, ((0, ph), (0, pw), (0, 0)), constant_values=0)
            l = np.pad(l, ((0, ph), (0, pw)), constant_values=255)
            H, W = l.shape
        y0 = random.randint(0, H - CROP); x0 = random.randint(0, W - CROP)
        a = a[y0:y0 + CROP, x0:x0 + CROP]; l = l[y0:y0 + CROP, x0:x0 + CROP]
        # colours: another screen, another game palette
        if r() < 0.8:
            m = np.eye(3, dtype=np.float32)
            if r() < 0.3:
                m = m[np.random.permutation(3)]
            m = m + np.random.normal(0, 0.12, (3, 3)).astype(np.float32)
            a = a @ m.T
        a = (a - 0.5) * random.uniform(0.7, 1.35) + 0.5 + random.uniform(-0.15, 0.15)
        g = a.mean(-1, keepdims=True)
        a = g + (a - g) * (random.uniform(0, 0.4) if r() < 0.1 else random.uniform(0.6, 1.5))
        a = np.clip(a, 0, 1)
        if r() < 0.5:
            a = a ** random.uniform(0.7, 1.4)
        if r() < 0.1:
            a = 1 - a
        if r() < 0.3:
            a = a + np.random.normal(0, random.uniform(0.005, 0.03), a.shape).astype(np.float32)
        a = np.clip(a, 0, 1).astype(np.float32)
        return torch.from_numpy(np.ascontiguousarray(a)).permute(2, 0, 1), torch.from_numpy(np.ascontiguousarray(l)).long()


def evaluate(net, items, dev, limit=400):
    net.eval()
    inter = np.zeros(4); union = np.zeros(4); n = 0
    ds = Pics(items[:limit], False)
    with torch.no_grad():
        for i in range(len(ds)):
            x, y = ds[i]
            p = net(x[None].to(dev)).argmax(1)[0].cpu()
            ok = y != 255
            for k in range(4):
                a, b = (p == k) & ok, (y == k) & ok
                inter[k] += (a & b).sum().item(); union[k] += (a | b).sum().item()
            n += 1
    net.train()
    return inter / np.maximum(union, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', nargs='+', required=True)
    ap.add_argument('--test', nargs='*', default=['desert', 'night', 'neon'], help='looks kept out for testing')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seg.pt'))
    ap.add_argument('--epochs', type=int, default=20)
    ap.add_argument('--batch', type=int, default=24)
    ap.add_argument('--lr', type=float, default=3e-3)
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--init', default=None, help='start from these weights')
    a = ap.parse_args()
    items = load_index(a.data)
    test = [it for it in items if any(it['skin'].startswith(t) for t in a.test)]
    rest = [it for it in items if it not in test]
    # hold out a few random looks too (whole looks, not single pictures from a look we train on)
    looks = sorted({it['skin'] for it in rest if it['skin'] != 'orig'})
    random.Random(1).shuffle(looks)
    hold = set(looks[:max(1, len(looks) // 12)])
    val = [it for it in rest if it['skin'] in hold]
    train = [it for it in rest if it['skin'] not in hold]
    random.Random(2).shuffle(val); random.Random(3).shuffle(test)
    print(f'{len(train)} training pictures ({len(looks) - len(hold)} looks), {len(val)} held-out pictures '
          f'({len(hold)} looks), {len(test)} test pictures', flush=True)
    dev = torchdev.pick()
    net = SegNet().to(dev)
    if a.init:
        net.load_state_dict(torch.load(a.init, map_location=dev)['state'])
    dl = torch.utils.data.DataLoader(Pics(train, True), batch_size=a.batch, shuffle=True, num_workers=a.workers,
                                     drop_last=True, persistent_workers=a.workers > 0)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-4)
    steps = a.epochs * len(dl)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=steps, pct_start=0.1)
    wts = torch.tensor([1.0, 3.0, 6.0, 2.0], device=dev)
    best = -1
    t0 = time.time()
    for ep in range(a.epochs):
        tot = 0.0
        for x, y in dl:
            x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
            out = net(x)
            loss = F.cross_entropy(out, y, weight=wts, ignore_index=255)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step(); sched.step()
            tot += loss.item()
        iv = evaluate(net, val, dev)
        it_ = evaluate(net, test, dev) if test else np.zeros(4)
        score = iv[1:].mean()
        print(f'epoch {ep + 1}/{a.epochs} loss {tot / len(dl):.4f}  held-out IoU ' +
              ' '.join(f'{c[:4]} {v:.3f}' for c, v in zip(CLASSES, iv)) +
              ('  test IoU ' + ' '.join(f'{c[:4]} {v:.3f}' for c, v in zip(CLASSES, it_)) if test else '') +
              f'  {time.time() - t0:.0f}s', flush=True)
        if score > best:
            best = score
            torch.save({'state': net.state_dict(), 'classes': CLASSES, 'epoch': ep + 1, 'val_iou': iv.tolist(),
                        'test_iou': it_.tolist()}, a.out)
    print('saved', a.out, 'best held-out IoU (objects)', round(best, 3))


if __name__ == '__main__':
    main()
