# Phase 5 report: Nezhmetdinov, from few games

31 December 2026. Status: **Gate 5 passed; he is in the engine and on the web board.**

## In short

- He was built from only 468 games; the others had 1,084 to 8,062. He works reliably.
- On 47 games nothing was trained or tuned on, the engine's first choice is his real move **62.0%** of the time. Untuned Maia-3: 53.1%.
- **The personal part is the largest of all five players: 1.9 points** [0.7, 3.1]. It does not carry over to other masters' moves, as a personal style should not.
- **His mistakes in full games match his real ones.** That did not work for Fischer, Kasparov and Carlsen.
- **Is he only a second Tal? No, but the two engines are close.** They have the same first choice in 91.5% of positions. The difference shows over many games, not in one.

## How he was built

Few games make it easy to fool oneself. So the 421 games outside the test were split into five groups, and every choice was judged on games that version had never seen.
The rules were fixed before the results: the simplest version within one standard error of the best is kept, and a start from Tal only if it clearly beats every start without him. None of Tal's games was used as Nezhmetdinov's.

| Starting point (12,557 unseen positions) | First choice | Likelihood gain over the nameless master |
|---|---|---|
| Nameless master | 54.6% | |
| The master nearest to him (Kramnik in four groups, Larsen in one) | 54.8% | +0.003 [0.001, 0.005] |
| Blend of 46 masters | 54.7% | +0.001 [-0.001, 0.002] |
| Blend and his own style vector | 54.8% | +0.002 [-0.001, 0.005] |
| **Blend, own vector, smallest adapters (kept)** | **55.1%** | **+0.007 [0.004, 0.011]** |
| Tal as he is | 54.6% | -0.001 [-0.004, 0.003] |
| Tal, own vector, smallest adapters | 54.8% | +0.006 [0.003, 0.009] |

- Tal as he is predicts Nezhmetdinov no better than a nameless master does. Starting from Tal was not better than starting from the blend.
- The learned preferences are his own averaged with those of the other four players, **so Tal has a one-eighth share there**. That was as good as anything else tried (+2.5 points).
- He looks at 576 positions per move, like Kasparov. Temperature 0.7 is the highest at which all four error measures stay in his real range.

## Does it predict his real moves?

47 untouched games, 1,398 positions, scored once. First 10 moves and forced moves left out.

| | First choice | Among the top three | Perplexity (lower is better) |
|---|---|---|---|
| Untuned Maia-3 | 53.1% | 81.9% | 4.07 |
| Nameless master, calculating equally deep | 60.1% | 88.0% | 3.23 |
| **Complete player** | **62.0%** [59.2, 65.0] | **88.5%** | **3.15** |

He is harder to predict than the others (64 to 65%), and so are his moves for every model.

Gain over the nameless master, in points:

| Whose moves | Gain |
|---|---|
| **His own** | **+1.9** [0.7, 3.1] |
| His contemporaries' | -0.5 [-1.6, 0.5] |
| Tal's | -1.0 [-2.5, 0.6] |
| Fischer's | -0.1 [-1.3, 1.2] |
| Kasparov's | +0.7 [-0.8, 2.2] |
| Carlsen's | -0.7 [-2.1, 0.7] |

## Is he more than a second Tal?

| | Result |
|---|---|
| Same first choice as Tal's engine | 91.5% of positions |
| Nezhmetdinov's moves: his engine over Tal's | +1.0 points [-0.5, 2.5]; likelihood +0.026 [0.010, 0.041] |
| Tal's moves: Nezhmetdinov's engine over Tal's | -0.5 points [-1.6, 0.7]; likelihood -0.004 [-0.018, 0.009] |
| Both advantages together | +1.5 points [-0.4, 3.5]; **likelihood +0.030 [0.007, 0.051]** |

- By probabilities they are proven to be different. By first choice alone they are not.
- A judge trained on real games of the two ranks his engine's games as more Nezhmetdinov-like than Tal's engine's 57% of the time for one game, 74% for 20 and 93% for 100. For the real players it is 66%, 96% and 100%.
- **Caution:** the two nameless-master engines used as opponents are ranked at least as far apart by that judge. Part of the separation therefore comes from the settings and the years, not from personal style.

**All five players.** Each engine read unseen games of all five, without calculation or openings. Guessing gives 20%.

| Who really played | Tal | Nezhmetdinov | Fischer | Kasparov | Carlsen |
|---|---|---|---|---|---|
| Tal (125 games) | **31%** | 17% | 18% | 14% | 19% |
| Nezhmetdinov (43) | 12% | **37%** | 33% | 14% | 5% |
| Fischer (81) | 16% | 14% | **35%** | 16% | 20% |
| Kasparov (136) | 18% | 15% | 14% | **30%** | 22% |
| Carlsen (120) | 14% | 14% | 18% | 14% | **39%** |

34% are right; nameless masters of the same years get 25%. The right name is always the most common, but Nezhmetdinov's games go to Fischer's engine almost as often.
In `confusion_val` his row looks far better (67%). That does not count: his final engine was trained on those practice games.

## Does he play like him?

240 games against a nameless master of his years, equally deep.

| | Real | Engine | Real masters of his time |
|---|---|---|---|
| Expected-score loss per 100 moves | 3.02 | 3.06 | 2.68 |
| Mistakes per 100 moves | 9.2 | 9.9 | 7.9 |
| Blunders per 100 moves | 5.6 | 5.6 | 4.7 |
| Games with material given up | 71% | 64% | 53% |
| Sound sacrifices per 1000 moves | 16.4 | 13.9 | 12.6 |
| Losing sacrifices per 1000 moves | 2.6 | 3.1 | 1.6 |
| Pawn-storm moves per 100 | 3.6 | 3.7 | 2.5 |
| Pieces aimed at the enemy king | 0.57 | **0.47** | 0.48 |
| Castling on opposite sides | 11% | 13% | 9% |
| Winning positions converted | 76% | 72% | 73% |
| Queens off by move 25 | 24% | **33%** | 27% |
| Draws | 27% | **33%** | 43% |
| Game length, moves | 40 | **36** | 40 |
| Stockfish's first choice | 55% | **53%** | 55% |

Bold: clearly different from the real player. Of 42 measures 9 differ (Fischer 27, Kasparov 15, Carlsen 17). With fewer real games, differences are also harder to prove for him.

**Independent judge** (higher is more like him): real +0.18, engine **+0.07**, nameless-master engine -0.08, real masters -0.19.
In sets of 100 games it ranks the engine above real masters 100% of the time, but it still ranks the real player above the engine 85% of the time.

**Openings.** White 1.e4 95% real, 96% engine. Against 1.e4: 1...e5 88%, 96%. Against 1.d4: 1...Nf6 85%, 85%.

**Memory check.** Half the games leave his real games by half-move 11, the longest at 32. No game was copied.

**Guard.** 2 vetoes in 8,721 moves (0.02%).

## A counting mistake found and fixed

Until today my test games ended as a draw as soon as a third repetition was *possible*, even if nobody played it. Now it has to be on the board. The web board was never affected.
Phase 4 also compared engine games with old score sheets, which often stop before the third repetition. Counted alike, by games that end drawn in a position seen before:

| | Tal | Nezhmetdinov (new rule) | Fischer | Kasparov | Carlsen |
|---|---|---|---|---|---|
| Real | 4% | 5% | 7% | 5% | 14% |
| Engine | 6% | 11% | 11% | 15% | 32% |

So the excess is real, but smaller than reported for all but Carlsen and Kasparov. The four older players must replay their games under the new rule.

## Reliability

- 60 games through the chess interface on short clocks: no crash, illegal move or time loss by his engine. One was lost on time by Stockfish, the opponent.
- 172 of 172 automatic tests pass, eight of them new.
- He needs about 1 second per move on the graphics card, 5 to 7 on the processor alone. Loading takes 4 seconds.
- The test above gives his engine 62.0%, the comparison with Tal 61.4%, on the same positions. Checked: the card rounds slightly differently depending on how many positions it works on at once, which flips about 1 choice in 100.

## Limits

- 47 test games are few: 62.0% could be anything from 59 to 65%.
- He was not compared at a depth or temperature other than those chosen by the practice games.
- No human rating is claimed.
