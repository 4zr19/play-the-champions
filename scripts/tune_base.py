"""Choose history format and rating input for the base policy on validation games."""
import time
import numpy as np
from styleengine.movematch import WEIGHTS, dataset, player_games, scores
from styleengine.model import load

if __name__ == "__main__":
    t = time.time()
    g = player_games("val", max_games=100)
    games = [(m, c == "white") for m, c in zip(g.moves, g.colour)]
    net = load(WEIGHTS, "cuda")
    D = {}
    for v in ("mover", "fixed", "none"):
        D[v] = dataset(games, v)
        r = scores(net, D[v], 2500, 2500)
        print(f"{v:6s} n={len(r['rank'])} top1 {100*(r['rank']==0).mean():.2f} top3 {100*(r['rank']<3).mean():.2f} perplexity {np.exp(-r['lp'].mean()):.3f}  [{time.time()-t:.0f}s]", flush=True)
    temps = (.7, .8, .9, 1., 1.1)
    for e in (1500, 2000, 2300, 2600, 2800, 3000, 3300, 3600):
        r = scores(net, D["mover"], e, e, temps)
        print(f"elo {e} top1 {100*(r['rank']==0).mean():.2f} top3 {100*(r['rank']<3).mean():.2f} perplexity by temperature "
              + " ".join(f"{a}:{np.exp(-r['lp'][:, i].mean()):.3f}" for i, a in enumerate(temps)) + f"  [{time.time()-t:.0f}s]", flush=True)
