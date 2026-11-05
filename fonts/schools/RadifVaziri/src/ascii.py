"""Print a source scan as a darkness map (0-9) for measuring. Usage: ascii.py file [file...]"""
import sys
from pathlib import Path
from PIL import Image, ImageOps
OSF = Path(__file__).resolve().parents[4] / "osf_upload" / "glyphs"
for name in sys.argv[1:]:
    im = ImageOps.autocontrast(Image.open(OSF / name).convert("L"), cutoff=1)
    w, h = im.size
    print("==", name, w, h)
    print("    " + "".join(str(x % 10) for x in range(w)))
    for y in range(h):
        row = "".join(" .:-=+*#%@"[min(9, (255 - im.getpixel((x, y))) * 10 // 256)] for x in range(w))
        print(f"{y:3d} {row}")
