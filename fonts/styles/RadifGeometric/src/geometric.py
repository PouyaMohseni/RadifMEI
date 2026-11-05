#!/usr/bin/env python3
"""Radif Geometric: generate the 12 glyph SVGs from grid coordinates.

Usage:  python src/geometric.py            -> writes ../glyphs/<name>.svg

Construction rules (see STYLE.md):
  * grid unit G = 1/8 staff space = 31.25 font units; every point, centre and radius below is
    given in grid units (half-units only where a symmetric centre needs one).
  * one stroke: W = 0.15 sp (37.5 units), round caps, round joins.
  * one heavy stroke: H = 0.25 sp (62.5 units), used only where weight carries meaning
    (tekiyeh ring vs harmonic circle; malesh vs naleh).
  * only straight segments, circular arcs and circles.
"""

import math
from pathlib import Path

G = 31.25            # grid unit = 1/8 staff space
W = 37.5             # light monoline stroke = 0.15 sp
H = 62.5             # heavy stroke = 0.25 sp

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "glyphs"


def f(v):
    """Format a font-unit number."""
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def P(x, y):
    """Grid point -> 'x,y' in font units."""
    return f"{f(x * G)},{f(y * G)}"


def stroke(d, width=W, extra=""):
    return (f'<path d="{d}" fill="none" stroke="black" stroke-width="{f(width)}" '
            f'stroke-linecap="round" stroke-linejoin="round"{extra}/>')


def polyline(pts, width=W, closed=False):
    d = "M" + " L".join(P(x, y) for x, y in pts) + (" Z" if closed else "")
    return stroke(d, width)


def svg(body, comment=""):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-400 -700 1200 1200">\n'
            + (f"<!-- {comment} -->\n" if comment else "")
            + "\n".join(body) + "\n</svg>\n")


# --------------------------------------------------------------------------- shared modules

# Plectrum chevron (rast/chap): apex + two legs, 3 G either side, 8 G tall.
CHEV_HALF, CHEV_H = 3, 8

# Auxiliary-figure circle: every aux figure is built on one circle of radius R_AUX (grid units).
R_AUX = 3
AUX_LEG = 4          # straight legs of the arch / cup
RING_R = 2.5         # tekiyeh ring centre-line radius (heavy stroke)

# Pennant (koron, sori): right-pointing triangle with its base on the (left) stem.
KORON_FLAG = dict(half=3, tip=8)
SORI_FLAG = dict(half=4, tip=11)

# Vibrato wave: a chain of semicircles (crest, trough, crest, trough) = two periods, starting
# and ending on the centre line.  per = half-period = semicircle diameter (rho = per/2).
# naleh: the wave at per 3 G, light stroke.  malesh: the SAME wave scaled 4/3 (per 4 G), heavy stroke.
NALEH = dict(per=3, amp=3, rho=1.5, n=4, width=W)
MALESH = dict(per=4, amp=4, rho=2, n=4, width=H)


def wave_path(per, amp, rho, n, start_up=True):
    """n half-periods of a crest-arc + tangent-flank wave, starting and ending mid-flank.

    Returns an SVG path string in font units.  Crest k sits at x = k*per (k = 0..n-1); the path
    starts half a flank before crest 0 and ends half a flank after crest n-1.
    """
    per, amp, rho = per * G, amp * G, rho * G

    def centre(k):
        up = (k % 2 == 0) == start_up
        return (k * per, -amp / 2 + rho if up else amp / 2 - rho), up

    def tangent(c, m, up, leaving):
        """Tangent point on circle c from external point m, matching the travel direction."""
        dx, dy = m[0] - c[0], m[1] - c[1]
        d = math.hypot(dx, dy)
        base = math.atan2(dy, dx)
        off = math.acos(min(1.0, rho / d))
        best = None
        for th in (base + off, base - off):
            t = (c[0] + rho * math.cos(th), c[1] + rho * math.sin(th))
            # travel direction on the circle: clockwise on screen for an up crest
            tdir = (-math.sin(th), math.cos(th)) if up else (math.sin(th), -math.cos(th))
            v = (m[0] - t[0], m[1] - t[1]) if leaving else (t[0] - m[0], t[1] - m[1])
            score = v[0] * tdir[0] + v[1] * tdir[1]
            if best is None or score > best[0]:
                best = (score, t)
        return best[1]

    mids = [((k - 0.5) * per, 0.0) for k in range(n + 1)]
    parts = [f"M{f(mids[0][0])},{f(mids[0][1])}"]
    pen = mids[0]

    def line_to(pt):
        nonlocal pen
        if math.hypot(pt[0] - pen[0], pt[1] - pen[1]) > 0.01:   # skip zero-length flanks
            parts.append(f"L{f(pt[0])},{f(pt[1])}")
        pen = pt

    for k in range(n):
        c, up = centre(k)
        line_to(tangent(c, mids[k], up, leaving=False))
        t_out = tangent(c, mids[k + 1], up, leaving=True)
        parts.append(f"A{f(rho)},{f(rho)} 0 0 {1 if up else 0} {f(t_out[0])},{f(t_out[1])}")
        pen = t_out
    line_to(mids[n])
    return " ".join(parts)


# --------------------------------------------------------------------------- glyphs

def koron():
    h, t = KORON_FLAG["half"], KORON_FLAG["tip"]
    return svg([
        polyline([(0, -6), (0, 12)]),                          # stem: 3 G above flag, 9 G below
        polyline([(0, -h), (t, 0), (0, h)], closed=True),      # pennant on the pitch line
    ], "koron: stem + open triangular pennant centred on y=0")


def sori():
    h, t = SORI_FLAG["half"], SORI_FLAG["tip"]
    return svg([
        polyline([(0, -7), (0, 7)]),
        polyline([(4, -7), (4, 7)]),
        polyline([(0, -h), (t, 0), (0, h)], closed=True),
    ], "sori: two stems + pennant (base on the left stem, tip past the right stem)")


def rast_body():
    return polyline([(-CHEV_HALF, CHEV_H), (0, 0), (CHEV_HALF, CHEV_H)])


def rast():
    return svg([rast_body()], "rast: chevron, apex up")


def chap():
    # exact vertical mirror of rast: the same stroked outline, flipped
    return svg([f'<g transform="scale(1,-1)">{rast_body()}</g>'], "chap: rast flipped vertically")


def riz():
    return svg([
        polyline([(-3, 0), (3, 0)]),
        polyline([(0, 0), (0, CHEV_H)]),
    ], "riz: T")


def dorrab():
    # Dorrab as the books draw it (Ghafouri 2004, Mehrani 2001, Ebrahimi & Samadpour 1998): a small
    # rhombus; its two upper sides run on as arms, down to the level of the rhombus' lower point;
    # from that point two legs, each about twice a side, spread down.
    return svg([
        polyline([(-3.75, 5.5), (0, 0), (3.75, 5.5)]),
        polyline([(-1.9, 2.8), (0, 5.5), (1.9, 2.8)]),
        polyline([(-2.9, 11.5), (0, 5.5), (2.9, 11.5)]),
    ], "dorrab: rhombus with arms and legs")


def tekiyeh():
    r = RING_R * G
    return svg([f'<circle cx="0" cy="0" r="{f(r)}" fill="none" stroke="black" stroke-width="{f(H)}"/>'],
               "tekiyeh: heavy ring")


def eshare_be_payin():
    r = R_AUX
    a = [(r, -r), (0, 0), (r, r)]                 # chevron inscribed in the left half of the aux circle
    off = 5
    return svg([polyline(a), polyline([(x + off, y) for x, y in a])], "eshareh be payin: double chevron")


def arch(up=True):
    """∩ = upper half of the aux circle + two straight legs; ∪ = the same outline flipped."""
    r, leg = R_AUX, AUX_LEG
    d = f"M{P(-r, r + leg)} L{P(-r, r)} A{f(r * G)},{f(r * G)} 0 0 1 {P(r, r)} L{P(r, r + leg)}"
    if up:
        return svg([stroke(d)], "eshareh be bala o payin: arch")
    return svg([f'<g transform="scale(1,-1)">{stroke(d)}</g>'], "eshareh be payin o bala: arch flipped vertically")


def naleh():
    d = wave_path(NALEH["per"], NALEH["amp"], NALEH["rho"], NALEH["n"])
    return svg([stroke(d, NALEH["width"])], "naleh: light wave")


def malesh():
    d = wave_path(MALESH["per"], MALESH["amp"], MALESH["rho"], MALESH["n"])
    return svg([stroke(d, MALESH["width"])], "malesh: the naleh wave scaled 4/3, heavy stroke")


GLYPHS = {
    "accidentalKoron": koron,
    "accidentalSori": sori,
    "radifMezrabRast": rast,
    "radifMezrabChap": chap,
    "radifRiz": riz,
    "radifDorrab": dorrab,
    "radifTekiyeh": tekiyeh,
    "radifEshareBePayin": eshare_be_payin,
    "radifEshareBeBalaOPayin": lambda: arch(True),
    "radifEshareBePayinOBala": lambda: arch(False),
    "radifNaleh": naleh,
    "radifMalesh": malesh,
}


def main(out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in GLYPHS.items():
        (out / f"{name}.svg").write_text(fn())
    print(f"wrote {len(GLYPHS)} glyphs to {out}")


if __name__ == "__main__":
    main()
