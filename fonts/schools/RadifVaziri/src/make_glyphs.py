#!/usr/bin/env python3
"""Generate the Radif Vaziri glyph SVGs.

Usage:  python src/make_glyphs.py      (writes ../glyphs/*.svg and src/frames.json)

Method. Each glyph that follows a Vaziri founding edition is traced in the pixel frame of
its source scan: the outline nodes below are edge positions read from the scan at a 50%
ink threshold (src/runs.py, src/binmap.py, src/fit_ring.py), then cleaned up (noise and
blotches dropped, edges straightened or smoothed). A frame (scale, origin) maps scan
pixels to font units; frames.json keeps it so src/compare.py can overlay the outline on the
scan. The three glyphs taken from later school editions (dorrab, eshareh types 3 and 4)
are drawn directly in font units from measured proportions and fitted to a
representative scan for the comparison sheet.

Outline helper: `spline(nodes)` draws a closed curve through the nodes. A node is (x, y)
for a smooth point or (x, y, "c") for a corner. Smooth points get tangents parallel to the
chord of their neighbours; handles are a third of each segment. Booleans (union,
difference) are done with skia-pathops, so every SVG holds one clean path.

Coordinates: SVG units = font units, y grows downward, 1 staff space = 250 units.
"""

import json
import math
from pathlib import Path

import pathops
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.svgLib.path import parse_path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "glyphs"
FRAMES = {}


# ----------------------------------------------------------------------------- geometry
def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def mul(a, k):
    return (a[0] * k, a[1] * k)


def unit(v):
    l = math.hypot(*v) or 1.0
    return (v[0] / l, v[1] / l)


def fmt(p):
    return f"{p[0]:.2f},{p[1]:.2f}"


def spline(nodes, frame=None):
    """Closed curve through nodes; (x, y) smooth, (x, y, 'c') corner. Returns an SVG d string."""
    pts = [frame(n[0], n[1]) if frame else (n[0], n[1]) for n in nodes]
    corner = [len(n) > 2 and n[2] == "c" for n in nodes]
    n = len(pts)

    def tangent(i):
        return unit(sub(pts[(i + 1) % n], pts[(i - 1) % n]))

    d = [f"M{fmt(pts[0])}"]
    for i in range(n):
        j = (i + 1) % n
        a, b = pts[i], pts[j]
        L = math.hypot(*sub(b, a))
        h1 = add(a, mul(sub(b, a), 1 / 3)) if corner[i] else add(a, mul(tangent(i), L / 3))
        h2 = sub(b, mul(sub(b, a), 1 / 3)) if corner[j] else sub(b, mul(tangent(j), L / 3))
        d.append(f"C{fmt(h1)} {fmt(h2)} {fmt(b)}")
    return " ".join(d) + " Z"


def poly(points, frame=None):
    pts = [frame(*p) if frame else p for p in points]
    return "M" + " L".join(fmt(p) for p in pts) + " Z"


def ellipse(cx, cy, rx, ry, rot=0.0):
    """Ellipse as four cubic arcs, rotated by `rot` degrees (clockwise on screen)."""
    k = 0.5522847498
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))

    def T(x, y):
        return (cx + x * c - y * s, cy + x * s + y * c)

    q = [
        (T(rx, 0), T(rx, k * ry), T(k * rx, ry), T(0, ry)),
        (T(0, ry), T(-k * rx, ry), T(-rx, k * ry), T(-rx, 0)),
        (T(-rx, 0), T(-rx, -k * ry), T(-k * rx, -ry), T(0, -ry)),
        (T(0, -ry), T(k * rx, -ry), T(rx, -k * ry), T(rx, 0)),
    ]
    d = [f"M{fmt(q[0][0])}"] + [f"C{fmt(a)} {fmt(b)} {fmt(c_)}" for _, a, b, c_ in q]
    return " ".join(d) + " Z"


def frame(s, ox, oy):
    """Map source-scan pixels to font units: scale s, scan point (ox, oy) -> (0, 0)."""
    return lambda x, y: ((x - ox) * s, (y - oy) * s)


# ----------------------------------------------------------------------------- pathops
def P(d):
    p = pathops.Path()
    parse_path(d, p.getPen())
    return pathops.simplify(p, fix_winding=True)


def union(*paths):
    out = pathops.Path()
    pathops.union(list(paths), out.getPen())
    return out


def minus(a, *bs):
    for b in bs:
        a = pathops.op(a, b, pathops.PathOp.DIFFERENCE)
    return a


def stroked(d, width, cap="round"):
    """Monoline pen stroke along an open centre-line (round or butt caps, round joins)."""
    p = pathops.Path()
    parse_path(d, p.getPen(allow_open_paths=True))
    p.stroke(width, pathops.LineCap.ROUND_CAP if cap == "round" else pathops.LineCap.BUTT_CAP,
             pathops.LineJoin.ROUND_JOIN, 4)
    p.convertConicsToQuads()
    return pathops.simplify(p, fix_winding=True)


def tapered(a, b, wa, wb, cap_a="h", cap_b="h"):
    """Straight stroke a->b, width wa at a and wb at b; ends cut horizontally ('h'),
    vertically ('v') or square to the stroke ('p')."""
    t = unit(sub(b, a))
    nrm = (t[1], -t[0])

    def ends(p, w, cap):
        l, r = add(p, mul(nrm, w / 2)), sub(p, mul(nrm, w / 2))
        if cap == "p":
            return l, r
        cut = (1.0, 0.0) if cap == "h" else (0.0, 1.0)

        def hit(q):
            den = t[0] * cut[1] - t[1] * cut[0]
            k = ((p[0] - q[0]) * cut[1] - (p[1] - q[1]) * cut[0]) / den
            return add(q, mul(t, k))
        return hit(l), hit(r)

    la, ra = ends(a, wa, cap_a)
    lb, rb = ends(b, wb, cap_b)
    return poly([la, lb, rb, ra])


def to_d(path):
    pen = SVGPathPen(None, ntos=lambda v: ("%.1f" % v).rstrip("0").rstrip("."))
    path.draw(pen)
    return pen.getCommands()


def write(name, path, note, fr=None, scan=None):
    x0, y0, x1, y1 = path.bounds
    pad = 40
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - pad:.0f} {y0 - pad:.0f} '
        f'{x1 - x0 + 2 * pad:.0f} {y1 - y0 + 2 * pad:.0f}">\n'
        f"  <!-- Radif Vaziri: {name}. {note} Generated by src/make_glyphs.py; edit that, not this. -->\n"
        f'  <path d="{to_d(path)}" fill="black"/>\n</svg>\n'
    )
    (OUT / f"{name}.svg").write_text(svg)
    FRAMES[name] = {"scan": scan, "frame": fr, "bounds": [round(v, 1) for v in (x0, y0, x1, y1)]}


# ----------------------------------------------------------------------------- glyphs
# --- koron: Vaziri 1922 (school convention). Heavy pennant whose top is flush with the stem
# top; small counter split by a thin tongue that runs from the stem to the flag's middle;
# long thin stem. Pitch line (y = 0) = the flag tip / tongue (scan row 20.2).
def koron():
    s, ox, oy = 12.8, 14.7, 20.2
    F = frame(s, ox, oy)
    outer = spline([
        (14.75, 12.0, "c"), (15.2, 9.9), (16.6, 9.55), (19.8, 10.5), (23.5, 11.95), (28.5, 13.95),
        (32.5, 15.6), (35.6, 17.2), (37.9, 18.75), (38.75, 20.1), (38.2, 21.5), (36.4, 23.0),
        (33.4, 24.9), (30.6, 26.2), (27.0, 27.55), (23.6, 28.9), (20.4, 30.05), (18.3, 31.1),
        (17.0, 32.6, "c"), (16.95, 50.0), (16.7, 52.5), (15.95, 53.15), (15.2, 52.5),
        (15.0, 50.0), (14.75, 32.6, "c"),
    ], F)
    counter = spline([
        (17.0, 14.85, "c"), (19.6, 15.3), (22.6, 16.25), (25.6, 17.45), (28.0, 18.9), (29.15, 20.25),
        (28.0, 21.45), (25.4, 22.7), (22.4, 24.05), (19.6, 25.25), (17.0, 25.95, "c"),
    ], F)
    tongue = spline([
        (16.5, 19.5, "c"), (21.0, 19.75), (26.0, 20.25, "c"), (21.0, 20.85), (16.5, 21.05, "c"),
    ], F)
    write("accidentalKoron", union(minus(P(outer), P(counter)), P(tongue)),
          "Vaziri 1922 (school convention).", [s, ox, oy], "vaziri-1922_ds_kr.jpg")


# --- sori: Vaziri 1922. Two long thin parallel stems (the right one set slightly higher)
# crossed by a heavy '>' whose arms start as pen blobs left of the left stem and meet in a
# blunt point right of the right stem. Pitch line = the point of the '>' (row 33.6).
def sori():
    s, ox, oy = 11.5, 8.5, 33.6
    F = frame(s, ox, oy)
    # two straight arms, heaviest at their pen-blob starts on the left, meeting in a rounded
    # pen point that reaches the scan's tip (x = 30)
    meet, w0, w1 = (27.75, 33.6), 5.9, 4.5
    up_a, lo_a = (11.2, 24.75), (11.2, 42.55)
    arms = union(P(tapered(F(*up_a), F(*meet), w0 * s, w1 * s, "p", "p")),
                 P(tapered(F(*lo_a), F(*meet), w0 * s, w1 * s, "p", "p")),
                 P(ellipse(*F(*up_a), w0 * s / 2, w0 * s / 2)), P(ellipse(*F(*lo_a), w0 * s / 2, w0 * s / 2)),
                 P(ellipse(*F(*meet), w1 * s / 2, w1 * s / 2)))
    chevron = to_d(arms)

    def stem(x, top, bot, w=1.95):
        return spline([
            (x - w / 2, top + 0.9, "c"), (x - w / 2 + 0.25, top + 0.15), (x + 0.15, top - 0.05),
            (x + w / 2, top + 0.6, "c"), (x + w / 2 - 0.05, bot - 0.8, "c"), (x + 0.1, bot + 0.1),
            (x - w / 2, bot - 0.6, "c"),
        ], F)

    write("accidentalSori", union(P(chevron), P(stem(15.3, 4.5, 63.4)), P(stem(23.5, 2.7, 62.5))),
          "Vaziri 1922 (school convention).", [s, ox, oy], "vaziri-1922_ds_sr.jpg")


# --- rast and chap: Vaziri 1922. Pen-made and not mirror images: rast is a lambda-like
# stroke (a straight trunk from the apex, continuing as the right leg, with the left leg
# branching off at mid-height); chap is a check-like V whose heavy left stroke runs down
# into a short vertical trunk and whose lighter right arm joins it two-thirds of the way down.
# Same scale for both.
RS = 8.78


def mezrab_rast():
    F = frame(RS, 13.5, 14.4)
    outline = spline([
        (25.0, 14.45), (26.6, 15.3), (28.4, 17.4), (29.6, 20.5), (30.6, 24.0), (31.6, 28.0),
        (33.2, 33.0), (34.6, 36.8), (35.9, 40.6), (36.45, 43.2), (35.8, 45.2), (34.4, 45.7),
        (32.9, 45.1), (32.2, 43.2), (31.0, 40.3), (29.7, 37.0), (28.5, 33.8), (27.5, 31.6),
        (26.4, 30.0), (25.55, 29.5, "c"), (24.4, 30.2), (23.1, 31.7), (22.4, 34.2), (21.5, 37.0),
        (20.4, 39.6), (19.2, 41.8), (18.3, 43.9), (17.2, 45.7), (15.9, 46.45), (14.5, 45.6),
        (13.7, 43.6), (14.1, 40.5), (15.3, 37.3), (17.0, 34.4), (18.9, 31.6), (20.6, 29.4),
        (22.0, 27.4), (22.45, 24.5), (22.5, 20.5), (22.7, 17.0), (23.5, 15.2),
    ], F)
    write("radifMezrabRast", P(outline), "Vaziri 1922 (school convention).",
          [RS, 13.5, 14.4], "vaziri-1922_ds_dw.jpg")


def mezrab_chap():
    F = frame(RS, 8.6, 5.6)
    outline = spline([
        (11.9, 5.55), (13.6, 6.7), (14.7, 9.8), (16.9, 15.8), (19.0, 21.8), (20.3, 25.3),
        (21.2, 26.45, "c"), (22.0, 24.4), (23.7, 20.2), (25.4, 14.6), (26.7, 10.3), (28.3, 7.5),
        (30.1, 6.65), (31.35, 7.7), (31.6, 10.7), (30.6, 14.6), (28.6, 19.6), (26.1, 23.9),
        (23.6, 28.0), (22.5, 31.2), (22.3, 34.2), (21.4, 36.8), (20.1, 38.4), (19.0, 38.75),
        (17.7, 37.0), (16.8, 33.4), (16.2, 29.6), (14.0, 23.0), (11.1, 15.6), (9.0, 11.4),
        (9.1, 8.3), (10.4, 6.3),
    ], F)
    write("radifMezrabChap", P(outline), "Vaziri 1922 (school convention).",
          [RS, 8.6, 5.6], "vaziri-1922_ds_up.jpg")


# --- riz: Vaziri 1922. A bold slab-serif T: heavy top bar with long serifs dropping from
# both ends, a straight stem with small brackets, and a bracketed foot serif.
def riz():
    s, ox, oy = 6.5, 8.0, 8.6
    F = frame(s, ox, oy)
    outline = spline([
        (8.25, 10.0, "c"), (8.7, 8.95), (10.0, 8.65), (30.0, 8.6, "c"), (50.2, 8.75), (51.35, 9.6),
        (51.5, 11.0, "c"), (51.35, 16.0), (50.9, 21.0), (50.4, 25.6), (49.5, 27.7), (47.9, 28.55),
        (46.4, 28.0), (45.7, 25.4), (45.2, 21.8), (44.1, 19.2), (41.8, 17.1), (38.8, 15.85),
        (36.5, 16.0), (34.9, 17.4), (34.0, 20.0), (33.8, 26.0, "c"), (33.8, 36.5), (34.4, 40.4),
        (35.9, 42.8), (38.4, 44.2), (41.9, 44.95), (43.7, 45.9), (44.35, 48.4), (43.8, 50.6),
        (42.0, 51.55), (36.0, 51.75, "c"), (23.0, 51.75, "c"), (17.0, 51.55), (15.2, 50.6),
        (14.45, 48.6), (15.0, 46.3), (16.7, 45.0), (20.1, 44.2), (23.3, 42.9), (24.8, 40.4),
        (25.8, 36.5), (25.8, 26.0, "c"), (25.6, 20.0), (24.7, 17.4), (23.0, 16.0), (20.8, 15.9),
        (18.2, 16.75), (15.8, 18.5), (14.2, 20.8), (13.4, 23.6), (12.8, 26.4), (11.3, 27.95),
        (9.7, 27.6), (8.8, 25.6), (8.45, 21.0), (8.3, 15.5),
    ], F)
    write("radifRiz", P(outline), "Vaziri 1922 (school convention).", [s, ox, oy], "vaziri-1922_ds_rz.jpg")


# --- tekiyeh: Vaziri 1933 (school convention). Not the bold ring of later editions: a pen
# figure with a looped, triangular body and two short ears on top, made by two diagonals
# that cross above the loop (like a small fish standing on its head).
def tekiyeh():
    s, ox, oy = 17.4, 5.0, 3.4
    F = frame(s, ox, oy)

    def c(x, y):
        return fmt(F(x, y))

    w_main, w_loop = 2.95 * s, 2.6 * s
    diag = f"M{c(15.9, 4.95)} L{c(7.2, 14.4)}"                      # top-right ear -> loop corner
    loop = (f"M{c(7.2, 14.4)} C{c(6.4, 15.3)} {c(6.9, 15.6)} {c(8.2, 15.35)} "   # rounded corner
            f"L{c(15.3, 13.75)} C{c(17.2, 13.3)} {c(17.9, 12.6)} {c(17.75, 11.2)} "  # bottom, corner
            f"C{c(17.6, 10.1)} {c(16.6, 9.4)} {c(15.4, 8.7)} L{c(8.45, 4.95)}")   # right side -> left ear
    write("radifTekiyeh", union(stroked(diag, w_main), stroked(loop, w_loop)),
          "Vaziri 1933 (school convention).", [s, ox, oy], "vaziri-1933_ds_tk.jpg")


# --- naleh: Vaziri 1922 (school convention). A heavy ring like the letter he (h, from
# naleh): thick at top and bottom, thin at the sides, the oval leaning slightly right, and a
# small counter that is wider than tall and sits a little left of centre.
# Ellipses from image moments (src/fit_ring.py): outer centre (26.66, 21.27), semi-axes
# 11.03 x 8.69, axis 10.6 deg from vertical; counter centre (26.03, 21.39), 4.75 x 3.64, 15 deg.
def naleh():
    s, ox, oy = 10.0, 15.0, 9.0
    F = frame(s, ox, oy)
    cx, cy = F(26.66, 21.27)
    outer = ellipse(cx, cy, 8.75 * s, 11.0 * s, 10.6)
    kx, ky = F(25.95, 21.35)
    counter = ellipse(kx, ky, 4.85 * s, 3.7 * s, 15.0)
    write("radifNaleh", minus(P(outer), P(counter)), "Vaziri 1922 (school convention).",
          [s, ox, oy], "vaziri-1922_ds_na.jpg")


# --- malesh: Vaziri 1933 (school convention, 1933a). An italic pen 'B': slanted stem with a
# foot that kicks out to the lower left, a narrow upper bowl with a slit-like counter and a
# fuller lower bowl with a triangular counter. Heavy: the strong member of the pair.
def malesh():
    s, ox, oy = 8.5, 0.0, 3.9
    F = frame(s, ox, oy)
    outer = spline([
        (15.6, 3.9), (18.6, 4.6), (21.6, 7.0), (23.4, 10.0), (23.45, 13.0), (22.0, 15.8),
        (19.8, 18.4), (18.6, 21.0), (18.9, 24.1), (19.8, 27.5), (20.0, 30.6), (19.0, 33.5),
        (16.6, 35.7), (12.6, 37.6), (6.6, 38.8), (2.8, 39.1), (0.3, 38.3), (-0.7, 36.6),
        (0.0, 34.8), (2.7, 30.0), (4.9, 24.6), (6.3, 19.5), (8.3, 14.6), (10.8, 9.6), (13.3, 5.2),
    ], F)
    upper = spline([
        (16.6, 10.45, "c"), (17.55, 11.9), (17.3, 14.0), (15.0, 15.85, "c"), (14.15, 14.3), (14.8, 12.1),
    ], F)
    lower = spline([
        (11.15, 25.2, "c"), (12.5, 26.5), (13.8, 27.9), (14.75, 29.5), (14.3, 31.0), (12.7, 31.85),
        (9.5, 31.85), (8.2, 30.7), (8.1, 29.0), (8.8, 27.6), (9.9, 26.2),
    ], F)
    write("radifMalesh", minus(P(outer), P(upper), P(lower)), "Vaziri 1933a (school convention).",
          [s, ox, oy], "vaziri-1933_ds_maa.jpg")


# --- dorrab: school editions (Ebrahimi & Samadpour 1998, Mehrani 2001, Ghafouri 2004; 3 of
# the 8 school editions that notate dorrab, the largest group). Two chevrons of almost equal
# width stacked on one axis: a short V inside the upper chevron closes a diamond-shaped
# counter under its apex and runs into a stem that carries the lower chevron. Legs taper to
# the feet, apices are pointed, as in the three editions.
def dorrab():
    # Dorrab as the books draw it (Ghafouri 2004, Mehrani 2001, Ebrahimi & Samadpour 1998): a small
    # rhombus; its two upper sides run on as arms, down to the level of the rhombus' lower point;
    # from that point two legs, each about twice a side, spread down.
    cx, a, h = 125.0, 62.0, 90.0
    T, L, R, B = (cx, 10.0), (cx - a, 10 + h), (cx + a, 10 + h), (cx, 10 + 2 * h)
    AL, AR = (cx - 2 * a, 10 + 2 * h), (cx + 2 * a, 10 + 2 * h)
    FL, FR = (cx - 96.0, 382.0), (cx + 96.0, 382.0)
    w_apex, w_mid, w_foot = 37.0, 31.0, 23.0
    arms = union(P(tapered(T, AL, w_apex, w_foot)), P(tapered(T, AR, w_apex, w_foot)))
    vee = union(P(tapered(L, B, w_mid, w_mid, "p", "p")), P(tapered(R, B, w_mid, w_mid, "p", "p")),
                P(ellipse(B[0], B[1], w_mid / 2 + 2, w_mid / 2 + 2)))
    legs = union(P(tapered(B, FL, w_apex, w_foot)), P(tapered(B, FR, w_apex, w_foot)))
    blunt = P(poly([(cx - 60, T[1] - 40), (cx + 60, T[1] - 40), (cx + 60, T[1] - 14), (cx - 60, T[1] - 14)]))
    glyph = minus(union(arms, vee, legs), blunt)
    write("radifDorrab", glyph, "School editions: Ebrahimi & Samadpour 1998, Mehrani 2001, Ghafouri 2004.",
          None, "ghafouri-2004_ds_db.jpg")


# --- eshareh type 3 (be bala o payin): Nariman 2008, the only school edition that notates
# it: a thin circle with a solid dot at its centre. Dot = 0.39 of the circle's diameter.
def eshare_bala_o_payin():
    R, wall, r_dot = 115.0, 22.0, 45.0
    ring = minus(P(ellipse(0, 0, R, R)), P(ellipse(0, 0, R - wall, R - wall)))
    write("radifEshareBeBalaOPayin", union(ring, P(ellipse(0, 0, r_dot, r_dot))),
          "School edition: Nariman 2008.", None, "nariman-2008_ds_esh-bp.jpg")


# --- eshareh type 4 (be payin o bala): a plain sans-serif U, used by all four school
# editions that notate it (Ebrahimi & Samadpour 1998, Mehrani 2001, Nariman 2008, Salehi
# 2011): straight parallel legs, flat tops, round bottom, width about 0.76 of the height.
def eshare_payin_o_bala():
    W, H, w = 200.0, 262.0, 40.0
    r = W / 2
    k = 0.5522847498
    outer = (f"M0,0 L{w},0 L{w},{H - r} C{w},{H - r + k * (r - w)} {r - k * (r - w)},{H - w} {r},{H - w} "
             f"C{r + k * (r - w)},{H - w} {W - w},{H - r + k * (r - w)} {W - w},{H - r} L{W - w},0 L{W},0 "
             f"L{W},{H - r} C{W},{H - r + k * r} {r + k * r},{H} {r},{H} C{r - k * r},{H} 0,{H - r + k * r} 0,{H - r} Z")
    write("radifEshareBePayinOBala", P(outer),
          "School editions: Ebrahimi & Samadpour 1998, Mehrani 2001, Nariman 2008, Salehi 2011.",
          None, "mehrani-2001_ds_esh-pb.jpg")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for fn in (koron, sori, mezrab_rast, mezrab_chap, riz, tekiyeh, naleh, malesh, dorrab,
               eshare_bala_o_payin, eshare_payin_o_bala):
        fn()
    (HERE / "frames.json").write_text(json.dumps(FRAMES, indent=1))
    for k, v in FRAMES.items():
        x0, y0, x1, y1 = v["bounds"]
        print(f"{k:28s} {(x1 - x0) / 250:.2f} x {(y1 - y0) / 250:.2f} sp   y {y0:.0f}..{y1:.0f}")
