import torch

from styleengine import lora
from styleengine.model import Config, PolicyNet
from styleengine.style import Style

C = Config(dim=32, heads=4, blocks=2, elo_dim=8, gab_gen=8, gab_square=4, gab_hidden=8)


def net():
    torch.manual_seed(0)
    n = PolicyNet(C)
    torch.nn.init.normal_(n.gab)
    return n.eval()


def test_adapter_starts_neutral_trains_alone_and_merges_exactly():
    n, x, e = net(), torch.rand(3, 64, 96), torch.full((3,), 2800.)
    before = n(x, e, e)[0]
    lora.add(n, 4)
    n.eval()
    assert torch.allclose(n(x, e, e)[0], before, atol=1e-6)
    names = lora.trainable(n)
    assert names and all(k.endswith((".a", ".b")) for k in names)
    for p in names.values():
        torch.nn.init.normal_(p, std=.1)
    after = n(x, e, e)[0]
    m = lora.merge(n)
    assert not torch.allclose(after, before) and torch.allclose(m(x, e, e)[0], after, atol=1e-4)
    assert set(m.state_dict()) == set(PolicyNet(C).state_dict())


def test_style_vector():
    s = Style(["a", "b"], [1950, 1970, 1990], 32)
    torch.nn.init.normal_(s.who.weight), torch.nn.init.normal_(s.era.weight)
    y = torch.tensor([1940., 1950., 1960., 1990., 2030.])
    v = s(torch.zeros(5, dtype=torch.long), y) - s.who.weight[0]
    e = s.era.weight
    for got, want in zip(v, (e[0], e[0], (e[0] + e[1]) / 2, e[2], e[2])):
        assert torch.allclose(got, want, atol=1e-5)
    n, x, r = net(), torch.rand(2, 64, 96), torch.full((2,), 2800.)
    assert torch.allclose(n(x, r, r, torch.zeros(2, 32))[0], n(x, r, r)[0], atol=1e-6)
