# Phase 7: rules of the blind test

Written on 1 January 2027, before the first answer. They will not be changed afterwards.

## What is asked

| Round | Question | How many | Right by guessing |
|---|---|---|---|
| 1 | Two games: which one did the champion really play? | 10, two per player | 50% |
| 2 | One game: which of the five champions is it? | 10, one real and one engine game per player | 20% |
| 3, if wanted | Play a hidden opponent, then guess who he was | as many as you like | 20% |

## How the games are chosen

- By chance, by the program. The choice is stored in `data/processed/blind/secret.json` and is never printed; the person who wrote the test has not seen it either.
- Real games: from his chosen years, and only games nothing was trained or tuned on. No online games and none against computers.
- Engine games: the full test games of the versions now in use (Phase 6; Nezhmetdinov Phase 5).
- All games last 25 to 60 moves. Games that end in checkmate or by threefold repetition are left out: real masters rarely play on that long, so the ending would give it away.
- The two games of a pair have the same colour, the same result for the champion, and differ by at most 8 moves in length. **So the test is about the moves, not about results or length.**

## How it is counted

- A game you already knew does not count.
- **Round 1:** 8 or more right out of 10 means you can tell the engine from the real player (guessing does that 5% of the time). 7 or fewer means no difference was shown. It does **not** prove there is none: ten questions only reveal large differences.
- **Round 2:** 5 or more right out of 10 means you recognise the champions (guessing: 3%). If you recognise real games but not the engine's, the style is missing. If you recognise neither, the question was too hard to judge the engine by.
- **Round 3** is reported separately. Each opponent is drawn anew, so the last one tells nothing about the next. The answer is shown after every game, which can teach you something; that is why it does not count towards rounds 1 and 2.
- All results are reported, good or bad. The test is not repeated until it looks better.

## Known weaknesses

- One person, twenty questions.
- The opponents differ too: people in the real games, nameless-master engines in the others. A clue may come from the opponent's moves.
- Round 2 shows a short description of each champion, because that is fairer to someone who does not know their games by heart. It mentions their openings, which the engines copy from a book.

## Added later: the purpose changed

Everything above is as it was written before the first answer. This part was added on 1 January 2027.

- The person taking the test does not know these players well, and asked for it to be **just for fun**. That was at 12:20, five minutes after the twentieth answer was saved and before round 3 was played. Nobody had written up a result by then, but the answers page had already shown the score.
- So the result is informal. It decides no gate, changes no setting and holds nothing up, even if round 3 is never played. The limits above (8 of 10, 5 of 10) are no longer used to judge the engine.
- It is now called "Guess the Player". All three rounds, all five players and the twenty answers were kept.
- New: optional hints, style cards, the moves that show a player's style after the last question, and new sets of questions. The first twenty were answered without any of these, apart from the short descriptions in round 2. Later sets are kept apart from the first.
