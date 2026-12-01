# RadifText

A short text notation for one-line radif music. It converts to MEI 5.1 with the radif vocabulary,
the book's edition record and its glyph table, and draws it with the school's font.

- **Editor:** `radif-editor.html` (also published as a web page). Type on the left, see the score on
  the right, copy or download the MEI. The `?` button lists the syntax and every sign.
- **Command line:** `node radiftext.js page.rt > page.mei`
- **MusicXML:** `node musicxml.js page.rt > page.musicxml` (or from a `.mei`; in the editor, File → MusicXML).
  koron and sori are MusicXML's own `koron` / `sori` accidentals (alter -0.5 / +0.5); signs with a MusicXML equivalent
  become it, every other radif sign an `<other-technical>` with its name; a grand staff is one part on two staves.
- **MIDI:** in the editor, File → MIDI: the piece as the player plays it (ornaments and repeats written out),
  koron and sori as pitch bends.
- **music21:** `encoding/tools/radif_music21.py`: `load("page.rt")` gives a music21 Score (through the MusicXML);
  `python3 encoding/tools/radif_music21.py page.rt` prints its notes, accidentals and signs. For Humdrum, convert
  the MusicXML (humlib's `musicxml2hum`).
- **Build and test:** `python build.py` writes `radiftext-data.js` from the dataset, converts every
  `examples/*.rt`, validates against MEI 5.1, writes out repeats, runs `radif_check.py` (no errors
  allowed), and rebuilds the editor.

`examples/vaziri-1922-no259.rt` and `examples/massoudieh-1985-p151.rt` produce the same notes,
syllables and signs as the hand-written `examples/05-*` and `06-*` encodings.

A line of text is one system. Header lines (`book:`, `key:`, `time:`, `poem:`, `lyrics:` …) come
first; `%` starts a comment. Where the book changes the key, a `key:` line of its own between two systems gives
the new key from the next system on; `page: 13` on a line of its own marks where the book's next page starts.

    book: Vaziri 1922
    key: F#5 Bb4 Ek5
    time: 3/4
    lyrics: fa-Latn vaziri-1922

    r/4 D4 "Ey" ~G4/8 "de=" G4/4 "le" | G4 "bi" {(G4/8. "aq-" A4/16)} ~G4/8 "lo" {F4/8 "bi" G4} |
    {E4/8.[rast] D4/16} Bk4/4 [riz short] << C5/8 D5 >>[repeat 3 higher] ||

## Sign names

A sign is `[name setting setting …]`, after the note. Three rules make every name guessable:

1. **One name per grammar value**, never per combination: a combination is a setting
   (`[trill flat single-string]`, not `[charak-teri]`).
2. **The name is the value's Persian term in the dataset** (`osf_upload/vocabulary.csv`) in plain
   letters: no diacritics, ezafe and *be*/*o* dropped, words joined by `-`, and the family word left out
   where the type says it (mezrāb-e rāst → `rast`, eshāreh be pāyin → `payin`). Bedun-e mezrāb, the note played
   without a stroke, is written in English: `unplucked`.
   Where the Persian term is itself a Western word (teril, vibrāsiyon), the Western word is the name:
   `trill`, `vibrato`, `repeat`.
   Fingers and strings are written in English, as fingerings are: `[f2]`, `[f2 s3]`, `[thumb]`.
3. **Settings are the grammar's own parameter values in English** (`short`, `inverted`, `koron-flat`,
   `third`, `single-string`, `up`, `higher` …). A compound value used as a setting joins value and
   setting with `-` (`riz-short`, `dorrab-inverted`).

| Type | Names |
|---|---|
| St | `rast` `chap` `unplucked` |
| CS | `riz` (short, long) · `dorrab` (inverted, 2, 3, riz) |
| Tr | `trill` (koron, sori, flat, natural, koron-flat, sori-flat, third, fourth, single-string, riz…, dorrab…) |
| Aux | `tekiyeh` `payin` `bala-payin` `payin-bala` `zinat` (an accidental: koron, sori, flat, natural, koron-flat, sori-flat; trill, riz…, dorrab) |
| Vib | `naleh` `malesh` `vibrato` (up, down, both, one-sided) |
| Perf | `f0` `f1` `f2` `f3` `f4` `thumb`, with a string `s1`–`s6` (`[f2 s3]`); a string alone only on a trill (`[trill, s2]`, its number printed after the tr) |
| Rep | `repeat` after `<< … >>` (count, higher/lower/same, step, bracket, A–Z, "printed"); `./.` the last measure again, `.//.` the last two (the sign on the barline between two empty measures, written once: `\| .//. \|`) |

A stroke held over a passage is `<< … >>[chap]`: under the staff, a dotted line along the passage, then the stroke (Vohdani 1997). Signs outside the
grammar get no name of their own: a book's glyph without a grammar value is `mark@glyph`.

Signs with no radif meaning use MEI's own English names: `staccato`, `fermata`, `p`, `cresc`, `glissando`,
and `mark@glyph` for a book's glyph that has no grammar value.

An **8 under (or over) a note** is written `[8 below]` (`[8 above]`): the note is written as printed and sounds an
octave lower (higher). It is drawn as a small 8 and played at the octave it sounds (MEI `<octave dis="8">`, `@oct.ges`).
A **time signature** is `time: 4/4` among the headers (none, or no `time:`, for free meter). Where the book changes it,
write the new meter right after the barline where it is printed, `| 6/4 C5/4 …`, or as `time: 6/4` on a line of its own
before the system it starts. The barlines are always the ones you write with `|`: a measure that does not hold its meter
is a warning, never moved.

A **passage under an 8 with a dotted line** (8va bassa / 8va) is `<< … >>[8 below]` (`<< … >>[8 above]`): every note in it is
written as printed and sounds an octave lower (higher); it is drawn as one 8 with its line. A passage that runs over several
printed lines gets one `<< … >>[8 below]` on each line, as the print starts its line again on each.

## Playback

**▶ Play** in the editor (or Space outside the text) plays the score; a selected note plays from there.
`perform.js` reads the MEI's meaning and plays each sign with a gesture from `../gestures.json`
(Figure 5 of the paper by default; **Sound** lets you pick other readings, the tempo, and koron and
sori in cents). The tar is synthesized. With "Put the gestures in the downloaded MEI" on (the
default), Download and Copy add hidden layers that plain Verovio plays; see ENCODING.md §6a.
