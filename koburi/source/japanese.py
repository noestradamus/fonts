"""Build the Japanese wght × ROND outlines from a TrueType variable font.

The two rounding endpoints share a topology. Round trims an equal physical
distance from the edges meeting at a corner and bridges them with a quadratic
curve. Sharp collapses the bridge back to the original vertex.
"""
import argparse
from array import array
from bisect import bisect_left
import math
from pathlib import Path
import struct

import numpy as np
from fontTools import subset
from fontTools.otlLib.builder import buildStatTable
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables._f_v_a_r import Axis
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.ttLib.tables._g_v_a_r import compileGlyph_, table__g_v_a_r
from fontTools.ttLib.tables.DefaultTable import DefaultTable
from fontTools.ttLib.tables.ttProgram import Program
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.varLib.models import piecewiseLinearMap, supportScalar


ROUND_TAG = "ROND"
SHARP = {ROUND_TAG: (-1.0, -1.0, 0.0)}
ROUND = {ROUND_TAG: (0.0, 1.0, 1.0)}


class Outline:
    """Index the original and implied on-curve points of a simple glyph."""

    def __init__(self, coordinates, flags, ends):
        virtual = []
        starts, controls, previous, following, end_segments = [], [], [], [], []
        first_point = 0
        for end in ends:
            indices = list(range(first_point, end + 1))
            first_point = end + 1
            ordered = []
            for i, j in zip(indices, indices[1:] + indices[:1]):
                ordered.append((i, bool(flags[i] & 1)))
                if not (flags[i] & 1 or flags[j] & 1):
                    ordered.append((len(coordinates) + len(virtual), True))
                    virtual.append((i, j))
            first_on = next(i for i, (_, on) in enumerate(ordered) if on)
            ordered = ordered[first_on:] + ordered[:first_on]
            first_segment = len(starts)
            for j, (i, on) in enumerate(ordered):
                if on:
                    starts.append(i)
                    k, next_on = ordered[(j + 1) % len(ordered)]
                    controls.append(-1 if next_on else k)
            last_segment = len(starts) - 1
            previous.extend([last_segment] + list(range(first_segment, last_segment)))
            following.extend(list(range(first_segment + 1, last_segment + 1)) + [first_segment])
            end_segments.append(last_segment)

        self.virtual = np.array(virtual, dtype=int).reshape(-1, 2)
        self.start = np.array(starts)
        self.control = np.array(controls)
        self.curves = self.control >= 0
        self.prev = np.array(previous)
        self.next = np.array(following)

        start, control, end = self.segments(coordinates)
        cosine, _, incoming, outgoing = self.turns(start, control, end)
        eligible = (cosine < math.cos(math.radians(22))) & (np.minimum(incoming, outgoing) > 1)
        # A touch point at a stroke join must remain in contact in every master.
        # E.g. the horizontal bars of 日 meet a long edge of the left stem.
        lines = np.flatnonzero(~self.curves)
        for k in np.flatnonzero(eligible):
            candidates = lines[(lines != k) & (lines != self.prev[k])]
            if not len(candidates):
                continue
            a = start[candidates]
            edge = end[candidates] - a
            relative = start[k] - a
            squares = (edge * edge).sum(axis=1)
            t = (relative * edge).sum(axis=1) / np.maximum(squares, 1e-10)
            closest = a + np.clip(t, 0, 1)[:, None] * edge
            if (((closest - start[k]) ** 2).sum(axis=1) <= 0.8 ** 2).any():
                eligible[k] = False

        self.corners = eligible
        widths = 1 + 2 * eligible.astype(int) + self.curves.astype(int)
        self.ends = (np.cumsum(widths)[end_segments] - 1).tolist()
        self.slots = np.cumsum(widths) - widths
        self.flags = array("B", [1]) * int(widths.sum())
        for i in self.slots[eligible] + 1:
            self.flags[i] = 0
        for i in (self.slots + 1 + 2 * eligible)[self.curves]:
            self.flags[i] = 0

    def segments(self, points):
        if len(self.virtual):
            implied = (points[self.virtual[:, 0]] + points[self.virtual[:, 1]]) * 0.5
            points = np.concatenate((points, implied))
        start = points[self.start]
        end = start[self.next]
        control = (start + end) * 0.5
        control[self.curves] = points[self.control[self.curves]]
        return start, control, end

    def turns(self, start, control, end):
        incoming = 2 * (end - control)[self.prev]
        outgoing = 2 * (control - start)
        incoming_length = np.linalg.norm(incoming, axis=1)
        outgoing_length = np.linalg.norm(outgoing, axis=1)
        denom = np.maximum(incoming_length * outgoing_length, 1e-9)
        cosine = np.clip((incoming * outgoing).sum(axis=1) / denom, -1, 1)
        cross = (incoming[:, 0] * outgoing[:, 1] - incoming[:, 1] * outgoing[:, 0]) / denom
        return cosine, cross, incoming_length, outgoing_length

    def endpoints(self, points, radius):
        """Return sharp and round masters, including unmodified phantom points."""
        start, control, end = self.segments(points[:-4])
        cosine, cross, incoming, outgoing = self.turns(start, control, end)
        tangent = np.sqrt((1 - cosine) / np.maximum(1 + cosine, 0.02))
        # Limit the inset at reentrant corners and cap each trim below half of
        # either edge. Short terminals and enclosed counters retain their ink.
        inset = np.minimum(radius * tangent * np.where(cross <= 0, 1, 0.60),
                           0.485 * np.minimum(incoming, outgoing))
        inset[~self.corners] = 0
        t = (inset / np.maximum(outgoing, 1e-9))[:, None]
        u = (inset[self.next] / np.maximum(incoming[self.next], 1e-9))[:, None]
        # de Casteljau subdivision keeps every shortened curved edge on its
        # source parabola, including the control of the remaining subcurve.
        derivative = 2 * (control - start)
        curvature = start - 2 * control + end
        trimmed_start = start + t * (derivative + t * curvature)
        trimmed_end = end + u * (2 * (control - end) + u * curvature)
        trimmed_control = trimmed_start + (1 - t - u) * (control - start + t * curvature)

        count = len(self.flags)
        sharp = np.empty((count + 4, 2))
        rounded = np.empty_like(sharp)
        mask = self.corners
        slots = self.slots
        sharp[slots] = start
        rounded[slots] = trimmed_end[self.prev]
        sharp[slots[mask] + 1] = rounded[slots[mask] + 1] = start[mask]
        sharp[slots[mask] + 2] = start[mask]
        rounded[slots[mask] + 2] = trimmed_start[mask]
        curve_slots = (slots + 1 + 2 * mask)[self.curves]
        sharp[curve_slots] = control[self.curves]
        rounded[curve_slots] = trimmed_control[self.curves]
        sharp[-4:] = rounded[-4:] = points[-4:]
        return np.floor(sharp + 0.5).astype(int), np.floor(rounded + 0.5).astype(int)


def samples(variations):
    breaks = {0.0}
    for var in variations:
        breaks.update(var.axes["wght"])
    return sorted(breaks)


def tent(breaks, weight):
    i = bisect_left(breaks, weight)
    return {"wght": (breaks[max(0, i - 1)], weight, breaks[min(i + 1, len(breaks) - 1)])}


def radius_at(weight, inverted_avar, upem):
    normalized = piecewiseLinearMap(weight, inverted_avar)
    user_weight = 400 + normalized * (300 if normalized < 0 else 500)
    radius = float(np.interp(user_weight, [100, 400, 700, 900], [11, 40, 64, 83]))
    return radius * upem / 1000


def to_tuples(a):
    return [tuple(row) for row in a.tolist()]


def build_glyph(font, name, inverted_avar):
    glyf = font["glyf"]
    glyph = glyf[name]
    variations = font["gvar"].variations.get(name, [])
    if glyph.numberOfContours <= 0:
        return variations

    hm, vm = font["hmtx"].metrics, font["vmtx"].metrics
    original, controls = glyf._getCoordinatesAndControls(name, hm, vm)
    base = np.asarray(list(original), dtype=float)
    design = Outline(base[:-4], controls.flags, controls.endPts)
    if not design.corners.any():
        return variations

    breaks = samples(variations)
    shifts = []
    for var in variations:
        var.calcInferredDeltas(original, controls.endPts)
        shifts.append(np.asarray(var.coordinates))
    upem = font["head"].unitsPerEm

    def at(weight):
        points = base.copy()
        for var, shift in zip(variations, shifts):
            scalar = supportScalar({"wght": weight}, var.axes)
            if scalar:
                points += scalar * shift
        sharp, rounded = design.endpoints(points, radius_at(weight, inverted_avar, upem))
        friendly = (sharp + rounded + 1) // 2
        return friendly, sharp - friendly, rounded - friendly

    default, sharp_default, round_default = at(0)
    glyph.flags = design.flags
    glyph.endPtsOfContours = design.ends
    glyph.coordinates = GlyphCoordinates(default[:-4].tolist())
    glyph.program = Program()
    glyph.program.fromBytecode(b"")
    glyf._setCoordinates(name, GlyphCoordinates(default.tolist()), hm, vm)
    coords = to_tuples(default)
    result = []

    def add(support, delta):
        if np.any(delta):
            var = TupleVariation(support, to_tuples(delta))
            var.optimize(coords, design.ends, tolerance=0.5)
            result.append(var)

    add(SHARP, sharp_default)
    add(ROUND, round_default)
    for w in breaks:
        if w == 0:
            continue
        friendly, sharp, rounded = at(w)
        axes = tent(breaks, w)
        add(axes, friendly - default)
        add({**axes, **SHARP}, sharp - sharp_default)
        add({**axes, **ROUND}, rounded - round_default)
    return result


def add_roundness_axis(font):
    roundness = Axis()
    roundness.axisTag = ROUND_TAG
    roundness.minValue, roundness.defaultValue, roundness.maxValue = 0, 50, 100
    roundness.axisNameID = font["name"].addName("Roundness")
    font["fvar"].axes.append(roundness)
    for instance in font["fvar"].instances:
        instance.coordinates[ROUND_TAG] = 50
    font["avar"].segments[ROUND_TAG] = {-1.0: -1.0, 0.0: 0.0, 1.0: 1.0}
    for tag in ("HVAR", "VVAR", "MVAR", "GDEF", "BASE"):
        if tag not in font:
            continue
        var_store = getattr(font[tag].table, "VarStore", None)
        if var_store:
            regions = var_store.VarRegionList
            regions.RegionAxisCount += 1
            for region in regions.Region:
                a = otTables.VarRegionAxis()
                a.StartCoord = a.PeakCoord = a.EndCoord = 0.0
                region.VarRegionAxis.append(a)
    buildStatTable(font, [
        {"tag": "wght", "name": "Weight", "values": [
            {"value": w, "name": label, "flags": 2 if w == 400 else 0}
            for w, label in [(100, "Thin"), (200, "ExtraLight"), (300, "Light"),
                             (400, "Regular"), (500, "Medium"), (600, "SemiBold"),
                             (700, "Bold"), (800, "ExtraBold"), (900, "Black")]]},
        {"tag": ROUND_TAG, "name": "Roundness", "values": [
            {"value": 0, "name": "Sharp"}, {"value": 50, "name": "Friendly", "flags": 2},
            {"value": 100, "name": "Round"}]},
    ])


def build(source, destination, text=None):
    font = TTFont(source, recalcTimestamp=False)
    if text is not None:
        options = subset.Options()
        options.layout_features = ["*"]
        ss = subset.Subsetter(options=options)
        ss.populate(text=text)
        ss.subset(font)
    print("Rebasing weight at Regular", flush=True)
    instantiateVariableFont(font, {"wght": (100, 400, 900)}, inplace=True, optimize=False)
    inverted_avar = {v: k for k, v in font["avar"].segments["wght"].items()}
    # Compile one glyph at a time. Retaining all expanded two-axis gvar
    # tuples at once would consume substantially more memory on a full JP font.
    order = font.getGlyphOrder()
    blocks = []
    offsets = [0]
    for i, name in enumerate(order):
        if i % 500 == 0:
            print(f"Drawing {i}/{len(order)}", flush=True)
        variations = build_glyph(font, name, inverted_avar)
        block = compileGlyph_(2, variations, 0, ["wght", ROUND_TAG], {}) if variations else b""
        blocks.append(block)
        offsets.append(offsets[-1] + len(block))
        font["gvar"].variations.pop(name, None)

    offset_bytes, flags = table__g_v_a_r.compileOffsets_(offsets)
    start = 20 + len(offset_bytes)
    header = struct.pack(">HHHHIHHI", 1, 0, 2, 0, start, len(order), flags, start)
    raw = DefaultTable("gvar")
    raw.data = b"".join([header, offset_bytes, *blocks])
    font["gvar"] = raw
    add_roundness_axis(font)
    destination.parent.mkdir(parents=True, exist_ok=True)
    font.save(destination)
    font.close()
    print(f"Saved {destination}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", dest="source", required=True, type=Path)
    parser.add_argument("--output", dest="destination", required=True, type=Path)
    parser.add_argument("--text", help="Build just the supplied text for a quick proof")
    args = parser.parse_args()
    build(args.source, args.destination, args.text)
