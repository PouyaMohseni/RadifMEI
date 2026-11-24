# Radif font kit

Build tools and shared specification for the Radif SMuFL font styles (MEC demo).

Every style draws the **same 12 glyphs** (`spec.json`) at the **same code points**, so one MEI
file can be rendered in any style by switching Verovio's `font` option.

| Glyph | Code point | Vocabulary id | Meaning |
|---|---|---|---|
| accidentalKoron | U+E460 (existing SMuFL) | acc.koron | koron |
| accidentalSori | U+E461 (existing SMuFL) | acc.sori | sori |
| radifMezrabRast | U+F5A0 | pl.rast | mezrāb-e rāst |
| radifMezrabChap | U+F5A1 | pl.chap | mezrāb-e chap |
| radifRiz | U+F5A2 | cp.riz | riz |
| radifDorrab | U+F5A3 | cp.dorrab | dorrāb |
| radifTekiyeh | U+F5A4 | aux.type1 | tekiyeh |
| radifEshareBePayin | U+F5A5 | aux.type2 | eshāreh be pāyin |
| radifEshareBeBalaOPayin | U+F5A6 | aux.type3 | eshāreh be bālā o pāyin |
| radifEshareBePayinOBala | U+F5A7 | aux.type4 | eshāreh be pāyin o bālā |
| radifNaleh | U+F5A8 | vib.light | nāleh |
| radifMalesh | U+F5A9 | vib.strong | mālesh |

U+F5A0–U+F5A9 are in SMuFL's font-specific private-use area. They are temporary until a
SMuFL range is proposed and allocated.

## Drawing conventions

* One SVG per glyph: `styles/<Id>/glyphs/<glyphName>.svg`.
* 1 SVG unit = 1 font unit. **1 staff space = 250 units**. Use normal SVG orientation (y grows downward).
* **Accidentals** (koron, sori): the point (0,0) is the pitch line. Anything above the line has
  negative y. The build keeps your vertical placement and only moves the left edge to x=0.
* **Signs** (all others): position doesn't matter. The build places each sign on the baseline
  with its left edge at x=0.
* Filled shapes and stroked shapes both work: `path`, `circle`, `ellipse`, `rect`, `line`,
  `polyline`, `polygon`, `g` with `transform`. The build honours `stroke-width`, `stroke-linecap` and `stroke-linejoin`,
  turns strokes into outlines, and merges everything into one outline. `fill-rule="evenodd"`
  is supported. Text and images are ignored.
* Target sizes (in staff spaces) are in `spec.json`. The build warns when a glyph falls outside them.

## Build and test

```sh
PY=python3   # needs: fonttools brotli skia-pathops verovio (see requirements.txt)
$PY build_font.py  ../styles/<Id>        # -> dist/<Id>.otf .woff2 .zip _metadata.json specimen.png
$PY render_test.py ../styles/<Id>        # -> dist/verovio_test.png (Verovio + headless Chrome)
```

`style.json` in the style folder looks like this:

```json
{"family": "Radif Engraved", "id": "RadifEngraved", "version": "0.1",
 "designer": "...", "description": "one sentence"}
```

## Using a style in Verovio

```js
tk.setOptions({ fontAddCustom: [base64OfZip], font: "RadifEngraved" });
```

Glyphs the Radif font lacks (noteheads, clefs and so on) fall back to Leipzig. MEI patterns
that render with Verovio 6.2 today (see `test_score.mei`):

```xml
<note accid="koron"/>                                                   <!-- koron/sori: native MEI -->
<artic class="#pl.rast" glyph.auth="smufl" glyph.num="U+F5A0"/>         <!-- strokes, riz, dorrāb -->
<mordent class="#aux.type3" form="upper" glyph.auth="smufl" glyph.num="U+F5A6" startid="#n1"/>
<ornam class="#vib.light" startid="#n1"><symbol glyph.auth="smufl" glyph.num="U+F5A8"/></ornam>
<trill accidupper="koron" startid="#n1"/>
```

`reference/` holds one contact sheet per gesture with every corpus glyph (from the OSF dataset).
`example_style/` holds placeholder glyphs that show the conventions. It is not a design.

## School fonts (`fonts/schools/<Id>/`)

Four of the five transcription schools in the dataset (Vaziri, Hedayat, During, Talai) have a font;
Massoudieh has none and is drawn in the consensus style. Each font's glyphs are drawn the way its school wrote them. `schools/<School>.json` and
`schools/<School>.png` list, for each of the 12 signs:

1. **school convention:** the school's own glyph (its founding edition). Draw this one, faithfully.
2. **school editions:** no school glyph exists, but the school's later editions use one. Draw the form most of them use.
3. **not attested:** the school has no sign. Do not draw it. The build fills it with a hollow
   "ghost" of the consensus glyph (`styles/RadifEngraved`), so an encoding still renders while
   showing that the school never wrote it.

`style.json` for a school font:

```json
{"family": "Radif Hedayat", "id": "RadifHedayat", "version": "0.1", "school": "Hedayat",
 "ghost_from": "../../styles/RadifEngraved",
 "designer": "...", "description": "one sentence",
 "sources": {"radifMezrabChap": "Hedayat 1920 (school convention)", "...": "..."}}
```

In school mode the size check accepts 0.6x to 1.6x of the targets in `spec.json`, because school
forms differ (for example During's four-dot riz). Each glyph's status and source are written into
`dist/<Id>_metadata.json` under `radif.glyphs`.

## Signs beyond the shared set, combined signs and single books' forms

`make_book_glyphs.py` writes `spec.json` "optional" and the glyph drawings in every font:
grammar values that had no glyph (thumb, string 2, malesh down / one-sided, vibrato up, inverted dorrab,
the single-string dash), and the forms single books print instead of their school's (Saba 1951's ش
thumb, Fereydouni 2004's T riz, Hedayat 2013's ordinary koron …).
Signs outside the grammar are not drawn: the grammar is closed. Most are traced from the book's scan (`trace_scan.py`); signs that sit on staff lines are measured
and drawn by hand.

* Every printed shape has its own code point, so the consensus font (RadifEngraved) holds them all.
* A school font has only the shapes printed in its own lineage ("fonts"); an optional glyph is never
  filled with a ghost.
* A glyph with "books" is used only for those books, and only in their own school's profile.

Combined signs (chārak-teri = trill + flat + single string, Hedayat's tekiyeh with a riz and a right stroke, …) are marked
`"combined": true` with their lineage and the books that print them. They are not real signs: only
that school's profile has them, and only for a file that declares the book's convention; everywhere
else, consensus included, the real signs are drawn.
