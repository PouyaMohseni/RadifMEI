"""Binary ink map of a source scan, thresholded halfway between paper and ink, upsampled 2x
(bicubic) so edges can be read to half a pixel. Usage: binmap.py file [thr=0.5]"""
import sys
from pathlib import Path
from PIL import Image
OSF = Path(__file__).resolve().parents[4] / "osf_upload" / "glyphs"
name = sys.argv[1]
thr = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
im = Image.open(OSF / name).convert("L")
px = sorted(im.getdata())
paper, ink = px[int(len(px) * 0.80)], px[int(len(px) * 0.01)]
t = ink + (paper - ink) * thr
im2 = im.resize((im.width * 2, im.height * 2), Image.BICUBIC)
print(name, "paper", paper, "ink", ink, "thr", round(t))
print("     " + "".join(str((x // 2) % 10) if x % 2 == 0 else " " for x in range(im2.width)))
for y in range(im2.height):
    row = "".join("#" if im2.getpixel((x, y)) < t else "." for x in range(im2.width))
    if "#" in row:
        print(f"{y/2:5.1f}" + row)
