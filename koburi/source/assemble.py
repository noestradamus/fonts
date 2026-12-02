"""Combine the Japanese masters and Allo's text cut into one OpenType family."""

import argparse
from copy import copy
from itertools import chain
from pathlib import Path
import struct

from fontTools.fontBuilder import FontBuilder
from fontTools.merge import layout  # Registers OpenType lookup index remapping.
from fontTools.misc.fixedTools import floatToFixedToFloat
from fontTools.otlLib.builder import buildStatTable
from fontTools.ttLib import TTFont
from fontTools.ttLib.scaleUpem import scale_upem
from fontTools.ttLib.tables import otTables as ot
from fontTools.ttLib.tables._g_v_a_r import compileGlyph_, table__g_v_a_r
from fontTools.ttLib.tables.DefaultTable import DefaultTable
from fontTools.ttLib.tables.TupleVariation import compileSharedTuples
from fontTools.varLib import varStore  # Registers variation index remapping.
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.varLib.models import piecewiseLinearMap

AXES = ["wght", "ROND"]
WEIGHTS = ["Thin", "ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold", "Black"]


def read_latin(path, target):
    # Declare the final names before decompilation so all layout/composite
    # references read the same disjoint glyph namespace.
    font = TTFont(path, recalcTimestamp=False)
    font.setGlyphOrder(["allo." + name for name in font.getGlyphOrder()])
    instantiateVariableFont(font, {"opsz": 14}, inplace=True, optimize=False)
    scale_upem(font, target["head"].unitsPerEm)
    assert [a.axisTag for a in font["fvar"].axes] == AXES
    # Each design has its own avar progression between named weights.
    # Align the Latin masters' peak and support coordinates to Japanese avar.
    src = font["avar"].segments["wght"]
    dst = target["avar"].segments["wght"]
    inverse = {y: x for x, y in src.items()}

    def convert(value):
        return floatToFixedToFloat(piecewiseLinearMap(piecewiseLinearMap(value, inverse), dst), 14)

    for var_list in font["gvar"].variations.values():
        for var in var_list:
            if "wght" in var.axes:
                var.axes["wght"] = tuple(convert(n) for n in var.axes["wght"])
    for tag in ["GDEF", "HVAR"]:
        for region in font[tag].table.VarStore.VarRegionList.Region:
            axis = region.VarRegionAxis[0]
            axis.StartCoord = convert(axis.StartCoord)
            axis.PeakCoord = convert(axis.PeakCoord)
            axis.EndCoord = convert(axis.EndCoord)
    return font


def append_store(dest, extra):
    """Return the outer index offset after appending disjoint variation data."""
    assert dest.VarRegionList.RegionAxisCount == extra.VarRegionList.RegionAxisCount == len(AXES)
    offset = len(dest.VarData)
    regions = dest.VarRegionList.Region
    base = len(regions)
    for data in extra.VarData:
        data.VarRegionIndex = [i + base for i in data.VarRegionIndex]
    regions.extend(extra.VarRegionList.Region)
    dest.VarRegionList.RegionCount = len(regions)
    dest.VarData.extend(extra.VarData)
    dest.VarDataCount = len(dest.VarData)
    return offset


def combine_gdef(japanese, latin):
    j, l = japanese["GDEF"].table, latin["GDEF"].table
    offset = append_store(j.VarStore, l.VarStore) << 16
    indices = set()
    for tag in ["GDEF", "GPOS"]:
        latin[tag].table.collect_device_varidxes(indices)
    mapping = {i: i + offset for i in indices if i != ot.NO_VARIATION_INDEX}
    for tag in ["GDEF", "GPOS"]:
        latin[tag].table.remap_device_varidxes(mapping)
    assert not j.MarkAttachClassDef and not l.MarkAttachClassDef
    assert not j.AttachList and not l.AttachList and not j.LigCaretList
    j.GlyphClassDef.classDefs.update(l.GlyphClassDef.classDefs)
    j.LigCaretList = l.LigCaretList
    marks = j.MarkGlyphSetsDef.Coverage
    mark_offset = len(marks)
    marks.extend(l.MarkGlyphSetsDef.Coverage)
    j.MarkGlyphSetsDef.MarkSetCount = len(marks)
    for tag in ["GSUB", "GPOS"]:
        for lookup in latin[tag].table.LookupList.Lookup:
            if lookup.LookupFlag & 0x10:
                lookup.MarkFilteringSet += mark_offset


def language(script, tag):
    named = {r.LangSysTag: r.LangSys for r in script.LangSysRecord}
    return named.get(tag, script.DefaultLangSys)


def merge_layout(japanese, latin, tag):
    """Keep both scripts' feature ordering, contextual lookups and JP rvrn."""
    j, l = japanese[tag].table, latin[tag].table
    offset = len(j.LookupList.Lookup)
    renumber = {n: n + offset for n in range(len(l.LookupList.Lookup))}
    l.LookupList.mapLookups(renumber)
    l.FeatureList.mapLookups(renumber)
    j.LookupList.Lookup.extend(l.LookupList.Lookup)
    j.LookupList.LookupCount = len(j.LookupList.Lookup)
    source_features = [t.FeatureList.FeatureRecord for t in [j, l]]
    scripts = [{r.ScriptTag: r.Script for r in t.ScriptList.ScriptRecord} for t in [j, l]]
    merged_features = {}
    jp_to_features = {}

    def combined_language(j_lang, l_lang):
        grouped = {}
        for side, lang in enumerate([j_lang, l_lang]):
            if lang is None:
                continue
            assert lang.ReqFeatureIndex == 0xFFFF
            for idx in lang.FeatureIndex:
                record = source_features[side][idx]
                grouped.setdefault(record.FeatureTag, [None, None])[side] = idx
        lang = ot.LangSys()
        lang.ReqFeatureIndex = 0xFFFF
        lang.LookupOrder = None
        lang.FeatureIndex = []
        for feature_tag, indices in sorted(grouped.items()):
            key = (feature_tag, *indices)
            if key not in merged_features:
                parts = [fs[i].Feature for fs, i in zip(source_features, indices) if i is not None]
                record = ot.FeatureRecord()
                record.FeatureTag = feature_tag
                record.Feature = copy(parts[-1])
                record.Feature.LookupListIndex = [i for p in parts for i in p.LookupListIndex]
                record.Feature.LookupCount = len(record.Feature.LookupListIndex)
                merged_features[key] = record
            if indices[0] is not None:
                jp_to_features.setdefault(indices[0], set()).add(key)
            lang.FeatureIndex.append(key)
        lang.FeatureCount = len(lang.FeatureIndex)
        return lang

    records = []
    for script_tag in sorted(set(scripts[0]) | set(scripts[1])):
        js, ls = [s.get(script_tag, s["DFLT"]) for s in scripts]
        r = ot.ScriptRecord()
        r.ScriptTag = script_tag
        r.Script = ot.Script()
        r.Script.DefaultLangSys = combined_language(js.DefaultLangSys, ls.DefaultLangSys)
        r.Script.LangSysRecord = []
        for lang_tag in sorted({n.LangSysTag for s in [js, ls] for n in s.LangSysRecord}):
            n = ot.LangSysRecord()
            n.LangSysTag = lang_tag
            n.LangSys = combined_language(language(js, lang_tag), language(ls, lang_tag))
            r.Script.LangSysRecord.append(n)
        r.Script.LangSysCount = len(r.Script.LangSysRecord)
        records.append(r)
    keys = sorted(merged_features, key=lambda k: (k[0], *(i if i is not None else -1 for i in k[1:])))
    ids = {k: i for i, k in enumerate(keys)}
    j.FeatureList.FeatureRecord = [merged_features[k] for k in keys]
    j.FeatureList.FeatureCount = len(keys)
    j.ScriptList.ScriptRecord = records
    j.ScriptList.ScriptCount = len(records)
    j.ScriptList.mapFeatures(ids)
    for r in getattr(getattr(j, "FeatureVariations", None), "FeatureVariationRecord", []):
        replacements = []
        for old in r.FeatureTableSubstitution.SubstitutionRecord:
            for key in sorted(jp_to_features[old.FeatureIndex], key=ids.get):
                assert key[2] is None  # Only the Japanese rvrn feature varies.
                new = copy(old)
                new.FeatureIndex = ids[key]
                replacements.append(new)
        r.FeatureTableSubstitution.SubstitutionRecord = replacements
        r.FeatureTableSubstitution.SubstitutionCount = len(replacements)


def join_gvar(font, latin, old_count):
    # Preserve the already-compiled CJK variations and their shared tuple
    # indices. Re-expanding thousands of glyphs here would needlessly cost RAM.
    raw = font.reader["gvar"]
    version, axes, count, tuples_start, glyphs, flags, data_start = struct.unpack_from(">IHHIHHI", raw)
    assert version == 0x10000 and axes == len(AXES) and glyphs == old_count
    offsets = list(table__g_v_a_r.decompileOffsets_(raw[20:], flags & 1, glyphs))
    stride = 2 * axes
    shared = [raw[pos:pos + stride] for pos in range(tuples_start, tuples_start + count * stride, stride)]
    latin_vars = latin["gvar"].variations
    for coords in compileSharedTuples(AXES, chain.from_iterable(latin_vars.values())):
        if coords not in shared and len(shared) < 4096:
            shared.append(coords)
    indices = {coords: i for i, coords in enumerate(shared)}
    chunks = [raw[data_start:data_start + offsets[-1]]]
    for name in latin.getGlyphOrder():
        variations = latin_vars.get(name, [])
        chunk = compileGlyph_(2, variations, 0, AXES, indices) if variations else b""
        chunks.append(chunk)
        offsets.append(offsets[-1] + len(chunk))
    packed, fmt = table__g_v_a_r.compileOffsets_(offsets)
    tuples_start = 20 + len(packed)
    data_start = tuples_start + len(shared) * stride
    hdr = struct.pack(">IHHIHHI", version, axes, len(shared), tuples_start, len(offsets)-1, fmt, data_start)
    result = DefaultTable("gvar")
    result.data = b"".join([hdr, packed, *shared, *chunks])
    return result


def setup_names(font, latin):
    builder = FontBuilder(font=font)
    directory = Path(__file__).resolve().parents[1] / "licenses"
    notices = [(directory / name).read_text(encoding="utf-8") for name in
               ["Allo-OFL.txt", "MPLUS-OFL.txt", "Noto-OFL.txt"]]
    copyright_text = "\n".join(["Copyright 2026 Koburi contributors",
                                *(part.split("\n\n", 1)[0].strip() for part in notices)])
    license_text = notices[0][notices[0].index("SIL OPEN FONT LICENSE Version"):].strip()
    builder.setupNameTable({
        "copyright": copyright_text,
        "familyName": "Koburi", "styleName": "Regular", "uniqueFontIdentifier": "0.100;KBRI;Koburi-Regular",
        "fullName": "Koburi Regular", "psName": "Koburi-Regular", "version": "Version 0.100",
        "typographicFamily": "Koburi", "typographicSubfamily": "Regular",
        "description": "An independent variable typeface for Japanese and Latin text.",
        "licenseDescription": license_text,
        "licenseInfoURL": "https://openfontlicense.org", 25: "Koburi",
    })
    font["head"].fontRevision = 0.1
    font["OS/2"].achVendID = "KBRI"
    font["OS/2"].usWeightClass = 400
    font["OS/2"].fsSelection = (font["OS/2"].fsSelection | 0x40) & ~0x21
    for axis, name in zip(font["fvar"].axes, ["Weight", "Roundness"]):
        axis.axisNameID = font["name"].addName(name)
    from fontTools.ttLib.tables._f_v_a_r import NamedInstance
    font["fvar"].instances = []
    for i, label in enumerate(WEIGHTS, 1):
        instance = NamedInstance()
        instance.subfamilyNameID = font["name"].addName(label)
        instance.postscriptNameID = font["name"].addName("Koburi-" + label)
        instance.coordinates = {"wght": i * 100, "ROND": 50}
        font["fvar"].instances.append(instance)
    buildStatTable(font, [
        dict(tag="wght", name="Weight", values=[dict(value=i*100, name=n, flags=2 if i==4 else 0)
                                                for i, n in enumerate(WEIGHTS, 1)]),
        dict(tag="ROND", name="Roundness", values=[dict(value=v, name=n, flags=2 if v==50 else 0)
                                                   for v, n in [(0,"Sharp"),(50,"Friendly"),(100,"Round")]]),
    ])
    # Stylistic set and character variant menus refer to private Allo name IDs.
    for record in latin["GSUB"].table.FeatureList.FeatureRecord:
        params = record.Feature.FeatureParams
        if not params:
            continue
        for key, old in vars(params).items():
            if "NameID" in key and old:
                label = latin["name"].getDebugName(old)
                assert label, (key, old)
                setattr(params, key, font["name"].addName(label))


def assemble(japanese_path, latin_path, output_dir):
    font = TTFont(japanese_path, recalcTimestamp=False, recalcBBoxes=False)
    assert [(a.axisTag, a.defaultValue) for a in font["fvar"].axes] == [("wght",400),("ROND",50)]
    latin = read_latin(latin_path, font)
    original = list(font.getGlyphOrder())
    extra = latin.getGlyphOrder()
    assert set(extra).isdisjoint(original)
    gvar = join_gvar(font, latin, len(original))
    jp_map = font.getBestCmap()
    latin_map = latin.getBestCmap()
    # Preserve the Japanese fullwidth substitution even when a Latin glyph
    # supplies its normal-width counterpart in the combined family.
    normal_to_latin = {jp_map[u]: name for u, name in latin_map.items() if u in jp_map}
    gs = font["GSUB"].table
    for r in gs.FeatureList.FeatureRecord:
        if r.FeatureTag == "fwid":
            for i in r.Feature.LookupListIndex:
                for subtable in gs.LookupList.Lookup[i].SubTable:
                    subtable.mapping.update({normal_to_latin[n]: w for n, w in list(subtable.mapping.items())
                                             if n in normal_to_latin})
    setup_names(font, latin)
    combine_gdef(font, latin)
    for tag in ["GSUB","GPOS"]:
        merge_layout(font, latin, tag)
    hv, lv = font["HVAR"].table, latin["HVAR"].table
    offset = append_store(hv.VarStore, lv.VarStore) << 16
    assert hv.LsbMap is None and hv.RsbMap is None and lv.LsbMap is None and lv.RsbMap is None
    hv.AdvWidthMap.mapping.update({n: (lv.AdvWidthMap.mapping[n] + offset if lv.AdvWidthMap.mapping[n] != ot.NO_VARIATION_INDEX
                                    else ot.NO_VARIATION_INDEX) for n in extra})
    vv = font["VVAR"].table
    zero = next((i<<16) + k for i, block in enumerate(vv.VarStore.VarData)
                for k, item in enumerate(block.Item) if not any(item))
    vv.AdvHeightMap.mapping.update(dict.fromkeys(extra, zero))
    assert vv.TsbMap is vv.BsbMap is vv.VOrgMap is None
    glyf = font["glyf"]
    vm = font["vmtx"].metrics
    hm = font["hmtx"].metrics
    upem = font["head"].unitsPerEm
    for name in extra:
        g = latin["glyf"][name]
        glyf.glyphs[name] = g
        vm[name] = (upem, font["OS/2"].sTypoAscender - getattr(g, "yMax", 0))
        hm[name] = latin["hmtx"][name]
    # Updates to the order must follow all old-GID keyed decompilation.
    cmap = {**jp_map, **latin_map}
    font.setGlyphOrder(original + extra)
    font["gvar"] = gvar
    FontBuilder(font=font).setupCharacterMap(cmap)
    if "post" in font:
        font["post"].formatType = 3.0
    for key in ["xMin","yMin","xMax","yMax"]:
        choose = min if key.endswith("Min") else max
        setattr(font["head"], key, choose(getattr(font["head"],key), getattr(latin["head"],key)))
    # Complete maxp/hhea/vhea fields after combining fonts. This does not
    # touch the compiled variations.
    font.recalcBBoxes = True
    font["head"].modified = 3878928000  # 2026-12-01 00:00:00 UTC, OpenType epoch
    font["OS/2"].recalcUnicodeRanges(font)
    font["OS/2"].recalcCodePageRanges(font)
    font["OS/2"].recalcAvgCharWidth(font)
    output_dir.mkdir(parents=True, exist_ok=True)
    ttf = output_dir / "Koburi-Variable.ttf"
    font.save(ttf)
    print(f"Wrote {ttf}", flush=True)
    # Reopen to copy the compiled tables and keep peak memory predictable.
    font.close()
    with TTFont(ttf, recalcTimestamp=False) as web:
        web.flavor = "woff2"
        web.save(output_dir / "Koburi-Variable.woff2")
    print(f"Wrote {output_dir / 'Koburi-Variable.woff2'}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--japanese", type=Path, required=True)
    parser.add_argument("--allo", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    assemble(args.japanese, args.allo, args.output_dir)
