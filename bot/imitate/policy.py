"""Run the imitation network while playing: give it each frame (the game area), ask it where
the person it learned from would have Santa a moment from now.

    pol = Imitator()                  # loads imitate/imit.pt
    pol.push(t, rgb_game_area)        # every frame
    x = pol.target(t, hor=0.4)        # 0..1 across the game area, or None (not enough frames yet)
"""
import os
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)
if BOT not in sys.path:
    sys.path.insert(0, BOT)
import torchdev  # noqa: E402
from imitate.make_data import seg_maps  # noqa: E402
from imitate.train import Net  # noqa: E402
from vision.model import SegNet  # noqa: E402

DEFAULT = os.path.join(HERE, 'imit.pt')


class Imitator:
    def __init__(self, path=DEFAULT, seg_path=os.path.join(BOT, 'vision', 'seg.pt'), device=None):
        self.dev = device or torchdev.pick()
        torch.backends.cudnn.benchmark = False
        ck = torch.load(path, map_location='cpu')
        self.NB, self.HOR, self.BACK = ck['NB'], tuple(ck['HOR']), tuple(ck['BACK'])
        self.net = Net(cin=3 * len(self.BACK))
        self.net.load_state_dict(ck['state'])
        self.net.eval().to(self.dev)
        self.seg = SegNet()
        self.seg.load_state_dict(torch.load(seg_path, map_location='cpu')['state'])
        self.seg.eval().to(self.dev)
        self.hist = []              # (t, 3 x MH x MW uint8)
        self.last = None

    def reset(self):
        self.hist = []

    def push(self, t, rgb):
        m = seg_maps(self.seg, self.dev, [np.ascontiguousarray(rgb[..., :3])])[0]
        self.hist.append((t, m))
        self.hist = [h for h in self.hist if t - h[0] < 1.0]

    @torch.no_grad()
    def predict(self, t):
        """-> NB x len(HOR) probabilities (numpy), or None."""
        if not self.hist or t - self.hist[0][0] < max(self.BACK) - 0.02:
            return None
        ts = np.array([h[0] for h in self.hist])
        ms = []
        for b in self.BACK:
            j = int(np.searchsorted(ts, t - b, side='right') - 1)
            ms.append(self.hist[max(j, 0)][1])
        x = torch.from_numpy(np.concatenate(ms)[None]).to(self.dev).float().div_(255.0)
        return self.net(x)[0].softmax(-1).cpu().numpy()

    def target(self, t, hor=0.4):
        p = self.predict(t)
        if p is None:
            return None
        k = int(np.argmin([abs(h - hor) for h in self.HOR]))
        c = (np.arange(self.NB) + 0.5) / self.NB
        self.last = p
        # the most likely column, refined by its neighbours: not the average, which for "left or
        # right of that fence" would be the fence itself
        q = p[k]
        i = int(np.argmax(q))
        lo, hi = max(0, i - 2), min(self.NB, i + 3)
        return float((q[lo:hi] * c[lo:hi]).sum() / max(q[lo:hi].sum(), 1e-9))


class Oracle:
    """For checking the checker: steer to where Santa really was HOR seconds later in a recording
    (a person's game made into data by imitate/make_data.py). Same interface as Imitator."""

    def __init__(self, npz):
        from imitate.train import santa_x, fill
        z = np.load(npz)
        self.t = z['t']
        self.x = fill(santa_x(z['maps']))
        self.last = None

    def reset(self):
        pass

    def push(self, t, rgb):
        pass

    def target(self, t, hor=0.4):
        j = int(np.searchsorted(self.t, t + hor))
        if j >= len(self.t) or abs(self.t[min(j, len(self.t) - 1)] - (t + hor)) > 0.2:
            return None
        v = self.x[j]
        return None if np.isnan(v) else float(v)
