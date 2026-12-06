"""The radif research MCP server: an agent's way to ask the radif corpus questions.

Every tool sends the question to the radif server's research API, which answers it there with counts, shares and
places (book, gusheh, page, system). The transcriptions themselves never leave the server: no tool returns a piece's
text or its notes in order. Calls are limited per minute and per day by the research token.

Run: RADIF_RESEARCH_TOKEN=<token> python -m radif_research_mcp        (stdio; --http for streamable HTTP on :8766)
A research token is made by a signed-in person in the radif editor (Research token) or with POST /api/research/tokens.
"""
import logging
import os
import sys
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

API = os.environ.get("RADIF_API", "https://radif.134-87-8-55.sslip.io/api").rstrip("/")

INSTRUCTIONS = """The radif corpus: printed radifs of Iranian classical music (dozens of editions for tar, setar,
santur, violin, voice, piano ...), each gusheh of each book transcribed and encoded by meaning: every ornament sign is
recorded as what it means (riz, dorrab, tekiyeh, rast and chap strokes, naleh ...), so books that draw a sign
differently can be compared. You cannot read the transcriptions; you ask questions and get counts, shares and places.

Start with about() (what is there, the fields, filters and metrics) and research_questions() (questions the corpus
answers, with the calls that answer them), then values() to see the names a field takes
(books, dastgahs and avazes, gushehs, signs, pitches) before filtering on them. query() answers most counting
questions in one call: group by book, mode, gusheh, instrument, school or year, with metrics such as pieces, gushehs,
notes, signs_per_100_notes, sign:<name>, sign_rate:<name>. The music tools: pitch_profile (which notes a group dwells
on), interval_profile (how the melody moves), sign_profile (which signs, how often, by family: radif, western,
unexplained; by_pitch=true says which notes carry each sign), pitch_signs (for each pitch, which signs it carries),
seyir (the path through the mode, part by part), motifs (the commonest interval or contour figures), find_melody
(where a melody occurs: places only), compare (one gusheh across books).

Filters (any tool): book/books, mode/modes (dastgah or avaz), gusheh/gushehs, instrument, school, kind (dastgah or
avaz), year_min, year_max, proofread_only, exclude_books, exclude_gushehs (exact names). Names are matched without accents or case (daramad finds Darāmad); every
answer's scope says how many pieces and books it was made from, how many are proofread, and which names matched:
check that the match is what you meant.

Pitch: quarter tones, 24 to the octave; spelled as written, k = koron (a quarter tone flat), s = sori (a quarter tone
sharp), b = flat, # = sharp: Bk4, Fs4, Eb5. Books are in different keys: to compare them use pitch="relative_final"
(quarter tones from each piece's last note: +8 a major third above, -4 a whole tone below).

When you answer:
- Say what the answer rests on: the books, the number of pieces, and how many are proofread (only proofread pieces
  have been checked by a person; proofread_only=true restricts to them).
- A sign's count says how a transcriber notated, not only what the master played: books differ in how many
  ornaments they write. Prefer rates (per 100 notes) to raw counts when comparing books of different sizes.
- Give places (book, gusheh, page) for claims a reader may want to check in the book.
- Prefer one grouped call to many single ones: calls are limited per minute and per day."""

mcp = MCPServer("radif-research", instructions=INSTRUCTIONS, version="0.1")
READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
logging.getLogger("httpx").setLevel(logging.WARNING)
_http = httpx.Client(timeout=120, follow_redirects=True)


def _token():
    t = os.environ.get("RADIF_RESEARCH_TOKEN") or os.environ.get("RADIF_TOKEN") or ""
    if not t:
        raise RuntimeError("No RADIF_RESEARCH_TOKEN: make a research token in the radif editor and set it in the MCP "
                           "server's environment.")
    return t


def _call(method: str, path: str, body: dict | None = None) -> dict:
    try:
        r = _http.request(method, f"{API}/{path}", json=body, headers={"Authorization": f"Bearer {_token()}"})
    except RuntimeError as e:
        return {"error": str(e)}
    except httpx.HTTPError as e:
        return {"error": f"The radif server could not be reached: {e}"}
    try:
        out = r.json()
    except ValueError:
        out = {"error": r.text[:300]}
    if r.status_code >= 400:
        return {"error": out.get("error", out) if isinstance(out, dict) else out, "status": r.status_code}
    return out


def _ask(tool: str, **args: Any) -> dict:
    return _call("POST", f"research/{tool}", {k: v for k, v in args.items() if v is not None})


@mcp.tool(annotations=READ)
def about() -> dict:
    """What the corpus holds (pieces, books, gushehs, notes, how many are proofread), the fields, filters and metrics
    the other tools take, the sign families, and this token's limits and use today. Call it first."""
    return _call("GET", "research")


@mcp.tool(annotations=READ)
def values(field: str, filters: dict | None = None, limit: int = 100) -> dict:
    """The values a field takes, with how many pieces (and proofread pieces) each has.

    field: book, year, instrument, school, mode (dastgah or avaz), kind, gusheh (with the modes it is in), proofread,
    sign (every sign written: its family radif / western / unexplained, its type, how often, in how many pieces), or
    pitch (every spelled pitch, with its number of notes).
    filters: e.g. {"book": "Talai 1995"} or {"mode": "Shur"}: how many gushehs Shur has in Talai's book is
    values("gusheh", {"book": "Talai", "mode": "Shur"})."""
    return _ask("values", field=field, filters=filters, limit=limit)


@mcp.tool(annotations=READ)
def query(filters: dict | None = None, group_by: list[str] | None = None, metrics: list[str] | None = None,
          sort: str | None = None, limit: int = 50) -> dict:
    """Count and compare anything per piece, grouped as you like: the general question tool.

    group_by: up to three of book, year, instrument, school, mode, kind, gusheh, proofread, piece.
    metrics: pieces, gushehs, modes, books, notes, grace_notes, length_beats, systems, timed_pieces, signs,
    radif_signs, western_signs, unexplained_signs, signs_per_100_notes, signed_notes_share, range_quarter_tones,
    lowest, highest, final_notes (the commonest ending notes), proofread_pieces; and sign:<name> (times written) or
    sign_rate:<name> (per 100 notes), e.g. sign:riz, sign_rate:tekiyeh, sign:staccato.
    sort: a metric or field, "-" first for largest first (e.g. "-signs_per_100_notes").
    Examples: gushehs per dastgah in each book: group_by=["book", "mode"], metrics=["gushehs"]; which instrument's
    books write the most riz: group_by=["instrument"], metrics=["sign_rate:riz"], sort="-sign_rate:riz"."""
    return _ask("query", filters=filters, group_by=group_by, metrics=metrics, sort=sort, limit=limit)


@mcp.tool(annotations=READ)
def pitch_profile(filters: dict | None = None, group_by: list[str] | None = None, weight: str = "duration",
                  pitch: str = "spelled", top: int = 30) -> dict:
    """Which pitches the music dwells on: each pitch's share of the written length (weight="duration") or of the
    notes (weight="count"), per group. pitch: spelled (Bk4), pitch_class (Bk), or relative_final (quarter tones from
    each piece's last note, to compare books in different keys)."""
    return _ask("pitch_profile", filters=filters, group_by=group_by, weight=weight, pitch=pitch, top=top)


@mcp.tool(annotations=READ)
def interval_profile(filters: dict | None = None, group_by: list[str] | None = None, ignore_grace: bool = True) -> dict:
    """How the melody moves: each interval's share (unison, quarter tone, semitone, three-quarter tone, whole tone,
    neutral third ...), and the shares going up, going down, repeating a note, and moving by step (a whole tone or
    less), per group."""
    return _ask("interval_profile", filters=filters, group_by=group_by, ignore_grace=ignore_grace)


@mcp.tool(annotations=READ)
def sign_profile(filters: dict | None = None, group_by: list[str] | None = None, family: str | None = None,
                 sign: str | None = None, by_pitch: bool = False, pitch: str = "spelled", top: int = 40) -> dict:
    """Which ornament and performance signs are written and how often: each sign's family (radif: strokes, riz and
    dorrab, eshareh figures such as tekiyeh, vibratos such as naleh, fingers and strings, repetition; western: common
    notation marks such as staccato, accent, fermata, dynamics; unexplained: a book's own signs no source explains),
    times written, per 100 notes, in how many pieces. family filters to one family; sign to one sign. by_pitch=true:
    which notes carry each sign (its commonest pitches and the mean length of those notes)."""
    return _ask("sign_profile", filters=filters, group_by=group_by, family=family, sign=sign, by_pitch=by_pitch,
                pitch=pitch, top=top)


@mcp.tool(annotations=READ)
def pitch_signs(filters: dict | None = None, group_by: list[str] | None = None, pitch: str = "spelled",
                family: str | None = None, top: int = 20) -> dict:
    """For each pitch: how many of its notes carry a sign, and which signs. (sign_profile with by_pitch gives the
    other direction: for each sign, its pitches.)"""
    return _ask("pitch_signs", filters=filters, group_by=group_by, pitch=pitch, family=family, top=top)


@mcp.tool(annotations=READ)
def seyir(filters: dict | None = None, group_by: list[str] | None = None, parts: int = 20, pitch: str = "spelled") -> dict:
    """The path through the mode (seyir), as Bozkurt draws it for makam: each piece cut into equal parts (4 to 40)
    of its length; for each part the pitch held longest and the mean pitch, over the pieces of each group. Use
    pitch="relative_final" to put books in different keys together."""
    return _ask("seyir", filters=filters, group_by=group_by, parts=parts, pitch=pitch)


@mcp.tool(annotations=READ)
def motifs(filters: dict | None = None, length: int = 3, unit: str = "interval", top: int = 20, min_pieces: int = 3,
           ignore_grace: bool = True, merge_repeats: bool = False) -> dict:
    """The commonest melodic figures: runs of `length` (2 to 6) intervals in quarter tones (unit="interval": "-4 -3 +7"
    is down a whole tone, down three quarters, up a neutral third) or contour steps (unit="contour": u, d, =), with how
    many times and in how many pieces and books each occurs. Only figures found in at least min_pieces pieces (two or
    more) are shown."""
    return _ask("motifs", filters=filters, length=length, unit=unit, top=top, min_pieces=min_pieces,
                ignore_grace=ignore_grace, merge_repeats=merge_repeats)


@mcp.tool(annotations=READ)
def find_melody(query: str, filters: dict | None = None, match: str = "exact", ignore_grace: bool = True,
                merge_repeats: bool = False, limit: int = 30) -> dict:
    """Where a melody occurs (3 to 16 notes): as notes ("D5 C5 Bk4 A4"), intervals in quarter tones ("-4 -3 -4") or a
    contour ("d d d u"). match: exact, close (within a quarter tone), or transposed (the notes' intervals at any
    pitch). Gives the number of matches, the gushehs they are in, and their places (book, gusheh, page, system); never
    the surrounding notes."""
    return _ask("find_melody", query=query, filters=filters, match=match, ignore_grace=ignore_grace,
                merge_repeats=merge_repeats, limit=limit)


@mcp.tool(annotations=READ)
def compare(gusheh: str, mode: str | None = None, books: list[str] | None = None, pitch: str = "relative_final") -> dict:
    """One gusheh across the books, side by side: pieces, notes, written length, range, ending notes, the pitches it
    dwells on, how much it moves by step and upward, and its commonest signs per 100 notes."""
    return _ask("compare", gusheh=gusheh, mode=mode, books=books, pitch=pitch)


@mcp.tool(annotations=READ)
def endings(filters: dict | None = None, group_by: list[str] | None = None, length: int = 3, pitch: str = "relative_final",
            top: int = 10) -> dict:
    """How pieces end (the forud): their ending notes, the commonest closing figures (the last `length` intervals in
    quarter tones, shown when two or more pieces share them), and the notes the printed lines end on (a rough stand-in
    for phrase ends), relative to each piece's ending note (pitch="relative_final") or spelled."""
    return _ask("endings", filters=filters, group_by=group_by, length=length, pitch=pitch, top=top)


@mcp.tool(annotations=READ)
def pitch_set(filters: dict | None = None, group_by: list[str] | None = None, min_share: float = 0.005) -> dict:
    """The pitch classes used (spelled: Bk = B koron, Fs = F sori), each with its share of the written length, the
    microtonal ones, and the shares of the music on koron and on sori notes."""
    return _ask("pitch_set", filters=filters, group_by=group_by, min_share=min_share)


@mcp.tool(annotations=READ)
def contrast(a: dict, b: dict, what: str = "pitches", length: int = 3, pitch: str = "relative_final", top: int = 15) -> dict:
    """What sets selection a apart from selection b (two filters): the items much more common in a than in b and the
    other way round, each with its share in both, and the items only in a. what: pitches (by length; relative to each
    piece's last note, or pitch="pitch_class"), intervals, signs (per note), motifs (runs of `length` intervals) or
    rhythm (note values). Examples: a gusheh against its dastgah's darāmad, what="pitches", pitch="pitch_class" (its
    changing notes); one book against the others, what="signs" (a transcriber's habits); a gusheh against the rest of
    its dastgah (b={"mode": M, "exclude_gushehs": [G]}), what="motifs" (its characteristic figures)."""
    return _ask("contrast", a=a, b=b, what=what, length=length, pitch=pitch, top=top)


@mcp.tool(annotations=READ)
def similarity(filters: dict | None = None, group_by: list[str] | None = None, feature: str = "pitches", length: int = 3,
               pitch: str = "relative_final") -> dict:
    """How alike groups are, 0 to 1 (the cosine of their profiles), with each group's three nearest and the whole
    table. group_by: book, gusheh, mode, piece ... (30 groups at most). feature: pitches (relative to each piece's
    last note), intervals, motifs, signs or rhythm. Examples: which editions of Segah's darāmad are closest
    (filters={"mode": "Segah", "gusheh": "Daramad"}, group_by=["book"]); which gushehs of Shur are melodically alike
    (filters={"mode": "Shur"}, group_by=["gusheh"], feature="motifs")."""
    return _ask("similarity", filters=filters, group_by=group_by, feature=feature, length=length, pitch=pitch)


@mcp.tool(annotations=READ)
def rhythm_profile(filters: dict | None = None, group_by: list[str] | None = None) -> dict:
    """Note values: each value's share (quarter, eighth, dotted eighth, 16th ... grace), notes per quarter-note beat,
    and how many pieces print a time signature (most of the radif is in free meter)."""
    return _ask("rhythm_profile", filters=filters, group_by=group_by)


@mcp.tool(annotations=READ)
def sign_context(sign: str, filters: dict | None = None, group_by: list[str] | None = None,
                 pitch: str = "relative_final") -> dict:
    """Where one sign is written: the length of the notes that carry it (against the average note), the interval by
    which they are approached and left (up/down, quarter tone, whole tone ...), their pitch (from the piece's ending
    note, or spelled), where in the piece (first fifth, middle, last fifth) and how often at the end of a printed line.
    E.g. sign_context("tekiyeh", group_by=["book"]): does each transcriber put the tekiyeh on the same kind of note?"""
    return _ask("sign_context", sign=sign, filters=filters, group_by=group_by, pitch=pitch)


@mcp.tool(annotations=READ)
def sign_pairs(filters: dict | None = None, group_by: list[str] | None = None, family: str | None = None,
               top: int = 20) -> dict:
    """Signs together: pairs written on the same note (riz + tekiyeh) and on one note then the next (rast → chap: the
    plectrum's patterns on tar and setar), with counts. family: radif, western or unexplained."""
    return _ask("sign_pairs", filters=filters, group_by=group_by, family=family, top=top)


@mcp.tool(annotations=READ)
def dastgah_path(mode: str, books: list[str] | None = None) -> dict:
    """A dastgah's gushehs in each book's order, each with its register against the first gusheh's ending note (mean,
    highest, lowest and ending pitch, in quarter tones: the climb towards the owj and the return), its length, and the
    pitch classes it adds to the first gusheh's (its changing notes, moteghayyer)."""
    return _ask("dastgah_path", mode=mode, books=books)


@mcp.tool(annotations=READ)
def gusheh_order(mode: str, books: list[str] | None = None) -> dict:
    """The order of a dastgah's gushehs in each book, how far each pair of books agrees on it (Kendall's tau over the
    gushehs both have: 1 the same order, -1 reversed), and a consensus order."""
    return _ask("gusheh_order", mode=mode, books=books)


QUESTIONS = [
    ("Canon and structure", [
        ("Which gushehs of a dastgah are in every book (the core) and which in one or two only?",
         'query(filters={"mode": M}, group_by=["gusheh"], metrics=["books", "pieces"], sort="-books")'),
        ("How many gushehs does each dastgah have in each book?",
         'query(group_by=["book", "mode"], metrics=["gushehs"])'),
        ("Do the books put a dastgah's gushehs in the same order?", "gusheh_order(M)"),
        ("Which gushehs are long or short, and does a gusheh's length vary much between editions?",
         'query(filters={"gusheh": G}, group_by=["book"], metrics=["notes", "length_beats", "systems"])'),
    ]),
    ("Mode, pitch and register", [
        ("What is a gusheh's tonal centre: which note does it dwell on, which does it end on?",
         'pitch_profile(filters={"gusheh": G}, group_by=["book"], pitch="relative_final"); endings(...)'),
        ("Which koron and sori pitches does each dastgah use, and how much?", 'pitch_set(group_by=["mode"])'),
        ("Which notes change in a gusheh against its dastgah's darāmad (moteghayyer)?",
         'contrast(a={"mode": M, "gusheh": G}, b={"mode": M, "gusheh": "Daramad"}, what="pitches", pitch="pitch_class"); '
         "dastgah_path(M) gives each gusheh's new pitch classes"),
        ("How does register climb through a dastgah towards its owj and come back (forud)?", "dastgah_path(M)"),
        ("Do the editions of one gusheh agree on its pitches?",
         'similarity(filters={"gusheh": G}, group_by=["book"], feature="pitches"); compare(G)'),
    ]),
    ("Melody", [
        ("What are the closing formulas (forud) of a dastgah, and are they shared across books?",
         'endings(filters={"mode": M}, group_by=["book"], length=3)'),
        ("What are a gusheh's characteristic figures?",
         'contrast(a={"mode": M, "gusheh": G}, b={"mode": M, "exclude_gushehs": [G]}, what="motifs"); motifs(filters={"gusheh": G})'),
        ("Which gushehs of a dastgah are melodically alike?",
         'similarity(filters={"mode": M}, group_by=["gusheh"], feature="motifs")'),
        ("Where does a melody occur, in which gushehs and books?", 'find_melody("D5 C5 Bk4 A4", match="transposed")'),
        ("How does a gusheh move: by step or leap, up or down, with which intervals?",
         'interval_profile(filters={"gusheh": G}, group_by=["book"])'),
        ("How does a gusheh unfold in time (its seyir)?", 'seyir(filters={"gusheh": G}, pitch="relative_final")'),
    ]),
    ("Rhythm", [
        ("Which books write the music measured, which in free meter, and how dense are their rhythms?",
         'rhythm_profile(group_by=["book"])'),
    ]),
    ("Ornament and performance signs", [
        ("How many ornaments does each book write, radif signs against Western marks?",
         'query(group_by=["book"], metrics=["signs_per_100_notes", "radif_signs", "western_signs", "unexplained_signs"])'),
        ("Do later editions write more ornaments? Do instruments differ?",
         'query(group_by=["year"], metrics=["signs_per_100_notes"]); query(group_by=["instrument"], metrics=[...])'),
        ("Which notes carry which ornaments?", 'sign_profile(by_pitch=true, pitch="relative_final"); pitch_signs(...)'),
        ("What kind of note gets a tekiyeh (or riz, naleh ...): how long, approached how, where in the piece?",
         'sign_context("tekiyeh", group_by=["book"])'),
        ("Which signs go together, and what are the plectrum (rast/chap) patterns?", 'sign_pairs(group_by=["instrument"])'),
        ("What sets one transcriber's notation apart?", 'contrast(a={"book": B}, b={"exclude_books": [B]}, what="signs")'),
        ("Which books use signs no preface explains?", 'values("sign", filters=...) (family "unexplained")'),
    ]),
]


@mcp.tool(annotations=READ)
def research_questions() -> dict:
    """Research questions this corpus can answer, each with the tool calls that answer it (M a dastgah, G a gusheh,
    B a book: check names with values()). Answered here, without calling the server."""
    return {"questions": [{"topic": t, "question": q, "recipe": r} for t, qs in QUESTIONS for q, r in qs]}


@mcp.resource("radif://questions")
def questions_resource() -> str:
    """Research questions and the tool calls that answer them."""
    return "\n".join(f"## {t}\n" + "\n".join(f"- {q}\n  {r}" for q, r in qs) for t, qs in QUESTIONS)


@mcp.prompt()
def ask_radif(question: str) -> str:
    """Answer a musicological question about the radif from the corpus."""
    return (f"Answer this question about the radif from the radif corpus: {question}\n\n"
            "Call about() first, check names with values(), prefer grouped calls, and in the answer say which books and "
            "how many (proofread) pieces it rests on, with places for anything a reader should check.")


def main():
    if "--http" in sys.argv:
        mcp.run("streamable-http", host="127.0.0.1", port=8766)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
