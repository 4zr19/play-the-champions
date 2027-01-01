# Phase 4 report: Fischer, Kasparov and Carlsen

30 December 2026. Status: **Gate 4, waiting for your decision.** Phase 5 has not been started.

## In short

- All three are built, listed in the engine and playable on the web board. They work reliably.
- On games nothing was trained or tuned on, the engine's first choice is the player's real move **65.4%** of the time for Fischer, **64.2%** for Kasparov and **64.9%** for Carlsen. Untuned Maia-3: 56 to 57%.
- **As with Tal, nearly all of that gain is better master chess, not the player himself.** The personal part is 0.9 points for Fischer, 0.4 for Kasparov (not proven over his whole career, 0.9 in his chosen years) and 0.4 for Carlsen.
- Openings are close to the real ones, closest for Fischer and Kasparov.
- **Main weakness: all three make too many mistakes in full games**, about 25 to 35% more than the real players, and 40 to 50% more blunders. These three were more accurate than their rivals, so this costs them recognisability.
- **Carlsen is the weakest result.** The independent judge does not find his engine more Carlsen-like than any strong master.

## Settings

| | Fischer | Kasparov | Carlsen | Tal, for comparison |
|---|---|---|---|---|
| Own training positions | 34,237 | 82,614 | 130,768 | 87,547 |
| Positions looked at per move | 1,728 | 576 | 1,280 | 384 |
| Temperature | 0.6 | 0.3 | 0.2 | 0.4 |
| Seconds per move, graphics card | 3.3 to 3.7 | 0.8 to 0.9 | 2.2 to 3.4 | 0.5 |
| Seconds per move, processor | 11 to 18 | 4 to 6 | 8 to 15 | 2.5 to 3.5 |

The parts are the same as Tal's (`phase3.md`). New: he first compares six moves, then thinks deeper about only the best two or three.
On practice games calculation raised the first-choice score by 6 to 7 points for each of them.

Fischer's temperature is a judgement call. The rule from Phase 3 (the highest at which all error measures lie in his real range) allowed 0.7; 0.6 matched his practice positions almost exactly, so 0.6 was kept.

## Do they predict the real moves?

Untouched test games, scored once with the final settings. First 10 moves and forced moves are left out.

| First choice is his real move | Fischer | Kasparov | Carlsen |
|---|---|---|---|
| Test games / positions | 89 / 2,575 | 202 / 5,505 | 347 / 12,111 |
| Untuned Maia-3 | 56.0% | 55.7% | 56.5% |
| Nameless master, calculating equally deep | 64.5% | 63.8% | 64.5% |
| **Complete player** | **65.4%** [63.4, 67.6] | **64.2%** [62.7, 65.6] | **64.9%** [63.9, 65.9] |
| Real move among the top three | 89.3% | 88.3% | 89.4% |
| Perplexity (lower is better), untuned to complete | 3.65 to 2.89 | 3.68 to 2.95 | 3.50 to 2.86 |

**How much is the player himself?** Gain of the complete player over the nameless master, in points:

| Whose moves | Fischer engine | Kasparov engine | Carlsen engine |
|---|---|---|---|
| **His own, whole career** | **+0.9** [0.0, 1.8] | +0.4 [-0.2, 1.0] | **+0.4** [0.1, 0.8] |
| **His own, chosen years** | **+2.1** [0.6, 3.7] | **+0.9** [0.1, 1.6] | **+0.5** [0.1, 1.0] |
| His contemporaries' | +0.1 [-0.9, 1.1] | -0.8 [-1.8, 0.2] | +0.4 [-0.5, 1.2] |

- Fischer's and Kasparov's gains do not carry over to their contemporaries, which is what a personal style should look like.
- Carlsen's gain is just as large on his contemporaries' moves, so it may be modern chess rather than Carlsen.
- Kasparov's engine puts his move first more often in his chosen years, but its probabilities are no better than the nameless master's (perplexity 2.95 against 2.93).
- For Fischer and Carlsen the style layer added nothing measurable to the first choice on practice games. Their gains came from the learned preferences and from calculation.

## Can the players be told apart?

Each engine read the unseen games of all four players. A game goes to the engine that expected its moves best. Guessing would give 25%. No calculation and no opening moves are used here.

| Who really played | Tal | Fischer | Kasparov | Carlsen |
|---|---|---|---|---|
| Tal (125 games) | **38%** | 23% | 17% | 22% |
| Fischer (81) | 19% | **37%** | 22% | 22% |
| Kasparov (131) | 18% | 20% | **32%** | 31% |
| Carlsen (114) | 18% | 19% | 15% | **48%** |

Overall 39% are right. Nameless masters of the same years get 31%, so part of this is the period and part the player.
The right name is always the most common one, but one game is far from enough to recognise anyone. Kasparov and Carlsen are nearly tied on Kasparov's games.

## Do they play like them?

240 games each against a nameless master of the same years and equal depth. Real games and engine games were measured with the same Stockfish settings.

| | Real Fischer | Engine | Real Kasparov | Engine | Real Carlsen | Engine |
|---|---|---|---|---|---|---|
| Expected-score loss per 100 moves | 1.87 | **2.61** | 2.18 | **2.56** | 1.24 | **1.66** |
| Mistakes per 100 moves | 6.0 | **7.9** | 6.1 | **7.6** | 3.6 | **4.8** |
| Blunders per 100 moves | 3.2 | **4.8** | 3.5 | **4.9** | 2.0 | **2.8** |
| Stockfish's first choice | 61% | **57%** | 59% | 59% | 60% | **56%** |
| Game length, moves | 42 | **39** | 38 | 37 | 47 | **44** |
| Draws | 29% | **44%** | 48% | 50% | 54% | 54% |
| Draws by repetition on the board | 1% | 12% | 1% | 14% | 12% | 31% |
| Games reaching an endgame | 78% | 70% | 65% | 64% | 85% | 81% |
| Castling on opposite sides | 10% | **20%** | 11% | 15% | 6% | 8% |
| Games with material given up | 63% | 68% | 60% | 63% | 69% | 68% |
| Sound sacrifices per 1000 moves | 18.1 | **13.6** | 17.6 | **14.8** | 19.6 | **15.8** |
| Losing sacrifices per 1000 moves | 0.6 | **3.1** | 1.4 | 1.8 | 0.7 | 1.0 |
| Winning positions converted | 89% | **64%** | 75% | **57%** | 79% | **62%** |

Bold: clearly different from the real player (the repetition row was counted separately and not tested).
Of 42 measures, 27 differ clearly for Fischer, 15 for Kasparov and 17 for Carlsen. All are in `reports/<player>_style.json`.

Part of this is the opposition. The real players scored 66 to 80% against mostly weaker opponents; the engine meets its equal. How much, these games cannot say.
On positions from his real games, Fischer's engine erred exactly as often as he did (2.09 against 2.06). In its own full games it does not hold that level.

**Independent judge.** Trained only on real games. Higher is more like him:

| | Real player | Engine | Nameless-master engine | Real masters of his time |
|---|---|---|---|---|
| Fischer | +0.21 | -0.16 | -0.28 | -0.29 |
| Kasparov | +0.09 | -0.03 | -0.09 | -0.11 |
| Carlsen | +0.07 | **-0.12** | -0.18 | -0.10 |
| Tal, Phase 3 | +0.10 | +0.07 | 0.00 | -0.10 |

In sets of 100 games it ranks the engine above real masters of the time 86% of the time for Fischer and Kasparov, but only 35% for Carlsen. Tal reached 99%.
What costs Carlsen's engine most is too few of Stockfish's first choices and too few sound sacrifices: its accuracy, not its kind of positions.

**Openings.** Real, chosen years, against engine:

| | Real | Engine |
|---|---|---|
| Fischer, White | 1.e4 91% | 92% |
| Fischer against 1.e4 | Sicilian 83%, 1...Nf6 12% | 93%, 4% |
| Fischer against 1.d4 | 1...Nf6 98% | 97% |
| Kasparov, White | 1.d4 45%, 1.e4 36%, 1.c4 12% | 44%, 37%, 12% |
| Kasparov against 1.e4 | Sicilian 86%, 1...e5 9% | 87%, 9% |
| Kasparov against 1.d4 | 1...Nf6 83%, 1...d5 14% | 82%, 17% |
| Carlsen, White | 1.e4 42%, 1.d4 28%, 1.Nf3 10% | 43%, 36%, 4% |
| Carlsen against 1.e4 | 1...e5 34%, Sicilian 33%, 1...c6 6%, 1...e6 6% | 51%, 38%, at most 2% each |
| Carlsen against 1.d4 (26 engine games) | 1...Nf6 53%, 1...d5 27% | 73%, 15% |

Carlsen's engine is narrower than the real Carlsen, probably because of its low temperature (0.2).

**Memory check.** Half of the games leave the player's real games by half-move 14 to 17, 95% by half-move 25 to 27. Five of 720 equal a whole real game: four short draws and one win in 12 moves.

**Guard.** No veto in any of the 720 games; the limit you set was about 2%.

## Weaknesses to fix in Phase 6

1. **Too many mistakes in full games**, for all three. Lowering the temperature alone does not solve it for Kasparov: he errs slightly too often even at the lowest setting tried.
2. **Too many repetitions.** All four engines repeat moves far more often than the real players (Tal 6% against 0.5%). The share of draws can look right for the wrong reason.
3. **Missed gifts.** The part that judges positions learned from master games, where nobody gives a queen away. In 240 positions built from such blunders the engines let the gift slip in 3.3% (Tal), 3.0% (Kasparov), 2.5% (Fischer) and 1.3% (Carlsen). A real champion would almost never do that. With little calculation Fischer's engine once overlooked a free queen.
4. **Too few sound sacrifices**, as for Tal. For him the gap largely disappeared when both were compared in the same positions; that check has not been done for these three.

## Reliability

- 60 games each through the chess interface, clocks from 1 to 20 seconds: no crash, illegal move or time loss by these engines. One game ended because Stockfish, the opponent, ran out of time.
- 164 of 164 automatic tests pass, nine of them new for these players.
- On those short clocks the players calculate little or not at all. No conclusion about strength is drawn from the results, and no human rating is claimed.

## What went wrong on the way

- A graphics driver crash on 28 December cost about 75 minutes, because the next step started beside a training run that was still going. Training now resumes after each finished part.
- The laptop fell asleep on 29 December from 4:18 to 9:46, in the seconds between two jobs. Nothing was lost but time. The last run held it awake throughout.
- One sample for choosing Fischer's depth held 533 positions instead of 800 after running out of graphics memory. The full practice set confirmed the choice.

## Limits

- The test games are now used. Tuning in Phase 6 must be judged on practice games or new games.
- Fischer has the fewest test games (89, of which 28 in his chosen years), so his numbers are the least certain.
- The nameless-master opponent uses the settings fitted for each player.

## Recommendation

1. Go on to Phase 5 (Nezhmetdinov). The four finished players are its starting material.
2. In Phase 6 fix mistakes in full games first, then repetitions, then missed gifts. The first matters most for Fischer, Kasparov and Carlsen, because accuracy is a large part of who they are.
