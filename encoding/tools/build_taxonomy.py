#!/usr/bin/env python3
"""Generate radif-taxonomy.xml (an MEI <classDecls> block) from grammar.json.

Usage: python build_taxonomy.py

The output holds two taxonomies:
  radif          note-level modifier types -> head values -> parameter facets (grammar.json)
  radif-schools  the five transcription schools of the corpus (radif_model.json)
  radif-modes    the twelve modes: seven dastgāh, each with its āvāz nested inside (Figure 6: Modes)
  radif-meaning-sources  how a glyph's meaning was established (Section 5.1)
  radif-glyph-status     a glyph with no meaning in the grammar: unresolved, outside-grammar
  radif-lyrics           sung syllables that are not the poem's text: inserted, repeated
  radif-repeat-marks     how a repetition is printed: box, slash, simile ./., bracket, letter
Every head and facet becomes a <category> whose xml:id is the token used in @class.

Only the radif taxonomy is closed: it is the paper's grammar. The others are a starting set. An
encoding may add categories to them in its own <classDecls> (a school, an āvāz, a gusheh with its
name variants, a meaning source, a status), and may declare taxonomies of its own; radif_check.py
accepts any token that is declared.
"""

import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parent / "osf_upload"
GRAMMAR = json.loads((ROOT / "grammar.json").read_text())
VOCAB = {v["identifier"]: v for v in json.loads((DATA / "vocabulary.json").read_text())["semantic_ids"]}
MODEL = json.loads((DATA / "radif_model.json").read_text())

# vocabulary id (dataset) for each head token, to pull glosses and Persian terms
HEAD_TO_VOCAB = {
    tokens.split()[0]: vid
    for vid, tokens in GRAMMAR["dataset_aliases"].items()
    if vid != "about" and len(tokens.split()) == 1
}


def cat(xml_id, label, desc=None, fa=None, children="", indent=8, type_=None):
    pad = " " * indent
    typ = f' type="{type_}"' if type_ else ""
    out = [f'{pad}<category xml:id="{xml_id}"{typ}>', f"{pad}  <label>{escape(label)}</label>"]
    if fa:
        out.append(f'{pad}  <label xml:lang="fa">{escape(fa)}</label>')
    if desc:
        out.append(f"{pad}  <desc>{escape(desc)}</desc>")
    if children:
        out.append(children)
    out.append(f"{pad}</category>")
    return "\n".join(out)


# The standard twelve-mode classification. An āvāz is nested in its parent dastgāh (parent_dastgah).
# Gusheh records are still empty in radif_model.json; when filled, they become gusheh.* categories
# under their dastgāh or āvāz, with one <label> per name variant.
MODES = [
    ("shur", "Shur", "شور", [("abu-ata", "Abu Atā", "ابوعطا"), ("bayat-e-tork", "Bayāt-e Tork", "بیات ترک"),
                             ("afshari", "Afshāri", "افشاری"), ("dashti", "Dashti", "دشتی")]),
    ("homayun", "Homāyun", "همایون", [("bayat-e-esfahan", "Bayāt-e Esfahān", "بیات اصفهان")]),
    ("segah", "Segāh", "سه‌گاه", []),
    ("chahargah", "Chahārgāh", "چهارگاه", []),
    ("mahur", "Māhur", "ماهور", []),
    ("rast-panjgah", "Rāst-Panjgāh", "راست‌پنجگاه", []),
    ("nava", "Navā", "نوا", []),
]


# Section 5.1. More can be declared in an encoding's own <classDecls>.
MEANING_SOURCES = [
    ("preface consultation", "Stated in the edition's preface."),
    ("cross-edition comparison", "Inferred from the same glyph in comparable editions."),
    ("audio alignment", "Inferred by aligning the notation with a recording."),
    ("expert input", "Supplied by a specialist."),
]
LYRICS = [
    ("inserted", "A word the singer adds that is not in the poem, such as ey, jānam or āmān."),
    ("repeated", "A word or phrase of the poem that the singer sings again."),
]
REPEAT_MARKS = [
    ("box", "The phrase is framed and the count printed beside the frame (Talai, Fereydouni, Hedayat 2012)."),
    ("slash", "A slash / after the phrase for each repetition; the phrase itself is not marked, so its extent is a reading."),
    ("simile", "The sign ./. (Vaziri); the phrase itself is not marked, so its extent is a reading."),
    ("bracket", "A bracket under the phrase and under the repeat sign, its ends slanting off at about 135 degrees, so the extent is printed."),
    ("letter", "A bracket with a circled letter (A, B) under the phrase; the circled letter is printed in the staff where the phrase returns, in place of a repeat sign (Tajvidi 1991)."),
]
GLYPH_STATUS = [
    ("unresolved", "Meaning not established; candidate readings are listed. No @class."),
    ("outside-grammar", "Meaning known, but the note-level grammar has no value for it."),
]


def slug(s):
    return "-".join(s.lower().split())


def build():
    types = []
    for tname, t in GRAMMAR["types"].items():
        kids = []
        for hid, h in t["heads"].items():
            v = VOCAB.get(HEAD_TO_VOCAB.get(hid, ""), {})
            desc = f'{h["value"]}. {v.get("english_gloss", "")}'.strip().rstrip(".") + "."
            kids.append(cat(hid, v.get("persian_term") or hid.split(".", 1)[1], desc, h.get("persian"), indent=10))
        for fid, f in t.get("facets", {}).items():
            desc = f'Parameter {f["param"]} = {f["value"]} (for {f["for"]}).'
            kids.append(cat(fid, fid.split(".", 1)[1], desc, indent=10))
        desc = f'Host: {t["host"]}.'
        types.append(cat(f"type.{tname.lower()}", f'{tname}: {t["label"]}', desc, children="\n".join(kids)))

    schools = [
        cat(f'school.{s["name"].lower()}', s["name"], f'Transcription school, {s["period"]}.')
        for s in MODEL["transcription_school"]
    ]
    modes = [
        cat(f"mode.{mid}", name, "Dastgāh.", fa, indent=8, type_="dastgah", children="\n".join(
            cat(f"mode.{aid}", aname, f"Āvāz of {name}.", afa, indent=10, type_="avaz") for aid, aname, afa in avaz))
        for mid, name, fa, avaz in MODES
    ]
    sources = [cat(f"source.{slug(n)}", n, d) for n, d in MEANING_SOURCES]
    statuses = [cat(f"status.{slug(n)}", n, d) for n, d in GLYPH_STATUS]
    lyrics = [cat(f"lyric.{n}", n, d) for n, d in LYRICS]
    marks = [cat(f"rep.mark.{n}", n, d) for n, d in REPEAT_MARKS]
    xml = f"""<classDecls xmlns="http://www.music-encoding.org/ns/mei">
      <!-- Generated by encoding/tools/build_taxonomy.py from grammar.json v{GRAMMAR["version"]}. Do not edit by hand. -->
      <taxonomy xml:id="radif">
        <head>Radif note-level modifiers</head>
        <desc>Controlled vocabulary of the note-level grammar (Section 5.2). In @class, give one head token per element (the value) plus facet tokens (its parameters).</desc>
{chr(10).join(types)}
      </taxonomy>
      <taxonomy xml:id="radif-schools">
        <head>Radif transcription schools</head>
{chr(10).join(schools)}
      </taxonomy>
      <taxonomy xml:id="radif-modes">
        <head>Radif modes: dastgāh and āvāz</head>
        <desc>Point to these from @class on an mdiv with @type dastgah, avaz or gusheh.</desc>
{chr(10).join(modes)}
      </taxonomy>
      <taxonomy xml:id="radif-meaning-sources">
        <head>How a glyph's meaning was established</head>
        <desc>Values of the symProp meaning_source. The label is the value.</desc>
{chr(10).join(sources)}
      </taxonomy>
      <taxonomy xml:id="radif-glyph-status">
        <head>Glyphs without a grammar meaning</head>
        <desc>Values of the symProp status. The label is the value.</desc>
{chr(10).join(statuses)}
      </taxonomy>
      <taxonomy xml:id="radif-lyrics">
        <head>Sung text that is not the poem</head>
        <desc>Put on a syl with @class, so the poem can be read back from what was sung.</desc>
{chr(10).join(lyrics)}
      </taxonomy>
      <taxonomy xml:id="radif-repeat-marks">
        <head>How an edition writes a repetition</head>
        <desc>Notation, not meaning: put one on the Rep dir beside #rep.repeat. The meaning is the same Repeat(n, p, δ) whichever mark is printed.</desc>
{chr(10).join(marks)}
      </taxonomy>
    </classDecls>
"""
    (ROOT / "radif-taxonomy.xml").write_text(xml)
    n = xml.count("<category ")
    print(f"wrote radif-taxonomy.xml ({n} categories)")


if __name__ == "__main__":
    build()
