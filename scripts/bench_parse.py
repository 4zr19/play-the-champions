"""How many games does the selection hold, and how fast is parsing?"""
import time
import pyarrow.dataset as ds, pyarrow.parquet as pq
from styleengine.extract import cfg, parse_text
import styleengine.names as n
c = cfg()
t = pq.read_table("data/interim/gigabase_index/part-030.parquet", columns=["offset", "length"]).slice(0, 300).to_pylist()
with open(c["gigabase_pgn"], "rb") as f:
    txt = []
    for r in t:
        f.seek(r["offset"]); txt.append(f.read(r["length"]).decode("utf8", "replace"))
s = time.time(); [parse_text(x) for x in txt]; print("ms/game", (time.time() - s) / len(txt) * 1000)
