#!/usr/bin/env python3
"""Render test_score.mei with a built Radif font through Verovio, then screenshot it.

Usage:
    python render_test.py <style_dir> [mei_file]

Writes <style_dir>/dist/verovio_test.svg, verovio_test.html and (if Google Chrome is
installed) verovio_test.png. The PNG comes from headless Chrome so that the web font
embedded by Verovio for <symbol> glyphs inside <ornam>/<dir> is rendered as in a browser.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import verovio

KIT = Path(__file__).resolve().parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def render(style_dir, mei_file=None):
    style_dir = Path(style_dir).resolve()
    meta = json.loads((style_dir / "style.json").read_text())
    fid = meta["id"]
    dist = style_dir / "dist"
    mei = Path(mei_file or KIT / "test_score.mei").read_text()

    tk = verovio.toolkit()
    tk.setOptions(
        {
            "fontAddCustom": [str(dist / f"{fid}.zip")],
            "font": fid,
            "scale": 85,
            "pageWidth": 1700,
            "adjustPageHeight": True,
            "breaks": "auto",
            "header": "none",
            "footer": "none",
            "svgViewBox": False,
        }
    )
    if not tk.loadData(mei):
        sys.exit("Verovio could not load the MEI")
    svg = tk.renderToSVG(1)
    log = tk.getLog()
    (dist / "verovio_test.svg").write_text(svg)
    html = dist / "verovio_test.html"
    html.write_text(
        "<!doctype html><meta charset='utf-8'><body style='margin:0;background:#fff'>"
        f"<div style='padding:10px;font:14px Helvetica'>{meta['family']} — Verovio {tk.getVersion()}</div>{svg}</body>"
    )
    png = dist / "verovio_test.png"
    if Path(CHROME).exists():
        with tempfile.TemporaryDirectory() as prof:
            subprocess.run(
                [CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", "--hide-scrollbars",
                 "--window-size=1500,560", f"--screenshot={png}", html.as_uri()],
                check=False, capture_output=True, timeout=60,
            )
    print(json.dumps({"svg": str(dist / "verovio_test.svg"), "png": str(png) if png.exists() else None,
                      "verovio_log": log.strip()[:2000]}, indent=2))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    render(*sys.argv[1:])
