#!/usr/bin/env python3
"""Small-size legibility check: render the built glyphs next to confusable Leipzig glyphs at
6 and 8 px per staff space (plus a 40 px reference row), and save an enlarged PNG.

Usage:  python src/legibility.py <leipzig_dir> <out.png>
  <leipzig_dir> = Verovio data/Leipzig folder (<CODE>.xml files)
"""

import re
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

STYLE = Path(__file__).resolve().parent.parent
FID = "RadifGeometric"

OURS = ["E460", "E461", "F5A0", "F5A1", "F5A2", "F5A3", "F5A4", "F5A5", "F5A6", "F5A7", "F5A8", "F5A9"]
THEIRS = [("E260", "flat"), ("E262", "sharp"), ("E612", "upbow"), ("E614", "harmonic"),
          ("E56D", "mordent"), ("E56C", "shorttrill"), ("E567", "turn"), ("E4C0", "fermata")]


def ours():
    z = zipfile.ZipFile(STYLE / "dist" / f"{FID}.zip")
    return {c: re.search(r' d="([^"]+)"', z.read(f"{FID}/{c}.xml").decode()).group(1) for c in OURS}


def theirs(leipzig):
    return {c: re.search(r' d="([^"]+)"', (Path(leipzig) / f"{c}.xml").read_text()).group(1) for c, _ in THEIRS}


def row(paths, px_per_sp, y, out):
    s = px_per_sp / 250
    x = 4
    for d in paths:
        out.append(f'<path transform="translate({x:.2f},{y:.2f}) scale({s},{-s})" d="{d}"/>')
        x += 3.0 * px_per_sp
    return x


def main(leipzig, png):
    a, b = ours(), theirs(leipzig)
    svgs = []
    for px in (6, 8, 40):
        h = int(px * 3.2)
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(px * 3 * 21)}" height="{h}">',
               f'<rect width="100%" height="100%" fill="white"/>']
        row([a[c] for c in OURS] + [b[c] for c, _ in THEIRS], px, px * 2.2, out)
        out.append("</svg>")
        f = Path(png).with_suffix(f".{px}.svg")
        f.write_text("\n".join(out))
        subprocess.run(["rsvg-convert", "-o", str(f.with_suffix(".png")), str(f)], check=True)
        svgs.append(f.with_suffix(".png"))
    ims = [Image.open(p).convert("L") for p in svgs]
    ims = [ims[0].resize((ims[0].width * 6, ims[0].height * 6), Image.NEAREST),
           ims[1].resize((ims[1].width * 4, ims[1].height * 4), Image.NEAREST), ims[2]]
    W = max(i.width for i in ims)
    sheet = Image.new("L", (W, sum(i.height + 10 for i in ims)), 255)
    y = 0
    for i in ims:
        sheet.paste(i, (0, y))
        y += i.height + 10
    sheet.save(png)
    print(png)


if __name__ == "__main__":
    main(*sys.argv[1:])
