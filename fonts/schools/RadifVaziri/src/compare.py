#!/usr/bin/env python3
"""Build dist/compare.png: one row per drawn glyph with
   (1) the source scan, (2) the scan with the glyph outline overlaid in red, (3) the glyph
   rendered in black at the same scale.
Glyphs traced in a scan's pixel frame (src/frames.json) are overlaid exactly in that frame;
the three school-edition glyphs are fitted to the representative scan's ink box.

Usage:  python src/compare.py   (after src/make_glyphs.py; needs rsvg-convert)
"""

import base64
import io
import json
import re
import subprocess
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OSF = ROOT.parents[2] / "osf_upload" / "glyphs"
STYLE = json.loads((ROOT / "style.json").read_text())
FRAMES = json.loads((HERE / "frames.json").read_text())

ROW_H, CELL_W, LABEL_W, BOX = 250, 290, 330, 220


def ink_bbox(im):
    g = im.convert("L")
    px = sorted(g.get_flattened_data())
    paper, ink = px[int(len(px) * 0.8)], px[int(len(px) * 0.005)]
    t = ink + (paper - ink) * 0.5
    W, H = g.size
    cols = [x for x in range(W) if sum(g.getpixel((x, y)) < t for y in range(H)) >= 2]
    rows = [y for y in range(H) if sum(g.getpixel((x, y)) < t for x in range(W)) >= 2]
    return min(cols), min(rows), max(cols) + 1, max(rows) + 1


def b64png(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")


names = [n for n in FRAMES]
H = 70 + ROW_H * len(names) + 20
W = LABEL_W + 3 * CELL_W + 20
out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}">',
       f'<rect width="{W}" height="{H}" fill="white"/>',
       f'<text x="16" y="32" font-family="Helvetica" font-size="22" font-weight="bold">{STYLE["family"]}: source scan vs. drawn glyph</text>',
       f'<text x="{LABEL_W + 10}" y="58" font-family="Helvetica" font-size="13" fill="#555">source scan</text>',
       f'<text x="{LABEL_W + CELL_W + 10}" y="58" font-family="Helvetica" font-size="13" fill="#555">scan + glyph outline (red)</text>',
       f'<text x="{LABEL_W + 2 * CELL_W + 10}" y="58" font-family="Helvetica" font-size="13" fill="#555">glyph, same scale</text>']

for i, name in enumerate(names):
    fr = FRAMES[name]
    y0 = 70 + i * ROW_H
    svg = (ROOT / "glyphs" / f"{name}.svg").read_text()
    d = re.search(r'<path d="([^"]+)"', svg).group(1)
    gx0, gy0, gx1, gy1 = fr["bounds"]
    scan = Image.open(OSF / fr["scan"]).convert("RGB")
    k = min(BOX / scan.height, (CELL_W - 30) / scan.width)
    sw, sh = scan.width * k, scan.height * k
    big = scan.resize((round(sw), round(sh)), Image.LANCZOS)
    data = b64png(big)
    # glyph units -> scan pixels
    if fr["frame"]:
        s, ox, oy = fr["frame"]
        a, e, f_ = 1 / s, ox, oy                     # px = u / s + o
    else:
        bx0, by0, bx1, by1 = ink_bbox(scan)
        a = (by1 - by0) / (gy1 - gy0)
        e = (bx0 + bx1) / 2 - (gx0 + gx1) / 2 * a
        f_ = by0 - gy0 * a
    # scan pixels -> display px: * k
    T = f"matrix({a * k:.5f},0,0,{a * k:.5f},{e * k:.3f},{f_ * k:.3f})"
    cy = y0 + (ROW_H - sh) / 2
    for col in range(3):
        cx = LABEL_W + col * CELL_W + (CELL_W - sw) / 2
        out.append(f'<rect x="{LABEL_W + col * CELL_W + 6}" y="{y0 + 4}" width="{CELL_W - 12}" height="{ROW_H - 8}" fill="none" stroke="#ddd"/>')
        if col < 2:
            out.append(f'<image x="{cx:.1f}" y="{cy:.1f}" width="{sw:.1f}" height="{sh:.1f}" xlink:href="data:image/png;base64,{data}"/>')
        if col == 1:
            out.append(f'<g transform="translate({cx:.1f},{cy:.1f})"><path transform="{T}" d="{d}" fill="none" stroke="#e00" stroke-width="{1.6 / (a * k):.2f}"/></g>')
        if col == 2:
            out.append(f'<g transform="translate({cx:.1f},{cy:.1f})"><path transform="{T}" d="{d}" fill="black"/></g>')
    src = STYLE["sources"].get(name, "")
    out.append(f'<text x="16" y="{y0 + 40}" font-family="Helvetica" font-size="16" font-weight="bold">{name}</text>')
    words, line, lines = src.split(" "), "", []
    for w in words:
        if len(line) + len(w) > 44:
            lines.append(line)
            line = ""
        line += w + " "
    lines.append(line)
    for j, ln in enumerate(lines[:6]):
        out.append(f'<text x="16" y="{y0 + 64 + j * 17}" font-family="Helvetica" font-size="12.5" fill="#333">{esc(ln.strip())}</text>')
    out.append(f'<text x="16" y="{y0 + 64 + 6 * 17 + 6}" font-family="Helvetica" font-size="11.5" fill="#888">scan: {esc(fr["scan"])}</text>')
    out.append(f'<text x="16" y="{y0 + 64 + 7 * 17 + 6}" font-family="Helvetica" font-size="11.5" fill="#888">'
               f'{(gx1 - gx0) / 250:.2f} x {(gy1 - gy0) / 250:.2f} sp{"" if fr["frame"] else " (fitted to scan ink box)"}</text>')
out.append("</svg>")
sheet = ROOT / "dist" / "compare.svg"
sheet.parent.mkdir(exist_ok=True)
sheet.write_text("\n".join(out))
subprocess.run(["rsvg-convert", "-o", str(ROOT / "dist" / "compare.png"), str(sheet)], check=True)
sheet.unlink()
print("wrote", ROOT / "dist" / "compare.png")
