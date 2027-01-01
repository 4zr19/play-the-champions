"""Run once after the setup: is everything there, and does it work? Ends with an error if not."""
from __future__ import annotations

import sys

import yaml

from .names import ROOT, cfg


def missing() -> list[str]:
    want = [cfg()["stockfish"]["path"], "src/styleengine/quiz_games.json"]
    for p in yaml.safe_load((ROOT / "configs/engine.yaml").read_text("utf-8"))["personalities"].values():
        f = p.get("file") or p["weights"]
        want += [f] + ([f"{f.rsplit('/', 1)[0]}/book_train.json"] if "file" in p else [])
    return [f for f in want if not (ROOT / f).is_file()]


def main():
    if gone := missing():
        sys.exit("  These files are missing. Unpack the whole archive again: " + ", ".join(gone))
    import chess.engine
    import torch
    with chess.engine.SimpleEngine.popen_uci(str(ROOT / cfg()["stockfish"]["path"]), timeout=60) as e:
        e.play(chess.Board(), chess.engine.Limit(nodes=1000))
    print("  Ready. He thinks on the", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "processor", flush=True)


if __name__ == "__main__":
    main()
