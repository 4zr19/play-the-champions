"""Pull the target players' and control masters' games out of the raw sources."""
from __future__ import annotations

import io
import re
from multiprocessing import Pool
from pathlib import Path

import chess
import chess.pgn
import pandas as pd
import pyarrow.compute as pc
import pyarrow.dataset as ds
import yaml

from .names import ROOT, cfg, match, norm

HEAD = ["White", "Black", "Date", "Event", "Site", "Round", "Result", "WhiteElo", "BlackElo", "TimeControl",
        "Source", "SourceQuality", "WhiteTitle", "BlackTitle", "ECO", "WhiteFideId", "BlackFideId"]


def year_of(date: str | None) -> int | None:
    m = re.match(r"(\d{4})", date or "")
    y = int(m[1]) if m else 0
    return y if 1400 < y < 2100 else None


def control_of(name: str, year: int | None, c: dict) -> str | None:
    """Return the control master's key when the game falls in one of his windows."""
    if year is None:
        return None
    n = norm(name)
    for w, (lo, hi) in c["windows"].items():
        if lo <= year <= hi:
            for k in c["controls"][w]:
                if n.startswith(k):
                    return k.split(",")[0]
    return None


def select_gigabase(c: dict) -> pd.DataFrame:
    d = ds.dataset(ROOT / c["gigabase_index"])
    names = set()
    for col in ("White", "Black"):
        for b in d.to_batches(columns=[col]):
            names.update(b.column(0).unique().to_pylist())
    prefixes = tuple({k for v in c["controls"].values() for k in v})
    want = [n for n in names if n and (match(n) or norm(n).startswith(prefixes))]
    f = pc.field("White").isin(want) | pc.field("Black").isin(want)
    df = d.to_table(columns=["offset", "length", *HEAD], filter=f).to_pandas()
    y = df.Date.map(year_of)
    keep = [bool(match(w or "") or match(b or "") or control_of(w or "", yy, c) or control_of(b or "", yy, c))
            for w, b, yy in zip(df.White, df.Black, y.where(y.notna(), None))]
    return df[keep].sort_values("offset").reset_index(drop=True)


def parse_text(text: str) -> dict:
    """Return the validated main line of one PGN game."""
    g = chess.pgn.read_game(io.StringIO(text))
    if g is None:
        return dict(moves="", plies=0, parse_error=True, nonstandard=False, final="")
    b = g.board()
    nonstd = b.fen() != chess.STARTING_FEN
    mv = []
    for m in g.mainline_moves():
        mv.append(m.uci())
        b.push(m)
    return dict(moves=" ".join(mv), plies=len(mv), parse_error=bool(g.errors), nonstandard=nonstd,
                final=f"{b.board_fen()} {'w' if b.turn else 'b'}")


def _parse_offsets(args):
    path, items = args
    out = []
    with open(path, "rb") as f:
        for off, ln in items:
            f.seek(off)
            out.append(parse_text(f.read(ln).decode("utf-8", "replace")))
    return out


def _parse_texts(texts):
    return [parse_text(t) for t in texts]


def _read_pgnmentor(c: dict) -> tuple[pd.DataFrame, list[str]]:
    rows, texts = [], []
    for p in sorted((ROOT / c["pgnmentor_dir"]).glob("*/*.pgn")):
        s = p.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")
        for i, g in enumerate(re.split(r"\n(?=\[Event )", "\n" + s)[1:]):
            h = dict(re.findall(r'^\[(\w+) "(.*)"\]', g, re.M))
            rows.append({"offset": i, "length": len(g), **{k: h.get(k) for k in HEAD}, "Source": f"PGNMentor/{p.stem}"})
            texts.append(g)
    return pd.DataFrame(rows), texts


def run(workers: int = 8) -> pd.DataFrame:
    c = cfg()
    gb = select_gigabase(c)
    pm, texts = _read_pgnmentor(c)
    items = list(zip(gb.offset, gb.length))
    path = str(ROOT / c["gigabase_pgn"])
    with Pool(workers) as p:
        a = [r for part in p.imap(_parse_offsets, [(path, items[i:i + 500]) for i in range(0, len(items), 500)]) for r in part]
        b = [r for part in p.imap(_parse_texts, [texts[i:i + 500] for i in range(0, len(texts), 500)]) for r in part]
    gb["db"], pm["db"] = "gigabase", "pgnmentor"
    df = pd.concat([pd.concat([gb, pd.DataFrame(a)], axis=1), pd.concat([pm, pd.DataFrame(b)], axis=1)], ignore_index=True)
    out = ROOT / "data/interim/raw_games.parquet"
    df.to_parquet(out)
    print(f"{len(df):,} raw records -> {out}")
    return df


if __name__ == "__main__":
    run()
