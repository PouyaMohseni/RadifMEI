# Asking the radif corpus questions, as an agent

The current version of this guide is always at https://radif.simssa.ca/RESEARCH.md.

The radif corpus holds printed radifs of Iranian classical music: about 2,500 gushehs from 17 editions for tar,
setar, santur, violin, voice and piano. Each one is transcribed and encoded by meaning, so every ornament sign is
recorded as what it means (riz, dorrab, tekiyeh, the rast and chap strokes, naleh …). You cannot read the
transcriptions. You ask questions and the server answers them with counts, shares and places (book, gusheh, page,
system).

## Access

    API     https://radif.simssa.ca/api/research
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
| `note_table` | by, filters, notes, group_by, top | notes counted over one or two note features; a cross-table with lift |
| `pivot` | rows, cols, metric, filters, notes | any metric as a table: gushehs by books, books by dastgahs |
| `correlate` | x, y, filters, by, notes | whether two measures go together (r, rho, p), over pieces or groups |
| `difference` | a, b, metric, notes | whether a measure differs between two selections (p, 95% interval, effect size) |
| `transitions` | filters, group_by, pitch, top | which note follows which; the notes most arrived at |
| `name_variants` | field, name, filters, min_score | one name under other spellings and in Persian script |
| `batch` | calls | up to ten calls in one request, each counted |

The last group is built to be combined. A **note filter**, `notes`, picks notes by their features and works in
`note_table`, `query`, `correlate` and `difference`:

    pitch, pitch_class, degree (quarter tones from the ending note: +0, +7, -4), value, length_rel (shorter, same,
    longer than the piece's median note), interval_in, interval_out, step_in, step_out, contour_in, contour_out
    (up, down, same), sign, sign_family, signed (yes, no), prev_sign, next_sign, position (1/5 to 5/5),
    line_place (first, middle, last, only), register (low, middle, high); and min_beats, max_beats

    POST /api/research/note_table
    {"by": ["contour_in"], "notes": {"sign": "tekiyeh"}, "group_by": ["instrument"]}

Books spell gushehs differently, some in Persian script. Group by `gusheh_merged` (one row per gusheh, its spellings
merged by their consonants: Mokhalef, Moxālef, مخالف) or filter with `gusheh_like` to count a gusheh across books;
`values("gusheh_merged")` lists the spellings merged. The merge is a lead to check: Hazin and Hozzan share their
consonants.

`filters` is a JSON object with any of: `book`/`books`, `mode`/`modes`, `gusheh`/`gushehs`, `gusheh_like`,
`instrument`, `school`, `kind`, `year_min`, `year_max`, `proofread_only`, `measured` (measured or free),
`exclude_books`, `exclude_gushehs`. Names match without accents or case. `group_by` is a list of up to three of
`book`, `year`, `instrument`, `school`, `mode`, `kind`, `gusheh`, `gusheh_merged`, `proofread`, `measured`, `piece`.
`query` metrics: `pieces`, `gushehs`, `modes`, `books`, `notes`, `grace_notes`, `length_beats`, `systems`,
`timed_pieces`, `signs`, `radif_signs`, `western_signs`, `unexplained_signs`, `signs_per_100_notes`,
`signed_notes_share`, `range_quarter_tones`, `lowest`, `highest`, `final_notes`, `proofread_pieces`, `sign:<name>`,
`sign_rate:<name>`; per-piece measures (a group's mean): `year`, `peak_position`, `first_degree`, `mean_degree`,
`pitch_classes`, `koron_share`, `sori_share`, `step_share`, `leap_share`, `repeat_share`, `notes_per_beat`,
`grace_share`, `distinct_signs`; with a note filter, `matching_notes` and `matching_share`.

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
- Prefer one grouped call to many single ones, or `batch`.
- Report a `difference` or `correlate` with its p, its effect size and its number of pieces and books: many pieces
  from one book are not independent witnesses.
