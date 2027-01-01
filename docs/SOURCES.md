# Data and software sources

| What | Source | Fetched | Licence / terms | Checksum (SHA-256) |
|---|---|---|---|---|
| Lumbra's Gigabase OTB Complete, release 2026-12-01 | https://lumbrasgigabase.com (downloaded by the user) | 2026-12-27 | CC BY-NC 4.0, credit Michael Jansen | 5e518675af9ae6597b6bea8da20e63a9f94a98dc5b6a483b6cbec0094d9ad7d8 |
| PGN Mentor: Tal, Carlsen, Fischer, Kasparov | https://www.pgnmentor.com/files.html | 2026-12-27 | "available for download, completely free"; no formal licence stated | see `data/raw/pgnmentor/SHA256SUMS` |
| Stockfish 19 (Windows x86-64 universal) | https://github.com/official-stockfish/Stockfish/releases/tag/sf_19 | 2026-12-27 | GPL-3.0 | 3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7 (matches GitHub) |
| Maia-3 23M weights | https://huggingface.co/UofTCSSLab/Maia3-23M (revision 51a0145a) | 2026-12-27 | AGPL-3.0 | bce6cd1af5f0399ac7eed33fabb7a6a2ef6193662c2740f262bf93af7bfb3569 (matches Hugging Face) |
| Maia-3 code, used only to check our version | https://github.com/CSSLab/maia3 (commit 1e13597c) | 2026-12-27 | AGPL-3.0 | git commit |
| PyTorch 2.16.0+cu132 | https://download.pytorch.org/whl/cu132 | 2026-12-27 | BSD-3-Clause | via `uv.lock` |
| uv 0.14.0, sets the app up on a new computer | https://github.com/astral-sh/uv | 2026-12-27 | MIT or Apache-2.0 | official Windows build |
| python-chess 2.1.0 | https://pypi.org/project/chess/ | 2026-12-27 | GPL-3.0-or-later | via `uv.lock` |

The app contains a small choice of real games for Guess the Player (`src/styleengine/quiz_games.json`, 119 games): from Lumbra's Gigabase, CC BY-NC 4.0, credit Michael Jansen, and PGN Mentor.
That credit must stay, and those games may not be used commercially.

The game collection itself is not redistributed. Sharing trained weights would need a check of the
non-commercial condition; sharing the engine must comply with GPL-3.0 (Stockfish,
python-chess) and AGPL-3.0 (Maia-3).

Everything in `models/` (`masters`, `tal`, `fischer`, `kasparov`, `carlsen`, `nezhmetdinov`) is derived from the Maia-3 weights, so AGPL-3.0 applies to them too.

`models/masters/judge.pt` was taught by Stockfish 19's evaluations of positions from training games. It is used by Tal, Fischer, Kasparov and Carlsen to weigh the positions they calculate; Stockfish itself never chooses a move.

The piece drawings on the web page are Colin M. L. Burnett's set, as shipped with python-chess (`chess.svg`): GFDL, BSD or GPL.
