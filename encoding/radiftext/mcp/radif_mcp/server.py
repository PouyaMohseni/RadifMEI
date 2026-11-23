"""The radif MCP server: what an agent proofreading radif pieces needs, in one place.

Pieces (with the agent's own account): list them, read one, look at its page, its staves, one system alone or its
clef and key, check a text, save a correction. Knowledge (no account needed): each book's signs (meaning, the user's
example, how RadifText writes it), searching signs by meaning or shape, each book's reading guide, the lessons learned
from proofreading, and RadifText itself.

Run: RADIF_TOKEN=<token> python -m radif_mcp            (stdio; --http for streamable HTTP on :8765)
"""
import json
import sys
import time

from mcp.server.mcpserver import Image, MCPServer
from mcp.types import ToolAnnotations

from . import encoding, knowledge
from .api import ApiError, Radif, page_urls
from .pages import Page, png

INSTRUCTIONS = """Radif transcriptions (RadifText) to proofread against the scanned book pages: the text should say
exactly what the page prints.

What is here: your pieces (list_pieces, get_piece); the page (get_page_image), every staff's position
(get_staff_lines), one system alone beside its text line (get_system), a system's clef and key enlarged
(get_key_strip); RadifText checking (check_radiftext) and its reference (radiftext_reference); each book's signs
with their meaning, the owner's example crop and their RadifText (get_conventions, search_conventions by meaning or
shape, get_sign_example; get_sign_sheet: all of a book's example crops in one picture, each with its meaning and
RadifText); each book's guide and the notation every book shares (get_book_guide); the lessons from
proofreading so far, general and per book (get_learned); saving one system or the whole text (replace_system,
save_piece).

The rules: change only what the page shows differently; where unsure, keep the text and say so in a proof note;
save with the base_version you read and a short note of what you changed; others' proof notes are kept (yours are
added). A save that would not convert, or that comes after someone else's, is refused."""

mcp = MCPServer("radif", instructions=INSTRUCTIONS, version="1.0")
_api = Radif()
_pieces: dict[str, tuple[float, dict]] = {}
_pages: dict[str, Page] = {}
READ = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


def _piece(pid: str, fresh: bool = False) -> dict:
    hit = _pieces.get(pid)
    if hit and not fresh and time.time() - hit[0] < 60:
        return hit[1]
    p = _api.piece(pid)
    _pieces[pid] = (time.time(), p)
    return p


def _page(url: str) -> Page:
    if url not in _pages:
        _pages[url] = Page(_api.image(url))
    return _pages[url]


def _layout(pid: str) -> list[dict]:
    """Every system on the piece's page images, numbered through the piece: {system, image, on_page}."""
    out = []
    for i, u in enumerate(page_urls(_piece(pid)), 1):
        for k in range(len(_page(u).staves)):
            out.append({"system": len(out) + 1, "image": i, "on_page": k + 1, "url": u})
    return out


def _book(p: dict) -> str:
    return encoding.headers(p.get("rt") or "").get("book", "")


def _err(e: Exception) -> str:
    return f"Error: {e}"


# ================================================================ pieces
@mcp.tool(annotations=READ)
def whoami() -> dict:
    """The account this server acts as (the agent's own), and whether its token works."""
    try:
        return _api.me()
    except ApiError as e:
        return {"error": str(e)}


@mcp.tool(annotations=READ)
def list_pieces(todo_only: bool = True) -> list[dict] | str:
    """The pieces assigned to this agent (todo_only: those not proofread yet): id, title, status, version."""
    try:
        return [{"id": p["id"], "title": p.get("title"), "folder": p.get("folder"), "status": p.get("status"),
                 "proofread": (p.get("proof") or {}).get("proofread"), "version": p.get("version")}
                for p in _api.pieces(todo_only)]
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def get_piece(piece_id: str) -> dict | str:
    """One piece: its headers, base_version (send it back when saving), its systems (each music line numbered, with the
    clef and key in force), the proof notes, its book and page images. Systems are numbered from 1 through the piece,
    in the order of the page images."""
    try:
        p = _piece(piece_id, fresh=True)
    except ApiError as e:
        return _err(e)
    rt = p.get("rt") or ""
    sy = encoding.systems(rt)
    book = _book(p)
    try:
        ed = knowledge.resolve(book) if book else ""
    except KeyError:
        ed = ""
    proof = p.get("proof") or {}
    return {"id": p["id"], "title": p.get("title"), "base_version": p.get("version"), "editable": p.get("editable"),
            "book": book, "edition": ed, "headers": encoding.headers(rt), "systems": [{k: s[k] for k in ("system", "text", "clef", "key", "page")} for s in sy],
            "page_images": len(page_urls(p)), "proof_note": proof.get("note") or "", "transcriber": proof.get("transcriber") or "",
            "proofread": proof.get("proofread"), "next": "get_system(piece_id, 1) shows system 1 beside its text; "
            "get_book_guide(edition) and get_conventions(edition) explain the book's signs."}


@mcp.tool(annotations=READ, structured_output=False)  # an image and a text, not JSON
def get_page_image(piece_id: str, image: int = 1, max_width: int = 1600) -> list | str:
    """The whole scanned page image (image: 1 for the first of the piece's page images), scaled to max_width."""
    try:
        urls = page_urls(_piece(piece_id))
        if not 1 <= image <= len(urls):
            return f"The piece has {len(urls)} page image(s)."
        pg = _page(urls[image - 1])
        return [Image(data=png(pg.im, max_width), format="png"),
                f"Page image {image} of {len(urls)}: {len(pg.staves)} systems on it (straightened by {pg.angle:.1f}°)."]
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def get_staff_lines(piece_id: str) -> dict | str:
    """Where every staff is on the piece's page images: per system, the y of its five lines, the line spacing and the x
    where the staff (its clef) begins, in the image's own pixels; and whether the count matches the text's systems."""
    try:
        p = _piece(piece_id)
        out, n = [], 0
        for i, u in enumerate(page_urls(p), 1):
            pg = _page(u)
            for d in pg.describe():
                n += 1
                out.append(dict(system=n, image=i, **d))
        text_n = len(encoding.systems(p.get("rt") or ""))
        return {"systems": out, "systems_found": n, "systems_in_text": text_n,
                "matches": n == text_n, "note": "" if n == text_n else "The page and the text count systems differently: compare by eye (get_page_image)."}
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ, structured_output=False)  # an image and a text, not JSON
def get_system(piece_id: str, system: int, max_width: int = 1800, blank_neighbours: bool = True) -> list | str:
    """One printed system alone (the neighbouring staves' notes and signs painted over: blank_neighbours=False keeps
    them) beside its RadifText line, the clef and key in force and the book. The main tool for proofreading."""
    try:
        p = _piece(piece_id)
        lay = _layout(piece_id)
        if not 1 <= system <= len(lay):
            return f"The page images hold {len(lay)} systems."
        s = lay[system - 1]
        im = _page(s["url"]).system(s["on_page"] - 1, blank_neighbours)
        sy = encoding.systems(p.get("rt") or "")
        line = sy[system - 1] if system <= len(sy) else None
        text = (f"System {system} of {len(lay)} (page image {s['image']}, system {s['on_page']} on it). Book: {_book(p)}.\n"
                + (f"clef: {line['clef']}   key: {line['key']}\nRadifText line {line['line_number']}:\n{line['text']}"
                   if line else f"The text has only {len(sy)} systems: this one has no line."))
        return [Image(data=png(im, max_width), format="png"), text]
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ, structured_output=False)  # an image and a text, not JSON
def get_key_strip(piece_id: str, system: int) -> list | str:
    """The start of a system, enlarged: its clef, key signature (and time signature), to read each sign's line or space."""
    try:
        lay = _layout(piece_id)
        if not 1 <= system <= len(lay):
            return f"The page images hold {len(lay)} systems."
        s = lay[system - 1]
        strip = _page(s["url"]).key_strip(s["on_page"] - 1)
        strip = strip.resize((strip.width * 2, strip.height * 2))
        return [Image(data=png(strip), format="png"),
                "Count the signs between the clef and the first note; name each with its line or space "
                "(bottom line E4, F4, G4, A4, B4 middle line, C5, D5, E5, F5 top line)."]
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def check_radiftext(text: str) -> dict:
    """Check a RadifText text (a whole piece, or headers plus one line) with the editor's own converter: errors and
    warnings with line and column. ok: true means it converts."""
    return encoding.check(text)


def _save(pid, rt, note, base_version, proof_note_add):
    chk = encoding.check(rt)
    if chk["ok"] is False:
        return {"saved": False, "reason": "the text does not convert: fix these first", **chk}
    p = _piece(pid, fresh=True)
    if base_version is not None and p.get("version") != base_version:
        return {"saved": False, "reason": f"the piece changed since version {base_version} (now {p.get('version')}): "
                                          "get_piece again and redo the change on the new text"}
    old = (p.get("proof") or {}).get("note") or ""
    proof = (old + (" | " if old else "") + proof_note_add.strip()) if proof_note_add.strip() else None
    r = _api.save(pid, rt, base_version, note, proof)
    _pieces.pop(pid, None)
    return {"saved": True, "version": r.get("version"), "warnings": chk["warnings"]}


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=False))
def replace_system(piece_id: str, system: int, new_line: str, note: str, base_version: int,
                   proof_note_add: str = "") -> dict | str:
    """Replace one system's RadifText line and save (a new version under this agent's name). note: "<model>: what you
    changed". proof_note_add: anything a person should check (appended; others' notes are kept). Refused if the text
    would not convert, or if someone saved since base_version."""
    try:
        p = _piece(piece_id, fresh=True)
        rt = encoding.replace_system(p.get("rt") or "", system, new_line)
        return _save(piece_id, rt, note, base_version, proof_note_add)
    except (ApiError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=False))
def save_piece(piece_id: str, rt: str, note: str, base_version: int, proof_note_add: str = "") -> dict | str:
    """Save the whole corrected text (send all of it) as a new version. Same rules as replace_system."""
    try:
        return _save(piece_id, rt, note, base_version, proof_note_add)
    except ApiError as e:
        return _err(e)


# ================================================================ knowledge
@mcp.tool(annotations=READ)
def list_books() -> list[dict]:
    """Every edition the conventions describe: instrument, who transcribed it, how many signs, whether it has a reading
    guide and proofreading lessons."""
    return knowledge.editions()


@mcp.tool(annotations=READ)
def get_conventions(book: str) -> dict | str:
    """A book's signs (book: as a piece's `book:` header gives it, e.g. "Maroufi 1963"): for each, its meaning, Persian
    name, how RadifText writes it, its usual shape in this book, and its example image(s) (get_sign_example)."""
    try:
        return knowledge.signs(book)
    except KeyError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def search_conventions(query: str, book: str = "") -> list[dict] | str:
    """Find signs by meaning, Persian name or what they look like ("circle", "T over a note", "two dots", "trill",
    "تکیه"), in one book or all; best first, each with how RadifText writes it and its example image(s)."""
    try:
        return knowledge.search(query, book or None)
    except KeyError as e:
        return _err(e)


@mcp.tool(annotations=READ, structured_output=False)  # an image and a text, not JSON
def get_sign_example(book: str, image: str) -> list | str:
    """The user's example crop of a sign in a book (image: a name from example_images, e.g. "tk-a.jpg")."""
    try:
        f = knowledge.example_path(book, image)
        return [Image(path=f), f"{knowledge.resolve(book)}: {image}"]
    except (KeyError, FileNotFoundError) as e:
        return _err(e)


@mcp.tool(annotations=READ, structured_output=False)  # an image and a text, not JSON
def get_sign_sheet(book: str) -> list | str:
    """All the owner's example crops of a book's signs in one picture: each crop with its abbreviation, meaning and how
    RadifText writes it (the picture of each sign the book's guide describes in words)."""
    try:
        im, rows = knowledge.sign_sheet(book)
        ed = knowledge.resolve(book)
        text = f"{ed}: {len(rows)} example crops" + ("" if ed.lower() == book.strip().lower() else f" (the signs of {ed}, which {book} is read with)") \
            + "\n" + "\n".join(f"{r['abbr']}: {r['meaning']} -> {r['radiftext']} ({r['image']})" for r in rows) \
            + "\nWhere the book's guide (get_book_guide) writes a sign differently, the guide wins."
        return [Image(data=png(im), format="png"), text]
    except (KeyError, FileNotFoundError) as e:
        return _err(e)


@mcp.tool(annotations=READ)
def get_book_guide(book: str) -> str:
    """A book's reading guide: its signs and how to write them, its clef, keys and layout. Read it before its pieces."""
    try:
        return knowledge.guide(book)
    except KeyError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def get_learned(book: str = "") -> str:
    """Lessons from the proofreading so far (the mistakes readers make most, with examples): in general (no book), or
    for one book."""
    try:
        return knowledge.learned(book or None)
    except KeyError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def radiftext_reference(part: str = "syntax") -> str:
    """RadifText: part="syntax" (how notes, signs, beams, barlines and headers are written), "signs" (every sign name
    with its Persian name and settings), or "agents" (the rules for agents working on pieces)."""
    if part == "signs":
        return json.dumps(encoding.signs(), ensure_ascii=False)
    if part == "agents":
        return encoding.AGENTS.read_text() if encoding.AGENTS.exists() else "AGENTS.md not found."
    return encoding.REFERENCE


# ================================================================ resources and a prompt
@mcp.resource("radif://reference", mime_type="text/plain")
def reference_resource() -> str:
    return encoding.REFERENCE


@mcp.resource("radif://guide/{book}", mime_type="text/markdown")
def guide_resource(book: str) -> str:
    return knowledge.guide(book)


@mcp.resource("radif://learned/{book}", mime_type="text/markdown")
def learned_resource(book: str) -> str:
    return knowledge.learned(None if book == "general" else book)


@mcp.prompt()
def proofread(piece_id: str) -> str:
    """Proofread one piece."""
    return f"Proofread piece {piece_id}: its RadifText should say exactly what the page prints."


def main():
    if "--http" in sys.argv:
        mcp.run("streamable-http", host="127.0.0.1", port=8765)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
