# radif MCP server

Everything an agent reading or proofreading radif pieces needs, as MCP tools: the pieces assigned to it, their pages, staves and
systems as images, RadifText checking and saving, and each book's signs, reading guide and the lessons learned from
proofreading. It acts as the agent's own account (its token), so it sees and changes only what the agent may.

## Tools

| Tool | What it gives |
|---|---|
| `whoami` | the account the server acts as |
| `list_pieces(todo_only)` | the pieces assigned to the agent |
| `get_piece(piece_id)` | headers, `base_version`, every system's RadifText line (with the clef and key in force), proof notes, book |
| `get_system(piece_id, system)` | **the main tool**: one printed system alone (neighbouring staves' marks painted over) beside its RadifText line |
| `get_key_strip(piece_id, system)` | the system's clef, key signature and time signature, enlarged |
| `get_page_image(piece_id, image)` | a whole page image |
| `get_staff_lines(piece_id)` | every staff's five line positions, line spacing and start, and whether the page and the text agree on the number of systems |
| `get_zoom(piece_id, system, start, end, scale)` | part of a system enlarged (start/end: where along the staff, 0 to 1), for small signs |
| `render_text(piece_id, system, line)` | the printed system, and a RadifText line (yours, or the piece's) drawn as a score under it, to compare by eye |
| `get_neighbours(piece_id)` | the last system of the gusheh before the piece and the first of the one after it, to see where the piece was cut |
| `get_versions(piece_id, diffs)` | the piece's versions: who, when, the note, and the lines each changed |
| `flag_division(piece_id, problem, base_version, system, note)` | say the piece was cut in the wrong place (starts or ends early or late, two gushehs, not a gusheh); the text is not changed |
| `check_radiftext(text)` | the editor's own converter: errors and warnings with line and column |
| `replace_system(piece_id, system, new_line, note, base_version, proof_note_add)` | change one system and save (refused if it would not convert or someone saved since) |
| `save_piece(piece_id, rt, note, base_version, proof_note_add)` | save a whole corrected text |
| `list_to_read(limit)` | reading: the agent's pieces that still have systems with no line |
| `get_reading_task(piece_id)` | reading: the piece's own systems in order (printed page, system on it, a cut \| at its start or end), the lines so far, the steps |
| `set_headers(piece_id, base_version, note, clef, key, time)` | reading: clef:, key:, time: as the first system prints them |
| `write_line(piece_id, system, line, note, base_version)` | reading: one system's line, written in order (a `page:` line added where the page changes) |
| `save_reading(piece_id, lines, reader, note, base_version, clef, key, time)` | reading: a whole first reading at once, kept as the piece's transcription by `reader` (refused when it has music already) |
| `list_books()` | every edition in the conventions, with what is known about it |
| `get_conventions(book)` | a book's signs: meaning, Persian name, how RadifText writes it, its shape in this book, its example images |
| `search_conventions(query, book)` | find a sign by meaning, Persian name or look: `"circle"`, `"T"`, `"two dots"`, `"تکیه"` |
| `get_sign_example(book, image)` | the user's example crop of a sign |
| `get_sign_sheet(book)` | all the user's example crops of a book's signs in one picture, each labelled with its meaning and RadifText |
| `get_book_guide(book)` | the book's reading guide |
| `get_learned(book)` | the proofreading lessons, in general (no book) or for one book |
| `radiftext_reference(part)` | RadifText: `syntax`, `signs` (every sign name), `agents` (AGENTS.md) |

Resources: `radif://reference`, `radif://guide/{book}`, `radif://learned/{book}` (`general` for the general lessons).
Prompts: `read(piece_id)`, `proofread(piece_id)`.

A piece placed on its book's pages (its span) is read and checked system by system on exactly its own systems: a
system it shares with the piece before or after is cut at the `|`, the other piece's part blanked.

`book` is the name a piece's `book:` header gives (`Maroufi 1963`, `During 2006` …).

## Install

Needs Python 3.10+ and node (for `check_radiftext` and `render_text`); `render_text` also needs verovio and resvg-py (installed with the package).

    cd encoding/radiftext/mcp
    python3.11 -m venv .venv && .venv/bin/pip install -e .
    .venv/bin/python sync_data.py        # gathers conventions, examples, guides, lessons into data/ (rerun when they change)

## Use

Claude Code:

    claude mcp add radif --env RADIF_TOKEN=<the agent's token> -- /path/to/mcp/.venv/bin/python -m radif_mcp

Gemini CLI (`~/.gemini/settings.json`):

    {"mcpServers": {"radif": {"command": "/path/to/mcp/.venv/bin/python", "args": ["-m", "radif_mcp"],
                              "env": {"RADIF_TOKEN": "<the agent's token>"}}}}

Any client over HTTP: `RADIF_TOKEN=… .venv/bin/python -m radif_mcp --http` (streamable HTTP on 127.0.0.1:8765, path `/mcp`).

`RADIF_API` changes the server (default `https://radif.music/api`).

## Test

    .venv/bin/python -m pytest tests      # the knowledge, checking and page tools, offline (no token)
