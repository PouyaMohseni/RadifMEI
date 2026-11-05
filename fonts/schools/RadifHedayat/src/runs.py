"""Print dark runs per row/column of a scan (start-end, centre, mean darkness)."""
import sys
from PIL import Image

SRC = "/Users/home/Desktop/DDMAL/RadifMEI/osf_upload/glyphs/"
name, thr = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.45
axis = sys.argv[3] if len(sys.argv) > 3 else "row"
im = Image.open(SRC + name).convert("L")
w, h = im.size
px = im.load()
vals = sorted(px[x, y] for x in range(w) for y in range(h))
bg, dk = vals[int(len(vals) * 0.7)], vals[int(len(vals) * 0.01)]
D = lambda x, y: max(0.0, min(1.0, (bg - px[x, y]) / max(1, bg - dk)))
outer, inner = (range(h), range(w)) if axis == "row" else (range(w), range(h))
for a in outer:
    runs, cur = [], None
    for b in inner:
        d = D(b, a) if axis == "row" else D(a, b)
        if d >= thr:
            if cur is None:
                cur = [b, b, 0.0]
            cur[1] = b
            cur[2] += d
        elif cur is not None:
            runs.append(cur); cur = None
    if cur is not None:
        runs.append(cur)
    s = "  ".join(f"{r[0]}-{r[1]}({(r[0]+r[1])/2:.1f})" for r in runs)
    print(f"{a:3d}: {s}")
