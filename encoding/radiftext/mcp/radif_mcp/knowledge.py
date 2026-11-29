"""What an agent needs to know about a book: its signs (the user's conventions: each sign's meaning, its example crop and
how RadifText writes it), its reading guide, and the lessons learned from proofreading, in general and for the book."""
import functools
import json
import pathlib
import re

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"

# How RadifText writes each meaning in the conventions (semantic_id). A "+" in an id joins two meanings on one note.
RADIFTEXT = {
    "acc.koron": "koron: a k after the note letter, Bk4 (in a key: key: Bk4)",
    "acc.sori": "sori: an s after the note letter, Fs4",
    "aux.type1": "[tekiyeh] (under the note: [tekiyeh below])",
    "aux.type2": "[payin]",
    "aux.type3": "[bala-payin]",
    "aux.type4": "[payin-bala]",
    "cp.riz": "[riz] (dots printed under the note: [riz below])",
    "cp.riz.long": "[riz long]",
    "cp.riz.short": "[riz short]",
    "cp.dorrab": "[dorrab] (under the note: [dorrab below])",
    "cp.dorrab.f3": "[dorrab 3]",
    "cp.dorrab.inverted": "[dorrab inverted]",
    "perf.open": "[f0]",
    "perf.thumb": "[thumb]",
    "perf.string2": "[s2]",
    "perf.f4": "[f4]",
    "pl.rast": "[rast]",
    "pl.chap": "[chap]",
    "pl.chap.sustained": "[chap] on the first note, and % unsure: chap held over the passage",
    "pl.nostroke": "[unplucked]",
    "string5": "[s5]",
    "rep.repeat": "a passage played again, as printed: a bracket and its sign << … >>[repeat bracket] ./. (or /); slashes << … >> / / /; a numbered box << … >>[repeat N]; a whole bar in a measured piece | ./. |",
    "rep.repeat.higher": "<< … >>[repeat N] and % the repeat an octave higher",
    "rep.repeat.lower": "<< … >>[repeat N] and % the repeat an octave lower",
    "tr.trill": "[trill]",
    "tr.singlestring": "[trill single-string]",
    "tr.trill.flat.single": "[trill koron-flat]",
    "vib.light": "[naleh]",
    "vib.strong": "[malesh]",
    "vib.strong.down": "[malesh down]",
    "vib.strong.onesided": "[malesh one-sided]",
    "vib.up": "[vibrato up]",
    "x.glissando": "[glissando] (a wavy line: [glissando wavy])",
    "x.caesura": "[breath]",
}

# Shapes a sign is printed in, across the books (for searching by what one sees). Per-book exceptions come first.
SHAPES = {
    "tk": "small circle ring o open circle with tail",
    "dbz": "zero 0 circle open string",
    "sh": "plus + cross thumb",
    "rz": "T dots row zigzag wave tremolo",
    "rz-le": "dotted arc dots between notes",
    "rz-tk": "four dots short",
    "rz-ku": "x cross small",
    "db": "two dots M hook",
    "dw": "Λ ^ caret wedge up down-stroke",
    "up": "V v slash dash",
    "tr": "tr curly",
    "kr": "flag triangle on a stem koron",
    "sr": "sharp with flag hash",
    "tkr": "./. slash percent bracket repeat slashes",
    "esh-bp": "sideways S ∽ wave arc ∩",
    "esh-pb": "arc ∪ lower",
    "esh-p": "« lower",
    "ma": "B knot angle malesh",
    "na": "wave short",
    "po": "hook rising",
    "sz": "// double slash",
    "np": "V ^ no stroke",
    "eco": "E",
    "gl": "wavy line Λ~",
    "ts": "dash under",
    "si-do": "> arrow",
}
EDITION_SHAPES = {  # where a book prints a shape for a different meaning than most books
    "Hedayat 2013": {"sh": "small circle o thumb", "up": "slanted dash /", "np": "V ^ caret", "rz": "zigzag", "rz-tk": "four dots"},
    "Vohdani 1997": {"rz": "T", "db": "M", "ma": "small knot", "ma-yk": "B", "dbz": "small o circle", "tk": "circle with tail ծ"},
    "Maroufi 1963": {"rz": "T", "tk": "small circle o; circle with tail ծ in Mahur", "dbz": "0 zero, larger than the tekiyeh circle"},
}


@functools.lru_cache(maxsize=1)
def _conv():
    return json.loads((DATA / "conventions.json").read_text())


@functools.lru_cache(maxsize=1)
def _index():
    return json.loads((DATA / "index.json").read_text())


def editions() -> list[dict]:
    c, ix = _conv(), _index()
    out = []
    for e in c["editions"]:
        ed = e["id"]
        out.append({"edition": ed, "title": e.get("title"), "instrument": e.get("instrument"), "narrator": e.get("narrator"),
                    "transcriber": e.get("transcriber"), "signs": sum(1 for x in c["conventions"] if x["edition"] == ed),
                    "guide": ed in ix["guides"], "learned": ed in ix["learned"]})
    return out


def resolve(book: str) -> str:
    """A book's name as a piece's `book:` header gives it (or near it) -> the edition id in the conventions."""
    ix = _index()
    book = ix["aliases"].get(book.strip(), book.strip())
    ids = [e["id"] for e in _conv()["editions"]] + list(ix["guides"])
    for ed in ids:
        if ed.lower() == book.lower():
            return ed
    low = book.lower()
    hits = [ed for ed in ids if ed.lower().split()[0] in low or low.split()[0] in ed.lower()]
    if len(set(hits)) == 1:
        return hits[0]
    raise KeyError(f'no edition "{book}"; known: {", ".join(sorted(set(ids)))}')


def encode(semantic_id: str) -> str:
    parts = semantic_id.split("+")
    enc = [RADIFTEXT.get(p) or RADIFTEXT.get(p.split(".")[-1]) for p in parts]
    if all(enc):
        return " and ".join(enc)
    name = semantic_id.split("+")[0].replace("x.", "")
    return f'no RadifText name: [?{name} x.{name} "what you see"]' + (f" ({' and '.join(e for e in enc if e)})" if any(enc) else "")


def examples(edition: str) -> dict:
    """{sign abbreviation: [its example crops]}: a crop is named <abbr>.jpg or <abbr>-<variant>.jpg (a, b, 02 ...)."""
    d = DATA / "examples" / re.sub(r"[^a-z0-9]+", "-", edition.lower()).strip("-")
    files = sorted(d.glob("*.jpg")) if d.exists() else []
    abbrs = {x["abbr"] for x in _conv()["conventions"] if x["edition"] == edition and x.get("abbr")}  # an entry with no abbreviation has no crop name
    out = {}
    for f in files:
        for ab in sorted(abbrs, key=len, reverse=True):  # rz-ku before rz
            if f.stem == ab or re.fullmatch(re.escape(ab) + r"-(?:[a-z]|\d+)", f.stem):
                out.setdefault(ab, []).append(f.name)
                break
    return out


def signs(book: str) -> dict:
    ed = resolve(book)
    ex = examples(ed)
    out = []
    for x in _conv()["conventions"]:
        if x["edition"] != ed:
            continue
        g = x.get("glyph") or {}
        shape = EDITION_SHAPES.get(ed, {}).get(x["abbr"]) or SHAPES.get(x["abbr"], "")
        out.append({"abbr": x["abbr"], "meaning": x["label"], "persian": x.get("name_fa") or "",
                    "radiftext": encode(x["semantic_id"]), "typical_shape": shape,
                    "note": x.get("note") or "", "status": x.get("status"), "preface_page": x.get("preface_page"),
                    "example_images": ex.get(x["abbr"], []) or [pathlib.Path(p).name for p in g.get("images", [])][:1]})
    return {"edition": ed, "signs": out,
            "warning": "Your examples (example_images) and the book's guide win over this table; the above/below side recorded "
                       "for a sign is not reliable: read the side from the page."}


def search(query: str, book: str | None = None, limit: int = 12) -> list[dict]:
    """Signs whose meaning, Persian name, abbreviation, note or usual shape match the query ("circle", "T", "riz",
    "dots under", "تکیه"), best first; within one book or across all."""
    stop = {"a", "an", "the", "over", "on", "of", "note", "notes", "sign", "with", "printed", "above", "is", "what", "means", "mean", "in"}
    words = [w for w in re.split(r"[\s,;/]+", query.lower()) if w and w not in stop]
    eds = [resolve(book)] if book else None
    res = []
    for x in _conv()["conventions"]:
        if eds and x["edition"] not in eds:
            continue
        shape = (EDITION_SHAPES.get(x["edition"], {}).get(x["abbr"]) or SHAPES.get(x["abbr"], ""))
        fields = {"meaning": x["label"].lower(), "persian": (x.get("name_fa") or "").lower(), "abbr": x["abbr"].lower(),
                  "shape": shape.lower(), "note": (x.get("note") or "").lower(), "id": x["semantic_id"].lower()}
        score = 0
        for w in words:
            for k, v in fields.items():
                if not v:
                    continue
                if w == v or re.search(rf"(^|[^a-z0-9]){re.escape(w)}($|[^a-z0-9])", v):
                    score += {"abbr": 5, "meaning": 4, "shape": 4, "persian": 4, "id": 2, "note": 1}[k]
                elif w in v:
                    score += 1
        if score:
            res.append((score, x))
    res.sort(key=lambda s: -s[0])
    ex = {}
    out = []
    for score, x in res[:limit]:
        ex.setdefault(x["edition"], examples(x["edition"]))
        out.append({"edition": x["edition"], "abbr": x["abbr"], "meaning": x["label"], "persian": x.get("name_fa") or "",
                    "radiftext": encode(x["semantic_id"]),
                    "typical_shape": EDITION_SHAPES.get(x["edition"], {}).get(x["abbr"]) or SHAPES.get(x["abbr"], ""),
                    "example_images": ex[x["edition"]].get(x["abbr"], []), "score": score})
    return out


def example_path(book: str, image: str) -> pathlib.Path:
    ed = resolve(book)
    f = DATA / "examples" / re.sub(r"[^a-z0-9]+", "-", ed.lower()).strip("-") / pathlib.Path(image).name
    if f.exists():
        return f
    g = DATA / "glyphs" / pathlib.Path(image).name
    if g.exists():
        return g
    raise FileNotFoundError(f"no example image {image} for {ed}")


def guide(book: str) -> str:
    ed = resolve(book)
    f = _index()["guides"].get(ed)
    if not f:
        return f"No reading guide for {ed} yet: use its signs (get_conventions) and the general lessons."
    return (DATA / "guides" / f).read_text() + "\n\n" + notation()


def notation() -> str:
    """The notation shared by every book (repeats, octave marks, endings, barlines, grace notes, tuplets ...): a book's guide
    adds only its own signs."""
    f = DATA / "guides" / "_notation.md"
    return "===== The notation shared by every book =====\n" + (f.read_text() if f.exists() else "")


def learned(book: str | None = None) -> str:
    ix = _index()
    # a book with lessons of its own is asked by its own name (Pirniakan 2011 is read with 2001's guide, not its lessons)
    key = "general" if not book else book.strip() if book.strip() in ix["learned"] else resolve(book)
    files = ix["learned"].get(key, [])
    if not files:
        return f"No proofreading lessons for {key} yet." + ("" if key == "general" else " The general ones: get_learned() with no book.")
    return "\n\n".join(f"===== {f} =====\n" + (DATA / "learned" / f).read_text() for f in files)


def sign_sheet(book: str, columns: int = 4, tile_w: int = 300, crop_h: int = 96, radiftext: bool = True):
    """Every example crop the owner gave for a book's signs, in one picture: each crop (enlarged to one height) with
    its abbreviation, meaning and how RadifText writes it under it. Returns (PIL image, rows) or raises KeyError when
    the book has no examples."""
    from PIL import Image, ImageDraw, ImageFont
    s = signs(book)
    seen, items = set(), []
    for x in s["signs"]:
        for name in x["example_images"]:
            if (x["abbr"], name) in seen:
                continue
            seen.add((x["abbr"], name))
            try:
                items.append((x, example_path(book, name)))
            except FileNotFoundError:
                pass
    if not items:
        raise KeyError(f"no example images for {s['edition']}")
    try:
        font = ImageFont.load_default(size=13)
        head = ImageFont.load_default(size=16)
    except TypeError:  # an old Pillow: one bitmap size
        font = head = ImageFont.load_default()

    def wrap(text, width):
        out, line = [], ""
        for w in text.split():
            t = (line + " " + w).strip()
            if font.getlength(t) <= width or not line:
                line = t
            else:
                out.append(line)
                line = w
        return out + ([line] if line else [])

    tiles, rows = [], []
    for x, f in items:
        im = Image.open(f).convert("RGB")
        w = max(1, round(im.width * crop_h / im.height))
        if w > tile_w - 16:
            im = im.resize((tile_w - 16, max(1, round(im.height * (tile_w - 16) / im.width))))
        else:
            im = im.resize((w, crop_h))
        lines = wrap(f"{x['abbr']}: {x['meaning']}", tile_w - 12) + (wrap(f"RadifText: {x['radiftext']}", tile_w - 12) if radiftext else [])
        t = Image.new("RGB", (tile_w, crop_h + 14 + 17 * len(lines)), "white")
        t.paste(im, ((tile_w - im.width) // 2, 6))
        d = ImageDraw.Draw(t)
        for i, ln in enumerate(lines):
            d.text((6, crop_h + 10 + 17 * i), ln, fill=(0, 0, 0), font=font)
        d.rectangle((0, 0, tile_w - 1, t.height - 1), outline=(200, 200, 200))
        tiles.append(t)
        rows.append({"abbr": x["abbr"], "meaning": x["meaning"], "radiftext": x["radiftext"], "image": f.name})
    tile_h = max(t.height for t in tiles)
    n_rows = (len(tiles) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * tile_w + 8 * (columns + 1), 34 + n_rows * (tile_h + 8)), "white")
    ImageDraw.Draw(sheet).text((8, 8), f"{s['edition']}: the owner's example of each sign", fill=(0, 0, 0), font=head)
    for i, t in enumerate(tiles):
        sheet.paste(t, (8 + (i % columns) * (tile_w + 8), 34 + (i // columns) * (tile_h + 8)))
    return sheet, rows
