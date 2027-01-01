# Phase 3 report: Tal, end to end

28 December 2026. Status: **Gate 3, waiting for your decision.** Phase 4 has not been started.

## In short

- On 295 of Tal's games that nothing was trained or tuned on, the engine's first choice is his real move **63.6%** of the time [62.3, 64.8]. Untuned Maia-3: 55.0%.
- **Most of that gain is better master chess, not Tal.** A nameless master of 1960, calculating just as deep, reaches 62.8%. Learning from Tal's own games adds **0.7 points** [0.2, 1.3].
- That last part is his own: the same version does not predict his contemporaries better (-0.3 [-1.4, 0.8]).
- In 240 full games it errs as often as he did, and the independent judge puts it much nearer to Tal than to his contemporaries.
- **Main weakness:** its sacrifices are less sound than his. Losing ones are more than twice as common. Sound sacrifices of a whole piece or the exchange, the ones he is famous for, come less than half as often in its test games as in his. Part or all of that may come from the test games themselves: see "Sacrifices in the same positions".

## What was built

| Part | How it works |
|---|---|
| Master foundation | Maia-3 23M tuned on 3.9 million positions by other masters. None of the five players' own moves were used. Two passes, averaged |
| Tal's layer | His own style vector and small adapters (rank 4), trained on 87,547 of his moves from 2,497 games; 1957-62 counts about three times as much |
| Value model | Learned from the moves he chose against those he passed over, after the opponent's likely replies |
| Calculation | 64 looks at each of six candidate moves, guided and judged by the human-trained network. No Stockfish |
| Opening book | His real moves and frequencies (training games only), mixed with the policy. No modern theory |
| Temperature | 0.4: the highest tried at which all four error measures lie in his real range |
| Blunder guard | Stockfish may veto a move he gives under 5% that throws away over 55% of the expected score. It never picks the replacement |
| Endings | Resignation and draw offers fitted on his real games |

## Does it predict his moves?

Untouched test games, scored once. First 10 moves and forced moves are left out.

| Model | First choice | Top three | Perplexity (lower is better) |
|---|---|---|---|
| Untuned Maia-3 | 55.0% | 83.6% | 3.775 |
| Nameless master, at a glance | 56.1% | 84.3% | 3.608 |
| Tal, at a glance | 56.5% | 84.5% | 3.577 |
| Nameless master, calculating | 62.8% | 87.5% | 3.088 |
| **Tal, complete** | **63.6%** | **87.9%** | **3.033** |

In his chosen era (40 games, 1,254 positions) it reaches 60.8% [57.4, 64.4]. There the gain over the nameless master is too small to call (+0.2 [-1.2, 1.6]).
Leaving out positions that also occur in his training games changes nothing (63.5%).

**Is it Tal, or any master?** Gain of the complete Tal over the nameless calculating master, in points of first choice, on other players' held-out games:

| Whose moves | Gain | 95% interval |
|---|---|---|
| **Tal** | **+0.7** | 0.2 to 1.3 |
| His contemporaries | -0.3 | -1.4 to 0.8 |
| Nezhmetdinov | +2.0 | 0.8 to 3.2 |
| Fischer | -0.3 | -1.6 to 1.0 |
| Kasparov | +0.7 | -0.7 to 2.1 |
| Carlsen | +0.4 | -1.1 to 1.9 |

Nezhmetdinov also gains. That fits their reputations, but it rests on 47 games and is a warning for Phase 5: telling the two apart will be hard.

## Does it play like him?

240 games against a nameless 1960 master of equal depth, all measured with the same Stockfish settings as his 415 analysed real games.

| Measure | Real Tal | Engine | Masters of his time |
|---|---|---|---|
| Expected-score loss per 100 moves | 2.80 | 2.75 | 2.68 |
| Mistakes per 100 moves | 8.65 | 8.15 | 7.95 |
| Blunders per 100 moves | 4.95 | 4.96 | 4.65 |
| Draws | 37% | 41% | 43% |
| Games with material given up | 65% | 57% | 53% |
| Games with an exchange given up | 12.5% | 11.3% | 7.4% |
| Sound sacrifices per 1000 moves | 15.7 | **12.6** | 12.6 |
| Sound exchange or piece sacrifices per 1000 moves | 3.8 | **1.7** | 2.2 |
| Risky sacrifices per 1000 moves | 2.8 | **1.3** | 1.4 |
| Losing sacrifices per 1000 moves | 1.5 | **3.7** | 1.6 |
| Stockfish's first choice | 58% | **55%** | 55% |
| Bad positions saved | 58% | **34%** | 52% |
| Game length, moves | 39 | **34** | 40 |

Bold: clearly different from the real Tal. Part of the last two rows is the opposition: Tal scored 67% in his real games, the engine 49% against its equal. All 42 measures are in `tal_style.json`.

**Independent judge.** Trained only on real games, never on the engine's. Average score per game, higher is more like Tal:

| Real Tal | Engine | Nameless-master engine | Masters of his time |
|---|---|---|---|
| +0.10 [0.04, 0.17] | +0.07 [-0.01, 0.15] | 0.00 [-0.12, 0.12] | -0.10 [-0.13, -0.07] |

In sets of 100 games it ranks the engine above real contemporaries 99% of the time, but above the nameless-master engine only 82% of the time. One game says very little.

**Openings.** As White 1.e4 in 62% of games (Tal 70%), 1.d4 18% (21%). Against 1.e4 the Sicilian in 62% (77%), against 1.d4 1...Nf6 in 76% (89%).

**Memory check.** Half of the games leave his real games by half-move 15, 95% by half-move 27. Three equal a whole real game: all are agreed draws of 14 to 21 half-moves.

**Guard.** 1 veto in 8,307 moves (0.01%); the limit you set was about 2%.

### Sacrifices in the same positions

Added 28 December, `scripts/offers.py`. The table above compares different games: his against real opponents, the engine's against another engine.
The nameless-master engine shows the same shortfall against real masters (1.0 against 2.2 per 1000), which points at the method or the test games, not at Tal's part.
So both were also compared in the same 3,000 positions from 262 of his validation games. An offer is a move that lets the opponent win at least two points of material by captures on one square.

| Offers per 1000 moves | Real Tal | Engine | Difference, 95% interval |
|---|---|---|---|
| All | 32.3 | 30.7 | -1.6 [-6.5, +3.1] |
| Sound (costing under 0.05) | 26.3 | 23.2 | -3.1 [-7.3, +1.1] |
| Losing (costing 0.2 or more) | 4.0 | 4.1 | +0.1 [-3.1, +2.8] |

No shortfall is proven here, but a moderate one (up to about a quarter of his sound offers) is not ruled out. Limits: 79 sound offers by Tal; short tactical offers count as well as lasting sacrifices;
three settings (temperature and two weights) were fitted on these same positions. Without calculation the engine made only 61% of his sound offers; with it, 88%.

## What was tried, and what was dropped

- Larger adapters (rank 8, 16, 32) and starting from a nameless master: no better on validation games.
- Telling the model his colour, his opponent's fame or whether he stood better: no better.
- Looking one move ahead: did not improve the first choice. Two moves gave about 3 points, calculating about 5 more.
- Without calculation the engine blundered about twice as often as Tal at any temperature. Letting Stockfish veto that many moves would have broken the 2% rule, so he calculates instead.

## A mistake found and corrected

First-choice figures given before 02:00 on 28 December were about 1.5 points too high for every model: rounded scores tied and ties counted as hits. Everything here uses full precision, and `phase2.md` is corrected.

## Reliability

60 of 60 games through the chess interface with Tal: no crash, illegal move or time loss, clocks from 1 to 20 seconds. A full-depth move takes 0.5 s on the graphics card and 3.5 s on the processor; on short clocks he calculates less, down to pure instinct. 141 automatic tests pass.

## Limits

- The test games have now been used. Any further tuning of Tal must be judged on validation games or new games, not on these.
- Self-play games were against an equal. His real opponents were often weaker.
- 240 games were played instead of the planned 400, because each move now costs far more.
- The nameless-master opponent uses the calculation strength and temperature fitted for Tal.
- Shorter games and more short draws than his suggest that the draw rule is a little too eager early on.
- No human rating is claimed.

## Recommendation

1. Go on to Phase 4 (Fischer, Kasparov, Carlsen). The foundation and tools are built.
2. Fix the soundness of his sacrifices in Phase 6, where errors are calibrated for all players together. Deeper calculation is the first thing to try: every step up so far moved him closer to Tal.
3. Keep this tested version for now. Retraining on all 3,119 games would give about 25% more of Tal, but could not be tested on unseen games; decide at packaging (Phase 8).
