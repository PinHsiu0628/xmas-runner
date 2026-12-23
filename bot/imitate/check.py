"""Check a steering policy on recorded games: would the place it wants Santa at be blocked?

    python imitate/check.py --model imitate/imit2.pt --data D:/xmas-cache/imit/phone1.npz:12:545 --from 0.8

For each moment t and each look-ahead h, a place x (0..1 across the game) is "blocked" when the
recording shows an obstacle, at time t + h, in the strip just in front of Santa (rows FRONT of
the maps) across his width at x: what is there is about to reach him. Measured for
  person   - where Santa really was at t + h (the person who played, or the AI in its own runs)
  stay     - x at t (not moving at all)
  model    - where the imitation network wanted him
The checker is only worth trusting if it calls the person's own path (who survived) nearly
always clear and the AI's paths in the games it lost often blocked.
"""
import argparse
import os
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)
sys.path.insert(0, BOT)
import torchdev  # noqa: E402
from imitate.train import NB, HOR, Net, batch, build  # noqa: E402

FRONT = (84, 93)        # map rows just in front of Santa (his body is about rows 93-113)
HALF_W = 0.05           # half of Santa's width, share of the picture width
THR = 0.35              # mean obstacle probability in the strip that counts as blocked


def blocked(maps_j, x):
    """maps_j: 3 x MH x MW uint8 at the moment checked; x in 0..1 -> bool."""
    W = maps_j.shape[2]
    a = int(np.clip(np.floor((x - HALF_W) * W), 0, W - 1))
    b = int(np.clip(np.ceil((x + HALF_W) * W), a + 1, W))
    o = maps_j[0, FRONT[0]:FRONT[1], a:b].astype(np.float32) / 255.0
    return float(o.mean()) > THR


def pick(q):
    """The most likely column refined by its neighbours (as imitate/policy.py steers)."""
    c = (np.arange(NB) + 0.5) / NB
    i = int(np.argmax(q))
    lo, hi = max(0, i - 2), min(NB, i + 3)
    return float((q[lo:hi] * c[lo:hi]).sum() / max(q[lo:hi].sum(), 1e-9))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', nargs='+', required=True)
    ap.add_argument('--model', nargs='*', default=[])
    ap.add_argument('--from', dest='frm', type=float, default=0.0, help='check only from this share of each game on')
    a = ap.parse_args()
    dev = torchdev.pick()
    nets = {}
    for p in a.model:
        n = Net().to(dev)
        n.load_state_dict(torch.load(p, map_location=dev)['state'])
        nets[os.path.basename(p)] = n.eval()
    for d in a.data:
        M, idx, tgt, now, t = build(d)
        sel = np.arange(int(len(idx) * a.frm), len(idx))
        ahead = np.array([[int(np.searchsorted(t, t[idx[i, 0]] + h)) for h in HOR] for i in sel])
        preds = {}
        with torch.no_grad():
            for name, net in nets.items():
                out = []
                for s in range(0, len(sel), 256):
                    q = net(batch(M, idx, sel[s:s + 256], None, dev)).softmax(-1).cpu().numpy()
                    out += [[pick(q[k, j]) for j in range(len(HOR))] for k in range(len(q))]
                preds[name] = np.array(out)
        print(f'== {os.path.basename(d)}: {len(sel)} moments checked')
        for hi, h in enumerate(HOR):
            row = {'person': np.mean([blocked(M[ahead[k, hi]], tgt[i, hi]) for k, i in enumerate(sel)]),
                   'stay': np.mean([blocked(M[ahead[k, hi]], now[i]) for k, i in enumerate(sel)])}
            for name, P in preds.items():
                row[name] = np.mean([blocked(M[ahead[k, hi]], P[k, hi]) for k in range(len(sel))])
            print(f'  {h:.1f} s ahead, blocked: ' + '  '.join(f'{k} {v * 100:.1f}%' for k, v in row.items()), flush=True)


if __name__ == '__main__':
    main()
