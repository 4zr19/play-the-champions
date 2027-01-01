# Phase 1 report: data and style profiles

## Usable games and positions

Positions are the player's own moves only. Online games are kept in the dataset but marked and not counted here.

| Player | Games | Positions | Era | Games in era | Serious games in era | Train / val / test |
|---|---|---|---|---|---|---|
| Mikhail Tal | 3,119 | 109,159 | 1957-1962 | 449 | 417 | 2,497 / 311 / 311 |
| Rashid Nezhmetdinov | 468 | 18,720 | 1928-1974 | 468 | 467 | 373 / 48 / 47 |
| Robert James Fischer | 1,084 | 42,549 | 1966-1972 | 315 | 237 | 867 / 108 / 109 |
| Garry Kasparov | 2,740 | 103,014 | 1984-2000 | 1,761 | 980 | 2,189 / 276 / 275 |
| Magnus Carlsen | 3,592 | 163,526 | 2013-2026 | 1,957 | 687 | 2,869 / 363 / 360 |

Held separately, online play: Magnus Carlsen 4,470, Garry Kasparov 28.

## Deduplication

| Player | Records found | Distinct games | Copies removed |
|---|---|---|---|
| Mikhail Tal | 6,692 | 3,119 | 53% |
| Rashid Nezhmetdinov | 621 | 468 | 25% |
| Robert James Fischer | 2,308 | 1,084 | 53% |
| Garry Kasparov | 5,429 | 2,768 | 49% |
| Magnus Carlsen | 13,558 | 8,062 | 41% |

- Games whose sources disagreed about who played, settled by a weighted vote: 33 (`disputed_players.csv`)
- Records with colours swapped: 6 games (`colour_conflicts.csv`)
- Left out because the name could be a namesake: 229 games; outside the player's career: 310 (`excluded_names.csv`)
- Records with illegal moves: 0; shorter than 10 plies: 11

## Leakage

No game, near-duplicate or repeated game appears in two splits (checked in `tests/test_dataset.py`). Positions after move 10 that also occur in training, which Phase 3 will score separately:

| Player | Test positions | Seen in training |
|---|---|---|
| Mikhail Tal | 7,675 | 2.84% |
| Rashid Nezhmetdinov | 1,401 | 0.86% |
| Robert James Fischer | 3,067 | 1.96% |
| Garry Kasparov | 7,352 | 2.71% |
| Magnus Carlsen | 12,547 | 1.08% |

## Style profiles

Serious games in the chosen era, against the listed same-era masters. **Bold** means the 95% interval of the difference excludes zero. Rank 1 is the highest value among the player and the individual masters.

### Mikhail Tal

415 games against 2,560 control games by 16 masters.
Stockfish-based rows use 415 and 1,277 games.

| Measure | Player | 95% interval | Masters | Rank |
|---|---|---|---|---|
| Score | 66.87% | 63.61 to 70.36 | 64.77% | 5 of 17 |
| Draws | **37.35%** | 32.77 to 41.93 | 42.58% | 14 of 17 |
| Draws under 25 moves | 11.57% | 8.43 to 14.70 | 13.05% | 11 of 17 |
| Game length (moves) | 39.06 | 37.63 to 40.61 | 39.43 | 10 of 17 |
| Games over 60 moves | 10.12% | 7.47 to 13.01 | 11.09% | 11 of 17 |
| Games reaching an endgame | 68.92% | 64.58 to 73.49 | 65.70% | 7 of 17 |
| Own moves played in endgames | 29.70% | 27.35 to 32.10 | 28.23% | 7 of 17 |
| Queens off by move 25 | 29.28% | 24.27 to 34.11 | 26.28% | 5 of 17 |
| Captures per 100 moves | **24.03** | 23.27 to 24.84 | 23.21 | 4 of 17 |
| Checks per 100 moves | **7.86** | 7.02 to 8.70 | 6.43 | 2 of 17 |
| Pawn-storm moves per 100 | 2.53 | 2.09 to 2.99 | 2.56 | 9 of 17 |
| Pieces aimed at enemy king | **0.54** | 0.50 to 0.58 | 0.47 | 1 of 17 |
| Piece activity (squares) | **30.04** | 29.61 to 30.47 | 29.25 | 2 of 17 |
| Activity edge over opponent | 0.05 | -0.52 to 0.65 | -0.49 | 4 of 17 |
| Opposite-side castling | 10.36% | 7.47 to 13.49 | 9.34% | 9 of 17 |
| Isolated pawns at move 20 | 0.61 | 0.53 to 0.71 | 0.54 | 3 of 17 |
| Doubled pawns at move 20 | 0.14 | 0.10 to 0.18 | 0.16 | 10 of 17 |
| Games with material given up | **64.82%** | 60.24 to 68.92 | 53.48% | 2 of 17 |
| – a pawn | **54.46%** | 49.16 to 59.04 | 45.98% | 3 of 17 |
| – an exchange | **12.53%** | 9.40 to 15.90 | 8.36% | 2 of 17 |
| – a piece or more | 9.16% | 6.51 to 12.05 | 6.99% | 4 of 17 |
| Material given up per 1000 moves | **24.94** | 22.86 to 26.85 | 19.97 | 2 of 17 |
| Given material later regained | 33.83% | 29.24 to 38.87 | 34.87% | 9 of 17 |
| Expected-score loss per 100 moves | 2.80 | 2.54 to 3.13 | 2.68 | 4 of 17 |
| – middlegame | 3.48 | 3.15 to 3.86 | 3.26 | 3 of 17 |
| – endgame | 1.77 | 1.45 to 2.18 | 1.73 | 8 of 17 |
| – sharp positions | 4.94 | 4.35 to 5.55 | 5.10 | 10 of 17 |
| – calm positions | 2.17 | 1.96 to 2.45 | 2.10 | 7 of 17 |
| – when winning | 3.73 | 3.11 to 4.40 | 3.69 | 9 of 17 |
| – when equal | 2.37 | 2.10 to 2.67 | 2.22 | 6 of 17 |
| – when worse | 1.64 | 1.39 to 1.92 | 1.61 | 8 of 17 |
| Stockfish first choice | **58.23%** | 57.08 to 59.35 | 55.31% | 1 of 17 |
| Mistakes per 100 moves (>=0.10) | 8.65 | 7.99 to 9.42 | 7.95 | 4 of 17 |
| Blunders per 100 moves (>=0.20) | 4.95 | 4.46 to 5.54 | 4.65 | 6 of 17 |
| Sharp positions faced | **22.79%** | 21.71 to 24.01 | 19.34% | 2 of 17 |
| Winning positions converted | 78.04% | 73.12 to 83.33 | 73.34% | 5 of 17 |
| Bad positions saved | 57.75% | 50.34 to 66.21 | 52.31% | 5 of 17 |
| Sound sacrifices per 1000 moves | **15.70** | 14.07 to 17.59 | 12.59 | 1 of 17 |
| Risky sacrifices per 1000 moves | **2.83** | 2.10 to 3.61 | 1.39 | 1 of 17 |
| Losing sacrifices per 1000 moves | 1.54 | 0.95 to 2.11 | 1.57 | 10 of 17 |
| Sound exchange/piece sacs per 1000 moves | **3.76** | 2.84 to 4.75 | 2.18 | 2 of 17 |
| Sound sacs never regained per 1000 moves | **9.91** | 8.56 to 11.48 | 8.02 | 3 of 17 |

Openings: White e2e4 70%, d2d4 21%, c2c4 6%, g1f3 3%. Against 1.e4: c7c5 77%, e7e5 14%, e7e6 6%, d7d6 2%. Against 1.d4: g8f6 89%, c7c5 4%, e7e6 4%, d7d5 1%.

### Rashid Nezhmetdinov

465 games against 2,560 control games by 16 masters.
Stockfish-based rows use 465 and 1,277 games.

| Measure | Player | 95% interval | Masters | Rank |
|---|---|---|---|---|
| Score | 61.29% | 57.42 to 64.84 | 64.77% | 14 of 17 |
| Draws | **26.67%** | 22.37 to 30.75 | 42.58% | 16 of 17 |
| Draws under 25 moves | **7.10%** | 4.73 to 9.46 | 13.05% | 16 of 17 |
| Game length (moves) | 40.07 | 38.72 to 41.40 | 39.43 | 8 of 17 |
| Games over 60 moves | 9.25% | 6.67 to 11.83 | 11.09% | 13 of 17 |
| Games reaching an endgame | 67.31% | 62.80 to 71.40 | 65.70% | 9 of 17 |
| Own moves played in endgames | **25.71%** | 23.31 to 28.04 | 28.23% | 14 of 17 |
| Queens off by move 25 | 24.32% | 20.34 to 28.57 | 26.28% | 10 of 17 |
| Captures per 100 moves | 23.39 | 22.77 to 24.10 | 23.21 | 8 of 17 |
| Checks per 100 moves | **7.55** | 6.90 to 8.24 | 6.43 | 2 of 17 |
| Pawn-storm moves per 100 | **3.62** | 3.16 to 4.12 | 2.56 | 1 of 17 |
| Pieces aimed at enemy king | **0.57** | 0.53 to 0.61 | 0.47 | 1 of 17 |
| Piece activity (squares) | **29.68** | 29.29 to 30.11 | 29.25 | 3 of 17 |
| Activity edge over opponent | **0.51** | -0.09 to 1.10 | -0.49 | 2 of 17 |
| Opposite-side castling | 10.54% | 7.74 to 13.55 | 9.34% | 9 of 17 |
| Isolated pawns at move 20 | 0.57 | 0.49 to 0.65 | 0.54 | 4 of 17 |
| Doubled pawns at move 20 | 0.17 | 0.14 to 0.21 | 0.16 | 6 of 17 |
| Games with material given up | **70.54%** | 66.66 to 74.41 | 53.48% | 1 of 17 |
| – a pawn | **60.65%** | 55.91 to 65.16 | 45.98% | 1 of 17 |
| – an exchange | **12.90%** | 10.11 to 16.13 | 8.36% | 2 of 17 |
| – a piece or more | 9.68% | 7.31 to 12.26 | 6.99% | 4 of 17 |
| Material given up per 1000 moves | **27.27** | 25.15 to 29.25 | 19.97 | 1 of 17 |
| Given material later regained | 33.99% | 29.67 to 38.25 | 34.87% | 9 of 17 |
| Expected-score loss per 100 moves | **3.02** | 2.83 to 3.21 | 2.68 | 2 of 17 |
| – middlegame | **3.66** | 3.43 to 3.91 | 3.26 | 3 of 17 |
| – endgame | 1.78 | 1.53 to 2.05 | 1.73 | 8 of 17 |
| – sharp positions | **6.28** | 5.74 to 6.82 | 5.10 | 2 of 17 |
| – calm positions | 2.19 | 2.03 to 2.37 | 2.10 | 7 of 17 |
| – when winning | 3.69 | 3.27 to 4.19 | 3.69 | 9 of 17 |
| – when equal | **3.14** | 2.85 to 3.49 | 2.22 | 2 of 17 |
| – when worse | 1.49 | 1.28 to 1.72 | 1.61 | 10 of 17 |
| Stockfish first choice | 54.78% | 53.86 to 55.78 | 55.31% | 13 of 17 |
| Mistakes per 100 moves (>=0.10) | **9.17** | 8.62 to 9.86 | 7.95 | 2 of 17 |
| Blunders per 100 moves (>=0.20) | **5.61** | 5.17 to 6.10 | 4.65 | 2 of 17 |
| Sharp positions faced | 20.22% | 19.17 to 21.38 | 19.34% | 4 of 17 |
| Winning positions converted | 75.68% | 70.77 to 80.76 | 73.34% | 8 of 17 |
| Bad positions saved | **44.17%** | 37.04 to 51.00 | 52.31% | 13 of 17 |
| Sound sacrifices per 1000 moves | **16.45** | 14.74 to 18.29 | 12.59 | 1 of 17 |
| Risky sacrifices per 1000 moves | 1.66 | 1.12 to 2.27 | 1.39 | 6 of 17 |
| Losing sacrifices per 1000 moves | **2.57** | 1.87 to 3.30 | 1.57 | 1 of 17 |
| Sound exchange/piece sacs per 1000 moves | **3.11** | 2.36 to 3.98 | 2.18 | 2 of 17 |
| Sound sacs never regained per 1000 moves | **10.12** | 8.79 to 11.60 | 8.02 | 3 of 17 |

Openings: White e2e4 95%, d2d4 3%, g1f3 3%. Against 1.e4: e7e5 88%, c7c6 5%, c7c5 3%, e7e6 3%. Against 1.d4: g8f6 85%, d7d5 10%, d7d6 1%, e7e6 1%.

### Robert James Fischer

236 games against 2,400 control games by 15 masters.
Stockfish-based rows use 236 and 1,170 games.

| Measure | Player | 95% interval | Masters | Rank |
|---|---|---|---|---|
| Score | **80.08%** | 76.27 to 83.69 | 63.19% | 1 of 16 |
| Draws | **28.81%** | 23.31 to 34.75 | 49.62% | 15 of 16 |
| Draws under 25 moves | **0.42%** | 0.00 to 1.27 | 22.50% | 16 of 16 |
| Game length (moves) | **42.12** | 40.39 to 44.11 | 36.42 | 2 of 16 |
| Games over 60 moves | 11.86% | 8.05 to 16.10 | 7.96% | 2 of 16 |
| Games reaching an endgame | **77.97%** | 72.46 to 83.05 | 58.96% | 2 of 16 |
| Own moves played in endgames | **31.79%** | 28.61 to 34.88 | 25.88% | 2 of 16 |
| Queens off by move 25 | **36.57%** | 30.66 to 42.59 | 26.03% | 1 of 16 |
| Captures per 100 moves | 24.09 | 23.18 to 25.01 | 23.41 | 3 of 16 |
| Checks per 100 moves | **6.78** | 5.91 to 7.62 | 5.58 | 3 of 16 |
| Pawn-storm moves per 100 | 2.43 | 1.97 to 2.93 | 2.43 | 5 of 16 |
| Pieces aimed at enemy king | **0.48** | 0.42 to 0.53 | 0.41 | 1 of 16 |
| Piece activity (squares) | 28.87 | 28.32 to 29.44 | 29.36 | 13 of 16 |
| Activity edge over opponent | -0.59 | -1.37 to 0.23 | -0.15 | 12 of 16 |
| Opposite-side castling | 9.75% | 5.93 to 13.56 | 6.83% | 3 of 16 |
| Isolated pawns at move 20 | 0.61 | 0.50 to 0.74 | 0.52 | 2 of 16 |
| Doubled pawns at move 20 | **0.20** | 0.15 to 0.26 | 0.15 | 2 of 16 |
| Games with material given up | **63.14%** | 56.36 to 69.49 | 45.54% | 1 of 16 |
| – a pawn | **53.39%** | 47.02 to 59.75 | 38.75% | 1 of 16 |
| – an exchange | **14.83%** | 10.17 to 19.49 | 7.17% | 1 of 16 |
| – a piece or more | 5.51% | 2.54 to 8.47 | 5.12% | 7 of 16 |
| Material given up per 1000 moves | **21.57** | 19.31 to 23.98 | 17.37 | 2 of 16 |
| Given material later regained | 39.07% | 33.18 to 45.85 | 32.83% | 3 of 16 |
| Expected-score loss per 100 moves | **1.87** | 1.69 to 2.06 | 2.48 | 15 of 15 |
| – middlegame | **2.41** | 2.15 to 2.68 | 2.86 | 14 of 15 |
| – endgame | **1.12** | 0.86 to 1.39 | 1.75 | 15 of 15 |
| – sharp positions | **3.03** | 2.53 to 3.53 | 4.90 | 15 of 15 |
| – calm positions | **1.55** | 1.39 to 1.73 | 1.94 | 15 of 15 |
| – when winning | **2.24** | 1.87 to 2.62 | 3.23 | 14 of 15 |
| – when equal | **1.51** | 1.28 to 1.75 | 2.12 | 14 of 15 |
| – when worse | 1.58 | 1.08 to 2.15 | 1.90 | 12 of 15 |
| Stockfish first choice | **60.96%** | 59.65 to 62.29 | 54.86% | 1 of 15 |
| Mistakes per 100 moves (>=0.10) | **6.00** | 5.28 to 6.72 | 7.60 | 15 of 15 |
| Blunders per 100 moves (>=0.20) | **3.18** | 2.73 to 3.64 | 4.12 | 15 of 15 |
| Sharp positions faced | **21.79%** | 20.33 to 23.21 | 18.04% | 1 of 15 |
| Winning positions converted | **88.51%** | 83.63 to 93.11 | 75.00% | 2 of 15 |
| Bad positions saved | **73.47%** | 61.53 to 86.00 | 48.54% | 2 of 15 |
| Sound sacrifices per 1000 moves | **18.06** | 15.98 to 20.35 | 11.49 | 2 of 15 |
| Risky sacrifices per 1000 moves | 0.90 | 0.37 to 1.62 | 1.28 | 12 of 15 |
| Losing sacrifices per 1000 moves | 0.60 | 0.20 to 1.12 | 1.02 | 10 of 15 |
| Sound exchange/piece sacs per 1000 moves | **4.21** | 3.01 to 5.47 | 1.90 | 1 of 15 |
| Sound sacs never regained per 1000 moves | **10.83** | 8.99 to 12.82 | 7.20 | 2 of 15 |

Openings: White e2e4 91%, c2c4 4%, b2b3 3%, g2g3 1%. Against 1.e4: c7c5 85%, g8f6 13%, d7d6 2%. Against 1.d4: g8f6 98%, g7g6 2%.

### Garry Kasparov

962 games against 2,320 control games by 14 masters.
Stockfish-based rows use 962 and 1,604 games.

| Measure | Player | 95% interval | Masters | Rank |
|---|---|---|---|---|
| Score | **66.48%** | 64.66 to 68.56 | 55.84% | 1 of 15 |
| Draws | 48.34% | 45.22 to 51.35 | 50.30% | 8 of 15 |
| Draws under 25 moves | 13.10% | 11.12 to 15.28 | 14.70% | 10 of 15 |
| Game length (moves) | **37.86** | 36.91 to 38.86 | 39.69 | 11 of 15 |
| Games over 60 moves | **8.32%** | 6.65 to 10.08 | 11.55% | 11 of 15 |
| Games reaching an endgame | 65.49% | 62.58 to 68.40 | 65.60% | 7 of 15 |
| Own moves played in endgames | **25.96%** | 24.40 to 27.60 | 28.85% | 12 of 15 |
| Queens off by move 25 | 28.81% | 25.55 to 32.15 | 29.50% | 8 of 15 |
| Captures per 100 moves | **24.18** | 23.63 to 24.70 | 22.68 | 1 of 15 |
| Checks per 100 moves | **6.67** | 6.20 to 7.16 | 5.96 | 3 of 15 |
| Pawn-storm moves per 100 | **2.91** | 2.62 to 3.22 | 2.23 | 3 of 15 |
| Pieces aimed at enemy king | **0.52** | 0.49 to 0.54 | 0.46 | 3 of 15 |
| Piece activity (squares) | **30.01** | 29.74 to 30.32 | 29.21 | 2 of 15 |
| Activity edge over opponent | **0.29** | -0.12 to 0.69 | -0.76 | 2 of 15 |
| Opposite-side castling | 11.43% | 9.56 to 13.20 | 10.47% | 8 of 15 |
| Isolated pawns at move 20 | 0.58 | 0.53 to 0.64 | 0.59 | 8 of 15 |
| Doubled pawns at move 20 | **0.14** | 0.11 to 0.16 | 0.17 | 12 of 15 |
| Games with material given up | 59.67% | 56.65 to 62.79 | 58.15% | 6 of 15 |
| – a pawn | 51.77% | 48.65 to 54.89 | 50.99% | 7 of 15 |
| – an exchange | 7.69% | 6.03 to 9.56 | 9.44% | 10 of 15 |
| – a piece or more | 7.90% | 6.34 to 9.56 | 6.90% | 5 of 15 |
| Material given up per 1000 moves | 22.61 | 21.31 to 23.99 | 22.29 | 6 of 15 |
| Given material later regained | **37.94%** | 34.85 to 41.19 | 34.15% | 3 of 15 |
| Expected-score loss per 100 moves | **2.18** | 2.01 to 2.37 | 2.52 | 15 of 15 |
| – middlegame | **2.54** | 2.32 to 2.79 | 3.01 | 13 of 15 |
| – endgame | **1.50** | 1.31 to 1.69 | 1.76 | 12 of 15 |
| – sharp positions | **3.99** | 3.56 to 4.43 | 4.81 | 13 of 15 |
| – calm positions | **1.70** | 1.55 to 1.87 | 1.97 | 13 of 15 |
| – when winning | **3.31** | 2.84 to 3.82 | 4.22 | 13 of 15 |
| – when equal | **1.55** | 1.41 to 1.68 | 2.08 | 14 of 15 |
| – when worse | 1.50 | 1.28 to 1.75 | 1.48 | 9 of 15 |
| Stockfish first choice | **59.30%** | 58.46 to 60.13 | 56.33% | 1 of 15 |
| Mistakes per 100 moves (>=0.10) | **6.06** | 5.66 to 6.48 | 7.23 | 14 of 15 |
| Blunders per 100 moves (>=0.20) | **3.48** | 3.19 to 3.80 | 4.23 | 13 of 15 |
| Sharp positions faced | **20.68%** | 19.87 to 21.50 | 19.41% | 6 of 15 |
| Winning positions converted | **74.72%** | 71.33 to 78.72 | 63.18% | 2 of 15 |
| Bad positions saved | **61.01%** | 54.82 to 67.69 | 42.49% | 1 of 15 |
| Sound sacrifices per 1000 moves | **17.57** | 16.36 to 18.80 | 14.38 | 3 of 15 |
| Risky sacrifices per 1000 moves | 1.34 | 1.01 to 1.70 | 1.23 | 5 of 15 |
| Losing sacrifices per 1000 moves | 1.37 | 1.01 to 1.77 | 1.42 | 8 of 15 |
| Sound exchange/piece sacs per 1000 moves | **3.12** | 2.57 to 3.79 | 2.33 | 2 of 15 |
| Sound sacs never regained per 1000 moves | **10.77** | 9.76 to 11.79 | 9.12 | 4 of 15 |

Openings: White d2d4 43%, e2e4 36%, c2c4 12%, g1f3 8%. Against 1.e4: c7c5 84%, e7e5 9%, c7c6 3%, g7g6 2%. Against 1.d4: g8f6 83%, d7d5 14%, d7d6 1%, e7e6 1%.

### Magnus Carlsen

683 games against 2,250 control games by 14 masters.
Stockfish-based rows use 683 and 1,502 games.

| Measure | Player | 95% interval | Masters | Rank |
|---|---|---|---|---|
| Score | **65.67%** | 63.47 to 67.86 | 54.80% | 1 of 15 |
| Draws | 53.73% | 50.22 to 57.54 | 58.13% | 12 of 15 |
| Draws under 25 moves | **3.07%** | 1.90 to 4.39 | 5.51% | 11 of 15 |
| Game length (moves) | **46.88** | 45.58 to 48.22 | 44.27 | 3 of 15 |
| Games over 60 moves | **18.45%** | 15.67 to 21.38 | 14.93% | 4 of 15 |
| Games reaching an endgame | **84.77%** | 82.14 to 87.41 | 78.80% | 2 of 15 |
| Own moves played in endgames | **39.52%** | 37.82 to 41.33 | 35.68% | 3 of 15 |
| Queens off by move 25 | 36.32% | 32.78 to 40.06 | 32.82% | 5 of 15 |
| Captures per 100 moves | 22.54 | 22.01 to 23.12 | 22.39 | 8 of 15 |
| Checks per 100 moves | 6.93 | 6.45 to 7.45 | 6.66 | 8 of 15 |
| Pawn-storm moves per 100 | 1.80 | 1.53 to 2.04 | 1.84 | 9 of 15 |
| Pieces aimed at enemy king | 0.43 | 0.40 to 0.46 | 0.45 | 11 of 15 |
| Piece activity (squares) | 28.71 | 28.38 to 29.05 | 28.85 | 10 of 15 |
| Activity edge over opponent | -0.90 | -1.30 to -0.51 | -0.93 | 9 of 15 |
| Opposite-side castling | 5.86% | 3.95 to 7.76 | 7.24% | 9 of 15 |
| Isolated pawns at move 20 | 0.62 | 0.55 to 0.69 | 0.58 | 6 of 15 |
| Doubled pawns at move 20 | 0.22 | 0.18 to 0.25 | 0.19 | 3 of 15 |
| Games with material given up | 68.81% | 65.30 to 72.33 | 64.80% | 5 of 15 |
| – a pawn | 62.08% | 58.42 to 65.74 | 59.38% | 6 of 15 |
| – an exchange | 9.08% | 7.03 to 11.13 | 7.96% | 7 of 15 |
| – a piece or more | 6.00% | 4.39 to 7.76 | 5.91% | 9 of 15 |
| Material given up per 1000 moves | 23.08 | 21.65 to 24.57 | 22.91 | 8 of 15 |
| Given material later regained | **42.30%** | 38.52 to 45.84 | 33.41% | 1 of 15 |
| Expected-score loss per 100 moves | **1.24** | 1.15 to 1.33 | 1.64 | 14 of 15 |
| – middlegame | **1.56** | 1.45 to 1.69 | 2.05 | 14 of 15 |
| – endgame | **0.93** | 0.81 to 1.04 | 1.16 | 13 of 15 |
| – sharp positions | **2.67** | 2.32 to 2.99 | 3.58 | 14 of 15 |
| – calm positions | **0.95** | 0.87 to 1.02 | 1.24 | 14 of 15 |
| – when winning | **2.47** | 2.17 to 2.79 | 3.35 | 13 of 15 |
| – when equal | **0.80** | 0.72 to 0.89 | 1.22 | 15 of 15 |
| – when worse | 1.56 | 1.26 to 1.86 | 1.38 | 7 of 15 |
| Stockfish first choice | **60.28%** | 59.47 to 61.07 | 56.90% | 1 of 15 |
| Mistakes per 100 moves (>=0.10) | **3.57** | 3.25 to 3.87 | 4.77 | 13 of 15 |
| Blunders per 100 moves (>=0.20) | **1.97** | 1.76 to 2.18 | 2.67 | 14 of 15 |
| Sharp positions faced | 17.22% | 16.45 to 18.01 | 17.18% | 6 of 15 |
| Winning positions converted | **79.10%** | 75.00 to 83.38 | 70.48% | 6 of 15 |
| Bad positions saved | **57.14%** | 48.21 to 66.39 | 42.36% | 2 of 15 |
| Sound sacrifices per 1000 moves | **19.59** | 18.18 to 20.96 | 16.66 | 1 of 15 |
| Risky sacrifices per 1000 moves | 1.09 | 0.76 to 1.44 | 1.02 | 8 of 15 |
| Losing sacrifices per 1000 moves | **0.72** | 0.44 to 1.05 | 1.14 | 14 of 15 |
| Sound exchange/piece sacs per 1000 moves | 2.65 | 2.12 to 3.24 | 2.18 | 4 of 15 |
| Sound sacs never regained per 1000 moves | 11.14 | 9.98 to 12.27 | 11.14 | 10 of 15 |

Openings: White e2e4 43%, d2d4 33%, c2c4 11%, g1f3 9%. Against 1.e4: e7e5 49%, c7c5 34%, c7c6 5%, g7g6 3%. Against 1.d4: g8f6 61%, d7d5 26%, g7g6 4%, e7e6 4%.

## Limits

- Opponent strength is not adjusted for. A player facing weaker fields can look more accurate or more aggressive.
- Intervals cover chance variation between games. They do not cover differences between masters, so read them together with the rank.
- About 1 measure in 20 would look clear by luck alone. Rely on patterns across related measures, not on one bold number.
- A sacrifice here is material that stays down for at least four own moves. Shorter combinations are missed, and pawns lost without choice are included. Sound means under 0.05 expected-score loss, risky 0.05 to 0.20, losing 0.20 or more.
- Errors are judged by Stockfish at 100,000 nodes, which can itself misjudge some long-term sacrifices.
- Many games carry no time control, so some rapid games may remain among the serious ones, mostly Carlsen's.
