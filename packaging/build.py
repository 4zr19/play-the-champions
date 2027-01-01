"""Packs the app for another computer: release/Play the Champions.zip, and the launcher in this folder.

  .venv\\Scripts\\python packaging\\build.py --uv path\\to\\uv.exe

Only what playing needs goes in, chosen file by file below. Answers to the quiz, the game collection and everything used for training stay here.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
NAME = "Play the Champions"
PYTHON, CPU, GPU = "3.12", "0.2 GB and takes 1 GB of space", "2.2 GB and takes 4 GB of space"           # the sizes were measured with fresh installs
PROJECT = '''[project]
name = "styleengine"
version = "0.1.0"
description = "Chess engines that play like Tal, Nezhmetdinov, Fischer, Kasparov and Carlsen"
requires-python = ">=3.12,<3.13"
license = "AGPL-3.0-only"
dependencies = ["chess>=2.1,<3", "numpy", "pyyaml", "torch==2.16.0"]

[project.scripts]
styleengine = "styleengine.uci:main"

[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]
'''


def launcher() -> bytes:
    s = (ROOT / "packaging/launch.bat").read_text("utf-8")
    for k, v in (("@PYTHON@", PYTHON), ("@CPU@", CPU), ("@GPU@", GPU)):
        s = s.replace(k, v)
    return "\r\n".join(s.splitlines()).encode("ascii") + b"\r\n"        # Windows only finds the labels of a batch file with its own line ends


def files() -> list[str]:
    """Everything that is copied as it is."""
    out = []
    for p in yaml.safe_load((ROOT / "configs/engine.yaml").read_text("utf-8"))["personalities"].values():
        f = p.get("file") or p["weights"]
        out += [f] + ([f"{f.rsplit('/', 1)[0]}/book_train.json"] if "file" in p else [])
    for pattern in ("src/styleengine/*.py", "src/styleengine/quiz_games.json", "src/styleengine/web_files/*", "configs/*.yaml", "docs/*.md", "README.md", "samples/*.pgn", "reports/phase[3-6].md",
                    "packaging/*", "tools/stockfish-19/stockfish/**/*"):
        out += sorted(f.relative_to(ROOT).as_posix() for f in ROOT.glob(pattern) if f.is_file())
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--uv", type=Path, required=True)
    a = ap.parse_args()
    (ROOT / f"{NAME}.bat").write_bytes(launcher())
    (ROOT / "release").mkdir(exist_ok=True)
    zip_, tmp = ROOT / f"release/{NAME}.zip", ROOT / "release/unfinished.zip"
    if not a.uv.is_file():
        sys.exit("uv.exe not found")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for f in files():
            z.write(ROOT / f, f"{NAME}/{f}", zipfile.ZIP_STORED if f.endswith(".pt") else None)         # trained numbers hardly shrink
        z.write(a.uv, f"{NAME}/tools/uv/uv.exe")
        z.write(ROOT / "tools/maia3-src/LICENSE", f"{NAME}/LICENSE")
        z.writestr(f"{NAME}/pyproject.toml", PROJECT)
        z.writestr(f"{NAME}/{NAME}.bat", launcher())
        n = len(z.namelist())
    tmp.replace(zip_)
    print(f"{zip_.relative_to(ROOT)}: {n} files, {zip_.stat().st_size / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
