"""Generate the Radif Hedayat glyph SVGs from pen strokes traced on the 1920 manuscript scans.

Run:  python src/glyphs.py      (writes ../glyphs/*.svg)

Every stroke's centreline is written in the PIXEL coordinates of its source scan
(osf_upload/glyphs/hedayat-1920_ds_*.jpg), read off the scan with src/runs.py and
src/ascii_scan.py. A per-glyph mapping (kx, ky font units per scan pixel; ox, oy the
scan pixel that becomes the origin) turns the trace into font units (250 = 1 staff space).
For the two accidentals the scan shows staff lines, so k = 250 / (measured staff space)
and oy is the pitch line, which keeps Hedayat's real size and vertical placement.
The signs have no staff lines; their k is chosen as described in STYLE.md.

Widths are given in font units (not scan pixels): the pen weight is harmonised across
the set and against Leipzig, while the modulation along each stroke follows the scan.
"""

from pathlib import Path

from pen import fstroke, miter_patch, poly_d, svg

OUT = Path(__file__).resolve().parent.parent / "glyphs"


def spline(pts):
    """Smooth centreline through the traced points (uniform Catmull-Rom -> cubic Beziers)."""
    n = len(pts)
    ext = [(2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1])] + list(pts) + \
          [(2 * pts[-1][0] - pts[-2][0], 2 * pts[-1][1] - pts[-2][1])]
    segs = []
    for i in range(1, n):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        segs.append((p1, c1, c2, p2))
    return segs


class Scan:
    """Mapping from one source scan's pixel grid to font units."""

    def __init__(self, file, kx, ox, oy, ky=None, staff=(), pitch=None):
        self.file, self.kx, self.ky, self.ox, self.oy = file, kx, ky or kx, ox, oy
        self.staff, self.pitch = staff, pitch  # scan rows of staff lines / pitch line (for compare.png)

    def pts(self, pts):
        return [((x - self.ox) * self.kx, (y - self.oy) * self.ky) for x, y in pts]

    def curve(self, pts):
        return spline(self.pts(pts))


def P(d):
    return f'<path d="{d}" fill="black"/>'


def S(segments, knots, blob=(4, 4)):
    return P(fstroke(segments, knots, blob=blob))


JOIN = 0

# ------------------------------------------------------------------------------- koron
# hedayat-1920_ds_kr.jpg (30 x 63 px). Staff lines at rows 40.5 and 56.8 -> 16.3 px per
# staff space. The bowl sits in the space between them, so the pitch line is row 48.6.
# Drawn at 0.75 of the scan's size: at real size (3.4 sp) it stood taller than the notes' other
# accidentals and read too big on the staff; 0.75 brings it to the height of a flat (about 2.5 sp).
KR_SIZE = 0.75
KR = Scan("hedayat-1920_ds_kr.jpg", kx=250 / 16.3 * KR_SIZE, ox=0, oy=48.6, staff=(40.5, 56.8), pitch=48.6)


def koron():
    # stem: hairline entry at the top, leans slightly, ends in a short tail to the lower left
    stem = KR.curve([(10.1, 9.0), (9.1, 15.0), (8.3, 23.0), (8.3, 31.0), (8.8, 38.0),
                     (9.6, 45.0), (9.9, 51.0), (9.5, 56.5), (8.6, 60.2), (6.6, 62.6)])
    # bowl: one stroke, hairline up to a pointed apex at the upper right, then a swelling
    # downstroke back to the foot of the stem -> a narrow slanted leaf, flat-like
    bowl = KR.curve([(9.9, 47.6), (12.6, 45.4), (15.6, 42.3), (18.6, 39.2), (21.4, 36.6),
                     (23.9, 35.3), (25.7, 36.6), (25.9, 39.3), (24.5, 42.6), (22.0, 46.2),
                     (19.0, 49.6), (15.8, 52.7), (12.8, 55.2), (9.8, 57.0)])
    return [
        S(stem, [(0, 18), (0.12, 28), (0.35, 33), (0.6, 29), (0.85, 32), (1, 26)], (2, 4)),
        S(bowl, [(0, 21), (0.3, 21), (0.45, 24), (0.55, 30), (0.72, 37), (0.9, 36), (1, 33)], (JOIN, JOIN)),
    ]


# -------------------------------------------------------------------------------- sori
# hedayat-1920_ds_sr.jpg (31 x 64 px). Staff lines at rows 39.6 and 55.4 -> 15.8 px per
# staff space (the upper one is the top line of the staff). The centre of the figure
# (midway between the two cross strokes) is row 30: the pitch line.
SR = Scan("hedayat-1920_ds_sr.jpg", kx=250 / 15.8, ox=0, oy=30.0, staff=(39.6, 55.4), pitch=30.0)


def sori():
    left = SR.curve([(11.1, 10.8), (10.0, 15.5), (9.0, 21.5), (8.1, 28.0), (7.4, 35.0),
                     (7.2, 42.0), (7.3, 48.5), (7.4, 54.8)])
    right = SR.curve([(18.3, 3.9), (17.7, 10.5), (17.0, 18.0), (16.5, 26.0), (16.6, 34.0),
                      (17.1, 42.0), (17.6, 50.0), (17.8, 57.2)])
    # two steep, parallel cross strokes rising to the right (about 52 deg)
    upper = SR.curve([(28.2, 3.9), (23.2, 10.2), (18.0, 17.2), (12.9, 24.2), (8.0, 31.2)])
    lower = SR.curve([(28.7, 16.9), (24.6, 22.2), (20.2, 27.9), (13.7, 36.0), (7.6, 43.5),
                      (3.6, 48.6), (0.2, 53.4)])
    return [
        S(left, [(0, 22), (0.2, 32), (0.5, 38), (0.8, 34), (1, 32)], (2, 4)),
        S(right, [(0, 24), (0.2, 34), (0.55, 30), (0.85, 32), (1, 30)], (2, 4)),
        S(upper, [(0, 32), (0.3, 40), (0.7, 37), (1, 30)], (4, 2)),
        S(lower, [(0, 28), (0.35, 32), (0.7, 37), (1, 34)], (2, 4)),
    ]


# -------------------------------------------------------------------------------- chap
# hedayat-1920_ds_up.jpg (30 x 22 px): one slanted dash rising to the right (about 27 deg),
# heavier and blobbed at its upper right end. Same scan resolution as the accidentals.
UP = Scan("hedayat-1920_ds_up.jpg", kx=16.5, ox=0, oy=0, staff=(21.0,))


def chap():
    dash = UP.curve([(10.3, 14.7), (16.2, 11.6), (22.0, 8.5)])
    return [S(dash, [(0, 44), (1, 50)], (2, 6))]


# --------------------------------------------------------------------------------- riz
# hedayat-1920_ds_rz.jpg (40 x 29 px): a small wavy stroke, a descending entry into a
# trough, then two low humps, the end turning down. Enlarged about 1.2x over the
# manuscript and the waves raised slightly so the sign reaches the kit's minimum height.
RZ = Scan("hedayat-1920_ds_rz.jpg", kx=18.0, ky=21.0, ox=0, oy=0)


def riz():
    wave = RZ.curve([(8.0, 15.0), (8.6, 17.4), (10.0, 19.2), (12.2, 19.8), (14.3, 18.8),
                     (16.4, 16.8), (18.5, 15.9), (20.6, 16.9), (22.6, 16.9), (24.6, 15.9),
                     (26.7, 16.8), (27.9, 18.9)])
    return [S(wave, [(0, 40), (0.15, 36), (0.3, 34), (0.5, 44), (0.75, 45), (0.9, 40), (1, 36)], (6, 4))]


# --------------------------------------------------------------- eshāreh type 3 (1920a)
# hedayat-1920_ds_esh-bpa.jpg (146 x 90 px): the lying S. A short hairline rises into a
# small arch at the left, its left leg drops and sweeps into a long rising diagonal, which
# turns over at the right into a hook that curls back to the left.
ES = Scan("hedayat-1920_ds_esh-bpa.jpg", kx=6.3, ox=0, oy=0)


def eshare_bala_o_payin():
    s = ES.curve([(53.4, 53.0), (53.9, 46.0), (53.6, 40.6), (51.4, 37.6), (48.0, 38.0),
                  (45.4, 40.8), (44.0, 46.0), (43.3, 53.0), (43.3, 60.0), (44.0, 66.0),
                  (45.8, 70.4), (48.8, 72.0), (52.4, 71.2), (60.0, 67.6), (70.0, 63.4),
                  (80.0, 59.0), (90.0, 54.6), (100.0, 50.6), (108.0, 47.6), (114.0, 46.4),
                  (119.6, 46.6), (124.6, 48.8), (127.6, 53.0), (127.8, 57.6), (125.6, 61.6),
                  (122.4, 64.6), (118.8, 66.4)])
    return [S(s, [(0, 22), (0.06, 28), (0.14, 38), (0.3, 40), (0.6, 36), (0.8, 38), (0.92, 34), (1, 28)], (2, 4))]


# ------------------------------------------------------------------------------- nāleh
# hedayat-1920_ds_na.jpg (128 x 64 px): the long hook. A short heavy downstroke to a
# sharp vertex at the lower left, then a long arc rising to the right, cresting and
# drooping at its end.
NA = Scan("hedayat-1920_ds_na.jpg", kx=6.25, ox=0, oy=0)


def naleh():
    down = NA.curve([(41.6, 20.6), (39.6, 24.0), (36.6, 29.0), (34.0, 33.6), (32.2, 38.4),
                     (30.6, 44.0), (29.2, 50.0), (28.1, 55.0), (27.6, 58.4)])
    arc = NA.curve([(27.6, 58.4), (31.4, 53.6), (35.8, 49.8), (40.6, 46.8), (45.6, 44.0),
                    (50.6, 41.8), (55.6, 40.2), (60.6, 38.2), (65.6, 36.4), (71.0, 35.0),
                    (78.0, 34.2), (85.6, 34.2), (91.6, 35.2), (97.0, 36.9), (101.6, 38.6),
                    (105.6, 40.5), (110.4, 43.4)])
    return [
        S(down, [(0, 26), (0.3, 40), (0.6, 44), (1, 44)], (0, JOIN)),
        S(arc, [(0, 44), (0.12, 42), (0.35, 40), (0.65, 38), (0.88, 34), (1, 30)], (JOIN, 4)),
    ]


# ------------------------------------------------------------------------------ mālesh
# hedayat-1920_ds_ma.jpg (56 x 64 px): the angular hook ∠. A steep stroke from a fine
# point at the top down to a sharp corner, then a heavy, nearly level base to the right.
MA = Scan("hedayat-1920_ds_ma.jpg", kx=7.7, ox=0, oy=0)


def malesh():
    desc = MA.pts([(22.2, 13.4), (11.9, 33.9)])
    a, b = desc
    desc = [(a, (a[0] + (b[0] - a[0]) / 3 + 3, a[1] + (b[1] - a[1]) / 3),
             (a[0] + 2 * (b[0] - a[0]) / 3 + 2, a[1] + 2 * (b[1] - a[1]) / 3), b)]
    base = MA.curve([(11.9, 33.9), (18.0, 33.7), (26.0, 33.4), (33.0, 33.4), (38.6, 33.4)])
    return [
        S(desc, [(0, 22), (0.45, 46), (0.75, 50), (1, 50)], (0, JOIN)),
        S(base, [(0, 50), (0.4, 54), (0.8, 50), (1, 42)], (JOIN, 4)),
        P(poly_d(miter_patch(desc[0], 50, base[0], 50, pull=0.25))),
    ]


GLYPHS = {
    "accidentalKoron": (koron, KR),
    "accidentalSori": (sori, SR),
    "radifMezrabChap": (chap, UP),
    "radifRiz": (riz, RZ),
    "radifEshareBeBalaOPayin": (eshare_bala_o_payin, ES),
    "radifNaleh": (naleh, NA),
    "radifMalesh": (malesh, MA),
}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, (fn, scan) in GLYPHS.items():
        (OUT / f"{name}.svg").write_text(
            svg(fn(), comment=f"Radif Hedayat {name}; traced from {scan.file}; generated by src/glyphs.py"))
    print("wrote", len(GLYPHS), "glyphs to", OUT)
