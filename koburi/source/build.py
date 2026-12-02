"""Rebuild the desktop and web fonts from three pinned upstream font files."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
RAW = "https://raw.githubusercontent.com/"
SOURCES = {
    "allo.ttf": (
        "joshpuckett/allo/b37d6d19b638fae82d8bc000571882af2fbf0d62/fonts/variable/AlloVariable.ttf",
        "9ae1056c90ecf22e0b59a4f39d2f7fa767b68e605843fafcec508d0b367f279b",
    ),
    "mplus.ttf": (
        "google/fonts/badb95c58fccad31fa1c5c29c5dcbced87d695ec/ofl/mplus1/MPLUS1%5Bwght%5D.ttf",
        "32dab296a06c3e87841ecd2bc9912434a964ad541e22ea19f764969dae93fced",
    ),
    "noto.ttf": (
        "google/fonts/66a36c8c94b1a5d992ee4e7f392fccfe4945767c/ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf",
        "c2f3b4d463500a2ddcd3849cded1fceeb9fd6d1c32e6cbecd568453ba50fc68f",
    ),
}


def fetch(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, (path, expected) in SOURCES.items():
        target = directory / name
        if target.is_file() and sha256(target.read_bytes()).hexdigest() == expected:
            continue
        request = Request(RAW + path, headers={"User-Agent": "Koburi-font-build"})
        with urlopen(request, timeout=120) as response:
            data = response.read()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Unexpected SHA-256 for {name}")
        target.write_bytes(data)


def run(script, *args):
    subprocess.run([sys.executable, str(HERE / script), *map(str, args)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=HERE.parent / ".build")
    parser.add_argument("--output-dir", type=Path, default=HERE.parent / "fonts")
    args = parser.parse_args()
    sources = args.work / "upstream"
    fetch(sources)
    covered = args.work / "covered.ttf"
    japanese = args.work / "japanese.ttf"
    run("complete_jis.py", "--mplus", sources / "mplus.ttf", "--noto", sources / "noto.ttf", "--output", covered)
    run("japanese.py", "--input", covered, "--output", japanese)
    run("assemble.py", "--japanese", japanese, "--allo", sources / "allo.ttf", "--output-dir", args.output_dir)
    if args.output_dir.resolve() == HERE.parent / "fonts":
        run("embed_specimen.py", "--font", args.output_dir / "Koburi-Variable.woff2",
            "--output", HERE.parent / "specimen.html")
