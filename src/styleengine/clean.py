"""Raw records -> deduplicated, tagged, split games."""
from __future__ import annotations

import json
import random
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

from .dedup import Rec, Union, cluster, families, far_apart, parse_day, years_ok
from .extract import HEAD, cfg, control_of, year_of
from . import overlap
from .names import ROOT, is_computer, match, opponent_key, players
from .tags import event_kind, is_online, time_class

FAST = {"blitz", "rapid", "bullet"}
OK_RESULTS = {"1-0", "0-1", "1/2-1/2"}


def _side(name: str, db: str, year) -> tuple[str | None, str | None]:
    """(target, status), where impossible years turn a match into a namesake."""
    m = match(name or "", "pgnmentor" if db == "pgnmentor" else "gigabase")
    if not m:
        return None, None
    p = players()[m[0]]
    if year is not None and not (p["first_year"] <= year <= p["last_year"]):
        return m[0], "out_of_career"
    return m


def _mode(vals):
    vals = [v for v in vals if v is not None and v == v and v != ""]
    return Counter(vals).most_common(1)[0][0] if vals else None


def _best_date(dates):
    full = [d for d in dates if parse_day(d)]
    part = [d for d in dates if d and d[:4].isdigit() and d[:4] != "0000"]
    return _mode(full) or _mode(part)


def annotate(df: pd.DataFrame) -> pd.DataFrame:
    for h in HEAD:              # missing headers become "", never NaN
        df[h] = df[h].astype(object).where(df[h].notna(), "")
    df["year"] = df.Date.map(year_of).astype("Int64")
    yrs = [None if pd.isna(y) else int(y) for y in df.year]
    for s in ("White", "Black"):
        r = [_side(n, db, y) for n, db, y in zip(df[s], df.db, yrs)]
        df[f"{s[0].lower()}_target"], df[f"{s[0].lower()}_status"] = [a for a, _ in r], [b for _, b in r]
        df[f"{s[0].lower()}_key"] = [t if st in ("accept", "ambiguous") else opponent_key(n) for n, (t, st) in zip(df[s].fillna(""), r)]
        df[f"{s[0].lower()}_control"] = [control_of(n or "", y, C) for n, y in zip(df[s], yrs)]
    df["time_class"] = [time_class(e or "", s or "", t) for e, s, t in zip(df.Event, df.Site, df.TimeControl)]
    df["event_kind"] = [event_kind(e or "", s or "") for e, s in zip(df.Event, df.Site)]
    df["online"] = [is_online(e or "", s or "", y) for e, s, y in zip(df.Event, df.Site, yrs)]
    return df


C = cfg()


def _elo(vals) -> float:
    v = []
    for x in vals:
        try:
            v.append(float(x))
        except (TypeError, ValueError):
            pass
    v = sorted(x for x in v if x > 0)
    return float(np.median(v)) if v else np.nan


def merge(g: list[dict]) -> dict:
    """Collapse one cluster of records into one game."""
    good = [r for r in g if not r["parse_error"]] or g
    votes = Counter(r["moves"] for r in good)
    top = max(votes.values())
    moves = max((m for m, v in votes.items() if v == top), key=len)
    col = lambda k: [r[k] for r in g]
    out = dict(moves=moves, plies=len(moves.split()), n_records=len(g), sources="|".join(sorted({x or "?" for x in col("Source")})),
               parse_error=all(col("parse_error")), date=_best_date(col("Date")), move_variants=len(votes))
    out["year"] = year_of(out["date"])
    for s, S in (("w", "White"), ("b", "Black")):
        by = lambda st: [r[f"{s}_target"] for r in g if r[f"{s}_status"] == st]
        t = by("accept")
        out[f"{s}_target"] = _mode(t)
        out[f"{s}_unconfirmed"] = None if t else _mode(by("ambiguous"))
        out[f"{s}_out_of_career"] = bool(by("out_of_career")) and not t
        out[f"{s}_control"] = _mode(col(f"{s}_control"))
        out[S.lower()] = max(col(S), key=len)
        out[f"{S.lower()}_elo"] = _elo(col(f"{S}Elo"))
        out[f"{S.lower()}_title"] = _mode(col(f"{S}Title"))
    out["result"] = _mode([r for r in col("Result") if r in OK_RESULTS]) or "*"
    out["event"], out["site"] = _mode(col("Event")), _mode(col("Site"))
    out["round"], out["eco"] = _mode([r for r in col("Round") if r != "?"]), _mode(col("ECO"))
    out["time_class"] = _mode([t for t in col("time_class") if t != "unknown"]) or "unknown"
    out["event_kind"] = _mode([k for k in col("event_kind") if k != "normal"]) or "normal"
    out["online"] = any(col("online"))
    out["versus_computer"] = any(is_computer(n) for r in g for n in (r["White"], r["Black"]))
    return out


def _trust(r: dict) -> float:
    """Sources with full event data are far more reliable about who played."""
    w = 2.0 if r["Source"].startswith(("PGNMentor", "Legacy")) else 1.0
    vague = r["Event"] in ("", "Unknown", "?") and not parse_day(r["Date"])
    return w * (0.4 if vague else 1.0)


def agree_on_players(g: list[dict]) -> tuple[list[dict], bool]:
    """Keep only the records that support the most trusted (white, black) pair."""
    ident = lambda r: (r["w_key"], r["b_key"])
    # Spelling variants of the opponent are not a conflict; a target on only some records is.
    sides = [{r[f"{s}_target"] if r[f"{s}_status"] in ("accept", "ambiguous") else None for r in g} for s in "wb"]
    if all(len(x) == 1 for x in sides):
        return g, False
    votes = Counter()
    for r in g:
        votes[ident(r)] += _trust(r)
    win = max(votes, key=lambda k: (votes[k], k))
    return [r for r in g if ident(r) == win], True


def fix_orientation(df: pd.DataFrame) -> int:
    """The same moves with a target on both sides in different records: trust the majority."""
    acc_w, acc_b = defaultdict(list), defaultdict(list)
    for i, k, n, wt, ws, bt, bs in zip(df.index, df.cluster, df.plies, df.w_target, df.w_status, df.b_target, df.b_status):
        if n >= 40:
            if ws == "accept":
                acc_w[(k, wt)].append(i)
            if bs == "accept":
                acc_b[(k, bt)].append(i)
    both = acc_w.keys() & acc_b.keys()
    for key in both:
        w, b = acc_w[key], acc_b[key]
        df.loc[b if len(w) >= len(b) else w, "drop_orientation"] = True
    return len(both)


def join_by_position(df: pd.DataFrame, recs: list[Rec]) -> int:
    """Merge clusters that reach the same positions under other names or move orders."""
    rep = {}
    for i, (k, n) in enumerate(zip(df.cluster, df.plies)):
        if df.w_status.iat[i] == "accept" or df.b_status.iat[i] == "accept":
            if k not in rep or n > df.plies.iat[rep[k]]:
                rep[k] = i
    items = [(i, s) for i in rep.values() for s in "wb" if df[f"{s}_status"].iat[i] == "accept"]
    pairs = overlap.shared([(df.moves.iat[i], s == "w", df[f"{s}_target"].iat[i]) for i, s in items])
    u, joined = Union(len(df)), 0
    for x, y, n, share in pairs:
        (i, s), (j, _) = items[x], items[y]
        a, b = recs[i], recs[j]
        oa, ob = (a.black, b.black) if s == "w" else (a.white, b.white)
        fast = a.fast and b.fast and share < 0.9        # blitz matches repeat lines within a day
        if not fast and overlap.same_game(n, share, overlap.similar_names(oa, ob), years_ok(a, b), far_apart(a, b), not (a.day and b.day)):
            u.join(int(df.cluster.iat[i]), int(df.cluster.iat[j]))
            joined += 1
    df["cluster"] = [u.find(int(k)) for k in df.cluster]
    return joined


def assign_split(games: pd.DataFrame) -> pd.Series:
    """80/10/10 by game, stratified by the scarcest target player and era."""
    k = lambda n, t: t if isinstance(t, str) else opponent_key(n)
    fam = families([Rec(k(w, tw), k(b, tb), tuple(m.split()), "") for w, b, tw, tb, m in
                    zip(games.white, games.black, games.w_target, games.b_target, games.moves)])
    # Also tie together any games sharing many late positions, whoever the opponent was.
    u = Union(len(games))
    for i, f in enumerate(fam):
        u.join(i, f)
    items = [(i, c == "w_target", t) for c in ("w_target", "b_target") for i, t in enumerate(games[c]) if isinstance(t, str)]
    for x, y, n, _ in overlap.shared([(games.moves.iat[i], w, t) for i, w, t in items]):
        if n >= overlap.FAMILY:
            u.join(items[x][0], items[y][0])
    lead = [games.game_id.iloc[u.find(i)] for i in range(len(games))]      # each family follows its first game
    print("largest split families:", [n for _, n in Counter(lead).most_common(5)], flush=True)
    size = Counter([p for c in ("w_target", "b_target") for p in games[c].dropna()])
    P = players()
    strata = defaultdict(list)
    for gid, w, b, y, on in zip(games.game_id, games.w_target, games.b_target, games.year, games.online):
        ps = [p for p in (w, b) if isinstance(p, str)]
        if ps:
            p = min(ps, key=lambda q: (size[q], q))
            lo, hi = P[p]["era"]
            strata[(p, bool(y == y and y is not None and lo <= y <= hi), bool(on))].append(gid)
        else:
            strata[("control", False, bool(on))].append(gid)
    out = {}
    for k in sorted(strata, key=str):
        ids = sorted(strata[k])
        random.Random(f"{C['seed']}-{k}").shuffle(ids)
        n = len(ids)
        nv, nt = round(n * C["split"]["val"]), round(n * C["split"]["test"])
        out |= {g: "test" for g in ids[:nt]} | {g: "val" for g in ids[nt:nt + nv]} | {g: "train" for g in ids[nt + nv:]}
    return pd.Series([out[x] for x in lead], index=games.index)


def infer_fast_days(games: pd.DataFrame) -> int:
    """Three or more serious games by one target on one day cannot be classical chess."""
    cnt = Counter()
    ok = (games.time_class == "unknown") | games.time_class.isin(FAST)
    ok &= (games.event_kind == "normal") & (games.year.fillna(0) >= 1987)
    full = [bool(parse_day(d)) for d in games.date]
    rows = [(i, p, d) for i, d, w, b, o, fl in zip(games.index, games.date, games.w_target, games.b_target, ok, full) if o and fl
            for p in (w, b) if isinstance(p, str)]
    for _, p, d in rows:
        cnt[(p, d)] += 1
    hit = {i for i, p, d in rows if cnt[(p, d)] >= 3 and games.time_class[i] == "unknown" and d[5:] != "01.01"}
    games.loc[list(hit), "time_class"] = "rapid"
    return len(hit)


def weight(r, p) -> float:
    W, (lo, hi) = C["weights"], players()[p]["era"]
    if r.online:
        return W["online"]
    x = W["era"] if r.year == r.year and r.year is not None and lo <= r.year <= hi else W["outside_era"]
    x *= W["time_class"][r.time_class] * W["event_kind"][r.event_kind]
    return round(x * (W["versus_computer"] if r.versus_computer else 1), 4)


def run():
    import hashlib
    import time
    t0 = time.time()

    def tick(what):
        print(f"[{time.time() - t0:5.1f}s] {what}", flush=True)
    df = annotate(pd.read_parquet(ROOT / "data/interim/raw_games.parquet"))
    log = {"raw_records": len(df)}
    tick("annotated")
    seen = df.w_status.isin(["accept", "ambiguous"]) | df.b_status.isin(["accept", "ambiguous"])
    log["raw_records_accepted_name"] = {p: int((((df.w_target == p) & (df.w_status == "accept")) | ((df.b_target == p) & (df.b_status == "accept"))).sum()) for p in players()}
    log["raw_records_target"] = int(seen.sum())
    log["nonstandard_start"] = int(df.nonstandard.sum())
    log["parse_errors"] = int(df.parse_error.sum())
    df = df[~df.nonstandard & (df.plies > 0)].reset_index(drop=True)
    recs = [Rec(w, b, tuple(m.split()), f, None if pd.isna(y) else int(y), parse_day(d), r, res, t in FAST)
            for w, b, m, f, y, d, r, res, t in zip(df.w_key, df.b_key, df.moves, df.final, df.year, df.Date, df.Round, df.Result, df.time_class)]
    df["cluster"] = cluster(recs)
    tick("clustered")
    log["merged_by_shared_positions"] = join_by_position(df, recs)
    tick("clustered by position")
    df["drop_orientation"] = False
    log["colour_conflicts"] = fix_orientation(df)
    df[df.drop_orientation][["White", "Black", "Date", "Event", "Source", "cluster"]].to_csv(ROOT / "reports/colour_conflicts.csv", index=False)
    kept = df[~df.drop_orientation]
    groups = defaultdict(list)
    for r in kept.to_dict("records"):
        groups[r["cluster"]].append(r)
    disputed = []
    for k in groups:
        g, clash = agree_on_players(groups[k])
        if clash:
            disputed += [{c: r[c] for c in ("cluster", "White", "Black", "Date", "Event", "Source")} | {"kept": r in g} for r in groups[k]]
            groups[k] = g
    pd.DataFrame(disputed).to_csv(ROOT / "reports/disputed_players.csv", index=False)
    log["disputed_player_games"] = len({d["cluster"] for d in disputed})
    games = pd.DataFrame([{"cluster": k, **merge(groups[k])} for k in sorted(groups)])
    tick("merged")
    # The moves alone identify a game, so engine results survive any metadata fix.
    seen_ids, ids = Counter(), []
    for m in games.moves:
        h = hashlib.sha1(m.encode()).hexdigest()[:16]
        seen_ids[h] += 1
        ids.append(h if seen_ids[h] == 1 else f"{h}-{seen_ids[h]}")
    games["game_id"] = ids
    assert games.game_id.is_unique

    has_t = games.w_target.notna() | games.b_target.notna()
    unconf = ~has_t & (games.w_unconfirmed.notna() | games.b_unconfirmed.notna())
    ooc = ~has_t & (games.w_out_of_career | games.b_out_of_career)
    games.loc[unconf | ooc].to_csv(ROOT / "reports/excluded_names.csv", index=False,
                                   columns=["white", "black", "date", "event", "site", "white_elo", "black_elo", "plies", "result", "w_unconfirmed", "b_unconfirmed", "w_out_of_career", "b_out_of_career"])
    log["excluded_unconfirmed_name"] = dict(Counter(games[unconf].w_unconfirmed.fillna(games[unconf].b_unconfirmed)))
    log["excluded_out_of_career"] = int(ooc.sum())
    ctl = games.w_control.notna() | games.b_control.notna()
    games = games[has_t | ctl]
    short = games.plies < C["min_plies"]
    log["excluded_short"] = int(short.sum())
    games = games[~short].reset_index(drop=True)
    log["fast_inferred_from_games_per_day"] = infer_fast_days(games)
    games["split"] = assign_split(games)
    tick("split")
    games.to_parquet(ROOT / "data/processed/games.parquet")

    rows = []
    for r in games.itertuples():
        for side, t, o in (("white", r.w_target, r.b_target), ("black", r.b_target, r.w_target)):
            if isinstance(t, str):
                rows.append(dict(player=t, game_id=r.game_id, colour=side, split=r.split, weight=weight(r, t),
                                 in_era=r.year == r.year and r.year is not None and players()[t]["era"][0] <= r.year <= players()[t]["era"][1],
                                 moves=(r.plies + (side == "white")) // 2, opponent=r.black if side == "white" else r.white,
                                 opponent_target=o, own_elo=getattr(r, f"{side}_elo"),
                                 opp_elo=r.black_elo if side == "white" else r.white_elo))
    pg = pd.DataFrame(rows)
    pg.to_parquet(ROOT / "data/processed/player_games.parquet")
    log["games_target"], log["games_control_only"] = int(pg.game_id.nunique()), int((games.w_target.isna() & games.b_target.isna()).sum())
    df[["db", "offset", "White", "Black", "Date", "Event", "Source", "plies", "cluster", "drop_orientation"]].to_parquet(ROOT / "data/interim/record_clusters.parquet")
    (ROOT / "reports/clean_log.json").write_text(json.dumps(log, indent=1), "utf-8")
    print(json.dumps(log, indent=1))
    m = pg.merge(games[["game_id", "time_class", "event_kind", "online", "year"]], on="game_id")
    print(m.groupby(["player", "online"]).agg(games=("game_id", "size"), positions=("moves", "sum"), era_games=("in_era", "sum")))
    print(m.groupby(["player", "split"]).size().unstack())
    print(m.groupby(["player", "time_class"]).size().unstack(fill_value=0)); print(m.groupby(["player", "event_kind"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    run()
