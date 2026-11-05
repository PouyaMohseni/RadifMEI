#!/usr/bin/env python3
"""Build the Radif MEI primer (radif-mei-primer.html) from lessons.py.

Every correct snippet and exercise answer is validated against MEI 5.1 and checked with
radif_check.py (no errors allowed). Every mistake must make radif_check.py report an error.
The checker's real output (records and messages) is what the page shows.

Usage: python build_tutorial.py
"""

import html
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

from lxml import etree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import expand_repeats  # noqa: E402
import radif_check  # noqa: E402
from lessons import CHAPTERS, EDITION_MAP, LESSONS  # noqa: E402

TAXONOMY = (ROOT / "radif-taxonomy.xml").read_text().replace(' xmlns="http://www.music-encoding.org/ns/mei"', "")
RNG = etree.RelaxNG(etree.parse(str(ROOT / "schema" / "mei-all-5.1.rng")))
GRAMMAR = json.loads((ROOT / "grammar.json").read_text())
VOCAB = {v["identifier"]: v for v in json.loads((ROOT.parent / "osf_upload" / "vocabulary.json").read_text())["semantic_ids"]}
MARK = re.compile(r"\{\{(\d+)\|(.*?)\}\}", re.S)


def raw(s):
    return MARK.sub(lambda m: m.group(2), s or "")


SCORE_SLOT = "<score>…</score>"  # in an mdivs snippet, stands for the lesson's score
MEI_NS = "http://www.music-encoding.org/ns/mei"
SEED = etree.fromstring((ROOT / "radif-taxonomy.xml").read_bytes())


def where(parent):
    if parent == "classDecls":
        return "<!-- in <classDecls> -->"
    el = SEED.xpath(f"//*[@xml:id='{parent}']")[0]
    return f'<!-- in <classDecls>, inside <{etree.QName(el).localname} xml:id="{parent}"> -->'


def taxonomy_with(additions):
    """The shared taxonomy plus the lesson's own declarations, each inside its parent."""
    if not additions:
        return TAXONOMY
    root = etree.fromstring((ROOT / "radif-taxonomy.xml").read_bytes())
    for parent, xml in additions:
        target = root if parent == "classDecls" else root.xpath(f"//*[@xml:id='{parent}']")[0]
        for child in etree.fromstring(f'<x xmlns="{MEI_NS}">{raw(xml)}</x>'):
            target.append(child)
    return etree.tostring(root, encoding="unicode").replace(f' xmlns="{MEI_NS}"', "")


def document(part):
    staffdef = raw(part.get("staffdef", ""))
    scoredef = raw(part.get("scoredef", ""))
    instrument = part.get("instrument", "tar")
    sd_open = f'<staffDef n="1" lines="5" clef.shape="G" clef.line="2" label="{instrument}"'
    staff_def = f"{sd_open}>{staffdef}</staffDef>" if staffdef else f"{sd_open}/>"
    score = f"""<score><scoreDef>{scoredef}<staffGrp>{staff_def}</staffGrp></scoreDef><section>
{raw(part.get("section_pre", ""))}
<measure n="1" right="invis" metcon="false"><staff n="1"><layer n="1">
{raw(part.get("layer", "")) or '<space dur="4"/>'}
</layer></staff>
{raw(part.get("controls", ""))}
</measure></section>{raw(part.get("score_post", ""))}</score>"""
    body = raw(part["mdivs"]).replace(SCORE_SLOT, score) if part.get("mdivs") else f"<mdiv>{score}</mdiv>"
    head = raw(part.get("head_hidden", "")) + raw(part.get("head", ""))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<mei xmlns="http://www.music-encoding.org/ns/mei" meiversion="5.1"><meiHead><fileDesc><titleStmt><title>lesson</title></titleStmt><pubStmt/></fileDesc><encodingDesc>{taxonomy_with(part.get("vocab_add"))}</encodingDesc>{head}</meiHead>
<music>{raw(part.get("facsimile", ""))}<body>{body}</body></music></mei>"""


def check(part, label):
    text = document(part)
    doc = etree.fromstring(text.encode())
    valid = RNG.validate(doc)
    rng_errors = [e.message for e in RNG.error_log][:3]
    with tempfile.TemporaryDirectory() as tmp:
        # next to the school files, so @corresp="00-school-vaziri.mei#..." resolves as it does in examples/
        for school in (ROOT / "examples").glob("00-school-*.mei"):
            shutil.copy(school, tmp)
        path = Path(tmp) / "lesson.mei"
        path.write_text(text)
        c = radif_check.Checker(path)
        records, spans = c.run()
    clean = lambda msgs: [re.sub(r"^line \d+: ", "", m) for m in msgs]  # noqa: E731
    return dict(valid=valid, rng=rng_errors, records=records, spans=spans, edition=c.edition,
                errors=clean(c.errors), warnings=clean(c.warnings), text=text, label=label)


def reads(res):
    lines = [f"{r['note']}  {radif_check.fmt(r['N'])}" + (f"  drawn with {', '.join(r['glyphs'])}" if r.get("glyphs") else "")
             + (f"  also {' '.join('#' + t for t in r['declared'])}" if r.get("declared") else "")
             for r in res["records"]]
    lines += [f"{s['from']}…{s['to']}  " + (f"{s['type']} = {s['value']}" if s["type"] else s["value"]) for s in res["spans"]]
    lines += res["edition"]
    return "\n".join(lines) or "(no note-level values)"


# ----------------------------------------------------------------------------- code display
def code_html(s):
    t = html.escape(s, quote=False)
    token = re.compile(r'(?P<com>&lt;!--.*?--&gt;)|(?P<open>&lt;/?)(?P<tag>[\w:]+)|(?P<pre>[\s|])(?P<att>[\w.:-]+)=(?P<val>"[^"]*")')

    def paint(m):  # one pass, so inserted markup is never rescanned
        if m.group("com"):
            return f'<span class="c-com">{m.group("com")}</span>'
        if m.group("tag"):
            return f'{m.group("open")}<span class="c-tag">{m.group("tag")}</span>'
        return f'{m.group("pre")}<span class="c-att">{m.group("att")}</span>=<span class="c-val">{m.group("val")}</span>'

    t = token.sub(paint, t)
    t = MARK.sub(lambda m: f'<mark class="hl"><span class="b" aria-hidden="true">{m.group(1)}</span>{m.group(2)}</mark>', t)
    return t


def snippet(part):
    if part.get("show"):
        return part["show"]
    out = [f"{where(parent)}\n{xml}" for parent, xml in part.get("vocab_add") or []]
    if part.get("head"):
        out.append("<!-- in <meiHead>, after <encodingDesc> -->\n" + part["head"])
    if part.get("facsimile"):
        out.append("<!-- in <music>, before <body> -->\n" + part["facsimile"])
    if part.get("mdivs"):
        out.append("<!-- in <body> -->\n" + part["mdivs"])
    if part.get("scoredef"):
        out.append("<!-- in <scoreDef> -->\n" + part["scoredef"])
    if part.get("staffdef"):
        out.append("<!-- in <staffDef> -->\n" + part["staffdef"])
    if part.get("section_pre"):
        out.append("<!-- in the <section>, where the page begins -->\n" + part["section_pre"])
    if part.get("layer"):
        out.append(("<!-- in the layer -->\n" if part.get("controls") or part.get("staffdef") or part.get("scoredef") or part.get("section_pre") else "") + part["layer"])
    if part.get("controls"):
        out.append("<!-- in the measure, after </staff> -->\n" + part["controls"])
    if part.get("score_post"):
        out.append("<!-- in <score>, after the music -->\n" + part["score_post"])
    return "\n".join(out)


def pretty(el):
    etree.indent(el, space="  ")
    s = etree.tostring(el, encoding="unicode")
    return s.replace(' xmlns="http://www.music-encoding.org/ns/mei"', "")


# ----------------------------------------------------------------------------- build
def squash(x):
    return re.sub(r"\s+", "", raw(x))


def shown_is_checked(part):
    """A 'show' excerpt must appear verbatim (ignoring spaces) in the document that is checked."""
    return not part.get("show") or squash(part["show"]) in squash(document(part))


def build():
    failures, done = [], {}
    sections = []
    for L in LESSONS:
        lid = L["id"]
        body = []
        chap = dict(CHAPTERS)[L["chapter"]]
        chips = "".join(f'<span class="chip" title="{html.escape(VOCAB.get(d, {}).get("english_gloss", ""))}">{d}</span>'
                        for d in L.get("dataset", []))
        fa = f'<span class="fa" lang="fa">{L["persian"]}</span>' if L.get("persian") else ""
        body.append(f'<header class="lh"><div class="eyebrow">{html.escape(chap)}</div>'
                    f'<h3>{html.escape(L["title"])}{fa}</h3>'
                    + (f'<div class="chips"><span class="chips-l">dataset ids</span>{chips}</div>' if chips else "")
                    + "</header>")
        body.append(f'<p class="formal"><span>{L.get("formal_label", "grammar")}</span><code>{html.escape(L["formal"])}</code></p>')
        for part in [L, L.get("mistake") or {}, L.get("exercise") or {}]:
            if not shown_is_checked(part):
                failures.append(f"{lid}: the excerpt shown is not in the checked document")
        body.append(f'<p class="rule">{html.escape(L["rule"])}</p>')

        if L.get("generated"):
            src = next(x for x in LESSONS if x["id"] == L["generated"])
            doc = etree.ElementTree(etree.fromstring(document(src).encode()))
            expand_repeats.expand(doc)
            ns = {"m": "http://www.music-encoding.org/ns/mei"}
            choice = doc.xpath("//m:choice", namespaces=ns)[0]
            dirs = doc.xpath("//m:dir", namespaces=ns)[0]
            ok = RNG.validate(doc.getroot())
            if not ok:
                failures.append(f"{lid}: expanded output not valid MEI")
            shown = ("<!-- in the layer, right after the phrase -->\n" + pretty(choice)
                     + "\n<!-- in the measure -->\n" + pretty(dirs))
            shown = shown.replace('<abbr type="radif-repeat">', '{{1|<abbr type="radif-repeat">}}', 1)
            shown = shown.replace('<expan type="radif-repeat assumed-n">', '{{2|<expan type="radif-repeat assumed-n">}}', 1)
            shown = re.sub(r'(corresp="#r1\.choice")', r"{{3|\1}}", shown, count=1)
            notes = ["The shorthand as printed: the space where the sign stands.",
                     "The repetition written out. n was not given, so one repetition is assumed.",
                     "The repeat now points to its notation."]
            body.append(f'<div class="codewrap"><pre class="code">{code_html(shown)}</pre>'
                        + "<ol class='callouts'>" + "".join(f"<li><span class='b'>{i}</span>{html.escape(n)}</li>" for i, n in enumerate(notes, 1)) + "</ol></div>")
        else:
            res = check(L, lid)
            done[lid] = res
            if not res["valid"]:
                failures.append(f"{lid}: not valid MEI 5.1 {res['rng']}")
            if res["errors"]:
                failures.append(f"{lid}: checker errors {res['errors']}")
            notes = L.get("notes", [])
            n_marks = len(MARK.findall(snippet(L)))
            if n_marks != len(notes):
                failures.append(f"{lid}: {n_marks} highlights but {len(notes)} notes")
            body.append(f'<div class="codewrap"><pre class="code">{code_html(snippet(L))}</pre>'
                        + ("<ol class='callouts'>" + "".join(f"<li><span class='b'>{i}</span>{html.escape(n)}</li>" for i, n in enumerate(notes, 1)) + "</ol>" if notes else "")
                        + "</div>")
            warn = "".join(f'<p class="warnline">checker note: {html.escape(w)}</p>' for w in res["warnings"])
            body.append(f'<div class="reads"><div class="lbl">The checker reads</div><pre>{html.escape(reads(res))}</pre>{warn}</div>')

        if L.get("mistake"):
            m = dict(L["mistake"])
            res = check(m, lid + ":mistake")
            if not res["errors"]:
                failures.append(f"{lid}: the mistake raises no checker error")
            msg = res["errors"][0] if res["errors"] else ""
            body.append(f'<div class="mistake"><div class="lbl">Common mistake</div>'
                        f'<pre class="code">{code_html(snippet(m))}</pre>'
                        f'<p class="err"><span>radif_check</span>{html.escape(msg)}</p>'
                        f'<p class="why">{html.escape(m["why"])}</p></div>')
        if L.get("exercise"):
            x = L["exercise"]
            res = check(x, lid + ":exercise")
            if res["errors"] or not res["valid"]:
                failures.append(f"{lid}: exercise answer fails {res['errors']} {res['rng']}")
            body.append(f'<details class="try"><summary><span>Try it</span>{html.escape(x["q"])}</summary>'
                        f'<pre class="code">{code_html(snippet(x))}</pre>'
                        f'<p class="tread">The checker reads: <code>{html.escape(reads(res))}</code></p></details>')
        sections.append((L["chapter"], lid, L["title"], f'<section class="lesson" id="{lid}">{"".join(body)}</section>'))

    # cheat sheet from grammar.json
    rows = []
    for tname, t in GRAMMAR["types"].items():
        heads = ", ".join(f"<code>{h}</code>" for h in t["heads"])
        facets = ", ".join(f"<code>{f}</code>" for f in t.get("facets", {}))
        rows.append(f"<tr><th scope='row'>{tname}</th><td>{html.escape(t['label'])}</td><td>{html.escape(t['host'].split('. ')[0])}</td>"
                    f"<td>{heads}</td><td>{facets or '–'}</td></tr>")
    cheat = ("<section class='lesson' id='cheat'><header class='lh'><div class='eyebrow'>Reference</div><h3>Every token</h3></header>"
             "<p class='rule'>Generated from grammar.json. A head token names the value; setting tokens name its parameters "
             "and are only valid together with their head.</p><div class='tablewrap'><table><thead><tr><th>Type</th><th>Sign</th>"
             "<th>Where it goes</th><th>Head tokens</th><th>Setting tokens</th></tr></thead><tbody>"
             + "".join(rows) + "</tbody></table></div></section>")

    rows = "".join(f"<tr><th scope='row'>{html.escape(e)}</th><td>{html.escape(f)}</td><td>{code_html(m)}</td></tr>"
                   for e, f, m in EDITION_MAP)
    cheat += ("<section class='lesson' id='edmap'><header class='lh'><div class='eyebrow'>Reference</div><h3>Figure 6 in MEI</h3></header>"
              "<p class='rule'>Every entity of the edition model, its fields, and where they go. "
              "tools/edition_header.py writes all of it for any edition in the dataset.</p><div class='tablewrap'><table class='map'><thead><tr>"
              "<th>Entity</th><th>Fields</th><th>MEI</th></tr></thead><tbody>" + rows + "</tbody></table></div></section>")

    toc = []
    for cid, cname in CHAPTERS:
        items = [(lid, title) for c, lid, title, _ in sections if c == cid]
        toc.append(f"<li><span class='tc'>{html.escape(cname)}</span><ol>"
                   + "".join(f"<li><a href='#{lid}'>{html.escape(t)}</a></li>" for lid, t in items) + "</ol></li>")
    toc.append("<li><span class='tc'>Reference</span><ol><li><a href='#cheat'>Every token</a></li>"
               "<li><a href='#edmap'>Figure 6 in MEI</a></li></ol></li>")

    page = (HERE / "template.html").read_text()
    page = page.replace("{{TOC}}", "\n".join(toc)).replace("{{LESSONS}}", "\n".join(s for *_, s in sections) + cheat)
    page = page.replace("{{COUNT}}", str(len(LESSONS)))
    out = HERE / "radif-mei-primer.html"
    out.write_text(page)
    print(f"wrote {out.name}: {len(LESSONS)} lessons")
    for f in failures:
        print("  FAIL:", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(build())
