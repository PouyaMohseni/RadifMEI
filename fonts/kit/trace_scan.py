#!/usr/bin/env python3
"""Trace a sign from its scan (osf_upload/glyphs/<file>) into an SVG glyph drawing.

Used by the school fonts for signs that are drawn from one book's print (src/book_glyphs.py).
The scan is upscaled, lightly blurred and cut at the mid-grey between paper and ink, and the
outline is followed with marching squares, so the glyph keeps the book's own shape: its
thickness, its slant, the shape of its ends. Holes are kept (fill-rule evenodd).

    trace("vohdani-1997_ds_eco.jpg", height_sp=1.2)          -> SVG <path> element
    trace(..., box=(x0, y0, x1, y1))   only this part of the scan (source pixels)
    trace(..., erase=[(x0, y0, x1, y1), ...])   white out stray marks first
    trace(..., width_sp=…)   scale by width instead of height

1 staff space = 250 font units (spec.json).
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from skimage import measure

OSF = Path(__file__).resolve().parents[2] / "osf_upload" / "glyphs"
SP = 250
UP = 8


def _ink(file, box, erase):
    im = Image.open(OSF / file).convert("L")
    if erase:
        im = im.copy()
        for r in erase:
            im.paste(255, tuple(r))
    if box:
        im = im.crop(box)
    w, h = im.size
    im = im.resize((w * UP, h * UP), Image.BICUBIC).filter(ImageFilter.GaussianBlur(UP * 0.45))
    a = np.asarray(im, dtype=float)
    paper, ink = np.percentile(a, 92), np.percentile(a, 0.5)
    a = (paper - a) / max(1.0, paper - ink)  # 1 = ink, 0 = paper
    return np.pad(a, 2), (w, h)


def trace(file, height_sp=None, width_sp=None, box=None, erase=None, level=0.5, min_area=6.0, tol=0.35, k=None, origin=None):
    """origin=(x, y) in source pixels (after box) becomes (0, 0), with k font units per pixel:
    for accidentals, whose (0, 0) is the pitch line."""
    a, _ = _ink(file, box, erase)
    contours = [c for c in measure.find_contours(a, level) if len(c) > 8]
    polys = []
    for c in contours:
        c = measure.approximate_polygon(c, tolerance=tol * UP)
        ys, xs = c[:, 0], c[:, 1]
        area = 0.5 * abs(np.dot(xs, np.roll(ys, 1)) - np.dot(ys, np.roll(xs, 1))) / UP / UP
        if area >= min_area:
            polys.append(c)
    if not polys:
        raise ValueError(f"{file}: no ink found")
    pts = np.concatenate(polys)
    y0, x0 = pts.min(0)
    y1, x1 = pts.max(0)
    if origin:  # pixel coordinates in the padded, upscaled array
        x0, y0 = (origin[0] * UP + 2), (origin[1] * UP + 2)
        k = k / UP
    elif width_sp:
        k = width_sp * SP / (x1 - x0)
    else:
        k = (height_sp or 1.0) * SP / (y1 - y0)
    d = []
    for c in polys:
        d.append("M" + " L".join(f"{(x - x0) * k:.1f},{(y - y0) * k:.1f}" for y, x in c) + " Z")
    return f'<path fill="black" fill-rule="evenodd" d="{" ".join(d)}"/>'


def svg(body, note):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-100 -100 1400 1400">\n'
            f"<!-- {note} -->\n{body}\n</svg>\n")
