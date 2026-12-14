# radif research MCP server

Lets any LLM agent (Claude, ChatGPT, Gemini, a local model) answer questions about the radif corpus: how many gushehs
a dastgah has in each book, which books write the most ornaments, which notes carry the riz or the tekiyeh, how a
gusheh moves through its mode, where a melody occurs. The questions are answered on the radif server
(`/api/research`), from the encoded pieces. Only counts, shares and places (book, gusheh, page, system) come back.
No tool returns a piece's RadifText, MEI or notes in order, and a motif is shown only when it occurs in at least
two pieces.

## Tools

| Tool | What it answers |
|---|---|
| `about` | what is in the corpus; the fields, filters and metrics; this token's limits and use today |
| `values(field, filters)` | the books, dastgahs, gushehs, signs or pitches there are, with how many pieces each |
| `query(filters, group_by, metrics, sort)` | the general question: count and compare anything per book, dastgah, gusheh, instrument, school, year |
| `pitch_profile` | which pitches a group dwells on (by written length or by notes) |
| `interval_profile` | how the melody moves: intervals in quarter tones, up, down, steps, repeats |
| `sign_profile` | which signs are written and how often, by family (radif, western, unexplained); `by_pitch`: on which notes |
| `pitch_signs` | for each pitch, which signs its notes carry |
| `seyir` | the path through the mode, part by part (after Bozkurt's seyir for makam) |
| `motifs` | the commonest interval or contour figures, in two or more pieces |
| `find_melody` | where a melody (notes, intervals or contour) occurs: places only |
| `find_signs` | where signs follow one another (`tekiyeh * riz`, `riz\|dorrab`, `-` a note with none): places only |
| `find_rhythm` | where a rhythm occurs (`8. 16 4`): places only |
| `find_text` | where words of a poem are sung or printed (Persian or Latin, accents and spaces ignored): places only |
| `poem_lines` | the poems indexed: the printed and sung lines that have some words (na-zar is nazar), each with its books and gushehs |
| `compare(gusheh)` | one gusheh across the books, side by side |
| `endings` | how pieces end: ending notes, closing figures (forud) shared by two or more pieces, line-end notes |
| `pitch_set` | the pitch classes used, the koron and sori ones, and how much of the music is on them |
| `contrast(a, b, what)` | what sets one selection apart from another: pitches, intervals, signs, motifs or note values |
| `similarity(group_by, feature)` | how alike books, gushehs or dastgahs are (0 to 1), each one's nearest |
| `rhythm_profile` | note values, notes per beat, measured or free |
| `sign_context(sign)` | where a sign is written: note length, approach and departure, pitch, place in the piece, line ends |
| `sign_pairs` | signs on the same note, and on one note then the next (the plectrum's rast/chap patterns) |
| `dastgah_path(mode)` | a dastgah's gushehs in each book's order: register against the darāmad, length, changing notes |
| `gusheh_order(mode)` | each book's order of a dastgah's gushehs, how far the books agree, a consensus order |
| `note_table(by, notes)` | notes counted over one or two note features; a cross-table with lift (is the tekiyeh written after a descent more than chance?) |
| `pivot(rows, cols, metric)` | any metric as a table: gushehs by books, books by dastgahs |
| `correlate(x, y)` | whether two measures go together, over pieces or groups (r, rho, permutation p) |
| `difference(a, b, metric)` | whether a measure differs between two selections, each piece once (p, 95% interval, Cliff's delta) |
| `transitions` | which note follows which, and the notes most arrived at |
| `name_variants` | one name under other spellings and in Persian script (Mokhalef, Moxālef, مخالف) |
| `batch(calls)` | up to ten calls in one request |
| `research_questions` | the questions below, each with the calls that answer it (also the resource `radif://questions`) |

Every tool takes `filters`: `book`/`books`, `mode`/`modes` (dastgah or avaz), `gusheh`/`gushehs`, `gusheh_like` (a
gusheh under all its spellings and scripts), `instrument`, `school`, `transcriber`, `narration` (the master whose
radif a book gives), `kind`, `year_min`, `year_max`, `proofread_only`,
`measured`, `exclude_books`, `exclude_gushehs`. Names match without accents or case, and every answer's `scope` says
which names matched, how many pieces and books it rests on, and how many of them are proofread.

The last group of tools is made to be combined. A note filter (`notes`) picks notes by pitch, degree, note value,
length, the interval and contour into and out of them, the signs on them and their neighbours, their place in the
piece and in the printed line, and their register; `note_table`, `query`, `correlate` and `difference` all take it.
`gusheh_merged` (a field to group by) puts one gusheh's spellings across books and scripts together.

## Questions it answers

- **Canon and structure:** which gushehs are in every book and which are rare; how many gushehs each dastgah has in each
  book; whether books order a dastgah's gushehs alike; how long a gusheh is in each edition.
- **Mode and register:** a gusheh's tonal centre and ending; the koron and sori pitches each dastgah uses; a gusheh's
  changing notes against its darāmad; the climb through a dastgah to its owj and back; whether editions agree on a
  gusheh's pitches.
- **Melody:** closing formulas and whether books share them; a gusheh's characteristic figures; which gushehs are
  alike; where a melody occurs; how a gusheh moves and unfolds (its seyir).
- **Rhythm:** measured or free, and how dense.
- **Ornament and performance:** how many signs each book writes, radif against Western; trends over time and across
  instruments; which notes carry which signs; what kind of note gets a tekiyeh or a riz; which signs go together and
  the plectrum's patterns; what sets a transcriber's notation apart; which books use signs nobody explains.
- **Where ornaments go:** on the ending note and the shahed more than chance; after a rise or a fall; on long notes;
  at the start or end of printed lines; in the high register; early or late in a gusheh.
- **Transcriber or repertoire:** whether a book's ornament rate holds across dastgahs; whether two books or two
  instruments really differ on a sign; whether ornament notation grew over the century; measured against free pieces.
- **Mode and melody, more:** which notes the melody gravitates to; how a shahed is approached; where a gusheh peaks;
  whether long gushehs use more pitch classes; how microtonal each dastgah is in each book; whether a figure is one
  dastgah's own.

`research_questions` gives each of these with the calls that answer it.

## A token

Sign in to the radif editor (https://radif.music), open the account menu, choose **Research access…**, then
**New token**. The token works only for these questions, not for reading or editing pieces. Each token is limited
per minute and per day (the server's defaults are 20 and 500, and a person can set lower limits). A person may hold
five research tokens and can revoke any of them there.

## Hosted (nothing to install)

The server runs it at `https://radif.simssa.ca/mcp` (streamable HTTP). Send the research token as a header:

    claude mcp add --transport http radif-research https://radif.simssa.ca/mcp --header "Authorization: Bearer <token>"

Other clients: an HTTP MCP server with that URL and that header. `python -m radif_research_mcp --hosted` runs this
mode (each request's own token, stateless; `MCP_ALLOWED_HOSTS` lists the host names it answers for).

## Install

Needs Python 3.10+.

    cd encoding/radiftext/research-mcp
    python3.11 -m venv .venv && .venv/bin/pip install -e .

## Use

Claude Code:

    claude mcp add radif-research --env RADIF_RESEARCH_TOKEN=<token> -- /path/to/research-mcp/.venv/bin/python -m radif_research_mcp

Claude Desktop (`claude_desktop_config.json`), Gemini CLI (`~/.gemini/settings.json`) and other clients:

    {"mcpServers": {"radif-research": {"command": "/path/to/research-mcp/.venv/bin/python",
                                       "args": ["-m", "radif_research_mcp"],
                                       "env": {"RADIF_RESEARCH_TOKEN": "<token>"}}}}

Over HTTP: `RADIF_RESEARCH_TOKEN=… .venv/bin/python -m radif_research_mcp --http` (streamable HTTP on 127.0.0.1:8766,
path `/mcp`). `RADIF_API` points it at another server (default: the radif server).

## The API itself

`GET /api/research` (about), `POST /api/research/<tool>` with the tool's arguments as JSON, and
`GET`/`POST /api/research/tokens`, `DELETE /api/research/tokens/<id>` with a signed-in person's editor token.
Every call needs `Authorization: Bearer <token>`, and every call is logged (who, which tool, with what arguments).
