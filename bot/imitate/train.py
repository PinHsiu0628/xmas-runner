"""Train the imitation network: from what the picture-labelling network sees in the last few
frames, predict where the person playing will have Santa a moment later.

    python imitate/train.py --data D:/xmas-cache/imit/20261222-154509.npz --out imitate/imit.pt

Input: obstacle / pickup / player maps (MH x MW) of now, about 0.12 s ago and 0.24 s ago.
Output: for each of HOR seconds ahead, a probability over NB columns of where Santa will be.
The last --val fraction of every recording (in time) is kept out for checking.
"""
import argparse
import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)
sys.path.insert(0, BOT)
import torchdev  # noqa: E402

NB = 32                       # columns Santa can be in
HOR = (0.2, 0.4, 0.7)         # seconds ahead
BACK = (0.0, 0.12, 0.24)      # frames used, seconds back
SANTA_ROWS = (85, 125)        # where Santa's feet and body are in the MH x MW maps


def santa_x(maps):
    """N x 3 x MH x MW uint8 -> N (0..1, NaN when no Santa) from the player map."""
    P = maps[:, 2, SANTA_ROWS[0]:SANTA_ROWS[1]].astype(np.float32) / 255.0
    w = P.sum(1)
    m = w.sum(1)
    x = (w * (np.arange(w.shape[1]) + 0.5)).sum(1) / np.maximum(m, 1e-6) / w.shape[1]
    x[m < 15] = np.nan
    return x


def fill(x):
    """Fill short gaps (NaN) by holding the last value."""
    x = x.copy()
    last = np.nan
    for i in range(len(x)):
        if np.isnan(x[i]):
            x[i] = last
        else:
            last = x[i]
    return x


class Net(nn.Module):
    def __init__(self, cin=3 * len(BACK)):
        super().__init__()

        def blk(a, b):
            return nn.Sequential(nn.Conv2d(a, b, 3, 2, 1, bias=False), nn.BatchNorm2d(b), nn.ReLU(inplace=True),
                                 nn.Conv2d(b, b, 3, 1, 1, bias=False), nn.BatchNorm2d(b), nn.ReLU(inplace=True))
        self.f = nn.Sequential(blk(cin, 32), blk(32, 64), blk(64, 96), blk(96, 128))   # 160x80 -> 10x5
        self.head = nn.Sequential(nn.Flatten(), nn.Dropout(0.3), nn.Linear(128 * 10 * 5, 256), nn.ReLU(inplace=True),
                                  nn.Dropout(0.3), nn.Linear(256, len(HOR) * NB))

    def forward(self, x):
        return self.head(self.f(x)).view(-1, len(HOR), NB)


def build(path):
    """-> inputs index (N x len(BACK) frame numbers), targets (N x len(HOR)), x_now (N), t.
    PATH:START:END keeps only that stretch (seconds from the first frame), e.g. to leave out
    menus, the automatic dash at the start and the result screen."""
    lo, hi = -1e9, 1e9
    parts = path.rsplit(':', 2)
    if len(parts) == 3 and parts[1].replace('.', '').isdigit() and parts[2].replace('.', '').isdigit():
        path, lo, hi = parts[0], float(parts[1]), float(parts[2])
    z = np.load(path)
    M, t = z['maps'], z['t']
    keep = (t - t[0] >= lo) & (t - t[0] <= hi)
    M, t = M[keep], t[keep]
    x = santa_x(M)
    xf = fill(x)
    idx, tgt, now = [], [], []
    for i in range(len(t)):
        if np.isnan(x[i]):
            continue
        back = [int(np.searchsorted(t, t[i] - b, side='right') - 1) for b in BACK]
        ahead = [int(np.searchsorted(t, t[i] + h)) for h in HOR]
        if min(back) < 0 or max(ahead) >= len(t):
            continue
        ys = [xf[j] for j in ahead]
        if any(np.isnan(ys)):
            continue
        idx.append(back); tgt.append(ys); now.append(x[i])
    return M, np.array(idx), np.array(tgt, np.float32), np.array(now, np.float32), t


def soft_target(y, sigma=1.0):
    """N x H in 0..1 -> N x H x NB soft labels around the true column."""
    c = torch.arange(NB, device=y.device).float() + 0.5
    d = (y.unsqueeze(-1) * NB - c) / sigma
    p = torch.exp(-0.5 * d * d)
    return p / p.sum(-1, keepdim=True)


def batch(M, idx, sel, flip, dev):
    x = torch.from_numpy(M[idx[sel]].reshape(len(sel), -1, M.shape[2], M.shape[3])).to(dev).float().div_(255.0)
    if flip is not None:
        x[flip] = x[flip].flip(-1)
    return x


def expected(logits):
    c = (torch.arange(NB, device=logits.device).float() + 0.5) / NB
    return (logits.softmax(-1) * c).sum(-1)


def evaluate(net, sets, dev):
    net.eval()
    errs, base, n_move, right_dir = [], [], 0, 0
    with torch.no_grad():
        for M, idx, tgt, now, sel in sets:
            for s in range(0, len(sel), 256):
                b = sel[s:s + 256]
                p = expected(net(batch(M, idx, b, None, dev))).cpu().numpy()
                y = tgt[b]
                errs.append(np.abs(p - y))
                base.append(np.abs(now[b, None] - y))
                mv = np.abs(y[:, 1] - now[b]) > 0.06
                n_move += int(mv.sum())
                right_dir += int((np.sign(p[mv, 1] - now[b][mv]) == np.sign(y[mv, 1] - now[b][mv])).sum())
    net.train()
    e, bse = np.concatenate(errs), np.concatenate(base)
    return e.mean(0), bse.mean(0), right_dir / max(1, n_move), n_move


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', nargs='+', required=True)
    ap.add_argument('--out', default=os.path.join(HERE, 'imit.pt'))
    ap.add_argument('--epochs', type=int, default=30)
    ap.add_argument('--bs', type=int, default=128)
    ap.add_argument('--lr', type=float, default=1e-3)
    ap.add_argument('--val', type=float, default=0.2)
    a = ap.parse_args()
    dev = torchdev.pick()
    torch.manual_seed(0); np.random.seed(0)
    train, val = [], []
    for p in a.data:
        M, idx, tgt, now, t = build(p)
        n = len(idx)
        cut = int(n * (1 - a.val))
        gap = 30    # frames left out between the two parts, so neighbours do not leak
        train.append((M, idx, tgt, now, np.arange(0, max(0, cut - gap))))
        val.append((M, idx, tgt, now, np.arange(cut, n)))
        print(f'{os.path.basename(p)}: {n} samples, train {cut - gap}, check {n - cut}', flush=True)
    net = Net().to(dev)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-3)
    n_tr = sum(len(s[4]) for s in train)
    steps = a.epochs * max(1, n_tr // a.bs)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=steps, pct_start=0.1)
    best, t0 = None, time.time()
    for ep in range(a.epochs):
        tot, k = 0.0, 0
        for M, idx, tgt, now, sel in train:
            perm = np.random.permutation(sel)
            for s in range(0, len(perm) - a.bs + 1, a.bs):
                b = perm[s:s + a.bs]
                flip = torch.from_numpy(np.random.rand(len(b)) < 0.5).to(dev)
                x = batch(M, idx, b, flip, dev)
                y = torch.from_numpy(tgt[b]).to(dev)
                y = torch.where(flip[:, None], 1 - y, y)
                logits = net(x)
                loss = -(soft_target(y) * logits.log_softmax(-1)).sum(-1).mean()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                if k < steps:
                    sched.step()
                tot += loss.item(); k += 1
        e, bse, dacc, nmv = evaluate(net, val, dev)
        print(f'epoch {ep + 1}/{a.epochs} loss {tot / max(1, k):.3f}  check: error ' +
              ' '.join(f'{h}s {v:.3f}(stay {b:.3f})' for h, v, b in zip(HOR, e, bse)) +
              f'  right direction when moving {dacc:.2f} of {nmv}  {time.time() - t0:.0f}s', flush=True)
        score = e[1]
        if best is None or score < best:
            best = score
            torch.save({'state': net.state_dict(), 'NB': NB, 'HOR': HOR, 'BACK': BACK, 'SANTA_ROWS': SANTA_ROWS,
                        'epoch': ep + 1, 'err': e.tolist(), 'stay': bse.tolist(), 'dir': dacc}, a.out)
    print('saved', a.out, 'best 0.4 s error', round(float(best), 4))


if __name__ == '__main__':
    main()
