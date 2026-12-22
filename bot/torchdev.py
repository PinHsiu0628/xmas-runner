"""Which device PyTorch runs on: an NVIDIA card (CUDA) if there is one, else the Apple GPU (MPS),
else the CPU. XR_DEVICE=cpu / cuda / mps / cuda:1 picks one by hand."""
import os

import torch


def pick():
    want = os.environ.get('XR_DEVICE')
    if want:
        return want
    if torch.cuda.is_available():
        # the same picture sizes every step: let cuDNN pick its fastest way once
        torch.backends.cudnn.benchmark = True
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True
        return 'cuda'
    if torch.backends.mps.is_available():
        return 'mps'
    return 'cpu'
