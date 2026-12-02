"""Bundle the WOFF2 with its type tester for local, offline preview."""
import argparse
from base64 import b64encode
from pathlib import Path


def embed(font: Path, output: Path):
    template = Path(__file__).with_name('specimen.template.html').read_text('utf-8')
    marker = './fonts/Koburi-Variable.woff2'
    if template.count(marker) != 1:
        raise ValueError('Expected one WOFF2 source in the specimen template')
    payload = 'data:font/woff2;base64,' + b64encode(font.read_bytes()).decode('ascii')
    output.write_text(template.replace(marker, payload), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--font', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    embed(**vars(parser.parse_args()))
