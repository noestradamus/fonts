# Building Koburi

From the Koburi directory, use Python 3.13 in a virtual environment.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r source/requirements.txt
.venv/bin/python source/build.py
```

The first build downloads three pinned Open Font License source files and checks their SHA-256 hashes. Later builds can reuse the verified copies under `.build/upstream/`. Pass `--work PATH` to put the inputs and intermediates elsewhere. The finished TrueType and WOFF2 files go in `fonts/`. With the default output directory, the build also refreshes `specimen.html` from `source/specimen.template.html` and embeds the webfont for offline use.

## Editing the design

- `complete_jis.py` fills the missing JIS X 0208 kanji and kana from Japanese regional Noto drawings. It maps their weight changes onto the M PLUS weight curve and imports available vertical alternates.
- `japanese.py` identifies corner tangents on the original curves and builds compatible sharp, friendly and round masters. Edit `radius_at` to change terminal softness by weight. The `--text` option builds a subset for fast design proofs.
- `assemble.py` brings in Allo's Latin text cut at optical size 14 and scales it to the 1,000-unit Japanese em. It preserves variable advances, contextual substitutions, mark positioning and Japanese vertical forms. The combined font shares the Japanese weight curve. Latin master locations are aligned to its normalized coordinates.

The default is weight 400 and roundness 50. Named weight instances run from Thin to Black. Upstream copyright notices and licenses are in `../licenses/` relative to this file.
