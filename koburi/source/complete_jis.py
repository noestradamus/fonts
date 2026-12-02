"""Add missing Japanese characters to the M PLUS 1 source before rounding.

Uses the Japanese regional Noto outlines and vertical alternates. Both pinned
upstreams share a 1,000-unit em, 880-unit vertical origin, and a weight range
of 100–900 anchored at Thin. Their normalized weight curves differ.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from fontTools.misc.roundTools import otRound
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.ttLib.tables.ttProgram import Program
from fontTools.varLib.models import piecewiseLinearMap, supportScalar


def jis_kanji():
    """Decode the two kanji levels from JIS X 0208's 94-column grid."""
    chars = set()
    for row in range(16, 85):
        for column in range(1, 95):
            try:
                ch = bytes((0xA0 + row, 0xA0 + column)).decode('euc_jp')
            except UnicodeDecodeError:
                continue
            chars.add(ord(ch))
    assert len(chars) == 6355
    return chars


def vertical_tables(font, tag):
    gsub = font['GSUB'].table
    indices = {index for record in gsub.FeatureList.FeatureRecord
               if record.FeatureTag == tag for index in record.Feature.LookupListIndex}
    return [sub.mapping for index in sorted(indices)
            for sub in gsub.LookupList.Lookup[index].SubTable]


def harmonized_variations(font, base, name):
    # A piecewise-linear hat at every breakpoint reproduces the donor's weight
    # response in M PLUS' normalized weight space, including its regular cut.
    source_map = font['avar'].segments['wght']
    target_map = base['avar'].segments['wght']
    breaks = sorted(k for k in source_map.keys() | target_map.keys() if k >= 0)
    positions = [piecewiseLinearMap(k, target_map) for k in breaks]
    source = font['gvar'].variations[name]
    if not source:
        return []
    if len(source) != 1 or source[0].axes != {'wght': (0.0, 1.0, 1.0)}:
        raise ValueError(f'Unexpected donor master structure in {name}')
    deltas = source[0].coordinates
    result = []
    for i in range(1, len(breaks)):
        factor = supportScalar({'wght': piecewiseLinearMap(breaks[i], source_map)}, source[0].axes)
        coords = [None if item is None else (otRound(item[0] * factor), otRound(item[1] * factor))
                  for item in deltas]
        support = (positions[i - 1], positions[i], positions[min(i + 1, len(breaks) - 1)])
        result.append(TupleVariation({'wght': support}, coords))
    return result


def complete(mplus, noto, output):
    base = TTFont(mplus, recalcTimestamp=False)
    donor = TTFont(noto, recalcTimestamp=False)
    assert base['head'].unitsPerEm == donor['head'].unitsPerEm == 1000
    targets = jis_kanji() | set(range(0x3041, 0x3097)) | set(range(0x3099, 0x3100))
    targets.update(range(0x31F0, 0x3200))
    targets.update(range(0xFF61, 0xFFA0))  # halfwidth punctuation, kana and marks
    targets.add(0xFFE5)  # full-width yen sign
    source_cmap = donor.getBestCmap()
    missing = sorted(targets - base.getBestCmap().keys())
    names = {source_cmap[cp]: f'koburi.u{cp:04X}' for cp in missing}
    for tag in ('vert', 'vrt2'):
        maps = vertical_tables(donor, tag)
        dest = vertical_tables(base, tag)[0]
        for cp in missing:
            origin = destination = source_cmap[cp]
            for mapping in maps:
                destination = mapping.get(destination, destination)
            if origin != destination:
                alt = names.setdefault(destination, names[origin] + '.vert')
                dest[names[origin]] = alt

    variations = base['gvar'].variations
    order = list(base.getGlyphOrder())
    for original, new in names.items():
        glyph = deepcopy(donor['glyf'][original])
        if glyph.isComposite():
            raise ValueError(f'Unexpected composite glyph {original}')
        glyph.program = Program()
        glyph.program.fromBytecode(b'')
        base['glyf'][new] = glyph
        order.append(new)
        for tag in ('hmtx', 'vmtx'):
            metrics = donor[tag][original]
            assert metrics[0] in ((500, 1000) if tag == 'hmtx' else (1000,)), (tag, original, metrics)
            base[tag][new] = metrics
        for tag, key in (('HVAR', 'AdvWidthMap'), ('VVAR', 'AdvHeightMap')):
            # All imported advances are constant across the weight range.
            mapping = getattr(base[tag].table, key).mapping
            mapping[new] = mapping['uni65E5']
        variations[new] = harmonized_variations(donor, base, original)
    base.setGlyphOrder(order)
    for cmap in base['cmap'].tables:
        if cmap.isUnicode() and cmap.format in (4, 12):
            cmap.cmap.update({cp: names[source_cmap[cp]] for cp in missing
                              if cp <= 0xFFFF or cmap.format == 12})
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    base.save(output)
    print(f'Added {len(missing)} Japanese characters and {len(names) - len(missing)} vertical forms.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('mplus', 'noto', 'output'):
        parser.add_argument('--' + arg, type=Path, required=True)
    complete(**vars(parser.parse_args()))
