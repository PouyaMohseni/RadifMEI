#!/usr/bin/env python3
"""Build, validate, check and render the encoding examples.

Usage: python build_examples.py [profile ...]     (default: every profile whose font is built)

For each examples/src/*.mei:
  1. insert radif-taxonomy.xml at <!--RADIF-TAXONOMY-->, and an edition's record at
     <!--WORK:…-->, <!--MANIFESTATION:…-->, <!--CONVENTIONS:…--> (edition_header.py)  -> examples/<name>.mei
  2. validate against MEI 5.1 (schema/mei-all-5.1.rng)
  3. run the grammar checker (radif_check.py) and print each note's record
  4. for each school profile: prepare (render/prepare.py), engrave with Verovio and that
     school's font, and screenshot all schools on one sheet  -> examples/png/<name>.png
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import verovio
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "render"))
import edition_header  # noqa: E402
import expand_repeats  # noqa: E402
import prepare  # noqa: E402
import radif_check  # noqa: E402

FONTS = ROOT.parent / "fonts"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
RNG = ROOT / "schema" / "mei-all-5.1.rng"


def font_zip(font_id):
    for base in ("styles", "schools"):
        z = FONTS / base / font_id / "dist" / f"{font_id}.zip"
        if z.exists():
            return z
    return None


def font_codepoints(font_id):
    for base in ("styles", "schools"):
        m = FONTS / base / font_id / "dist" / f"{font_id}_metadata.json"
        if m.exists():
            meta = json.loads(m.read_text())
            spec = {g["name"]: g["codepoint"] for g in json.loads((FONTS / "kit" / "spec.json").read_text())["glyphs"]}
            return [spec[n] for n in meta["glyphBBoxes"] if n in spec]
    return []


def engrave(mei_text, font_id, performed=False):
    tk = verovio.toolkit()
    opts = {"scale": 70, "pageWidth": 2000, "adjustPageHeight": True, "breaks": "auto",
            "header": "none", "footer": "none", "svgViewBox": False}
    if performed:
        opts["choiceXPathQuery"] = ["./expan"]
    z = font_zip(font_id)
    if z:
        opts.update({"fontAddCustom": [str(z)], "font": font_id})
    tk.setOptions(opts)
    tk.loadData(mei_text)
    return tk.renderToSVG(1), tk.getLog().strip()


def main(profiles_wanted):
    taxonomy = (ROOT / "radif-taxonomy.xml").read_text().replace(' xmlns="http://www.music-encoding.org/ns/mei"', "")
    rng = etree.RelaxNG(etree.parse(str(RNG)))
    profiles = sorted((ROOT / "render" / "profiles").glob("*.json"))
    failures = 0
    for src in sorted((ROOT / "examples" / "src").glob("*.mei")):
        out = ROOT / "examples" / src.name
        out.write_text(edition_header.expand(src.read_text().replace("<!--RADIF-TAXONOMY-->", taxonomy.strip())))
        built = etree.parse(str(out))
        for line in expand_repeats.expand(built):
            print("   expand", line)
        built.write(str(out), xml_declaration=True, encoding="UTF-8")
        ok = rng.validate(etree.parse(str(out)))
        print(f"\n== {out.name}: MEI 5.1 {'valid' if ok else 'INVALID'}")
        for e in list(rng.error_log)[:6]:
            print("   ", e.line, e.message[:160])
        failures += 0 if ok else 1
        failures += radif_check.main([str(out)])

        panels = []
        for pf in profiles:
            prof = json.loads(pf.read_text())
            if profiles_wanted and prof["school"] not in profiles_wanted:
                continue
            if not font_zip(prof["font"]):
                continue
            prof["font_glyphs"] = font_codepoints(prof["font"])
            doc = etree.parse(str(out))
            log = prepare.prepare(doc, prof)
            prepared = etree.tostring(doc, xml_declaration=True, encoding="UTF-8").decode()
            (ROOT / "examples" / "png" / f"{src.stem}.{prof['school']}.render.mei").write_text(prepared)
            svg, vlog = engrave(prepared, prof["font"])
            note = f"{prof['school']} profile · font {prof['font']}" + (f" · {'; '.join(log)}" if log else "")
            panels.append(f"<div class='p'><div class='l'>{note}</div>{svg}</div>")
            if vlog:
                print(f"   verovio ({prof['school']}): {vlog[:200]}")
        if panels and etree.parse(str(out)).xpath("//m:choice", namespaces={"m": "http://www.music-encoding.org/ns/mei"}):
            svg, _ = engrave(out.read_text(), "RadifEngraved", performed=True)
            panels.append(f"<div class='p'><div class='l'>performed: the same file with every repeat written out "
                          f"(Verovio choiceXPathQuery ./expan)</div>{svg}</div>")
        if panels and Path(CHROME).exists():
            html = ROOT / "examples" / "png" / f"{src.stem}.html"
            html.write_text("<!doctype html><meta charset='utf-8'><style>body{margin:0;font:13px Helvetica;background:#fff}"
                            ".p{padding:6px 12px;border-bottom:1px solid #ddd}.l{color:#555}</style>" + "".join(panels))
            png = ROOT / "examples" / "png" / f"{src.stem}.png"
            with tempfile.TemporaryDirectory() as prof_dir:
                subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={prof_dir}",
                                "--hide-scrollbars", f"--window-size=1500,{300 * len(panels) + 40}",
                                f"--screenshot={png}", html.as_uri()], capture_output=True, timeout=90)
            print(f"   rendered {len(panels)} profile(s) -> {png.relative_to(ROOT)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
