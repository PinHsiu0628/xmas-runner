"""A small U-Net that marks, for every pixel of a game picture, what is there:
0 background (road, scenery, sky, HUD), 1 obstacle, 2 pickup, 3 the player.

It is trained only on pictures of our own game drawn with random looks (colours, lighting,
camera, road width, lane markings, other obstacle shapes), so that it learns "a thing on the
road" rather than "a red and white barrier", and keeps working on games that look different.
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

CLASSES = ('background', 'obstacle', 'pickup', 'player')
AREA = 72000          # pictures are scaled to about this many pixels before going in


def block(cin, cout, stride=1, dil=1):
    return nn.Sequential(
        nn.Conv2d(cin, cout, 3, stride, padding=dil, dilation=dil, bias=False),
        nn.BatchNorm2d(cout), nn.ReLU(inplace=True))


class SegNet(nn.Module):
    def __init__(self, ch=(16, 24, 40, 64, 96), n_cls=4):
        super().__init__()
        c0, c1, c2, c3, c4 = ch
        self.e0 = nn.Sequential(block(3, c0), block(c0, c0))                 # 1
        self.e1 = nn.Sequential(block(c0, c1, 2), block(c1, c1))             # 1/2
        self.e2 = nn.Sequential(block(c1, c2, 2), block(c2, c2))             # 1/4
        self.e3 = nn.Sequential(block(c2, c3, 2), block(c3, c3))             # 1/8
        self.e4 = nn.Sequential(block(c3, c4, 2), block(c4, c4, dil=2), block(c4, c4, dil=4))   # 1/16, wide view
        self.d3 = block(c4 + c3, c3)
        self.d2 = block(c3 + c2, c2)
        self.d1 = block(c2 + c1, c1)
        self.d0 = block(c1 + c0, c0)
        self.head = nn.Conv2d(c0, n_cls, 1)

    @staticmethod
    def up(x, ref):
        return F.interpolate(x, size=ref.shape[-2:], mode='bilinear', align_corners=False)

    def forward(self, x):
        x0 = self.e0(x)
        x1 = self.e1(x0)
        x2 = self.e2(x1)
        x3 = self.e3(x2)
        x4 = self.e4(x3)
        y = self.d3(torch.cat([self.up(x4, x3), x3], 1))
        y = self.d2(torch.cat([self.up(y, x2), x2], 1))
        y = self.d1(torch.cat([self.up(y, x1), x1], 1))
        y = self.d0(torch.cat([self.up(y, x0), x0], 1))
        return self.head(y)


def prep(rgb_u8):
    """HxWx3 uint8 numpy -> 1x3xhxw float tensor, scaled to about AREA pixels (sides multiple of 16)."""
    import numpy as np
    h, w = rgb_u8.shape[:2]
    s = (AREA / float(h * w)) ** 0.5
    nh, nw = max(16, int(round(h * s / 16)) * 16), max(16, int(round(w * s / 16)) * 16)
    x = torch.from_numpy(np.ascontiguousarray(rgb_u8)).permute(2, 0, 1)[None].float().div_(255.0)
    if (nh, nw) != (h, w):
        x = F.interpolate(x, size=(nh, nw), mode='bilinear', align_corners=False, antialias=True)
    return x
