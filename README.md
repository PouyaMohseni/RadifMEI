# Digital Corpus of the Radif — دادگان ردیف

MEI-encoded transcriptions of the radif of Iranian classical music (ردیف موسیقی ایرانی): dozens of printed editions for tar, setar, santur, violin and voice, each gusheh encoded by meaning, with a web editor (RadifText), search, and cross-edition comparison.

**Live site:** https://radif.music (also served at https://radif.simssa.ca)

## Where things are

- `encoding/radiftext/` — the RadifText encoding, the web editor, the converter to MEI and MusicXML, and the site build (`build.py`)
- `encoding/radiftext/server/` — the Django server: accounts, saved pieces, and the research API
- `encoding/radiftext/mcp/` — the MCP server for asking the corpus questions
- `encoding/tutorial/` — the Radif MEI Primer
- `fonts/` — the notation fonts for each school

## For agents

- The research API guide: https://radif.music/RESEARCH.md
- The OMR/editing guide: https://radif.music/AGENTS.md
