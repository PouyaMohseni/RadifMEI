#!/usr/bin/env python3
"""Build one Radif font style from SVG glyph drawings.

Usage:
    python build_font.py <style_dir>

<style_dir> must contain:
    style.json          {"family": "Radif Engraved", "id": "RadifEngraved", "version": "0.1",
                         "designer": "...", "description": "..."}
    glyphs/<name>.svg   one SVG per glyph in spec.json (e.g. glyphs/radifRiz.svg)

Drawing convention (see README.md):
    * 1 SVG user unit = 1 font unit; 1 staff space = 250 units.
    * Normal SVG orientation (y grows downward).
    * Accidentals: (0,0) is the pitch line; draw the glyph around it.
    * Signs: position does not matter; the build moves the glyph so it sits on the
      baseline with its left edge at x=0.
    * Filled shapes and stroked shapes are both allowed: <path>, <circle>, <ellipse>,
      <rect>, <line>, <polyline>, <polygon>, <g> with transform. Strokes are expanded to
      outlines (stroke-width, stroke-linecap, stroke-linejoin are honoured) and
      everything is merged into one outline.

Outputs (in <style_dir>/dist/):
    <id>.otf, <id>.woff2           the font
    <id>_metadata.json             SMuFL font metadata (bounding boxes etc.)
    <id>.zip                       Verovio custom font (use with fontAddCustom)
    specimen.svg / specimen.png    glyph sheet + glyphs in staff context
"""

import base64
from html import escape as html_escape
import json
import math
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont

KIT = Path(__file__).resolve().parent
SPEC = json.loads((KIT / "spec.json").read_text())
SP = SPEC["staffSpace"]
UPM = SPEC["unitsPerEm"]
SVGNS = "{http://www.w3.org/2000/svg}"
METRONOME = ["E1D2", "E1D3", "E1D5", "E1D7", "E1D9", "E1E7"]  # whole, half, quarter, 8th, 16th (stems up), dot
# signs SMuFL already has and Verovio's own fonts draw (koron, sori): each style uses Leipzig's glyph, not a drawing of
# its own, so a score looks the same in any SMuFL font; the styles draw only what SMuFL lacks
SMUFL_SAME = ["E460", "E461"]
SLIDES = {"E5D0": ("brassScoop", (0, 0), (330, 290)), "E5DA": ("brassFallSmoothShort", (0, 290), (330, 0)), "E5D4": ("brassDoitShort", (0, 0), (330, 290))}  # font units, y up

# --------------------------------------------------------------------------- SVG -> outline


def parse_transform(s):
    """Return a 6-tuple affine matrix (a, b, c, d, e, f) for an SVG transform string."""
    m = (1, 0, 0, 1, 0, 0)
    if not s:
        return m
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s):
        v = [float(x) for x in re.split(r"[\s,]+", args.strip()) if x]
        if name == "translate":
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate":
            a = math.radians(v[0])
            cos, sin = math.cos(a), math.sin(a)
            t = (cos, sin, -sin, cos, 0, 0)
            if len(v) == 3:
                cx, cy = v[1], v[2]
                t = mul(mul((1, 0, 0, 1, cx, cy), t), (1, 0, 0, 1, -cx, -cy))
        elif name == "matrix":
            t = tuple(v)
        elif name == "skewX":
            t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == "skewY":
            t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            raise ValueError(f"unsupported transform {name}")
        m = mul(m, t)
    return m


def mul(m1, m2):
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def shape_to_d(el):
    tag = el.tag.replace(SVGNS, "")
    g = lambda k, dflt=0.0: float(el.get(k, dflt))
    if tag == "path":
        return el.get("d", ""), False
    if tag == "circle":
        cx, cy, r = g("cx"), g("cy"), g("r")
        return ellipse_d(cx, cy, r, r), True
    if tag == "ellipse":
        return ellipse_d(g("cx"), g("cy"), g("rx"), g("ry")), True
    if tag == "rect":
        x, y, w, h = g("x"), g("y"), g("width"), g("height")
        rx = float(el.get("rx", el.get("ry", 0)))
        ry = float(el.get("ry", el.get("rx", 0)))
        rx, ry = min(rx, w / 2), min(ry, h / 2)
        if rx == 0 and ry == 0:
            return f"M{x},{y} H{x + w} V{y + h} H{x} Z", True
        return (
            f"M{x + rx},{y} H{x + w - rx} A{rx},{ry} 0 0 1 {x + w},{y + ry} V{y + h - ry} "
            f"A{rx},{ry} 0 0 1 {x + w - rx},{y + h} H{x + rx} A{rx},{ry} 0 0 1 {x},{y + h - ry} "
            f"V{y + ry} A{rx},{ry} 0 0 1 {x + rx},{y} Z"
        ), True
    if tag == "line":
        return f"M{g('x1')},{g('y1')} L{g('x2')},{g('y2')}", False
    if tag in ("polyline", "polygon"):
        pts = [float(p) for p in re.split(r"[\s,]+", el.get("points", "").strip()) if p]
        pairs = list(zip(pts[0::2], pts[1::2]))
        d = "M" + " L".join(f"{x},{y}" for x, y in pairs)
        return d + (" Z" if tag == "polygon" else ""), tag == "polygon"
    return None, False


def ellipse_d(cx, cy, rx, ry):
    k = 0.5522847498
    return (
        f"M{cx + rx},{cy} C{cx + rx},{cy + k * ry} {cx + k * rx},{cy + ry} {cx},{cy + ry} "
        f"C{cx - k * rx},{cy + ry} {cx - rx},{cy + k * ry} {cx - rx},{cy} "
        f"C{cx - rx},{cy - k * ry} {cx - k * rx},{cy - ry} {cx},{cy - ry} "
        f"C{cx + k * rx},{cy - ry} {cx + rx},{cy - k * ry} {cx + rx},{cy} Z"
    )


CAPS = {"butt": pathops.LineCap.BUTT_CAP, "round": pathops.LineCap.ROUND_CAP, "square": pathops.LineCap.SQUARE_CAP}
JOINS = {"miter": pathops.LineJoin.MITER_JOIN, "round": pathops.LineJoin.ROUND_JOIN, "bevel": pathops.LineJoin.BEVEL_JOIN}
INHERITED = ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "fill-rule")


def style_attrs(el, inherited):
    a = dict(inherited)
    for k in INHERITED:
        if el.get(k) is not None:
            a[k] = el.get(k)
    for decl in (el.get("style") or "").split(";"):
        if ":" in decl:
            k, v = (s.strip() for s in decl.split(":", 1))
            if k in INHERITED:
                a[k] = v
    return a


def collect_paths(el, matrix, inherited, out):
    tag = el.tag.replace(SVGNS, "")
    if tag in ("defs", "title", "desc", "metadata", "text"):
        return
    m = mul(matrix, parse_transform(el.get("transform")))
    a = style_attrs(el, inherited)
    if tag in ("svg", "g"):
        for child in el:
            collect_paths(child, m, a, out)
        return
    d, closed_shape = shape_to_d(el)
    if not d:
        return
    fill = a.get("fill", "black")
    stroke = a.get("stroke", "none")
    if fill not in ("none", "transparent"):
        p = pathops.Path()
        parse_path(d, p.getPen())
        if a.get("fill-rule") == "evenodd":
            p.fillType = pathops.FillType.EVEN_ODD
        p = close_all(p)
        out.append(transformed(simplified(p), m))
    if stroke not in ("none", "transparent"):
        width = float(a.get("stroke-width", 1))
        p = pathops.Path()
        parse_path(d, p.getPen(allow_open_paths=True))
        p.stroke(
            width,
            CAPS.get(a.get("stroke-linecap", "butt"), pathops.LineCap.BUTT_CAP),
            JOINS.get(a.get("stroke-linejoin", "miter"), pathops.LineJoin.MITER_JOIN),
            float(a.get("stroke-miterlimit", 4)),
        )
        out.append(transformed(simplified(p), m))


def close_all(p):
    """Close any open contour of a filled path (SVG fills open subpaths implicitly)."""
    q = pathops.Path(fillType=p.fillType)
    pen = q.getPen()
    p.draw(_ClosingPen(pen))
    return q


class _ClosingPen:
    def __init__(self, pen):
        self.pen = pen

    def moveTo(self, pt):
        self.pen.moveTo(pt)

    def lineTo(self, pt):
        self.pen.lineTo(pt)

    def curveTo(self, *pts):
        self.pen.curveTo(*pts)

    def qCurveTo(self, *pts):
        self.pen.qCurveTo(*pts)

    def closePath(self):
        self.pen.closePath()

    def endPath(self):
        self.pen.closePath()


def simplified(p):
    p.convertConicsToQuads()
    return pathops.simplify(p, fix_winding=True)


def transformed(p, m):
    q = pathops.Path()
    p.draw(TransformPen(q.getPen(), m))
    return q


def svg_to_outline(svg_file):
    root = ET.parse(svg_file).getroot()
    parts = []
    collect_paths(root, (1, 0, 0, 1, 0, 0), {}, parts)
    if not parts:
        raise ValueError(f"{svg_file}: no drawable shapes found")
    result = pathops.Path()
    pathops.union(parts, result.getPen())
    return result


def assemble(parts, arrangement, gap):
    """Put the parts of a combined sign together: 'after' = side by side, vertically centred;
    'above' = each next part centred above the previous one. Result sits on the baseline at x=0."""
    q = pathops.Path()
    pen = q.getPen()
    x1, y1, x2, y2 = parts[0]["bounds"]
    parts[0]["outline"].draw(pen)
    for part in parts[1:]:
        bx1, by1, bx2, by2 = part["bounds"]
        if arrangement == "after":
            dx, dy = x2 + gap - bx1, (y1 + y2) / 2 - (by1 + by2) / 2
        else:
            dx, dy = (x1 + x2) / 2 - (bx1 + bx2) / 2, y2 + gap - by1
        t = transformed(part["outline"], (1, 0, 0, 1, dx, dy))
        t.draw(pen)
        tx1, ty1, tx2, ty2 = t.bounds
        x1, y1, x2, y2 = min(x1, tx1), min(y1, ty1), max(x2, tx2), max(y2, ty2)
    return rounded(transformed(q, (1, 0, 0, 1, -q.bounds[0], -q.bounds[1])))


def flip_and_place(outline, category):
    """SVG (y down) -> font (y up); place signs on the baseline at x=0."""
    flipped = transformed(outline, (1, 0, 0, -1, 0, 0))
    xmin, ymin, xmax, ymax = flipped.bounds
    dx = -xmin
    dy = -ymin if category == "sign" else 0
    placed = transformed(flipped, (1, 0, 0, 1, dx, dy))
    return placed


def rounded(p):
    q = pathops.Path()
    p.draw(_RoundPen(q.getPen()))
    return pathops.simplify(q, fix_winding=True)


class _RoundPen(_ClosingPen):
    r = staticmethod(lambda pt: (round(pt[0]), round(pt[1])))

    def moveTo(self, pt):
        self.pen.moveTo(self.r(pt))

    def lineTo(self, pt):
        self.pen.lineTo(self.r(pt))

    def curveTo(self, *pts):
        self.pen.curveTo(*[self.r(p) for p in pts])

    def qCurveTo(self, *pts):
        self.pen.qCurveTo(*[self.r(p) if p is not None else None for p in pts])


GHOST_WALL = 11  # font units


def hollow(p):
    """Outline-only version of a filled glyph: keep a thin wall just inside its edge."""
    band = pathops.Path()
    p.draw(band.getPen())
    band.stroke(2 * GHOST_WALL, pathops.LineCap.BUTT_CAP, pathops.LineJoin.MITER_JOIN, 4)
    return pathops.op(simplified(band), p, pathops.PathOp.INTERSECTION)


def svg_d(p):
    pen = SVGPathPen(None, ntos=lambda v: ("%.1f" % v).rstrip("0").rstrip("."))
    p.draw(pen)
    return pen.getCommands()


# --------------------------------------------------------------------------- font


def build(style_dir):
    style_dir = Path(style_dir).resolve()
    meta = json.loads((style_dir / "style.json").read_text())
    fid, family, version = meta["id"], meta["family"], str(meta.get("version", "0.1"))
    dist = style_dir / "dist"
    dist.mkdir(exist_ok=True)

    # School fonts: glyphs the school never wrote are filled with a hollow "ghost" of the
    # consensus style named in style.json ("ghost_from"), and every glyph's provenance is
    # recorded from style.json "sources" ({glyphName: "Hedayat 1920"}).
    ghost_dir = (style_dir / meta["ghost_from"]).resolve() if meta.get("ghost_from") else None
    school_mode = bool(meta.get("school"))
    size_lo, size_hi = (0.6, 1.6) if school_mode else (0.85, 1.15)
    sources = meta.get("sources", {})

    glyphs, problems, notes = {}, [], []
    for g in SPEC["glyphs"]:
        f = style_dir / "glyphs" / f"{g['name']}.svg"
        status = "drawn"
        if not f.exists():
            if ghost_dir and (ghost_dir / "glyphs" / f"{g['name']}.svg").exists():
                f, status = ghost_dir / "glyphs" / f"{g['name']}.svg", "ghost"
            else:
                problems.append(f"missing glyphs/{g['name']}.svg")
                continue
        outline = rounded(flip_and_place(svg_to_outline(f), g["category"]))
        if status == "ghost":
            outline = rounded(hollow(outline))
        xmin, ymin, xmax, ymax = outline.bounds
        w, h = (xmax - xmin) / SP, (ymax - ymin) / SP
        lo_w, hi_w = g["size_sp"]["w"]
        lo_h, hi_h = g["size_sp"]["h"]
        if status == "drawn" and not (lo_w * size_lo <= w <= hi_w * size_hi and lo_h * size_lo <= h <= hi_h * size_hi):
            problems.append(
                f"{g['name']}: size {w:.2f} x {h:.2f} sp outside target {lo_w}-{hi_w} x {lo_h}-{hi_h} sp"
                + (" (school mode allows 0.6x-1.6x)" if school_mode else "")
            )
        if status == "drawn" and school_mode and g["name"] not in sources:
            notes.append(f"{g['name']}: no entry in style.json 'sources'")
        provenance = "ghost: not attested in this school" if status == "ghost" else sources.get(g["name"], "")
        glyphs[g["name"]] = dict(spec=g, outline=outline, bounds=(xmin, ymin, xmax, ymax), adv=round(xmax),
                                 status=status, provenance=provenance)

    # ---- optional glyphs (spec "optional", make_book_glyphs.py): signs outside the shared set and the
    # forms of single books. A font has one only if it draws it (its own lineage); never a ghost.
    for g in SPEC.get("optional", []):
        f = style_dir / "glyphs" / f"{g['name']}.svg"
        if not f.exists():
            continue
        outline = rounded(flip_and_place(svg_to_outline(f), g["category"]))
        xmin, ymin, xmax, ymax = outline.bounds
        glyphs[g["name"]] = dict(spec=g, outline=outline, bounds=(xmin, ymin, xmax, ymax), adv=round(xmax),
                                 status="drawn", provenance=sources.get(g["name"], g.get("form", "")))

    if not glyphs:
        sys.exit("no glyphs built")

    # ---- combined signs: a combination has its own sign only in the books that print it. A font
    # draws that sign only when its style.json "sources" names the combination (the school prints
    # it); everywhere else, the consensus styles included, it is assembled from the font's own
    # parts, and a part the school never wrote is the consensus part (as a ghost)
    built_composites = []
    for c in SPEC.get("composites", []):
        f = style_dir / "glyphs" / f"{c['name']}.svg"
        spec = dict(c, category="sign")
        if f.exists() and c["name"] in sources:
            outline, status, prov = rounded(flip_and_place(svg_to_outline(f), "sign")), "drawn", sources[c["name"]]
        else:
            missing = [n for n in c["components"] if n not in glyphs]
            if missing:
                problems.append(f"{c['name']}: cannot assemble, missing {missing}")
                continue
            outline = assemble([glyphs[n] for n in c["components"]], c["arrangement"], c.get("gap", 60))
            ghosts = [n for n in c["components"] if glyphs[n]["status"] == "ghost"]
            status = "assembled"
            prov = f"assembled ({c['arrangement']}) from " + " + ".join(c["components"]) + (f"; ghost parts: {ghosts}" if ghosts else "")
        xmin, ymin, xmax, ymax = outline.bounds
        glyphs[c["name"]] = dict(spec=spec, outline=outline, bounds=(xmin, ymin, xmax, ymax), adv=round(xmax),
                                 status=status, provenance=prov)
        built_composites.append(c)

    # ---- metronome marks: the note and dot of a tempo mark (𝅗𝅥. = 60). Verovio draws them as text in this font,
    # and text fonts have no half note: SMuFL's metronome glyphs, as Leipzig (SIL OFL 1.1) draws them
    text_glyphs = {}
    vrv = Path(__import__("verovio").__file__).parent / "data"
    boxes = {g.get("c"): g for g in ET.parse(vrv / "Leipzig.xml").getroot()}
    for code in METRONOME + SMUFL_SAME:
        b = boxes[code]
        p = pathops.Path()
        parse_path(ET.parse(vrv / "Leipzig" / f"{code}.xml").getroot()[0].get("d"), p.getPen())  # font units, y up
        xmin, ymin, xmax, ymax = p.bounds
        text_glyphs[b.get("n")] = dict(spec={"name": b.get("n"), "codepoint": f"U+{code}", "existing_smufl": True,
                                             "gloss": "metronome mark" if code in METRONOME else b.get("n"), "semantic_id": ""},
                                       outline=p, bounds=(xmin, ymin, xmax, ymax), adv=int(b.get("h-a-x")),
                                       status="leipzig", provenance="Leipzig (metronome mark)" if code in METRONOME else "Leipzig (SMuFL's own glyph)")
    # a slide up into a note (SMuFL brassScoop), a fall off it (brassFallSmoothShort) and a rise off it (brassDoitShort),
    # drawn beside the head: the straight strokes Massoudieh 1985 prints (Verovio's own fonts have none of them)
    for code, (name, (x0, y0), (x1, y1)) in SLIDES.items():
        dx, dy = x1 - x0, y1 - y0
        ln = (dx * dx + dy * dy) ** 0.5
        nx, ny = -dy / ln * 17, dx / ln * 17  # half the stroke's width
        p = pathops.Path()
        pen = p.getPen()
        pen.moveTo((x0 + nx, y0 + ny)); pen.lineTo((x1 + nx, y1 + ny)); pen.lineTo((x1 - nx, y1 - ny)); pen.lineTo((x0 - nx, y0 - ny))
        pen.closePath()
        p = rounded(transformed(p, (1, 0, 0, 1, -p.bounds[0], -p.bounds[1])))
        xmin, ymin, xmax, ymax = p.bounds
        text_glyphs[name] = dict(spec={"name": name, "codepoint": f"U+{code}", "existing_smufl": True, "gloss": name,
                                       "semantic_id": ""},
                                 outline=p, bounds=(xmin, ymin, xmax, ymax), adv=round(xmax), status="drawn", provenance="straight stroke")
    # the wavy slide into a note (Mehrani 2001's wavy line before the note: [scoop wavy]), along the scoop's own rise:
    # one outline, the wave offset to each side by half the stroke
    import math as _m
    x0, y0, x1, y1 = 0, 0, 360, 290; dx, dy = x1 - x0, y1 - y0; ln = (dx * dx + dy * dy) ** 0.5; ux, uy = dx / ln, dy / ln
    N, A, W = 80, 40, 17
    pts = [(x0 + dx * k / N - uy * A * _m.sin(k / N * 2 * _m.pi * 2.5), y0 + dy * k / N + ux * A * _m.sin(k / N * 2 * _m.pi * 2.5)) for k in range(N + 1)]
    left, right = [], []
    for k, (px, py) in enumerate(pts):
        ax, ay = pts[max(0, k - 1)]; bx, by = pts[min(N, k + 1)]
        tx, ty = bx - ax, by - ay; tl = (tx * tx + ty * ty) ** 0.5 or 1; nx, ny = -ty / tl * W, tx / tl * W
        left.append((px + nx, py + ny)); right.append((px - nx, py - ny))
    p = pathops.Path(); pen = p.getPen(); ring = left + right[::-1]
    pen.moveTo(ring[0])
    for q in ring[1:]: pen.lineTo(q)
    pen.closePath()
    p = pathops.simplify(p)
    p = rounded(transformed(p, (1, 0, 0, 1, -p.bounds[0], -p.bounds[1])))
    xmin, ymin, xmax, ymax = p.bounds
    text_glyphs["radifScoopMowj"] = dict(spec={"name": "radifScoopMowj", "codepoint": "U+F600", "existing_smufl": False, "gloss": "wavy slide into the note",
                                               "semantic_id": ""}, outline=p, bounds=(xmin, ymin, xmax, ymax), adv=round(xmax), status="drawn", provenance="wavy stroke")
    specimen_glyphs = dict(glyphs)
    glyphs.update(text_glyphs)

    # ---- OTF (CFF)
    order = [".notdef", "space"] + list(glyphs)
    cmap = {0x20: "space"}
    charstrings, metrics = {}, {}
    pen = T2CharStringPen(500, None)
    charstrings[".notdef"] = pen.getCharString()
    metrics[".notdef"] = (500, 0)
    pen = T2CharStringPen(250, None)
    charstrings["space"] = pen.getCharString()
    metrics["space"] = (250, 0)
    for name, gd in glyphs.items():
        cp = int(gd["spec"]["codepoint"][2:], 16)
        cmap[cp] = name
        pen = T2CharStringPen(gd["adv"], None)
        gd["outline"].draw(pen)
        charstrings[name] = pen.getCharString()
        metrics[name] = (gd["adv"], round(gd["bounds"][0]))

    fb = FontBuilder(UPM, isTTF=False)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    ps = fid
    fb.setupCFF(ps, {"FullName": family, "FamilyName": family, "Weight": "Regular"}, charstrings, {})
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=1000, descent=-1000)
    fb.setupNameTable(
        {
            "familyName": family,
            "styleName": "Regular",
            "uniqueFontIdentifier": f"{fid}-{version}",
            "fullName": family,
            "psName": ps,
            "version": f"Version {version}",
            "designer": meta.get("designer", ""),
            "description": meta.get("description", ""),
            "licenseDescription": "SIL Open Font License 1.1",
        }
    )
    fb.setupOS2(sTypoAscender=1000, sTypoDescender=-1000, usWinAscent=1100, usWinDescent=1100)
    fb.setupPost()
    otf = dist / f"{fid}.otf"
    fb.save(str(otf))
    if built_composites:  # typing the parts in a row gives the combined sign wherever text is shaped
        from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
        fea = "languagesystem DFLT dflt;\nfeature liga {\n" + "".join(
            f"  sub {' '.join(c['components'])} by {c['name']};\n" for c in built_composites) + "} liga;\n"
        tt = TTFont(str(otf))
        addOpenTypeFeaturesFromString(tt, fea)
        tt.save(str(otf))
    tt = TTFont(str(otf))
    tt.flavor = "woff2"
    woff2 = dist / f"{fid}.woff2"
    tt.save(str(woff2))

    # ---- SMuFL metadata
    smufl = {
        "fontName": family,
        "fontVersion": float(version) if re.fullmatch(r"\d+(\.\d+)?", version) else version,
        "engravingDefaults": {},
        "glyphAdvanceWidths": {},
        "glyphBBoxes": {},
        "optionalGlyphs": {},
        "ligatures": {c["name"]: {"codepoint": c["codepoint"], "componentGlyphs": c["components"], "description": c["gloss"]}
                      for c in built_composites},
        "radif": {"school": meta.get("school"), "glyphs": {}},
    }
    for name, gd in glyphs.items():
        xmin, ymin, xmax, ymax = gd["bounds"]
        smufl["radif"]["glyphs"][name] = {"status": gd["status"], "source": gd["provenance"]}
        smufl["glyphAdvanceWidths"][name] = round(gd["adv"] / SP, 3)
        smufl["glyphBBoxes"][name] = {
            "bBoxNE": [round(xmax / SP, 3), round(ymax / SP, 3)],
            "bBoxSW": [round(xmin / SP, 3), round(ymin / SP, 3)],
        }
        if not gd["spec"].get("existing_smufl") and "components" not in gd["spec"]:
            smufl["optionalGlyphs"][name] = {
                "codepoint": gd["spec"]["codepoint"],
                "description": gd["spec"]["gloss"],
                "classes": ["radif"],
            }
    (dist / f"{fid}_metadata.json").write_text(json.dumps(smufl, indent=2, ensure_ascii=False))

    # ---- Verovio custom font zip
    bb = [f'<?xml version="1.0" encoding="UTF-8"?>', f'<bounding-boxes font-family="{fid}" units-per-em="{UPM}">']
    with zipfile.ZipFile(dist / f"{fid}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name, gd in glyphs.items():
            code = gd["spec"]["codepoint"][2:].upper()
            xmin, ymin, xmax, ymax = gd["bounds"]
            bb.append(
                f'  <g c="{code}" x="{xmin:.1f}" y="{ymin:.1f}" w="{xmax - xmin:.1f}" h="{ymax - ymin:.1f}" '
                f'h-a-x="{gd["adv"]}" n="{name}" />'
            )
            z.writestr(f"{fid}/{code}.xml", f'<g id="{code}"><path transform="scale(1,-1)" d="{svg_d(gd["outline"])}" /></g>')
        bb.append("</bounding-boxes>")
        z.writestr(f"{fid}.xml", "\n".join(bb))
        b64 = base64.b64encode(woff2.read_bytes()).decode()
        z.writestr(
            f"{fid}.css",
            "@font-face {\n"
            f"    font-family: '{fid}';\n"
            f"    src: url(data:application/font-woff2;charset=utf-8;base64,{b64}) format('woff2');\n"
            "    font-weight: normal;\n    font-style: normal;\n}\n",
        )

    # ---- specimen
    write_specimen(style_dir, meta, specimen_glyphs)

    report = {
        "built": {n: gd["status"] for n, gd in glyphs.items()},
        "problems": problems,
        "notes": notes,
    }
    print(json.dumps(report, indent=2))
    return report


# --------------------------------------------------------------------------- specimen

def write_specimen(style_dir, meta, glyphs):
    """Two panels: a large glyph table, and each glyph in staff context at real size."""
    dist = style_dir / "dist"
    cell, scale = 240, 0.32  # px per cell; px per font unit in the table
    cols = 6
    rows = math.ceil(len(glyphs) / cols)
    table_h = rows * (cell + 40)
    staff_scale = 0.14  # px per font unit in staff panel (staff space = 35 px)
    staff_h = 300
    W = cols * cell
    H = 70 + table_h + staff_h + 40
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="white"/>',
        f'<text x="16" y="34" font-family="Helvetica" font-size="22" font-weight="bold">{meta["family"]}</text>',
        f'<text x="16" y="58" font-family="Helvetica" font-size="13" fill="#555">{meta.get("description", "")[:150]}</text>',
    ]
    for i, (name, gd) in enumerate(glyphs.items()):
        r, c = divmod(i, cols)
        x0, y0 = c * cell, 70 + r * (cell + 40)
        out.append(f'<rect x="{x0 + 6}" y="{y0 + 6}" width="{cell - 12}" height="{cell - 12}" fill="none" stroke="#ddd"/>')
        xmin, ymin, xmax, ymax = gd["bounds"]
        cx = x0 + cell / 2 - (xmin + xmax) / 2 * scale
        base = y0 + cell / 2 + (ymin + ymax) / 2 * scale
        # staff-space ruler: one staff space bar
        out.append(f'<rect x="{x0 + 12}" y="{y0 + cell - 22}" width="{SP * scale}" height="3" fill="#c33"/>')
        out.append(
            f'<path transform="translate({cx:.1f},{base:.1f}) scale({scale},{-scale})" d="{svg_d(gd["outline"])}"/>'
        )
        tag = gd.get("provenance", "")
        colour = "#b00" if gd.get("status") == "ghost" else "#0a6a3a"
        out.append(f'<text x="{x0 + 10}" y="{y0 + cell + 12}" font-family="Helvetica" font-size="12">{name}</text>')
        if tag:
            out.append(f'<text x="{x0 + 10}" y="{y0 + 22}" font-family="Helvetica" font-size="11" fill="{colour}">{html_escape(tag[:38])}</text>')
        out.append(
            f'<text x="{x0 + 10}" y="{y0 + cell + 27}" font-family="Helvetica" font-size="11" fill="#777">'
            f'{gd["spec"]["codepoint"]}  {gd["spec"]["semantic_id"]}  {(xmax - xmin) / SP:.2f}×{(ymax - ymin) / SP:.2f} sp</text>'
        )
    # staff panel
    ss = SP * staff_scale
    sy = 70 + table_h + 130
    out.append(f'<text x="16" y="{sy - 105}" font-family="Helvetica" font-size="13" fill="#555">In context at real proportions (staff space = {ss:.0f}px): accidentals before the note, signs above the staff</text>')
    for k in range(5):
        out.append(f'<line x1="10" x2="{W - 10}" y1="{sy + k * ss:.1f}" y2="{sy + k * ss:.1f}" stroke="black" stroke-width="1.2"/>')
    step = (W - 40) / len(glyphs)
    for i, (name, gd) in enumerate(glyphs.items()):
        nx = 30 + i * step + step * 0.45
        ny = sy + 2 * ss  # B4, middle line
        rx, ry = 148 * staff_scale, 105 * staff_scale
        xmin, ymin, xmax, ymax = gd["bounds"]
        if gd["spec"]["category"] == "instaff":
            # in-staff signs (repeat signs) stand in the staff in place of notes, centred on the middle line
            out.append(f'<path transform="translate({nx:.1f},{ny:.1f}) scale({staff_scale},{-staff_scale})" d="{svg_d(gd["outline"])}"/>')
            continue
        out.append(f'<ellipse cx="{nx + rx:.1f}" cy="{ny:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" transform="rotate(-20 {nx + rx:.1f} {ny:.1f})"/>')
        out.append(f'<line x1="{nx + 0.8:.1f}" x2="{nx + 0.8:.1f}" y1="{ny + 2:.1f}" y2="{ny + 3.5 * ss:.1f}" stroke="black" stroke-width="1.6"/>')
        if gd["spec"]["category"] == "accidental":
            gx = nx - (xmax - xmin + 50) * staff_scale
            out.append(f'<path transform="translate({gx:.1f},{ny:.1f}) scale({staff_scale},{-staff_scale})" d="{svg_d(gd["outline"])}"/>')
        else:
            gx = nx + rx - (xmin + xmax) / 2 * staff_scale
            gy = sy - 0.6 * ss
            out.append(f'<path transform="translate({gx:.1f},{gy:.1f}) scale({staff_scale},{-staff_scale})" d="{svg_d(gd["outline"])}"/>')
    out.append("</svg>")
    svg = dist / "specimen.svg"
    svg.write_text("\n".join(out))
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-o", str(dist / "specimen.png"), str(svg)], check=False)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(sys.argv[1])
