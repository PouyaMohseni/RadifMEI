# Radif Hedayat

This font has the signs of Mehdi Qoli Hedayat's 1920 setar manuscript, the first radif transcription.
They were written with a pen in one hand, and they are cleaned here into smooth vector strokes.
The strokes keep the pen's modulation (hairline entries, swelling downstrokes) and have round ends.

**Method.**
`src/glyphs.py` traces each stroke's centreline in the pixel grid of its 1920 scan (`osf_upload/glyphs/hedayat-1920_ds_*.jpg`).
I read the coordinates off the scans with `src/runs.py` and `src/ascii_scan.py`.
The pen engine in `src/pen.py` (copied from RadifManuscript) then builds the outline.

`dist/compare.png` checks each glyph against its scan.
It shows the scan, the glyph mapped back into the scan's pixel grid, and an overlay of the two.

To regenerate:

```sh
$PY src/glyphs.py
cd ../../kit && $PY build_font.py ../schools/RadifHedayat && $PY render_test.py ../schools/RadifHedayat
cd ../schools/RadifHedayat && $PY src/compare.py
```

**Size and weight.**
The two accidental scans show staff lines, so those glyphs keep Hedayat's real size and placement:

- koron: 16.3 px per staff space
- sori: 15.8 px per staff space

The sign scans show no staff, so I scaled them by judgement, within the kit's school limits (0.6–1.6×).
The pen weight is harmonised at about 30–46 units, against Leipzig's stems of 20–34 units.
Mālesh's stroke is 50–54 units, so it reads as the heavier member of the pair.

## Drawn glyphs (all school convention, Hedayat 1920)

| Glyph | Source | Kept | Regularised |
|---|---|---|---|
| accidentalKoron | `kr.jpg` | Flat-like form, not the pennant: a stem with a narrow slanted leaf for a bowl, pointed at the upper right. A hairline goes up the bowl and a swelling stroke comes back down. The stem leans slightly, has a hairline top, and ends in a short tail to the lower left. The bowl fills the staff space of the note, with its tip just above the line. | The tail is cut off by the crop, so I ended it short. Drawn at 0.75 of the scan (KR_SIZE): at real size (3.40 sp) it stood taller than the flat, so it is now about 2.5 sp, the height of a flat. |
| accidentalSori | `sr.jpg` | Hedayat's own form, a sharp written with two steep parallel cross strokes rising to the right (about 52°). It has no pennant. The left stem leans and starts lower than the right one. The upper cross stroke starts at the left stem. The lower one runs past the left stem to the lower left. | The figure is centred on the pitch line; the scan places it in the space above the staff. The lower stroke's end is cut off by the crop. Size: 1.94 × 3.51 sp. |
| radifMezrabChap | `up.jpg` | A single slanted dash (about 27°), not a V, heavier and blobbed at its upper right end. | Even pressure along the dash. Size: 0.98 × 0.61 sp. |
| radifRiz | `rz.jpg` | A small wavy stroke: it enters from the top into a trough, makes two low humps, and turns down at the end. | Enlarged about 1.2× (wave height ×1.17 more) to meet the kit's minimum height of 0.54 sp. It is now 1.61 × 0.56 sp. |
| radifEshareBeBalaOPayin | `esh-bpa.jpg` (1920a) | The lying S. A short hairline rises into a small arch on the left. Its left leg sweeps into a long rising diagonal, which turns over into a right hook that curls back to the left. | Size: 2.29 × 1.02 sp. |
| radifNaleh | `na.jpg` | The long hook: a short heavy downstroke to a sharp vertex at the lower left, then a long arc that crests and droops at its end. | Lighter than the scan (38–44 units) so that it reads as the light member of the pair. Size: 2.23 × 1.09 sp. |
| radifMalesh | `ma.jpg` | The angular hook ∠. A steep stroke rises from a fine point to a sharp, slightly blunt corner, then a heavy, nearly level base runs to a round end. | Size: 1.02 × 0.78 sp, which is compact like the scan. |

## Ghosts (not attested in Hedayat; hollow outlines from RadifEngraved)

- radifMezrabRast: Hedayat leaves rāst unmarked.
- radifDorrab
- radifTekiyeh
- radifEshareBePayin (type 2)
- radifEshareBePayinOBala (type 4)

## Later editions (not drawn)

- **Hedayat 2012/2013** replace the 1920 koron with the standard pennant koron.
  2013 also replaces the sori with the standard sharp-plus-pennant sori.
- **Chap** stays a slanted dash in both.
- **Riz** becomes a long, regular wave with 4–5 humps (zig-zag in 2013).
- **Eshāreh type 3** stays a lying S, but it is more symmetrical, with curled ends.
- **Nāleh** becomes a ">" arrowhead in 2012.
- **Mālesh** stays ∠ in 2013 (with a thinner diagonal) and becomes a horizontal swash arrow in 2012.
- **Hedayat 1920b** has a second type-3 sign (`esh-bpb.jpg`).
  It is a ∠ with a thin diagonal, an ink blob at its top, and a heavy base, close to mālesh.
  It is not drawn, because one code point takes the 1920a S.

## Uncertain

- **Sign sizes.** The sign scans are crops at different zooms with no staff lines.
  Nāleh and mālesh appear to share a zoom, which would make nāleh about 2.8× wider; I kept 2.2×.
- **Accidental size.** The accidentals are faithful to the manuscript's size, about 3.4–3.5 sp tall.
  They look large next to Leipzig noteheads.
- **Sori pitch line.** It is set at the figure's centre, inferred from a single example.
- **Koron tail.** It may belong to the pen's exit rather than to the sign.
