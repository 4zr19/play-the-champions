# Play the Champions

Five chess engines that try to play like **Tal, Nezhmetdinov, Fischer, Kasparov and Carlsen**, with a board in your browser.
Playing like the real person comes before playing strongly.

## Play

Double-click `Play the Champions.bat` and choose an opponent, or try **Guess the Player**. Keep the black window open while you play.
Everything runs on your own computer.

- **On another Windows computer:** unpack `Play the Champions.zip` into a folder with a short path, such as `C:\Games`, and double-click the same file. The first start sets everything up.
- **In a chess program** such as Cute Chess: see [docs/CHESS_PROGRAMS.md](docs/CHESS_PROGRAMS.md).

## Sample games

Three games per player in [samples](samples), against a nameless engine opponent. Open them in any chess program, or paste one into a website that shows games.

| | Won as White | Won as Black | By lot, not won |
|---|---|---|---|
| [Tal](samples/Tal.pgn) | Knight given up on move 11, mate on move 21 | Rook for bishop on move 35 | Draw, 38 moves |
| [Nezhmetdinov](samples/Nezhmetdinov.pgn) | Pawns storm the king, mate on move 33 | Seven pawn moves at the king | Draw, 20 moves |
| [Fischer](samples/Fischer.pgn) | Bishop given up on move 17, won by move 24 | One good move found, then mate | Draw, 46 moves |
| [Kasparov](samples/Kasparov.pgn) | His pieces take over the board | The same, in 31 moves | Draw, 29 moves |
| [Carlsen](samples/Carlsen.pgn) | Level ending won in 67 moves | Level ending won in 60 moves | Loss, 66 moves |

The wins were picked by measuring which ones show most of his typical moves, so they are **better than an average game**. The third game was drawn by lot.
These are engine games, not real ones.

## How close they come

| | Tal | Nezhmetdinov | Fischer | Kasparov | Carlsen |
|---|---|---|---|---|---|
| Era | 1957-62 | all years | 1966-72 | 1984-2000 | from 2013 |
| **First choice is his real move** | **64.2%** | **62.0%** | **66.1%** | **65.8%** | **65.2%** |
| The same for the untuned base model, roughly | 55.0% | 53.1% | 56.0% | 55.7% | 56.5% |
| Good sacrifices per 1000 moves, real / engine | 15.0 / 12.2 | 15.5 / 13.0 | 17.3 / 15.6 | 16.9 / 14.8 | 18.9 / 12.5 |
| Mistakes per 100 moves, real / engine | 8.7 / 7.3 | 9.2 / 9.9 | 6.0 / 5.5 | 6.1 / 5.9 | 3.6 / 4.2 |
| Draws, real / engine | 37% / 39% | 27% / 33% | 29% / 35% | 48% / 49% | 54% / 46% |

- Real moves were predicted in games that nothing was trained on. The other rows come from 150 full games per player, 240 for Nezhmetdinov.
- **No Elo rating is claimed.** Strength was never measured against rated opponents.
- **Known faults:** Tal gives up whole pieces too rarely. Carlsen plays too few good sacrifices and keeps the queens on too long. Fischer gives too many checks and castles on the opposite side too often.
  The full list, and the years each player stands for, is in [docs/KNOWN_FAULTS.md](docs/KNOWN_FAULTS.md).

Details are in `reports/`: [Tal](reports/phase3.md), [Fischer, Kasparov, Carlsen](reports/phase4.md), [Nezhmetdinov](reports/phase5.md), and [the latest corrections](reports/phase6.md).

## Good to know

- **The GitHub copy cannot play by itself.** The trained players, Stockfish and the game collection are not in it.
- **Licence:** the code is under AGPL-3.0. The real games in the quiz are from Lumbra's Gigabase by Michael Jansen (CC BY-NC 4.0, not for commercial use) and PGN Mentor. Whether the trained players may be passed on to others is not settled. See [docs/SOURCES.md](docs/SOURCES.md).
- **Building it all again:** [docs/REBUILD.md](docs/REBUILD.md).
