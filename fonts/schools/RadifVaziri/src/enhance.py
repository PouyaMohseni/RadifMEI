"""Contrast-enhanced, upscaled greyscale views of source scans (writes src/up/<name>_c.png)."""
import sys
from pathlib import Path
from PIL import Image, ImageOps
OSF = Path(__file__).resolve().parents[4] / "osf_upload" / "glyphs"
OUT = Path(__file__).resolve().parent / "up"
for name in sys.argv[1:]:
    im = ImageOps.autocontrast(Image.open(OSF / name).convert("L"), cutoff=2)
    k = max(1, round(480 / max(im.size)))
    im = im.resize((im.width * k, im.height * k), Image.BICUBIC)
    # draw a pixel grid every source pixel*5 for measuring
    im = im.convert("RGB")
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    for x in range(0, im.width, 5 * k):
        d.line([(x, 0), (x, im.height)], fill=(255, 120, 120))
    for y in range(0, im.height, 5 * k):
        d.line([(0, y), (im.width, y)], fill=(255, 120, 120))
    im.save(OUT / (Path(name).stem + "_c.png"))
