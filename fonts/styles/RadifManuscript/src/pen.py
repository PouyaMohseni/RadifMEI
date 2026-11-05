"""Pointed-pen stroke model for Radif Manuscript.

A stroke is a centreline (one or more cubic Bezier segments) plus a width profile
along its arc length. The outline is the centreline offset by +/- w/2 along the normal,
closed with round caps ("ink blobs") at both ends. The densely sampled sides are fitted
back to a few cubic curves (least squares, tolerance 0.7 unit) and the caps are exact
quarter-circle arcs, so the SVG holds clean vectors with few nodes.

All coordinates are SVG font units (y down, 250 = 1 staff space).
"""

import math

# --------------------------------------------------------------------------- geometry


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def bez(p0, p1, p2, p3, t):
    u = 1 - t
    return (
        u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0],
        u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1],
    )


def line(a, b, bow=0.0):
    """A straight segment as a cubic; `bow` pushes it sideways (fraction of length) for a hand feel.
    Positive bow bends to the left of the direction of travel (SVG coords)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    nx, ny = dy / L, -dx / L  # left normal in y-down coordinates
    off = bow * L
    p1 = (a[0] + dx / 3 + nx * off, a[1] + dy / 3 + ny * off)
    p2 = (a[0] + 2 * dx / 3 + nx * off, a[1] + 2 * dy / 3 + ny * off)
    return (a, p1, p2, b)


def dense(segments, per_seg=400):
    pts = []
    for i, seg in enumerate(segments):
        for k in range(per_seg + 1):
            if i and k == 0:
                continue
            pts.append(bez(*seg, k / per_seg))
    s = [0.0]
    for a, b in zip(pts, pts[1:]):
        s.append(s[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return pts, s


def smooth_width(knots, u):
    """Width at arc-length fraction u: monotone cubic (PCHIP) through the knots, flat at
    both ends so the round caps join the sides tangentially."""
    xs = [k[0] for k in knots]
    ys = [k[1] for k in knots]
    n = len(xs)
    if u <= xs[0]:
        return ys[0]
    if u >= xs[-1]:
        return ys[-1]
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    dl = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    for i in range(1, n - 1):
        if dl[i - 1] * dl[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / dl[i - 1] + w2 / dl[i])
    i = max(k for k in range(n - 1) if xs[k] <= u)
    t = (u - xs[i]) / h[i]
    h00, h10 = 2 * t ** 3 - 3 * t * t + 1, t ** 3 - 2 * t * t + t
    h01, h11 = -2 * t ** 3 + 3 * t * t, t ** 3 - t * t
    return h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]


def blob_bump(x):
    """Ink-blob bump: 1 at the terminal, easing to 0 (zero slope at both ends)."""
    return 0.5 * (1 + math.cos(math.pi * x)) if x < 1 else 0.0


# --------------------------------------------------------------------------- strokes


def ring(cx, cy, rx, ry, rot_deg, wfunc, n=28):
    """Closed pen loop: returns (outer, inner) point lists. wfunc(theta) gives the width,
    theta measured in the ellipse's own frame (0 = right, pi/2 = down in SVG)."""
    rot = math.radians(rot_deg)
    cr, sr = math.cos(rot), math.sin(rot)
    outer, inner = [], []
    for i in range(n):
        th = 2 * math.pi * i / n
        x, y = rx * math.cos(th), ry * math.sin(th)
        dx, dy = -rx * math.sin(th), ry * math.cos(th)
        # outward normal of the ellipse in its own frame
        nx, ny = dy, -dx
        nl = math.hypot(nx, ny)
        nx, ny = nx / nl, ny / nl
        w = wfunc(th) / 2
        for lst, sgn in ((outer, 1), (inner, -1)):
            px, py = x + sgn * nx * w, y + sgn * ny * w
            lst.append((cx + px * cr - py * sr, cy + px * sr + py * cr))
    return outer, inner[::-1]


def miter_patch(seg_in, w_in, seg_out, w_out, pull=0.15):
    """A filled patch that turns the soft (round) join of two strokes meeting at a corner
    into a sharp, slightly blunted point on the outer side of the angle."""
    p = seg_in[3]
    t1 = unit(seg_in[3][0] - seg_in[2][0], seg_in[3][1] - seg_in[2][1])
    t2 = unit(seg_out[1][0] - seg_out[0][0], seg_out[1][1] - seg_out[0][1])
    # outer side is opposite to the turn direction
    cross = t1[0] * t2[1] - t1[1] * t2[0]
    sgn = -1 if cross > 0 else 1
    n1 = (t1[1] * sgn, -t1[0] * sgn)
    n2 = (t2[1] * sgn, -t2[0] * sgn)
    a = (p[0] + n1[0] * w_in / 2, p[1] + n1[1] * w_in / 2)
    b = (p[0] + n2[0] * w_out / 2, p[1] + n2[1] * w_out / 2)
    # intersect line a + s*t1 with line b - u*t2
    det = t1[0] * (-t2[1]) - t1[1] * (-t2[0])
    s = ((b[0] - a[0]) * (-t2[1]) - (b[1] - a[1]) * (-t2[0])) / det
    m = (a[0] + t1[0] * s, a[1] + t1[1] * s)
    m = lerp(m, p, pull)
    a0 = (a[0] - t1[0] * 6, a[1] - t1[1] * 6)
    b0 = (b[0] + t2[0] * 6, b[1] + t2[1] * 6)
    return [p, a0, a, m, b, b0]


def unit(x, y):
    l = math.hypot(x, y)
    return (x / l, y / l)


# --------------------------------------------------------------------------- output


def poly_d(points):
    f = lambda v: ("%.1f" % v).rstrip("0").rstrip(".")
    return "M" + " L".join(f"{f(x)},{f(y)}" for x, y in points) + " Z"


def mirror_y(segments, axis):
    return [tuple((x, 2 * axis - y) for x, y in seg) for seg in segments]


def mirror_x(segments, axis):
    return [tuple((2 * axis - x, y) for x, y in seg) for seg in segments]


def svg(paths, viewbox="-400 -700 1200 1200", comment=""):
    body = "\n".join(paths)
    c = f"<!-- {comment} -->\n" if comment else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}">\n{c}{body}\n</svg>\n'


# --------------------------------------------------------------------------- curve fitting
# Least-squares cubic fitting (after P. J. Schneider, "An algorithm for automatically fitting
# digitized curves", Graphics Gems 1990). Used to turn the densely sampled pen outline into
# a few clean cubic segments.

K = 0.5522847498


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def _mul(a, s):
    return (a[0] * s, a[1] * s)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _norm(a):
    l = math.hypot(*a)
    return (a[0] / l, a[1] / l) if l else (0.0, 0.0)


def _chord(pts):
    u = [0.0]
    for a, b in zip(pts, pts[1:]):
        u.append(u[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return [x / u[-1] for x in u]


def _gen(pts, u, t1, t2):
    p0, p3 = pts[0], pts[-1]
    C = [[0.0, 0.0], [0.0, 0.0]]
    X = [0.0, 0.0]
    for p, t in zip(pts, u):
        b0, b1, b2, b3 = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        A1, A2 = _mul(t1, b1), _mul(t2, b2)
        C[0][0] += _dot(A1, A1)
        C[0][1] += _dot(A1, A2)
        C[1][1] += _dot(A2, A2)
        tmp = _sub(p, _add(_mul(p0, b0 + b1), _mul(p3, b2 + b3)))
        X[0] += _dot(A1, tmp)
        X[1] += _dot(A2, tmp)
    C[1][0] = C[0][1]
    det = C[0][0] * C[1][1] - C[0][1] * C[1][0]
    seg = math.hypot(*_sub(p3, p0))
    if abs(det) > 1e-9:
        a1 = (X[0] * C[1][1] - X[1] * C[0][1]) / det
        a2 = (C[0][0] * X[1] - C[1][0] * X[0]) / det
    else:
        a1 = a2 = seg / 3
    if a1 < seg * 1e-3 or a2 < seg * 1e-3:
        a1 = a2 = seg / 3
    return (p0, _add(p0, _mul(t1, a1)), _add(p3, _mul(t2, a2)), p3)


def _bpt(b, t):
    return bez(*b, t)


def _err(pts, b, u):
    worst, idx = 0.0, len(pts) // 2
    for i, (p, t) in enumerate(zip(pts, u)):
        d = math.hypot(*_sub(_bpt(b, t), p))
        if d > worst:
            worst, idx = d, i
    return worst, idx


def _reparam(pts, u, b):
    out = []
    for p, t in zip(pts, u):
        q = _bpt(b, t)
        d1 = [_mul(_sub(b[i + 1], b[i]), 3) for i in range(3)]
        d2 = [_mul(_sub(d1[i + 1], d1[i]), 2) for i in range(2)]
        q1 = _add(_add(_mul(d1[0], (1 - t) ** 2), _mul(d1[1], 2 * t * (1 - t))), _mul(d1[2], t * t))
        q2 = _add(_mul(d2[0], 1 - t), _mul(d2[1], t))
        num = _dot(_sub(q, p), q1)
        den = _dot(q1, q1) + _dot(_sub(q, p), q2)
        out.append(min(1.0, max(0.0, t - num / den)) if den else t)
    return out


def fit(pts, t1, t2, tol=0.7):
    """Fit cubics through pts. t1: unit tangent leaving pts[0]; t2: unit tangent at pts[-1]
    pointing back into the curve. Returns a list of (p0, p1, p2, p3)."""
    if len(pts) == 2:
        d = math.hypot(*_sub(pts[1], pts[0])) / 3
        return [(pts[0], _add(pts[0], _mul(t1, d)), _add(pts[1], _mul(t2, d)), pts[1])]
    u = _chord(pts)
    b = _gen(pts, u, t1, t2)
    e, i = _err(pts, b, u)
    if e < tol:
        return [b]
    if e < tol * 8:
        for _ in range(6):
            u = _reparam(pts, u, b)
            b = _gen(pts, u, t1, t2)
            e, i = _err(pts, b, u)
            if e < tol:
                return [b]
    i = max(1, min(len(pts) - 2, i))
    tc = _norm(_sub(pts[i - 1], pts[i + 1]))
    return fit(pts[: i + 1], t1, tc, tol) + fit(pts[i:], (-tc[0], -tc[1]), t2, tol)


def quarter_arcs(c, u, v, r):
    """Two cubic quarter arcs: c+r*u -> c+r*v -> c-r*u."""
    A = _add(c, _mul(u, r))
    B = _add(c, _mul(v, r))
    C = _sub(c, _mul(u, r))
    return [(A, _add(A, _mul(v, K * r)), _add(B, _mul(u, K * r)), B),
            (B, _sub(B, _mul(u, K * r)), _add(C, _mul(v, K * r)), C)]


def fstroke(segments, knots, blob=(5, 5), blob_len=90.0, tol=0.7):
    """Pen stroke as a closed path of fitted cubics + exact round caps. Returns SVG d.
    knots: body width profile; blob: extra width (units) pooled at the start/end terminal."""
    pts, s = dense(segments)
    L = s[-1]
    n = max(24, int(L / 4))
    left, right, frames = [], [], []
    j = 0
    for i in range(n + 1):
        target = L * i / n
        while j < len(s) - 2 and s[j + 1] < target:
            j += 1
        seg = s[j + 1] - s[j]
        t = (target - s[j]) / seg if seg else 0
        p = lerp(pts[j], pts[j + 1], t)
        a = pts[max(0, j - 3)]
        b = pts[min(len(pts) - 1, j + 4)]
        tx, ty = _norm(_sub(b, a))
        nx, ny = ty, -tx
        bl = min(blob_len, L / 3)
        w = (smooth_width(knots, i / n) + blob[0] * blob_bump(target / bl)
             + blob[1] * blob_bump((L - target) / bl)) / 2
        left.append((p[0] + nx * w, p[1] + ny * w))
        right.append((p[0] - nx * w, p[1] - ny * w))
        frames.append((p, (tx, ty), (nx, ny), w))
    t0, t1 = frames[0][1], frames[-1][1]
    curves = fit(left, t0, (-t1[0], -t1[1]), tol)
    p, t, nn, r = frames[-1]
    curves += quarter_arcs(p, nn, t, r)
    curves += fit(right[::-1], (-t1[0], -t1[1]), t0, tol)
    p, t, nn, r = frames[0]
    curves += quarter_arcs(p, (-nn[0], -nn[1]), (-t[0], -t[1]), r)
    return curves_d(curves)


def fring(cx, cy, rx, ry, rot_deg, wfunc, tol=0.7):
    """Closed pen loop as two fitted contours (outer, inner). Returns SVG d (use evenodd)."""
    outer, inner = ring(cx, cy, rx, ry, rot_deg, wfunc, n=192)
    d = []
    for loop in (outer, inner):
        n = len(loop)
        curves = []
        for q in range(4):
            a, b = q * n // 4, (q + 1) * n // 4
            seg = [loop[k % n] for k in range(a, b + 1)]
            ta = _norm(_sub(loop[(a + 1) % n], loop[(a - 1) % n]))
            tb = _norm(_sub(loop[(b - 1) % n], loop[(b + 1) % n]))
            curves += fit(seg, ta, tb, tol)
        d.append(curves_d(curves))
    return " ".join(d)


def curves_d(curves):
    f = lambda v: ("%.1f" % v).rstrip("0").rstrip(".")
    pt = lambda p: f"{f(p[0])},{f(p[1])}"
    out = [f"M{pt(curves[0][0])}"]
    for _, c1, c2, p3 in curves:
        out.append(f"C{pt(c1)} {pt(c2)} {pt(p3)}")
    return " ".join(out) + " Z"
