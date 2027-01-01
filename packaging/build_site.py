"""Puts together the folder that goes online: release/site.

  .venv\\Scripts\\python packaging\\build_site.py

Only what a visitor needs goes in, chosen by name below; the test pages and their answers stay here. It publishes nothing.
"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE, OUT = ROOT / "website", ROOT / "release/site"
PLAYERS = ("tal", "nezhmetdinov", "fischer", "kasparov", "carlsen")
FILES = ["index.html", "play.css", "play.js", "engine/chess.js", "engine/net.js", "engine/player.js", "data/board.css", "data/players.json"]
FILES += [f"data/{k}.{x}" for k in ("base", *PLAYERS) for x in ("bin", "json")]
FILES += [f"data/pieces/{c}{k}.svg" for c in "wb" for k in "KQRBNP"]
MOST = 100 * 2 ** 20                                          # GitHub takes no larger file


def main():
    missing = [f for f in FILES if not (SITE / f).is_file()]
    if missing:
        raise SystemExit(f"Missing: {', '.join(missing)}. Run scripts/web_export.py first.")
    if OUT.exists():
        shutil.rmtree(OUT)
    for f in FILES:
        (OUT / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SITE / f, OUT / f)
    shutil.copyfile(ROOT / "LICENSE", OUT / "LICENSE.txt")
    (OUT / ".nojekyll").touch()                                # GitHub serves the files as they are
    sizes = {p.relative_to(OUT).as_posix(): p.stat().st_size for p in OUT.rglob("*") if p.is_file()}
    assert max(sizes.values()) < MOST, max(sizes, key=sizes.get)
    print(f"release/site: {len(sizes)} files, {sum(sizes.values()) / 1e6:.1f} MB, largest {max(sizes, key=sizes.get)} with {max(sizes.values()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
