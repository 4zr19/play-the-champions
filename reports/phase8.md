# Phase 8: finished and packaged

1 January 2027.

- **Automatic tests:** all 204 pass: 178 quick ones, 6 with the real Tal, 20 with the other players and the chess-program connection.
- **Player files:** unchanged. Of 177 files in `models/` and `configs/` fingerprinted before Phase 7, 176 are the same. The other is `configs/engine.yaml`. That file holds only names, descriptions and file locations; one description was reworded.
- **The zip** holds the same players, checked file by file.
- **Installing** was tested on one computer, with and without the graphics card.
- Faults and eras: [KNOWN_FAULTS.md](../docs/KNOWN_FAULTS.md). Sample games: [samples](../samples).

Fingerprints (SHA-256) of the files the app plays with:

```
63a919de17ac80089cf057eaaf723ab57745bb1d7b92bd7b9330193e7eeab5fd *models/carlsen/book_train.json
46c9c4e6397c1a9b220129784fb700d9468d40abae3325ab530775e555d98775 *models/carlsen/carlsen.pt
a28f84ff82f363ee8a6464c6cd079041db9246254a6081ca81783cd4f17c1960 *models/fischer/book_train.json
cfd5a031b8f9837c98386bede8f2672236fdb9e7427286433a57ed4170940497 *models/fischer/fischer.pt
22b8f6df13f99903582e30a892e3c355a66f72bd983cbec273cab615928e9a50 *models/kasparov/book_train.json
33e758ed19bf595279516d9a67f1c6606c5bb5b605d0caa945e104af0e7a2556 *models/kasparov/kasparov.pt
bce6cd1af5f0399ac7eed33fabb7a6a2ef6193662c2740f262bf93af7bfb3569 *models/maia3-23m/maia3-23m.pt
7b2127f711c4aa7de1517f99b9df28ab27b8f159edda6ff0d8b8e7dad3d10025 *models/nezhmetdinov/book_train.json
1af0cc73b69ade9748c61d3cbe64ad24d534bd89d762535f94559c16d7935f4b *models/nezhmetdinov/nezhmetdinov.pt
7ab4fc3ae71fafb7915c3b8a437e8938b8a2fe73b7c7a2ba4ca18de92846e8d8 *models/tal/book_train.json
a004316e366cf87f8f7fce255a60af49b261f2480aa431e0c8a22c1e759948d8 *models/tal/tal.pt
```
