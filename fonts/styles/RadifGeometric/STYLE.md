# Radif Geometric (`RadifGeometric`) v0.1

Screen/UI style for the encoding environment: palette buttons, live preview at small zoom, landing page.
All glyphs are generated from grid coordinates by `src/geometric.py` (`python src/geometric.py` rewrites `glyphs/`).
`src/legibility.py` renders the built font next to confusable Leipzig glyphs at 6 and 8 px per staff space.

## Design principles

- **Grid.** G = 1/8 staff space = 31.25 units. Every end point, arc centre and radius is a whole number of G,
  except two radii that are half of a whole-G diameter (nāleh 1.5 G, tekiyeh ring 2.5 G).
- **Stroke.** One monoline stroke, W = 0.15 sp = **37.5 units**, round caps and round joins, everywhere.
  This matches Leipzig's koron stem (34), up-bow legs (≈35) and staff-line/stem weight in the Verovio test.
- **Heavy stroke.** H = 0.25 sp = **62.5 units**, used in exactly two places where weight carries meaning:
  the tekiyeh ring (it must not read as the thin harmonic or open-string circle, whose Leipzig wall is 28 units)
  and mālesh (the strong member of the vibrato pair).
- **Construction.** Only straight segments, circular arcs and circles. There are no filled shapes. Counters stay open:
  the koron counter is ≈0.37 sp, the tekiyeh hole 0.375 sp, and the gap between the « chevrons 0.29 sp.
- **Family logic.** The family has four groups, and each group has one module:
  1. **Plectrum and stroke-pattern signs: straight lines only.** One chevron: an apex and two legs, ±3 G wide and 8 G tall.
     Rāst is the chevron. Chap is the same outline flipped by `scale(1,-1)`. Riz is a T in the same 6 × 8 G box.
     Dorrāb is a 3:4 arrowhead on a 3 G stem whose foot *is* the rāst chevron, so "two rāst strokes bound on one stem".
  2. **Eshāreh (auxiliary-note) figures: one circle, radius 3 G.** ∩ (type 3) is its upper half plus 4 G legs.
     ∪ (type 4) is ∩ flipped by `scale(1,-1)`. « (type 2) is two chevrons inscribed in the left half of the same circle
     (45° arms, 3 G each way), set 5 G apart. Tekiyeh (type 1) is the circle closed and drawn heavy. Its centre-line
     radius is 2.5 G, so its outer edge (3.5 G) lines up with the outer edge of the arch (3.6 G) and the weight goes inward.
  3. **Vibrato: one wave.** A chain of four semicircles (crest, trough, crest, trough), so two periods, starting and
     ending on the centre line. Nāleh is the wave at radius 1.5 G with the light stroke. Mālesh is *the same wave scaled
     4/3* (radius 2 G) with the heavy stroke, so it is bigger, deeper and darker but the same figure.
  4. **Accidentals: stem plus open triangular pennant on the pitch line.** Koron has one stem and a pennant ±3 G with its tip at 8 G.
     Sori has two stems 4 G apart and the pennant enlarged to ±4 G with its tip at 11 G (base on the left stem, tip past the right).
     The enlargement keeps both sori counters open. The slopes are nearly equal (3/8 and 4/11).

## Glyphs

| Glyph | Size (sp) | Corpus form followed (editions) | Notes |
|---|---|---|---|
| accidentalKoron U+E460 | 1.15 × 2.40 | Stem + open pennant: the 28/28 form, outline pennant as in Ghafouri 2004, Salehi 2011, Pirniakan 2001, During 2006, Barkhordar 2018 | Pennant centred on y = 0. The stem rises 3 G (0.375 sp + cap) above the flag and descends 9 G (1.125 sp + cap) below it. |
| accidentalSori U+E461 | 1.52 × 1.90 | Two vertical stems + right-pointing pennant: During 1995/2006, Vohdani 1997, Salehi 2011, Massoudieh 1985, Vaziri 1922 | No slanted sharp-style cross-bars (the Maroufi 1963 / Vaziri 1933 / Leipzig variant). With the bars added, the small counters would close at 6 px. |
| radifMezrabRast U+F5A0 | 0.90 × 1.15 | ∧, 12/12 editions (Talai 1995, Ebrahimi & Samadpour 1998, Nariman 2008 shape) | The plectrum chevron module. |
| radifMezrabChap U+F5A1 | 0.90 × 1.15 | ∨, 15/18 editions | Literal vertical flip of rāst. The built outlines agree to ≤ 2 units (integer rounding). |
| radifRiz U+F5A2 | 0.90 × 1.15 | T, 12/20 editions (Vaziri 1922/1936, Saba 1951, Maroufi 1963, Fereydouni 2004, Nariman 2008…) | Same box as rāst, so the bar-vs-apex contrast does the work. |
| radifDorrab U+F5A3 | 0.90 × 1.52 | Stem + two stacked chevrons: Ghafouri 2004, Mehrani 2001, Fereydouni 2004, Ebrahimi & Samadpour 1998 | The upper chevron is the flatter arrowhead seen in all four editions, and the lower one is the rāst chevron. The 50 % taller silhouette with spread feet keeps it apart from ∧ and T at 6 px. |
| radifTekiyeh U+F5A4 | 0.88 × 0.88 | Bold ring: Saba 1951, Ghafouri 2004, During 2006, Payvar 2007, Salehi 2011… | Heavy stroke. The wall is 2.2× Leipzig's stringsHarmonic and the ring is slightly larger (0.88 vs 0.82 sp). |
| radifEshareBePayin U+F5A5 | 1.15 × 0.90 | « double left chevron: Talai 1995, Fereydouni 2004 (the only two editions) | The chevrons are the polygonal form of the aux circle's left half. |
| radifEshareBeBalaOPayin U+F5A6 | 0.90 × 1.02 | Arch ∩: Talai 1995, Fereydouni 2004 (the recommended option) | No vertical stroke and no zigzag, so it cannot be read as a Western mordent. |
| radifEshareBePayinOBala U+F5A7 | 0.90 × 1.02 | Cup ∪: Talai 1995, Fereydouni 2004, Ebrahimi & Samadpour 1998, Mehrani 2001, Nariman 2008 | Literal vertical flip of ∩. The built outlines agree to ≤ 0.5 unit. |
| radifNaleh U+F5A8 | 1.65 × 0.52 | Short wavy line: Lashgari 2003 (two-crest wave), Massoudieh 1985/1997 (wavy line for nāleh) | Light stroke. Hook-ended semicircles. I tried a version with horizontal tails, but it read as a row of ∪ cups and clashed with aux type 4, so I rejected it. |
| radifMalesh U+F5A9 | 2.25 × 0.75 | Massoudieh 1985/1997, which draw both vibratos as waves and mālesh as the deeper, more emphatic one | The nāleh wave scaled 4/3 with the heavy stroke. |

## Open points / uncertainties

- **Mālesh width** is 2.25 sp, which is 0.05 sp over the nominal 2.2 maximum. It is inside the build tolerance, so `problems` is `[]`.
  I chose not to make a thinner heavy stroke (50 units would fit 2.2 exactly), because then mālesh would be only a scaled copy of nāleh rather than a heavier one.
- **Mālesh basis.** Massoudieh's mālesh line dips into sharper, V-like troughs. I kept round crests for two reasons: so that the pair stays
  "one wave", and so that a bold zigzag is not mistaken for the Western short trill (pralltriller). Massoudieh also writes the wave as a line
  running along the notes. Here it is a fixed-length sign, which is an adaptation.
- **Koron stem.** spec.json says the stem goes "≈0.5 sp above, ≈1.5 sp below", but that conflicts with its 2.0–2.5 sp height range. I used
  0.375 / 1.125 sp (plus round caps), giving 2.40 sp in total. Leipzig itself uses 0.18 / 1.2 sp.
- **At 6 px per staff space** the koron counter and the sori tip counter partly fill in, so the pennant reads as a solid flag. The number of
  stems still separates koron from sori. Dorrāb's arrowhead also fills in to a solid arrow, as in the bold Ghafouri print.
- **Verovio** draws `<ornam><symbol>` and `<mordent>` glyphs somewhat smaller than `<artic>` glyphs. This affects every style the same way.
