"""Proof sheets for Radif Manuscript (reads the built dist/RadifManuscript.zip).

python src/preview.py <outdir>
  large.png : every glyph at 0.6 px/unit with on-curve/off-curve points (artefact check)
  small.png : glyphs at 6, 7, 8 px per staff space (nearest-neighbour enlarged x4),
              next to Leipzig harmonic, mordents, turn, down/up bow for comparison
"""
import re, subprocess, sys, zipfile
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
ZIP = HERE / "dist" / "RadifManuscript.zip"
LEIP = Path("/private/tmp/claude-501/-Users-home-Desktop-DDMAL-RadifMEI/b38aad02-3fbf-4142-a59c-68d0549ee351/scratchpad/vrv/data/Leipzig")
out = Path(sys.argv[1])
z = zipfile.ZipFile(ZIP)
ORDER = ["E460", "E461", "F5A0", "F5A1", "F5A2", "F5A3", "F5A4", "F5A5", "F5A6", "F5A7", "F5A8", "F5A9"]
paths = {c: re.search(r' d="([^"]+)"', z.read(f"RadifManuscript/{c}.xml").decode()).group(1) for c in ORDER}
ref = {c: re.search(r' d="([^"]+)"', (LEIP / f"{c}.xml").read_text()).group(1) for c in ["E614", "E56C", "E56D", "E567", "E610", "E612", "E0A4"]}

def rsvg(svg, png):
    f = out / "tmp.svg"; f.write_text(svg)
    subprocess.run(["rsvg-convert", "-o", str(png), str(f)], check=True)

# large sheet with points
sc, cw, ch = 0.6, 420, 460
cells = []
for i, c in enumerate(ORDER):
    x0, y0 = (i % 6) * cw + 40, (i // 6) * ch + 330
    d = paths[c]
    pts = re.findall(r"(-?[\d.]+)[ ,](-?[\d.]+)", d)
    dots = "".join(f'<circle cx="{float(x)}" cy="{float(y)}" r="3" fill="red"/>' for x, y in pts)
    cells.append(f'<g transform="translate({x0},{y0}) scale({sc})"><g transform="scale(1,-1)"><path d="{d}" fill="#bbb" stroke="black" stroke-width="1.5"/>{dots}</g></g>'
                 f'<text x="{x0}" y="{y0 + 110}" font-size="14" font-family="Helvetica">{c} ({len(pts)} pts)</text>')
rsvg(f'<svg xmlns="http://www.w3.org/2000/svg" width="{6 * cw}" height="{2 * ch + 40}"><rect width="100%" height="100%" fill="white"/>{"".join(cells)}</svg>', out / "large.png")

# small sizes, with a staff
rows = []
W = 0
for k, px in enumerate((6, 7, 8)):
    s = px / 250
    y0 = 20 + k * 70
    x = 10
    items = ORDER + ["|"] + list(ref)
    for c in items:
        if c == "|":
            x += 20; continue
        d = paths.get(c) or ref[c]
        yb = y0 + 40 if c not in ("E460", "E461") else y0 + 30
        rows.append(f'<g transform="translate({x},{yb}) scale({s})"><path transform="scale(1,-1)" d="{d}"/></g>')
        x += 2.4 * px + 6
    for l in range(5):
        rows.append(f'<line x1="0" x2="{x}" y1="{y0 + 48 + l * px}" y2="{y0 + 48 + l * px}" stroke="black" stroke-width="{max(0.6, px / 9)}"/>')
    W = max(W, x)
rsvg(f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(W) + 10}" height="240"><rect width="100%" height="100%" fill="white"/>{"".join(rows)}</svg>', out / "small_raw.png")
im = Image.open(out / "small_raw.png")
im.resize((im.width * 4, im.height * 4), Image.NEAREST).save(out / "small.png")
print("ok", out)
