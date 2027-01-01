"""Writes the players for the browser version: website/data/base.* (shared by all) and website/data/<player>.*.

  python scripts/web_export.py [tal fischer ...]          all five if none is named

The player files are only read. A player's network is the shared base plus small low-rank changes, so only those changes are stored for him.
The base is stored in half precision. Nothing in website/data belongs on the internet before the licence question in docs/SOURCES.md is settled.
"""
import json
import shutil
import sys

import chess.polyglot
import chess.svg
import numpy as np
import torch
import yaml

from styleengine.names import ROOT
from styleengine.value import K

OUT = ROOT / "website/data"


class Pack:
    """Many arrays in one file, with a list of where each one is."""

    def __init__(self):
        self.parts, self.index, self.size = [], {}, 0

    def add(self, name, t, half):
        a = t.detach().cpu().float().numpy().astype("<f2" if half else "<f4")
        assert np.isfinite(a).all(), name
        raw = a.tobytes()
        self.index[name] = dict(at=self.size, shape=list(a.shape), type="f2" if half else "f4")
        raw += b"\0" * (-len(raw) % 4)
        self.parts.append(raw)
        self.size += len(raw)

    def write(self, name, **extra):
        (OUT / f"{name}.bin").write_bytes(b"".join(self.parts))
        (OUT / f"{name}.json").write_text(json.dumps(dict(tensors=self.index, **extra), separators=(",", ":")), "utf-8")
        print(f"{name}: {self.size / 1e6:.1f} MB and {(OUT / f'{name}.json').stat().st_size / 1e6:.2f} MB")


def factors(d: torch.Tensor):
    """d = b @ a with as few columns as possible."""
    u, s, v = torch.linalg.svd(d.double(), full_matrices=False)
    r = int((s > 1e-3 * s[0]).sum())
    b, a = u[:, :r] * s[:r], v[:r]
    assert (b @ a - d).abs().max() < 1e-5
    return b, a


def main():
    (OUT / "pieces").mkdir(parents=True, exist_ok=True)
    for k, g in chess.svg.PIECES.items():                       # the board looks like the app's
        (OUT / f"pieces/{'w' if k.isupper() else 'b'}{k.upper()}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 45 45">{g}</svg>', "utf-8")
    shutil.copy(ROOT / "src/styleengine/web_files/board.css", OUT / "board.css")
    cards = yaml.safe_load((ROOT / "configs/engine.yaml").read_text("utf-8"))["personalities"]
    (OUT / "players.json").write_text(json.dumps({k.lower(): {x: v[x] for x in ("name", "years", "about")} for k, v in cards.items() if "years" in v}, ensure_ascii=False), "utf-8")
    base = None
    for who in sys.argv[1:] or ["tal", "nezhmetdinov", "fischer", "kasparov", "carlsen"]:
        z = torch.load(ROOT / f"models/{who}/{who}.pt", map_location="cpu", weights_only=True)
        if base is None:
            base, judge, start, p = z["base"], z["judge"]["judge"], z["judge"]["start"], Pack()        # the first player named must be one with a judge
            for k, t in base.items():
                p.add(k, t, True)
            for k, t in z["judge"]["judge"].items():
                p.add("judge." + k, t, True)
            p.write("base", start=z["judge"]["start"], random=[f"{x:016x}" for x in chess.polyglot.POLYGLOT_RANDOM_ARRAY])
        assert all(torch.equal(base[k], t) for k, t in z["base"].items())
        p = Pack()
        for k, t in z["net"].items():
            if not torch.equal(t, base[k]):
                b, a = factors(t - base[k])
                p.add(k + ":b", b, False), p.add(k + ":a", a, False)
        p.add("style", z["styles"]["Prime"], False), p.add("opponent", z["styles"]["opponent Prime"], False)
        heads = z["head"] if isinstance(z["head"], list) else [z["head"]]
        for i, h in enumerate(heads):
            for k, t in h.items():
                p.add(f"head.{i}.{k}", t, False)
        assert z["depth"] == 2                                  # the only way of weighing moves the browser version knows
        judged = bool(z.get("judge"))                           # the same defaults as in brain.py
        if judged:
            assert z["judge"]["start"] == start and all(torch.equal(judge[k], t) for k, t in z["judge"]["judge"].items())
        keep = ("rating", "temperature", "value_strength", "book_k", "looks", "calculation", "focus", "behaviour")
        p.write(who, settings=dict({k: z[k] for k in keep}, heads=len(heads), shortlist=z.get("shortlist", K), judge_share=z.get("judge_share", 0.) if judged else 0., notice=z.get("notice", 0.) if judged else 0.), book=json.loads((ROOT / z["book"]).read_text("utf-8"))["books"]["Prime"])


if __name__ == "__main__":
    main()
