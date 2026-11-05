# Radif Talai

This font has the signs of Dariush Talai's 1995 transcription. Fereydouni 2004 is of the same school.
They are printed with an even, thin pen (34 units), so each glyph is drawn from a few stroked lines and dots.
Koron is kept simple: it is the plain RadifEngraved pennant, copied, because Talai prints the ordinary koron.

**Method.**
`src/make_glyphs.py` writes each shape in the pixel coordinates of its 1995 scan (`osf_upload/glyphs/talai-1995_ds_*.jpg`).
I read the coordinates off a thresholded dump of the scan.
A per-glyph scale turns them into font units (250 = 1 staff space).

To regenerate:

```sh
$PY src/make_glyphs.py
cd ../../kit && $PY build_font.py ../schools/RadifTalai
```

## Drawn glyphs (Talai 1995)

| Glyph | Source | Form |
|---|---|---|
| radifMezrabRast | `dw.jpg` | Λ |
| radifMezrabChap | `up.jpg` | V |
| radifRiz | `rz.jpg` | Four dots. 1.39 × 0.21 sp: lower than the kit's target, as dots are. |
| radifDorrab | `db.jpg` | Two dots. 0.64 × 0.21 sp, also below the target. |
| radifTekiyeh | `tk.jpg` | A double chevron pointing right (») |
| radifEshareBePayin | `esh-p.jpg` | A double chevron pointing left («) |
| radifEshareBeBalaOPayin | `esh-bp.jpg` | An arch (∩) |
| radifEshareBePayinOBala | `esh-pb.jpg` | A U |
| radifTekiyehChap | `tk-up.jpg` | Combined sign (U+F5B3): tekiyeh with chap, written as the double chevron followed by a low dot. |
| radifEshareBePayinDorrab | `ehs-p-db.jpg` | Combined sign (U+F5B4): eshāreh be pāyin to the third note of a dorrāb, written as a dot followed by one wide chevron. |

The two combined signs are Talai 1995's own.
They are drawn as one glyph only for a file that declares those conventions (`tk-up`, `ehs-p-db`).
Fereydouni 2004 is of the same school but does not list them, so its parts are stacked.
Every other font builds these two code points from its own parts.

**Not drawn.**
- Shalal (`shl.jpg`, three dots) is not in the grammar yet.
- The repeat (`tkr.jpg`) is a box around the phrase with the count above it. That is drawn by the display profile, not by a glyph.
- Every other sign Talai does not write is a hollow ghost of RadifEngraved.
