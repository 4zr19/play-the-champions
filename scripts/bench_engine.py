"""Where does the time go: engine search, or talking to it?"""
import subprocess, sys, time, threading
import chess, chess.engine, pandas as pd
from styleengine.extract import cfg
from styleengine.names import ROOT
c = cfg(); SF = str(ROOT / c["stockfish"]["path"])
g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["moves"]).moves
games = [m.split()[:80] for m in g.sample(16, random_state=1) if len(m.split()) >= 40]

def raw(moves, nodes, mpv, k, limit=40):
    p = subprocess.Popen([SF], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    def say(s): p.stdin.write(s + "\n"); p.stdin.flush()
    say("uci"); say(f"setoption name MultiPV value {mpv}"); say("setoption name Hash value 32"); say("setoption name UCI_ShowWDL value true"); say("isready")
    while p.stdout.readline().strip() != "readyok": pass
    t = time.time(); eng = 0; lines = 0
    for i in range(limit):
        say("position startpos moves " + " ".join(moves[:i])); say(f"go nodes {nodes}")
        last = ""
        while True:
            l = p.stdout.readline(); lines += 1
            if l.startswith("bestmove"): break
            if " time " in l: last = l
        eng += int(last.split(" time ")[1].split()[0])
    res[k] = (time.time() - t) / limit * 1000, eng / limit, lines / limit
    say("quit")

for workers in (1, 7, 10):
    res = {}
    th = [threading.Thread(target=raw, args=(games[k % len(games)], 100000, 3, k)) for k in range(workers)]
    t = time.time(); [x.start() for x in th]; [x.join() for x in th]
    v = list(res.values()); print("raw workers", workers, "wall ms/pos", round(sum(a for a, *_ in v) / len(v)), "engine-reported ms", round(sum(b for _, b, _ in v) / len(v)), "lines", round(v[0][2]))
e = chess.engine.SimpleEngine.popen_uci(SF); e.configure({"Hash": 32, "UCI_ShowWDL": True}); b = chess.Board(); t = time.time()
for m in games[0][:40]:
    e.analyse(b, chess.engine.Limit(nodes=100000), multipv=3, game="x"); b.push_uci(m)
print("python-chess single, wall ms/pos", round((time.time() - t) / 40 * 1000)); e.quit()
