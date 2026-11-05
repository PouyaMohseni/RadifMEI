"""dist/compare.png: one row per drawn glyph -> source scan | drawn glyph | overlay.

The glyph SVG (font units) is mapped back into the scan's pixel grid with the same
mapping that src/glyphs.py used to trace it, so scan and glyph are shown at the same
scale and position. For the accidentals the scan's staff lines are redrawn (grey) under
the glyph, with the pitch line (y = 0) dashed in red.

Run:  python src/compare.py      (needs rsvg-convert)
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from glyphs import GLYPHS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = Path("/Users/home/Desktop/DDMAL/RadifMEI/osf_upload/glyphs")
ROW_H = 300          # display height of every panel
LABEL_W = 300
GAP = 24


def font(size):
    for f in ("/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def glyph_panel(name, scan, w, h, f):
    """Render glyphs/<name>.svg into a w x h panel in scan pixel space scaled by f."""
    body = (ROOT / "glyphs" / f"{name}.svg").read_text()
    inner = re.sub(r"(?s)^.*?<svg[^>]*>", "", body).rsplit("</svg>", 1)[0]
    # units -> scan px: px = u / k + o ; then * f for display
    a, d = f / scan.kx, f / scan.ky
    e, g = f * scan.ox, f * scan.oy
    extra = []
    for row in scan.staff:
        extra.append(f'<line x1="0" x2="{w}" y1="{row * f:.1f}" y2="{row * f:.1f}" stroke="#bbb" stroke-width="3"/>')
    if scan.pitch is not None:
        y = scan.pitch * f
        extra.append(f'<line x1="0" x2="{w}" y1="{y:.1f}" y2="{y:.1f}" stroke="#d33" stroke-width="2" stroke-dasharray="8 6"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
           f'<rect width="{w}" height="{h}" fill="white"/>{"".join(extra)}'
           f'<g transform="matrix({a} 0 0 {d} {e} {g})">{inner}</g></svg>')
    with tempfile.TemporaryDirectory() as t:
        s, p = Path(t) / "g.svg", Path(t) / "g.png"
        s.write_text(svg)
        subprocess.run(["rsvg-convert", "-o", str(p), str(s)], check=True)
        return Image.open(p).convert("RGB")


def main():
    rows = []
    for name, (fn, scan) in GLYPHS.items():
        im = Image.open(SRC / scan.file).convert("L")
        f = ROW_H / im.size[1]
        if im.size[0] * f > 420:
            f = 420 / im.size[0]
        w, h = round(im.size[0] * f), round(im.size[1] * f)
        scan_img = ImageOps.autocontrast(im, cutoff=1).resize((w, h), Image.LANCZOS).convert("RGB")
        g = glyph_panel(name, scan, w, h, f)
        # overlay: scan in grey, glyph as translucent red
        mask = ImageOps.invert(g.convert("L")).point(lambda v: 255 if v > 128 else 0)
        red = Image.new("RGB", (w, h), (220, 30, 30))
        ov = Image.composite(Image.blend(scan_img, red, 0.55), scan_img, mask)
        rows.append((name, scan, scan_img, g, ov))

    pw = max(r[2].size[0] for r in rows)
    W = LABEL_W + 3 * (pw + GAP) + GAP
    H = 70 + len(rows) * (ROW_H + 40)
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    d.text((20, 18), "Radif Hedayat: source scan (Hedayat 1920) | drawn glyph | overlay", fill="black", font=font(26))
    for c, t in enumerate(("source scan", "drawn glyph (same scale)", "overlay (glyph in red)")):
        d.text((LABEL_W + GAP + c * (pw + GAP), 52), t, fill="#555", font=font(16))
    y = 76
    for name, scan, s, g, ov in rows:
        d.text((20, y + 10), name, fill="black", font=font(20))
        d.text((20, y + 40), scan.file, fill="#555", font=font(14))
        note = "accidental: grey = staff lines, red dashes = pitch line" if scan.pitch is not None else "sign"
        d.text((20, y + 62), note, fill="#777", font=font(13))
        for c, img in enumerate((s, g, ov)):
            x = LABEL_W + GAP + c * (pw + GAP)
            sheet.paste(img, (x, y))
            d.rectangle([x - 1, y - 1, x + img.size[0], y + img.size[1]], outline="#ccc")
        y += ROW_H + 40
    out = ROOT / "dist" / "compare.png"
    sheet.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
