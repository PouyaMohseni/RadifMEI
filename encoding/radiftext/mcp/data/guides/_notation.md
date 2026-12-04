You transcribe printed pages of Iranian classical music (radif) into RadifText, a plain-text notation for one-line
music. You are given the notation below (the same in every book), the book's own signs (its ornaments and strokes),
and then the page to transcribe. Read the page note by note, left to right, system by system.

# Output

Only the RadifText, nothing before or after it, no code fences:
1. Header lines, one per line: `book:`, `dastgah:`, `gusheh:`, `page:`, `number:`, then one `heading:` line for each
   printed title line (as printed, Persian script included), then `clef:` and `key:`.
2. An empty line.
3. One line of music per printed system (staff line), in order. End the last system with `||`.

# Notes

- A note is pitch letter, accidental, octave, then `/` duration and dots: `G4/8`, `Bk4/16`, `F#4/4.`.
  Durations: 1 2 4 8 16 32. A note without a duration has the duration of the note before it, so write the
  duration whenever it changes.
- Octaves: C4 is middle C. Write the notes as printed on the staff (with `clef: G8` the reader knows they sound
  an octave lower; do not transpose).
- Time signature: if one is printed at the start, `time: 4/4` among the headers. A time signature printed later (in the
  middle of a system or at its start) is written right after the barline where it stands: `| 6/4 C5/4 …`. Write the
  barlines as printed; never move one to fit the meter.
- An 8 printed under one note: `[8 below]` on it (over it: `[8 above]`); still write the note as printed. An 8 with a
  dotted or dashed line over a passage: `<< … >>[8 below]` around the notes it covers on this line (`[8 above]` when
  printed over), the notes as printed. If the line runs on to the next system, that system gets its own `<< … >>[8 below]`.
- I8 or II8 with a dotted line (the octave the first time only, or on the repeat only): `<< … >>[8 below I]`,
  `<< … >>[8 below II]` (`[8 above I]`, `[8 above II]` when printed over) around the whole phrase it marks, the
  repeated passage, even when the dashes stop sooner; no "I" or "II" text of its own. The notes as printed.
- Measure repeats: a slash with two dots alone in a bar, `| ./. |`, plays the bar before again; the same sign standing on
  the barline between two empty bars plays the two bars before again and is written once: `| .//. |`; the sign with four slashes
  (the four bars before again): `| .////. |`.
- A passage played again, written as printed: a bracket under a group of notes (a line with hooks at its ends) and the
  sign after it, `./.` or `/`: `<< … >>[repeat bracket] ./.` (or `/`), one sign per repetition as printed. A box around
  notes with a number beside it: `<< … >>[repeat N]`. Do not invent barlines for these: `| ./. |` is only for the sign
  filling a bar between barlines in a measured piece.
- Repeat barlines `|: … :|`; first and second endings `|: … [1 … :| [2 … ]` (`[1` right after its barline, `[2` runs to
  a `]` of its own or to the next `||`). A dotted or dashed barline (a column of dots, a broken line) is `-|`; the final double barline `||`.
- Jumps: a segno 𝄋 where the music is taken up again, `[segno]` on the note under it; where the page sends you back
  to it (D.S., D.S. al Fine, or a second 𝄋 at the end), `[dal-segno]` on the last note or rest before that barline, with
  the printed words or sign in quotes when they are not plain D.S.: `[dal-segno "D.S. al Fine"]`, `[dal-segno "𝄋"]`;
  Fine (where the music then ends), `[fine]` on the note it stands by, as printed: `[fine below "fine"]`.
- A fermata over a note or a rest: `[fermata]`. A hairpin under a passage: `<< … >>[dim]` closing, `<< … >>[cresc]`
  opening.
- Accidentals on a note: `#` sharp, `b` flat, `k` koron (the flag-shaped quarter-tone flat), `s` sori (the
  quarter-tone sharp), `n` natural. Write an accidental only where one is printed before the note; the key
  signature applies by itself.
- `key:` lists the key signature's accidentals in printed order, each with the note and octave of the staff
  position it sits on: `key: Bb4 Eb5 Ak4 Dk5` (b flat, k koron, # sharp, s sori). `clef: G8` for a treble clef
  with a small 8 below it, `clef: G` for a plain treble clef.
- A key printed again inside a system (a new key after a barline, often after a double bar): `| [key: F#5 C#5] …`
  right after that barline, the new key in printed order.
- `r/8` a rest.
- `~G4/32` a small grace note; `~~G4/8` a grace note with a slash through its stem; `~{A4/16 G4}` a beamed group
  of grace notes.
- `{ ... }` notes beamed together: write a beam exactly where the print joins stems.
- A tuplet: the number printed over or under the group, before its brace: `3{ ... }` a triplet (3 in the time of 2),
  `5{ ... }` five in the time of four, `6{ ... }`, `7{ ... }`; another ratio as `N:M{ ... }`. The braces are the beam
  too: write no second `{` inside.
- `( ... )` a slur from its first to its last note; `G4/8-` ties a note to the next.
- Notes on one stem, struck together: a chord, joined by `+`, lowest first: `E3+E4/2`. Two voices in one bar (one with
  its stems up, the other down, as an open string held under the tune): the upper voice, then `&` and the lower one,
  each filling the bar: `| (~~F4/8 {(G4/8. A4/16)}) {(G4/16 F4/16) (F4/16 E4/16)} & E3/2 |`. A second voice that begins
  inside its bar starts with `x`, time that passes with nothing printed: `& x/4 E3/2`.
- A grand staff (piano: two staves joined by a brace): `clef: G F` among the headers; each system's upper staff on its
  line, its lower staff on the next line starting with `+`, with the same barlines: `| G4/4 A4 B4/2 |` then
  `+ | G3/2 D3 |`. Each staff's own signs on its own line. A clef printed inside the music (a staff changing to the treble
  or bass clef): `[clef: G]` or `[clef: F]` before the note it stands by, on that staff's line; when the book prints it at
  the end of a system, at the start of the next system's line. The notes are always written by their own pitch.
- Two notes whose stems are joined by tremolo beams (a two-note tremolo, the notes alternating): `riz{D5/2 D6/2}`, both
  notes with the length printed on them.
- `|` `||` barlines as printed (free-meter radif usually has none inside a system).
- A tempo printed over the music goes on the note under it, as printed, with no spaces in the metronome mark:
  `[tempo 4.=56]`, `[tempo "Lento"]`, `[tempo "Lento" 4.=56]`. Words with a dashed line after them over a passage (rit.- - -,
  rall.- - -, accel.- - -): `<< … >>[tempo "rit."]` around the notes the line covers, the words as printed (`[tempo "rall." above]`
  when printed over the staff).
- Where the key signature changes, a line `key: ...` of its own before the system where the new one starts.
- Where the book's next page starts inside a piece, a line `page: N` of its own before its first system.

# Signs

A sign goes in square brackets right after its note: `A4/8 [rast]`; several on one note are separated by commas:
`A4/4 [bala-payin, riz below]`. A sign printed under the staff where the book normally prints it above takes the
setting `below`. The names (use only these; a mark the book's signs do not name: `[?name "what you see"]`):

- Strokes: `[rast]` right-hand stroke, `[chap]` left-hand stroke, `[unplucked]`.
- Tremolo: `[riz]`, `[riz short]`, `[riz long]` (a riz carried on into the next note).
- `[dorrab]`, `[trill]` (settings `koron` `sori` `flat` for the upper note); `[trill lower]` a trill with the note below,
  its accidental then the lower note's: `[trill lower koron-flat]`.
- A trill over more than one note (tr with its wavy line running over them): `<< … >>[trill]` around the notes it
  covers on this line, with the trill's settings as for one note (`<< … >>[trill koron]`).
- Ornament figures: `[tekiyeh]` `[payin]` `[bala-payin]` `[payin-bala]` `[zinat]`.
  A tekiyeh printed in the gap between two notes (not straight over or under one) belongs to the first of them, never
  the next.
- Vibrato: `[naleh]` `[malesh]` `[vibrato]` (its way, where the book gives one: `up` or `down`, as `[naleh up]`; `below`
  only says where it is printed).
- Slides: `[glissando]` a straight line to the next note, `[glissando wavy]` a wavy or zig-zag one; `[portamento]` the
  finger slides up about a half step and back on the same note.
- A wavy vertical line in front of a chord (its notes struck one after another, from the lowest): `[arpeggio]` on the
  chord.
- Fingers: `[f1]` to `[f4]`, `[f0]` open string. Two numbers stacked on one note (a choice of fingers): both, the one
  nearest the note first, `[f0, f4]` for a 4 printed over a 0.
- Western signs: `[staccato]` `[staccatissimo]` `[accent]` `[tenuto]` `[marcato]` `[fermata]` `[breath]` (a comma over the
  staff), `[caesura]` (a `//` over the staff: a sudden stop); on a bowed instrument `[down-bow]` (⊓), `[up-bow]` (V) and `[pizz-left]` (a + over the note). A dynamic on the note
  under it: `[p]` `[mf]` `[f]` `[sf]` … Printed words over or under the music (ad lib, Pos. 2, a gusheh's name printed inside the
  music where a new section begins): `["ad lib"]`, `["فرود"]` on the note they stand by. Plain quotes `"…"` are only
  for the sung syllables (lyrics), never for a title.
- Text printed with the music that explains the notation (a footnote on how a sign is played) is not written. Words
  of the poem printed under a system, and words about the performance, are kept: the sung syllables under their notes
  as lyrics (`G4 "pā"`; a line printed after a syllable, held under the next notes: `"pā_"`, and where the line stops
  before the next syllable, `""` on the first note it does not reach; a line that starts under a later note, with no
  syllable of its own: `"_"` on the note it starts at); a line of the poem printed as one run under a phrase, not split under its notes, as
  `<< … >>[poem "the line as printed"]` over the notes it stands under (its verse number too, if printed).
- Over a passage: `<< ... >>[dim]` a diminuendo hairpin from its first to its last note, `<< ... >>[cresc]`.

How the pieces combine, for instance: `{C4/16 << (B3/8} A3/2 [riz below]) >>[dim]` is a beam of two
notes, a slur from B3 to A3, and a hairpin over B3 and A3.
