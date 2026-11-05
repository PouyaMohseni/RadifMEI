# Radif in MEI: encoding v0.1

This encodes radif notation in **plain MEI 5.1**: no new elements, attributes or values. The
radif-specific part is a controlled vocabulary (`radif-taxonomy.xml`), a set of rules taken
from the paper's note-level grammar (`grammar.json`), and per-school rendering profiles
(`render/profiles/`). It follows the direction Perry Roland suggested in music-encoding
discussion #1794: put meaning in `@class` that points into an MEI taxonomy, rather than
extending the schema.

Every example in `examples/` validates against `mei-all` 5.1 and passes the grammar check.

## 1. Three layers

| Layer | What it records | Where it lives |
|---|---|---|
| **Meaning** (grammar) | which modifier values a note carries, e.g. `Tr = Trill(Koron, ∅, Riz(Short))` | `@class` tokens, plus native MEI attributes where they exist (`@accid`, `@accidupper`, `@form`) |
| **Appearance** (school or edition) | which glyph, and where: above, side by side, fused | a school profile at render time. Explicit `@glyph.num`, `@place` or `<ornam>` content in the file overrides it |
| **Provenance** (edition) | what each glyph means *in this book*, how that was established, what is unresolved | `<symbolTable>` in `<scoreDef>`, and the FRBR records in `<meiHead>` |

The same meaning-layer file renders in Hedayat's, Vaziri's or the consensus notation by
switching the profile and font. The MEI never changes.

## 1a. What is fixed and what is open

Only the **note-level grammar** is fixed: the `radif` taxonomy and its rules come from
`grammar.json`, because they are the paper's formal grammar. Everything else is a starting set
that an encoding can extend:

| Vocabulary (taxonomy) | Starting set | To add one |
|---|---|---|
| `radif-schools` | the corpus's five schools | a `<category>` in that taxonomy |
| `radif-modes` | 7 dastgāh, 5 āvāz (`@type="dastgah"` / `"avaz"`) | a `<category type="avaz">` inside its dastgāh, or `type="dastgah"` at the top |
| gusheh | none yet (empty in the dataset) | a `<category type="gusheh">` inside its dastgāh or āvāz, one `<label>` per spelling |
| `radif-meaning-sources` | the paper's four | a `<category>`; its `<label>` is the value written in `symProp` |
| `radif-glyph-status` | unresolved, outside-grammar | a `<category>`; its `<label>` is the value |
| signs outside the grammar | none | a `<taxonomy>` of your own, e.g. `my-signs` with `x.pushideh` |
| expression kinds | narration, transcription | any `@type`; the checker applies rules only to the two it knows |

Declarations go in the file's own `<classDecls>` (the copy of `radif-taxonomy.xml` it carries).
The rule is **declared, not pre-approved**: `radif_check.py` accepts any token declared in the
file or in `radif-taxonomy.xml`, lists what the file added ("vocabulary: declared in this
file: …") so a reviewer sees every extension, and reports an undeclared token as an error, which
catches typos. A declared token outside the grammar is reported beside the note's record
(`also #x.pushideh`) with no grammar rules applied. To share an addition across files, add it to
the data the taxonomy is built from (`radif_model.json`, or `MODES` in `tools/build_taxonomy.py`).

## 2. How the grammar shapes the encoding

The grammar shapes four things:

1. **The unit of encoding: one value, one element.** Each modifier value on a note is one MEI
   element. A note's record *N* is the set of elements attached to it, through `artic` children
   or `@startid`. "At most one value per type" becomes a checkable rule. Aux is the exception:
   it is a sequence, kept in written order (document order). Rep is a span (`@startid` +
   `@endid`). St is never nested inside another value, as the paper requires.
2. **Token structure.** Every element has one **head token** (the constructor, e.g. `tr.trill`)
   and **facet tokens** (its parameters, e.g. `tr.k.singlestring`, `tr.c.riz.short`). The
   taxonomy is generated from the grammar, so tokens and grammar cannot drift apart.
3. **Validation.** `tools/radif_check.py` enforces the rules and reports violations by line.
   It checks the host element, that each facet belongs to its head, the exclusive parameter
   groups, the disjointness of trill target t, the `@form` of eshāreh types 3 and 4, at most
   one value per type, and ⊥ by instrument.
4. **Derivation.** The same tool prints each note's record in the paper's notation. Every
   compound identifier in the OSF vocabulary round-trips to its dataset formal expression
   (`examples/02-dataset-compounds.mei`). That makes the paper's cross-edition search possible:
   "every note with an auxiliary figure of type 1, whatever its glyph".

The grammar does **not** decide glyph shape, size, stacking or fusion. Those vary by school
(Section 6) and stay out of the meaning layer.

## 3. Mapping, type by type

| Type | MEI host | Example |
|---|---|---|
| Acc | `note/@accid`, `keyAccid/@accid` (native: `koron`, `sori`) | `<note pname="b" oct="4" accid="koron"/>` |
| St | `<artic>` child of the note | `<artic class="#st.rast"/>` |
| St over a passage | `<dir>` with `@startid` + `@endid` | `<dir startid="#n1" endid="#n8" class="#st.chap" extender="true">∨</dir>` |
| CS | `<artic>` child of the note | `<artic class="#cs.dorrab #cs.dorrab.f3"/>` |
| Tr | `<trill>` | `<trill startid="#n1" accidupper="koron" class="#tr.trill #tr.c.riz #tr.c.riz.short"/>` |
| Aux type 1, 2, ∅ | `<ornam>` | `<ornam startid="#n1" class="#aux.type1 #aux.m.riz #aux.m.riz.short"/>` |
| Aux type 3 / 4 | `<mordent form="upper">` / `<mordent form="lower">` | `<mordent startid="#n1" form="upper" class="#aux.type3"/>` |
| Vib | `<ornam>` | `<ornam startid="#n1" class="#vib.strong #vib.d.down"/>` |
| Perf | `<fing>` (the printed numeral or letter is its content) | `<fing startid="#n1" class="#perf.fing #perf.f.thumb">ش</fing>` |
| Rep | `<dir>` with `@startid` + `@endid` over the phrase, plus a `<choice>` (`<abbr>`/`<expan>`) where the repetition is notated (Section 5a) | `<dir startid="#n1" endid="#n4" class="#rep.repeat #rep.n.3">3</dir>` |

Notes:

* **Auxiliary-note accidental (a).** Use `@accidupper` for types 1 and 3 and `@accidlower` for
  types 2 and 4, following which neighbour the figure uses (Figure 5).
* **Eshāreh types 3 and 4 by realisation.** Type 3 is main–upper–main (Fig. 5c), which is MEI
  `form="upper"`. Type 4 is main–lower–main, which is `form="lower"`. The vocabulary's English
  glosses ("mordent" / "inverted mordent") are the reverse of modern English usage, where
  main–upper–main is the *inverted* mordent. The encoding follows the realisation.
* **Compounds in the dataset.** An id with `+` either becomes one element with facets (a nested
  value, e.g. `aux.type1+cp.riz.short`) or several elements (separate values, e.g.
  `aux.type1+pl.chap` → `<ornam class="#aux.type1">` + `<artic class="#st.chap">`). The full
  table is `dataset_aliases` in `grammar.json`. Ids containing `+` cannot be `xml:id`s, which
  is a second reason to decompose them.
* **∅ and ⊥.** ∅ (not specified) is simply the absence of a token. ⊥ (does not apply) is
  derived from the instrument (`staffDef/@label`, `perfRes`), so it is not encoded per note.
  The checker rejects a stroke on a voice staff.

## 4. Nested or co-occurring?

The grammar can express a combination in two ways:
- **nested:** the trill's c, or the figure's m;
- **co-occurring:** two values in the same record N.

The encoding needs a rule. v0.1 proposes:

> **Nest** when the source treats the two as *one gesture*: the trill is played with riz, or
> the eshāreh is played on the third note of the dorrāb. The dataset's compound ids are exactly
> these cases. **Co-occur** when they are independent signs on the same note.

A nested trill inside a figure (`aux.m.trill`) has its own parameters and glyph, so it keeps
its own `<trill>` element. The figure points to it with `@corresp`, and the checker then counts
it inside the figure, not as a separate Tr. This is how example (b) of the discussion is encoded:
`AuxNote(Type2, ∅, Trill(Koron, ∅, Riz(Short)))`.

## 5a. Repeats

A repetition has two parts in MEI:

1. **Meaning.** A `<dir>` spans the phrase (`@startid`, `@endid`). Its `@class` holds
   `Repeat(n, p, δ)`: `rep.repeat` plus `rep.n.2`–`rep.n.12`, `rep.p.same|higher|lower` and
   `rep.d.1|2|3`. Its text is whatever the edition prints, such as "3" or "A".
2. **Notation and performance.** A `<choice>` stands where the edition notates the repetition.
   This is MEI's own mechanism for notational shorthand.
   - `<abbr type="radif-repeat">` holds the shorthand as printed: a `<space>` where an in-staff
     sign stands, or nothing for a boxed phrase.
   - `<expan type="radif-repeat">` holds the n−1 repetitions written out.

   The `<dir>` points to the `<choice>` with `@corresp`.

Encoders write only the phrase, the `<dir>`, and a `<space type="radif-repeat-sign">` where the
edition writes its sign. `tools/expand_repeats.py` builds the `<choice>`. It runs inside
`build_examples.py` and is safe to rerun.

* **n** is the total number of times the phrase sounds, the written one included. With no
  number in the source (∅), the expansion assumes 2 and is typed `assumed-n`.
* **p, δ:** repetition k moves k·δ scale steps (a sequence). Each moved note takes the
  governing key signature's accidental for its new step, koron and sori included.
* **Free meter:** use `measure/@metcon="false"` for unmeasured passages.

Every repetition variant in the corpus (`examples/04-repeats.mei`):

| Variant | Editions | Encoding |
|---|---|---|
| sign in the staff after the phrase | Vaziri 1933, Maroufi, Saba, Payvar, Tajvidi, Lashgari, Barkhordar | `<space type="radif-repeat-sign">` after the phrase |
| bracket under the phrase | Vaziri school | nothing extra: a way of writing the same span |
| phrase framed, count above | Talai 1995, Fereydouni 2004, Hedayat 2012 | `rep.n.N`, printed count as `<dir>` text, empty `<abbr>` |
| repeat higher / lower | Vaziri 1936, Saba 1981 | `rep.p.higher|lower`, `rep.d.1` |
| strokes after a figure; dots + number | Hedayat 1920, 2013 | `rep.n.N` from the strokes or number (reading to confirm) |
| phrase across a barline | Barkhordar 2018 | span across measures |
| sign pointing back to a lettered passage | Tajvidi 1991 | `<space type="radif-repeat-sign" corresp="#rep">` at the sign |
| repeat inside a repeated phrase | not attested, supported | inner spans are expanded first |

Selecting `./expan` everywhere (e.g. Verovio `choiceXPathQuery`) gives the performed sequence
from the same file. The checker verifies that each expansion holds (n−1) × the phrase's events.

## 5. Edition level (Figure 6) in MEI

`tools/edition_header.py "<edition>"` writes the model for any corpus edition
(`examples/03-edition-*.mei`), plus a file for each school whose glyphs that edition follows
(`examples/00-school-*.mei`). `radif_check.py` checks all of it and prints the chain it reads.
The primer's three Edition chapters teach it one entity at a time.

| Paper (Figure 6) | Fields | MEI |
|---|---|---|
| Radif | name, master, period, description | `workList/work`: `title`, `composer`, `creation/date`, `notesStmt/annot` |
| Narration | narrator, origin_instrument | `work/expressionList/expression type="narration"`: `contributor role="performer"`, `perfMedium` |
| Transcription | transcriber, year, instrument | `expression type="transcription"`: `contributor role="transcriber"`, `creation/date`, `perfMedium`, `relation rel="isTransformationOf"` → the narration |
| Transcription school | name, period | `category xml:id="school.*"` in `radif-taxonomy.xml`; the transcription's `classification/termList/term class="#school.*"` (several terms if it draws on several schools) |
| Symbol convention | glyph, semantic_id, positional_rule, description | school file: `scoreDef/symbolTable class="#school.*"`, one `symbolDef` per glyph with `@class`, `symProp`, `graphic`, `annot` |
| Edition | engraver, publisher, year, pages, notation_style, staff_type, lyric_script, annotation_language | `manifestationList/manifestation`: `titleStmt/contributor role="engraver"`, `pubStmt`, `physDesc/extent unit="pages"`, `notesStmt/annot type="…"`, `relation rel="isEmbodimentOf"` → the transcription |
| (copy) | digitization_method | `manifestation/itemList/item`, `annot type="digitization_method"` |
| Transcription convention | glyph, semantic_id, positional_rule, preface_page, source, derived_from | the edition's `scoreDef/symbolTable/symbolDef`: `@class` (meaning), `symProp` (positional_rule, preface_page, meaning_source), `graphic`, `mapping type="smufl"`; derived_from = `@corresp` → the school's `symbolDef` |
| Uncertainty | glyph, candidate_readings, reason | `symbolDef` with no `@class`; `symProp` status = unresolved, candidate_reading (one each), reason |
| Modes, Dastgah, Avaz | id, name, parent_dastgah | `category xml:id="mode.*"` in `radif-taxonomy.xml` (each āvāz nested in its dastgāh); `mdiv type="dastgah"` or `type="avaz"` with `@class="#mode.*"` |
| Gusheh | id, name, name_variants | `mdiv type="gusheh" label="(name as printed)" class="#gusheh.*"` nested in its dastgāh or āvāz `mdiv`; `category type="gusheh"` with one `label` per name variant |

A glyph the grammar has no value for (pushideh, bowings, glissando) has `symProp` status =
outside-grammar instead of a `@class`. `meaning_source` is one of preface consultation,
cross-edition comparison, audio alignment, expert input.

A sign in the music can point to the glyph the book used with `@altsym="#conv.hedayat-1920.up"`
(for an accidental, on a child `<accid>`). Its meaning stays in `@class`, so a diplomatic encoding
and a semantic query read the same file. The checker requires the two to name the same value.
Pages are `<pb n="(page number)" facs="#(surface)"/>`, with the scans in `<facsimile>`.

What the checker enforces at this level: a narration has a performer; a transcription has a
school from `radif-schools` and `isTransformationOf` a narration; an edition `isEmbodimentOf` a
transcription; every `symbolDef` has a meaning or a status, an unresolved one has candidates and
no `@class`; a derived glyph means what its school's glyph means; `@altsym` agrees with `@class`;
a dastgāh/āvāz `mdiv` points to a mode of the right kind, and a gusheh sits inside one and has a
`@label`.

## 5b. Lyrics

Plain MEI lyrics, with no new elements. Two real pages are encoded as examples, each linked to its
scan through `<facsimile>` zones: `examples/05-page-vaziri-1922.mei` (Dastur-e Tār, no. 259, a
masnavi by Nezām Vafā) and `examples/06-page-massoudieh-1985.mei` (p. 151, Masnavi-ye Mokhālef,
Saʿdi). Both are the first two systems only and were read from screenshots, so they need proofreading.

| What the book prints | MEI |
|---|---|
| a syllable under a note | `<verse n="1" xml:lang="…"><syl wordpos="i\|m\|t\|s" con="d\|u\|s">` on the note |
| Persian script / a transliteration | `xml:lang="fa"` / `xml:lang="fa-Latn"` with `@translit` naming the system (`vaziri-1922`, `massoudieh-1985`) |
| a melisma | `con="u"` on the syllable, plus the printed slur |
| a syllable on a grace note (Vaziri puts the meter's short syllables there) | the `<verse>` on the grace note |
| syllables that cross word boundaries (`mā lo ǧā ho` for *māl-o ǧāh-o*) | copied as printed; the words live in the poem record |
| the whole poem printed apart | `<div type="lyrics"><lg type="beyt"><l>…</l><l>…</l></lg>` after the music |
| the poem and poet | `<work type="poem">` with `<lyricist>` and `<annot type="form">`; the gusheh's `<mdiv decls="#…">` points to it |
| words the singer adds or repeats | `@class="#lyric.inserted"` / `"#lyric.repeated"` on the `<syl>` (taxonomy `radif-lyrics`, open) |
| a line under a phrase with no alignment | `<dir type="lyric-line" startid endid xml:lang="…">`; this is the one stretch, since MEI has no element for unaligned lyrics |
| different words on each pass of a repeat | `<verse n="1">`, `<verse n="2">` on the same notes |
| printed titles in two scripts | `<pgHead>` with one `<rend xml:lang>` each; the `<mdiv>` keeps one `@label` |

Text is stored in reading order, so right-to-left Persian is not an encoding problem; it only
matters when a renderer draws a split word (it should keep the letters joined). Do not store
tatweel or joiners in the text.

The checker requires `@xml:lang` on every verse (and warns when a transliteration has no
`@translit`), checks that every word begun with `wordpos="i"` is closed, follows `@decls` to the
poem, and reads the text back: the line as sung and, without inserted or repeated syllables, as
the poem. It also lists the scripts the lyrics are in, and warns if the edition's `lyric_script`
says otherwise.

## 6. Rendering: stacked, side by side, or fused

The crops in `dataset/` show that schools combine signs in all three ways:

| Combination | School | Arrangement | Evidence |
|---|---|---|---|
| trill + riz | During 1995, 2006 | **stacked**: riz dots under the "tr" | `dataset/tr-rz` |
| chārak-teri + riz | Vaziri 1936 | **side by side**: trill sign, then riz | `dataset/cht-rz` |
| tekiyeh + chap | Talai 1995 | **side by side**: "»." | `dataset/tk-up` |
| eshāreh + dorrāb | Talai 1995 | **side by side**: ".>" | `dataset/ehs-p-db` |
| tekiyeh + tak riz | Hedayat 1920 | **fused** into one sign | `dataset/tk-rz` |

So arrangement is a property of the **school**, not of the meaning. `render/prepare.py` turns
meaning-layer MEI into Verovio-ready MEI using a profile (`render/profiles/<school>.json`):

* **stack** → separate control events. Verovio stacks them in document order, so the prep
  reorders them by the profile's `stack_order` (note outwards: cs, st, aux, tr, vib, perf). A stroke always stands outside a compound stroke (Λ over T) in every profile.
  `"side": "inner"` puts the nested sign between the note and its host (During).
* **juxtapose** → one `<ornam>` holding several `<symbol>`s, drawn on one line.
* **fuse** → one ligature code point in the school's font. If the font lacks it, the prep
  falls back to juxtapose (Hedayat's tekiyeh + tak riz does this for now).
* It also draws what Verovio does not:
  - accidentals on `<ornam>`;
  - the koron+flat compound (a pair of small accidentals);
  - dorrāb finger numbers.

All of this works in Verovio 6.2 without code changes. See `examples/png/*.png`: each example in
every profile.

## 6a. Gesture: how the signs are played

The meaning stays in `@class`. How a sign is *played* is a separate reading, kept in
`gestures.json`: for each grammar value, one or more named gestures, each with its source.
The defaults follow Figure 5 of the paper (written on a quarter note):

| Value | Default gesture (Figure 5) |
|---|---|
| tekiyeh `aux.type1` | the note for a dotted eighth, then the upper neighbour (sixteenth), slurred |
| payin `aux.type2` | the same with the lower neighbour |
| bala-payin `aux.type3` | note, upper (two thirty-seconds), then the note held, slurred |
| payin-bala `aux.type4` | the same with the lower neighbour |
| riz `cs.riz` | written out as a dotted sixteenth, then five thirty-seconds, strokes alternating right / left: its shape on paper. Riz is rāst o chap-hā-ye peyvasteh, right and left strokes joined without a break (a tremolo), so the player plays it as one: the first stroke longer (three steps, with room before the chain), then chap and rast continuously at one speed, 90 ms a stroke (chosen by ear), whatever the written value; with a stroke sign the chain starts on that stroke (riz with chap: chap, rast, chap …); the written-out values remain a reading in Sound |
| dorrāb `cs.dorrab` | sixteenth, sixteenth, eighth: right, left, right |

Everything else is marked by its source: the paper's text (the right stroke stronger, a trill to the
next scale step unless an accidental or 3 / 4 says otherwise, vibrato up / down / both), or
**assumption** (speeds, depths, short and long riz, the inverted dorrāb, koron and sori in cents).
The paper says koron and sori are not exact quarter tones, so they are a setting
(quarter tones by default; LilyPond's −60 / +40 and others to compare).

`radiftext/perform.js` reads a meaning-layer MEI with this table:

* `perform()` gives timed events (pitch in cents, stroke, loudness, vibrato) with repeats
  written out (`rep.n`, higher / lower by k·δ steps). The editor plays them on a synthesized tar
  (a plucked-string model: a course of two strings, the plectrum's click, a body filter).
* `gestureMei()` writes them into the MEI, so plain Verovio plays them: hidden layers 2 and 3
  of the same staff (`@visible="false"`, `@type="radif-gesture"`, each note `@corresp` to the
  written one and `@label` naming the gesture). Patterns are notes, riz is a `<bTrem>`, a trill is
  two `<bTrem>`s a sixty-fourth apart. The written note is kept, at `@vel="1"`. Tested in Verovio
  6.2: `@dur.ges` moves the later notes and the spacing, a hidden staff keeps its height, and
  `<fTrem>`, `<trill>` and `<mordent>` are not played, so none of them is used. Verovio plays no
  koron, sori or vibrato; the hidden notes carry `@accid.ges` all the same.

## 7. Open issues for the authors

1. **Naming.** The paper uses St/CS and `st.*`/`cs.*`; the OSF files use Pl/CP and
   `pl.*`/`cp.*`. This encoding follows the paper.
2. **Arity.** The paper's Riz(l), Dorrab(v, f), Trill(t, k, c) and Repeat(n, p, δ) differ from
   the dataset's Riz(·,·), Dorrab(·,·,·), Trill(·,·,·,·) and Repeat(·,·). The dataset should be
   regenerated before release.
3. **Koron+Flat** has no MEI value. Propose adding a combined value to `data.ACCIDENTAL.persian`,
   a small core PR. Until then it is the facet `tr.a.koron-flat` / `aux.a.koron-flat`.
4. **Stroke values.** Perry's `dnstroke`/`upstroke` are worth supporting for tar and oud. But
   rāst/chap are reversed on setar, and on santur they plausibly mean the right and left hand.
   So `@class="#st.rast"` stays the meaning, and `@artic` would only add the physical direction
   where the instrument fixes it.
5. **Glyph gaps** (fonts): riz short/long, inverted dorrāb, and school ligatures (Hedayat
   tekiyeh + tak riz, Vaziri chārak-teri) need code points before they can be drawn.
6. **Stacking order** (`stack_order`) is a default. It should be checked against full pages of
   each school.
7. **Gusheh records** are empty in `radif_model.json`. Until they are filled, an encoding
   declares the gushehs it needs itself (section 1a). Once filled, `build_taxonomy.py` should
   generate them as shared categories.
8. **Lyric scripts.** `lyric_script` is empty for every edition. From the two pages: Vaziri 1922 is
   Latin-script Persian; Massoudieh 1985 is Latin-script Persian under the notes and Persian for the
   poem printed apart.
9. **Unaligned lyric lines** have no MEI element; `<dir type="lyric-line">` is a workaround worth
   raising with the MEI community.
10. **Edition fields.** No edition has `pages` or `lyric_script` filled yet. Ebrahimi and
   Samadpour 1998 lists its engraver as "Digital"; the generator leaves the engraver out
   (notation_style already says computerized).

## Files and commands

```
grammar.json                 the grammar as data (types, heads, facets, rules, dataset aliases)
radif-taxonomy.xml           generated <classDecls>; include it in every encoding
schema/mei-all-5.1.rng       MEI 5.1 schema used for validation
tools/build_taxonomy.py      grammar.json -> radif-taxonomy.xml
tools/radif_check.py         grammar check + record N per note:  python tools/radif_check.py file.mei
tools/edition_header.py      edition model -> MEI header + symbolTable, and the school files it derives from
tools/build_examples.py      insert taxonomy, validate, check, render every example in every profile
render/prepare.py            meaning-layer MEI + profile -> Verovio-ready MEI
render/profiles/*.json       consensus, hedayat, vaziri, during, talai
gestures.json                how each grammar value is played (Figure 5 by default); read by radiftext/perform.js
examples/src/                hand-written sources; examples/*.mei are the built files
                             (<!--WORK|MANIFESTATION|CONVENTIONS:edition--> are filled from the dataset)
examples/pages/              the scanned pages and the crops of unresolved marks
```

Requirements: `pip install lxml verovio` (and the font kit's requirements to rebuild fonts).
