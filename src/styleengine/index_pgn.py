"""Index every game header of a very large PGN into parquet shards.

The movetext is not parsed; `offset`/`length` point back into the PGN so later
stages can read just the games they need.
"""
from __future__ import annotations

import argparse
import os
import re
import time
from multiprocessing import Pool
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

TAG = re.compile(rb'^\[(\w+) "(.*)"\]', re.M)
COLUMNS = [
    "White", "Black", "Date", "Event", "Site", "Round", "Result", "PlyCount",
    "WhiteElo", "BlackElo", "WhiteFideId", "BlackFideId", "WhiteTitle", "BlackTitle",
    "ECO", "TimeControl", "EventType", "Source", "SourceQuality",
    "IdentityEvidenceWhite", "IdentityEvidenceBlack", "DeduplicatorId", "FEN",
]
KEYS = [c.encode() for c in COLUMNS]
MARK = b"\n[Event "
CHUNK = 32 << 20


def _iter_games(path: str, start: int, end: int):
    """Yield (offset, bytes) for games whose '[Event ' tag begins in [start, end)."""
    with open(path, "rb") as f:
        # Step back one byte so a game starting exactly at `start` is seen.
        base = max(start - 1, 0)
        f.seek(base)
        buf = f.read(CHUNK)
        if start == 0:
            buf, base = b"\n" + buf, -1
        pos = buf.find(MARK)
        while pos < 0:
            more = f.read(CHUNK)
            if not more:
                return
            buf += more
            pos = buf.find(MARK)
        while pos >= 0:
            nxt = buf.find(MARK, pos + 1)
            while nxt < 0:
                more = f.read(CHUNK)
                if not more:
                    break
                buf, base, pos = buf[pos:], base + pos, 0
                scan_from = max(len(buf) - len(MARK), 1)
                buf += more
                nxt = buf.find(MARK, scan_from)
            off = base + pos + 1
            if off >= end:
                return
            stop = nxt if nxt >= 0 else len(buf)
            yield off, buf[pos + 1:stop]
            pos = nxt


def _work(args):
    path, start, end, out = args
    rows = {c: [] for c in COLUMNS}
    offs, lens, writer, n = [], [], None, 0

    def flush():
        nonlocal writer, offs, lens, rows
        if not offs:
            return
        t = pa.table({"offset": pa.array(offs, pa.int64()), "length": pa.array(lens, pa.int32()),
                      **{c: pa.array(v, pa.string()) for c, v in rows.items()}})
        if writer is None:
            writer = pq.ParquetWriter(out, t.schema, compression="zstd")
        writer.write_table(t)
        offs, lens, rows = [], [], {c: [] for c in COLUMNS}

    for off, g in _iter_games(path, start, end):
        d = dict(TAG.findall(g))
        offs.append(off)
        lens.append(len(g))
        for c, k in zip(COLUMNS, KEYS):
            v = d.get(k)
            rows[c].append(v.decode("utf-8", "replace") if v is not None else None)
        n += 1
        if len(offs) >= 200_000:
            flush()
    flush()
    if writer:
        writer.close()
    return n


def build_index(pgn: str, out_dir: str, workers: int = 8, parts: int = 32) -> int:
    size = os.path.getsize(pgn)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for old in Path(out_dir).glob("part-*.parquet"):
        old.unlink()
    b = [size * i // parts for i in range(parts + 1)]
    jobs = [(pgn, b[i], b[i + 1], str(Path(out_dir) / f"part-{i:03d}.parquet")) for i in range(parts)]
    t, total = time.time(), 0
    with Pool(workers) as p:
        for n in p.imap_unordered(_work, jobs):
            total += n
    print(f"indexed {total:,} games in {time.time() - t:.0f}s")
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pgn")
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    build_index(a.pgn, a.out, a.workers)
