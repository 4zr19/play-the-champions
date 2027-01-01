# Eras and known faults

State on 1 January 2027. A fault is listed when the engine's full games clearly differ from the real player's (95% interval), unless it says otherwise.
Each player was compared on 42 measures. The opponents were a nameless engine, not people.

## Which years each player stands for

| | Years | Real games he learned from | Of these, in his years |
|---|---|---|---|
| Tal | 1957-62 | 3,119 | 449 |
| Nezhmetdinov | his whole career; most games are from 1950 to 1965 | 468 | 468 |
| Fischer | 1966-72 | 1,084 | 315 |
| Kasparov | 1984-2000 | 2,738 | 1,759 |
| Carlsen | from 2013 | 3,592 | 1,957 |

About a fifth of these games were held back for practice and testing. Games from other years were used too, but counted about a third as much.
**For Tal that matters:** his chosen years are few, so two thirds of what shaped him still comes from his other years.

**No extra eras were built.** There is no young Tal or young Carlsen, for example.
Under "Advanced" the board offers "His whole career" for everyone but Nezhmetdinov. That is the same player with the year set to the middle of his career and the openings of all his years. It was not trained or tested on its own.

## Faults of each player

Real player / engine.

**Tal** (5 of 42 measures differ)
- **Gives up a whole piece or an exchange too rarely:** 3.3 / 1.6 good ones per 1000 moves. This is what he is famous for.
- Makes slightly too few mistakes: 8.7 / 7.3 per 100 moves.
- Chooses Stockfish's favourite move a little less often: 58% / 56%.
- In his chosen years alone, it is not proven that he predicts Tal's moves better than a nameless master of the time does.

**Nezhmetdinov** (9 of 42)
- Draws too much, 27% / 33%, and too early: 7% / 12% of his games are drawn before move 25.
- Games too short: 40 / 36 moves. Long games over 60 moves are rare: 9% / 4%.
- Trades queens too early: off by move 25 in 24% / 33% of games.
- Aims fewer pieces at the enemy king: 0.57 / 0.47 on average. For an attacker, this matters.
- Captures a little too often, scores too little, and finds the best move slightly less often.
- Hard to tell from Tal in a single game: the two engines agree on the move in 91.5% of positions.

**Fischer** (4 of 42)
- **Too many checks:** 6.8 / 10.4 per 100 moves.
- **Castles on the opposite side too often:** 10% / 19% of games.
- Aims too many pieces at the enemy king: 0.48 / 0.59 on average.
- Loses more ground than he did in worse positions.
- The fewest test games of the four older builds, so his figures are the least certain.

**Kasparov** (5 of 42)
- Too accurate, above all when already winning.
- Long games over 60 moves are too rare: 8% / 4%.
- Captures too often: 24.2 / 26.5 per 100 moves.

**Carlsen** (11 of 42, **the weakest likeness**)
- **Too few good sacrifices:** 18.9 / 12.5 per 1000 moves, mostly pawns.
- **Keeps the queens on too long:** off by move 25 in 36% / 24% of games.
- Games too short, 47 / 43 moves, with too few long ones: 18% / 12% go past move 60. So fewer of the long endings he is known for.
- Captures slightly too often, and is less accurate in level positions.
- What he adds to a nameless modern master helps just as much with other modern masters' moves. It may be modern chess rather than Carlsen.

## Faults they share

- **Most of the likeness is good master chess, not the person.** A nameless master that calculates equally deeply already finds 60 to 65% of their real moves. Learning from the player himself added 1.9 points for Nezhmetdinov, 0.9 for Fischer, 0.7 for Tal and 0.4 for Kasparov and Carlsen.
  For Kasparov this is proven only in his chosen years. All but Nezhmetdinov were measured before the last corrections.
- **One game is not enough to recognise anyone.** An engine picks the right one of the five in 34% of games; guessing gets 20%.
- **Too many games end by repetition:** Tal 4% / 9%, Nezhmetdinov 5% / 11%, Fischer 7% / 15%, Kasparov 5% / 15%, Carlsen 14% / 25%. Old score sheets sometimes stop early, so the true gap is a little smaller.
- **They still miss a gift now and then:** in 240 positions where the opponent had just given something big away, Tal let it slip 3.1% of the time, Kasparov 1.2%, Carlsen 0.2% and Fischer 0.1%. Nezhmetdinov was not tested on this.
- **Strength is unknown.** They never played rated opponents or people under test conditions.
- **Whether he accepts your draw offer is a simple rule,** because game records do not show declined offers.
- **Three short test games equal the start of a real game to the end:** agreed draws of 7 to 11 moves, one each for Tal, Kasparov and Carlsen. No longer game was copied.
- **They are slow** without an NVIDIA card: 25 seconds a move or more, longer on battery. Nezhmetdinov is quicker.

## Faults of the app

- Installing was tested on one computer only.
- The evaluation is the player's own view, not Stockfish's, and is missing while he plays from his opening book.
- The style moves shown in Guess the Player are examples, not evidence. The same search finds such moves in other champions' games about as often.

The measurements are in `reports/`, mainly `phase6.md` and, for Nezhmetdinov, `phase5.md`.
