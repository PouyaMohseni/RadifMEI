# Asking the radif corpus questions, as an agent

The current version of this guide is always at https://radif-editor.surge.sh/RESEARCH.md.

The radif corpus holds printed radifs of Iranian classical music: about 2,500 gushehs from 17 editions for tar,
setar, santur, violin, voice and piano. Each one is transcribed and encoded by meaning, so every ornament sign is
recorded as what it means (riz, dorrab, tekiyeh, the rast and chap strokes, naleh …). You cannot read the
transcriptions. You ask questions and the server answers them with counts, shares and places (book, gusheh, page,
system).

## Access

    API     https://radif.134-87-8-55.sslip.io/api/research
    Header  Authorization: Bearer <the research token you were given>

A research token opens these questions only. Calls are limited per minute and per day; every answer's `limits`
says how many you have used today. An MCP server with the same tools is in the RadifMEI repository
(`encoding/radiftext/research-mcp`).

## Calls

- `GET /api/research`: what is in the corpus (pieces, books, gushehs, notes, how many are proofread), the fields,
  filters and metrics, the tools and their arguments. Call it first.
- `POST /api/research/<tool>` with the tool's arguments as a JSON object.

| Tool | Arguments | Answers |
|---|---|---|
| `values` | field, filters, limit | the books, dastgahs (`mode`), gushehs, signs or pitches there are, with how many pieces each |
| `query` | filters, group_by, metrics, sort, limit | the general question: count and compare per book, mode, gusheh, instrument, school, year |
| `pitch_profile` | filters, group_by, weight, pitch, top | which pitches a group dwells on |
| `interval_profile` | filters, group_by, ignore_grace | how the melody moves |
| `pitch_set` | filters, group_by, min_share | the pitch classes used; koron and sori |
| `endings` | filters, group_by, length, pitch, top | ending notes, closing figures (forud), line-end notes |
| `seyir` | filters, group_by, parts, pitch | the path through the mode, part by part |
| `motifs` | filters, length, unit, top, min_pieces | the commonest interval or contour figures |
| `find_melody` | query, filters, match, limit | where a melody occurs (places only) |
| `rhythm_profile` | filters, group_by | note values, notes per beat, measured or free |
| `sign_profile` | filters, group_by, family, sign, by_pitch, pitch, top | which signs, how often, by family (radif, western, unexplained); on which notes |
| `pitch_signs` | filters, group_by, pitch, family, top | for each pitch, which signs it carries |
| `sign_context` | sign, filters, group_by, pitch | where a sign is written: note length, approach, departure, pitch, place |
| `sign_pairs` | filters, group_by, family, top | signs on the same note, and on one note then the next |
| `contrast` | a, b, what, length, pitch, top | what sets one selection (a filter) apart from another |
| `similarity` | filters, group_by, feature, length, pitch | how alike books, gushehs or modes are (0 to 1) |
| `compare` | gusheh, mode, books, pitch | one gusheh across the books |
| `dastgah_path` | mode, books | a dastgah's gushehs in book order: register, length, changing notes |
| `gusheh_order` | mode, books | each book's gusheh order and how far the books agree |

`filters` is a JSON object with any of: `book`/`books`, `mode`/`modes`, `gusheh`/`gushehs`, `instrument`, `school`,
`kind`, `year_min`, `year_max`, `proofread_only`, `exclude_books`, `exclude_gushehs`. Names match without accents or
case. `group_by` is a list of up to three of `book`, `year`, `instrument`, `school`, `mode`, `kind`, `gusheh`,
`proofread`, `piece`. `query` metrics: `pieces`, `gushehs`, `modes`, `books`, `notes`, `grace_notes`, `length_beats`,
`systems`, `timed_pieces`, `signs`, `radif_signs`, `western_signs`, `unexplained_signs`, `signs_per_100_notes`,
`signed_notes_share`, `range_quarter_tones`, `lowest`, `highest`, `final_notes`, `proofread_pieces`, `sign:<name>`,
`sign_rate:<name>`.

Example:

    POST /api/research/query
    {"filters": {"mode": "Shur"}, "group_by": ["book"], "metrics": ["gushehs", "signs_per_100_notes", "sign_rate:riz"]}

Pitch is counted in quarter tones, 24 to the octave. Pitches are spelled as written: `k` is koron (a quarter tone
flat), `s` is sori (a quarter tone sharp), `b` is flat and `#` is sharp, as in Bk4, Fs4, Eb5. Books are in different
keys, so to compare them use `"pitch": "relative_final"`, which counts quarter tones from each piece's last note.

## When you answer

- Check names with `values` before you filter on them, and check each answer's `scope.matched`.
- Say what each answer rests on: the books, the number of pieces, and how many are proofread. Only proofread pieces
  have been checked by a person; `proofread_only` restricts to them.
- How often a sign appears says how its transcriber notated, not only what the master played. Compare books by
  rates (per 100 notes), not by raw counts.
- Give places (book, gusheh, page) for anything a reader may want to check in the book.
- Prefer one grouped call to many single ones.
