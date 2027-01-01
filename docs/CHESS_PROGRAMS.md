# Using the players in a chess program

In Cute Chess, Arena or Banksia, add `.venv\Scripts\styleengine.exe` from this folder as a UCI engine, then set **Personality** to the player you want.

In Cute Chess also set **Scale Timeouts** to 4: it gives up on an engine that needs more than 15 seconds to load, which can
happen the first time after a restart.

Loading takes about 4 to 7 seconds. With enough time on the clock a move takes, on an NVIDIA GPU, 1 second for Nezhmetdinov
and 4 to 5 seconds for the other four. On the processor alone it is about 6 and 25 seconds, and more on battery.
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
