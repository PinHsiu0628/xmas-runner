"""The hazard network: from the last few frames, where would Santa get hurt, and where would he
pick something up, at each moment of the next 2 seconds?

Input: what the picture-labelling network (vision/seg.pt) made of the frames from now, 0.1 s,
0.2 s and 0.4 s ago (obstacle, pickup and player probabilities, shrunk to MH x MW). Nothing
game-specific goes in, so whatever that network recognises in another game can be used here.

Output: two K x J grids of probabilities. Row k is the moment (k + 1) * 0.1 s after the newest
frame; column j is the x of the picture where Santa's body centre would be (J equal slices of
the picture's width), at his own height on the screen. H = he gets hurt there and then,
Q = he picks something up there and then.

    from hazard.net import Hazard
    hz = Hazard()                  # loads bot/hazard/hazard.pt
    hz.push(t, P)                  # every frame: P = Seg.run(...)[0], (h, w, 4) probabilities
    out = hz.predict()             # None until enough frames are in; else (H, Q, t_newest)
"""
import os
from collections import deque

import numpy as np
import torch
import torchdev  # noqa: E402  (bot/torchdev.py: CUDA, else Apple GPU, else CPU)
import torch.nn as nn
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.environ.get('HZ_PT') or os.path.join(HERE, 'hazard.pt')
K, J = 20, 64              # 20 moments 0.1 s apart; 64 columns across the picture
MH, MW = 160, 80           # size of the shrunk network maps
OFFS = (0, 1, 2, 4)        # frames used, in steps of DT back from the newest (the model file says)
DT = 0.1
TTA = os.environ.get('XR_HZ_TTA', '1') == '1'   # average in the answer for the mirrored picture


def block(cin, cout, stride=1):
    return nn.Sequential(nn.Conv2d(cin, cout, 3, stride, 1, bias=False), nn.BatchNorm2d(cout), nn.ReLU(inplace=True))


class HazardNet(nn.Module):
    def __init__(self, n_frames=len(OFFS), ch=(32, 48, 64, 96, 128), hidden=1024):
        super().__init__()
        c0, c1, c2, c3, c4 = ch
        self.enc = nn.Sequential(
            block(3 * n_frames + 2, c0, 2), block(c0, c0),     # 80 x 40
            block(c0, c1, 2), block(c1, c1),                   # 40 x 20
            block(c1, c2, 2), block(c2, c2),                   # 20 x 10
            block(c2, c3, 2), block(c3, c3),                   # 10 x 5
            block(c3, c4, (2, 1)), block(c4, c4))              # 5 x 5
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(c4 * 25, hidden), nn.ReLU(inplace=True), nn.Dropout(0.1),
                                nn.Linear(hidden, 2 * K * J))

    def forward(self, x):
        """x: (B, 3 * n_frames, MH, MW) in [0, 1] -> logits (B, 2, K, J)."""
        b = x.shape[0]
        cy = torch.linspace(-1, 1, MH, device=x.device).view(1, 1, MH, 1).expand(b, 1, MH, MW)
        cx = torch.linspace(-1, 1, MW, device=x.device).view(1, 1, 1, MW).expand(b, 1, MH, MW)
        return self.fc(self.enc(torch.cat([x, cy, cx], 1))).view(b, 2, K, J)


def shrink(P):
    """(h, w, 4) class probabilities -> (3, MH, MW) float tensor, rounded the way the training
    data was stored (0-255)."""
    x = torch.from_numpy(np.ascontiguousarray(P[..., 1:4], dtype=np.float32)).permute(2, 0, 1)[None]
    m = F.interpolate(x, size=(MH, MW), mode='area')[0]
    return torch.floor(m * 255.0 + 0.5).clamp_(0, 255).div_(255.0)


class Hazard:
    def __init__(self, path=DEFAULT, device=None):
        self.dev = device or (torchdev.pick())
        # picture sizes and batch counts change from call to call: cuDNN's per-shape tuning would
        # run again for each new shape and cost far more than it saves
        torch.backends.cudnn.benchmark = False
        ck = torch.load(path, map_location='cpu')
        self.offs = tuple(int(o) for o in ck.get('offs', OFFS))
        self.net = HazardNet(n_frames=len(self.offs), ch=tuple(ck.get('ch', (32, 48, 64, 96, 128))),
                             hidden=int(ck.get('hidden', 1024)))
        self.net.load_state_dict(ck['state'])
        self.net.eval().to(self.dev)
        self.info = {k: ck.get(k) for k in ('epoch', 'val', 'test')}
        self.path = path
        self.hist = deque()
        self.tol = 0.07                # a frame may be this far from the moment it stands for

    def reset(self):
        self.hist.clear()

    def push(self, t, P):
        self.hist.append((t, shrink(P)))
        while self.hist and t - self.hist[0][0] > DT * max(self.offs) + 0.15:
            self.hist.popleft()

    @torch.no_grad()
    def predict(self):
        if not self.hist:
            return None
        t0 = self.hist[-1][0]
        frames = []
        for o in self.offs:
            tt = t0 - o * DT
            e = min(self.hist, key=lambda e: abs(e[0] - tt))
            if abs(e[0] - tt) > self.tol:
                return None
            frames.append(e[1])
        x = torch.cat(frames, 0)[None].to(self.dev)
        if TTA:
            # the mirrored picture's answer, mirrored back, averaged in: steadier at little cost
            y = torch.sigmoid(self.net(torch.cat([x, x.flip(-1)], 0)))
            y = (0.5 * (y[0] + y[1].flip(-1))).float().cpu().numpy()
        else:
            y = torch.sigmoid(self.net(x))[0].float().cpu().numpy()
        return y[0], y[1], t0


def available(path=DEFAULT):
    return os.path.exists(path)
