#!/usr/bin/env python3
"""Check an MEI file against the radif note-level grammar and derive each note's record N.

Usage:
    python radif_check.py file.mei [--records out.jsonl] [--quiet]

For every note it collects the radif values attached to it (artic children, and trill / mordent /
ornam / fing control events whose @startid points to it), checks them against grammar.json, and
prints the record N in the paper's notation, e.g.
    m2n1  A4   {Tr = Trill(Koron, ∅, Riz(Short)), Aux = (AuxNote(Type2, ∅, ∅))}
Span values (Rep, sustained St) are reported per span. It also checks the edition level (Figure 6):
the chain radif -> narration -> transcription -> edition -> copy in <meiHead>, the glyph tables
(<symbolTable>) with their links to a school's conventions, @altsym, and dastgāh / āvāz / gusheh <mdiv>s.

The vocabulary is open: a token is accepted if it is declared, in radif-taxonomy.xml or in the file's own
<classDecls>. Only the grammar's tokens (grammar.json) carry grammar rules; a declared token of your own
is reported beside the record ("also #x"). An undeclared token is an error, so typos are still caught.
Exit status is 1 if any rule is broken.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
G = json.loads((ROOT / "grammar.json").read_text())
NS = {"m": "http://www.music-encoding.org/ns/mei"}
XMLID = "{http://www.w3.org/XML/1998/namespace}id"
XMLLANG = "{http://www.w3.org/XML/1998/namespace}lang"
SCRIPT_NAME = {"fa": "Persian", "fa-Arab": "Persian", "fa-Latn": "Latin-script Persian"}
EMPTY = "∅"

HEADS, FACETS = {}, {}
for tname, t in G["types"].items():
    for h, spec in t["heads"].items():
        HEADS[h] = (tname, spec)
    for f, spec in t.get("facets", {}).items():
        FACETS[f] = (tname, spec)

ACCID_NAME = {"koron": "Koron", "sori": "Sori", "f": "Flat"}
SEED = etree.parse(str(ROOT / "radif-taxonomy.xml")).getroot()
KIND_NAME = {"dastgah": "dastgāh", "avaz": "āvāz", "gusheh": "gusheh"}


class Vocabulary:
    """Every category the file can point to: the shared radif-taxonomy.xml, plus whatever the file's own
    <classDecls> declares. Only the grammar (the radif taxonomy, read from grammar.json) is closed.
    Schools, modes, gushehs, meaning sources and glyph statuses are open: declare one and it can be used."""

    def __init__(self, doc):
        self.declared, self.schools, self.modes, self.sources, self.statuses = {}, {}, {}, set(), set()
        seed_ids = {c.get(XMLID) for c in SEED.xpath(".//m:category | .//m:taxonomy", namespaces=NS)}
        roots = [SEED] + doc.xpath("//m:classDecls", namespaces=NS)
        for root in roots:
            for c in root.xpath(".//m:category | .//m:taxonomy", namespaces=NS):
                self.declared[c.get(XMLID)] = c
        self.added = [i for i in self.declared if i not in seed_ids and i]
        for cid, c in self.declared.items():
            if local(c) != "category":
                continue
            outer = c.xpath("ancestor::m:taxonomy[last()]/@xml:id", namespaces=NS)
            outer = outer[0] if outer else ""
            name = self.label(c)
            parent = c.xpath("parent::m:category", namespaces=NS)
            if outer == "radif-schools":
                self.schools[cid] = name
            elif outer == "radif-meaning-sources":
                self.sources.add(name)
            elif outer == "radif-glyph-status":
                self.statuses.add(name)
            kind = c.get("type") or ({"radif-modes": "avaz" if parent else "dastgah"}.get(outer))
            if kind in KIND_NAME:
                self.modes[cid] = (kind, name, parent[0].get(XMLID) if parent else None)

    @staticmethod
    def label(c):
        return c.findtext("{%s}label" % NS["m"]) or c.get(XMLID)

    def name(self, cid):
        return self.label(self.declared[cid]) if cid in self.declared else cid

    def undeclared(self, tok):
        """True for a local token nobody declared (external URIs are not checked)."""
        return tok not in self.declared and tok not in HEADS and tok not in FACETS and "/" not in tok and ":" not in tok

    def outside(self, tok):
        """A declared token that is not part of the grammar."""
        return tok in self.declared and tok not in HEADS and tok not in FACETS


HOST_ELEMENTS = {"St": {"artic", "dir"}, "CS": {"artic"}, "Tr": {"trill"}, "Aux": {"ornam", "mordent"},
                 "Vib": {"ornam"}, "Perf": {"fing"}, "Rep": {"dir"}}


def local(el):
    return etree.QName(el).localname


def tokens(el):
    return [t.lstrip("#") for t in (el.get("class") or "").split()]


class Checker:
    def __init__(self, path):
        self.path = path
        self.doc = etree.parse(str(path))
        self.errors, self.warnings = [], []
        self.instrument = self._instrument()
        self.nested = {}
        self.edition = []  # what the checker reads from the edition level, one line each
        self._files = {}
        self.v = Vocabulary(self.doc)

    def err(self, el, msg):
        self.errors.append(f"line {el.sourceline}: <{local(el)}> {msg}")

    def warn(self, el, msg):
        self.warnings.append(f"line {el.sourceline}: <{local(el)}> {msg}")

    def _instrument(self):
        # what the staff is written for decides; then the most specific medium (the edition's, last in the
        # header) before the work's (a vocal radif set for tar: Fereydouni 2004 after Davami)
        texts = (self.doc.xpath("//m:staffDef/@label | //m:staffDef/m:label/text()", namespaces=NS)
                 + list(reversed(self.doc.xpath("//m:perfRes/text()", namespaces=NS))))
        for t in texts:
            t = t.strip().lower()
            for key in ("voice", "piano", "violin", "tar", "setar", "santur", "santour", "oud", "kamancheh"):
                if key in t:
                    return key
        return None

    # ---------------------------------------------------------------- one element -> one value
    def value_of(self, el):
        """Return (type, value-dict) for an element carrying radif tokens, or None."""
        toks = tokens(el)
        heads = [t for t in toks if t in HEADS]
        facets = [t for t in toks if t in FACETS]
        for u in [t for t in toks if self.v.undeclared(t)]:
            self.err(el, f"#{u} is not declared: add <category xml:id=\"{u}\"> to <classDecls>, or fix the spelling")
        if not heads:
            if facets:
                self.err(el, f"facet(s) {facets} without a head token")
            elif local(el) in ("trill", "mordent", "ornam") and not toks and not el.get("altsym"):
                self.warn(el, "no radif @class: treated as a plain MEI ornament and left out of the record")
            return None
        if len(heads) > 1:
            self.err(el, f"several head tokens {heads}: encode one value per element")
        head = heads[0]
        tname, hspec = HEADS[head]
        name = local(el)
        if tname == "Acc":
            self.err(el, "koron/sori are encoded with @accid, not with @class on a separate element")
            return None
        if name not in HOST_ELEMENTS[tname]:
            self.err(el, f"#{head} ({tname}) cannot be carried by <{name}>; use {sorted(HOST_ELEMENTS[tname])}")
        if "element" in hspec and hspec["element"] != name:
            self.err(el, f"#{head} must be encoded as <{hspec['element']}>")
        if "form" in hspec and el.get("form") != hspec["form"]:
            self.err(el, f"#{head} needs @form='{hspec['form']}' (realisation main–{hspec['neighbour']}–main)")
        span = el.get("startid") is not None and el.get("endid") is not None and name == "dir"
        if G["types"][tname].get("span") and not span:
            self.err(el, f"#{head} is a span value: use <dir> with @startid and @endid")
        if tname == "St" and name == "dir" and not span:
            self.err(el, "a stroke on <dir> must span a passage (@startid and @endid)")

        params = {}
        for f in facets:
            ftype, fspec = FACETS[f]
            target = fspec["for"]
            if ftype != tname or not (target == head or (target.endswith(".*") and head.startswith(target[:-1]))):
                self.err(el, f"facet #{f} does not belong to #{head}")
                continue
            if "requires" in fspec and fspec["requires"] not in facets:
                self.err(el, f"facet #{f} requires #{fspec['requires']}")
            params.setdefault(fspec["param"], []).append((f, fspec["value"]))
        for group in G["types"][tname].get("exclusive_facet_groups", []):
            present = [g for g in group if g in facets or (g.startswith("@") and el.get(g[1:]))]
            if len(present) > 1:
                self.err(el, f"mutually exclusive: {present}")
        return tname, self._expr(el, tname, head, params)

    def _accid(self, el, attr):
        a = el.get(attr)
        if a is None:
            return None
        if a not in ACCID_NAME:
            self.warn(el, f"@{attr}='{a}' is outside the radif accidental domain A")
        return ACCID_NAME.get(a, a)

    def _expr(self, el, tname, head, params):
        def p(name, default=EMPTY):
            vals = params.get(name, [])
            return vals[-1][1] if vals else default

        def cs_value(prefix):
            """Rebuild a nested CS value from facets such as tr.c.riz + tr.c.riz.short."""
            vals = [f for f, _ in params.get("c" if prefix == "tr" else "m", [])]
            if f"{prefix}.c.dorrab" in vals or f"{prefix}.m.dorrab" in vals:
                inv = any(v.endswith("dorrab.inverted") for v in vals)
                return f"Dorrab({'Inverted' if inv else 'Standard'}, ∅)"
            if any(v.endswith(".riz") for v in vals):
                l = "Short" if any(v.endswith("riz.short") for v in vals) else "Long" if any(v.endswith("riz.long") for v in vals) else EMPTY
                return f"Riz({l})"
            if any(v.endswith(".trill") for v in vals):
                return "Trill(∅, ∅, ∅)"
            return EMPTY

        if tname == "St":
            return {"expr": G["types"]["St"]["heads"][head]["value"], "span": el.get("endid") is not None}
        if tname == "CS":
            if head == "cs.riz":
                return {"expr": f"Riz({p('l')})"}
            return {"expr": f"Dorrab({p('v', 'Standard')}, {p('f')})"}
        if tname == "Tr":
            acc = self._accid(el, "accidupper")
            t = acc or p("t")
            return {"expr": f"Trill({t}, {p('k')}, {cs_value('tr')})"}
        if tname == "Aux":
            hspec = G["types"]["Aux"]["heads"][head]
            typ = {"aux.type1": "Type1", "aux.type2": "Type2", "aux.type3": "Type3", "aux.type4": "Type4"}.get(head, EMPTY)
            side = hspec.get("accid_attr")
            other = {"accidupper": "accidlower", "accidlower": "accidupper"}.get(side)
            if other and el.get(other):
                self.warn(el, f"@{other} on a figure whose auxiliary note is the {hspec['neighbour']} neighbour")
            a = (self._accid(el, side) if side else None) or p("a")
            m = cs_value("aux")
            if m.startswith("Trill") and el.get("corresp"):
                ref = el.get("corresp").lstrip("#")
                if ref in self.nested:
                    m = self.nested[ref]
                else:
                    self.err(el, f"@corresp='#{ref}' must point to the <trill> nested by aux.m.trill")
            return {"expr": f"AuxNote({typ}, {a}, {m})"}
        if tname == "Vib":
            i = {"vib.light": "Light", "vib.strong": "Strong"}.get(head, EMPTY)
            return {"expr": f"Vibrato({p('d')}, {i})"}
        if tname == "Perf":
            return {"expr": f"({p('f')}, {p('s')})", "text": "".join(el.itertext()).strip()}
        if tname == "Rep":
            return {"expr": f"Repeat({p('n')}, {p('p')}, {p('δ')})"}
        return {"expr": head}

    # ---------------------------------------------------------------- notes and spans
    def run(self):
        notes = self.doc.xpath("//m:note[@xml:id][not(ancestor::m:expan)]", namespaces=NS)
        attached = defaultdict(list)
        for el in self.doc.xpath("//m:trill | //m:mordent | //m:ornam | //m:fing | //m:dir", namespaces=NS):
            sid = (el.get("startid") or "").lstrip("#")
            if sid:
                attached[sid].append(el)
        records, spans = [], []
        na = set(G["not_applicable_by_instrument"].get(self.instrument or "", []))
        # A trill referenced (@corresp) by an Aux figure carrying aux.m.trill is nested in that figure.
        self.nested = {}
        for el in self.doc.xpath("//m:ornam | //m:mordent", namespaces=NS):
            if "aux.m.trill" in tokens(el) and el.get("corresp"):
                ref = el.get("corresp").lstrip("#")
                tr = self.doc.xpath(f"//m:trill[@xml:id='{ref}']", namespaces=NS)
                if tr:
                    v = self.value_of(tr[0])
                    if v:
                        self.nested[ref] = v[1]["expr"]
        for n in notes:
            nid = n.get(XMLID)
            rec, aux, extra = {}, [], []
            accid = n.get("accid") or next(iter(n.xpath("m:accid/@accid", namespaces=NS)), None)
            if accid in ("koron", "sori"):
                rec["Acc"] = ACCID_NAME[accid]
            for el in list(n.xpath("m:artic", namespaces=NS)) + attached.get(nid, []):
                if local(el) == "dir" and el.get("endid"):
                    continue
                if local(el) == "trill" and el.get(XMLID) in self.nested:
                    continue
                v = self.value_of(el)
                extra += [t for t in tokens(el) if self.v.outside(t)]
                if not v:
                    continue
                tname, val = v
                if tname in na:
                    self.err(el, f"{tname} does not apply to {self.instrument} (⊥)")
                if tname == "Aux":
                    aux.append(val["expr"])
                elif tname in rec:
                    self.err(el, f"note {nid} already has a {tname} value ({rec[tname]}); at most one per type")
                else:
                    rec[tname] = val["expr"]
            if aux:
                rec["Aux"] = "(" + ", ".join(aux) + ")"
            if rec or extra:
                pitch = f"{n.get('pname', '?').upper()}{n.get('oct', '')}"
                records.append({"note": nid, "pitch": pitch, "N": rec, "declared": extra})
        for el in self.doc.xpath("//m:dir[@startid and @endid]", namespaces=NS):
            v = self.value_of(el)
            extra = [t for t in tokens(el) if self.v.outside(t)]
            if not v and extra:
                spans.append({"from": el.get("startid").lstrip("#"), "to": el.get("endid").lstrip("#"),
                              "type": None, "value": " ".join("#" + t for t in extra)})
            if v:
                spans.append({"from": el.get("startid").lstrip("#"), "to": el.get("endid").lstrip("#"),
                              "type": v[0], "value": v[1]["expr"]})
                if v[0] == "Rep":
                    self.check_repeat(el)
        self.check_edition(records)
        self.check_lyrics()
        return records, spans

    def check_repeat(self, d):
        """The phrase runs forwards, and its <choice> holds n-1 copies of it."""
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from expand_repeats import Expander, leaves_of

        ex = Expander(self.doc)
        try:
            start, end = ex.by_id(d.get("startid")), ex.by_id(d.get("endid"))
        except ValueError as e:
            self.err(d, str(e))
            return
        pos = ex.order()
        if pos[start] > pos[end]:
            self.err(d, "repeat span runs backwards (@startid after @endid)")
            return
        ref = (d.get("corresp") or "").lstrip("#")
        choice = self.doc.xpath(f"//m:choice[@xml:id='{ref}']", namespaces=NS) if ref else []
        if not choice:
            self.warn(d, "repeat not written out yet: run tools/expand_repeats.py")
            return
        c = choice[0]
        if not c.xpath("m:abbr", namespaces=NS) or not c.xpath("m:expan", namespaces=NS):
            self.err(c, "a radif repeat <choice> needs both <abbr> and <expan>")
            return
        n = next((int(t.split(".")[-1]) for t in tokens(d) if t.startswith("rep.n.")), 2)
        phrase = sum(len(leaves_of(e)) for e in ex.span_elements(start, end, d.get("staff") or "1"))
        written = sum(len(leaves_of(e)) for e in c.xpath("m:expan/*", namespaces=NS))
        if written != (n - 1) * phrase:
            self.err(c, f"<expan> has {written} events, expected {(n - 1) * phrase} ({n - 1} x {phrase}); rerun expand_repeats.py")


    # ---------------------------------------------------------------- edition level (Figure 6)
    def find(self, uri, el):
        """Resolve '#id' in this file or 'file.mei#id' next to it; None if not found."""
        file, _, frag = (uri or "").partition("#")
        doc = self.doc
        if file:
            path = self.path.parent / file
            if not path.exists():
                self.warn(el, f"cannot open {file} to follow {uri}")
                return None
            doc = self._files.setdefault(file, etree.parse(str(path)))
        hit = doc.xpath(f"//*[@xml:id='{frag}']", namespaces=NS)
        return hit[0] if hit else None

    def meaning(self, el):
        """Check the tokens of a glyph definition; return its value in the paper's notation, or None."""
        toks = tokens(el)
        for u in [t for t in toks if self.v.undeclared(t)]:
            self.err(el, f"#{u} is not declared: add <category xml:id=\"{u}\"> to <classDecls>, or fix the spelling")
        combines = self.props(el, "combines")
        if combines:  # a combined sign: one glyph for several values, each checked as its own value
            values = [self.value(el, part.split()) for part in combines[0].split("|")]
            return " + ".join(v for v in values if v) + " · one combined sign"
        return self.value(el, toks)

    def value(self, el, toks):
        heads = [t for t in toks if t in HEADS]
        facets = [t for t in toks if t in FACETS]
        if not heads:
            if facets:
                self.err(el, f"facet(s) {facets} without a head token")
            own = [t for t in toks if self.v.outside(t)]
            return " ".join(f"#{t} ({self.v.name(t)})" for t in own) + " · outside the grammar" if own else None
        if len(heads) > 1:
            self.err(el, f"several head tokens {heads}: one glyph, one value")
        head = heads[0]
        tname = HEADS[head][0]
        if tname == "Acc":
            return f"Acc = {HEADS[head][1]['value']}"
        params = {}
        for f in facets:
            ftype, fspec = FACETS[f]
            target = fspec["for"]
            if ftype != tname or not (target == head or (target.endswith(".*") and head.startswith(target[:-1]))):
                self.err(el, f"facet #{f} does not belong to #{head}")
                continue
            params.setdefault(fspec["param"], []).append((f, fspec["value"]))
        return f"{tname} = {self._expr(el, tname, head, params)['expr']}"

    @staticmethod
    def props(el, name):
        return [v.strip() for v in el.xpath(f"m:symProp[m:propName='{name}']/m:propValue/text()", namespaces=NS)]

    @staticmethod
    def kind(expr):
        if expr.get("type") in ("narration", "transcription"):
            return expr.get("type")
        roles = expr.xpath("m:contributor/@role", namespaces=NS)
        return "transcription" if "transcriber" in roles else "narration" if "performer" in roles else None

    def text(self, el, path):
        return ", ".join(" ".join("".join(h.itertext()).split()) for h in el.xpath(path, namespaces=NS))

    def check_edition(self, records):
        ed, x = self.edition, self.text
        if self.v.added:
            ed.append(f"vocabulary     declared in this file: {', '.join(self.v.added)}")
        for c in self.doc.xpath("//*[@class]", namespaces=NS):
            if local(c) in ("artic", "trill", "mordent", "ornam", "fing", "dir", "symbolDef"):
                continue  # checked with their values
            for t in tokens(c):
                if self.v.undeclared(t):
                    self.err(c, f"#{t} is not declared: add <category xml:id=\"{t}\"> to <classDecls>, or fix the spelling")
        for w in self.doc.xpath("//m:workList/m:work", namespaces=NS):
            master, period, poet = x(w, "m:composer"), x(w, "m:creation/m:date"), x(w, "m:lyricist")
            kind = w.get("type") or "radif"
            ed.append(f"{kind:<14} {x(w, 'm:title').removeprefix('Radif: ')}"
                      + (f" · master {master}" if master else "") + (f", {period}" if period else "")
                      + (f" · by {poet}" if poet else "") + (f" · {x(w, 'm:notesStmt/m:annot[@type=' + chr(39) + 'form' + chr(39) + ']')}"
                                                              if w.xpath("m:notesStmt/m:annot[@type='form']", namespaces=NS) else ""))
        for e in self.doc.xpath("//m:expression", namespaces=NS):
            k, eid = self.kind(e), e.get(XMLID)
            perf = x(e, "m:perfMedium//m:perfRes")
            if k == "narration":
                who = x(e, "m:contributor[@role='performer']")
                if not who:
                    self.err(e, f"narration '{eid}' needs its narrator: <contributor role=\"performer\">")
                ed.append(f"narration      {who or '?'}" + (f" on {perf}" if perf else ""))
            elif k == "transcription":
                who, year = x(e, "m:contributor[@role='transcriber']"), x(e, "m:creation/m:date")
                schools = [t for c in e.xpath("m:classification//m:term/@class", namespaces=NS) for t in c.split()]
                schools = [t.lstrip("#") for t in schools]
                for t in schools:
                    if t in self.v.declared and t not in self.v.schools:
                        self.err(e, f"#{t} is declared, but not as a school: put its <category> in the radif-schools taxonomy")
                if not schools:
                    self.err(e, f"transcription '{eid}' names no school: add <classification> with a #school.* term")
                src = e.xpath("m:relationList/m:relation[@rel='isTransformationOf']/@target", namespaces=NS)
                narr = self.find(src[0], e) if src else None
                if not src:
                    self.err(e, f"transcription '{eid}' must point to its narration: <relation rel=\"isTransformationOf\">")
                elif narr is None or local(narr) != "expression":
                    self.err(e, f"isTransformationOf must point to the narration (an <expression>), not {src[0]}")
                by = x(narr, "m:contributor[@role='performer']") if narr is not None else ""
                ed.append(f"transcription  {who or '?'}" + (f", {year}" if year else "") + (f", for {perf}" if perf else "")
                          + f" · school {' + '.join(self.v.schools.get(t, t) for t in schools) or '?'}"
                          + (f" · from the narration by {by}" if by else ""))
            elif e.get("type"):
                ed.append(f"{e.get('type'):<14} {x(e, 'm:title')}")
            else:
                self.warn(e, "no @type: say what this expression is (narration, transcription, or a kind of your own)")
        for m in self.doc.xpath("//m:manifestationList/m:manifestation", namespaces=NS):
            tgt = m.xpath("m:relationList/m:relation[@rel='isEmbodimentOf']/@target", namespaces=NS)
            tr = None
            if not tgt:
                self.err(m, "an edition must point to its transcription: <relation rel=\"isEmbodimentOf\">")
            for t in tgt:  # an anthology can embody several
                hit = self.find(t, m)
                if hit is None or local(hit) != "expression":
                    self.err(m, f"an edition embodies a transcription, but {t} is nothing in this file")
                elif self.kind(hit) == "narration":
                    self.err(m, f"an edition embodies a transcription, but {t} is a narration")
                else:
                    tr = tr if tr is not None else hit
            facts = [f"engraved by {x(m, 'm:titleStmt/m:contributor')}" if x(m, "m:titleStmt/m:contributor") else "",
                     x(m, "m:pubStmt/m:publisher"), x(m, "m:pubStmt/m:date"),
                     f"{x(m, 'm:physDesc/m:extent')} pages" if x(m, "m:physDesc/m:extent") else "",
                     ", ".join(x(a, ".") for a in m.xpath("m:notesStmt/m:annot", namespaces=NS)),
                     f"of the transcription by {x(tr, 'm:contributor[@role=' + chr(39) + 'transcriber' + chr(39) + ']')}"
                     if tr is not None and self.kind(tr) == "transcription" else ""]
            ed.append(" · ".join([f"edition        {x(m, 'm:titleStmt/m:title')}"] + [f for f in facts if f]))
            for it in m.xpath("m:itemList/m:item", namespaces=NS):
                ed.append(f"copy           {it.get(XMLID)}" + (f" · {x(it, 'm:notesStmt/m:annot')}" if x(it, "m:notesStmt/m:annot") else ""))

        # glyph tables: a school's canonical glyphs, or one edition's conventions
        for table in self.doc.xpath("//m:symbolTable", namespaces=NS):
            school = next((t for t in tokens(table) if t in self.v.schools), None)
            defs = table.xpath("m:symbolDef", namespaces=NS)
            if school:
                ed.append(f"school         {self.v.schools[school]}: {len(defs)} canonical glyphs")
            for sd in defs:
                sid, status = sd.get(XMLID), self.props(sd, "status")
                status = status[0] if status else None
                if status and status not in self.v.statuses:
                    self.err(sd, f"status '{status}' is not declared: add a <category> labelled '{status}' to the radif-glyph-status taxonomy")
                if status == "unresolved":
                    cands = self.props(sd, "candidate_reading")
                    if tokens(sd):
                        self.err(sd, "an unresolved glyph has no meaning yet: remove @class and list candidate_reading values")
                    if not cands:
                        self.err(sd, "an unresolved glyph needs at least one candidate_reading")
                    ed.append(f"glyph {sid}  unresolved · could be {', '.join(cands) or '?'}")
                    continue
                if status == "outside-grammar":
                    if any(t in HEADS or t in FACETS for t in tokens(sd)):
                        self.err(sd, "a glyph outside the grammar cannot carry grammar tokens")
                    for u in [t for t in tokens(sd) if self.v.undeclared(t)]:
                        self.err(sd, f"#{u} is not declared: add <category xml:id=\"{u}\"> to <classDecls>, or fix the spelling")
                    ed.append(f"glyph {sid}  outside the note-level grammar ({x(sd, 'm:symName')})")
                    continue
                if status:  # a status declared by the encoder
                    ed.append(f"glyph {sid}  status {status}")
                    continue
                if not tokens(sd):
                    self.err(sd, "a glyph needs a meaning (@class) or a status (such as unresolved or outside-grammar)")
                    continue
                val = self.meaning(sd)
                for src in self.props(sd, "meaning_source"):
                    if src not in self.v.sources:
                        self.err(sd, f"meaning_source '{src}' is not declared: add a <category> labelled '{src}' to the radif-meaning-sources taxonomy")
                line = f"glyph {sid}  means {val}"
                if sd.get("corresp"):
                    parent = self.find(sd.get("corresp"), sd)
                    if parent is not None:
                        if sorted(tokens(parent)) != sorted(tokens(sd)):
                            self.err(sd, f"follows {sd.get('corresp').split('#')[-1]}, which means "
                                         f"{' '.join('#' + t for t in tokens(parent))}, but this glyph means "
                                         f"{' '.join('#' + t for t in tokens(sd))}")
                        psch = next((t for t in tokens(parent.getparent()) if t in self.v.schools), None)
                        line += f" · follows the {self.v.schools.get(psch, '?')} school"
                ed.append(line)

        # a sign drawn with an edition's glyph
        drawn = {}
        for el in self.doc.xpath("//*[@altsym]", namespaces=NS):
            sd = self.find(el.get("altsym"), el)
            if sd is None or local(sd) != "symbolDef":
                self.err(el, f"@altsym='{el.get('altsym')}' points to no <symbolDef>")
                continue
            mine = tokens(el) or ([f"acc.{el.get('accid')}"] if el.get("accid") in ("koron", "sori") else [])
            if tokens(sd) and mine and sorted(mine) != sorted(tokens(sd)):
                self.err(el, f"drawn with glyph {sd.get(XMLID)}, which means {' '.join('#' + t for t in tokens(sd))}, "
                             f"but the sign says {' '.join('#' + t for t in mine)}")
            host = el if local(el) == "note" else el.getparent() if local(el.getparent()) == "note" else None
            if host is not None:
                drawn.setdefault(host.get(XMLID), []).append(sd.get(XMLID))
        for r in records:
            if r["note"] in drawn:
                r["glyphs"] = drawn[r["note"]]

        # modes: dastgāh / āvāz / gusheh as nested <mdiv>s; any other @type is reported as it is
        for md in self.doc.xpath("//m:mdiv[@type]", namespaces=NS):
            k, label = md.get("type"), md.get("label")
            own = [t for t in tokens(md) if t in self.v.modes]
            if k not in KIND_NAME:
                ed.append(f"{k:<14} {label or ''}".rstrip())
                continue
            if k in ("dastgah", "avaz"):
                if not own:
                    if not tokens(md):
                        self.err(md, f"a {KIND_NAME[k]} <mdiv> needs @class pointing to its mode (declare it in radif-modes if it is missing)")
                    continue
                mk, name, parent = self.v.modes[own[0]]
                if mk != k:
                    pname = self.v.name(parent) if parent else ""
                    self.err(md, f"#{own[0]} is a{'n āvāz of ' + pname if mk == 'avaz' else ' ' + KIND_NAME[mk]}, "
                                 f"not a{'n' if k == 'avaz' else ''} {KIND_NAME[k]}: use type=\"{mk}\"")
                    continue
                ed.append(f"{KIND_NAME[k]:<14} {name}" + (f" (āvāz of {self.v.name(parent)})" if parent else "")
                          + (f" · printed as \"{label}\"" if label else ""))
            else:
                outer = md.xpath("ancestor::m:mdiv[@type='dastgah' or @type='avaz']", namespaces=NS)
                if not outer:
                    self.err(md, "a gusheh belongs to a dastgāh or āvāz: nest it in that <mdiv>")
                    continue
                if not label:
                    self.err(md, "give the gusheh's name as this edition prints it in @label")
                om = next((t for t in tokens(outer[-1]) if t in self.v.modes), None)
                line = f"gusheh         {label or '?'} · in {self.v.name(om) if om else '?'}"
                if own:
                    gk, gname, gparent = self.v.modes[own[0]]
                    if gk != "gusheh":
                        self.err(md, f"#{own[0]} is a {KIND_NAME[gk]}, not a gusheh")
                    elif gparent and om and gparent != om:
                        self.err(md, f"#{own[0]} is a gusheh of {self.v.name(gparent)}, but this <mdiv> is in {self.v.name(om)}")
                    variants = [l.text for l in self.v.declared[own[0]].xpath("m:label", namespaces=NS)]
                    line += f" · = {own[0]} ({' / '.join(variants)})"
                ed.append(line)
        pages = [pb.get("n") for pb in self.doc.xpath("//m:pb[@n]", namespaces=NS)]
        if pages:
            ed.append(f"pages          {', '.join(pages)}")


    # ---------------------------------------------------------------- lyrics
    def check_lyrics(self):
        """Each verse line names its language (and transliteration system); words open and close; the sung
        text is read back, and without the syllables marked inserted or repeated, the poem's text."""
        ed, lines, scripts = self.edition, {}, set()
        for v in self.doc.xpath("//m:note[not(ancestor::m:expan)]/m:verse", namespaces=NS):
            lang = v.get(XMLLANG)
            if not lang:
                self.err(v, "say which language and script this verse is in: @xml:lang (fa = Persian script, fa-Latn = transliteration)")
            elif lang.endswith("-Latn") and not v.get("translit"):
                self.warn(v, "name the transliteration system in @translit")
            if lang:
                scripts.add(SCRIPT_NAME.get(lang, lang))
            lines.setdefault((v.get("n") or "1", lang or "?", v.get("translit") or ""), []).extend(v.xpath("m:syl", namespaces=NS))
        for (n, lang, translit), syls in lines.items():
            sung, poem, opened = [], [], None
            for syl in syls:
                wp, t = syl.get("wordpos") or "s", "".join(syl.itertext()).strip()
                if wp in ("i", "s") and opened is not None:
                    self.err(opened, f"the word begun with '{''.join(opened.itertext()).strip()}' is not closed: its last syllable needs wordpos=\"t\"")
                    opened = None
                if wp in ("m", "t") and opened is None:
                    self.err(syl, f"'{t}' continues a word (wordpos {wp}) that no syllable began (wordpos i)")
                for out in (sung, poem):
                    if out is poem and set(tokens(syl)) & {"lyric.inserted", "lyric.repeated"}:
                        continue
                    out.append(("" if wp in ("m", "t") and out else " ") + t)
                opened = syl if wp in ("i", "m") else None
            if opened is not None:
                self.err(opened, f"the word begun with '{''.join(opened.itertext()).strip()}' is not closed: its last syllable needs wordpos=\"t\"")
            ed.append(f"verse {n} ({lang}{', ' + translit if translit else ''}): {''.join(sung).strip()}")
            if poem != sung:
                ed.append(f"  as the poem: {''.join(poem).strip()}")
        for d in self.doc.xpath("//m:div[.//m:l]", namespaces=NS):
            ls = ["".join(l.itertext()).strip() for l in d.xpath(".//m:l", namespaces=NS)]
            lang = (d.xpath("ancestor-or-self::*[@xml:lang][1]/@xml:lang", namespaces=NS) or ["?"])[0]
            scripts.add(SCRIPT_NAME.get(lang, lang))
            ed.append(f"poem printed   {len(d.xpath('.//m:lg', namespaces=NS))} couplets, {len(ls)} lines ({lang}): {ls[0]} / …")
        for md in self.doc.xpath("//m:mdiv[@decls]", namespaces=NS):
            for ref in md.get("decls").split():
                w = self.find(ref, md)
                if w is None or local(w) != "work":
                    self.err(md, f"@decls='{ref}' points to no <work> (the poem sung here)")
        declared = [x for m in self.doc.xpath("//m:manifestation/m:notesStmt/m:annot[@type='lyric_script']", namespaces=NS)
                    for x in "".join(m.itertext()).split(", ")]
        if scripts:
            ed.append(f"lyrics in      {', '.join(sorted(scripts))}")
            if declared and set(declared) != scripts:
                self.warn(self.doc.getroot(), f"the edition declares lyric_script {declared}, but the lyrics are in {sorted(scripts)}")


def fmt(rec):
    order = ["Acc", "St", "CS", "Tr", "Aux", "Vib", "Perf"]
    return "{" + ", ".join(f"{k} = {rec[k]}" for k in order if k in rec) + "}"


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        sys.exit(__doc__)
    path = Path(argv[0])
    out = argv[argv.index("--records") + 1] if "--records" in argv else None
    quiet = "--quiet" in argv
    c = Checker(path)
    records, spans = c.run()
    if not quiet:
        print(f"{path.name}: {len(records)} notes with radif values, {len(spans)} spans"
              + (f", instrument: {c.instrument}" if c.instrument else ""))
        for r in records:
            print(f"  {r['note']:<8} {r['pitch']:<4} {fmt(r['N'])}" + (f"  also {' '.join('#' + t for t in r['declared'])}" if r.get("declared") else ""))
        for s in spans:
            print(f"  span {s['from']}..{s['to']}: " + (f"{s['type']} = {s['value']}" if s["type"] else s["value"]))
        for line in c.edition:
            print(f"  {line}")
    for w in c.warnings:
        print("  warning:", w)
    for e in c.errors:
        print("  ERROR:", e)
    if out:
        with open(out, "w") as fh:
            for r in records:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{path.name}: {'OK' if not c.errors else f'{len(c.errors)} grammar error(s)'}")
    return 1 if c.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
