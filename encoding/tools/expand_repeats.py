#!/usr/bin/env python3
"""Write out radif repetitions: turn each repeat span into MEI shorthand + expansion.

Usage:
    python expand_repeats.py <in.mei> <out.mei>

Authoring form (what an encoder writes):
    <note xml:id="p1"/> <note xml:id="p2"/>                    the phrase, written once
    <space type="radif-repeat-sign" dur="4"/>                  optional: where the edition writes
                                                               its sign, right after the phrase;
                                                               a printed / is a <beatRpt>, ./. an
                                                               <mRpt>, each with that @type
    <dir xml:id="r1" startid="#p1" endid="#p2" class="#rep.repeat #rep.n.3 #rep.p.higher #rep.d.1">3</dir>

  * The text of the <dir> is what the edition prints (a count, a letter); it is visual only.
  * A sign written somewhere else (Tajvidi's circled letters, which point back to a passage)
    is a <space type="radif-repeat-sign" corresp="#r1"/> at that place.
  * The phrase may cross barlines, and repeats may be nested.

Full form (produced here, at the sign's place, or right after the phrase):
    <choice xml:id="r1.choice">
      <abbr type="radif-repeat"><space .../></abbr>   the shorthand as printed (empty: no in-staff sign)
      <expan type="radif-repeat">...</expan>          the n-1 repetitions written out
    </choice>
  and the <dir> gets @corresp="#r1.choice". Rerunning the tool rebuilds the expansions.

Semantics (grammar.json, Rep):
  n  total number of times the phrase sounds, the written statement included. With no number
     in the source (n = ∅) the expansion assumes n = 2 and is typed "radif-repeat assumed-n".
  p  same / higher / lower;  δ  scale steps (default 1). Repetition k moves k·δ steps, so a
     higher or lower repeat forms a sequence. A moved note takes the governing key signature's
     accidental for its new step (koron and sori included); its own written accidental is dropped.
  Nested repeats: inner spans are expanded first, so an outer expansion contains the inner
  <choice> and selecting ./expan everywhere yields the full performance.
Verovio renders the <abbr> branch by default; with choiceXPathQuery ["./expan"] it renders the
written-out version of the same file.
"""

import copy
import sys

from lxml import etree

MEI = "http://www.music-encoding.org/ns/mei"
NS = {"m": MEI}
XMLID = "{http://www.w3.org/XML/1998/namespace}id"
STEPS = "cdefgab"
LEAVES = {"note", "rest", "chord", "space", "mRest"}
CONTAINERS = {"beam", "tuplet", "graceGrp", "bTrem", "fTrem", "choice"}


def q(t):
    return f"{{{MEI}}}{t}"


def name(el):
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def toks(el):
    return [t.lstrip("#") for t in (el.get("class") or "").split()]


def facet(el, prefix, default=None):
    for t in toks(el):
        if t.startswith(prefix):
            return t[len(prefix):]
    return default


def staff_n(el):
    st = next(el.iterancestors(q("staff")), None)
    return st.get("n") if st is not None else None


def leaves_of(el):
    """Sounding/spacing events inside el (a note inside a chord counts as the chord)."""
    if name(el) in LEAVES:
        return [el]
    out = []
    for d in el.iterdescendants():
        if name(d) in LEAVES and name(d.getparent()) != "chord":
            out.append(d)
    return out


class Expander:
    def __init__(self, doc):
        self.doc = doc
        self.log = []

    def order(self):
        return {el: i for i, el in enumerate(self.doc.getroot().iter())}

    def by_id(self, ref):
        hit = self.doc.xpath(f"//*[@xml:id='{ref.lstrip('#')}']")
        if not hit:
            raise ValueError(f"no element with xml:id {ref}")
        return hit[0]

    def key_accidentals(self, at):
        """Accidentals of the key signature governing element `at` (last keySig before it)."""
        pos = self.order()
        acc = {}
        for ks in self.doc.xpath("//m:keySig", namespaces=NS):
            if pos[ks] < pos[at]:
                acc = {ka.get("pname"): ka.get("accid") for ka in ks.xpath("m:keyAccid", namespaces=NS)}
        return acc

    def span_elements(self, start, end, n):
        """Maximal layer subtrees lying wholly inside [start, end] on staff n, in document order.
        A beam or tuplet cut by a span boundary is flattened to its events."""
        pos = self.order()
        if name(start.getparent()) == "chord":
            start = start.getparent()
        if name(end.getparent()) == "chord":
            end = end.getparent()
        lo, hi = pos[start], max(pos[d] for d in end.iter())

        def wholly_inside(el):
            parts = list(el.iter()) if name(el) in LEAVES else list(el.iterdescendants())
            return bool(parts) and all(lo <= pos[x] <= hi for x in parts)

        out, taken = [], set()
        for el in self.doc.getroot().iter():
            if not isinstance(el.tag, str) or pos[el] > hi or name(el) not in CONTAINERS | LEAVES:
                continue
            if staff_n(el) != n or any(a in taken for a in el.iterancestors()):
                continue
            if wholly_inside(el):
                out.append(el)
                taken.add(el)
        return out

    def transpose(self, note, steps, keyacc):
        if steps == 0 or note.get("pname") is None:
            return
        i = STEPS.index(note.get("pname")) + steps
        note.set("pname", STEPS[i % 7])
        note.set("oct", str(int(note.get("oct", "4")) + i // 7))
        for a in ("accid", "accid.ges"):
            note.attrib.pop(a, None)
        for child in note.xpath("m:accid", namespaces=NS):
            note.remove(child)
        if keyacc.get(note.get("pname")):
            note.set("accid.ges", keyacc[note.get("pname")])

    def unexpand(self, rid):
        """Remove an earlier expansion of repeat rid, restoring its signs."""
        for old in self.doc.xpath(f"//m:choice[@xml:id='{rid}.choice']", namespaces=NS):
            parent, idx = old.getparent(), old.getparent().index(old)
            for s in old.xpath("m:abbr/*", namespaces=NS):
                s.set("type", "radif-repeat-sign")
                s.set("corresp", f"#{rid}")
                parent.insert(idx, s)
                idx += 1
            parent.remove(old)

    def expand_one(self, d):
        rid = d.get(XMLID) or f"rep-{d.get('startid').lstrip('#')}"
        d.set(XMLID, rid)
        self.unexpand(rid)
        start, end = self.by_id(d.get("startid")), self.by_id(d.get("endid"))
        n_staff = d.get("staff") or staff_n(start)
        n_raw = facet(d, "rep.n.")
        n = int(n_raw) if n_raw else 2
        p = facet(d, "rep.p.", "same")
        delta = int(facet(d, "rep.d.", "1"))
        sign = {"higher": 1, "lower": -1}.get(p, 0) * delta

        # where the repetition is notated: the signs pointing to this repeat, else right after the phrase
        signs = self.doc.xpath(f"//*[@type='radif-repeat-sign'][@corresp='#{rid}']", namespaces=NS)
        anchor = end.getparent() if name(end.getparent()) == "chord" else end
        # climb out of a beam/tuplet that ends with the phrase
        while name(anchor.getparent()) in ("beam", "tuplet") and leaves_of(anchor.getparent())[-1] in leaves_of(anchor):
            anchor = anchor.getparent()
        if signs:
            mode = "replace"
            anchor = signs[0]
        else:
            nxt = anchor.getnext()
            if nxt is not None and nxt.get("type") == "radif-repeat-sign" and not nxt.get("corresp"):
                signs = [nxt]
            mode = "after"
        in_group = name(anchor.getparent()) in ("beam", "tuplet")

        phrase = self.span_elements(start, end, n_staff)
        keyacc = self.key_accidentals(anchor)
        choice = etree.Element(q("choice"))
        choice.set(XMLID, f"{rid}.choice")
        abbr = etree.SubElement(choice, q("abbr"), type="radif-repeat")
        expan = etree.SubElement(choice, q("expan"), type="radif-repeat" + ("" if n_raw else " assumed-n"))
        for k in range(1, n):
            for ev in phrase:
                items = leaves_of(ev) if in_group and name(ev) in CONTAINERS else [ev]
                for it in items:
                    c = copy.deepcopy(it)
                    for e in c.iter():
                        if not isinstance(e.tag, str):
                            continue
                        if e.get(XMLID):
                            e.set(XMLID, f"{e.get(XMLID)}.{rid}.r{k}")
                        if name(e) == "note":
                            self.transpose(e, sign * k, keyacc)
                    expan.append(c)
        if mode == "replace":
            anchor.addprevious(choice)
        else:
            anchor.addnext(choice)
        for sg in signs:  # the shorthand as printed: a / per repetition, ./., or a space where a letter stands
            sg.getparent().remove(sg)
            sg.attrib.pop("type", None)
            sg.attrib.pop("corresp", None)
            abbr.append(sg)
        d.set("corresp", f"#{rid}.choice")
        events = sum(len(leaves_of(e)) for e in phrase)
        self.log.append(f"{rid}: {events} events x{n}{'' if n_raw else ' (n assumed)'}"
                        + (f", {p} {delta} step(s) per repetition" if sign else "")
                        + (" (sign elsewhere)" if mode == "replace" else ""))

    def run(self):
        dirs = [d for d in self.doc.xpath("//m:dir[@startid and @endid]", namespaces=NS) if "rep.repeat" in toks(d)]
        pos = self.order()
        # inner (shorter) spans first, so outer expansions copy the inner <choice>
        span_len = lambda d: pos[self.by_id(d.get("endid"))] - pos[self.by_id(d.get("startid"))]  # noqa: E731
        for d in sorted(dirs, key=span_len):
            self.expand_one(d)
        return self.log


def expand(doc):
    return Expander(doc).run()


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    doc = etree.parse(argv[0])
    for line in expand(doc):
        print(" ", line)
    doc.write(argv[1], xml_declaration=True, encoding="UTF-8")


if __name__ == "__main__":
    main(sys.argv[1:])
