"""Move match of the untuned base policy on each player's validation games: the number each personality must beat."""
import json

import numpy as np

from .model import load
from .movematch import WEIGHTS, ci, dataset, player_games, scores
from .names import ROOT

if __name__ == "__main__":
    net, g, out = load(WEIGHTS, "cuda"), player_games("val"), {}
    for (p, era), d in [((p, e), d[d.in_era] if e else d) for p, d in g.groupby("player") for e in (False, True)]:
        if p == "nezhmetdinov" and era:
            continue                    # his era is his whole career
        D = dataset(list(zip(d.moves, d.colour == "white")), workers=3)
        r = scores(net, D, 2800, 2800, (1.0, 0.5))
        m = {k: [float(x) for x in ci(100 * v, D["game"])] for k, v in (("top1", r["rank"] == 0), ("top3", r["rank"] < 3))}
        m["perplexity"] = [float(np.exp(x)) for x in ci(-r["lp"][:, 0], D["game"])]
        m["sampled_match_t1"], m["sampled_match_t05"] = (float(100 * np.exp(r["lp"][:, i]).mean()) for i in (0, 1))
        out[f"{p}{' (era)' if era else ''}"] = dict(games=len(d), positions=len(D["Y"]), **m)
        print(f"{p:13s}{'era' if era else 'all':4s} games {len(d):4d} positions {len(D['Y']):6d} top1 {m['top1'][0]:.1f} [{m['top1'][1]:.1f}, {m['top1'][2]:.1f}] "
              f"top3 {m['top3'][0]:.1f} perplexity {m['perplexity'][0]:.2f} sampled match T=1 {m['sampled_match_t1']:.1f} T=0.5 {m['sampled_match_t05']:.1f}", flush=True)
    (ROOT / "reports/base_policy.json").write_text(json.dumps(out, indent=1), "utf-8")
