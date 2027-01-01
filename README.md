# Player-style chess engine

A UCI engine that should play like Tal, Nezhmetdinov, Fischer, Kasparov or Carlsen.
Authenticity comes before strength. All five players are finished.

## How close they come

| | Tal | Nezhmetdinov | Fischer | Kasparov | Carlsen |
|---|---|---|---|---|---|
| Era | 1957-62 | all years | 1966-72 | 1984-2000 | from 2013 |
| **First choice is his real move** | **64.2%** | **62.0%** | **66.1%** | **65.8%** | **65.2%** |
| The same for the untuned base model | 55.0% | 53.1% | 56.0% | 55.7% | 56.5% |
| Style measures clearly different from the real player, of 42 | 5 | 9 | 4 | 5 | 11 |
| Good sacrifices per 1000 moves, real / engine | 15.7 / 13.3 | 16.4 / 13.9 | 18.1 / 16.7 | 17.6 / 15.8 | 19.6 / 14.1 |
| Losing sacrifices per 1000 moves, real / engine | 1.5 / 2.0 | 2.6 / 3.1 | 0.6 / 0.8 | 1.4 / 1.1 | 0.7 / 0.6 |
| Mistakes per 100 moves, real / engine | 8.7 / 7.3 | 9.2 / 9.9 | 6.0 / 5.5 | 6.1 / 5.9 | 3.6 / 4.2 |
| Draws, real / engine | 37% / 39% | 27% / 33% | 29% / 35% | 48% / 49% | 54% / 46% |

- **Real moves** were predicted in games that nothing was trained or tuned on, without the first 10 moves and forced moves: 2,400 positions per player, 1,398 for Nezhmetdinov.
  The base model is Maia-3. It was measured on the same untouched games, but for the first four on a larger choice of positions, so compare the two rows only roughly.
- **Full games:** 150 per player (240 for Nezhmetdinov) against a nameless master. Rare things such as losing sacrifices rest on a handful of cases.
- **No Elo rating is claimed.** Strength was never measured against rated opponents.
- **Known faults:** Tal gives up whole pieces too rarely. Carlsen plays too few good sacrifices and keeps the queens on too long. Fischer gives too many checks and castles on the opposite side too often.

Everything measured, good and bad, is in `reports/`: `phase3.md` (Tal), `phase4.md` (Fischer, Kasparov, Carlsen), `phase5.md` (Nezhmetdinov) and `phase6.md` (the current state of the first four).

## What is not in this repository

The trained players (about 1 GB), Stockfish, the game collection and the finished zip are too large or not ours to pass on. **A fresh copy of this repository therefore cannot play by itself.**
The code is under AGPL-3.0 (`LICENSE`). The real games in the quiz are from Lumbra's Gigabase by Michael Jansen (CC BY-NC 4.0, not for commercial use) and PGN Mentor. All sources are in `docs/SOURCES.md`.

## Play against it

**In your browser:** double-click `Play the Champions.bat`. It opens the board at `http://127.0.0.1:8765/`, which only this computer can reach.
Choose one of the five players, or **Guess the Player**: a quiz for fun, with hints, style cards and a hidden opponent. Every answer is saved, so you can stop at any time.
Keep the black window open while you play, and close it when you are done. Your opponent resigns and offers draws on his own.
Whether he accepts your draw offers follows a simple rule, because game records do not show declined offers.

**On another Windows computer:** unpack `release/Play the Champions.zip` into a folder with a short path, such as `C:\Games`, and double-click the same file. The first start sets everything up inside that folder.
`.venv\Scripts\python packaging\build.py --uv path\to\uv.exe` makes the zip again.

**In a chess program** such as Cute Chess, Arena or Banksia: add this file as a UCI engine, then set **Personality** to the player you want.

`.venv\Scripts\styleengine.exe` in this folder

In Cute Chess also set **Scale Timeouts** to 4: it gives up on an engine that needs more than 15 seconds to load, which can
happen the first time after a restart.

Loading takes about 4 to 7 seconds. With enough time on the clock a move takes, on an NVIDIA GPU, 1 second for Nezhmetdinov
and 4 to 5 seconds for the other four. On the processor alone it is about 6 and 25 seconds.
On short clocks they calculate less: first the deep looks go, then the moves beyond the six likeliest.

| Option | Meaning |
|---|---|
| Personality | `Tal`, `Nezhmetdinov`, `Fischer`, `Kasparov`, `Carlsen`, or `Base` (the general human-move model) |
| Era | Prime (Tal 1957-62, Fischer 1966-72, Kasparov 1984-2000, Carlsen from 2013) or Career. No difference for Nezhmetdinov: all his years count alike |
| Temperature | `own` uses the fitted value (Tal and Nezhmetdinov 0.7, Kasparov 0.4, Fischer 0.3, Carlsen 0.2); 0 always plays the likeliest move; 1 is the most varied |
| SearchNodes | How far he calculates, in positions looked at per move. `own` is the setting tested for that player (Nezhmetdinov 576, the others 2,112); 0 is pure instinct |
| OwnBook | Use his real opening repertoire |
| BlunderGuard | Let Stockfish veto a very unlikely move that throws the game away. It never chooses a move |
| GameEnd | Report when he would resign or offer a draw, as an `info string` |
| Seed | 0 plays differently every time; any other number makes games repeatable |
| MultiPV | How many candidate moves to show, with their probability |
| Device | auto, cuda or cpu |

The score shown is the model's guess at the result of a human game, not a calculated evaluation.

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
