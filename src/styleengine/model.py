"""The Maia-3 policy and value network (Chessformer, encoder over 64 squares).

Architecture and weights: CSSLab/maia3, AGPL-3.0. This is a compact version
that loads the released weights; tests check that it gives the same outputs.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F

from .moves import HISTORY


@dataclass(frozen=True)
class Config:
    dim: int = 512
    heads: int = 16
    blocks: int = 8
    elo_dim: int = 128
    mlp_ratio: float = 2.0
    gab_gen: int = 128
    gab_square: int = 32
    gab_hidden: int = 128


class Attention(nn.Module):
    """Self-attention with a learned bias for every pair of squares that depends on the position."""

    def __init__(self, c: Config):
        super().__init__()
        self.h, self.gen = c.heads, c.gab_gen
        self.qkv = nn.Linear(c.dim, 3 * c.dim, bias=False)
        self.out = nn.Linear(c.dim, c.dim, bias=False)
        self.sm1 = nn.Linear(c.dim, c.gab_square)
        self.sm2 = nn.Linear(64 * c.gab_square, c.gab_hidden)
        self.ln1 = nn.LayerNorm(c.gab_hidden)
        self.sm3 = nn.Linear(c.gab_hidden, c.heads * c.gab_gen)
        self.ln2 = nn.LayerNorm(c.heads * c.gab_gen)

    def forward(self, x, gab):
        B, _, D = x.shape
        y = self.ln1(F.gelu(self.sm2(self.sm1(x).flatten(1))))
        y = self.ln2(F.gelu(self.sm3(y))).view(B, self.h, self.gen)
        bias = (y @ gab.T).view(B, self.h, 64, 64)
        q, k, v = self.qkv(x).view(B, 64, 3, self.h, D // self.h).permute(2, 0, 3, 1, 4)
        a = F.scaled_dot_product_attention(q, k, v, attn_mask=bias.to(q.dtype))
        return self.out(a.transpose(1, 2).reshape(B, 64, D))


class Block(nn.Module):
    def __init__(self, c: Config):
        super().__init__()
        self.attn = Attention(c)
        self.up, self.down = nn.Linear(c.dim, int(c.dim * c.mlp_ratio)), nn.Linear(int(c.dim * c.mlp_ratio), c.dim)
        self.norm1, self.norm2 = nn.RMSNorm(c.dim), nn.RMSNorm(c.dim)

    def forward(self, x, gab):
        x = self.norm1(x + self.attn(x, gab))
        return self.norm2(x + self.down(F.gelu(self.up(x))))


class PolicyNet(nn.Module):
    def __init__(self, c: Config = Config()):
        super().__init__()
        self.c = c
        self.elo_low, self.elo_high = nn.Embedding(1, c.elo_dim), nn.Embedding(1, c.elo_dim)
        self.embed = nn.Linear(12 * HISTORY + 2 * c.elo_dim, c.dim)
        self.gab = nn.Parameter(torch.empty(64 * 64, c.gab_gen))
        self.blocks = nn.ModuleList(Block(c) for _ in range(c.blocks))
        self.norm, self.last = nn.LayerNorm(c.dim), nn.LayerNorm(c.dim)
        self.value_hid, self.value = nn.Linear(c.dim, c.dim), nn.Linear(c.dim, 3)
        self.src, self.dst = nn.Linear(c.dim, c.dim, bias=False), nn.Linear(c.dim, c.dim, bias=False)
        self.promo = nn.Linear(c.dim, 4, bias=False)

    def elo(self, e):
        w = (e.float().clamp(0, 5000) / 5000).unsqueeze(1)
        return w * self.elo_low.weight + (1 - w) * self.elo_high.weight

    def features(self, planes, own_elo, opp_elo, style=None, tap=None):
        """Final square features (B, 64, D). style (B, D) is added to every square: who is playing, and when.
        With tap = k also the features before block k, for a Judge."""
        e = torch.cat([self.elo(own_elo), self.elo(opp_elo)], 1).unsqueeze(1).expand(-1, 64, -1)
        x = self.embed(torch.cat([planes, e], -1))
        if style is not None:
            x = x + style.unsqueeze(1)
        for i, b in enumerate(self.blocks):
            if i == tap:
                early = x
            x = b(x, self.gab)
        return self.norm(x) if tap is None else (self.norm(x), early)

    def forward(self, planes, own_elo, opp_elo, style=None, judge=None):
        """planes (B, 64, 96). Returns move logits (B, 4352) and loss/draw/win logits (B, 3) for the mover; with a Judge the latter come with its verdict (B,)."""
        x = self.features(planes, own_elo, opp_elo, style, judge.start if judge is not None else None)
        if judge is not None:
            x, early = x
        r = math.sqrt(self.c.dim)
        dst = self.dst(x)
        base = self.src(x) @ dst.transpose(1, 2) / r
        promo = base[:, 48:56, 56:64].unsqueeze(-1) + (self.promo(dst[:, 56:64]) * r).unsqueeze(1)
        moves = torch.cat([base.flatten(1), promo.flatten(1)], 1)
        g = self.last(x.mean(1))
        v = self.value(F.relu(self.value_hid(g)))
        return moves, v if judge is None else (v, judge(early))


class Judge(nn.Module):
    """A second ending for the network's last blocks that says how good a position is (judgement.py). The move choice does not pass through it."""

    def __init__(self, net: PolicyNet, start=6):
        super().__init__()
        self.start = start
        self.blocks = copy.deepcopy(net.blocks[start:])
        self.gab = nn.Parameter(net.gab.detach().clone())
        self.norm, self.last, self.value_hid = copy.deepcopy(net.norm), copy.deepcopy(net.last), copy.deepcopy(net.value_hid)
        self.out = nn.Linear(net.c.dim, 1)
        with torch.no_grad():                                   # starts as the old verdict: win minus loss
            self.out.weight.copy_(net.value.weight[2:3] - net.value.weight[0:1])
            self.out.bias.copy_(net.value.bias[2:3] - net.value.bias[0:1])

    def forward(self, x):
        """Logit of the mover's expected score."""
        for b in self.blocks:
            x = b(x, self.gab)
        return self.out(F.relu(self.value_hid(self.last(self.norm(x).mean(1))))).squeeze(1)


def load_judge(net: PolicyNet, z: dict) -> Judge:
    j = Judge(net, z["start"])
    j.load_state_dict(z["judge"])
    return j.eval().to(net.gab.device).requires_grad_(False)


_NAMES = {"elo_embedding_low": "elo_low", "elo_embedding_high": "elo_high", "token_projection": "embed", "gab_shared_weight": "gab",
          "transformer.norm": "norm", "last_ln": "last", "fc_value_hid": "value_hid", "fc_value": "value",
          "proj_sq_from": "src", "proj_sq_to": "dst", "promo_bias_proj": "promo"}
_BLOCK = {"self_attn.mha.in_proj_weight": "attn.qkv.weight", "self_attn.mha.out_proj.": "attn.out.", "self_attn.": "attn.",
          "linear1.": "up.", "linear2.": "down."}


def convert(sd: dict) -> dict:
    """Released parameter names to ours. The thinking-time head is unused and dropped."""
    out = {}
    for k, v in sd.items():
        k = k.removeprefix("_orig_mod.").removeprefix("module.").replace("smolgen", "gab")
        if k.startswith("fc_ponder") or k.endswith("self_attn.gab_weight"):      # the latter are copies of the shared table
            continue
        if k.startswith("transformer.layers."):
            _, _, i, rest = k.split(".", 3)
            a = next((a for a in _BLOCK if rest.startswith(a)), None)
            out[f"blocks.{i}." + (rest.replace(a, _BLOCK[a], 1) if a else rest)] = v
        else:
            a = next((a for a in _NAMES if k == a or k.startswith(a + ".")), None)
            out[_NAMES[a] + k[len(a):] if a else k] = v
    return out


def load(path: str | Path, device: str = "cpu") -> PolicyNet:
    ck = torch.load(path, map_location="cpu", weights_only=True)
    sd = ck.get("model_state_dict", ck)
    net = PolicyNet()
    net.load_state_dict(convert(sd))          # strict: any missing or extra weight is an error
    return net.eval().to(device)
