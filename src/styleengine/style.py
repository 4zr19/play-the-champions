"""Who is playing and when, as one vector added to every square."""
import torch
import torch.nn as nn


class Style(nn.Module):
    def __init__(self, names: list[str], knots: list[float], dim=512):
        super().__init__()
        self.names, self.index = list(names), {n: i + 1 for i, n in enumerate(names)}
        self.who = nn.Embedding(len(names) + 1, dim)        # 0 is an unnamed master
        self.era = nn.Embedding(len(knots), dim)
        self.register_buffer("knots", torch.tensor(knots, dtype=torch.float32))
        nn.init.zeros_(self.who.weight)
        nn.init.zeros_(self.era.weight)

    def forward(self, who, year):
        """year is interpolated between the two nearest knots."""
        k = self.knots
        y = year.float().clamp(k[0], k[-1])
        j = (torch.searchsorted(k, y, right=True) - 1).clamp(0, len(k) - 2)
        t = ((y - k[j]) / (k[j + 1] - k[j])).unsqueeze(1)
        return self.who(who) + (1 - t) * self.era(j) + t * self.era(j + 1)
