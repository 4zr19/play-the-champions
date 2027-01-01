# Data and software sources

| What | Source | Fetched | Licence / terms | Checksum (SHA-256) |
|---|---|---|---|---|
| Lumbra's Gigabase OTB Complete, release 2026-12-01 | https://lumbrasgigabase.com (downloaded by the user) | 2026-12-27 | CC BY-NC 4.0, credit Michael Jansen | 5e518675af9ae6597b6bea8da20e63a9f94a98dc5b6a483b6cbec0094d9ad7d8 |
| PGN Mentor: Tal, Carlsen, Fischer, Kasparov | https://www.pgnmentor.com/files.html | 2026-12-27 | "available for download, completely free"; no formal licence stated | see `data/raw/pgnmentor/SHA256SUMS` |
| Stockfish 19 (Windows x86-64 universal) | https://github.com/official-stockfish/Stockfish/releases/tag/sf_19 | 2026-12-27 | GPL-3.0 | 3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7 (matches GitHub) |
| Maia-3 23M weights | https://huggingface.co/UofTCSSLab/Maia3-23M (revision 51a0145a) | 2026-12-27 | AGPL-3.0, as stated by a member of the Maia team (see below) | bce6cd1af5f0399ac7eed33fabb7a6a2ef6193662c2740f262bf93af7bfb3569 (matches Hugging Face) |
| Maia-3 code, used only to check our version | https://github.com/CSSLab/maia3 (commit 1e13597c) | 2026-12-27 | AGPL-3.0 | git commit |
| PyTorch 2.16.0+cu132 | https://download.pytorch.org/whl/cu132 | 2026-12-27 | BSD-3-Clause | via `uv.lock` |
| uv 0.14.0, sets the app up on a new computer | https://github.com/astral-sh/uv | 2026-12-27 | MIT or Apache-2.0 | official Windows build |
| python-chess 2.1.0 | https://pypi.org/project/chess/ | 2026-12-27 | GPL-3.0-or-later | via `uv.lock` |

The app contains a small choice of real games for Guess the Player (`src/styleengine/quiz_games.json`, 119 games): from Lumbra's Gigabase, CC BY-NC 4.0, credit Michael Jansen, and PGN Mentor.
That credit must stay, and those games may not be used commercially.

The game collection itself is not redistributed. Whether the trained players may be passed on is covered
under "Giving the players to other people" below. Sharing the engine must comply with GPL-3.0 (Stockfish,
python-chess) and AGPL-3.0 (Maia-3).

Everything in `models/` (`masters`, `tal`, `fischer`, `kasparov`, `carlsen`, `nezhmetdinov`) is derived from the Maia-3 weights, so we treat them as AGPL-3.0 too.

`models/masters/judge.pt` was taught by Stockfish 19's evaluations of positions from training games. It is used by Tal, Fischer, Kasparov and Carlsen to weigh the positions they calculate; Stockfish itself never chooses a move.

The piece drawings on the web page are Colin M. L. Burnett's set, as shipped with python-chess (`chess.svg`): GFDL, BSD or GPL.

## Giving the players to other people

Checked on 2027-01-01. This is a careful reading, not legal advice. The browser version sends the player files to every visitor, so putting it online is giving them away, just like a download.

**Result: the players may be shared.** Maia-3 is under AGPL-3.0, and Michael Jansen gave permission for the games.

**Permission from Michael Jansen** (Lumbra's Gigabase), by email on 2027-01-01, for this free hobby project without ads or revenue:

- The trained networks may be shared under AGPL-3.0, as long as the raw database is not embedded or passed on.
- The opening tables (about 450 to 2,400 positions per player) may be shared under the same terms.
- The 119 quiz games may be shared separately under CC BY-NC 4.0, with credit and a link to lumbrasgigabase.com.
- Conditions: credit Lumbra's Gigabase with that link. The permission covers this project and these outputs only, not the database itself. Ads, payments or other uses need a new permission.

| Part | What its terms say | Result |
|---|---|---|
| Maia-3 weights, the base of every player | The [model page](https://huggingface.co/UofTCSSLab/Maia3-23M) says "see repo for code/weights license", and the [repository](https://github.com/CSSLab/maia3) is AGPL-3.0. Asked about the Maia-2 weights, a collaborator of the team [answered](https://github.com/CSSLab/maia2/issues/22) on 2026-12-01 that Maia-3 "is licensed separately under AGPL-3.0". Direct questions in the Maia-3 repository (issues 8, 11, 12 and 28) have no answer yet. | AGPL-3.0: may be shared, with source code and credit |
| Lumbra's Gigabase, training games and opening moves | [CC BY-NC 4.0](https://lumbrasgigabase.com/en/): free with credit, not for commercial use. Nothing about AI training on the pages we could read. Its [sources page](https://lumbrasgigabase.com/en/sources/) says that for some of its older collections no reliable licence can be found. | Allowed by the permission above |
| PGN Mentor, training games and opening moves | "completely free", no formal licence | Low risk, credit it |
| Stockfish, taught the judge | GPL-3.0. Not sent to browser visitors. AGPL section 2 (the GPL has the same rule) covers a program's output only if the output itself contains the covered work; evaluations do not. | Fine |
| Piece drawings | GFDL, BSD or GPL | Fine with credit |
| The name Magnus Carlsen | [Listed](https://trademarks.justia.com/791/59/magnus-79159806.html) as a US trademark of MagnusChess AS that covers game software. Seen in search results only; current status not checked. | A separate risk, see below |

**Why permission was needed.** AGPL-3.0 lets everyone who receives the players use them for anything, also commercially, and forbids adding limits (section 10). If both sets of duties cannot be met, the work may not be passed on at all (section 12). If the Gigabase's non-commercial condition reaches the trained players, that would have been the situation here. The permission settles it for this project.

**Does it reach them?** Not settled. [Creative Commons](https://creativecommons.org/wp-content/uploads/2025/05/Using-CC-licensed-Works-for-AI-Training.pdf) says a trained model is in many cases not a derivative work of its training data, and that the law differs by country. Its most careful reading is that a model trained on non-commercial data should only be used and shared non-commercially. The opening moves in the player files come straight from the games, so they are closer to the collection than the trained numbers are.

**Training without the Gigabase is not a way out.** PGN Mentor has 76 to 97% of the games of Tal, Fischer, Kasparov and Carlsen, but only 1% of Nezhmetdinov's, and 18% of all games used. It would also mean new players, and the current ones are final.

**Needed before the browser version goes online**

1. Permission from Michael Jansen. Received on 2027-01-01, see above.
2. Nothing more from the Maia-3 team: their statement above is enough to go by. A direct confirmation would be welcome.
3. The full source code offered to visitors with a link (AGPL sections 6 and 13). The link is on the start page, and the repository is public since 2027-01-01.
4. Credits and licences on the page: Maia-3 (CSSLab, University of Toronto), Lumbra's Gigabase (Michael Jansen), PGN Mentor, Colin M. L. Burnett. Added to the start page on 2027-01-01.
5. No payments, advertising or revenue: the permission is for a free hobby project.
6. A clear line that this is an unofficial fan project, not connected to or approved by any of the players. Added to the start page on 2027-01-01. This lowers the risk around names but does not remove it. Carlsen and Kasparov are living people, and the licences above give no rights to anyone's name.

The 119 quiz games are marked as separate from the AGPL-3.0 code in `src/styleengine/quiz_games.LICENSE.txt`, in the README and under the quiz answers.
