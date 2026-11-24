#!/usr/bin/env python3
"""Generate the 12 Radif Engraved glyph SVGs.

Usage:  python src/make_glyphs.py        (writes ../glyphs/*.svg relative to this file)

Pen model ("engraver's punch"): every stroke is an explicit filled outline, never an
SVG stroke. Straight strokes are tapered quadrilaterals (heavier at the joint, lighter at
the free end); curved strokes are ribbons offset from a cubic centre-line with a width
profile and smoothed back to cubic Beziers. Free terminals are flat cuts along the nearer
staff axis (steep strokes cut horizontally, shallow strokes cut vertically); swash ends are
cut square to the stroke. Outer corners of chevrons get a tiny flat ("punch blunt").

Coordinates: SVG units = font units, y grows downward, 1 staff space = 250.
"""

import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "glyphs"

# ----------------------------------------------------------------------------- weights
W_STEM = 38        # koron stem (≈ Bravura flat/koron stem)
W_STEM_SORI = 32   # sori stems (≈ Bravura sharp stems)
W_FLAG = 34        # pennant walls in koron & sori
W_JOINT = 40       # chevron arms at the apex
W_FREE = 32        # chevron arms at the free terminal
W_VERT = 38        # vertical stems of arch/cup (thick)
W_CROWN = 29       # crown of arch/cup (thin): vertical stress
W_HAIR = 13        # swash hairline end (nāleh)
W_HEAVY = 60       # mālesh (strong member of the pair)
RING_SIDE = 54     # tekiyeh ring wall at 3 and 9 o'clock
RING_TOP = 42      # tekiyeh ring wall at 12 and 6 o'clock
BLUNT = 9          # width of the flat on outer apices


# ----------------------------------------------------------------------------- vectors
def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def mul(a, k):
    return (a[0] * k, a[1] * k)


def unit(v):
    l = math.hypot(*v)
    return (v[0] / l, v[1] / l)


def left_normal(v):
    """Normal on the left of direction v in a y-down system (visually: counter-clockwise)."""
    return (v[1], -v[0])


def isect(p, d, q, e):
    """Intersection of lines p + t d and q + s e."""
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9:
        raise ValueError("parallel lines")
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return add(p, mul(d, t))


CUT = {"h": (1.0, 0.0), "v": (0.0, 1.0)}


def edges(a, b, wa, wb):
    """Left and right edge lines of a tapered straight stroke a->b, as (point, direction)."""
    n = unit(left_normal(sub(b, a)))
    la, lb = add(a, mul(n, wa / 2)), add(b, mul(n, wb / 2))
    ra, rb = sub(a, mul(n, wa / 2)), sub(b, mul(n, wb / 2))
    return (la, sub(lb, la)), (ra, sub(rb, ra))


def cut_point(edge, at, cut, along=None):
    """Where an edge line meets the terminal cut through point `at`."""
    if cut == "p":
        d = left_normal(along)
    else:
        d = CUT[cut]
    return isect(edge[0], edge[1], at, d)


def stroke(a, b, wa, wb, cap_a="p", cap_b="p"):
    """Tapered straight stroke with flat cuts at both ends. Returns polygon points."""
    L, R = edges(a, b, wa, wb)
    t = sub(b, a)
    return [
        cut_point(L, a, cap_a, t),
        cut_point(L, b, cap_b, t),
        cut_point(R, b, cap_b, t),
        cut_point(R, a, cap_a, t),
    ]


def blunt(p, u1, u2, flat):
    """Replace the sharp corner p (edges leaving along u1, u2) by a flat of width `flat`."""
    u1, u2 = unit(u1), unit(u2)
    cos_t = max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1]))
    theta = math.acos(cos_t)
    t = flat / (2 * math.sin(theta / 2))
    return [add(p, mul(u1, t)), add(p, mul(u2, t))]


def chevron(apex, foot1, foot2, w_apex, w_foot, cut="h", flat=BLUNT):
    """Two tapered arms meeting at `apex` (centre-line), feet cut along `cut`.
    Returns one closed polygon (outer apex blunted, inner apex sharp)."""
    # arm 1 goes foot1 -> apex, arm 2 goes apex -> foot2; this keeps 'left' consistent.
    L1, R1 = edges(foot1, apex, w_foot, w_apex)
    L2, R2 = edges(apex, foot2, w_apex, w_foot)
    # which side is outer? the side away from the other foot.
    mid = mul(add(foot1, foot2), 0.5)
    n1 = unit(left_normal(sub(apex, foot1)))
    outer_is_left = (n1[0] * (apex[0] - mid[0]) + n1[1] * (apex[1] - mid[1])) > 0
    if outer_is_left:
        O1, I1, O2, I2 = L1, R1, L2, R2
    else:
        O1, I1, O2, I2 = R1, L1, R2, L2
    o = isect(O1[0], O1[1], O2[0], O2[1])
    i = isect(I1[0], I1[1], I2[0], I2[1])
    f1o = cut_point(O1, foot1, cut, sub(apex, foot1))
    f1i = cut_point(I1, foot1, cut, sub(apex, foot1))
    f2o = cut_point(O2, foot2, cut, sub(foot2, apex))
    f2i = cut_point(I2, foot2, cut, sub(foot2, apex))
    tip = blunt(o, sub(f1o, o), sub(f2o, o), flat) if flat else [o]
    return [f1o, tip[0], tip[1], f2o, f2i, i, f1i] if flat else [f1o, o, f2o, f2i, i, f1i]


# ----------------------------------------------------------------------------- curves
def bez(p, t):
    mt = 1 - t
    return (
        mt ** 3 * p[0][0] + 3 * mt * mt * t * p[1][0] + 3 * mt * t * t * p[2][0] + t ** 3 * p[3][0],
        mt ** 3 * p[0][1] + 3 * mt * mt * t * p[1][1] + 3 * mt * t * t * p[2][1] + t ** 3 * p[3][1],
    )


def bez_d(p, t):
    mt = 1 - t
    return (
        3 * mt * mt * (p[1][0] - p[0][0]) + 6 * mt * t * (p[2][0] - p[1][0]) + 3 * t * t * (p[3][0] - p[2][0]),
        3 * mt * mt * (p[1][1] - p[0][1]) + 6 * mt * t * (p[2][1] - p[1][1]) + 3 * t * t * (p[3][1] - p[2][1]),
    )


def smooth_profile(knots):
    """Piecewise-cosine interpolation of (t, width) knots: smooth swelling."""
    def w(t):
        for (t0, w0), (t1, w1) in zip(knots, knots[1:]):
            if t0 <= t <= t1:
                u = (t - t0) / (t1 - t0) if t1 > t0 else 0
                u = (1 - math.cos(math.pi * u)) / 2
                return w0 + (w1 - w0) * u
        return knots[-1][1]
    return w


def ribbon_sides(ctrl, wfun, n=18):
    """Sample left/right offset points of a cubic centre-line with width function."""
    left, right, cen, tan = [], [], [], []
    for k in range(n + 1):
        t = k / n
        c = bez(ctrl, t)
        d = unit(bez_d(ctrl, t))
        nn = left_normal(d)
        w = wfun(t) / 2
        left.append(add(c, mul(nn, w)))
        right.append(sub(c, mul(nn, w)))
        cen.append(c)
        tan.append(d)
    return left, right, cen, tan


def catmull(points):
    """SVG cubic path segments through `points` (Catmull-Rom, open, end tangents clamped)."""
    segs = []
    m = len(points)
    for k in range(m - 1):
        p0 = points[k - 1] if k > 0 else points[k]
        p1, p2 = points[k], points[k + 1]
        p3 = points[k + 2] if k + 2 < m else points[k + 1]
        c1 = add(p1, mul(sub(p2, p0), 1 / 6))
        c2 = sub(p2, mul(sub(p3, p1), 1 / 6))
        segs.append(f"C{f(c1)} {f(c2)} {f(p2)}")
    return segs


# ----------------------------------------------------------------------------- output
def f(p):
    return f"{p[0]:.1f},{p[1]:.1f}"


def poly(points):
    return "M" + " L".join(f(p) for p in points) + " Z"


def mirror_v(points, axis_y=0.0):
    return [(x, 2 * axis_y - y) for x, y in reversed(points)]


def write(name, parts, evenodd=()):
    """parts: list of path-d strings. evenodd: indices of parts using evenodd fill."""
    xs, ys = [], []
    import re
    for d in parts:
        nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
        # arcs contain flags/radii; good enough for a viewBox estimate
        xs += nums[0::2]
        ys += nums[1::2]
    pad = 60
    x0, y0 = min(xs) - pad, min(ys) - pad
    w, h = max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad
    body = []
    for k, d in enumerate(parts):
        rule = ' fill-rule="evenodd"' if k in evenodd else ""
        body.append(f'  <path d="{d}" fill="black"{rule}/>')
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.0f} {y0:.0f} {w:.0f} {h:.0f}">\n'
        f"  <!-- Radif Engraved: {name}. Generated by src/make_glyphs.py; edit that, not this. -->\n"
        + "\n".join(body)
        + "\n</svg>\n"
    )
    (OUT / f"{name}.svg").write_text(svg)


# ----------------------------------------------------------------------------- glyphs
def pennant(stem_x, attach, tip, w):
    """Closed triangular flag: two arms from the stem centre-line (stem_x, ±attach) to tip.
    The feet are cut vertically at stem_x so they bury themselves in the stem."""
    return chevron((tip, 0.0), (stem_x, -attach), (stem_x, attach), w, w, cut="v", flat=BLUNT)


def koron():
    # flag centred on the pitch line y=0; stem descends ~1.6 sp below it
    sx = W_STEM / 2
    flag = pennant(sx, 128.0, 258.0, W_FLAG)
    # top of the stem follows the outer edge of the flag at the stem's left side
    top_edge = isect(flag[0], sub(flag[1], flag[0]), (0.0, 0.0), (0.0, 1.0))
    top_r = isect(flag[0], sub(flag[1], flag[0]), (W_STEM, 0.0), (0.0, 1.0))
    bottom = 402.0
    w_bot = W_STEM - 6  # slight taper toward the free end
    stem = [top_edge, top_r, (W_STEM, 0.0), (w_bot, bottom), (0.0, bottom)]
    write("accidentalKoron", [poly(stem), poly(flag)])


def sori():
    # two sharp-like stems, right one set higher; a pennant formed by the converging bars
    xl, xr = 62.0, 168.0          # stem centres
    stems = [
        stroke((xl, 252.0), (xl, -222.0), W_STEM_SORI, W_STEM_SORI, "h", "h"),
        stroke((xr, 222.0), (xr, -252.0), W_STEM_SORI, W_STEM_SORI, "h", "h"),
    ]
    # bars start left of the left stem (like a sharp's beams) and meet in a point on the right
    tip = (338.0, 0.0)
    a = 175.0                      # bar centre-line height at x=0
    bars = chevron(tip, (0.0, -a), (0.0, a), W_FLAG + 2, W_FLAG + 2, cut="v", flat=BLUNT)
    write("accidentalSori", [poly(s) for s in stems] + [poly(bars)])


def rast_points():
    apex, f1, f2 = (112.0, 0.0), (6.0, 222.0), (218.0, 222.0)
    return chevron(apex, f1, f2, W_JOINT, W_FREE, cut="h")


def mezrab_rast():
    write("radifMezrabRast", [poly(rast_points())])


def mezrab_chap():
    write("radifMezrabChap", [poly(mirror_v(rast_points(), 111.0))])


def riz():
    # T: bar with slightly flared (wedge-serif) ends; stem tapers from joint to free weight
    bw, bh, flare = 236.0, 36.0, 10.0
    cx = bw / 2
    bar = [(0.0, 0.0), (bw, 0.0), (bw, bh + flare), (bw - 26.0, bh), (26.0, bh), (0.0, bh + flare)]
    stem_top, stem_bot = 10.0, 266.0

    def sx(y, side):
        w = W_JOINT + (W_FREE - W_JOINT) * (y - stem_top) / (stem_bot - stem_top)
        return cx + side * w / 2

    stem = [(sx(stem_top, -1), stem_top), (sx(stem_top, 1), stem_top),
            (sx(stem_bot, 1), stem_bot), (sx(stem_bot, -1), stem_bot)]
    # small brackets where stem meets bar (engraved fillet), overlapping bar and stem
    br = 14.0
    parts = [poly(bar), poly(stem)]
    for side in (-1, 1):
        x0 = sx(bh, side)
        a, c = (x0 + side * br, bh), (x0, bh)
        b = (sx(bh + br, side), bh + br)
        parts.append(f"M{f(a)} Q{f(c)} {f(b)} L{f((cx, bh + br))} L{f((cx, bh - 2))} L{f((a[0], bh - 2))} Z")
    write("radifRiz", parts)


def dorrab():
    # Dorrab as the books draw it (Ghafouri 2004, Mehrani 2001, Ebrahimi & Samadpour 1998): a small
    # rhombus; its two upper sides run on as arms, down to the level of the rhombus' lower point;
    # from that point two legs, each about twice a side, spread down.
    cx, a, h = 124.0, 60.0, 88.0
    T, L, R, B = (cx, 0.0), (cx - a, h), (cx + a, h), (cx, 2 * h)
    AL, AR = (cx - 2 * a, 2 * h), (cx + 2 * a, 2 * h)
    FL, FR = (cx - 93.0, 367.0), (cx + 93.0, 367.0)
    arms = chevron(T, AL, AR, W_JOINT - 2, W_FREE - 2, cut="h")
    vee = chevron(B, L, R, W_FREE - 2, W_FREE - 2, cut="h", flat=None)
    legs = chevron(B, FL, FR, W_JOINT - 4, W_FREE - 4, cut="h", flat=None)
    write("radifDorrab", [poly(arms), poly(vee), poly(legs)])


def tekiyeh():
    r = 115.0
    rx, ry = r - RING_SIDE, r - RING_TOP
    # counter drawn with opposite winding (the build's fill path keeps nonzero winding)
    outer = f"M{-r},0 A{r},{r} 0 1 0 {r},0 A{r},{r} 0 1 0 {-r},0 Z"
    inner = f"M{-rx},0 A{rx},{ry} 0 1 1 {rx},0 A{rx},{ry} 0 1 1 {-rx},0 Z"
    write("radifTekiyeh", [outer + " " + inner])


def eshare_be_payin():
    # « : two left-pointing chevrons; arms are shallow, so terminals are cut vertically
    h = 92.0
    def one(x):
        return chevron((x, 0.0), (x + 104.0, -h), (x + 104.0, h), W_JOINT - 2, W_FREE - 2, cut="v")
    write("radifEshareBePayin", [poly(one(0.0)), poly(one(112.0))])


def arch_parts():
    """∩ with vertical stress: thick legs, thin crown, round (not square) shoulder."""
    R = 116.0                       # outer radius
    rx_in, ry_in = R - W_VERT, R - W_CROWN
    cy = R                          # arc centre (y-down: top of glyph at 0)
    bottom = 252.0
    w_leg_bot = W_VERT - 4
    k = 0.5522847498
    # outer contour: left leg bottom -> up -> arc -> right leg bottom
    o = [
        f"M0,{bottom}",
        f"L0,{cy}",
        f"C0,{cy - k * R} {R - k * R},0 {R},0",
        f"C{R + k * R},0 {2 * R},{cy - k * R} {2 * R},{cy}",
        f"L{2 * R},{bottom}",
        f"L{2 * R - w_leg_bot},{bottom}",
        f"L{2 * R - W_VERT},{cy}",
        # inner arc (ellipse) back to the left
        f"C{R + rx_in},{cy - k * ry_in} {R + k * rx_in},{cy - ry_in} {R},{cy - ry_in}",
        f"C{R - k * rx_in},{cy - ry_in} {R - rx_in},{cy - k * ry_in} {R - rx_in},{cy}",
        f"L{w_leg_bot},{bottom}",
        "Z",
    ]
    return " ".join(o), bottom


def eshare_bala_o_payin():
    d, _ = arch_parts()
    write("radifEshareBeBalaOPayin", [d])


def eshare_payin_o_bala():
    d, bottom = arch_parts()
    # exact vertical mirror: wrap in a transform-free path by flipping coordinates
    import re
    def flip(m):
        x, y = float(m.group(1)), float(m.group(2))
        return f"{x:g},{bottom - y:g}"
    d2 = re.sub(r"(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)", flip, d)
    write("radifEshareBePayinOBala", [d2])


def naleh():
    """Hedayat 1920 nāleh: short hook stroke down to a pointed turn, then a long, light,
    arching swash tail that thins to a hairline."""
    V = (30.0, 150.0)                       # turn (centre-line)
    T0 = (70.0, 22.0)                       # hook tip
    w_turn = 32.0
    hook = stroke(T0, V, W_HAIR + 9, w_turn, "h", "p")
    tail_ctrl = [V, (150.0, 78.0), (335.0, 28.0), (492.0, 104.0)]
    wfun = smooth_profile([(0.0, w_turn), (0.24, 35.0), (1.0, W_HAIR)])
    left, right, cen, tan = ribbon_sides(tail_ctrl, wfun, n=10)
    # end cut square to the stroke (swash end); start buried in the turn.
    tail_d = (
        f"M{f(left[0])} " + " ".join(catmull(left)) + f" L{f(right[-1])} "
        + " ".join(catmull(list(reversed(right)))) + " Z"
    )
    # turn: fill the outer corner by intersecting the hook's outer (left) edge with the
    # tail's outer (lower = right side of travel) edge.
    hL, hR = edges(T0, V, W_HAIR + 9, w_turn)
    # hook travels down-left; its left side (y-down, visually CCW) faces left/down.
    tail_out_p, tail_out_d = right[0], tan[0]
    hook_out = hR if hR[0][0] < hL[0][0] else hL
    corner = isect(hook_out[0], hook_out[1], tail_out_p, tail_out_d)
    hook_end_out = cut_point(hook_out, V, "p", sub(V, T0))
    flat = blunt(corner, sub(hook_end_out, corner), sub(add(tail_out_p, mul(tail_out_d, 20)), corner), 12)
    join = poly([hook_end_out, flat[0], flat[1], tail_out_p, V])
    write("radifNaleh", [poly(hook), tail_d, join])


def malesh():
    """Hedayat 1920/2013 mālesh: angular ∠ hook, heavy. The base sits flat (level bottom
    edge, top edge tapering toward the end); the rising arm is cut level at the top."""
    yb = 250.0              # bottom edge of the base
    V = (40.0, 220.0)       # turn (centre-line of the arm meets the base here)
    T = (156.0, 0.0)        # top of the rising arm (centre-line)
    xe = 290.0              # end of the base
    w_arm_top, w_arm_bot = W_HEAVY - 12, W_HEAVY - 2
    th_v, th_e = W_HEAVY + 2, W_HEAVY - 8      # base thickness at the turn and at the end
    aL, aR = edges(T, V, w_arm_top, w_arm_bot)
    arm_out = aR if aR[0][0] < aL[0][0] else aL       # left-facing edge of the arm
    arm_in = aL if arm_out is aR else aR
    base_out = ((0.0, yb), (1.0, 0.0))
    base_in = ((V[0], yb - th_v), (xe - V[0], th_v - th_e))
    o = isect(arm_out[0], arm_out[1], base_out[0], base_out[1])
    i = isect(arm_in[0], arm_in[1], base_in[0], base_in[1])
    a_top_o = cut_point(arm_out, T, "h")
    a_top_i = cut_point(arm_in, T, "h")
    b_end_o = (xe, yb)
    b_end_i = (xe, yb - th_e)
    tip = blunt(o, sub(a_top_o, o), sub(b_end_o, o), BLUNT + 3)
    shape = [a_top_i, a_top_o, tip[0], tip[1], b_end_o, b_end_i, i]
    write("radifMalesh", [poly(shape)])


# ----------------------------------------------------------------------------- added glyphs (v0.2)
def dot(cx, cy, r):
    return f"M{cx - r:.1f},{cy:.1f} A{r},{r} 0 1 0 {cx + r:.1f},{cy:.1f} A{r},{r} 0 1 0 {cx - r:.1f},{cy:.1f} Z"


def bedun_mezrab():
    """Check mark: short arm down to the point, long arm rising right. Asymmetric, so it is
    never read as mezrab-e chap (a symmetric V)."""
    write("radifBedunMezrab", [poly(chevron((78.0, 232.0), (8.0, 118.0), (252.0, 0.0), W_JOINT, W_FREE, cut="h"))])


def riz_kutah():
    """Short riz: three dots in a row (the shape of Hedayat 1920's riz with a right stroke)."""
    write("radifRizKutah", [dot(36.0 + 114.0 * k, 0.0, 36.0) for k in range(3)])


def riz_boland():
    """Long riz: six dots along a shallow downward arc (During 1995, 2006)."""
    pts = [(30.0 + 88.0 * k, 120.0 * math.sin(math.pi * k / 5)) for k in range(6)]
    write("radifRizBoland", [dot(x, y, 30.0) for x, y in pts])


def tekrar_parts():
    """Tekrar: a heavy slash with a dot on each side (Vaziri 1933, Payvar, Saba, Barkhordar).
    In-staff sign: (0,0) is the middle line."""
    slash = stroke((40.0, 190.0), (280.0, -150.0), 58.0, 58.0, "h", "h")
    return [poly(slash), dot(72.0, -84.0, 36.0), dot(250.0, 96.0, 36.0)]


def tekrar():
    write("radifTekrar", tekrar_parts())


def bishtar_points():
    return chevron((300.0, -290.0), (244.0, -200.0), (356.0, -200.0), W_JOINT - 6, W_FREE - 6, cut="h")


def tekrar_bishtar():
    """Repeat a step higher: the tekrar sign with a rising arrowhead at its upper end."""
    write("radifTekrarBishtar", tekrar_parts() + [poly(bishtar_points())])


def tekrar_kamtar():
    """Repeat a step lower: the same sign turned half a circle, the arrowhead falling at its lower end."""
    import re
    cx, cy = 160.0, 0.0
    def rot(d):
        return re.sub(r"(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)",
                      lambda m: f"{2 * cx - float(m.group(1)):.1f},{2 * cy - float(m.group(2)):.1f}", d)
    parts = [poly(stroke((40.0, 190.0), (280.0, -150.0), 58.0, 58.0, "h", "h")), dot(72.0, -84.0, 36.0), dot(250.0, 96.0, 36.0)]
    write("radifTekrarKamtar", parts[:1] + parts[1:] + [rot(poly(bishtar_points()))])


def charak_teri():
    """Charak-teri (Vaziri 1936): a D (a stem with a bowl on its right) crossed by a bar in the middle."""
    x0, rx, ry = 40.0, 150.0, 140.0
    tx, ty = RING_SIDE, RING_TOP                      # bowl wall at its widest and at top/bottom
    bowl = (f"M{x0},{-ry} A{rx},{ry} 0 0 1 {x0},{ry} "
            f"L{x0},{ry - ty} A{rx - tx},{ry - ty} 0 0 0 {x0},{-ry + ty} Z")
    bar = poly([(x0, -15.0), (x0 + rx - tx + 6, -15.0), (x0 + rx - tx + 6, 15.0), (x0, 15.0)])
    stem = poly(stroke((x0, -ry - 20.0), (x0, ry + 30.0), W_STEM + 6, W_STEM, "h", "h"))
    write("radifCharakTeri", [bowl, bar, stem])


def ribbon(pts, w0, w1, wmid=None):
    """A stroke along a polyline of centre points, width tapering w0 -> (wmid) -> w1; one closed path."""
    n = len(pts)
    L, R = [], []
    for i, p in enumerate(pts):
        a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
        d = unit(sub(b, a)); nn = left_normal(d)
        t = i / (n - 1)
        w = (w0 + (wmid - w0) * t * 2 if t < 0.5 else wmid + (w1 - wmid) * (t - 0.5) * 2) if wmid else w0 + (w1 - w0) * t
        L.append(add(p, mul(nn, w / 2))); R.append(sub(p, mul(nn, w / 2)))
    return f"M{f(L[0])} " + " ".join(catmull(L)) + f" L{f(R[-1])} " + " ".join(catmull(list(reversed(R)))) + " Z"


def tekiyeh_riz_kutah():
    """Tekiyeh with a riz and a right stroke as Hedayat 1920 prints it: one S-shaped stroke lying on its side,
    down from the upper left, through a low turn, up and over to a short fall at the right."""
    pts = [bez([(0.0, 40.0), (40.0, 210.0), (150.0, 200.0), (170.0, 110.0)], t / 12) for t in range(13)]
    pts += [bez([(170.0, 110.0), (190.0, 10.0), (300.0, -10.0), (330.0, 80.0)], t / 12) for t in range(1, 13)]
    write("radifTekiyehRizKutah", [ribbon(pts, 34.0, 30.0, 62.0)])


def charak_teri_riz():
    """Chārak-teri with riz as Vaziri 1936 prints it: the chārak-teri D, and beside it the riz as a
    small wave of three humps."""
    x0, rx, ry = 40.0, 150.0, 140.0
    tx, ty = RING_SIDE, RING_TOP
    bowl = (f"M{x0},{-ry} A{rx},{ry} 0 0 1 {x0},{ry} "
            f"L{x0},{ry - ty} A{rx - tx},{ry - ty} 0 0 0 {x0},{-ry + ty} Z")
    bar = poly([(x0, -15.0), (x0 + rx - tx + 6, -15.0), (x0 + rx - tx + 6, 15.0), (x0, 15.0)])
    stem = poly(stroke((x0, -ry - 20.0), (x0, ry + 30.0), W_STEM + 6, W_STEM, "h", "h"))
    wave = [(250.0 + 9.0 * k, -10.0 - 46.0 * abs(math.sin(math.pi * k / 10))) for k in range(31)]
    write("radifCharakTeriRiz", [bowl, bar, stem, ribbon(wave, 26.0, 18.0, 32.0)])


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for fn in (koron, sori, mezrab_rast, mezrab_chap, riz, dorrab, tekiyeh, eshare_be_payin,
               eshare_bala_o_payin, eshare_payin_o_bala, naleh, malesh,
               bedun_mezrab, riz_kutah, riz_boland, tekrar, tekrar_bishtar, tekrar_kamtar, charak_teri, tekiyeh_riz_kutah, charak_teri_riz):
        fn()
    print("wrote", len(list(OUT.glob("*.svg"))), "glyphs to", OUT)
