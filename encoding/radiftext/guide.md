# RadifText

RadifText is how a piece is typed in the editor: plain text on the left, the score drawn on the right, the scan
underneath. One line of text is one printed system. The `?` button in the editor lists every sign.

## 1. A piece

Headers first, one per line, then an empty line, then the systems in order. The last system ends with `||`.

```
book: Talai 1995
avaz: Abu Ata
gusheh: Hejaz
page: 131
number: 4
heading: حجاز
heading: Hejâz
clef: G
key: Bb4 Eb5 Ak4

D5/8 [tekiyeh] {C5/16 D5/8 [chap]} D5/4 [riz] C5/8 {E5/16 D5/16 [chap] C5/16 B4/16} C5/4 [riz]
B4/8 {D5/16 C5/16 [chap] B4/16 A4/16} B4/4 [riz] ||
```

| Header | |
|---|---|
| `book:` | the book |
| `dastgah:` or `avaz:` | the dastgah or avaz |
| `gusheh:` | the gusheh |
| `page:` | the page number printed on the page where the piece starts |
| `number:` | the piece's number in the book, if it has one |
| `heading:` | one line for each printed title line, as printed (Persian too) |
| `clef:` | `G` a treble clef, `G8` a treble clef with a small 8 under it |
| `key:` | the key signature in printed order, each sign with the note it sits on: `Bb4 Eb5 Ak4` |
| `time:` | only when a time signature is printed: `time: 6/16` |

## 2. Notes

A note is its letter, its accidental, its octave, then `/` and its duration: `G4/8`, `Bk4/16`, `F#4/4.`

- C4 is middle C. Write the notes where they are printed on the staff; `clef: G8` already says they sound an
  octave lower.
- Durations: `1` `2` `4` `8` `16` `32`, a dot after for a dotted note.
- A note without a duration keeps the one before it: `G4/8 A4 Bk4/16 C5` is two eighths, two sixteenths.
- Accidentals: `b` flat, `#` sharp, `k` koron, `s` sori, `n` natural. Write one only where it is printed before the
  note; the key signature applies by itself.
- A rest: `r/8`.

```
G4/8 A4 Bk4/16 C5 D5/4. r/8 F#4/8 An4 ||
```

## 3. Beams, slurs and small notes

| | |
|---|---|
| `{G4/16 A4}` | notes beamed together, exactly where the print joins their stems |
| `(G4/8 F4)` | a slur from the first note to the last |
| `G4/4-` | a tie to the next note |
| `~A4/32` | a small grace note |
| `~~A4/8` | a grace note with a slash through its stem |
| `~{A4/16 G4}` | a beamed group of grace notes |
| `3{G4/8 A4 G4}` | a triplet (the number printed over the group); the braces are the beam too |
| `E3+E4/2` | notes on one stem, lowest first |

```
{G4/16 A4} (G4/8 F4) G4/4- G4/8 ~A4/32 G4/8 ~~A4/8 G4/4 ~{A4/16 G4} F4/4 3{G4/8 A4 G4} E3+E4/2 ||
```

## 4. Barlines and repeats

Write the barlines that are printed, and no others. Most radif is free meter, with none inside a system.

| | |
|---|---|
| `\|` `\|\|` | a barline, the double barline |
| `-\|` | a dotted barline |
| `\|: … :\|` | repeat barlines |
| `\| ./. \|` | the bar before, again |
| `<< … >>[repeat 3]` | a box around notes with a number beside it |
| `<< … >>[repeat bracket] ./.` | a bracket under notes, then the sign after it |

```
|: G4/4 A4 :| ./. | << G4/8 A4 >>[repeat 3] << {G4/16 A4} >>[repeat bracket] ./. -| G4/2 ||
```

## 5. Signs

A sign goes in square brackets right after its note: `A4/8 [chap]`. Several on one note are separated by commas:
`A4/8 [tekiyeh, chap]`. A sign printed under the staff, where the book usually prints it above, adds `below`:
`[riz below]`.

| | |
|---|---|
| Strokes | `rast` `chap` `unplucked` |
| Tremolo | `riz` `riz short` `riz long` |
| | `dorrab` · `trill` (`trill koron`, `trill flat` …) |
| Eshareh | `tekiyeh` `payin` `bala-payin` `payin-bala` `zinat` |
| Vibrato | `naleh` `malesh` `vibrato` |
| Fingers | `f0` (open string) to `f4` |
| Western | `staccato` `accent` `fermata` `glissando` `p` `f` … |

A mark that none of these names fits: `[?name "what you see"]`.

```
G4/8 [rast] A4 [chap] Bk4/4 [riz below] A4/8 [tekiyeh, chap] G4/4 [trill koron] F4/8 [f1] G4/4 [?shalal "three dots under the note"] ||
```

## 6. Pages, keys and words

- Where the book's next page starts inside a piece: a line `page: 132` of its own before that system.
- Where the key signature changes between systems: a line `key: …` of its own before the system it starts.
  Inside a system, right after its barline: `| [key: Bb4] …`
- Where the clef changes between systems: a line `clef: G` (treble), `clef: G8` (treble, sounding an octave lower) or
  `clef: F` (bass) of its own before the system it starts. Write each section's notes as they are printed under its clef;
  `G8` sections are encoded an octave lower, the others at their written pitch, and `G` and `G8` may switch back and
  forth. Inside a system a drawn-only clef goes after a barline: `| [clef: F] …`
- Words printed in the music (a gusheh's name where a new part starts, ad lib): `["فرود"]` on the note they stand by.
  Put `below` or `above` after the words to place the text: `["II" below]`.
  A word that names a sub-section can carry a **class**, written after the words, so the reader and the export know what
  it is: `["فرود" forud]`, `["پنجه مویه" gusheh]`, `["نوع دیگر" variant]`. The class becomes `type="radif-…"` on the
  `<dir>`. The classes:
  - `forud` — a cadential return/descent (فرود).
  - `gusheh` — a named gusheh used here as a sub-section (پروانه, زابل, شکسته…). (`subgusheh` is accepted too.)
  - `variant` — another *version* of the same material: the نوع… family (نوع دیگر, نوع سوم).
  - `tahrir` — a vocal melisma (تحریر).
  - `eshareh` — a passing *allusion* to another gusheh (اشاره به بیداد), not that gusheh itself.
  - `modulation` — a change of mode (تغییر مقام از … به …).
  - `ossia` — an alternative way to play the same passage (برداشت, "ossia").
  - `force` — which force plays: orchestra, voice, music (ارکستر, آواز, موزیک).
  - `verse` — a sung-poetry marker (شعر).
  - `section` — a structural role or position: intro, closing, a phrase/part number (مقدمه, درآمد, جمله دوم, قسمت سوم).
  A class and a place may be combined: `["پنجه" gusheh below]`. A word with no class stays a plain `<dir>`, as before.
  A **tempo, dynamic or playing direction is not one of these** — write `rit.`/`accel.` as `<< … >>[tempo "rit."]`,
  a metronome as `[tempo 4=72]`, a dynamic as `[p]`, left-hand pluck as `[pizz-left]`; do not put them in `["…"]`.
- Sung syllables, after their note: `G4/8 "pā"`. A line after a syllable held under the next notes: `"pā_"`.
  A syllable is `"pā"`, **not** `["pā"]` — the brackets make it a printed direction, not sung text.

```
G4/8 A4 G4/4 ||
page: 132
key: Bb4 Eb5
G4/8 ["فرود"] A4 | [key: Bb4] G4/4 [fermata] ||
```
