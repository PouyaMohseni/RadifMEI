# Radif Calligraphic (`RadifCalligraphic`) — design notes

Every glyph is written by one simulated reed pen. `src/qalam.py` sweeps a broad nib along each
stroke's centre path, unions the sweeps with skia-pathops, and fits clean cubic outlines.
`src/glyphs.py` defines the strokes and writes `glyphs/*.svg`. Run `src/preview.py` to get a
small-size check sheet. 1 staff space (sp) = 250 units.

## Principles

* **Nib:** edge 64 units long (0.256 sp), 14 units thick, held at a **fixed 70° from horizontal**
  (rising to the right, "/"). It is never rotated. Stroke width follows direction only:
  horizontal ≈ 65, vertical ≈ 35 (Leipzig stem weight), "\\" at 45° ≈ 64, "/" at 45° ≈ 40,
  and parallel to the nib = 14. **Contrast ≈ 1:4.7.**
* **Pressure:** lifting one corner of the nib shortens the part that touches the paper. This
  makes the pointed, convex ("blade") entries and exits, and the swelling. The pen never gets
  wider than the nib.
* **Nuqta:** a rhombus one nib-width across (`qalam.nuqta`). **No glyph uses it in v0.1** (see riz).
* **Pairs:** with a fixed nib, turning a stroke 180° keeps it consistent with the pen. A true
  mirror would need a nib at −70°. I chose **pen consistency**. ∨ is ∧ turned 180°, and ∪ is ∩
  turned 180°. The skeleton is still the exact vertical mirror, and the weight and proportions
  are identical (ink area within 0.3%). Only the thick leg changes sides: ∧ has a thin left leg
  and a thick right leg, ∨ a thick left leg and a thin right leg. Vaziri 1922's hand-drawn
  ∧/∨ pair shows this distribution, as do Payvar 2007's ∧ and Pirniakan 2001's ∨, so it is
  attested pen behaviour.
  I judged recognisability of the skeleton to matter more than a mirrored modulation.
* **Weight:** the signs match Leipzig marcato, trill and noteheads in the Verovio render.
  Accidental stems use the vertical stroke (35), the same as Leipzig's stems.
* **Light vs strong:** nāleh is written at about 0.56 pressure, with open eyes and a hairline
  divider. Its ink is 0.33 sp² against 0.45 sp² for mālesh, and its density is 0.31 against
  0.44. The two forms have nothing in common (a loop with a tail, against an angle on a heavy
  base).

## Glyphs

| glyph | corpus form followed (edition) | notes |
|---|---|---|
| accidentalKoron | stem + right pennant, 28/28 editions; filled flag as in Vaziri 1936, Saba 1951, Lotfi 1976 | Alef-like downstroke with a pointed foot. The pennant is a pen-made wedge: two strokes out to a pointed tip and back, filled, with slightly hollowed edges. Flag centred on y = 0. |
| accidentalSori | two offset stems + right-pointing triangle (During 1995/2006, Vohdani 1997, Vaziri 1922; Leipzig layout) | The converging bars are one stroke (in, to the tip, back) at 0.8 pressure, so the stems stay readable. The left ends are pointed. |
| radifMezrabRast | ∧ (12/12) | Hairline upstroke and a slightly bowed full-width downstroke, as in Payvar 2007. |
| radifMezrabChap | ∨ (15/18) | ∧ turned 180° (see Pairs). |
| radifRiz | T (12/20: Vaziri 1922/1936, Saba 1951, Maroufi 1963 …) | Heavy horizontal bar with slanted nib-cut ends, and a tapering stem. I kept the T because a row of four nuqta is only ≈0.36 sp tall, far below the 0.9 sp minimum. |
| radifDorrab | stem + two stacked ∧ (Ghafouri 2004, Mehrani 2001, Ebrahimi & Samadpour 1998, Fereydouni 2004, Barkhordar 2018) | I did not use During's dot system, because it would only be allowed if riz used dots too. This is the darkest plectrum sign, an arrow-like shape ↟, and it stays distinct from ∧ and T at 6 px/sp. |
| radifTekiyeh | bold ring (During, Saba 1951, Maroufi 1963, Payvar 2007 …) | A closed loop whose centre line lies along the pen's thick direction, so most of the wall is full width. The counter is a slanted lens. Density 0.55, far heavier than a harmonic circle (thin, uniform). 0.85 sp. |
| radifEshareBePayin | « (Talai 1995, Fereydouni 2004) | Each chevron is one stroke: a pointed entry, a medium upper arm, a heavy lower arm, and a nib-cut end. |
| radifEshareBeBalaOPayin | ∩ (Talai 1995, Fereydouni 2004) | Thin at the left shoulder (parallel to the nib), full width over the top right. It has no zigzag and no vertical stroke, so it cannot be read as a mordent. |
| radifEshareBePayinOBala | ∪ (Talai 1995, Ebrahimi & Samadpour 1998, Mehrani 2001, Fereydouni 2004, Nariman 2008) | ∩ turned 180°. |
| radifNaleh | the letter ه as a two-eyed head with a tail to the lower left (Vaziri 1936, Nariman 2008; the long tail as in Vaziri 1933) | Light pressure. A hairline divider makes the two eyes, and the exit stroke runs out as a long pointed swash. I did not use Vaziri 1922's plain loop, which would clash with the tekiyeh ring. |
| radifMalesh | angular hook ∠ (Hedayat 1920, Hedayat 2013) | One stroke: a pointed entry at the top right, a diagonal down to a sharp corner, then a heavy base stroke ending in a nib cut. |

## Open points / uncertainties

* **Mālesh:** I chose Hedayat's ∠ over the Vohdani 1997 / Pirniakan 2001 blob. Reading the blob
  as the letter mīm (م) is plausible but **uncertain**. Writing it with the qalam would also give
  a second small looped letter next to the ه of nāleh. The two would risk being confused at
  small size, and the pair could be read as text. The ∠ opens to the right, unlike Persian
  letter bodies, so it does not read as a letter.
* **Nāleh is a letter form by design** (as in the corpus). It sits above the staff, has a
  hairline divider and a long swash, and has no baseline joins, so it should read as a sign.
  Even so, a reader may still see "ه". That is the intended etymology, but it is a judgement call.
* « is also the Persian quotation mark. That is inherent to the attested form.
* ∨ and ∪ are 180° rotations rather than literal mirrors (see Pairs). If strict mirroring
  matters more, use `transformed(rast(), (1,0,0,-1,0,0))` in `src/glyphs.py`. That gives a
  nib at −70° for those two glyphs.
* The dorrāb is denser (0.45) than ∧ and T (≈0.28). It is the doubled stroke, so this seems
  right, but it is the heaviest sign above the staff.
