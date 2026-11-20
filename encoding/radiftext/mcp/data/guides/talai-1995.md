# Talai 1995: the book's signs (his preface, pp. 7–8 of the book, PDF pages 6–7)

Radif of Mirza Abdollah, notated for setar (the strokes are a setar's; on tar they change a little). Free meter.

Eshāreh signs (above the note):
- `»` eshāreh up: `[tekiyeh]`.
- `«` eshāreh down: `[payin]`.
- `∩` up and down: `[bala-payin]`.
- `U` down and up: `[payin-bala]`.
- `».` (» with a dot after it): an eshāreh played with a chap stroke: `[tekiyeh, chap]`.
- `.>` (a dot, then >): an eshāreh played on the third note of a dorrāb: `[tekiyeh dorrab]`.
- A small flat, koron or natural printed above an eshāreh is its accidental: `[tekiyeh flat]`, `[tekiyeh koron]`, `[payin natural]`.

Strokes:
- `V` over a note: `[chap]` (left stroke).
- Only chap is marked: a note without a stroke sign is rast. Never write `[rast]` for this book.
- Dots over or under a note (compound strokes): count them. Four `....` = riz, two `..` = dorrab (never riz);
  three `...` = shalāl, which RadifText has no name for yet: write `[?shalal "three dots under the note: shalal"]`.
  If the dots are printed above the note, leave out `below`.

Other marks:
- A box around notes followed by a number: the phrase sounds that many times: `<< ... >>[repeat N]`. A box inside a box
  is nested: `<< ... << ... >>[repeat 2] ... >>[repeat 2]`.
- A small number under a note: the finger, `[f1]` `[f2]` `[f3]`; a 3 with a small arc under it: `[f3 s1]`.
- Talai lines each system up under the first, so a system may start far to the right: that space is not a rest.

Key and accidentals:
- The key signature is printed on every system; read it on the first system: write every sign printed, each at its own line or space
  (e.g. `Bb4 Eb5 Ak4`; Shur often adds `Dk5`). Where the signature changes between systems, put
  `key: ...` on a line of its own before the system where the new one starts.
- A koron ▷ lowers a note about a quarter tone. An accidental printed before a note: write it on that note (`N12k`).
- Clef: look under the treble clef: with a small 8 under it write `clef: G8`, without it `clef: G` (pp. 1–16 have the 8, later pages mostly do not).

Pages:
- A page that starts with a printed title (Persian above, Latin below) starts a new piece: write `heading:` lines.
- A page without a title continues the piece from the page before.
- `page:` is the page number printed at the bottom of the page.


Octave marks: an 8 under a note is `[8 below]`; an 8 with a dotted line under a passage (some long passages run over several
lines) is `<< … >>[8 below]` on each line it covers. Write the notes as printed; the mark makes them sound an octave lower.

Reading notes (for readers working from an OMR draft):
- The koron ▷ looks like a small flag on a stem, before the note or in the key signature; OMR programs read it as a flat or
  not at all. Every A in Shur, Bayat-e Kord and Dashti is under a koron key sign (Ak4) unless a natural is printed.
- Two dots over a note = dorrab (OMR: "fermata" or "staccato"); four dots = riz; a V = chap (OMR: "accent").
- `»`, `«`, `∩`, `U` over a note are eshareh signs (OMR: "trill", "turn", "mordent").
