#!/usr/bin/env python3
"""Turn a semantic radif MEI file into Verovio-ready MEI for one school's notation.

Usage:
    python prepare.py <in.mei> <profile.json> <out.mei>

The encoding says WHAT is on each note (@class tokens, see grammar.json). A profile says HOW a
school writes it:
  glyphs        head token -> code point in that school's font
  facet_glyphs  nested value (tr.c.*, aux.m.*) -> code point, drawn with its host
  facet_marks   parameter shown as an extra mark: {"glyphs": [...]} small, above the host,
                or {"text": "3"} as a fingering-style numeral
  variants      [{tokens, glyph}]: a value holding all these tokens is drawn with this one glyph,
                most specific first (tak riz, long riz, charak-teri, and the combined signs of font v0.2);
                a variant with "conv" is a book's combined sign, used only when the file declares that
                convention (conv.<edition>.<conv>), otherwise its parts are stacked
  stack_order   order of signs above a note, from the note outwards
  compounds     how combined values are drawn:
                  stack      separate signs one above the other ("side": "inner" puts the
                             nested sign between the note and its host)
                  juxtapose  side by side on one line
                  fuse       one ligature glyph (falls back when the font lacks it)
Visual attributes already in the file (@glyph.num, @place, content of <ornam>) win over the
profile, so diplomatic encodings keep what the edition printed. The output is a render copy:
it may drop or add elements and must not be used as an encoding.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from lxml import etree

MEI = "http://www.music-encoding.org/ns/mei"
NS = {"m": MEI}
GRAMMAR = json.loads((Path(__file__).resolve().parents[1] / "grammar.json").read_text())
HEADS = {h for t in GRAMMAR["types"].values() for h in t["heads"]}
TRILL_GLYPH = "U+E566"  # SMuFL ornamentTrill (fallback font)
ACCID_GLYPH = {"koron": "U+E460", "sori": "U+E461", "f": "U+E260", "n": "U+E261", "s": "U+E262"}
CONTROL = ("ornam", "mordent", "trill", "fing")


def q(tag):
    return f"{{{MEI}}}{tag}"


def name(el):
    return etree.QName(el).localname


def toks(el):
    return [t.lstrip("#") for t in (el.get("class") or "").split()]


def head_of(el):
    return next((t for t in toks(el) if t in HEADS), None)


def symbol(code, small=False):
    s = etree.Element(q("symbol"))
    s.set("glyph.auth", "smufl")
    s.set("glyph.num", code)
    if small:
        s.set("fontsize", "70%")
    return s


def render_ornam(host, codes, small=False, klass=None):
    o = etree.Element(q("ornam"), staff=host.get("staff", "1"), startid=host.get("startid"), place=host.get("place", "above"))
    o.set("type", "radif-render")
    o.set("class", klass if klass is not None else host.get("class", ""))
    for c in codes:
        o.append(symbol(c, small))
    return o


class Preparer:
    def __init__(self, doc, profile):
        self.doc, self.p, self.log = doc, profile, []
        self.font_has = set(profile.get("font_glyphs", []))

    def rule_for(self, tokens, scope="value"):
        for r in self.p.get("compounds", []):
            if r.get("scope", "value") == scope and set(r["match"]) <= tokens:
                if r["arrangement"] == "fuse" and r.get("glyph") not in self.font_has:
                    fb = dict(r, arrangement=r.get("fallback", "stack"))
                    return fb
                return r
        return {"arrangement": "stack"}

    def nested(self, el):
        """(facet, code) for values nested as facets, most specific facet first."""
        t, out = set(toks(el)), []
        for facet, code in self.p.get("facet_glyphs", {}).items():
            if facet not in t or (facet == "aux.m.trill" and el.get("corresp")):
                continue
            if any(f != facet and f.startswith(facet + ".") and f in self.p["facet_glyphs"] for f in t):
                continue
            out.append((facet, code))
        return out

    def variant(self, el):
        t = set(toks(el))
        return next((v["glyph"] for v in self.p.get("variants", []) if set(v["tokens"]) <= t and self.attested(v)), None)

    def attested(self, v):
        """A combined sign is one book's convention: used only when this file declares it (conv.<edition>.<conv>)."""
        if "conv" not in v:
            return True
        if not hasattr(self, "_declared"):
            self._declared = {i.split(".")[-1] for i in self.doc.xpath("//@xml:id") if i.startswith("conv.")}
        return v["conv"] in self._declared

    # -------------------------------------------------------------- per element
    def draw_artic(self, artic, note):
        h = head_of(artic)
        code = self.variant(artic) or self.p["glyphs"].get(h)
        if code and not artic.get("glyph.num"):
            artic.set("glyph.auth", "smufl")
            artic.set("glyph.num", code)
        below = any(t in self.p.get("below", []) for t in toks(artic))
        artic.set("place", artic.get("place", "below" if below else "above"))
        self.marks(artic, note.get("{http://www.w3.org/XML/1998/namespace}id"), note.getparent())

    def marks(self, el, note_id, anchor):
        """Parameter marks: small accidentals or numerals that show a facet."""
        measure = anchor if name(anchor) == "measure" else next(anchor.iterancestors(q("measure")))
        for facet in toks(el):
            mark = self.p.get("facet_marks", {}).get(facet)
            if not mark:
                continue
            if "text" in mark:
                f = etree.SubElement(measure, q("fing"), staff="1", startid=f"#{note_id}", place="above")
                f.set("type", "radif-render")
                f.text = mark["text"]
            else:
                o = etree.SubElement(measure, q("ornam"), staff="1", startid=f"#{note_id}", place="above")
                o.set("type", "radif-render")
                o.set("class", " ".join(f"#{t}" for t in toks(el) if t in HEADS))
                for c in mark["glyphs"]:
                    o.append(symbol(c, small=True))
            self.log.append(f"mark {facet} on {note_id}")

    def draw_event(self, el):
        n, h = name(el), head_of(el)
        g = self.p["glyphs"]
        txt = self.p.get("texts", {}).get(h)
        if txt and n == "ornam" and len(el) == 0 and not (el.text or "").strip():
            # a sign the profile writes as words (Western: malesh "vib.", naleh "VIB."): a <dir> over the note
            d = etree.Element(q("dir"))
            for attr in ("staff", "startid", "class"):
                if el.get(attr):
                    d.set(attr, el.get(attr))
            d.set("place", el.get("place", "above"))
            etree.SubElement(d, q("rend"), fontstyle="italic").text = txt
            el.addnext(d)
            el.set("type", "radif-hidden")
            self.log.append(f"text {txt} on {el.get('startid')}")
            return
        v = self.variant(el)
        if v and n in ("ornam", "mordent", "trill") and not el.get("glyph.num") and not len(el):
            # one glyph for the whole value: draw it as an ornam, keep a written accidental beside it
            o = render_ornam(el, [v])
            el.addnext(o)
            for attr in ("accidupper", "accidlower"):
                if el.get(attr) in ACCID_GLYPH:
                    o.addnext(render_ornam(el, [ACCID_GLYPH[el.get(attr)]], small=True))
            el.set("type", "radif-hidden")
            self.log.append(f"variant {v} on {el.get('startid')}")
            return
        if n == "ornam" and len(el) == 0 and not (el.text or "").strip() and h in g:
            el.append(symbol(g[h]))
        elif n == "mordent" and h in g and not el.get("glyph.num"):
            el.set("glyph.auth", "smufl")
            el.set("glyph.num", g[h])
        # an accidental on an ornam (Verovio draws it natively only on trill/mordent/turn)
        if n == "ornam":
            for attr in ("accidupper", "accidlower"):
                if el.get(attr) in ACCID_GLYPH:
                    acc = render_ornam(el, [ACCID_GLYPH[el.get(attr)]], small=True)
                    el.addnext(acc)
                    self.log.append(f"accidental {el.get(attr)} on {el.get('startid')}")
        self.marks(el, el.get("startid", "").lstrip("#"), el.getparent())
        extra = self.nested(el)
        if not extra:
            return
        rule = self.rule_for(set(toks(el)))
        how = rule["arrangement"]
        if how == "fuse":
            el.addnext(render_ornam(el, [rule["glyph"]]))
            el.set("type", "radif-hidden")
        elif how == "juxtapose":
            host = TRILL_GLYPH if n == "trill" else g.get(h)
            codes = [host] + [c for _, c in extra]
            if rule.get("order") == "nested-first":
                codes = codes[1:] + codes[:1]
            line = render_ornam(el, codes)
            el.addnext(line)
            if n == "trill" and el.get("accidupper") in ACCID_GLYPH:
                line.addnext(render_ornam(el, [ACCID_GLYPH[el.get("accidupper")]], small=True, klass=f"#{h}"))
            el.set("type", "radif-hidden")
        elif rule.get("side") == "inner" and n == "trill":
            # Verovio places <trill> and <ornam> in different layers, so draw the trill sign as
            # an <ornam> too; document order then puts the nested sign between note and trill.
            host = render_ornam(el, [TRILL_GLYPH], klass=f"#{h}")
            el.addnext(host)
            if el.get("accidupper") in ACCID_GLYPH:
                host.addnext(render_ornam(el, [ACCID_GLYPH[el.get("accidupper")]], small=True, klass=f"#{h}"))
            for _, code in extra:
                host.addprevious(render_ornam(el, [code], klass=f"#{h}"))
            el.set("type", "radif-hidden")
        else:
            for _, code in extra:
                o = render_ornam(el, [code], klass=f"#{h}")
                (el.addprevious if rule.get("side") == "inner" else el.addnext)(o)
        self.log.append(f"{how} {' '.join(f for f, _ in extra)} on {el.get('startid')}")

    # -------------------------------------------------------------- per note
    def juxtapose_values(self, measure, sid, els, note):
        tokens = set()
        for e in els:
            tokens |= set(toks(e))
        arts = note.xpath("m:artic", namespaces=NS) if note is not None else []
        for a in arts:
            tokens |= set(toks(a))
        rule = self.rule_for(tokens, scope="note")
        if rule["arrangement"] != "juxtapose":
            return
        codes = [self.p["glyphs"][t] for t in rule["match"] if t in self.p["glyphs"]]
        for e in els:
            if set(toks(e)) & set(rule["match"]):
                e.set("type", "radif-hidden")
        for a in arts:
            if set(toks(a)) & set(rule["match"]):
                a.getparent().remove(a)
        o = etree.SubElement(measure, q("ornam"), staff="1", startid=sid, place="above")
        o.set("type", "radif-render")
        o.set("class", " ".join(f"#{t}" for t in rule["match"]))
        for c in codes:
            o.append(symbol(c))
        self.log.append(f"juxtapose {'+'.join(rule['match'])} on {sid}")

    def rank(self, el):
        order = self.p["stack_order"]
        for t in toks(el):
            if t.split(".")[0] in order:
                return order.index(t.split(".")[0])
        return order.index("tr") if name(el) == "trill" and "tr" in order else len(order)

    # -------------------------------------------------------------- repeats
    def draw_repeats(self):
        """Draw each repeat the school's way. The <choice> stays; Verovio shows its <abbr>."""
        rp = self.p.get("repeat", {"sign": "glyph", "phrase_mark": "bracket-below", "count": "above-sign"})
        rg = self.p.get("repeat_glyphs", {})
        for d in self.doc.xpath("//m:dir[@startid and @endid][not(ancestor::m:expan)]", namespaces=NS):
            if "rep.repeat" not in toks(d):
                continue
            measure = next(d.iterancestors(q("measure")))
            staff = d.get("staff", "1")
            n_raw = next((t.split(".")[-1] for t in toks(d) if t.startswith("rep.n.")), None)
            n = int(n_raw) if n_raw else 2
            p = next((t.split(".")[-1] for t in toks(d) if t.startswith("rep.p.")), "same")
            printed = "".join(d.itertext()).strip()
            ref = (d.get("corresp") or "").lstrip("#")
            choice = self.doc.xpath(f"//m:choice[@xml:id='{ref}']", namespaces=NS) if ref else []
            abbr = choice[0].find(q("abbr")) if choice else None
            space = abbr.find(q("space")) if abbr is not None else None
            sign = rp.get("sign", "glyph")
            if printed and not printed.isdigit():
                sign = "letter"  # a sign that names a passage (Tajvidi's circled letters)
            if sign != "none" and abbr is not None and space is None:
                space = etree.SubElement(abbr, q("space"), dur="4")
            if space is not None and not space.get("{http://www.w3.org/XML/1998/namespace}id"):
                space.set("{http://www.w3.org/XML/1998/namespace}id", f"{ref}.sign")
            sid = space.get("{http://www.w3.org/XML/1998/namespace}id") if space is not None else None

            def add_dir(startid, place, text=None, codes=(), **extra):
                el = etree.SubElement(measure, q("dir"), staff=staff, startid=f"#{startid}", place=place, **extra)
                el.set("type", "radif-render")
                if text:
                    el.text = text
                for c in codes:
                    el.append(symbol(c))
                return el

            code = rg.get(p, rg.get("same"))
            if code not in self.font_has:
                code = rg.get("fallback", "U+E500")
            if sid and sign == "glyph":
                add_dir(sid, "within", codes=[code])
            elif sid and sign == "dashes":
                k = n - 1
                if k <= 6:
                    add_dir(sid, "within", codes=[code] * k)
                else:
                    add_dir(sid, "within", text=f" …{n}", codes=[code])
            elif sid and sign == "letter":
                add_dir(sid, "within", text=f"({printed})")
            label = printed if printed.isdigit() else (str(n) if n_raw else "")
            if label and rp.get("count") == "above-sign" and sid and n > 2:
                add_dir(sid, "above", text=label)
            mark = rp.get("phrase_mark")
            if mark == "bracket-below":
                pd = etree.SubElement(measure, q("pedal"), staff=staff, startid=d.get("startid"), endid=d.get("endid"),
                                      dir="down", form="line")
                pd.set("type", "radif-render")
            elif mark == "box":
                bs = etree.SubElement(measure, q("bracketSpan"), staff=staff, startid=d.get("startid"),
                                      endid=d.get("endid"), lform="solid", func="radif-box")
                bs.set("type", "radif-render")
                if label or n > 2:
                    add_dir(d.get("endid").lstrip("#"), "above", text=label or str(n))
            d.set("type", "radif-hidden")
            self.log.append(f"repeat {d.get('{http://www.w3.org/XML/1998/namespace}id')}: {sign}/{mark}")

    def run(self):
        self.draw_repeats()
        for note in self.doc.xpath("//m:note[m:artic[@class]]", namespaces=NS):
            for artic in note.xpath("m:artic[@class]", namespaces=NS):
                self.draw_artic(artic, note)
        for measure in self.doc.xpath("//m:measure", namespaces=NS):
            by_note = defaultdict(list)
            for el in list(measure):
                if isinstance(el.tag, str) and name(el) in CONTROL and el.get("startid") and el.get("class") \
                        and el.get("type") != "radif-render":
                    by_note[el.get("startid")].append(el)
            for sid, els in by_note.items():
                for el in els:
                    self.draw_event(el)
                hits = self.doc.xpath(f"//m:note[@xml:id='{sid.lstrip('#')}']", namespaces=NS)
                self.juxtapose_values(measure, sid, els, hits[0] if hits else None)
            # stacking: Verovio stacks control events on a note in document order, inner first
            for sid in {e.get("startid") for e in measure if isinstance(e.tag, str) and e.get("startid")}:
                group = [e for e in measure if isinstance(e.tag, str) and e.get("startid") == sid and name(e) in CONTROL]
                for e in sorted(group, key=self.rank):
                    measure.remove(e)
                    measure.append(e)
        for e in self.doc.xpath("//*[@type='radif-hidden']"):
            e.getparent().remove(e)
        return self.log


def prepare(doc, profile):
    return Preparer(doc, profile).run()


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    src, prof, out = argv
    doc = etree.parse(src)
    for line in prepare(doc, json.loads(Path(prof).read_text())):
        print(" ", line)
    doc.write(out, xml_declaration=True, encoding="UTF-8")


if __name__ == "__main__":
    main(sys.argv[1:])
