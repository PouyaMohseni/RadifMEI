#!/usr/bin/env python3
"""Write the edition-level model (Figure 6) of one corpus edition as MEI 5.1.

Usage: python edition_header.py "Hedayat 1920" ["Vaziri 1936" ...]
       (also writes the file of every school whose conventions those editions derive from)

Mapping (no new MEI elements):
  Radif (attribution)        -> workList/work  (master as composer, period as creation/date)
  Narration (oral source)    -> work/expressionList/expression type="narration"  (performer, origin instrument)
  Transcription              -> expression type="transcription", isTransformationOf the narration,
                                classification -> #school.*
  Edition                    -> manifestationList/manifestation, isEmbodimentOf the transcription
  scanned / born-digital copy-> manifestation/itemList/item
  Transcription school       -> category school.* in radif-taxonomy.xml
  Symbol convention          -> a school file (00-school-<name>.mei): symbolTable class="#school.*",
                                one symbolDef per canonical glyph
  Transcription convention   -> the edition's scoreDef/symbolTable/symbolDef  (glyph image, @class = meaning,
                                symProp = positional rule, preface page, meaning source;
                                derived_from = @corresp to the school's symbolDef)
  Uncertainty                -> symbolDef without @class, symProp status=unresolved, candidate readings as symProp
Outputs: examples/src/03-edition-<slug>.mei and examples/src/00-school-<name>.mei
(built and validated by build_examples.py)
"""

import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parent / "osf_upload"
M = json.loads((DATA / "radif_model.json").read_text())
G = json.loads((ROOT / "grammar.json").read_text())
SPEC = json.loads((ROOT.parent / "fonts" / "kit" / "spec.json").read_text())
ALIAS = {k: v for k, v in G["dataset_aliases"].items() if k != "about"}


def meaning_key(sem):
    """The set of tokens a glyph or a dataset id stands for (an x.* id stands for itself)."""
    if sem.startswith("x."):
        return frozenset([sem])
    old = {"st.": "pl.", "cs.": "cp."}.get(sem[:3], sem[:3]) + sem[3:]  # spec's cs.riz.short is the dataset's cp.riz.short
    if " " not in sem and old in ALIAS:
        sem = ALIAS[old]
    return frozenset(sem.split(" + ")[0].replace("(dir span)", "").replace("|", " ").split())


# the code point of each meaning: the shared glyph; a combined sign only for the books that print it; the
# lineage's own form (for each school font that draws it); and the forms single books print
CODEPOINT = {meaning_key(g["semantic_id"]): g["codepoint"] for g in SPEC["glyphs"] + SPEC.get("composites", []) if not g.get("combined")}
LINEAGE_CP = {(f, meaning_key(g["semantic_id"])): g["codepoint"] for g in SPEC.get("optional", []) if "books" not in g and g["category"] != "notehead"
              for f in g["fonts"] if f != "Engraved"}
BOOK_CP = {(b, meaning_key(g["semantic_id"])): g["codepoint"]
           for g in SPEC.get("optional", []) + SPEC.get("book_forms_smufl", []) + [c for c in SPEC["glyphs"] + SPEC.get("composites", []) if c.get("combined")]
           if not g.get("named") for b in g.get("books", [])}
# a book's second printed form of a sign, for the one convention of its table it is (spec "named": np-1, tk-1, rz-ku)
NAMED_CP = {(b, g["named"]): g["codepoint"] for g in SPEC.get("book_forms_smufl", []) if g.get("named") for b in g.get("books", [])}


def codepoint(sem, sid, school, conv=None):
    toks = tokens_for(sem) or ([sem] if sem.startswith("x.") else [])
    k = frozenset(toks)
    return NAMED_CP.get((sid, conv)) or BOOK_CP.get((sid, k)) or LINEAGE_CP.get((school, k)) or CODEPOINT.get(k)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def tokens_for(vocab_id):
    """Dataset identifier -> taxonomy tokens (all values a glyph stands for)."""
    if not vocab_id or vocab_id.startswith("x."):
        return []
    spec = ALIAS.get(vocab_id, vocab_id)
    spec = spec.split(" + ")[0].replace("(dir span)", "")
    return [t for part in spec.split("|") for t in part.split()]


def sc_id(convention_id):
    """School convention id 'vaziri:cp.riz' -> xml:id 'sc.vaziri.cp.riz'."""
    return "sc." + re.sub(r"[^a-z0-9.]+", "-", convention_id.lower().replace(":", "."))


def school_file(school):
    return f"00-school-{slug(school)}.mei"


def meaning(semantic_id):
    """@class for a glyph, or a status symProp when the glyph is outside the note-level grammar."""
    toks = tokens_for(semantic_id)
    if toks:
        spec = ALIAS.get(semantic_id, "")
        # a combined sign of separate values (tekiyeh | chap): one glyph for several values, each listed as a part
        combines = prop("combines", " | ".join(" ".join(part.split()) for part in spec.split(" + ")[0].split("|"))) if "|" in spec else ""
        return f' class="{" ".join("#" + t for t in toks)}"', combines
    return "", prop("status", "outside-grammar")


def graphic(path):
    return f'<graphic target="../../osf_upload/{path}" mimetype="image/{"png" if path.endswith("png") else "jpeg"}"/>'


def prop(name, value):
    if value in (None, ""):
        return ""
    return f"<symProp><propName type=\"local\">{name}</propName><propValue>{escape(str(value))}</propValue></symProp>"


def parts(edition_id):
    """The edition's <work> (radif, narration, transcription), <manifestation> and glyph table entries."""
    ed = next(e for e in M["edition"] if e["id"] == edition_id)
    tr = next(t for t in M["transcription"] if t["id"] == ed["transcription"])
    na = next(n for n in M["narration"] if n["id"] == tr["narration"])
    rd = next(r for r in M["radif"] if r["name"] == na["radif"])
    sid = slug(edition_id)
    convs = [c for c in M["transcription_convention"] if c["edition"] == edition_id]
    uncs = [u for u in M["uncertainty"] if u["edition"] == edition_id]

    school_of = tr["transcription_school"]
    defs, schools_used = [], set()
    for c in convs:
        cls, status = meaning(c["semantic_id"])
        sem = c["semantic_id"]
        cp = codepoint(sem, sid, school_of, slug(c["id"].split(":")[1]))
        corresp = ""
        if c.get("derived_from"):
            parent = next(x for x in M["symbol_convention"] if x["id"] == c["derived_from"])
            schools_used.add(parent["transcription_school"])
            corresp = f' corresp="{school_file(parent["transcription_school"])}#{sc_id(parent["id"])}"'
        defs.append(
            f'<symbolDef xml:id="conv.{sid}.{slug(c["id"].split(":")[1])}"{cls}{corresp}>'
            f"<symName>{escape(sem)}</symName>"
            + status
            + prop("positional_rule", c.get("positional_rule"))
            + prop("preface_page", c.get("preface_page"))
            + prop("meaning_source", c.get("source"))
            + (f'<mapping type="smufl">{cp}</mapping>' if cp else "")
            + graphic(c["glyph"])
            + "</symbolDef>"
        )
    for u in uncs:
        defs.append(
            f'<symbolDef xml:id="unc.{sid}.{slug(u["id"].split(":")[1])}">'
            f"<symName>unresolved glyph</symName>"
            + prop("status", "unresolved")
            + "".join(prop("candidate_reading", r) for r in u.get("candidate_readings", []))
            + prop("reason", u.get("reason"))
            + graphic(u["glyph"])
            + "</symbolDef>"
        )

    def annot(kind, value):
        return f'<annot type="{kind}">{escape(str(value))}</annot>' if value not in (None, "", []) else ""

    langs = ", ".join(ed.get("annotation_language") or [])

    def period(p):
        if not p:
            return ""
        a, _, b = p.partition("–")
        return f'<creation><date startdate="{a}" enddate="{b}">{escape(p)}</date></creation>'

    work = f"""<work xml:id="radif.{slug(rd['name'])}">
        <title>Radif: {escape(rd['name'])}</title>
        {f'<composer><persName>{escape(rd["master"])}</persName></composer>' if rd.get("master") else ""}
        {period(rd.get("period"))}
        {f'<notesStmt><annot>{escape(rd["description"])}</annot></notesStmt>' if rd.get("description") else ""}
        <expressionList>
          <expression xml:id="{slug(na['id'])}" type="narration">
            <title>Oral narration by {escape(na['narrator'])}</title>
            <contributor role="performer"><persName>{escape(na['narrator'])}</persName></contributor>
            <perfMedium><perfResList><perfRes>{escape(na.get('origin_instrument') or 'unknown')}</perfRes></perfResList></perfMedium>
          </expression>
          <expression xml:id="{slug(tr['id'])}" type="transcription">
            <title>Transcription by {escape(tr['transcriber'])}</title>
            {"".join(f'<contributor role="transcriber"><persName>{escape(t)}</persName></contributor>' for t in tr['transcriber'].split(", "))}
            {f'<creation><date isodate="{tr["year"]}">{tr["year"]}</date></creation>' if tr.get("year") else ""}
            <perfMedium><perfResList><perfRes>{escape(tr.get('instrument') or 'unknown')}</perfRes></perfResList></perfMedium>
            <classification><termList class="#radif-schools"><term class="#school.{slug(tr['transcription_school'])}">{escape(tr['transcription_school'])}</term></termList></classification>
            <relationList><relation rel="isTransformationOf" target="#{slug(na['id'])}"/></relationList>
          </expression>
        </expressionList>
      </work>"""
    manifestation = f"""<manifestation xml:id="ed.{sid}">
        <titleStmt><title>{escape(edition_id)}</title>{f'<contributor role="engraver"><persName>{escape(ed["engraver"])}</persName></contributor>' if ed.get("engraver") not in (None, "Digital") else ""}</titleStmt>
        <pubStmt>{f'<publisher>{escape(ed["publisher"])}</publisher>' if ed.get("publisher") else ""}{f'<date isodate="{ed["year"]}">{ed["year"]}</date>' if ed.get("year") else "<unpub/>"}</pubStmt>
        {f'<physDesc><extent unit="pages">{ed["pages"]}</extent></physDesc>' if ed.get("pages") else ""}
        <notesStmt>{annot("notation_style", ed.get("notation_style"))}{annot("staff_type", ed.get("staff_type"))}{annot("lyric_script", ed.get("lyric_script"))}{annot("annotation_language", langs)}</notesStmt>
        <itemList>
          <item xml:id="item.{sid}"><notesStmt>{annot("digitization_method", ed.get("digitization_method"))}</notesStmt></item>
        </itemList>
        <relationList><relation rel="isEmbodimentOf" target="#{slug(tr['id'])}"/></relationList>
      </manifestation>"""
    conventions = (f"<!-- Transcription conventions of {escape(edition_id)}: {len(convs)} glyphs, {len(uncs)} unresolved -->\n"
                   + "\n".join("              " + d for d in defs))
    return dict(work=work, manifestation=manifestation, conventions=conventions, sid=sid, ncon=len(convs),
                nunc=len(uncs), schools=schools_used, instrument=ed.get("instrument") or "")


def expand(text):
    """Fill <!--WORK:edition-->, <!--MANIFESTATION:edition--> and <!--CONVENTIONS:edition--> in a hand-written
    source, so that a page encoding carries the same edition record as the edition file."""
    def fill(m):
        return parts(m.group(2))[m.group(1).lower()]
    return re.sub(r"<!--(WORK|MANIFESTATION|CONVENTIONS):(.+?)-->", fill, text)


def build(edition_id):
    P = parts(edition_id)
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<mei xmlns="http://www.music-encoding.org/ns/mei" meiversion="5.1">
  <meiHead>
    <fileDesc>
      <titleStmt><title>{escape(edition_id)}: edition-level record (generated from radif_model.json)</title></titleStmt>
      <pubStmt><unpub/></pubStmt>
    </fileDesc>
    <encodingDesc>
      <!--RADIF-TAXONOMY-->
    </encodingDesc>
    <workList>
      {P["work"]}
    </workList>
    <manifestationList>
      {P["manifestation"]}
    </manifestationList>
  </meiHead>
  <music>
    <body>
      <mdiv>
        <score>
          <scoreDef>
            <symbolTable>
              {P["conventions"].strip()}
            </symbolTable>
            <staffGrp>
              <staffDef n="1" lines="5" clef.shape="G" clef.line="2" label={quoteattr(P["instrument"])}/>
            </staffGrp>
          </scoreDef>
          <section>
            <measure n="1" right="end">
              <staff n="1"><layer n="1"><mRest/></layer></staff>
            </measure>
          </section>
        </score>
      </mdiv>
    </body>
  </music>
</mei>
"""
    out = ROOT / "examples" / "src" / f"03-edition-{P['sid']}.mei"
    out.write_text(xml)
    print(f"wrote {out.relative_to(ROOT)}: {P['ncon']} conventions, {P['nunc']} unresolved")
    return P["schools"]


def build_school(school):
    """Symbol conventions of one transcription school: its canonical glyphs, in their own file."""
    sch = next(x for x in M["transcription_school"] if x["name"] == school)
    convs = [c for c in M["symbol_convention"] if c["transcription_school"] == school]
    defs = []
    for c in convs:
        cls, status = meaning(c["semantic_id"])
        defs.append(
            f'<symbolDef xml:id="{sc_id(c["id"])}"{cls}>'
            f"<symName>{escape(c['semantic_id'])}</symName>"
            + status
            + prop("positional_rule", c.get("positional_rule"))
            + graphic(c["glyph"])
            + (f"<annot>{escape(c['description'])}</annot>" if c.get("description") else "")
            + "</symbolDef>"
        )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<mei xmlns="http://www.music-encoding.org/ns/mei" meiversion="5.1">
  <meiHead>
    <fileDesc>
      <titleStmt><title>{escape(school)} school ({escape(sch['period'])}): symbol conventions (generated from radif_model.json)</title></titleStmt>
      <pubStmt><unpub/></pubStmt>
    </fileDesc>
    <encodingDesc>
      <!--RADIF-TAXONOMY-->
    </encodingDesc>
  </meiHead>
  <music>
    <body>
      <mdiv>
        <score>
          <scoreDef>
            <symbolTable xml:id="sc.{slug(school)}" class="#school.{slug(school)}">
              <!-- Canonical glyphs of the {escape(school)} school: {len(convs)} -->
              {chr(10).join("              " + d for d in defs).strip()}
            </symbolTable>
            <staffGrp>
              <staffDef n="1" lines="5" clef.shape="G" clef.line="2"/>
            </staffGrp>
          </scoreDef>
          <section>
            <measure n="1" right="end">
              <staff n="1"><layer n="1"><mRest/></layer></staff>
            </measure>
          </section>
        </score>
      </mdiv>
    </body>
  </music>
</mei>
"""
    out = ROOT / "examples" / "src" / school_file(school)
    out.write_text(xml)
    print(f"wrote {out.relative_to(ROOT)}: {len(convs)} school conventions")


if __name__ == "__main__":
    schools = set()
    for e in sys.argv[1:] or ["Hedayat 1920"]:
        schools |= build(e)
    for sc in sorted(schools):
        build_school(sc)
