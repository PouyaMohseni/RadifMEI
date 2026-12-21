#!/usr/bin/env python3
"""Build RadifText: its data file, its tests, and the live editor page.

Usage: python build.py

  1. radiftext-data.js   grammar tokens, taxonomy, every edition's record (edition_header.py),
                         display profiles, read by radiftext.js in node and in the browser
  2. examples/*.rt       converted with node -> out/*.mei, validated against MEI 5.1,
                         repeats written out, and checked with radif_check.py (no errors allowed)
  3. radif-editor.html   the editor: RadifText on the left, the notation, the checker's messages
                         and the MEI on the right (Verovio + the school fonts, all inline)
"""

import base64
import hashlib
import shutil
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from lxml import etree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "render"))
import edition_header  # noqa: E402
import expand_repeats  # noqa: E402
import prepare  # noqa: E402
import radif_check  # noqa: E402

G = json.loads((ROOT / "grammar.json").read_text())
NS = {"m": "http://www.music-encoding.org/ns/mei"}
XMLID = "{http://www.w3.org/XML/1998/namespace}id"
FONTS = ROOT.parent / "fonts"
VEROVIO = "6.3.0"
SCHOOLS = [("consensus", "RadifEngraved", "styles"), ("vaziri", "RadifVaziri", "schools"), ("hedayat", "RadifHedayat", "schools"), ("during", "RadifDuring", "schools"), ("talai", "RadifTalai", "schools"), ("western", "RadifWestern", "schools"),
           ("massoudieh", "RadifEngraved", "styles")]


# books that print an accidental once and let it hold for that note to the end of the system (as Western print does
# to the barline): the notes after it sound it; every other book prints the accidental on each note that has it
ACCID_HOLDS = {"Talai 1995", "Barkhordar 2018", "Azadehfar 2024"}  # the piano books: engraved by notation software, the Western rule
# books that print the finger numbers over the notes (every other book: under the staff), and those that print them in Persian digits
FINGERS_ABOVE = {"Lashgari 2003"}
PERSIAN_DIGITS = {"Vohdani 1997"}


def data():
    taxonomy = (ROOT / "radif-taxonomy.xml").read_text().replace(' xmlns="http://www.music-encoding.org/ns/mei"', "").strip()
    tax = etree.parse(str(ROOT / "radif-taxonomy.xml"))
    modes = {}
    for c in tax.xpath("//m:taxonomy[@xml:id='radif-modes']//m:category", namespaces=NS):
        modes[c.get(XMLID)] = {"kind": c.get("type"), "name": c.findtext("m:label", namespaces=NS)}
    editions = {}
    for e in edition_header.M["edition"]:
        P = edition_header.parts(e["id"])
        tr = next(t for t in edition_header.M["transcription"] if t["id"] == e["transcription"])
        ids = re.findall(r'xml:id="(conv|unc)\.' + re.escape(P["sid"]) + r'\.([^"]+)"', P["conventions"])
        editions[e["id"]] = dict(sid=P["sid"], instrument=(P["instrument"] or "").lower(), school=edition_header.slug(tr["transcription_school"]),
                                 work=P["work"], manifestation=P["manifestation"], conventions=P["conventions"],
                                 conv=[i for k, i in ids if k == "conv"], unc=[i for k, i in ids if k == "unc"],
                                 accid_holds=e["id"] in ACCID_HOLDS,
                                 **({"fingers": "above"} if e["id"] in FINGERS_ABOVE else {}), **({"digits": "persian"} if e["id"] in PERSIAN_DIGITS else {}),
                                 # the grammar heads this book prints under the note (its positional_rule "below")
                                 below=sorted({t for c in edition_header.M["transcription_convention"]
                                               if c["edition"] == e["id"] and c.get("positional_rule") == "below"
                                               for t in G["dataset_aliases"].get(c["semantic_id"], c["semantic_id"]).replace("|", " ").split()
                                               if t in [h for ty in G["types"].values() for h in ty["heads"]]}))
    heads = [h for t in G["types"].values() for h in t["heads"]]
    tokens = heads + [f for t in G["types"].values() for f in t.get("facets", {})]
    profiles = {s: json.loads((ROOT / "render" / "profiles" / f"{s}.json").read_text()) for s, _, _ in SCHOOLS}
    # the forms single books print instead of their school's (fonts/kit/spec.json "optional" with "books")
    spec = json.loads((FONTS / "kit" / "spec.json").read_text())
    book_forms = [dict(tokens=g["semantic_id"].split(), glyph=g["codepoint"], books=g["books"], school=edition_header.slug(g["school"]), name=g.get("name", g.get("form")),
                       **({"named": g["named"]} if g.get("named") else {}))
                  for g in spec.get("optional", []) + spec.get("book_forms_smufl", []) if g.get("books") and not g.get("combined")]
    return dict(taxonomy=taxonomy, modes=modes, editions=editions, heads=heads, tokens=tokens, profiles=profiles, bookForms=book_forms,
                accidGlyph=prepare.ACCID_GLYPH)


def write_data(d):
    js = "/* Generated by build.py from grammar.json, radif-taxonomy.xml and radif_model.json. Do not edit. */\n"
    js += "(function (root) {\n  const DATA = " + json.dumps(d, ensure_ascii=False) + ";\n"
    js += '  if (typeof module === "object" && module.exports) module.exports = DATA; else root.RADIF_DATA = DATA;\n'
    js += '})(typeof self !== "undefined" ? self : this);\n'
    (HERE / "radiftext-data.js").write_text(js)
    return js


def check_examples():
    rng = etree.RelaxNG(etree.parse(str(ROOT / "schema" / "mei-all-5.1.rng")))
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    for school in (ROOT / "examples").glob("00-school-*.mei"):  # so derived_from links resolve
        (out / school.name).write_bytes(school.read_bytes())
    failures = []
    for rt in sorted((HERE / "examples").glob("*.rt")):
        r = subprocess.run(["node", str(HERE / "radiftext.js"), str(rt)], capture_output=True, text=True)
        print(f"== {rt.name}")
        if r.stderr.strip():
            print("  " + r.stderr.strip().replace("\n", "\n  "))
        if r.returncode:
            failures.append(f"{rt.name}: conversion errors")
            continue
        doc = etree.ElementTree(etree.fromstring(r.stdout.encode()))
        expand_repeats.expand(doc)
        target = out / (rt.stem + ".mei")
        doc.write(str(target), xml_declaration=True, encoding="UTF-8")
        if not rng.validate(doc):
            failures.append(f"{rt.name}: not valid MEI 5.1: {[e.message for e in rng.error_log][:3]}")
        c = radif_check.Checker(target)
        records, spans = c.run()
        for rec in records:
            print(f"  {rec['note']:<6} {radif_check.fmt(rec['N'])}" + (f"  also {rec['declared']}" if rec.get("declared") else ""))
        for s in spans:
            print(f"  {s['from']}..{s['to']} {s['type']} = {s['value']}")
        for line in c.edition:
            if not line.startswith("glyph "):
                print("  " + line)
        for w in c.warnings:
            print("  warning:", w)
        for e in c.errors:
            print("  ERROR:", e)
        if c.errors:
            failures.append(f"{rt.name}: {len(c.errors)} checker errors")
    return failures


def font_faces():
    """@font-face rules for the school fonts (woff2, small), so the sign hints show each sign in its school's glyph."""
    out = []
    for school, fid, base in SCHOOLS:
        w = FONTS / base / fid / "dist" / f"{fid}.woff2"
        if w.exists():
            out.append(f'@font-face {{ font-family: "Hint-{school}"; src: url(data:font/woff2;base64,{base64.b64encode(w.read_bytes()).decode()}) format("woff2"); font-display: block; }}')
    return "\n".join(out)


SITE_URL = "https://radif.music"
# multilingual search tags shared by every page: English and Persian keywords (دادگان ردیف = radif corpus/dataset),
# a description, and Open Graph with a Persian alternate locale. The Persian is in the head only, not in the page body.
SEO_KEYWORDS = ("radif, radif dataset, radif corpus, دادگان ردیف, ردیف موسیقی ایرانی, موسیقی دستگاهی ایران, "
                "Iranian classical music, Persian art music, dastgah, gusheh, MEI, music encoding, symbolic music dataset")
def _hesc(s):
    return str(s).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
def seo_tags(title_text, desc):
    return ('<meta name="description" content="' + _hesc(desc) + '">\n'
            '<meta name="keywords" content="' + SEO_KEYWORDS + '">\n'
            '<meta property="og:type" content="website">\n'
            '<meta property="og:site_name" content="Digital Corpus of the Radif">\n'
            '<meta property="og:title" content="' + _hesc(title_text) + '">\n'
            '<meta property="og:description" content="' + _hesc(desc) + '">\n'
            '<meta property="og:locale" content="en">\n<meta property="og:locale:alternate" content="fa_IR">\n'
            '<meta name="twitter:card" content="summary">\n')
# the server for accounts and saved pieces (server/, Django); RADIF_API_URL= (empty) builds the editor without it
API_URL = os.environ.get("RADIF_API_URL", "https://radif.music")


def piece_ids():
    """examples/ids.json: each piece's permanent ID; the link /p/<id> never changes, even when a file is renamed."""
    reg = json.loads((HERE / "examples" / "ids.json").read_text())
    names = {rt.stem for rt in (HERE / "examples").glob("*.rt")}
    ids, seen = reg["ids"], set()
    for i, n in ids.items():
        if n not in names:
            raise SystemExit(f"examples/ids.json: {i} names {n}, which is not in examples/ (renamed? change it there)")
        if n in seen:
            raise SystemExit(f"examples/ids.json: {n} has two IDs")
        seen.add(n)
    missing = sorted(names - seen)
    if missing:  # a new piece: the next free ID, written back so it stays
        k = max([int(i[1:]) for i in ids if i[1:].isdigit()] + [0])
        for n in missing:
            k += 1
            ids[f"r{k}"] = n
        (HERE / "examples" / "ids.json").write_text(json.dumps(reg, indent=1) + "\n")
    return {"ids": ids, "renamed": reg.get("renamed", {}), "retired": reg.get("retired", {})}


def piece_pages(site, examples):
    """Each piece at its own address (/during-1995-segah-daramad/), a copy of the editor with the piece's own title and
    link preview; /p/<id>/ and old names lead there. The copy reads its files from the site's root (<base href="/">)."""
    reg = piece_ids()
    index = (site / "index.html").read_text()
    for d in site.iterdir():  # the pages written last time (a piece removed since leaves nothing behind)
        if d.is_dir() and (d / ".piece").exists():
            shutil.rmtree(d)
    if (site / "p").exists():
        shutil.rmtree(site / "p")
    def hdr(text, key):
        m = re.search(rf"^{key}:\s*(.+)$", text, re.M)
        return m.group(1).strip() if m else ""
    def esc(x):
        return x.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
    def redirect(to, title):
        return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{esc(title)}</title>'
                f'<link rel="canonical" href="{SITE_URL}/{to}/"><meta http-equiv="refresh" content="0; url=/{to}/">'
                f'<script>location.replace("/{to}/" + location.hash)</script></head>'
                f'<body><a href="/{to}/">{esc(title)}</a></body></html>\n')
    aligns = {p.name[:-len(".align.json")]: json.loads(p.read_text()) for p in (HERE / "examples").glob("*.align.json")}
    titles = {}
    for pid, name in reg["ids"].items():
        text = examples[name]
        book, dg, gu = hdr(text, "book"), hdr(text, "dastgah"), hdr(text, "gusheh")
        page = hdr(text, "page")
        title = " · ".join(x for x in [dg, gu, book] if x) or hdr(text, "title") or name
        titles[name] = title
        desc = f"{title}{', p. ' + page if page else ''}: the transcription in RadifText and MEI, with the book's page, recordings and playback. Permanent link: {SITE_URL}/p/{pid}"
        al = aligns.get(name) or {}
        img = (al.get("page") or {}).get("image") or ""
        head = (f'<base href="/">\n<title>{esc(title)} | Digital Corpus of the Radif</title>\n'
                f'<meta name="description" content="{esc(desc)}">\n<meta name="keywords" content="{SEO_KEYWORDS}">\n<link rel="canonical" href="{SITE_URL}/{name}/">\n'
                f'<meta property="og:title" content="{esc(title)}">\n<meta property="og:description" content="{esc(desc)}">\n'
                f'<meta property="og:url" content="{SITE_URL}/{name}/">\n<meta property="og:site_name" content="Digital Corpus of the Radif">\n'
                f'<meta property="og:locale" content="en">\n<meta property="og:locale:alternate" content="fa_IR">\n'
                + (f'<meta property="og:image" content="{SITE_URL}/{esc(img)}">\n<meta name="twitter:card" content="summary_large_image">\n' if img and not img.startswith("data:") else "")
                + f'<script>window.RADIF_PIECE = {json.dumps(name)};</script>\n')
        out = index.replace("<title>Radif Editor</title>", "", 1).replace("</head>", head + "</head>", 1)
        (site / name).mkdir(exist_ok=True)
        (site / name / "index.html").write_text(out)
        (site / name / ".piece").write_text(pid)
        (site / "p" / pid).mkdir(parents=True, exist_ok=True)
        (site / "p" / pid / "index.html").write_text(redirect(name, title))
    # pieces taken off the site (examples/archive/): their links lead to their book on the Books page
    for pid, name in reg.get("retired", {}).items():
        m = re.match(r"^([a-z]+(?:-[a-z]+)*-\d{4})", name)
        to = f"corpus/#{m.group(1)}" if m else "corpus/"
        page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Radif Editor</title>'
                f'<meta http-equiv="refresh" content="0; url=/{to}"><script>location.replace("/{to}")</script></head>'
                f'<body><a href="/{to}">Corpus</a></body></html>\n')
        for d in (site / "p" / pid, site / name):
            d.mkdir(parents=True, exist_ok=True)
            (d / "index.html").write_text(page)
        (site / name / ".piece").write_text(pid)
    # /admin/ lives on the server: the editor's own address forwards there
    (site / "admin").mkdir(exist_ok=True)
    (site / "admin" / "index.html").write_text(
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Radif Editor admin</title>'
        f'<meta http-equiv="refresh" content="0; url={API_URL}/admin/"><script>location.replace("{API_URL}/admin/")</script>'
        f'</head><body><a href="{API_URL}/admin/">{API_URL}/admin/</a></body></html>\n')
    # any other address (/p/u3f9a1c2/: a piece saved on the server) opens the editor, which finds the piece
    (site / "200.html").write_text(index.replace("</head>", '<base href="/">\n</head>', 1))
    for old, pid in reg["renamed"].items():
        name = reg["ids"][pid]
        (site / old).mkdir(exist_ok=True)
        (site / old / "index.html").write_text(redirect(name, titles[name]))
        (site / old / ".piece").write_text(pid)


def externalize(page, assets, prefix="assets/"):
    """Each big script to its own file named by its content: the same script on two pages is one file, cached once."""
    def one(m):
        body = m.group(1)
        if len(body) < 20000:
            return m.group(0)
        name = hashlib.sha256(body.encode()).hexdigest()[:12] + ".js"
        (assets / name).write_text(body)
        return f'<script src="{prefix}{name}"></script>'
    return re.sub(r"<script>\n(.*?)\n</script>", one, page, flags=re.S)


CHROME = """<style id="chrome">
:root[data-theme="dark"] { --logo: #4db6ac; --logo-2: #b0b0b0; --focus: #4db6ac; }
:where(a, button, input, select, textarea, summary, [tabindex]):focus-visible { outline: 2px solid var(--focus, #00695c); outline-offset: 2px; }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation-duration: .01ms !important; animation-iteration-count: 1 !important; transition-duration: .01ms !important; scroll-behavior: auto !important; } }
</style>
"""


def site_head(title, extra=""):
    tt = (re.search(r"<title>(.*?)</title>", title) or [None, "Digital Corpus of the Radif"])[1]
    desc = tt + ". Digital Corpus of the Radif (دادگان ردیف), MEI-encoded transcriptions of the radif of Iranian classical music (ردیف موسیقی ایرانی)."
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content\">\n" + title
            + seo_tags(tt, desc)
            + '<link rel="icon" href="/favicon.ico" sizes="48x48">\n<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
            '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n<link rel="manifest" href="/site.webmanifest">\n'
            '<meta name="theme-color" content="#00695c">\n' + extra + "</head>\n<body>\n")


def corpus_pages(site, js_data, fonts, examples, aligns, template):
    """/compare/ (one gusheh in every book, each in its own notation beside its page) and /search/ (notes and the signs
    on them, across the corpus): one template, the editor's converter and fonts."""
    # the editor's logo without its word "editor": these pages are the site's (Digital Corpus of the Radif), not the editor's
    brand = (re.search(r'<a class="brand".*?</a>', template, re.S).group(0).replace('href="./"', 'href="/"')
             .replace('title="Radif Editor"', 'title="Digital Corpus of the Radif"').replace('aria-label="Radif Editor"', 'aria-label="Digital Corpus of the Radif"'))
    brand = re.sub(r'<text[^>]*>editor</text>', '', brand)
    src = (HERE / "corpus_template.html").read_text()
    meta = book_meta()
    for mode, title in (("compare", "Analysis"), ("search", "Search"), ("dastgah", "Dastgah"), ("books", "Corpus"), ("proofread", "Proofread"), ("assign", "Assign")):
        page = (src.replace("{{PAGE_TITLE}}", title).replace("{{MODE}}", mode).replace("{{BRAND}}", brand)
                   .replace("{{VEROVIO_VERSION}}", VEROVIO).replace("{{DATA_JS}}", js_data)
                   .replace("{{CONVERTER_JS}}", (HERE / "radiftext.js").read_text().split("// ------------------------------------------------------------------ command line")[0])
                   .replace("{{PERFORM_JS}}", (HERE / "perform.js").read_text())
                   .replace("{{FONTS_JSON}}", json.dumps(fonts)).replace("{{FONT_FACES}}", font_faces())
                   .replace("{{EXAMPLES_JSON}}", json.dumps(examples, ensure_ascii=False))
                   .replace("{{EXAMPLES_ALIGN_JSON}}", json.dumps(aligns, ensure_ascii=False))
                   .replace("{{API_URL}}", API_URL)
                   .replace("{{THEORY_JSON}}", json.dumps(json.loads((HERE / "theory.json").read_text()), ensure_ascii=False))
                   .replace("{{BOOK_META_JSON}}", json.dumps(meta, ensure_ascii=False)))
        body = externalize(page, site / "assets", "/assets/")
        t = re.search(r"<title>.*?</title>\n?", body)
        body = body.replace(t.group(0), "", 1)
        out = MOVED.get(mode, mode)  # the Corpus page is at /corpus/, Analysis at /analysis/; their old addresses forward there
        (site / out).mkdir(exist_ok=True)
        (site / out / "index.html").write_text(site_head(t.group(0)) + body + "\n</body>\n</html>\n")
    for old, new in MOVED.items():
        (site / old).mkdir(exist_ok=True)
        (site / old / "index.html").write_text(
            f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{new.title()} | Digital Corpus of the Radif</title>'
            f'<link rel="canonical" href="/{new}/"><meta http-equiv="refresh" content="0; url=/{new}/">'
            f'<script>location.replace("/{new}/" + location.search + location.hash)</script></head>'
            f'<body><a href="/{new}/">{new.title()}</a></body></html>\n')


MOVED = {"books": "corpus", "compare": "analysis"}  # pages renamed: the old address forwards to the new


def editor(js_data):
    fonts = []
    for school, fid, base in SCHOOLS:
        z = FONTS / base / fid / "dist" / f"{fid}.zip"
        fonts.append({"school": school, "font": fid, "zip": None if any(f["font"] == fid for f in fonts) else base64.b64encode(z.read_bytes()).decode()})  # a font two schools share is loaded once
    examples = {rt.stem: rt.read_text() for rt in sorted((HERE / "examples").glob("*.rt"))}
    signs = json.loads(subprocess.run(["node", "-e", "const R=require('./radiftext.js');console.log(JSON.stringify(R.SIGNS))"],
                                      cwd=HERE, capture_output=True, text=True).stdout)
    page = (HERE / "editor_template.html").read_text()
    page = (page.replace("{{VEROVIO_VERSION}}", VEROVIO)
                .replace("{{DATA_JS}}", js_data)
                .replace("{{CONVERTER_JS}}", (HERE / "radiftext.js").read_text().split("// ------------------------------------------------------------------ command line")[0])
                .replace("{{FONTS_JSON}}", json.dumps(fonts))
                .replace("{{FONT_FACES}}", font_faces())
                .replace("{{EXAMPLES_JSON}}", json.dumps(examples, ensure_ascii=False))
                .replace("{{EXAMPLES_ALIGN_JSON}}", json.dumps({p.name[:-len(".align.json")]: json.loads(p.read_text()) for p in sorted((HERE / "examples").glob("*.align.json"))}, ensure_ascii=False))
                .replace("{{SIGNS_JSON}}", json.dumps(signs, ensure_ascii=False))
                .replace("{{PIECE_IDS_JSON}}", json.dumps(piece_ids()))
                .replace("{{API_URL}}", API_URL)
                .replace("{{SITE_URL}}", SITE_URL)
                .replace("{{PERFORM_JS}}", (HERE / "perform.js").read_text())
                .replace("{{MUSICXML_JS}}", (HERE / "musicxml.js").read_text().split("// ------------------------------------------------------------------ command line")[0])
                .replace("{{GESTURES_JSON}}", json.dumps(json.loads((ROOT / "gestures.json").read_text()), ensure_ascii=False)))
    (HERE / "radif-editor.html").write_text(page)
    site = HERE / "site"
    site.mkdir(exist_ok=True)
    # The site's page is small: each big script goes to its own file named by its content (assets/<hash>.js).
    # Surge's cache sometimes served a 640 KB single page as a mix of an old and a new deploy; a file whose
    # name changes with its content cannot be mixed. (radif-editor.html stays one self-contained file.)
    assets = site / "assets"
    if assets.exists():
        shutil.rmtree(assets)
    assets.mkdir()
    site_page = externalize(page, assets)
    # the browser tab's icon (icons/): files at the site's root, so every page, and the browser's own /favicon.ico, finds them
    site_page = re.sub(r'<link rel="icon"[^>]*>\n?', "", site_page, count=1)
    title = re.search(r"<title>.*?</title>\n?", site_page)
    site_page = site_page.replace(title.group(0), "", 1)
    icons = ('<link rel="icon" href="/favicon.ico" sizes="48x48">\n<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
             '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n<link rel="manifest" href="/site.webmanifest">\n'
             '<meta name="theme-color" content="#00695c">\n')
    (site / "index.html").write_text("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
                                     "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content\">\n"
                                     + title.group(0)
                                     + seo_tags("Radif Editor", "Write the radif in RadifText and export MEI and MusicXML. Digital Corpus of the Radif (دادگان ردیف), the radif of Iranian classical music (ردیف موسیقی ایرانی).")
                                     + icons + "</head>\n<body>\n" + site_page + "\n</body>\n</html>\n")
    for f in (HERE / "icons").iterdir():
        if f.name in ("favicon.svg", "favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png"):
            shutil.copy(f, site / f.name)
    (site / "site.webmanifest").write_text(json.dumps({"name": "Digital Corpus of the Radif", "short_name": "Radif", "start_url": "/",
        "display": "standalone", "background_color": "#ffffff", "theme_color": "#00695c",
        "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"}]}, indent=1))
    piece_pages(site, examples)
    corpus_pages(site, js_data, fonts, examples, {p.name[:-len(".align.json")]: json.loads(p.read_text()) for p in sorted((HERE / "examples").glob("*.align.json"))},
                 (HERE / "editor_template.html").read_text())
    # the editor at /editor/ (reading its files from the root, as the piece pages do); the front page at /
    editor = (site / "index.html").read_text()
    (site / "editor").mkdir(exist_ok=True)
    (site / "editor" / "index.html").write_text(editor.replace("</head>", '<base href="/">\n</head>', 1))
    # the main page: a score drawn by the editor (landing-score.svg) and the books, by instrument
    eds = [{"name": k, "instrument": v.get("instrument", ""), "year": int(re.search(r"\d{4}", k).group(0)) if re.search(r"\d{4}", k) else 0}
           for k, v in json.loads(re.search(r"const DATA = (\{.*?\});\n", js_data, re.S).group(1))["editions"].items()]
    # the pieces at its top (landing-scores/: each drawn by the editor in its book's signs, with slides.json)
    sl = HERE / "landing-scores"
    slides = json.loads((sl / "slides.json").read_text()) if (sl / "slides.json").exists() else []
    shutil.rmtree(site / "scores", ignore_errors=True)  # only this set: no slide left from an earlier one
    (site / "scores").mkdir(exist_ok=True)
    # first make each composite (the book's printed line over the site's drawing), keeping its own size
    made = []
    for x in slides:
        src, scan = sl / x["file"], (sl / x["file"]).with_suffix(".jpg")
        if scan.exists():  # the book's own printed line (its scan, cut to the system) above the site's drawing of it
            body, x["h"] = with_scan(src.read_text(), scan.read_bytes(), x["w"], x["h"])
        else:
            body = src.read_text()
        made.append(body)
    # then frame them all to one size, each centred, so the carousel never jumps or rescales between slides
    fw = max(x["w"] for x in slides)
    fh = max(x["h"] for x in slides)
    for x, body in zip(slides, made):
        framed = frame_svg(body, x["w"], x["h"], fw, fh)
        (site / "scores" / x["file"]).write_text(framed)
        x["w"], x["h"] = fw, fh
        x["v"] = hashlib.sha256(framed.encode()).hexdigest()[:10]  # a new address when the drawing changes (and past any redirect a browser kept)
    (site / "index.html").write_text((HERE / "landing.html").read_text().replace("{{API_URL}}", API_URL)
                                     .replace("{{SITE_URL}}", SITE_URL)
                                     .replace("{{SLIDES_JSON}}", json.dumps(slides, ensure_ascii=False))
                                     .replace("{{EDITIONS_JSON}}", json.dumps(eds, ensure_ascii=False)))
    # robots.txt and a sitemap for search engines: the main pages, each book, and every public piece page
    pages = ["", "corpus/", "analysis/", "search/", "dastgah/", "about/", "news/", "primer/"]
    locs = [f"{SITE_URL}/{p}" for p in pages] + sorted({f"{SITE_URL}/{d.name}/" for d in site.iterdir() if d.is_dir() and (d / ".piece").exists()})
    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + \
         "".join(f"  <url><loc>{u.replace('&', '&amp;')}</loc></url>\n" for u in locs) + "</urlset>\n"
    (site / "sitemap.xml").write_text(sm)
    (site / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /authorize/\nSitemap: {SITE_URL}/sitemap.xml\n")
    # the guide for agents, served at /AGENTS.md so an agent reads the current one every time
    shutil.copy(HERE / "server" / "AGENTS.md", site / "AGENTS.md")
    shutil.copy(HERE / "server" / "AGENTS.md", site / "AGENTS.txt")  # the same as plain text: browsers show it (a .md is downloaded)
    # the guide for agents asking the corpus questions (the research API), likewise
    shutil.copy(HERE / "server" / "RESEARCH.md", site / "RESEARCH.md")
    shutil.copy(HERE / "server" / "RESEARCH.md", site / "RESEARCH.txt")
    # each book's own signs and keys (the readers' guides, kept in radif-omr/tools/llm/books), at /guides/<book>.txt
    (site / "guides").mkdir(exist_ok=True)
    books = {}
    for g in sorted((HERE / "server" / "guides").glob("*.md")):
        shutil.copy(g, site / "guides" / (g.stem + ".txt"))
        m = re.match(r"#\s*(.+?):", g.read_text())
        if m and g.stem != "notation":
            books[m.group(1)] = g.stem
    # the editor's (i): the open piece's book guide (found by its book: header) and RadifText for a person (guide.md)
    (site / "guides" / "index.json").write_text(json.dumps(books, ensure_ascii=False))
    shutil.copy(HERE / "guide.md", site / "guides" / "radiftext.txt")
    # the RadifText guide in Persian (guides-fa/radiftext.md) at /guides/radiftext.fa.txt
    fa = sorted((HERE / "guides-fa").glob("*.md"))
    for g in fa:
        shutil.copy(g, site / "guides" / (g.stem + ".fa.txt"))
    (site / "guides" / "fa.json").write_text(json.dumps([g.stem for g in fa]))
    # the recorded tar (samples/tar, CC BY, Berklee BISA), fetched by the player on the first play
    if (HERE / "samples" / "tar").exists():
        if (site / "samples").exists():
            shutil.rmtree(site / "samples")
        shutil.copytree(HERE / "samples" / "tar", site / "samples" / "tar")
    if (HERE / "samples" / "persa").exists():
        shutil.copytree(HERE / "samples" / "persa", site / "samples" / "persa")
    # the page images the examples point to (scan: scans/…), shown beside the score
    if (HERE / "scans").exists():
        shutil.copytree(HERE / "scans", site / "scans", dirs_exist_ok=True)
    # the Radif MEI Primer (encoding/tutorial) is served from the editor's own address, at /primer/
    primer = ROOT / "tutorial" / "site" / "index.html"
    if primer.exists():
        (site / "primer").mkdir(exist_ok=True)
        (site / "primer" / "index.html").write_text(primer.read_text())
    # small pages beside the editor (pages/<name>/index.html → /<name>/), each with its own copy of the player
    # (listen/ and riz/ are listening tests for choosing sounds by ear: kept in the repo, not published)
    for pg in sorted((HERE / "pages").glob("*/index.html")) if (HERE / "pages").exists() else []:
        if pg.parent.name in ("listen", "riz"):
            shutil.rmtree(site / pg.parent.name, ignore_errors=True)
            continue
        dst = site / pg.parent.name
        shutil.copytree(pg.parent, dst, dirs_exist_ok=True)  # the page and its own files (audio/ …)
        shutil.copy(HERE / "perform.js", dst / "perform.js")
    # the same marks on every page: the logo's colours in dark mode, one keyboard focus ring, motion off for those who
    # turn it off (each page's own rules come first; these fill in where a page has none)
    for f in [HERE / "radif-editor.html", *site.rglob("*.html")]:
        t = f.read_text()
        if "</head>" in t and 'id="chrome"' not in t:
            f.write_text(t.replace("</head>", CHROME + "</head>", 1))
    print(f"wrote radif-editor.html ({len(page) // 1024} KB)")


def jpeg_size(data):
    """A JPEG's width and height, from its frame header (no imaging library in the build)."""
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1; continue
        m, n = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        if m in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + n
    raise ValueError("not a JPEG")


def with_scan(svg, jpg, w, h):
    """One picture of a front-page example: the scan of the printed system on top, as wide as the drawing, then the
    site's drawing of it. Returns the SVG and its new height."""
    sw, sh = jpeg_size(jpg)
    top = round(sh * w / sw, 1)
    gap = 14
    y = top + gap
    head = re.match(r"<svg\b[^>]*>", svg).group(0)
    inner = re.sub(r'\s(?:width|height|x|y)="[^"]*"', "", head)[:-1] + f' x="0" y="{y}" width="{w}" height="{h}">'
    data = base64.b64encode(jpg).decode()
    total = round(y + h, 1)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {w} {total}" width="{w}" height="{total}">'
            f'<image href="data:image/jpeg;base64,{data}" x="0" y="0" width="{w}" height="{top}" preserveAspectRatio="none"/>'
            + inner + svg[len(head):] + "</svg>"), total


def frame_svg(svg, w, h, fw, fh):
    """Centre a slide's drawing in one shared frame (fw x fh) so every carousel slide is the same size and in the same
    place: no jumping or rescaling as they change."""
    head = re.match(r"<svg\b[^>]*>", svg).group(0)
    inner = svg[len(head):]
    inner = inner[:inner.rfind("</svg>")]
    dx, dy = round((fw - w) / 2, 1), round((fh - h) / 2, 1)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {fw} {fh}" width="{fw}" height="{fh}">'
            f'<g transform="translate({dx},{dy})">{inner}</g></svg>')


def book_meta():
    """Each book's transcriber and narration, from the edition model (osf_upload/radif_model.json): an edition's
    transcription names its transcriber and its narration, whose radif has a master (Mirza Abdollah, Abdollah Davami
    ...); a radif without one (Learnings: a teacher's own method) is named by its narrator. Written beside the server's
    files (book_meta.json, for the research API) and returned for the pages."""
    src = ROOT.parent / "osf_upload" / "radif_model.json"
    out_file = HERE / "server" / "pieces" / "book_meta.json"
    if not src.exists():
        return json.loads(out_file.read_text()) if out_file.exists() else {}
    m = json.loads(src.read_text())
    tr = {t["id"]: t for t in m.get("transcription", [])}
    nar = {n["id"]: n for n in m.get("narration", [])}
    rad = {r["name"]: r for r in m.get("radif", [])}
    out = {}
    for e in m.get("edition", []):
        t = tr.get(e.get("transcription")) or {}
        n = nar.get(t.get("narration")) or {}
        master = (rad.get(n.get("radif")) or {}).get("master")
        out[e["id"]] = {"transcriber": t.get("transcriber") or "", "narrator": n.get("narrator") or "",
                        "narration": master or n.get("narrator") or ""}
    out_file.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    return out


def server_books(d):
    """The server's list of books (server/pieces/books.json): each edition's key, instrument and notation."""
    books = {name: {"key": e["sid"], "instrument": e.get("instrument", ""), "school": e.get("school", "")}
             for name, e in d["editions"].items()}
    (HERE / "server" / "pieces" / "books.json").write_text(json.dumps(books, indent=1, ensure_ascii=False) + "\n")
    # the taxonomy the research API (and its MCP server) gives agents to read: a copy, kept with the server's files
    tax = ROOT / "radif-taxonomy.xml"
    if tax.exists():
        shutil.copy(tax, HERE / "server" / "pieces" / "radif-taxonomy.xml")


if __name__ == "__main__":
    d = data()
    server_books(d)
    js = write_data(d)
    fails = check_examples()
    if (HERE / "editor_template.html").exists():
        editor(js)
    for f in fails:
        print("FAIL:", f)
    sys.exit(1 if fails else 0)
