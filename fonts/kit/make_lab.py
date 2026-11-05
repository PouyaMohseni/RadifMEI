#!/usr/bin/env python3
"""Assemble the Radif Glyph Lab page from the built font styles.

Usage:
    python make_lab.py <out.html> <style_dir> [<style_dir> ...]

Each style dir needs style.json and dist/ (from build_font.py). The page embeds every style's
WOFF2 (for the specimen table) and Verovio zip (for live engraving of demo_phrase.mei).
"""

import base64
import html
import json
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
SPEC = json.loads((KIT / "spec.json").read_text())
VEROVIO_JS_VERSION = "6.3.0"

GROUPS = [
    ("Acc", "Accidentals (Acc)", ["accidentalKoron", "accidentalSori"]),
    ("St", "Stroke (St)", ["radifMezrabRast", "radifMezrabChap"]),
    ("CS", "Compound stroke (CS)", ["radifRiz", "radifDorrab"]),
    ("Aux", "Auxiliary-note figures (Aux)", ["radifTekiyeh", "radifEshareBePayin", "radifEshareBeBalaOPayin", "radifEshareBePayinOBala"]),
    ("Vib", "Vibrato (Vib)", ["radifNaleh", "radifMalesh"]),
]

MEI_TODAY = {
    "accidentalKoron": '@accid="koron"',
    "accidentalSori": '@accid="sori"',
    "radifMezrabRast": '<artic class="#st.rast" glyph.num="U+F5A0"/>',
    "radifMezrabChap": '<artic class="#st.chap" glyph.num="U+F5A1"/>',
    "radifRiz": '<artic class="#cs.riz" glyph.num="U+F5A2"/>',
    "radifDorrab": '<artic class="#cs.dorrab" glyph.num="U+F5A3"/>',
    "radifTekiyeh": '<ornam class="#aux.type1"><symbol glyph.num="U+F5A4"/>',
    "radifEshareBePayin": '<ornam class="#aux.type2"><symbol glyph.num="U+F5A5"/>',
    "radifEshareBeBalaOPayin": '<mordent form="upper" class="#aux.type3" …/>',
    "radifEshareBePayinOBala": '<mordent form="lower" class="#aux.type4" …/>',
    "radifNaleh": '<ornam class="#vib.light"><symbol glyph.num="U+F5A8"/>',
    "radifMalesh": '<ornam class="#vib.strong"><symbol glyph.num="U+F5A9"/>',
}

TERMS = {
    "accidentalKoron": "Koron", "accidentalSori": "Sori",
    "radifMezrabRast": "Mezrāb-e rāst", "radifMezrabChap": "Mezrāb-e chap",
    "radifRiz": "Riz", "radifDorrab": "Dorrāb", "radifTekiyeh": "Tekiyeh",
    "radifEshareBePayin": "Eshāreh be pāyin", "radifEshareBeBalaOPayin": "Eshāreh be bālā o pāyin",
    "radifEshareBePayinOBala": "Eshāreh be pāyin o bālā", "radifNaleh": "Nāleh", "radifMalesh": "Mālesh",
}

GLOSS = {
    "accidentalKoron": "microtonal flat", "accidentalSori": "microtonal sharp",
    "radifMezrabRast": "right stroke (down on tar)", "radifMezrabChap": "left stroke (up on tar)",
    "radifRiz": "tremolo", "radifDorrab": "right–left–right triple stroke",
    "radifTekiyeh": "type 1: main note, then upper neighbour", "radifEshareBePayin": "type 2: main note, then lower neighbour",
    "radifEshareBeBalaOPayin": "type 3: main–upper–main", "radifEshareBePayinOBala": "type 4: main–lower–main",
    "radifNaleh": "light vibrato", "radifMalesh": "strong vibrato",
}


def main(out, style_dirs):
    spec = {g["name"]: g for g in SPEC["glyphs"]}
    styles = []
    for d in map(Path, style_dirs):
        meta = json.loads((d / "style.json").read_text())
        fid = meta["id"]
        dist = d / "dist"
        styles.append(
            dict(
                id=fid,
                family=meta["family"],
                desc=meta.get("description", ""),
                woff2=base64.b64encode((dist / f"{fid}.woff2").read_bytes()).decode(),
                zip=base64.b64encode((dist / f"{fid}.zip").read_bytes()).decode(),
                smufl=json.loads((dist / f"{fid}_metadata.json").read_text()),
                school=meta.get("school"),
            )
        )
    for s in styles:
        st = s["smufl"].get("radif", {}).get("glyphs", {})
        s["status"] = {n: v.get("status", "drawn") for n, v in st.items()}
        s["label"] = s["school"] + " school" if s["school"] else "Consensus"
        drawn = sum(1 for v in s["status"].values() if v == "drawn")
        s["count"] = (f"{drawn} of 12 signs from the school's sources" if s["school"]
                      else "majority form of each sign across the 29 editions")

    faces = "\n".join(
        f"@font-face {{ font-family: '{s['id']}'; src: url(data:font/woff2;base64,{s['woff2']}) format('woff2'); font-display: block; }}"
        for s in styles
    )
    panels = "\n      ".join(
        f'<article class="render"><div class="render-head"><b>{html.escape(s["label"])}</b>'
        f'<span>{html.escape(s["count"])}</span></div>'
        f'<div class="score" id="score-{s["id"]}"><div class="placeholder">Engraving…</div></div></article>'
        for s in styles
    )
    headers = "".join(f'<th scope="col" class="sty">{html.escape(s["label"].replace(" school", ""))}</th>' for s in styles)
    rows = []
    for _, label, names in GROUPS:
        rows.append(f'<tr class="group"><th colspan="{2 + len(styles)}" scope="rowgroup">{html.escape(label)}</th></tr>')
        for n in names:
            g = spec[n]
            cells = []
            for s in styles:
                bb = s["smufl"]["glyphBBoxes"].get(n)
                if not bb:
                    cells.append('<td class="glyph">–</td>')
                    continue
                center_em = (bb["bBoxSW"][1] + bb["bBoxNE"][1]) / 2 * 0.25
                ch = f"&#x{g['codepoint'][2:]};"
                ghost = s["status"].get(n) == "ghost"
                cells.append(
                    f'<td class="glyph{" ghost" if ghost else ""}"><span class="g" style="font-family:\'{s["id"]}\';transform:translateY({center_em:.3f}em)" '
                    f'aria-label="{html.escape(TERMS[n])}, {html.escape(s["label"])}{": not written in this school" if ghost else ""}">{ch}</span>'
                    + ('<span class="gl">not in school</span>' if ghost else "")
                    + "</td>"
                )
            rows.append(
                "<tr>"
                f'<td class="term"><span class="name">{TERMS[n]}</span><span class="fa">{g["persian"]}</span>'
                f'<div class="gloss">{html.escape(GLOSS[n])} · <span class="mono">{g["semantic_id"]}</span></div></td>'
                f'<td class="enc"><code>{html.escape(MEI_TODAY[n])}</code><div class="cp">{g["codepoint"]} {n}</div></td>'
                + "".join(cells)
                + "</tr>"
            )
    notes = "\n      ".join(
        f'<p><b>{html.escape(s["label"])}.</b> {html.escape(s["desc"])}</p>' for s in styles
    )
    demo = (KIT / "demo_phrase.mei").read_text()
    page = (KIT / "lab_template.html").read_text()
    for k, v in {
        "{{FONT_FACES}}": faces,
        "{{RENDER_PANELS}}": panels,
        "{{STYLE_HEADERS}}": headers,
        "{{TABLE_ROWS}}": "\n          ".join(rows),
        "{{STYLE_NOTES}}": notes,
        "{{STYLES_JSON}}": json.dumps([{"id": s["id"], "zip": s["zip"]} for s in styles]),
        "{{DEMO_JSON}}": json.dumps(demo),
        "{{VEROVIO_VERSION}}": VEROVIO_JS_VERSION,
    }.items():
        page = page.replace(k, v)
    Path(out).write_text(page)
    print(f"wrote {out} ({len(page) / 1024:.0f} KB, {len(styles)} styles)")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
