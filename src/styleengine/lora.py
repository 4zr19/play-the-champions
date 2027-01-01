"""Low-rank adapters on a frozen network, and merging them back into plain weights."""
import copy

import torch
import torch.nn as nn


class LoRA(nn.Module):
    def __init__(self, base: nn.Linear, rank: int, dropout: float):
        super().__init__()
        self.base = base.requires_grad_(False)
        w = base.weight
        self.a = nn.Parameter(torch.randn(rank, base.in_features, device=w.device) / base.in_features ** .5)
        self.b = nn.Parameter(torch.zeros(base.out_features, rank, device=w.device))      # starts as no change at all
        self.drop = nn.Dropout(dropout)

    def forward(self, x):
        return self.base(x) + self.drop(x) @ self.a.T @ self.b.T

    def merged(self) -> nn.Linear:
        m = copy.deepcopy(self.base)
        with torch.no_grad():
            m.weight += self.b @ self.a
        return m


LAYERS = (("attn", "qkv"), ("attn", "out"), (None, "up"), (None, "down"))


def add(net, rank: int, dropout=0.1, heads=True):
    """Freeze everything and wrap each block's linear layers, plus the move head."""
    net.requires_grad_(False)
    if rank:
        for b in net.blocks:
            for sub, name in LAYERS:
                o = getattr(b, sub) if sub else b
                setattr(o, name, LoRA(getattr(o, name), rank, dropout))
        if heads:
            net.src, net.dst = LoRA(net.src, rank, dropout), LoRA(net.dst, rank, dropout)
    return net


def merge(net):
    """A plain copy with the adapters folded in: same outputs, no extra cost."""
    net = copy.deepcopy(net)
    for mod in list(net.modules()):
        for name, ch in list(mod.named_children()):
            if isinstance(ch, LoRA):
                setattr(mod, name, ch.merged())
    return net


def trainable(net) -> dict:
    return {k: p for k, p in net.named_parameters() if p.requires_grad}
