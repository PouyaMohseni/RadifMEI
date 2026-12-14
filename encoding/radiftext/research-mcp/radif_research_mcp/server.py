"""The radif research MCP server: an agent's way to ask the radif corpus questions.

Every tool sends the question to the radif server's research API, which answers it there with counts, shares and
places (book, gusheh, page, system). The transcriptions themselves never leave the server: no tool returns a piece's
text or its notes in order. Calls are limited per minute and per day by the research token.

Run: RADIF_RESEARCH_TOKEN=<token> python -m radif_research_mcp        (stdio; --http for streamable HTTP on :8766)
Hosted: python -m radif_research_mcp --hosted   (streamable HTTP on 0.0.0.0:8766/mcp for many people at once: each
request brings its own research token as "Authorization: Bearer <token>"; no token is kept in the server)
A research token is made by a signed-in person in the radif editor (Research token) or with POST /api/research/tokens.
"""
import contextvars
import logging
import os
import sys
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

API = os.environ.get("RADIF_API", "https://radif.music/api").rstrip("/")

INSTRUCTIONS = """The radif corpus: printed radifs of Iranian music (dozens of editions for tar, setar,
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
(where a melody occurs: places only), find_signs (where signs follow one another: tekiyeh then riz), find_rhythm
(where a rhythm occurs: 8 16 16 4), find_text (where words of a poem are sung or printed, Persian or Latin), poem_lines
(the corpus's poems indexed: the lines that have some words, each with the books and gushehs it is in), compare
(one gusheh across books).

The lego tools combine with everything else. A note filter, notes={feature: value(s)}, picks notes by what they are
(pitch, degree from the ending note, note value, length against the piece's median), how they move (interval_in,
interval_out, contour_in, contour_out), what they carry (sign, sign_family, signed, prev_sign, next_sign) and where
they are (position in the piece, line_place in the printed line, register). note_table counts notes over one or two
of those features (a cross-table with lift: is the tekiyeh written on notes approached from above more than chance?);
query, correlate and difference take the same note filter. pivot lays any metric out as a table (gushehs by books);
correlate tests whether two measures go together (year and ornament rate, by book); difference tests whether a
measure differs between two selections, each piece counted once (p, 95% interval, effect size); transitions says
which note follows which; name_variants finds one gusheh under different spellings and scripts (Mokhalef, مخالف),
whose names can then go together in a gushehs filter. Books spell gushehs differently (and some in Persian script),
so to count a gusheh across books group by gusheh_merged (one row per gusheh, its spellings merged by their
consonants) or filter with gusheh_like. batch asks up to ten questions in one request.

Filters (any tool): book/books, mode/modes (dastgah or avaz), gusheh/gushehs, instrument, school, transcriber,
narration (the master whose radif a book gives: Mirza Abdollah, Abdollah Davami, Mirza Hossein Qoli ...; a teacher's
own method is named by its narrator), kind (dastgah or avaz), gusheh_like (a gusheh under all its spellings and scripts: "Mokhalef" also finds مخالف and Moxālef),
year_min, year_max, proofread_only, measured (measured or free), exclude_books, exclude_gushehs (exact names). Names are matched without accents or case (daramad finds Darāmad); every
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
- Prefer one grouped call to many single ones: calls are limited per minute and per day.
- A difference or a correlation is evidence, not proof: report its p and effect size, and the number of pieces and
  books; many pieces from one book are not independent witnesses."""

HOSTED = "--hosted" in sys.argv
_request_token: contextvars.ContextVar[str] = contextvars.ContextVar("radif_request_token", default="")
logging.getLogger("httpx").setLevel(logging.WARNING)
_http = httpx.Client(timeout=120, follow_redirects=True)


class RadifTokens:
    """For --hosted: a request's bearer token is good if the radif server says whose it is (/research/whoami): a
    research token made in the editor, or an app's access token given by signing in (OAuth). Answers are kept a
    minute, so a disconnected app stops within a minute."""

    def __init__(self):
        self._seen: dict[str, tuple[float, Any]] = {}
        self._client = httpx.AsyncClient(timeout=20)

    async def verify_token(self, token: str):
        import hashlib
        import time
        from mcp.server.auth.provider import AccessToken
        key, now = hashlib.sha256(token.encode()).hexdigest(), time.time()
        hit = self._seen.get(key)
        if hit and hit[0] > now:
            return hit[1]
        try:
            r = await self._client.get(f"{API}/research/whoami", headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError:
            return None
        out = None
        if r.status_code == 200:
            d = r.json()
            out = AccessToken(token=token, client_id=d.get("client") or "research-token", scopes=["research"],
                              expires_at=d.get("expires_at"), subject=str(d.get("user")))
        if len(self._seen) > 5000:
            self._seen.clear()
        self._seen[key] = (now + (60 if out else 10), out)
        return out


def _auth():
    """Sign-in for the hosted server: the protected-resource metadata points apps to the radif site, where a person
    signs in and approves; tokens are checked by RadifTokens."""
    if not HOSTED:
        return {}
    from mcp.server.auth.settings import AuthSettings
    issuer = os.environ.get("MCP_ISSUER", "https://radif.simssa.ca").rstrip("/")
    return {"token_verifier": RadifTokens(),
            "auth": AuthSettings(issuer_url=issuer, resource_server_url=os.environ.get("MCP_RESOURCE", issuer + "/mcp"),
                                 required_scopes=["research"], validate_token_resource=False,
                                 service_documentation_url=issuer + "/RESEARCH.md")}


mcp = MCPServer("radif-research", instructions=INSTRUCTIONS, version="0.3", **_auth())
READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)


def _token():
    if HOSTED:  # the caller's own token, from its request; never one from the environment
        t = _request_token.get()
        if not t:
            raise RuntimeError("No token: connect by signing in (OAuth), or send a research token as the header "
                               "\"Authorization: Bearer <token>\" (make one in the radif editor: Research access).")
        return t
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

    field: book, year, instrument, school, transcriber, narration, mode (dastgah or avaz), kind, gusheh (with the modes it is in),
    gusheh_merged (gushehs with their spellings across books and scripts merged, with the spellings), proofread, measured,
    sign (every sign written: its family radif / western / unexplained, its type, how often, in how many pieces), or
    pitch (every spelled pitch, with its number of notes).
    filters: e.g. {"book": "Talai 1995"} or {"mode": "Shur"}: how many gushehs Shur has in Talai's book is
    values("gusheh", {"book": "Talai", "mode": "Shur"})."""
    return _ask("values", field=field, filters=filters, limit=limit)


@mcp.tool(annotations=READ)
def query(filters: dict | None = None, group_by: list[str] | None = None, metrics: list[str] | None = None,
          sort: str | None = None, limit: int = 50, notes: dict | None = None) -> dict:
    """Count and compare anything per piece, grouped as you like: the general question tool.

    group_by: up to three of book, year, instrument, school, transcriber, narration, mode, kind, gusheh, gusheh_merged (one row per gusheh
    across its spellings and scripts), proofread, measured, piece.
    metrics: pieces, gushehs, modes, books, notes, grace_notes, length_beats, systems, timed_pieces, signs,
    radif_signs, western_signs, unexplained_signs, signs_per_100_notes, signed_notes_share, range_quarter_tones,
    lowest, highest, final_notes (the commonest ending notes), proofread_pieces; and sign:<name> (times written) or
    sign_rate:<name> (per 100 notes), e.g. sign:riz, sign_rate:tekiyeh, sign:staccato. Per-piece measures (the
    group's mean): year, peak_position, first_degree, mean_degree, pitch_classes, koron_share, sori_share, step_share,
    leap_share, repeat_share, notes_per_beat, grace_share, distinct_signs. With a note filter (notes, as in
    note_table): matching_notes and matching_share.
    sort: a metric or field, "-" first for largest first (e.g. "-signs_per_100_notes").
    Examples: gushehs per dastgah in each book: group_by=["book", "mode"], metrics=["gushehs"]; which instrument's
    books write the most riz: group_by=["instrument"], metrics=["sign_rate:riz"], sort="-sign_rate:riz"."""
    return _ask("query", filters=filters, group_by=group_by, metrics=metrics, sort=sort, limit=limit, notes=notes)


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
                merge_repeats: bool = False, limit: int = 200, group_by: list[str] | None = None) -> dict:
    """Where a melody occurs (3 to 16 notes): as notes ("D5 C5 Bk4 A4"), intervals in quarter tones ("-4 -3 -4") or a
    contour ("d d d u"). match: exact, close (within a quarter tone), or transposed (the notes' intervals at any
    pitch). Gives the number of matches, the gushehs they are in, and their places (book, gusheh, page, system; limit:
    how many places, up to 20,000); never the surrounding notes. group_by (e.g. ["mode"]): how often it occurs in each group, per 1,000 notes, and in how
    many pieces: is the figure a dastgah's own or shared?"""
    return _ask("find_melody", query=query, filters=filters, match=match, ignore_grace=ignore_grace,
                merge_repeats=merge_repeats, limit=limit, group_by=group_by)


@mcp.tool(annotations=READ)
def find_signs(query: str, filters: dict | None = None, ignore_grace: bool = True, limit: int = 200,
               group_by: list[str] | None = None) -> dict:
    """Where notes in a row carry these signs (ornaments, strokes, marks): one word per note, a sign's name as
    values("sign") gives it (tekiyeh, riz, rast, chap, dorrab, naleh, staccato, trill ...), names joined by | for either
    (riz|dorrab), * any note, - a note with no sign. "tekiyeh * riz": a tekiyeh, any note, a riz; "rast chap rast chap":
    a plectrum pattern. Gives the number of matches, the gushehs they are in and their places; group_by: how often
    per 1,000 notes in each group."""
    return _ask("find_signs", query=query, filters=filters, ignore_grace=ignore_grace, limit=limit, group_by=group_by)


@mcp.tool(annotations=READ)
def find_rhythm(query: str, filters: dict | None = None, limit: int = 200, group_by: list[str] | None = None) -> dict:
    """Where a rhythm occurs (2 to 16 notes, grace notes left out): note values as numbers (4 a quarter, 8 an eighth,
    16 a 16th, 2 a half, 1 a whole; a dot after one dots it: "8. 16 4") or words (quarter eighth eighth), * any value.
    Written lengths: a tuplet's notes match only *. Places only, as find_melody; group_by: how often per group."""
    return _ask("find_rhythm", query=query, filters=filters, limit=limit, group_by=group_by)


@mcp.tool(annotations=READ)
def find_text(query: str, filters: dict | None = None, where: str = "both", limit: int = 200,
              group_by: list[str] | None = None) -> dict:
    """Where words of a poem are: sung under the notes (the syllables as the book writes them, Persian script or Latin
    transliteration; a word's syllables are joined, so "beruye" finds be-rū-ye) or printed as a line of the poem under
    the music. where: sung, poem or both. Accents, spaces and Persian letter forms (ي ی, ك ک) do not matter. Places
    only (book, gusheh, page, system), each with in: sung or poem; group_by: how often per group."""
    return _ask("find_text", query=query, filters=filters, where=where, limit=limit, group_by=group_by)


@mcp.tool(annotations=READ)
def poem_lines(query: str | None = None, filters: dict | None = None, where: str = "both", limit: int = 20) -> dict:
    """The poems of the corpus, indexed: lines printed under the music and lines sung under the notes (a word's
    syllables joined: na-zar is nazar), the same line in several pieces counted once, each with how many books and
    pieces have it, their poets where the pieces name one, and the gushehs it is in (book, dastgah or avaz, gusheh,
    page). query: a few letters or words (Persian or Latin, accents and spaces aside): the lines that have it, those
    that begin with it first; without a query, the lines in the most books. where: sung, poem or both. Then
    find_text(line) gives every place the line is. E.g. which verses several avazes share: poem_lines(limit=50);
    what is sung in Dashti: poem_lines(filters={"mode": "Dashti"})."""
    return _ask("poem_lines", query=query, filters=filters, where=where, limit=limit)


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


@mcp.tool(annotations=READ)
def note_table(by: list[str], filters: dict | None = None, notes: dict | None = None, group_by: list[str] | None = None,
               top: int = 20) -> dict:
    """The general question about notes. Counts the notes that pass `notes` over one note feature (each value's notes
    and share) or two (a cross-table: counts, row shares, and lift, how many times more often the pair occurs than
    if the features were unrelated, above 1 = drawn together; Cramér's V for the link's strength).

    Note features: pitch (Bk4), pitch_class (Bk), degree (quarter tones from the piece's ending note: +0, +7, -4),
    value (quarter, dotted eighth ...), length_rel (shorter, same, longer than the piece's median note), interval_in /
    interval_out (quarter tones, start / end), step_in / step_out (named: down whole tone), contour_in / contour_out
    (up, down, same), sign (riz, tekiyeh, rast ...; none), sign_family (radif, western, unexplained; none), signed
    (yes, no), prev_sign / next_sign (the signs on the note before / after), position (1/5 to 5/5 of the piece),
    line_place (first, middle, last, only in the printed line), register (low, middle, high third of the piece's range).
    notes: the same features as a filter, {"sign": "tekiyeh"} or {"degree": ["+0", "+7"], "contour_in": "down"}, and
    min_beats / max_beats. A note with two signs counts under each; in a cross-table a cell found in one piece only goes
    into "other". Grace notes are left out.
    Examples: is the tekiyeh written on notes approached from above? by=["contour_in"], notes={"sign": "tekiyeh"}
    (against by=["contour_in"] with no filter); which degrees attract ornaments in Segah? by=["degree", "signed"],
    filters={"mode": "Segah"}; stroke patterns: by=["sign", "next_sign"], notes={"sign": ["rast", "chap"]}."""
    return _ask("note_table", by=by, filters=filters, notes=notes, group_by=group_by, top=top)


@mcp.tool(annotations=READ)
def pivot(rows: str = "gusheh", cols: str = "book", metric: str = "pieces", filters: dict | None = None,
          notes: dict | None = None, limit: int = 60) -> dict:
    """Any query metric as a table, one field down (rows) and one across (cols), blank where a pair has no pieces.
    Fields: book, year, instrument, school, transcriber, narration, mode, kind, gusheh, proofread, measured. Examples: which gushehs each book
    has (filters={"mode": "Shur"}); whether a book's ornament rate holds across dastgahs (rows="book", cols="mode",
    metric="signs_per_100_notes"); how microtonal each dastgah is in each book (rows="mode", metric="koron_share")."""
    return _ask("pivot", rows=rows, cols=cols, metric=metric, filters=filters, notes=notes, limit=limit)


@mcp.tool(annotations=READ)
def correlate(x: str, y: str, filters: dict | None = None, by: list[str] | None = None, notes: dict | None = None) -> dict:
    """Whether two measures go together: Pearson's r, Spearman's rho with a permutation p, and the slope; over pieces
    (by omitted) or over groups (by=["book"], each group's value as query gives it), with the points (groups) or the
    pieces at either end. Measures: any query metric that is a number (notes, length_beats, signs_per_100_notes,
    sign_rate:riz, year, peak_position, pitch_classes, leap_share, koron_share ...). Examples: did ornament notation
    grow over the century? x="year", y="signs_per_100_notes", by=["book"]; do longer gushehs use more pitch classes?
    x="length_beats", y="pitch_classes"."""
    return _ask("correlate", x=x, y=y, filters=filters, by=by, notes=notes)


@mcp.tool(annotations=READ)
def difference(a: dict, b: dict, metric: str, notes: dict | None = None) -> dict:
    """Whether a measure differs between two selections (two filters), each piece counted once: each side's mean,
    median and spread, the difference with a 95% bootstrap interval, a permutation p, Cliff's delta (-1 to 1), and
    the pooled value of each side. Examples: do setar books write more riz than tar books? a={"instrument": "setar"},
    b={"instrument": "tar"}, metric="sign_rate:riz"; are measured pieces denser? a={"measured": "measured"},
    b={"measured": "free"}, metric="notes_per_beat"."""
    return _ask("difference", a=a, b=b, metric=metric, notes=notes)


@mcp.tool(annotations=READ)
def transitions(filters: dict | None = None, group_by: list[str] | None = None, pitch: str = "degree", top: int = 12) -> dict:
    """Which note follows which: for each common note, the notes the melody moves to next (shares) and how often it
    stays, and the notes most arrived at (the mode's points of rest). pitch: degree (quarter tones from each piece's
    ending note, to put books in different keys together), pitch_class or pitch. Only moves found in two or more
    pieces are counted."""
    return _ask("transitions", filters=filters, group_by=group_by, pitch=pitch, top=top)


@mcp.tool(annotations=READ)
def name_variants(field: str = "gusheh", name: str | None = None, filters: dict | None = None, min_score: float = 0.75,
                  limit: int = 40) -> dict:
    """One name under different spellings: in Latin letters (Zabol, Zâbol, Zābol) or across Persian and Latin script,
    by consonants (Mokhalef, Moxālef, مخالف). With name: the closest values of the field (gusheh, mode, book,
    instrument, school). Without: pairs of similar values (gushehs within one dastgah), those never in the same book
    first. Put the spellings of one gusheh together in a filter, {"gushehs": [...]}, to count it across books. A match
    by consonants is a lead to check (Hazin and Hozzan share theirs)."""
    return _ask("name_variants", field=field, name=name, filters=filters, min_score=min_score, limit=limit)


SITE = os.environ.get("RADIF_SITE", API[:-4] if API.endswith("/api") else API).rstrip("/")
if SITE.startswith("http://radif-server"):  # inside the cluster: links are for people, at the public address
    SITE = os.environ.get("MCP_ISSUER", "https://radif.simssa.ca").rstrip("/")


@mcp.tool(annotations=READ)
def pieces(filters: dict | None = None, limit: int = 50, offset: int = 0) -> dict:
    """The pieces a filter keeps, one row each: id, title, book, dastgah (mode), gusheh, number, page and pages, whether
    proofread, how many notes and systems, and a link to read and hear it on the site if it is public. Never the text
    itself. Use it to point a reader at the music behind an answer (limit up to 200; offset to page on)."""
    out = _ask("pieces", filters=filters, limit=limit, offset=offset)
    for p in out.get("pieces", []) if isinstance(out, dict) else []:
        if p.get("url"):
            p["url"] = SITE + p["url"]
    return out


@mcp.tool(annotations=READ)
def batch(calls: list[dict]) -> dict:
    """Up to ten questions in one request: calls=[{"tool": "query", "args": {...}}, {"tool": "note_table", "args":
    {...}}]; each counts against the limits as one call. Each answer (or its error) comes back in order."""
    return _call("POST", "research/batch", {"calls": calls})


QUESTIONS = [
    ("Canon and structure", [
        ("Which gushehs of a dastgah are in every book (the core) and which in one or two only?",
         'query(filters={"mode": M}, group_by=["gusheh_merged"], metrics=["books", "pieces"], sort="-books")'),
        ("How many gushehs does each dastgah have in each book?",
         'query(group_by=["book", "mode"], metrics=["gushehs"])'),
        ("Do the books put a dastgah's gushehs in the same order?", "gusheh_order(M)"),
        ("Which gushehs are long or short, and does a gusheh's length vary much between editions?",
         'query(filters={"gusheh_like": G}, group_by=["book"], metrics=["notes", "length_beats", "systems"])'),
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
         'similarity(filters={"mode": M, "book": B}, group_by=["gusheh"], feature="motifs")'),
        ("Where does a melody occur, in which gushehs and books?", 'find_melody("D5 C5 Bk4 A4", match="transposed")'),
        ("How does a gusheh move: by step or leap, up or down, with which intervals?",
         'interval_profile(filters={"gusheh": G}, group_by=["book"])'),
        ("How does a gusheh unfold in time (its seyir)?", 'seyir(filters={"gusheh": G}, pitch="relative_final")'),
    ]),
    ("Rhythm", [
        ("Which books write the music measured, which in free meter, and how dense are their rhythms?",
         'rhythm_profile(group_by=["book"])'),
        ("Where does a rhythmic figure (a dotted eighth and a 16th before a quarter) occur, and in which dastgahs?",
         'find_rhythm("8. 16 4", group_by=["mode"])'),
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
        ("Where do two ornaments follow each other (a tekiyeh, then a riz), and in which books most?",
         'find_signs("tekiyeh * riz", group_by=["book"])'),
    ]),
    ("Poems and lineage", [
        ("Where is a line of a poem sung, or printed under the music, and in which avazes?",
         'find_text("ey sarv-e nāz", group_by=["mode"]); find_text("حیرت", where="poem")'),
        ("Do the books of one master's radif (narration) agree more with each other than with the others?",
         'query(group_by=["narration", "book"], metrics=["signs_per_100_notes", "range_quarter_tones"]); '
         'contrast(a={"narration": "Mirza Abdollah"}, b={"narration": "Abdollah Davami"}, what="intervals")'),
        ("Does one transcriber notate the same way across the radifs he transcribed?",
         'query(filters={"transcriber": T}, group_by=["book"], metrics=["signs_per_100_notes"])'),
    ]),
    ("Names and canon (lego)", [
        ("Which gushehs are one gusheh under different spellings or scripts across the books?",
         'values("gusheh_merged", filters={"mode": M}); name_variants("gusheh", filters={"mode": M}) for near misses'),
        ("Which gushehs does each book have, side by side?", 'pivot(rows="gusheh_merged", cols="book", filters={"mode": M})'),
        ("How many gushehs does each book give each dastgah, and which books leave a dastgah out?",
         'pivot(rows="mode", cols="book", metric="gushehs")'),
    ]),
    ("Where ornaments go (lego)", [
        ("Are ornaments written on the ending note and the shahed more than chance?",
         'note_table(by=["degree", "signed"], filters={"mode": M}) (lift above 1 on signed=yes)'),
        ("Is the tekiyeh written on notes approached from above, and does it differ by instrument?",
         'note_table(by=["contour_in"], notes={"sign": "tekiyeh"}, group_by=["instrument"]) against '
         'note_table(by=["contour_in"], group_by=["instrument"])'),
        ("Do long notes attract ornaments?", 'note_table(by=["length_rel", "sign"])'),
        ("Are ornaments written at the start or the end of printed lines (phrases)?", 'note_table(by=["line_place", "sign"])'),
        ("Do ornaments gather in the high register, towards the owj?", 'note_table(by=["register", "signed"], group_by=["mode"])'),
        ("Does ornament density rise or fall through a gusheh?", 'note_table(by=["position", "signed"], group_by=["book"])'),
        ("Which signs follow which (stroke patterns, riz then tekiyeh)?",
         'note_table(by=["sign", "next_sign"], filters={"instrument": "tar"})'),
        ("On which note values is the riz written, on each instrument?",
         'note_table(by=["value"], notes={"sign": "riz"}, group_by=["instrument"])'),
    ]),
    ("Transcriber or repertoire (lego)", [
        ("Is a book's ornament rate its transcriber's habit (the same in every dastgah) or the repertoire's (it changes "
         "with the dastgah)?", 'pivot(rows="book", cols="mode", metric="signs_per_100_notes")'),
        ("Do two books really differ on a sign, given how much pieces vary?",
         'difference(a={"book": A}, b={"book": B}, metric="sign_rate:tekiyeh")'),
        ("Do setar books write more riz than tar books?",
         'difference(a={"instrument": "setar"}, b={"instrument": "tar"}, metric="sign_rate:riz")'),
        ("Did ornament notation grow over the twentieth century?",
         'correlate(x="year", y="signs_per_100_notes", by=["book"])'),
        ("Are measured pieces (reng, chaharmezrab) ornamented differently from free ones?",
         'difference(a={"measured": "measured"}, b={"measured": "free"}, metric="signs_per_100_notes"); '
         'note_table(by=["sign"], group_by=["measured"])'),
    ]),
    ("Mode and melody (lego)", [
        ("Which notes does the melody gravitate to in a dastgah, and from where?", 'transitions(filters={"mode": M})'),
        ("Do the books agree on how a dastgah moves between its notes?", 'transitions(filters={"mode": M}, group_by=["book"])'),
        ("Is a gusheh's shahed approached from above or below?",
         'note_table(by=["contour_in"], notes={"degree": D}, filters={"mode": M, "gusheh": G})'),
        ("Where does a gusheh reach its highest note: early or late?",
         'query(filters={"mode": M}, group_by=["gusheh"], metrics=["peak_position", "pieces"])'),
        ("Does a gusheh start on its ending note, above or below it?",
         'query(group_by=["mode"], metrics=["first_degree", "mean_degree"])'),
        ("Do longer gushehs use more pitch classes (do they modulate)?", 'correlate(x="length_beats", y="pitch_classes")'),
        ("How microtonal is each dastgah, and do the books agree?", 'pivot(rows="mode", cols="book", metric="koron_share")'),
        ("Is a melodic figure one dastgah's own or shared?", 'find_melody(Q, match="transposed", group_by=["mode"])'),
        ("Which gushehs move by leap rather than step?",
         'query(filters={"mode": M}, group_by=["gusheh"], metrics=["leap_share"], sort="-leap_share")'),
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


def _doc(name: str) -> str:
    out = _call("GET", f"research/docs/{name}")
    return out.get("text") or f"(not available: {out.get('error', out)})"


@mcp.resource("radif://docs", mime_type="application/json")
def docs_resource() -> dict:
    """The documents to read beside the tools: the research guide, the taxonomy of signs, general notation, and each
    book's own sign guide (radif://guide/<book>)."""
    return _call("GET", "research/docs")


@mcp.resource("radif://docs/research", mime_type="text/markdown")
def research_doc() -> str:
    """How to use the research API: its tools, filters and limits."""
    return _doc("research")


@mcp.resource("radif://docs/taxonomy", mime_type="application/xml")
def taxonomy_doc() -> str:
    """The radif taxonomy (MEI classDecls): every sign of the note-level grammar (ornaments, strokes, accidentals),
    with what it means. Use it to know what a sign name in an answer stands for."""
    return _doc("taxonomy")


@mcp.resource("radif://docs/notation", mime_type="text/markdown")
def notation_doc() -> str:
    """General notation read in every book: repeats, endings, 8va, boxes and the like."""
    return _doc("notation")


@mcp.resource("radif://guide/{book}", mime_type="text/markdown")
def book_guide(book: str) -> str:
    """How one book writes its signs (its own sign guide), by key: payvar-1996, during-2006, hedayat-2013 ... (the
    list is in radif://docs)."""
    return _doc(f"guide/{book}")


@mcp.prompt()
def compare_gusheh(gusheh: str) -> str:
    """Compare one gusheh across the books that have it."""
    return (f"Compare the gusheh {gusheh!r} across the radif books that have it.\n\n"
            f"1. name_variants(field='gusheh', name={gusheh!r}) to find its spellings; put them in a gushehs filter.\n"
            "2. compare(gusheh=...) and pitch_profile(group_by=['book'], pitch='relative_final') for the notes each book "
            "dwells on; seyir(group_by=['book']) for its path; endings(group_by=['book']) for how it closes.\n"
            "3. sign_profile(group_by=['book']) as rates per 100 notes for its ornaments.\n"
            "4. pieces(...) for the pieces behind it, with links.\n"
            "Say how many pieces from how many books, and how many are proofread; give places to check.")


@mcp.prompt()
def book_ornaments(book: str) -> str:
    """A book's ornament profile against the other books."""
    return (f"Describe how the book {book!r} writes ornaments, against the other books.\n\n"
            "Read its sign guide (radif://guide/<its key>, listed in radif://docs) and the taxonomy for what each sign "
            f"means. Then sign_profile(filters={{'book': {book!r}}}, by_pitch=true), query(group_by=['book'], "
            "metrics=['signs_per_100_notes']) for where it stands, and sign_context for its commonest sign. Compare rates, "
            "not raw counts; say how many of its pieces are proofread.")


@mcp.prompt()
def dastgah_seyir(mode: str) -> str:
    """The path (seyir) of a dastgah or avaz, and how the books agree on it."""
    return (f"Describe the seyir of {mode!r}: which notes it rises to and rests on, gusheh by gusheh.\n\n"
            f"gusheh_order(mode={mode!r}) and dastgah_path(mode={mode!r}) for the order of gushehs in each book; "
            f"seyir(filters={{'mode': {mode!r}}}, group_by=['book'], pitch='relative_final'); pitch_set and endings for "
            "its notes and cadences. Note where books disagree, and give places.")


@mcp.prompt()
def ask_radif(question: str) -> str:
    """Answer a musicological question about the radif from the corpus."""
    return (f"Answer this question about the radif from the radif corpus: {question}\n\n"
            "Call about() first, check names with values(), prefer grouped calls, and in the answer say which books and "
            "how many (proofread) pieces it rests on, with places for anything a reader should check.")


class _BearerToken:
    """ASGI middleware for --hosted: the request's bearer token, for the tools this request runs."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        auth = dict(scope.get("headers") or []).get(b"authorization", b"").decode("latin-1").strip()
        reset = _request_token.set(auth[7:].strip() if auth[:7].lower() == "bearer " else "")
        try:
            await self.app(scope, receive, send)
        finally:
            _request_token.reset(reset)


def hosted_app():
    """The hosted server: stateless streamable HTTP at /mcp (each request stands alone, so any replica answers it)."""
    from mcp.server.transport_security import TransportSecuritySettings
    hosts = [h.strip() for h in os.environ.get("MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]
    sec = TransportSecuritySettings(enable_dns_rebinding_protection=bool(hosts), allowed_hosts=hosts,
                                    allowed_origins=[f"https://{h}" for h in hosts])
    return _BearerToken(mcp.streamable_http_app(stateless_http=True, json_response=True, transport_security=sec))


def main():
    if HOSTED:
        import uvicorn
        uvicorn.run(hosted_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8766")), log_level="warning",
                    proxy_headers=True, forwarded_allow_ips="*")
    elif "--http" in sys.argv:
        mcp.run("streamable-http", host="127.0.0.1", port=8766)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
