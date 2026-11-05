"""Broad-nib (qalam) simulation for the Radif Calligraphic font style.

A stroke is a centre path plus a pressure profile. The nib is a thin rectangle of
length NIB_L and thickness NIB_T held at a FIXED angle (NIB_ANGLE degrees from the
horizontal, rising to the right, i.e. the nib edge runs like '/').  The nib is swept
along the path: every pair of consecutive nib positions is joined by its convex hull
and all hulls are unioned with skia-pathops.  The union is then traced back into
smooth cubic Beziers (Schneider curve fitting) so that the font gets clean outlines.

Pressure p in [0, 1] models how much of the nib edge touches the paper (the
calligrapher lifting one corner of the qalam): the touching part has length p*NIB_L.
`anchor` says which corner stays down (-1 lower-left corner, +1 upper-right corner,
0 centred).  This is how the pointed entries and exits ("sharp tails") are made.

Coordinates: SVG user units, y grows downward, 1 staff space = 250 units.
"""

import math
import re

import pathops

NIB_L = 64.0  # nib edge length = widest possible stroke (0.256 sp)
NIB_T = 14.0  # nib thickness = thinnest possible stroke (contrast about 1:4.6)
NIB_ANGLE = 70.0  # degrees from horizontal, edge rising to the right ('/')

_A = math.radians(NIB_ANGLE)
U = (math.cos(_A), -math.sin(_A))  # nib edge direction in SVG (y down)
N = (math.sin(_A), math.cos(_A))  # perpendicular to the edge


def stroke_width(dx, dy, p=1.0):
    """Width of a stroke drawn in direction (dx, dy) at pressure p (for documentation)."""
    l = math.hypot(dx, dy)
    tx, ty = dx / l, dy / l
    cross = abs(U[0] * ty - U[1] * tx)
    dot = abs(U[0] * tx + U[1] * ty)
    return NIB_L * p * cross + NIB_T * min(1.0, p / 0.35) * dot


# --------------------------------------------------------------------------- centre paths


def _bez(p0, p1, p2, p3, t):
    mt = 1 - t
    return (
        mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0],
        mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1],
    )


def parse_centre(d):
    """Tiny parser for absolute M/L/C/Q path commands -> dense polyline."""
    toks = re.findall(r"[MLCQ]|-?\d*\.?\d+(?:e-?\d+)?", d)
    pts, i, cmd, cur = [], 0, None, None
    def num():
        nonlocal i
        v = float(toks[i]); i += 1
        return v
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]; i += 1
        if cmd == "M":
            cur = (num(), num()); pts.append(cur); cmd = "L"
        elif cmd == "L":
            nxt = (num(), num())
            for k in range(1, 61):
                t = k / 60
                pts.append((cur[0] + (nxt[0] - cur[0]) * t, cur[1] + (nxt[1] - cur[1]) * t))
            cur = nxt
        elif cmd == "C":
            c1 = (num(), num()); c2 = (num(), num()); nxt = (num(), num())
            for k in range(1, 201):
                pts.append(_bez(cur, c1, c2, nxt, k / 200))
            cur = nxt
        elif cmd == "Q":
            q = (num(), num()); nxt = (num(), num())
            c1 = (cur[0] + 2 / 3 * (q[0] - cur[0]), cur[1] + 2 / 3 * (q[1] - cur[1]))
            c2 = (nxt[0] + 2 / 3 * (q[0] - nxt[0]), nxt[1] + 2 / 3 * (q[1] - nxt[1]))
            for k in range(1, 201):
                pts.append(_bez(cur, c1, c2, nxt, k / 200))
            cur = nxt
        else:
            raise ValueError(f"unsupported command {cmd}")
    return pts


def resample(pts, step=1.25):
    """Resample a dense polyline at (about) equal arc length."""
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = cum[-1]
    n = max(2, int(total / step) + 1)
    out, j = [], 0
    for k in range(n):
        s = total * k / (n - 1)
        while j < len(cum) - 2 and cum[j + 1] < s:
            j += 1
        seg = cum[j + 1] - cum[j]
        t = 0 if seg == 0 else (s - cum[j]) / seg
        a, b = pts[j], pts[j + 1]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, s / total if total else 0))
    return out


def profile(knots, smooth=True):
    """Pressure profile from [(s, p), ...] knots (s = 0..1 along the stroke),
    smoothstep-interpolated (or linear, which gives straight-sided tapers)."""
    knots = sorted(knots)

    def f(s):
        if s <= knots[0][0]:
            return knots[0][1]
        for (s0, p0), (s1, p1) in zip(knots, knots[1:]):
            if s <= s1:
                t = (s - s0) / (s1 - s0) if s1 > s0 else 1
                if smooth:
                    t = t * t * (3 - 2 * t)
                return p0 + (p1 - p0) * t
        return knots[-1][1]

    return f


# --------------------------------------------------------------------------- the sweep


def _nib_corners(x, y, p, anchor):
    l = NIB_L * p
    t = NIB_T * min(1.0, p / 0.35)
    off = anchor * (NIB_L - l) / 2
    e1, e2 = off - l / 2, off + l / 2
    h = t / 2
    return [
        (x + U[0] * e1 + N[0] * h, y + U[1] * e1 + N[1] * h),
        (x + U[0] * e2 + N[0] * h, y + U[1] * e2 + N[1] * h),
        (x + U[0] * e2 - N[0] * h, y + U[1] * e2 - N[1] * h),
        (x + U[0] * e1 - N[0] * h, y + U[1] * e1 - N[1] * h),
    ]


def _hull(points):
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _poly_path(poly):
    p = pathops.Path()
    pen = p.getPen()
    pen.moveTo(poly[0])
    for q in poly[1:]:
        pen.lineTo(q)
    pen.closePath()
    return p


def sweep(d, pressure=None, anchor=0.0):
    """Sweep the fixed-angle nib along centre path `d`. Returns a pathops.Path."""
    pressure = pressure or (lambda s: 1.0)
    samples = resample(parse_centre(d))
    anch = anchor if callable(anchor) else (lambda s, a=anchor: a)
    prev = None
    polys = []
    for x, y, s in samples:
        c = _nib_corners(x, y, max(0.02, pressure(s)), anch(s))
        if prev is not None:
            polys.append(_poly_path(_hull(prev + c)))
        prev = c
    out = pathops.Path()
    pathops.union(polys, out.getPen())
    return out


def nuqta(cx, cy, scale=1.0):
    """The qalam dot: the nib pressed and drawn one nib-width across -> a rhombus
    (a square rotated 45 degrees, as written)."""
    r = NIB_L * 0.5 * scale
    return _poly_path([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)])


def union(paths):
    out = pathops.Path()
    pathops.union(paths, out.getPen())
    return out


def transformed(path, m):
    """Apply affine (a, b, c, d, e, f) to a pathops.Path made of lines."""
    a, b, c, d_, e, f = m
    out = pathops.Path()
    pen = out.getPen()
    for contour in contours(path):
        pts = [(a * x + c * y + e, b * x + d_ * y + f) for x, y in contour]
        pen.moveTo(pts[0])
        for q in pts[1:]:
            pen.lineTo(q)
        pen.closePath()
    return pathops.simplify(out, fix_winding=True)


# --------------------------------------------------------------------------- outline -> smooth SVG


def contours(path):
    """Return polyline contours of a (line-only) pathops path."""
    out, cur = [], []
    for verb, pts in path:
        if verb == pathops.PathVerb.MOVE:
            if cur:
                out.append(cur)
            cur = [pts[0]]
        elif verb == pathops.PathVerb.LINE:
            cur.append(pts[0])
        elif verb in (pathops.PathVerb.QUAD, pathops.PathVerb.CUBIC, pathops.PathVerb.CONIC):
            cur.extend(pts[-1:])
        elif verb == pathops.PathVerb.CLOSE:
            if cur:
                out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    # drop duplicate closing points
    cleaned = []
    for c in out:
        c = [p for i, p in enumerate(c) if i == 0 or math.dist(p, c[i - 1]) > 1e-6]
        if len(c) > 2 and math.dist(c[0], c[-1]) < 1e-6:
            c = c[:-1]
        if len(c) >= 3:
            cleaned.append(c)
    return cleaned


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _norm(v):
    l = math.hypot(*v)
    return (v[0] / l, v[1] / l) if l else (0.0, 0.0)


def _densify(c, step=1.0):
    """Insert points so no edge is longer than `step` (closed contour)."""
    out = []
    n = len(c)
    for i in range(n):
        a, b = c[i], c[(i + 1) % n]
        L = math.dist(a, b)
        k = max(1, int(math.ceil(L / step)))
        for j in range(k):
            out.append((a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k))
    return out


def _turn(c, i, reach):
    n = len(c)
    j, acc = i, 0.0
    while acc < reach:
        j2 = (j - 1) % n
        acc += math.dist(c[j], c[j2]); j = j2
        if j == i:
            break
    k, acc = i, 0.0
    while acc < reach:
        k2 = (k + 1) % n
        acc += math.dist(c[k], c[k2]); k = k2
        if k == i:
            break
    v1 = _norm(_sub(c[i], c[j]))
    v2 = _norm(_sub(c[k], c[i]))
    return math.degrees(math.acos(max(-1, min(1, v1[0] * v2[0] + v1[1] * v2[1]))))


def _corners(c, near=2.0, far=6.0, thresh=9.0):
    """Indices of corner vertices on a closed polyline. A vertex is a corner when the
    turning measured within +-near units is large and about as large as the turning
    within +-far units (i.e. the turn is concentrated in one point, not spread along
    a curve)."""
    n = len(c)
    cand = []
    for i in range(n):
        a = _turn(c, i, near)
        if a > thresh and a > 0.62 * _turn(c, i, far):
            cand.append((i, a))
    keep = []
    for idx, ang in cand:
        neighbours = [a for (j, a) in cand if j != idx and min(abs(j - idx), n - abs(j - idx)) <= 4]
        if all(ang >= a for a in neighbours):
            if not keep or min(abs(idx - keep[-1]), n - abs(idx - keep[-1])) > 3:
                keep.append(idx)
    return keep


def _bezier_fit(pts, err):
    if len(pts) < 2:
        return []
    t1 = _norm(_sub(pts[1], pts[0]))
    t2 = _norm(_sub(pts[-2], pts[-1]))
    return _fit_cubic(pts, t1, t2, err, 0)


def _chord_params(pts):
    u = [0.0]
    for a, b in zip(pts, pts[1:]):
        u.append(u[-1] + math.dist(a, b))
    return [x / u[-1] for x in u] if u[-1] else u


def _gen_bez(pts, u, t1, t2):
    p0, p3 = pts[0], pts[-1]
    C = [[0.0, 0.0], [0.0, 0.0]]
    X = [0.0, 0.0]
    for p, t in zip(pts, u):
        b1 = 3 * t * (1 - t) ** 2
        b2 = 3 * t * t * (1 - t)
        A1 = (t1[0] * b1, t1[1] * b1)
        A2 = (t2[0] * b2, t2[1] * b2)
        C[0][0] += A1[0] * A1[0] + A1[1] * A1[1]
        C[0][1] += A1[0] * A2[0] + A1[1] * A2[1]
        C[1][1] += A2[0] * A2[0] + A2[1] * A2[1]
        b0 = (1 - t) ** 3
        b3 = t ** 3
        tmp = (p[0] - (p0[0] * (b0 + b1) + p3[0] * (b2 + b3)), p[1] - (p0[1] * (b0 + b1) + p3[1] * (b2 + b3)))
        X[0] += A1[0] * tmp[0] + A1[1] * tmp[1]
        X[1] += A2[0] * tmp[0] + A2[1] * tmp[1]
    C[1][0] = C[0][1]
    det = C[0][0] * C[1][1] - C[0][1] * C[1][0]
    seg = math.dist(p0, p3)
    if abs(det) > 1e-12:
        a1 = (X[0] * C[1][1] - X[1] * C[0][1]) / det
        a2 = (C[0][0] * X[1] - C[1][0] * X[0]) / det
    else:
        a1 = a2 = seg / 3
    eps = 1e-6 * seg
    if a1 < eps or a2 < eps or a1 > seg * 2 or a2 > seg * 2:
        a1 = a2 = seg / 3
    return (p0, (p0[0] + t1[0] * a1, p0[1] + t1[1] * a1), (p3[0] + t2[0] * a2, p3[1] + t2[1] * a2), p3)


def _max_err(pts, bez, u):
    worst, split = 0.0, len(pts) // 2
    for i, (p, t) in enumerate(zip(pts, u)):
        q = _bez(*bez, t)
        d = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2
        if d > worst:
            worst, split = d, i
    return math.sqrt(worst), split


def _newton(bez, p, t):
    q = _bez(*bez, t)
    p0, p1, p2, p3 = bez
    d1 = [(3 * (p1[k] - p0[k]), 3 * (p2[k] - p1[k]), 3 * (p3[k] - p2[k])) for k in range(2)]
    def q1(t):
        mt = 1 - t
        return tuple(d1[k][0] * mt * mt + 2 * d1[k][1] * mt * t + d1[k][2] * t * t for k in range(2))
    def q2(t):
        return tuple(2 * ((d1[k][1] - d1[k][0]) * (1 - t) + (d1[k][2] - d1[k][1]) * t) for k in range(2))
    a, b = q1(t), q2(t)
    num = (q[0] - p[0]) * a[0] + (q[1] - p[1]) * a[1]
    den = a[0] ** 2 + a[1] ** 2 + (q[0] - p[0]) * b[0] + (q[1] - p[1]) * b[1]
    return t if den == 0 else min(1, max(0, t - num / den))


def _fit_cubic(pts, t1, t2, err, depth):
    if len(pts) == 2 or depth > 30:
        seg = math.dist(pts[0], pts[-1]) / 3
        return [(pts[0], (pts[0][0] + t1[0] * seg, pts[0][1] + t1[1] * seg),
                 (pts[-1][0] + t2[0] * seg, pts[-1][1] + t2[1] * seg), pts[-1])]
    u = _chord_params(pts)
    bez = _gen_bez(pts, u, t1, t2)
    e, split = _max_err(pts, bez, u)
    if e < err:
        return [bez]
    if e < err * 6:
        for _ in range(12):
            u = [_newton(bez, p, t) for p, t in zip(pts, u)]
            bez = _gen_bez(pts, u, t1, t2)
            e, split = _max_err(pts, bez, u)
            if e < err:
                return [bez]
    split = max(1, min(len(pts) - 2, split))
    tc = _norm(_sub(pts[split - 1], pts[split + 1]))
    if tc == (0.0, 0.0):
        tc = _norm(_sub(pts[split - 1], pts[split]))
    return _fit_cubic(pts[: split + 1], t1, tc, err, depth + 1) + _fit_cubic(
        pts[split:], (-tc[0], -tc[1]), t2, err, depth + 1
    )


def _straight(seg, tol=0.35):
    a, b = seg[0], seg[-1]
    L = math.dist(a, b)
    if L < 1e-9:
        return True
    for p in seg[1:-1]:
        d = abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / L
        if d > tol:
            return False
    return True


def to_svg_d(path, err=0.4):
    """Trace a pathops outline into smooth cubic Beziers, keeping corners sharp."""
    out = []
    for c in contours(path):
        c = _densify(c, 1.0)
        idx = _corners(c)
        n = len(c)
        if not idx:
            # smooth closed curve: split at two opposite points
            idx = [0, n // 2]
        cmds = []
        start = c[idx[0]]
        cmds.append(f"M{start[0]:.2f},{start[1]:.2f}")
        for a_i, b_i in zip(idx, idx[1:] + [idx[0] + n]):
            seg = [c[k % n] for k in range(a_i, b_i + 1)]
            if len(seg) < 2:
                continue
            if _straight(seg):
                cmds.append(f"L{seg[-1][0]:.2f},{seg[-1][1]:.2f}")
                continue
            for b in _bezier_fit(seg, err):
                cmds.append(
                    f"C{b[1][0]:.2f},{b[1][1]:.2f} {b[2][0]:.2f},{b[2][1]:.2f} {b[3][0]:.2f},{b[3][1]:.2f}"
                )
        cmds.append("Z")
        out.append(" ".join(cmds))
    return " ".join(out)


def write_svg(filename, path, note=""):
    d = to_svg_d(path)
    x0, y0, x1, y1 = path.bounds
    pad = 60
    vb = f"{x0 - pad:.0f} {y0 - pad:.0f} {x1 - x0 + 2 * pad:.0f} {y1 - y0 + 2 * pad:.0f}"
    with open(filename, "w") as fh:
        fh.write(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}">\n'
            + (f"<!-- {note} -->\n" if note else "")
            + f'<path fill="black" fill-rule="nonzero" d="{d}"/>\n</svg>\n'
        )
    return d


def blade(entry=0.12, p_in=0.35, exit=0.18, p_out=0.12, body=1.0, swell=0.0):
    """Pressure profile for a stroke with a pointed (blade-like, convex) entry and exit.

    entry/exit: fraction of the stroke used to press down / lift off;
    p_in/p_out: pressure at the very start/end; swell: extra pressure mid-stroke."""

    def f(s):
        p = body + swell * math.sin(math.pi * s)
        if entry > 0 and s < entry:
            u = 1 - s / entry
            p = p_in + (p - p_in) * (1 - u * u)
        if exit > 0 and s > 1 - exit:
            u = (s - (1 - exit)) / exit
            p = p_out + (p - p_out) * (1 - u * u)
        return p

    return f
