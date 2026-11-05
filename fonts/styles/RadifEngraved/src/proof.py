#!/usr/bin/env python3
"""Proof sheets for Radif Engraved (reads the built dist/RadifEngraved.zip).

    python src/proof.py <vrv_data_dir> <out_dir>

Writes:
  proof_small.png   glyphs at 6, 7, 8 px per staff space next to Leipzig/Bravura neighbours
                    (harmonic, mordents, turn, bows, accent, flat, sharp), then enlarged x4
                    with nearest-neighbour so the pixel pattern can be judged.
  proof_large.png   every glyph at large size with on-curve nodes marked (outline hygiene).
"""

import re
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent.parent
VRV = Path(sys.argv[1])
OUTDIR = Path(sys.argv[2])
OUTDIR.mkdir(parents=True, exist_ok=True)

ORDER = ["E460", "E461", "F5A0", "F5A1", "F5A2", "F5A3", "F5A4", "F5A5", "F5A6", "F5A7", "F5A8", "F5A9"]
NEIGH = [("Leipzig", c) for c in ["E260", "E262", "E612", "E610", "E4A0", "E614", "E56C", "E56D", "E567", "E566"]]


def ours():
    z = zipfile.ZipFile(HERE / "dist" / "RadifEngraved.zip")
    out = {}
    for c in ORDER:
        s = z.read(f"RadifEngraved/{c}.xml").decode()
        out[c] = re.search(r' d="([^"]+)"', s).group(1)
    return out


def ref(font, c):
    s = (VRV / font / f"{c}.xml").read_text()
    return re.search(r' d="([^"]+)"', s).group(1)


def rsvg(svg, png):
    Path(png).with_suffix(".svg").write_text(svg)
    subprocess.run(["rsvg-convert", "-o", str(png), str(Path(png).with_suffix(".svg"))], check=True)


def small():
    g = ours()
    items = [("R", c, g[c]) for c in ORDER] + [(f, c, ref(f, c)) for f, c in NEIGH]
    rows = []
    for ppsp in (6, 7, 8):
        sc = ppsp / 250
        W = int(len(items) * 2.6 * ppsp) + 20
        H = int(9 * ppsp)
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}">',
                 '<rect width="100%" height="100%" fill="white"/>']
        base = H - 2 * ppsp
        for k in range(5):  # a staff for scale
            y = base + 1.0 * ppsp - k * ppsp + 0.5
            parts.append(f'<line x1="0" x2="{W}" y1="{y + 3*ppsp:.1f}" y2="{y + 3*ppsp:.1f}" stroke="#bbb" stroke-width="0.6"/>')
        for i, (fnt, c, d) in enumerate(items):
            x = 10 + i * 2.6 * ppsp
            y = base - (2.5 * ppsp if c in ("E460", "E461", "E260", "E262") else 0)
            col = "black" if fnt == "R" else "#1a4fbf"
            parts.append(f'<g transform="translate({x:.1f},{y:.1f}) scale({sc},{sc})"><path fill="{col}" transform="scale(1,-1)" d="{d}"/></g>')
        parts.append("</svg>")
        p = OUTDIR / f"small_{ppsp}.png"
        rsvg("\n".join(parts), p)
        im = Image.open(p).convert("RGB")
        rows.append(im.resize((im.width * 4, im.height * 4), Image.NEAREST))
        rows.append(im)
    W = max(r.width for r in rows)
    H = sum(r.height for r in rows) + 10 * len(rows)
    sheet = Image.new("RGB", (W, H), "white")
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height + 10
    sheet.save(OUTDIR / "proof_small.png")


def large():
    g = ours()
    sc, cell = 0.5, 360
    cols = 6
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{cols * cell}" height="{2 * cell}">',
             '<rect width="100%" height="100%" fill="white"/>']
    for i, c in enumerate(ORDER):
        x0, y0 = (i % cols) * cell, (i // cols) * cell
        d = g[c]
        nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
        xs, ys = nums[0::2], nums[1::2]
        cx = x0 + cell / 2 - (min(xs) + max(xs)) / 2 * sc
        cy = y0 + cell / 2 + (min(ys) + max(ys)) / 2 * sc
        parts.append(f'<g transform="translate({cx:.1f},{cy:.1f}) scale({sc},{-sc})">'
                     f'<path d="{d}" fill="#ccc" stroke="black" stroke-width="{1.2 / sc:.2f}"/></g>')
        # on-curve points: endpoints of each command
        for m in re.finditer(r"([MLCQZHVmlcqzhv])([^MLCQZHVmlcqzhv]*)", d):
            v = [float(t) for t in re.findall(r"-?\d+(?:\.\d+)?", m.group(2))]
            if len(v) >= 2:
                px, py = v[-2], v[-1]
                parts.append(f'<circle cx="{cx + px * sc:.1f}" cy="{cy - py * sc:.1f}" r="2.2" fill="#d22"/>')
        parts.append(f'<text x="{x0 + 6}" y="{y0 + 16}" font-family="Helvetica" font-size="13">{c}</text>')
    parts.append("</svg>")
    rsvg("\n".join(parts), OUTDIR / "proof_large.png")


if __name__ == "__main__":
    small()
    large()
    print("wrote", OUTDIR / "proof_small.png", OUTDIR / "proof_large.png")
