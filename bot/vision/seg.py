"""Run the trained picture-labelling network on one frame (used by brain.py when it is given one).

    from vision.seg import Seg
    seg = Seg()                      # loads bot/vision/seg.pt; Apple GPU (MPS) if there is one
    P, sy, sx = seg.run(rgb)         # P[y, x] = probabilities of background, obstacle, pickup, player
                                     # at frame pixel (y / sy, x / sx)
"""
import os

import numpy as np
import torch
import torchdev  # noqa: E402  (bot/torchdev.py: CUDA, else Apple GPU, else CPU)

from .model import SegNet, prep

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(HERE, 'seg.pt')


class Seg:
    def __init__(self, path=DEFAULT, device=None):
        self.dev = device or (torchdev.pick())
        # picture sizes and batch counts change from call to call: cuDNN's per-shape tuning would
        # run again for each new shape and cost far more than it saves
        torch.backends.cudnn.benchmark = False
        ck = torch.load(path, map_location='cpu')
        self.net = SegNet()
        self.net.load_state_dict(ck['state'])
        self.net.eval().to(self.dev)
        self.info = {k: ck.get(k) for k in ('epoch', 'val_iou', 'test_iou')}
        self.path = path

    @torch.no_grad()
    def run(self, rgb):
        x = prep(rgb[..., :3]).to(self.dev)
        p = self.net(x).softmax(1)[0].permute(1, 2, 0).to(torch.float16).cpu().numpy()
        h, w = rgb.shape[:2]
        return p, p.shape[0] / h, p.shape[1] / w


def available(path=DEFAULT):
    return os.path.exists(path)
