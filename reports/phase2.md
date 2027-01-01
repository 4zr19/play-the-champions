# Phase 2 report: playable engine with the base policy

The engine plays with the general human-move model Maia-3 23M. It is not tuned to any player yet.

## Gate 2: reliability

| Check | Result |
|---|---|
| Games finished | 200 of 200, all different |
| Illegal moves, crashes, time losses by the engine | 0 |
| Same, by Stockfish | 0 |
| True fault rate per game (95% confidence) | below 1.5% |
| Reply time over 13,704 moves | median 8 ms, 99% under 29 ms, worst 49 ms |
| Extra 16 games on the CPU only | 0 faults, median 26 ms, worst 37 ms |

- 100 games were self-play and 100 against Stockfish 19 with limited strength.
- Clocks: 1 s + 0.05, 3 s + 0, 10 s + 0.1, 20 s + 0.2.
- Starts: the normal position, openings from real master games, and positions built around castling, promotion, en passant and the 50-move rule.
- The referee runs each engine as a separate program and is itself tested against engines that crash, cheat, stall or answer nonsense. `scripts/verify_games.py` then replayed every game independently.
- In an earlier 8-game trial Stockfish, not this engine, exited once. The cause was not found: it did not recur in 60 replays of that position or in the 108 Stockfish games since.

## The model is the real Maia-3

Our compact version gives the same outputs as the official code on the real weights (`tests/test_model.py`).
Two settings were chosen on 13,129 positions from validation games; test games were not used.

| Setting | Tried | Best |
|---|---|---|
| Past positions | seen by the side then to move / by the player / not used | 55.9% / 55.4% / 53.9% top choice |
| Rating input | 1500 to 3600 | 2800 (57.3%); 1500 gives 46.8% |

## Baseline for the personalities

How often the base model's top choice is the move the player really made. First 10 moves and forced moves are left out; validation games only. Lower perplexity is better.

| Player | Games | Positions | Top choice | 95% interval | Top 3 | Perplexity |
|---|---|---|---|---|---|---|
| Carlsen | 352 | 12,583 | 56.6% | 55.7 to 57.5 | 84.5% | 3.54 |
| Carlsen (era) | 198 | 7,023 | 57.7% | 56.4 to 58.9 | 84.9% | 3.48 |
| Fischer | 85 | 2,578 | 54.9% | 53.0 to 57.1 | 82.1% | 3.79 |
| Fischer (era) | 28 | 832 | 55.2% | 52.0 to 58.6 | 82.5% | 3.80 |
| Kasparov | 213 | 5,810 | 55.2% | 53.8 to 56.6 | 83.1% | 3.75 |
| Kasparov (era) | 132 | 3,564 | 54.7% | 53.0 to 56.6 | 82.7% | 3.80 |
| Nezhmetdinov (all years = era) | 48 | 1,756 | 51.3% | 49.1 to 53.2 | 81.2% | 4.15 |
| Tal | 288 | 6,985 | 54.7% | 53.5 to 55.9 | 83.0% | 3.89 |
| Tal (era) | 40 | 1,139 | 52.8% | 49.8 to 55.5 | 81.2% | 4.26 |

*Corrected on 28 December 2026. The first version of this table was 1.2 to 1.9 points too high (top three 0.5 to 1.0): scores were rounded to 16 bits, about 3% of positions tied, and ties counted as hits. The settings table above still shows the old rounding; it affects every row alike, so the choices stand.*

## Limits

- The games test reliability, not strength. Many started from special positions, so the scores against Stockfish say nothing about level.
- 25% of the games ended by repetition, against 2.2% of the players' real games. In 4 of those 50 one side of ours was a minor piece or more ahead, and in 10 ours was that far behind. Real players also agree draws and resign, which this engine cannot do yet.
- Temperature 0.5 is provisional. 1.0 or slightly above fits the real move frequencies best; error rates are fitted in Phase 6.
- The rating input was chosen on some of the same validation games as the baseline, so the baseline may be very slightly flattered.
- The network sees no castling rights, move counters or repetition count. Illegal moves are always filtered out.
