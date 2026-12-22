"""Train the hazard network (net.py) on what collect.py gathered.

    bot/.venv/bin/python bot/hazard/train.py --data DIR [DIR ...] \
        [--test desert=DIR night=DIR neon=DIR] --epochs 8 --out bot/hazard/hazard.pt

Runs are split by run id: one in 20 is kept apart for checking. --test folders (looks the
network never trained on) are only measured, never trained on.
"""
import argparse
import glob
import os
import queue
import random
import sys
import threading
import time

import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import torchdev  # noqa: E402  (bot/torchdev.py: CUDA, else Apple GPU, else CPU)
from hazard.net import J, K, MH, MW, OFFS, HazardNet  # noqa: E402

OFFS_RUN = OFFS


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def list_files(dirs):
    return sorted(f for d in dirs for f in glob.glob(os.path.join(os.path.expanduser(d), '*.npz'))
                  if not os.path.basename(f).startswith('rgb_'))


def load(dirs, limit=0, files=None, quiet=False):
    files = files if files is not None else list_files(dirs)
    counts = []
    for f in files:
        with np.load(f) as z:
            counts.append(len(z['seq']))
    n_all = sum(counts)
    N = min(n_all, limit) if limit else n_all
    D = {'maps': np.empty((N, 3, MH, MW), np.uint8), 'H': np.empty((N, K, J), np.uint8),
         'Q': np.empty((N, K, J), np.uint8), 'seq': np.empty(N, np.int64), 'idx': np.empty(N, np.int32)}
    p = 0
    for f, n in zip(files, counts):
        if p >= N:
            break
        n = min(n, N - p)
        with np.load(f) as z:
            for k in D:
                D[k][p:p + n] = z[k][:n]
        p += n
    if not quiet:
        log(f'讀入 {N} 張（{len(files)} 個檔）')
    return D


def groups(files, size):
    """Shards in a new random order, a few at a time, loaded in the background: the whole set
    does not fit in memory on this machine."""
    files = random.sample(files, len(files))
    chunks = [files[i:i + size] for i in range(0, len(files), size)]
    q = queue.Queue(maxsize=1)

    def work():
        for c in chunks:
            D = load(None, files=c, quiet=True)
            q.put((D, samples(D)[0]))
        q.put(None)
    threading.Thread(target=work, daemon=True).start()
    while True:
        it = q.get()
        if it is None:
            return
        yield it


def samples(D, offs=None):
    """Rows of the frames that make up each usable sample (newest first)."""
    offs = offs or OFFS_RUN
    order = np.lexsort((D['idx'], D['seq']))
    s, i = D['seq'][order], D['idx'][order]
    n = len(order)
    ok = np.ones(n, bool)
    rows = np.empty((n, len(offs)), np.int64)
    for c, o in enumerate(offs):
        prev = np.arange(n) - o
        pv = np.clip(prev, 0, None)
        ok &= (prev >= 0) & (s[pv] == s) & (i[pv] == i - o)
        rows[:, c] = order[pv]
    return rows[ok], s[ok]


class Batches:
    """Gathers batches in a background thread (torch index_select lets go of the GIL)."""

    def __init__(self, D, rows, bs, shuffle, n=None):
        self.maps = torch.from_numpy(D['maps'])
        self.H, self.Q = torch.from_numpy(D['H']), torch.from_numpy(D['Q'])
        self.rows, self.bs, self.shuffle = rows, bs, shuffle
        self.n = len(rows) if n is None else min(n, len(rows))

    def __iter__(self):
        order = np.random.permutation(len(self.rows))[:self.n] if self.shuffle else np.arange(self.n)
        chunks = [order[i:i + self.bs] for i in range(0, self.n, self.bs)]
        if self.shuffle:
            chunks = [c for c in chunks if len(c) == self.bs]
        q = queue.Queue(maxsize=4)

        def work():
            for c in chunks:
                r = torch.from_numpy(self.rows[c])
                x = self.maps.index_select(0, r.reshape(-1)).view(len(c), 3 * self.rows.shape[1], MH, MW)
                y = torch.stack([self.H.index_select(0, r[:, 0]), self.Q.index_select(0, r[:, 0])], 1)
                q.put((x, y))
            q.put(None)
        threading.Thread(target=work, daemon=True).start()
        while True:
            it = q.get()
            if it is None:
                return
            yield it

    def __len__(self):
        return self.n // self.bs if self.shuffle else (self.n + self.bs - 1) // self.bs


BANDS = ((0, 5, '0.1-0.5s'), (5, 10, '0.6-1.0s'), (10, 20, '1.1-2.0s'))


@torch.no_grad()
def evaluate(net, D, rows, dev, n=20000, bs=512):
    net.eval()
    st = {'loss_h': 0.0, 'loss_q': 0.0, 'n': 0}
    cnt = {b[2]: np.zeros(3) for b in BANDS}     # tp, fp, fn on the road
    qc = np.zeros(3)
    for x, y in Batches(D, rows, bs, False, n):
        x = x.to(dev).float().div_(255.0)
        y = y.to(dev).float()
        lg = net(x)
        st['loss_h'] += F.binary_cross_entropy_with_logits(lg[:, 0], y[:, 0], reduction='sum').item() / (K * J)
        st['loss_q'] += F.binary_cross_entropy_with_logits(lg[:, 1], y[:, 1], reduction='sum').item() / (K * J)
        st['n'] += len(x)
        p = (lg > 0).float()
        road = (y[:, 0].min(1).values < 0.5).float()[:, None, :]      # columns that are not a wall all along
        for k0, k1, name in BANDS:
            ph, th, m = p[:, 0, k0:k1], y[:, 0, k0:k1], road.expand(-1, k1 - k0, -1)
            cnt[name] += [((ph * th) * m).sum().item(), ((ph * (1 - th)) * m).sum().item(), (((1 - ph) * th) * m).sum().item()]
        pq, tq = p[:, 1], y[:, 1]
        qc += [(pq * tq).sum().item(), (pq * (1 - tq)).sum().item(), ((1 - pq) * tq).sum().item()]
    out = {'loss_h': round(st['loss_h'] / max(1, st['n']), 4), 'loss_q': round(st['loss_q'] / max(1, st['n']), 4)}
    for name, (tp, fp, fn) in cnt.items():
        out[f'iou_{name}'] = round(float(tp / max(1, tp + fp + fn)), 3)
        out[f'rec_{name}'] = round(float(tp / max(1, tp + fn)), 3)
    tp, fp, fn = qc
    out['q_iou'] = round(float(tp / max(1, tp + fp + fn)), 3)
    out['q_rec'] = round(float(tp / max(1, tp + fn)), 3)
    net.train()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', nargs='+', required=True)
    ap.add_argument('--test', nargs='*', default=[], help='name=DIR, measured only')
    ap.add_argument('--epochs', type=int, default=8)
    ap.add_argument('--bs', type=int, default=256)
    ap.add_argument('--lr', type=float, default=2e-3)
    ap.add_argument('--group', type=int, default=6, help='shards in memory at a time')
    ap.add_argument('--offs', default=','.join(str(o) for o in OFFS), help='frames used, in 0.1 s steps back')
    ap.add_argument('--out', default=os.path.join(HERE, 'hazard.pt'))
    ap.add_argument('--init', default=None, help='start from this checkpoint')
    ap.add_argument('--ch', default='32,48,64,96,128', help='channels of the five encoder stages')
    ap.add_argument('--hidden', type=int, default=1024)
    a = ap.parse_args()
    dev = torchdev.pick()
    global OFFS_RUN
    OFFS_RUN = tuple(int(o) for o in a.offs.split(','))
    files = list_files(a.data)
    va_files = [f for i, f in enumerate(files) if i % 20 == 7]
    tr_files = [f for f in files if f not in va_files]
    n_tr = 0
    for f in tr_files:
        with np.load(f) as z:
            n_tr += len(z['seq'])
    VD = load(None, files=va_files)
    va_rows = samples(VD)[0]
    log(f'訓練 {len(tr_files)} 個檔（約 {n_tr} 張），檢查 {len(va_files)} 個檔（{len(va_rows)} 個樣本）')
    tests = {}
    for spec in a.test:
        name, d = spec.split('=', 1)
        TD = load([d], limit=8000)
        tests[name] = (TD, samples(TD)[0])
    CH = tuple(int(c) for c in a.ch.split(','))
    net = HazardNet(n_frames=len(OFFS_RUN), ch=CH, hidden=a.hidden).to(dev)
    log(f'網路大小：{sum(p.numel() for p in net.parameters()) / 1e6:.1f}M 個參數')
    log(f'用的畫面：現在{"、".join(f"{o / 10:.1f} 秒前" for o in OFFS_RUN[1:])}')
    if a.init:
        net.load_state_dict(torch.load(a.init, map_location='cpu')['state'])
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-4)
    per_epoch = max(1, n_tr // a.bs)
    total = a.epochs * per_epoch + 10
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=total, pct_start=0.08)
    pw = torch.tensor(4.0, device=dev)
    best = 1e9
    step = 0
    for ep in range(a.epochs):
        t0 = time.time()
        run = 0.0
        i = -1
        for D, rows in groups(tr_files, a.group):
            for x, y in Batches(D, rows, a.bs, True):
                i += 1
                x = x.to(dev).float().div_(255.0)
                y = y.to(dev).float()
                b = x.shape[0]
                flip = torch.rand(b, device=dev) < 0.5
                x = torch.where(flip[:, None, None, None], x.flip(-1), x)
                y = torch.where(flip[:, None, None, None], y.flip(-1), y)
                x = (x * torch.empty(b, 1, 1, 1, device=dev).uniform_(0.85, 1.15)).clamp_(0, 1)
                s = random.randint(-6, 6)
                if s:
                    x = torch.roll(x, s, dims=2)
                    if s > 0:
                        x[:, :, :s] = 0
                    else:
                        x[:, :, s:] = 0
                lg = net(x)
                loss = (F.binary_cross_entropy_with_logits(lg[:, 0], y[:, 0])
                        + F.binary_cross_entropy_with_logits(lg[:, 1], y[:, 1], pos_weight=pw))
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                if step < total - 1:
                    sched.step()
                step += 1
                run = 0.98 * run + 0.02 * loss.item() if i else loss.item()
                if i % 200 == 0:
                    log(f'第 {ep + 1} 輪 {i}/{per_epoch}  loss {run:.4f}  lr {sched.get_last_lr()[0]:.2e}')
        v = evaluate(net, VD, va_rows, dev)
        msg = f'第 {ep + 1} 輪完成（{time.time() - t0:.0f} 秒）檢查：{v}'
        tv = {}
        for name, (TD, trows) in tests.items():
            tv[name] = evaluate(net, TD, trows, dev)
            msg += f'\n    沒訓練過的外觀 {name}：{tv[name]}'
        log(msg)
        score = v['loss_h'] + v['loss_q']
        if score < best:
            best = score
            torch.save({'state': net.state_dict(), 'epoch': ep + 1, 'val': v, 'test': tv, 'ch': CH, 'hidden': a.hidden,
                        'K': K, 'J': J, 'MH': MH, 'MW': MW, 'offs': OFFS_RUN}, a.out)
            log(f'存檔 {a.out}')


if __name__ == '__main__':
    main()
