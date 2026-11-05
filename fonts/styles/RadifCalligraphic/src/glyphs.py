"""Radif Calligraphic: the 12 glyphs written with one simulated qalam (see qalam.py).

Run:  python src/glyphs.py      (writes ../glyphs/<name>.svg)

All coordinates are SVG units (y down), 1 staff space = 250.
"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from qalam import blade, profile, sweep, union, transformed, write_svg, _poly_path  # noqa: E402

OUT = HERE.parent / "glyphs"


def P(*knots):
    return profile(list(knots))


def Lin(*knots):
    """Linear pressure profile: straight-sided tapers (wedges, pointed bars)."""
    return profile(list(knots), smooth=False)


def ellipse_pt(cx, cy, rx, ry, a, rot=0.0):
    r, a = math.radians(rot), math.radians(a)
    x, y = rx * math.cos(a), ry * math.sin(a)
    return cx + x * math.cos(r) - y * math.sin(r), cy + x * math.sin(r) + y * math.cos(r)


def ellipse_d(cx, cy, rx, ry, a0, a1, rot=0.0, n=240):
    """Polyline centre path along an (optionally rotated) ellipse, angles in degrees,
    measured in SVG orientation (positive = clockwise on screen)."""
    pts = []
    r = math.radians(rot)
    for k in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * k / n)
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * math.cos(r) - y * math.sin(r), cy + x * math.sin(r) + y * math.cos(r)))
    return "M" + " L".join(f"{x:.3f},{y:.3f}" for x, y in pts)


def quad_pts(p0, c, p1, n=40):
    return [
        ((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0], (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1])
        for t in (k / n for k in range(n + 1))
    ]


ROT180 = (-1, 0, 0, -1, 0, 0)

# ---------------------------------------------------------------- accidentals


def koron():
    # stem: an alef-like downstroke, lifted to a point at the foot (left edge kept straight)
    stem = sweep("M0,-135 L0,372", blade(entry=0, exit=0.32, p_out=0.28), anchor=-1)
    # flag: the pen-made wedge = upper edge out to the tip, lower edge back, interior filled
    # (edges slightly hollowed, as a reed pen draws a barb)
    edges = sweep("M0,-80 Q110,-30 210,0 Q110,30 0,80", Lin((0, 1), (0.5, 0.18), (1, 0.9)))
    fill = _poly_path(quad_pts((0, -80), (110, -30), (204, 0)) + quad_pts((204, 0), (110, 30), (0, 80))[1:])
    return union([stem, edges, fill])


def sori():
    # two stems offset like a sharp (left one lower), written as downstrokes
    s1 = sweep("M95,-205 L95,250", blade(entry=0, exit=0.3, p_out=0.3), anchor=-1)
    s2 = sweep("M200,-250 L200,205", blade(entry=0, exit=0.3, p_out=0.3), anchor=-1)
    # the converging bars (the pennant over the stems), one stroke: in, to the tip, back
    bars = sweep("M0,-142 Q180,-60 355,0 Q180,60 0,142", Lin((0, 0.3), (0.1, 0.8), (0.5, 0.22), (0.9, 0.75), (1, 0.3)))
    return union([s1, s2, bars])


# ---------------------------------------------------------------- plectrum strokes


def rast():
    # hairline upstroke (parallel to the nib), sharp turn at the apex,
    # slightly bowed full-width downstroke lifted to a point
    return sweep(
        "M-118,236 L0,0 Q64,110 120,236",
        blade(entry=0.1, p_in=0.4, exit=0.16, p_out=0.2),
    )


def chap():
    # the same stroke turned 180 degrees: with a fixed nib this keeps the pen logic
    # (the leg running '/' is the hairline, the leg running '\' is the thick one)
    return transformed(rast(), ROT180)


# ---------------------------------------------------------------- right-hand techniques


def riz():
    bar = sweep("M120,0 L-120,0", blade(entry=0.08, p_in=0.8, exit=0))
    stem = sweep("M0,10 L0,262", blade(entry=0, exit=0.4, p_out=0.2))
    return union([bar, stem])


def dorrab():
    # Dorrab as the books draw it (Ghafouri 2004, Mehrani 2001, Ebrahimi & Samadpour 1998): a small
    # rhombus; its two upper sides run on as arms, down to the level of the rhombus' lower point;
    # from that point two legs, each about twice a side, spread down.
    arms = sweep("M-120,176 L0,0 L120,176", blade(entry=0.12, p_in=0.4, exit=0.12, p_out=0.45))
    vee = sweep("M-60,88 L0,176 L60,88", blade(entry=0.1, p_in=0.3, exit=0.1, p_out=0.3))
    legs = sweep("M-93,367 L0,176 L93,367", blade(entry=0.12, p_in=0.4, exit=0.12, p_out=0.45))
    return union([arms, vee, legs])


# ---------------------------------------------------------------- auxiliary-note figures


def tekiyeh():
    # a closed ring written in one movement, overlapping its start; the centre line is an
    # ellipse lying along the pen's thick direction (-20 deg) so most of the ring is full width
    return sweep(ellipse_d(0, 0, 90, 76, -200, 175, rot=-20), P((0, 0.9), (0.08, 1), (0.92, 1), (1, 0.85)))


def chevron(dx):
    return sweep(
        f"M{dx + 90},-86 L{dx},0 L{dx + 90},86",
        blade(entry=0.16, p_in=0.3, exit=0.07, p_out=0.7),
    )


def eshare_be_payin():
    return union([chevron(0), chevron(108)])


def arch():
    return sweep(
        "M-100,178 L-100,96 C-100,-36 100,-36 100,96 L100,178",
        blade(entry=0.12, p_in=0.35, exit=0.12, p_out=0.35),
    )


def eshare_bala_o_payin():
    return arch()


def eshare_payin_o_bala():
    return transformed(arch(), ROT180)


# ---------------------------------------------------------------- vibrato


def naleh():
    # the two-eyed letter heh (Vaziri 1936, Nariman 2008; head-and-tail as in Vaziri 1933),
    # written with light pressure: an oval head, a hairline divider making the two eyes,
    # and the exit stroke drawn out as a long pointed swash to the lower left
    a0 = 112
    head = sweep(ellipse_d(0, 0, 76, 52, a0, a0 + 362, rot=-10), P((0, 0.56), (1, 0.56)))
    div = sweep("M10,-46 L-8,46", P((0, 0.46), (1, 0.46)))
    x, y = ellipse_pt(0, 0, 76, 52, a0, rot=-10)
    tail = sweep(
        f"M{x:.2f},{y:.2f} C{x - 40:.2f},{y + 12:.2f} -105,122 -178,132",
        blade(entry=0, exit=0.6, p_out=0.08, body=0.56),
        anchor=P((0, 0), (0.5, 0), (1, -1)),
    )
    return union([head, div, tail])


def malesh():
    # Hedayat's angular hook: diagonal down to the corner, sharp turn, heavy base stroke
    return sweep("M185,-150 L0,0 L300,0", blade(entry=0.12, p_in=0.3, exit=0))


GLYPHS = {
    "accidentalKoron": koron,
    "accidentalSori": sori,
    "radifMezrabRast": rast,
    "radifMezrabChap": chap,
    "radifRiz": riz,
    "radifDorrab": dorrab,
    "radifTekiyeh": tekiyeh,
    "radifEshareBePayin": eshare_be_payin,
    "radifEshareBeBalaOPayin": eshare_bala_o_payin,
    "radifEshareBePayinOBala": eshare_payin_o_bala,
    "radifNaleh": naleh,
    "radifMalesh": malesh,
}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    only = sys.argv[1:]
    for name, fn in GLYPHS.items():
        if only and name not in only:
            continue
        p = fn()
        write_svg(OUT / f"{name}.svg", p, note=f"Radif Calligraphic {name}: generated by src/glyphs.py (qalam sweep)")
        x0, y0, x1, y1 = p.bounds
        print(f"{name:26s} {(x1 - x0) / 250:.2f} x {(y1 - y0) / 250:.2f} sp")
