# Building the players again

Only needed to repeat the whole project. It takes several nights on an NVIDIA graphics card.

## Rebuild a player (Phases 3 and 4)

```powershell
.venv\Scripts\python -m styleengine.tune_masters                 # foundation; then again with --second, and average the two
.venv\Scripts\python -m styleengine.train_player tal policy      # his style vector and adapters
.venv\Scripts\python -m styleengine.train_player tal value       # value model
.venv\Scripts\python -m styleengine.fit_behaviour tal            # resigning and draws
.venv\Scripts\python -m styleengine.assemble tal pack --depth 2 --strength 1
.venv\Scripts\python -m styleengine.assemble tal judge
.venv\Scripts\python -m styleengine.fit_calculation tal look     # parts 0, 1 and 2; then fit, then settle
.venv\Scripts\python -m styleengine.gate tal games               # then stockfish, verdict, match, match-report
```

For `fischer`, `kasparov` and `carlsen` the foundation is already there, and three steps differ (Fischer's numbers shown):

```powershell
.venv\Scripts\python -m styleengine.train_player fischer policy --short    # only what Tal's results left open
.venv\Scripts\python -m styleengine.fit_calculation fischer look --looks 64 --focus 3 512 --learned 0.5   # parts 0, 1 and 2
.venv\Scripts\python -m styleengine.fit_calculation fischer settle --looks 64 --focus 3 512 --learned 0.5
.venv\Scripts\python -m styleengine.assemble fischer guard --temperature 0.6
```

`--focus` is 3 128 for Kasparov (temperature 0.3) and 2 512 for Carlsen (0.2).

## Rebuild Nezhmetdinov (Phase 5)

He has only 468 games, so every choice is made on five groups of games in turn, each judged by a version that never saw them (`@0` to `@4`).

```powershell
.venv\Scripts\python -m styleengine.few nezhmetdinov near
.venv\Scripts\python -m styleengine.few nezhmetdinov policy --fold 0     # folds 0 to 4, then choose
.venv\Scripts\python -m styleengine.few nezhmetdinov head --fold 0       # folds 0 to 4, then choose-head
.venv\Scripts\python -m styleengine.fit_behaviour nezhmetdinov
.venv\Scripts\python -m styleengine.few nezhmetdinov pack --fold 0       # folds 0 to 4, then all
.venv\Scripts\python -m styleengine.assemble nezhmetdinov@0 judge        # folds 0 to 4
.venv\Scripts\python -m styleengine.fit_calculation nezhmetdinov@0 look --looks 64 --focus 3 128 --learned 0.5 --calculated 12   # folds 0 to 4, parts 0 to 2
.venv\Scripts\python -m styleengine.few nezhmetdinov join
.venv\Scripts\python -m styleengine.fit_calculation nezhmetdinov@cv settle --looks 64 --focus 3 128 --learned 0.5 --calculated 12
.venv\Scripts\python -m styleengine.assemble nezhmetdinov@cv guard --temperature 0.7
.venv\Scripts\python -m styleengine.few nezhmetdinov finish
.venv\Scripts\python -m styleengine.distinct nezhmetdinov tal games      # is he more than a second Tal?
```

## Check Phase 2

```powershell
.venv\Scripts\python -m styleengine.arena --games 200     # reliability games, reports/gate2_games.jsonl
.venv\Scripts\python -m styleengine.baseline              # move match of the base model
```

The Maia-3 weights go in `models/maia3-23m/maia3-23m.pt` (source and checksum in `docs/SOURCES.md`).

## Rebuild Phase 1

Put `LumbrasGigabase_OTB_Complete.pgn` in `data/raw/gigabase/extracted/` and the PGN Mentor
files in `data/raw/pgnmentor/<Player>/`. Then, from this folder in PowerShell:

```powershell
.venv\Scripts\python -m styleengine.index_pgn data/raw/gigabase/extracted/LumbrasGigabase_OTB_Complete.pgn data/interim/gigabase_index
.venv\Scripts\python -m styleengine.extract     # target and control games
.venv\Scripts\python -m styleengine.clean       # names, duplicates, tags, split
.venv\Scripts\python -m styleengine.leakage     # overlap between train and test positions
.venv\Scripts\python -m styleengine.evaluate    # Stockfish, resumable, pauses on battery
.venv\Scripts\python -m styleengine.profile     # style measurements
.venv\Scripts\python -m styleengine.report      # reports/phase1.md
.venv\Scripts\python -m pytest -n 4
```

Settings are in `configs/`; sources and licences in `docs/SOURCES.md`.

## The corrections of Phase 6

For Tal, Fischer, Kasparov and Carlsen, after the steps above. The judgement is taught once, by Stockfish, and shared by all four; the trained parts of the players stay as they are.

```powershell
.venv\Scripts\python -m styleengine.judgement data                         # then odd, then train
.venv\Scripts\python -m styleengine.fit_behaviour fischer
.venv\Scripts\python -m styleengine.assemble fischer refine --temperature 0.3 --calculation 24
```

Temperature and calculation: Tal 0.7 and 12, Kasparov 0.4 and 16, Carlsen 0.2 and 24.
