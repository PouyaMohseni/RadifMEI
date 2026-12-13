"""The radif MCP server: what an agent proofreading radif pieces needs, in one place.

Pieces (with the agent's own account): list them, read one, look at its page, its staves, one system alone or its
clef and key, check a text, save a correction. Knowledge (no account needed): each book's signs (meaning, the user's
example, how RadifText writes it), searching signs by meaning or shape, each book's reading guide, the lessons learned
from proofreading, and RadifText itself.

Run: RADIF_TOKEN=<token> python -m radif_mcp            (stdio; --http for streamable HTTP on :8765)
"""
import difflib
import json
import re
import sys
import time

from mcp.server.mcpserver import Image, MCPServer
from mcp.types import ToolAnnotations

from . import encoding, knowledge, render
from .api import ApiError, Radif, page_urls
from .pages import Page, png

INSTRUCTIONS = """Radif transcriptions (RadifText) to proofread against the scanned book pages: the text should say
exactly what the page prints.

What is here: your pieces (list_pieces, get_piece); the page (get_page_image), every staff's position
(get_staff_lines), one system alone beside its text line (get_system), a system's clef and key enlarged
(get_key_strip), part of a system enlarged for small signs (get_zoom), a line drawn as a score under the printed
system (render_text), the systems just before and after the piece in the book (get_neighbours), a piece's earlier
versions and what each changed (get_versions); saying the piece was cut in the wrong place (flag_division); RadifText checking (check_radiftext) and its reference (radiftext_reference); each book's signs
with their meaning, the owner's example crop and their RadifText (get_conventions, search_conventions by meaning or
shape, get_sign_example; get_sign_sheet: all of a book's example crops in one picture, each with its meaning and
RadifText); each book's guide and the notation every book shares (get_book_guide); the lessons from
proofreading so far, general and per book (get_learned); saving one system or the whole text (replace_system,
save_piece).

Reading (a piece with systems that have no line yet: list_to_read): get_reading_task lists its systems, exactly
its own on the book's pages (a system it shares with another piece is cut at |, the other part blanked); read the
book's guide, set clef:, key: and time: from the first system (get_key_strip, set_headers), then write each system's
line in order (get_system, get_zoom, write_line), or all of them at once with save_reading. Write what the page
prints, nothing more.

Proofread the headers as well as the music: the gusheh's name (gusheh:, heading:), dastgah:, page:, number:, clef:,
key: and time: should say what the book prints; a wrong name, page or number is as wrong as a wrong note. A piece cut
in the wrong place is flag_division.

The rules: change only what the page shows differently; where unsure, keep the text and say so in a proof note;
save with the base_version you read and a short note of what you changed; others' proof notes are kept (yours are
added). A save that would not convert, or that comes after someone else's, is refused."""

mcp = MCPServer("radif", instructions=INSTRUCTIONS, version="1.1")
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
    """The piece's systems, numbered from 1 through the piece: {system, image, on_page, idx (the staff on the page
    image), url, page (as printed), cut (x0, x1): a system it shares with the piece before or after, cut there}.
    From its place on the book's pages (its span) when it has one: exactly its own systems; else every system on its
    page images."""
    p = _piece(pid)
    span = p.get("span") or {}
    if span.get("pages") and all("systems" in x for x in span["pages"]):
        out = []
        first, last = span.get("first") or [], span.get("last") or []
        for i, pg in enumerate(span["pages"], 1):
            page = _page(pg["image"])
            tops = [t for t, _ in page.staves]
            for k, top, _ in pg["systems"]:
                idx = min(range(len(tops)), key=lambda j: abs(tops[j] - top * page.scale)) if tops else 0
                x0 = first[2] if len(first) > 2 and [pg["n"], k] == first[:2] else None
                x1 = last[2] if len(last) > 2 and [pg["n"], k] == last[:2] else None
                out.append({"system": len(out) + 1, "image": i, "on_page": k, "idx": idx, "url": pg["image"],
                            "page": pg.get("label") or str(pg["n"]), "cut": (x0, x1) if (x0 is not None or x1 is not None) else None})
        return out
    out = []
    for i, u in enumerate(page_urls(p), 1):
        for k in range(len(_page(u).staves)):
            out.append({"system": len(out) + 1, "image": i, "on_page": k + 1, "idx": k, "url": u, "page": None, "cut": None})
    return out


def _sys_image(s: dict, blank_neighbours: bool = True):
    return _page(s["url"]).system(s["idx"], blank_neighbours, s.get("cut"))


def _where(s: dict, n: int) -> str:
    cut = s.get("cut") or (None, None)
    return (f"System {s['system']} of {n} (" + (f"p. {s['page']}, " if s.get("page") else f"page image {s['image']}, ")
            + f"system {s['on_page']} on it)" + (" — the piece starts at the cut (|); the part before it is blanked" if cut[0] is not None else "")
            + (" — the piece ends at the cut (|); the part after it is blanked" if cut[1] is not None else ""))


def _mismatch(pid: str, lay: list) -> str:
    """A warning when the staves found on the images and the text's systems differ: the crops may be wrong then."""
    n = len(encoding.systems(_piece(pid).get("rt") or ""))
    return "" if n == len(lay) else (f"\nWarning: {len(lay)} systems were found on the page images but the text has {n}: "
                                      "this crop may not be the right system; look at the whole page (get_page_image).")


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
        im = _sys_image(s, blank_neighbours)
        sy = encoding.systems(p.get("rt") or "")
        line = sy[system - 1] if system <= len(sy) else None
        text = (f"{_where(s, len(lay))}. Book: {_book(p)}.\n"
                + (f"clef: {line['clef']}   key: {line['key']}\nRadifText line {line['line_number']}:\n{line['text']}"
                   if line else f"The text has only {len(sy)} systems: this one has no line.") + _mismatch(piece_id, lay))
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
        strip = _page(s["url"]).key_strip(s["idx"])
        strip = strip.resize((strip.width * 2, strip.height * 2))
        return [Image(data=png(strip), format="png"),
                "Count the signs between the clef and the first note; name each with its line or space "
                "(bottom line E4, F4, G4, A4, B4 middle line, C5, D5, E5, F5 top line)."]
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ, structured_output=False)  # an image and a text, not JSON
def get_zoom(piece_id: str, system: int, start: float = 0.0, end: float = 0.5, scale: float = 2.5) -> list | str:
    """Part of one system, enlarged, to read small signs (a tekiyeh's horns, a koron, a finger number, a dot): start and
    end are where along the staff (0 = where it begins, 1 = its right end), e.g. 0.25-0.5 for its second quarter.
    Costs about as much as one get_system and shows far more."""
    try:
        lay = _layout(piece_id)
        if not 1 <= system <= len(lay):
            return f"The page images hold {len(lay)} systems."
        s = lay[system - 1]
        im = _page(s["url"]).zoom(s["idx"], start, end, scale, s.get("cut"))
        return [Image(data=png(im, 1800), format="png"), f"System {system}, from {start:.2f} to {end:.2f} of its width, x{scale:g}." + _mismatch(piece_id, lay)]
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ, structured_output=False)  # an image and a text, not JSON
def render_text(piece_id: str, system: int, line: str = "") -> list | str:
    """The printed system above, and below it a RadifText line drawn as a score (line: yours; empty: the piece's current
    line for that system), with the clef and key in force: compare the two by eye (notes, rhythm, beams, accidentals,
    barlines, slurs). Some of the radif's own signs are not drawn here; check those against the page."""
    try:
        p = _piece(piece_id)
        lay = _layout(piece_id)
        sy = encoding.systems(p.get("rt") or "")
        if not 1 <= system <= len(lay):
            return f"The page images hold {len(lay)} systems."
        cur = sy[system - 1] if system <= len(sy) else None
        text_line = line.strip() or (cur["text"] if cur else "")
        if not text_line:
            return "No line to draw: give one."
        h = encoding.headers(p.get("rt") or "")
        head = [f"book: {h.get('book', '')}"] if h.get("book") else []
        head += [f"clef: {cur['clef'] if cur else h.get('clef', 'G')}", f"key: {cur['key'] if cur else h.get('key', '')}"]
        if h.get("time"):
            head.append(f"time: {h['time']}")
        out = render.to_mei("\n".join(head + [text_line]) + "\n")
        if out.get("errors"):
            return "The line does not convert: " + "; ".join(e.get("msg", "") for e in out["errors"][:5])
        s = lay[system - 1]
        page_im = _sys_image(s)
        return [Image(data=png(page_im, 1800), format="png"), Image(data=render.png(out["mei"], 1800), format="png"),
                f"System {system}: the page (first image), the text drawn (second):\n{text_line}"]
    except ImportError:
        return "Drawing needs the verovio and resvg-py packages: pip install verovio resvg-py"
    except (ApiError, ValueError) as e:
        return _err(e)


_corpus: list | None = None


def _order(book: str, mode: str) -> list[dict]:
    """The book's pieces in one dastgah, in the book's order (first page, then number)."""
    global _corpus
    if _corpus is None:
        _corpus = _api.corpus()
    num = lambda x: float(re.sub(r"[^0-9.]", "", str(x)) or 1e9)
    ps = [c for c in _corpus if c.get("book") == book and c.get("mode") == mode]
    return sorted(ps, key=lambda c: (num(c.get("page")), num(c.get("number"))))


@mcp.tool(annotations=READ, structured_output=False)  # images and a text, not JSON
def get_neighbours(piece_id: str) -> list | str:
    """Where the piece was cut from the book: the last system of the gusheh before it and the first system of the one
    after it (as the book orders them), to see whether this gusheh really starts and ends where its images do. When the
    cut looks wrong, say so with flag_division."""
    try:
        p = _piece(piece_id)
        h = encoding.headers(p.get("rt") or "")
        book, mode = h.get("book", ""), h.get("dastgah") or h.get("avaz", "")
        ps = _order(book, mode)
        i = next((k for k, c in enumerate(ps) if c.get("id") == piece_id), None)
        if i is None:
            return f"This piece is not among the book's pieces ({book}, {mode})."
        out, said = [], []
        for side, k, which in (("before", i - 1, -1), ("after", i + 1, 0)):
            if not 0 <= k < len(ps):
                said.append(f"No piece {side} it in {mode}.")
                continue
            nb = ps[k]
            try:
                lay = _layout(nb["id"])
            except ApiError:
                said.append(f"The piece {side} it ({nb.get('gusheh')}, p. {nb.get('page')}) is not open to this account.")
                continue
            s = lay[which]
            out.append(Image(data=png(_sys_image(s), 1800), format="png"))
            said.append(f"Image {len(out)}: the {'last' if which else 'first'} system of the piece {side} it: "
                        f"{nb.get('gusheh')} (p. {nb.get('page')}, id {nb['id']}).")
        return out + ["\n".join(said)]
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def get_versions(piece_id: str, diffs: bool = True) -> dict | str:
    """The piece's versions, newest first: who saved each, when and with what note; with diffs, what each changed in the
    text (the lines removed and added), to review the last reader's or agent's work instead of starting over."""
    try:
        vs = _api.versions(piece_id)
        out = []
        for k, v in enumerate(vs):
            d = {x: v.get(x) for x in ("n", "saved_by", "saved_at", "note")}
            if diffs and k + 1 < len(vs):
                new, old = _api.version(piece_id, v["n"]).get("rt") or "", _api.version(piece_id, vs[k + 1]["n"]).get("rt") or ""
                d["changed"] = [l for l in difflib.unified_diff(old.split("\n"), new.split("\n"), lineterm="", n=0)
                                if l[:1] in "+-" and not l.startswith(("+++", "---"))][:60]
            out.append(d)
        return {"piece": piece_id, "versions": out}
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def check_radiftext(text: str) -> dict:
    """Check a RadifText text (a whole piece, or headers plus one line) with the editor's own converter: errors and
    warnings with line and column. ok: true means it converts."""
    return encoding.check(text)


def _save(pid, rt, note, base_version, proof_note_add, transcriber: str | None = None):
    chk = encoding.check(rt)
    if chk["ok"] is False:
        return {"saved": False, "reason": "the text does not convert: fix these first", **chk}
    p = _piece(pid, fresh=True)
    if base_version is not None and p.get("version") != base_version:
        return {"saved": False, "reason": f"the piece changed since version {base_version} (now {p.get('version')}): "
                                          "get_piece again and redo the change on the new text"}
    old = (p.get("proof") or {}).get("note") or ""
    proof = (old + (" | " if old else "") + proof_note_add.strip()) if proof_note_add.strip() else None
    r = _api.save(pid, rt, base_version, note, proof, transcriber=transcriber)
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


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=False))
def flag_division(piece_id: str, problem: str, base_version: int, system: int = 0, note: str = "") -> dict | str:
    """Say the piece was cut from the book in the wrong place (the text is not changed; a person fixes the cut):
    problem is one of "starts_late" (the gusheh starts before its first system), "starts_early" (its first system(s)
    belong to the gusheh before), "ends_early" (it goes on past its last system), "ends_late" (its last system(s) belong
    to the next gusheh), "two_gushehs" (a second gusheh starts inside it), "not_a_gusheh"; system: where, if it applies;
    note: what you see (the title printed, where)."""
    kinds = {"starts_late", "starts_early", "ends_early", "ends_late", "two_gushehs", "not_a_gusheh"}
    if problem not in kinds:
        return f"problem must be one of: {', '.join(sorted(kinds))}"
    try:
        p = _piece(piece_id, fresh=True)
        what = f"Division: {problem}" + (f" at system {system}" if system else "") + (f": {note.strip()}" if note.strip() else "")
        return _save(piece_id, p.get("rt") or "", f"division flagged: {problem}", base_version, what)
    except ApiError as e:
        return _err(e)


# ================================================================ reading: a first transcription of a piece's systems
def _lines_and_systems(p: dict, lay: list) -> tuple[int, int]:
    return len(encoding.systems(p.get("rt") or "")), len(lay)


@mcp.tool(annotations=READ)
def list_to_read(limit: int = 50) -> list[dict] | str:
    """The pieces assigned to this agent that still have systems with no line (a new piece added on the book's pages,
    or one read in part): id, title, book, systems, lines written. Looks at up to `limit` pieces."""
    try:
        out = []
        for x in _api.pieces(True)[:max(1, limit)]:
            p = _piece(x["id"], fresh=True)
            if not (p.get("span") or {}).get("pages"):
                continue
            n_lines, n_sys = _lines_and_systems(p, _layout(x["id"]))
            if n_lines < n_sys:
                out.append({"id": x["id"], "title": p.get("title"), "book": _book(p), "systems": n_sys, "lines": n_lines,
                            "base_version": p.get("version")})
        return out
    except ApiError as e:
        return _err(e)


@mcp.tool(annotations=READ)
def get_reading_task(piece_id: str) -> dict | str:
    """What reading a piece means here: its headers, book (and the edition whose signs it is read with), base_version,
    and each of its systems in order (printed page, system on the page, whether it starts or ends at a cut |, the line
    written so far). Read the book's guide first; then for each system get_key_strip (the first: clef and key) and
    get_system, get_zoom for small signs; write each line with write_line (or all at once with save_reading)."""
    try:
        p = _piece(piece_id, fresh=True)
        lay = _layout(piece_id)
    except ApiError as e:
        return _err(e)
    rt = p.get("rt") or ""
    sy = encoding.systems(rt)
    book = _book(p)
    try:
        ed = knowledge.resolve(book) if book else ""
    except KeyError:
        ed = ""
    return {"id": p["id"], "title": p.get("title"), "base_version": p.get("version"), "book": book, "edition": ed,
            "headers": encoding.headers(rt), "from_span": bool((p.get("span") or {}).get("pages")),
            "systems": [{"system": s["system"], "page": s.get("page"), "system_on_page": s["on_page"],
                         "starts_at_cut": bool(s.get("cut") and s["cut"][0] is not None), "ends_at_cut": bool(s.get("cut") and s["cut"][1] is not None),
                         "line": sy[s["system"] - 1]["text"] if s["system"] <= len(sy) else None} for s in lay],
            "steps": "get_book_guide(edition) and get_learned(edition); get_key_strip(piece_id, 1) for clef: and key: "
                     "(set_headers); then system by system get_system and get_zoom, and write_line; render_text to compare a line with the page."}


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=False))
def set_headers(piece_id: str, base_version: int, note: str, clef: str | None = None, key: str | None = None,
                time: str | None = None) -> dict | str:
    """Set the piece's clef:, key: (every sign of the printed signature, e.g. "Bb4 Ek5"; "" for none) and time: headers
    as the first system prints them (None leaves one as it is), and save."""
    try:
        p = _piece(piece_id, fresh=True)
        rt = encoding.with_headers(p.get("rt") or "", clef=clef, key=key, time=time)
        return _save(piece_id, rt, note, base_version, "")
    except (ApiError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=False))
def write_line(piece_id: str, system: int, line: str, note: str, base_version: int, proof_note_add: str = "") -> dict | str:
    """Write one system's RadifText line, as the page prints it: the next system with no line is added (with a page:
    line when it is on a new page), one that has a line is replaced. Systems are written in order. Saved as a new
    version (note: "<model>: read system N"); refused if it would not convert or someone saved since base_version."""
    try:
        p = _piece(piece_id, fresh=True)
        lay = _layout(piece_id)
        if not 1 <= system <= len(lay):
            return f"The piece has {len(lay)} systems."
        rt = encoding.put_line(p.get("rt") or "", system, line, lay[system - 1].get("page"))
        return _save(piece_id, rt, note, base_version, proof_note_add)
    except (ApiError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=False))
def save_reading(piece_id: str, lines: list[str], reader: str, note: str, base_version: int, clef: str | None = None,
                 key: str | None = None, time: str | None = None, proof_note_add: str = "") -> dict | str:
    """A whole first reading of a piece with no music yet: one line per system, in order (as many as get_reading_task
    lists), with the clef, key and time of its first system. Kept as the piece's transcription by `reader` (the model),
    so proofreading later shows what was changed from it. A piece that has music already is refused: correct it with
    replace_system or write_line."""
    try:
        p = _piece(piece_id, fresh=True)
        lay = _layout(piece_id)
        if encoding.systems(p.get("rt") or ""):
            return {"saved": False, "reason": "the piece has music already: correct it with replace_system or write_line"}
        if len(lines) != len(lay):
            return {"saved": False, "reason": f"{len(lines)} lines for {len(lay)} systems: one line per system"}
        rt = encoding.with_headers(p.get("rt") or "", clef=clef, key=key, time=time)
        rt = encoding.reading(rt, lines, [s.get("page") for s in lay])
        return _save(piece_id, rt, note, base_version, proof_note_add, transcriber=reader)
    except (ApiError, ValueError) as e:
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
def read(piece_id: str) -> str:
    """Read one piece: a first transcription of its systems."""
    return f"Read piece {piece_id}: write what each of its systems prints, in RadifText, one line per system."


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
