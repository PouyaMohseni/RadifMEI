"""Preview sheet: every glyph large, then at small sizes (staff space 6, 8, 12 px) next to
Leipzig reference glyphs, to check weight and distinctness.

Usage: python src/preview.py <out.png> [vrv_data_dir]
"""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GL = HERE.parent / "glyphs"
sys.path.insert(0, str(HERE))
from glyphs import GLYPHS  # noqa: E402

VRV = Path(sys.argv[2]) if len(sys.argv) > 2 else None


def glyph_d(name):
    s = (GL / f"{name}.svg").read_text()
    return re.search(r' d="([^"]+)"', s).group(1)


def bounds(d):
    nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", d)]
    xs, ys = nums[0::2], nums[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def ref_d(code):
    x = (VRV / "Leipzig" / f"{code}.xml").read_text()
    return re.search(r' d="([^"]+)"', x).group(1)


names = list(GLYPHS)
out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1800" height="1000"><rect width="100%" height="100%" fill="white"/>']
# large row(s): scale 0.45
sc = 0.45
for i, n in enumerate(names):
    d = glyph_d(n)
    x0, y0, x1, y1 = bounds(d)
    cx, cy = 75 + (i % 12) * 145, 170
    out.append(f'<g transform="translate({cx - (x0 + x1) / 2 * sc:.1f},{cy - (y0 + y1) / 2 * sc:.1f}) scale({sc})"><path d="{d}"/></g>')
    out.append(f'<text x="{cx - 60}" y="330" font-family="Helvetica" font-size="10">{n[5:] if n.startswith("radif") else n}</text>')
# small sizes on staves
refs = ["E0A4", "E614", "E56C", "E56D", "E567", "E4AC", "E4A0", "E566"] if VRV else []
y = 380
for ss in (6, 8, 12, 20):
    s = ss / 250
    for k in range(5):
        out.append(f'<line x1="20" x2="1780" y1="{y + 3 * ss + k * ss}" y2="{y + 3 * ss + k * ss}" stroke="black" stroke-width="{max(0.6, ss * 0.12):.2f}"/>')
    x = 30
    for n in names:
        d = glyph_d(n)
        x0, y0, x1, y1 = bounds(d)
        # notehead on middle line
        if n.startswith("accidental"):
            out.append(f'<g transform="translate({x - x0 * s:.1f},{y + 5 * ss:.1f}) scale({s})"><path d="{d}"/></g>')
            hx = x + (x1 - x0) * s + 0.3 * ss
        else:
            out.append(f'<g transform="translate({x - x0 * s:.1f},{y + 2 * ss - y1 * s:.1f}) scale({s})"><path d="{d}"/></g>')
            hx = x
        if VRV:
            out.append(f'<g transform="translate({hx:.1f},{y + 5 * ss:.1f}) scale({s},{-s})"><path d="{ref_d("E0A4")}"/></g>')
        x += max((x1 - x0) * s, 300 * s) + 2.2 * ss + (1.2 * ss if n.startswith("accidental") else 0)
    x += 2 * ss
    for c in refs:
        out.append(f'<g transform="translate({x:.1f},{y + 2 * ss:.1f}) scale({s},{-s})"><path d="{ref_d(c)}"/></g>')
        x += 3 * ss
    y += 11 * ss + 25
out.append("</svg>")
svg = Path(sys.argv[1]).with_suffix(".svg")
svg.write_text("\n".join(out))
subprocess.run(["rsvg-convert", "-o", sys.argv[1], str(svg)], check=True)
