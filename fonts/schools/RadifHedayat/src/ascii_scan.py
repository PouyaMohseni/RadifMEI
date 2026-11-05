"""Print a source scan as ASCII darkness levels with coordinates (tracing aid)."""
import sys
from PIL import Image

SRC = "/Users/home/Desktop/DDMAL/RadifMEI/osf_upload/glyphs/"
name = sys.argv[1]
im = Image.open(SRC + name).convert("L")
w, h = im.size
px = im.load()
vals = sorted(px[x, y] for x in range(w) for y in range(h))
bg = vals[int(len(vals) * 0.7)]
dk = vals[int(len(vals) * 0.01)]
chars = " .:-=+*#%@"
print(name, w, h, "bg", bg, "dark", dk)
print("    " + "".join(str((x // 10) % 10) if x % 10 == 0 else " " for x in range(w)))
print("    " + "".join(str(x % 10) for x in range(w)))
for y in range(h):
    row = ""
    for x in range(w):
        v = (bg - px[x, y]) / max(1, bg - dk)
        v = max(0, min(0.999, v))
        row += chars[int(v * len(chars))]
    print(f"{y:3d} {row}")
