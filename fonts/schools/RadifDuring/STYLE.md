# Radif During

This font has the signs of Jean During's 1995 transcription, which the 2006 edition repeats.
They are printed with an even pen, so each glyph is drawn from a few stroked lines, dots and a ring.
Koron and sori are kept simple: they are the plain RadifEngraved forms, copied.
Bala-payin and payin-bala are the ordinary mordents, so the font does not draw them.
The During display profile points them at SMuFL's own glyphs:
- `esh-bp`, with the vertical stroke, uses ornamentMordent (U+E56D);
- `esh-pb` uses ornamentShortTrill (U+E56C).

**Method.**
`src/make_glyphs.py` writes each shape in the pixel coordinates of its 1995 scan (`osf_upload/glyphs/during-1995_ds_*.jpg`).
I read the coordinates off a thresholded dump of the scan.
A per-glyph scale turns them into font units (250 = 1 staff space).
The scans show no staff lines, so the scales are chosen to bring each glyph into the kit's size range.

To regenerate:

```sh
$PY src/make_glyphs.py
cd ../../kit && $PY build_font.py ../schools/RadifDuring
```

## Drawn glyphs (During 1995)

| Glyph | Source | Form |
|---|---|---|
| radifMezrabRast | `dw.jpg` | An inverted V (Λ). |
| radifMezrabChap | `up.jpg` | A bold V, thickening into the point. |
| radifRiz | `rz.jpg` | Four dots in a row, rising slightly to the right. 1.53 × 0.30 sp: lower than the kit's target, as dots are. |
| radifDorrab | `db.jpg` | Two dots, the right one a little higher. 0.58 × 0.28 sp, also below the target. |
| radifTekiyeh | `tk.jpg` | A small bold ring. |

**Not drawn.**
- Trill with riz (`tr-rz.jpg`) is the tr sign with the riz dots under it. The editor already stacks a trill's riz that way, so it needs no glyph of its own.
- Tremolo legato (`rz-le.jpg`): the crop is too broken to trace, so long riz is a ghost.
- Every other sign During does not write is a hollow ghost of RadifEngraved.
