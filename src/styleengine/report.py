"""Build reports/phase1.md from the measured results."""
from __future__ import annotations

import json

import pandas as pd

from .extract import cfg
from .names import ROOT, players

R = ROOT / "reports"
ORDER = ["tal", "nezhmetdinov", "fischer", "kasparov", "carlsen"]
MIN_ENGINE_GAMES = 100       # below this, engine-based rows are not reported


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, r)) + " |" for r in rows)])


def main():
    P, c = players(), cfg()
    log = json.loads((R / "clean_log.json").read_text("utf-8"))
    pg = pd.read_parquet(ROOT / "data/processed/player_games.parquet")
    g = pd.read_parquet(ROOT / "data/processed/games.parquet", columns=["game_id", "online", "event_kind", "time_class", "n_records", "year"])
    m = pg.merge(g, on="game_id")
    off = m[~m.online]
    out = ["# Phase 1 report: data and style profiles", "", "## Usable games and positions", "",
           "Positions are the player's own moves only. Online games are kept in the dataset but marked and not counted here.", ""]
    rows = []
    for p in ORDER:
        d = off[off.player == p]
        serious = d[(d.event_kind == "normal") & ~d.time_class.isin(["blitz", "bullet", "rapid", "correspondence"])]
        s = d.split.value_counts()
        rows.append([P[p]["display"], f"{len(d):,}", f"{d.moves.sum():,}", f"{P[p]['era'][0]}-{P[p]['era'][1]}", f"{d.in_era.sum():,}",
                     f"{serious.in_era.sum():,}", f"{s['train']:,} / {s['val']:,} / {s['test']:,}"])
    out += [table(["Player", "Games", "Positions", "Era", "Games in era", "Serious games in era", "Train / val / test"], rows), ""]
    on = m[m.online].player.value_counts()
    out += ["Held separately, online play: " + ", ".join(f"{P[k]['display']} {v:,}" for k, v in on.items()) + ".", ""]

    acc = log["raw_records_accepted_name"]
    out += ["## Deduplication", "", table(["Player", "Records found", "Distinct games", "Copies removed"],
            [[P[p]["display"], f"{acc[p]:,}", f"{(m.player == p).sum():,}", f"{100 * (1 - (m.player == p).sum() / acc[p]):.0f}%"] for p in ORDER]), "",
            f"- Games whose sources disagreed about who played, settled by a weighted vote: {log['disputed_player_games']} (`disputed_players.csv`)",
            f"- Records with colours swapped: {log['colour_conflicts']} games (`colour_conflicts.csv`)",
            f"- Left out because the name could be a namesake: {sum(log['excluded_unconfirmed_name'].values())} games; outside the player's career: {log['excluded_out_of_career']} (`excluded_names.csv`)",
            f"- Records with illegal moves: {log['parse_errors']}; shorter than {c['min_plies']} plies: {log['excluded_short']}", ""]
    if (R / "leakage.json").exists():
        L = json.loads((R / "leakage.json").read_text("utf-8"))
        out += ["## Leakage", "", "No game, near-duplicate or repeated game appears in two splits (checked in `tests/test_dataset.py`). "
                "Positions after move 10 that also occur in training, which Phase 3 will score separately:", "",
                table(["Player", "Test positions", "Seen in training"], [[P[p]["display"], f"{L[p]['test_positions']:,}", f"{L[p]['seen_pct']}%"] for p in ORDER]), ""]

    d = json.loads((R / "profiles.json").read_text("utf-8"))
    out += ["## Style profiles", "", "Serious games in the chosen era, against the listed same-era masters. **Bold** means the 95% interval of the "
            "difference excludes zero. Rank 1 is the highest value among the player and the individual masters.", ""]
    for p in ORDER:
        r = d["profiles"][p]
        out += [f"### {P[p]['display']}", "", f"{r['n_board']:,} games against {r['nc_board']:,} control games by {r['masters']} masters."]
        eng = r["n_engine"] >= MIN_ENGINE_GAMES
        out += [f"Stockfish-based rows use {r['n_engine']:,} and {r['nc_engine']:,} games." if eng else
                f"**Stockfish-based measures are not available yet** ({r['n_engine']} games analysed, {MIN_ENGINE_GAMES} needed).", ""]
        rows = []
        for k, v in r["metrics"].items():
            if v["kind"] == "engine" and not eng:
                continue
            val = f"{v['value']:.2f}{v['unit']}"
            rows.append([k.strip() if not k.startswith(" ") else "– " + k.strip(), f"**{val}**" if v["clear"] else val, f"{v['lo']:.2f} to {v['hi']:.2f}",
                         f"{v['base']:.2f}{v['unit']}", f"{int(v['rank_high'])} of {v['of']}" if v["of"] > 3 else "–"])
        out += [table(["Measure", "Player", "95% interval", "Masters", "Rank"], rows), ""]
        o = d["openings"][p]
        f = lambda x, n: ", ".join(f"{a} {100 * b / n:.0f}%" for a, b in x) if n else "–"
        out += [f"Openings: White {f(o['white'], o['n_white'])}. Against 1.e4: {f(o['e2e4'], o['n_e2e4'])}. Against 1.d4: {f(o['d2d4'], o['n_d2d4'])}.", ""]
    out += ["## Limits", "",
            "- Opponent strength is not adjusted for. A player facing weaker fields can look more accurate or more aggressive.",
            "- Intervals cover chance variation between games. They do not cover differences between masters, so read them together with the rank.",
            "- About 1 measure in 20 would look clear by luck alone. Rely on patterns across related measures, not on one bold number.",
            "- A sacrifice here is material that stays down for at least four own moves. Shorter combinations are missed, and pawns lost "
            "without choice are included. Sound means under 0.05 expected-score loss, risky 0.05 to 0.20, losing 0.20 or more.",
            "- Errors are judged by Stockfish at 100,000 nodes, which can itself misjudge some long-term sacrifices.",
            "- Many games carry no time control, so some rapid games may remain among the serious ones, mostly Carlsen's.", ""]
    (R / "phase1.md").write_text("\n".join(out), "utf-8")
    print("wrote reports/phase1.md")


if __name__ == "__main__":
    main()
