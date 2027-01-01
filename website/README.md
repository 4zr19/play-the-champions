# The five players in the browser (trial, 1 January 2027)

All five play inside the page, without a server. It only runs on this computer. Nothing is published.

To start it, run this in the project folder and open http://127.0.0.1:8770

    .venv\Scripts\python -m http.server 8770 --bind 127.0.0.1 --directory website

The files in `website/data` are not in git. `python scripts/web_export.py` makes them from the player files, which it only reads.

## Same moves as the originals

Positions from real games, at the tested setting:

| | Same first move | Move probability that differs | The original against itself with other rounding |
|---|---|---|---|
| Tal | 24 of 24 | under 1% | under 1% |
| Nezhmetdinov | 12 of 12 | under 1% | under 1% |
| Fischer | 12 of 12 | under 1% | under 1% |
| Kasparov | 12 of 12 | under 1% | under 1% |
| Carlsen | 12 of 12 | under 1% | under 1% |

The chess rules agreed with python-chess in all 14,330 positions compared.

## Speed on the test laptop, seconds per move

| | Nezhmetdinov | The other four |
|---|---|---|
| Browser, built-in Intel graphics, tested setting | about 19 | about 60 |
| Browser, built-in Intel graphics, quicker look | about 13 | about 12 |
| Browser, RTX 5050, tested setting | 2.3 | 7.5 |
| App, RTX 5050 | 1 to 2 | 4 to 7 |
| App, processor only | 6 | 25 |

- Chrome on Windows picks the built-in graphics. The RTX times were taken by starting Chrome with a special option, which a normal visitor will not have.
- The page times the computer first and suggests the quicker look if a move would take more than 20 seconds.
- Download: 57.5 MB that all players share, then 0.6 to 3.4 MB for each player.

## The quicker look

100 positions per player from games he was not trained on, his own move to find. "Loses 10%" means his first choice gives away at least 10% of expected score, by Stockfish.

| 500 positions | Tested setting | Quicker look | Instinct only |
|---|---|---|---|
| First choice is his real move | 65.0% | 64.6% | 58.6% |
| First choice loses 10% or more | 6.8% | 7.0% | 11.8% |
| First choice loses 20% or more | 4.0% | 4.0% | 8.8% |
| Same first choice as the tested setting | | 91.6% | 78.2% |

- Quicker look against tested setting: real moves -0.4 points [-2.6, +1.8], mistakes of 10% or more +0.2 [-0.6, +1.0]. No clear difference over all five together. For one player alone, 100 positions are too few to tell.
- Instinct only is clearly worse at both: -6.4 [-9.8, -3.2] and +5.0 [+3.0, +7.0].
- This tested first choices in single positions. Whole games at the quicker look were not tested for style, such as sacrifices or draws.

## What is missing or untested

- The Stockfish blunder guard, resigning and draw offers, clocks, and the other settings of the app.
- Phones, Macs, Firefox, Safari, AMD cards, and computers without WebGPU, where it does not run at all.
- The page speaks of a downloadable app, but has no link: the app has not been published.
- The licence question in `docs/SOURCES.md` must be settled before this goes online, because every visitor would download the player files.

`check.html`, `check_play.html`, `check_game.html` and `profile.html` are the test pages. The first two need reference files made from the originals.
