# Phase 7: Guess the Player, and a better board

**Informal, for fun: 6 of 10 right on "real or engine" (guessing gets about 5) and 3 of 10 on "who is it" (guessing gets about 2).** It decides nothing; why is at the end of [the rules](phase7_rules.md).

## The moves that show a style

After the last question, each game is shown with one or two moves that fit what sets that player apart, or the page says the game was not typical of him. The moves are found by measuring ([moments.py](../src/styleengine/moments.py)), not by taste. They are examples and **not evidence**: the same search finds such moves in other champions' games about as often.

| Real games in which the search finds something | His own games | The other four champions' games |
|---|---|---|
| Tal (26 games) | 54% | 58% |
| Nezhmetdinov (36) | 69% | 61% |
| Fischer (21) | 71% | 65% |
| Kasparov (27) | 37% | 46% |
| Carlsen (13) | 85% | 69% |

A style shows over hundreds of games, as in the reports of Phases 3 to 6, and not in a single one.

## The board

A start screen with five players, one layout with a look for each, clocks, a closed panel for technical options, and an evaluation that is hidden until asked for. The players themselves were not touched.

Two limits: the evaluation is the player's own view of the game, not Stockfish's, and it is missing while he plays from his opening book. Changing the options under "Advanced" may make him play less like himself; the tests were done without changes.
