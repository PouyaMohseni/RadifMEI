# Radif Manuscript

The radif signs as a scribe of the early sources would have written them with a dip pen and a steel nib.
The sources are Hedayat's setar manuscript (1920), Vaziri's *Dastur-e Tār* (1922) and *Dastur-e Jadid* (1936), and Maroufi (1963).

## Design principles

- **Pen model.** Each glyph is generated from pen strokes by `src/glyphs.py` (pen engine: `src/pen.py`).
  A stroke is a centreline plus a width profile along its length (monotone-cubic interpolation).
  The outline is fitted back to a few clean cubics with a tolerance of 0.7 units.
  There is no noise and no roughened edge. Each glyph has between 26 and about 155 points.
- **Pressure.** The model is a pointed nib, so downstrokes swell and upstrokes stay hairlines.
  The pairs follow one rule: the thin stroke goes up, and the swelling stroke comes down on the right (∧, ∩, the dorrāb chevrons).
  Their mirrors (∨, ∪) keep the heavy stroke on the right.
- **Weights** (font units, 250 = 1 staff space):

  | Stroke | Units |
  |---|---|
  | Hairline | 28 |
  | Ordinary stroke | 42 |
  | Accidental stems | 36–51 (blob included) |
  | Full swell | 60 |
  | Mālesh | 70 |
  | Tekiyeh ring wall | 44–84 |

  Contrast is about 1 : 2.1.
  For comparison, Leipzig's koron stem is 34, its sori stems 40, and its harmonic ring 28.
  The style is about 20–30 % heavier than Leipzig, and its swells match the thick strokes of Leipzig's trill.
- **Terminals.** Free ends are round, with a small ink blob: 5 units of extra width eased in over about 90 units.
  Where two strokes meet, both have the same width at the joint, so joins are soft rounds.
  The only deliberate sharp corner is mālesh's angle, made with a miter patch pulled back 22 %.
- **Hand.** Straight strokes bow slightly (0.4–4 % of their length).
  Stems lean a little, apexes sit off-centre, and the sori's right stem is set higher.
- **Pairs are exact.** radifMezrabChap is the same strokes as radifMezrabRast mirrored about a horizontal axis.
  radifEshareBePayinOBala is radifEshareBeBalaOPayin mirrored the same way.
  The built outlines agree to within 0.7–0.8 % of the area; the residue is integer rounding.
- **Small sizes.** I checked the glyphs at 6, 7 and 8 px per staff space against Leipzig's harmonic, mordents, turn and bowings.
  - The tekiyeh is a solid ring with a 0.39 sp counter, so it reads clearly heavier than the thin harmonic circle.
  - ∩ and ∪ cannot be taken for a mordent zigzag.
  - The dorrāb (a double-headed arrow), rāst (∧) and riz (T) stay distinct.

Regenerate and build:

```sh
$PY src/glyphs.py
cd ../../kit && $PY build_font.py ../styles/RadifManuscript
```

Proof sheets (large outlines with nodes, and small sizes): `$PY src/preview.py <outdir>`.

## Glyphs

| Glyph | Corpus form followed (edition) | Notes |
|---|---|---|
| accidentalKoron | Hollow triangular pennant on a stem: Vaziri 1922, Maroufi 1963 (also Vaziri 1933) | The pennant has slightly bowed edges and its lower edge is heavier (pressure). The stem tapers as the pen lifts. The stem runs from 0.6 sp above the pitch line to 1.6 sp below, as in Leipzig and the manuscripts. Hedayat 1920's looped form was not used because it reads as a flat. |
| accidentalSori | Two stems crossed by an open ">" chevron whose tip points right of the stems: Vaziri 1922, Maroufi 1963 | The chevron starts left of the left stem, as in Vaziri 1922. The pennant keeps a real counter to the right of the right stem, which matches the koron's hollow flag. |
| radifMezrabRast | ∧: Vaziri 1922, Maroufi 1963 | Hairline left leg rising to a soft apex, and a swelling right leg with an ink blob at its foot. |
| radifMezrabChap | ∨, the majority form: Vaziri 1922, Maroufi 1963 | An exact vertical mirror of rāst. Hedayat 1920's single slanted dash was not used. |
| radifRiz | T: Vaziri 1922/1936, Maroufi 1963 | A lighter crossbar with blobbed ends, rising slightly to the right, over a swelling stem. Hedayat's wavy line was avoided because it would compete with nāleh and the trill. |
| radifDorrab | Stem with two stacked ∧ (majority form): Ebrahimi & Samadpour 1998, Mehrani 2001, Ghafouri 2004, Fereydouni 2004, Barkhordar 2018 | The chevrons are drawn exactly like rāst (thin left leg, swelling right leg), so the sign reads as rāst-rāst bound on one stem. They are flatter than rāst, which keeps the sign distinct at small size. |
| radifTekiyeh | Bold ring: Maroufi 1963 (also Saba 1951) | One closed pen loop, heaviest at the lower left (the circle's downstroke). The outer diameter is 0.91 sp. |
| radifEshareBePayin | «: Talai 1995, Fereydouni 2004 | Each chevron has a light upper arm and a heavier lower arm. The second chevron sits slightly lower, as a hand would place it. |
| radifEshareBeBalaOPayin | Arch ∩: Talai 1995, Fereydouni 2004 | One stroke: hairline rising leg, then a swelling falling leg. It is wider than it is tall (1.18 × 1.00 sp) so it never reads as ∧. |
| radifEshareBePayinOBala | Cup ∪: Talai 1995, Fereydouni 2004, Ebrahimi & Samadpour 1998, Mehrani 2001, Nariman 2008 | An exact vertical mirror of the arch. |
| radifNaleh | **Hedayat 1920 hook**: a short entry downstroke to a soft vertex, then a long rising swash that droops at the end | The light member of the pair: hairline swash, wide and open (1.82 × 0.81 sp). Its ink density is 0.24, against 0.38 for mālesh. |
| radifMalesh | **Hedayat 1920 angular hook ∠** (also Hedayat 2013) | The heavy member of the pair: a 70-unit stroke with a sharp corner, compact (1.29 × 1.01 sp). It shares nāleh's opening gesture but is angular, flat-based and twice as heavy, so the two cannot be confused. |

## Open points and doubts

- **aux.type3/4.** I chose ∩/∪ over Hedayat 1920's lying S-curve, although this style otherwise favours the early sources.
  The S-curve is close to a Western turn (ornamentTurn) at small size.
  Hedayat also has no type-4 sign, so the mirrored partner would be unattested.
  A purist manuscript style could revisit this.
- **Dorrāb and «.** Neither is notated in Hedayat, Vaziri or Maroufi.
  Both follow later printed editions, drawn here in the same hand.
- **Chap modulation.** A strict mirror puts chap's heavy leg on the right.
  Vaziri 1922's handwritten ∨ is heavier on the left, as a left-to-right pen would make it.
  I kept the exact mirror so the pair logic is unarguable. In pen terms, it is the ∨ written from the right.
- **Weight.** The style is deliberately heavier than Leipzig. Next to Bravura, the accidentals may look slightly dark.
- At very large sizes, the joints where two strokes cross show small concave corners, as ink would.
  They are not artefacts: there are no slivers, stray holes or self-intersections.
  I checked contours and areas for every glyph.
