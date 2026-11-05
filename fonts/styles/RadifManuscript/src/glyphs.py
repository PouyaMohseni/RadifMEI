"""Generate the 12 Radif Manuscript glyph SVGs from pen strokes.

Run:  python src/glyphs.py      (writes ../glyphs/*.svg)

Pen model (see STYLE.md): pointed steel nib, pressure on downstrokes. Every stroke is a
centreline plus a body width profile [(arc-length fraction, width in font units), ...].
Free terminals get a small ink blob (`blob`, extra width pooled over the last ~90 units)
and a round cap. Where two strokes meet at a joint, both have the same width there, so
the join is soft and smooth. Pairs (rast/chap, bala-o-payin/payin-o-bala) are the same
strokes mirrored about a horizontal axis, so the pair logic is exact.
"""

import math
from pathlib import Path

from pen import fring, fstroke, line, mirror_y, miter_patch, poly_d, svg

OUT = Path(__file__).resolve().parent.parent / "glyphs"

# --- the pen (font units; 250 = 1 staff space) --------------------------------------------
HAIR = 28     # upstroke / hairline
BODY = 42     # ordinary stroke
SWELL = 60    # downstroke under full pressure
HEAVY = 70    # malesh, the heaviest stroke in the set
BLOB = 5      # extra width of an ink blob at a free terminal (eased in over ~90 units)


def P(d, rule=None):
    r = f' fill-rule="{rule}"' if rule else ""
    return f'<path d="{d}" fill="black"{r}/>'


def S(segments, knots, blob=(BLOB, BLOB)):
    return P(fstroke(segments, knots, blob=blob))


FREE, JOIN = BLOB, 0
STEM = [(0, BODY + 4), (0.35, BODY + 5), (0.9, BODY - 6), (1, BODY - 8)]   # long downstroke, lifts at the end


def koron():
    stem = [line((30, -150), (19, 393), bow=0.006)]
    up = [line((34, -106), (236, -6), bow=-0.03)]       # flag, upper edge (bulges up)
    lo = [line((236, -6), (32, 100), bow=-0.04)]        # flag, lower edge (bulges down), pressure
    return [
        S(stem, STEM, (FREE, 4)),
        S(up, [(0, BODY - 4), (0.5, BODY - 7), (1, BODY - 4)], (JOIN, JOIN)),
        S(lo, [(0, BODY - 4), (0.45, BODY + 8), (1, BODY + 4)], (JOIN, JOIN)),
    ]


def sori():
    l = [line((92, -232), (85, 262), bow=0.006)]
    r = [line((192, -262), (185, 234), bow=0.006)]
    up = [line((-8, -124), (338, -4), bow=-0.015)]
    lo = [line((338, -4), (-6, 126), bow=-0.02)]
    return [
        S(l, STEM, (FREE, 4)), S(r, STEM, (FREE, 4)),
        S(up, [(0, BODY - 6), (0.5, BODY - 8), (1, BODY - 4)], (FREE, JOIN)),
        S(lo, [(0, BODY - 4), (0.45, BODY + 8), (1, BODY + 2)], (JOIN, FREE)),
    ]


# rast: thin upstroke on the left, swelling downstroke on the right, soft apex
RAST_L = [line((24, 284), (121, 8), bow=0.015)]
RAST_R = [line((121, 8), (232, 278), bow=0.015)]
RAST_LW = [(0, HAIR + 2), (0.5, HAIR), (1, HAIR + 6)]
RAST_RW = [(0, HAIR + 6), (0.62, SWELL), (1, SWELL - 10)]
RAST_AXIS = (8 + 284) / 2


def rast():
    return [S(RAST_L, RAST_LW, (FREE, JOIN)), S(RAST_R, RAST_RW, (JOIN, FREE))]


def chap():
    # exact vertical mirror of rast (same strokes, same widths)
    return [S(mirror_y(RAST_L, RAST_AXIS), RAST_LW, (FREE, JOIN)),
            S(mirror_y(RAST_R, RAST_AXIS), RAST_RW, (JOIN, FREE))]


def riz():
    bar = [line((14, 30), (238, 14), bow=0.012)]
    stem = [line((128, 28), (122, 286), bow=-0.01)]
    return [
        S(bar, [(0, BODY - 2), (0.5, BODY - 6), (1, BODY - 2)], (FREE, FREE)),
        S(stem, [(0, BODY + 4), (0.35, BODY + 14), (1, BODY + 6)], (JOIN, FREE)),
    ]


def dorrab():
    # Dorrab as the books draw it (Ghafouri 2004, Mehrani 2001, Ebrahimi & Samadpour 1998): a small
    # rhombus; its two upper sides run on as arms, down to the level of the rhombus' lower point;
    # from that point two legs, each about twice a side, spread down.
    T, L, R, B = (128, 6), (68, 94), (188, 94), (128, 182)
    out = [
        S([line((8, 182), T, bow=0.01)], [(0, HAIR + 2), (1, HAIR + 4)], (FREE, JOIN)),
        S([line(T, (248, 182), bow=0.01)], [(0, HAIR + 4), (0.55, BODY + 6), (1, BODY)], (JOIN, FREE)),
        S([line(L, B, bow=0.0)], [(0, HAIR + 2), (1, HAIR + 4)], (JOIN, JOIN)),
        S([line(B, R, bow=0.0)], [(0, HAIR + 4), (1, BODY - 4)], (JOIN, JOIN)),
        S([line(B, (34, 360), bow=0.004)], [(0, HAIR + 4), (1, HAIR + 2)], (JOIN, FREE)),
        S([line(B, (222, 360), bow=-0.004)], [(0, BODY), (0.5, BODY + 4), (1, BODY - 2)], (JOIN, FREE)),
    ]
    return out


def tekiyeh():
    # one closed pen loop, pressure on the left/lower side (the downstroke of the circle)
    return [P(fring(120, 118, 82, 78, -20, lambda th: 64 + 20 * math.cos(th - 2.6)), "evenodd")]


def eshare_be_payin():
    out = []
    for dx, dy in ((0, 0), (126, 4)):
        out.append(S([line((122 + dx, 4 + dy), (14 + dx, 96 + dy), bow=0.01)],
                     [(0, HAIR + 4), (1, BODY + 2)], (FREE, JOIN)))
        out.append(S([line((14 + dx, 96 + dy), (124 + dx, 188 + dy), bow=0.01)],
                     [(0, BODY + 2), (0.5, BODY + 14), (1, BODY + 6)], (JOIN, FREE)))
    return out


# arch: one stroke, thin rising left leg, swelling falling right leg
ARCH = [
    line((26, 212), (26, 128)),
    ((26, 128), (26, 62), (80, 16), (148, 16)),
    ((148, 16), (218, 16), (274, 64), (274, 132)),
    line((274, 132), (274, 216)),
]
ARCH_W = [(0, HAIR + 2), (0.33, HAIR + 2), (0.5, BODY - 2), (0.75, SWELL), (1, SWELL - 8)]
ARCH_AXIS = (16 + 216) / 2


def bala_o_payin():
    return [S(ARCH, ARCH_W)]


def payin_o_bala():
    return [S(mirror_y(ARCH, ARCH_AXIS), ARCH_W)]


def naleh():
    # Hedayat 1920: short entry downstroke to a soft vertex, then a long light swash
    entry = [((56, 6), (48, 60), (30, 120), (16, 170))]
    tail = [((16, 170), (80, 120), (200, 44), (300, 46)), ((300, 46), (370, 47), (410, 78), (432, 104))]
    return [
        S(entry, [(0, HAIR + 2), (0.7, BODY + 4), (1, BODY)], (5, JOIN)),
        S(tail, [(0, BODY), (0.15, HAIR + 6), (0.5, HAIR + 1), (0.85, HAIR), (1, HAIR)], (JOIN, FREE)),
    ]


def malesh():
    # Hedayat 1920: heavy angular hook, sharp corner at lower left
    desc = [line((132, 8), (22, 206), bow=-0.02)]
    base = [line((22, 206), (276, 190), bow=0.012)]
    return [
        S(desc, [(0, HAIR + 6), (0.6, SWELL + 2), (1, HEAVY)], (FREE, JOIN)),
        S(base, [(0, HEAVY), (0.5, HEAVY - 6), (0.85, HEAVY - 10), (1, HEAVY - 8)], (JOIN, FREE)),
        P(poly_d(miter_patch(desc[0], HEAVY, base[0], HEAVY, pull=0.22))),
    ]


GLYPHS = {
    "accidentalKoron": koron,
    "accidentalSori": sori,
    "radifMezrabRast": rast,
    "radifMezrabChap": chap,
    "radifRiz": riz,
    "radifDorrab": dorrab,
    "radifTekiyeh": tekiyeh,
    "radifEshareBePayin": eshare_be_payin,
    "radifEshareBeBalaOPayin": bala_o_payin,
    "radifEshareBePayinOBala": payin_o_bala,
    "radifNaleh": naleh,
    "radifMalesh": malesh,
}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, fn in GLYPHS.items():
        (OUT / f"{name}.svg").write_text(svg(fn(), comment=f"Radif Manuscript {name}; generated by src/glyphs.py"))
    print("wrote", len(GLYPHS), "glyphs to", OUT)
