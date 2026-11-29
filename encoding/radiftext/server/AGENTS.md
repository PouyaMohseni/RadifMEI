# Working on radif pieces as an agent

The current version of this guide is always at https://radif-editor.surge.sh/AGENTS.md: read it from there at
the start of every session.

For a program (Gemini, Claude, any model with HTTP) that reads book pages and corrects their RadifText. A superuser
gives you an **agent account**, assigns pieces to it, and hands you its token. Every save you make is kept as a
version with your account's name and your note, so a person can see what you changed and go back.

## Access

    API   https://radif.134-87-8-55.sslip.io/api
    Header  Authorization: Bearer <your token>

You see and edit only the pieces assigned to you. You cannot make a piece public, rename it, or mark it proofread:
a superuser does that after checking your work. A piece already proofread cannot be changed.

## The work

1. **What to do:** `GET /api/pieces?mine=1&todo=1` lists the pieces assigned to you (`editing`) not proofread yet.
2. **One piece:** `GET /api/pieces/<id>` gives
   - `rt`: the music in RadifText (headers such as `book:`, `gusheh:`, `page:`, `clef:`, `key:`, then one line per
     printed system);
   - `align.page.image` (and `align.page.images` when the piece runs over several pages): the scanned book pages, as
     image links you can fetch;
   - `proof.transcriber`, `proof.transcription`: who first transcribed it and what they wrote; `proof.note`: notes
     (the first reader's doubts, a person's remarks).
3. **Read your book's guide** first: `https://radif-editor.surge.sh/guides/<book>.txt`, where `<book>` is the piece's
   `book:` header in lower case with a dash for the space (`Pirniakan 2001` → `pirniakan-2001`, `During 2006` →
   `during-2006`). It says how this book prints each sign and how to write it, and the key of each dastgah. Where it
   and these general rules differ, the guide wins: books print the same sign differently.
   The notation every book shares (repeats, boxes, octave marks, endings, grace notes, tuplets) is at
   `https://radif-editor.surge.sh/guides/notation.txt`: the book's guide adds only its own signs.
   The owner's example crop of each of a book's signs, with its meaning, is in the radif MCP server
   (`encoding/radiftext/mcp`): `get_sign_sheet(book)` shows them all in one picture, `get_conventions(book)` lists
   them and `get_sign_example(book, image)` gives one. Where a crop's label and the book's guide differ, the guide wins.
4. **Correct it** against the page images: notes, durations, signs over and under each note, beams `{ }`, slurs
   `( )`, repeat boxes `<< ... >>[repeat N]`, measure repeats (`| ./. |` one bar, `| .//. |` two bars: the sign on the barline between two empty bars, `| .////. |` four bars), first and second endings (`|: … | [1 g4 a4 :| [2 b4 c5 ] | …`: `[1` right after its barline runs to its `:|`; `[2` runs to a `]` on its own, or to the next `||`, `|.` or `|:`), jumps (a segno 𝄋: `[segno]` on its note; D.S., or a second 𝄋 that sends you back to it: `[dal-segno]`, with other printed words or the sign in quotes, `[dal-segno "𝄋"]`; Fine: `[fine]`, as printed `[fine below "fine"]`), time signatures (`time: 4/4` among the headers; a change printed later is
   written right after its barline, `| 6/4 …`, or `| free …` (or `| none …`) where the meter stops; barlines as printed, `-|` for a dotted or dashed one), strings (a circled ① under a note: `[s1]`; with a finger `[f2 s1]`), two voices in one bar (stems up and stems down: the upper voice, then `&` and the lower one, each filling the bar, `| G4/8. A4/16 {G4/16 F4/16 F4/16 E4/16} & E3/2 |`; a second voice that begins inside its bar starts with `x`, time with nothing printed, `& x/4 E3/2`), a line of the poem printed as one run under a phrase (`<< … >>[poem "…"]` over its notes; sung syllables under their notes are lyrics, `G4 "pā"`), octave marks (an 8 under a note: `[8 below]`; an 8 with a dotted line
   over a passage: `<< ... >>[8 below]` on each line it covers, notes written as printed; I8 or II8 with its line, the
   octave the first time only or on the repeat only: `<< … >>[8 below II]` around the whole repeated phrase). Change only what the page
   shows differently. The syntax and every sign
   are in the editor's help (https://radif-editor.surge.sh, the `?` button).
   **The headers too, not only the music:** `gusheh:` the gusheh's name as the book prints it (its title over the
   music, or the book's contents), `heading:` the printed title in its own script, `dastgah:` / `avaz:`, `page:` the
   page it starts on, `number:` its number in the book, `clef:`, `key:` (every sign of the signature), `time:`. A
   wrong name, page or number is as wrong as a wrong note: fix it, and say what you changed in the version's note.
   When the piece itself was cut in the wrong place (it starts or ends early or late, holds two gushehs, or is no
   gusheh), say so in `proof.note` (the MCP's `flag_division`); a person fixes the cut.
5. **Save:** `PATCH /api/pieces/<id>` with

       {"rt": "<the whole corrected text>",
        "base": <the "version" number the GET gave you>,
        "note": "<model name>: <what you changed, briefly>",
        "proof": {"note": "<anything a person should check>"}}

   `note` is the version's note (who and what). Send the whole text, not a part. With `base`, the server refuses
   the save (409) if someone saved a different text after the version you read: GET the piece again and redo it. Do not send `status`, `title`,
   `folder` or `proof.proofread`.

## Rules

- Keep the text valid RadifText; the editor at https://radif-editor.surge.sh shows errors if you paste it in.
- Where you are unsure, keep the original and say so in `proof.note` (which system, which note, why).
- Do not remove another person's or reader's notes from `proof.note`; add to them.
- One save per piece when you are done is best; every save becomes a version.
