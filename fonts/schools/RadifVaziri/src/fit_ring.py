"""Equivalent ellipses (from image moments) of the outer shape and of the counter(s) of a
scan at a 50% threshold. Usage: fit_ring.py file [x0 y0 x1 y1 crop]. Source pixel units."""
import math
import sys
from collections import deque
from pathlib import Path

from PIL import Image

OSF = Path(__file__).resolve().parents[4] / "osf_upload" / "glyphs"
im = Image.open(OSF / sys.argv[1]).convert("L")
if len(sys.argv) > 5:
    im = im.crop(tuple(int(v) for v in sys.argv[2:6]))
K = 4
big = im.resize((im.width * K, im.height * K), Image.BICUBIC)
W, H = big.size
px = sorted(im.get_flattened_data())
paper, ink = px[int(len(px) * 0.8)], px[int(len(px) * 0.005)]
t = ink + (paper - ink) * 0.5
inkm = [[big.getpixel((x, y)) < t for x in range(W)] for y in range(H)]
bg = [[False] * W for _ in range(H)]
q = deque([(0, 0)])
bg[0][0] = True
while q:
    y, x = q.popleft()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        yy, xx = y + dy, x + dx
        if 0 <= yy < H and 0 <= xx < W and not bg[yy][xx] and not inkm[yy][xx]:
            bg[yy][xx] = True
            q.append((yy, xx))


def components(pred):
    seen = [[False] * W for _ in range(H)]
    out = []
    for y in range(H):
        for x in range(W):
            if pred(x, y) and not seen[y][x]:
                comp, q = [], deque([(y, x)])
                seen[y][x] = True
                while q:
                    cy, cx = q.popleft()
                    comp.append((cx, cy))
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        yy, xx = cy + dy, cx + dx
                        if 0 <= yy < H and 0 <= xx < W and not seen[yy][xx] and pred(xx, yy):
                            seen[yy][xx] = True
                            q.append((yy, xx))
                out.append(comp)
    return out


def ellipse(comp):
    n = len(comp)
    mx = sum(p[0] for p in comp) / n
    my = sum(p[1] for p in comp) / n
    sxx = sum((p[0] - mx) ** 2 for p in comp) / n
    syy = sum((p[1] - my) ** 2 for p in comp) / n
    sxy = sum((p[0] - mx) * (p[1] - my) for p in comp) / n
    tr, det = sxx + syy, sxx * syy - sxy * sxy
    l1 = tr / 2 + math.sqrt(max(0, tr * tr / 4 - det))
    l2 = tr / 2 - math.sqrt(max(0, tr * tr / 4 - det))
    ang = 0.5 * math.degrees(math.atan2(2 * sxy, sxx - syy))
    xs = [p[0] for p in comp]
    ys = [p[1] for p in comp]
    return dict(cx=(mx + 0.5) / K, cy=(my + 0.5) / K, a=2 * math.sqrt(l1) / K, b=2 * math.sqrt(l2) / K,
                ang=ang, bbox=(min(xs) / K, min(ys) / K, (max(xs) + 1) / K, (max(ys) + 1) / K), area=n / K / K)


for label, pred in (("shape", lambda x, y: not bg[y][x]), ("counter", lambda x, y: not bg[y][x] and not inkm[y][x])):
    comps = sorted(components(pred), key=len, reverse=True)
    for c in comps[:3]:
        if len(c) < 4 * K:
            continue
        e = ellipse(c)
        print(f"{label}: centre ({e['cx']:.2f},{e['cy']:.2f}) semi-axes {e['a']:.2f} x {e['b']:.2f} major-axis angle {e['ang']:.1f} "
              f"bbox ({e['bbox'][0]:.2f},{e['bbox'][1]:.2f})-({e['bbox'][2]:.2f},{e['bbox'][3]:.2f}) area {e['area']:.1f}")
