"""Ink runs per row at a 50% threshold (paper/ink estimated from the histogram).
Usage: runs.py file [thr]"""
import sys
from pathlib import Path
from PIL import Image
OSF = Path(__file__).resolve().parents[4] / "osf_upload" / "glyphs"


def runs(row):
    out, s = [], None
    for i, v in enumerate(row + [False]):
        if v and s is None:
            s = i
        if not v and s is not None:
            out.append((s, i - 1))
            s = None
    return out


n = sys.argv[1]
thr = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
im = Image.open(OSF / n).convert("L")
px = sorted(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
paper, ink = px[int(len(px) * 0.8)], px[int(len(px) * 0.005)]
t = ink + (paper - ink) * thr
print("==", n, im.size, "paper", paper, "ink", ink)
for y in range(im.height):
    r = runs([im.getpixel((x, y)) < t for x in range(im.width)])
    if r:
        print(f"  {y:3d} {r}")
