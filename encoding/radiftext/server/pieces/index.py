"""Reads a piece's header and alignment into the corpus tables (Book, Mode, Gusheh, Recording, PageImage).

The header is the block of "key: value" lines before the music, as radiftext.js reads it.
"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse

HEADER_LINE = re.compile(r"^\s*([a-z][a-z-]*)\s*:\s*(.*?)\s*$", re.I)
NOTE_START = re.compile(r"^[A-Ga-g][#bksn]?\d")
BOOKS_FILE = Path(__file__).with_name("books.json")  # written by build.py from the dataset: instrument, school
_books = None


def header(rt):
    """The header's fields (the last value of a key wins; heading and couplet are lists)."""
    h = {"heading": [], "couplet": []}
    for line in (rt or "").splitlines():
        line = re.sub(r"%.*", "", line)
        if not line.strip():
            continue
        m = HEADER_LINE.match(line)
        if not m or NOTE_START.match(line.strip()):
            break
        k = m.group(1).lower()
        if k in ("heading", "couplet"):
            h[k].append(m.group(2))
        else:
            h[k] = m.group(2)
    return h


def books():
    global _books
    if _books is None:
        try:
            _books = json.loads(BOOKS_FILE.read_text())
        except (OSError, ValueError):
            _books = {}
    return _books


def book_for(name):
    from .models import Book
    name = (name or "").strip()[:120]
    if not name:
        return None
    b = Book.objects.filter(name=name).first()
    if b:
        return b
    info = books().get(name, {})
    m = re.match(r"^(.*?)\s+(\d{4})$", name)
    key = info.get("key") or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "book"
    base, i = key, 2
    while Book.objects.filter(key=key).exists():
        key, i = f"{base}-{i}", i + 1
    return Book.objects.create(key=key, name=name, author=(m.group(1) if m else name)[:120], year=int(m.group(2)) if m else None,
                               instrument=info.get("instrument", "")[:40], school=info.get("school", "")[:40])


def gusheh_for(h):
    from .models import Gusheh, Mode
    kind = "avaz" if h.get("avaz") and not h.get("dastgah") else "dastgah"
    mode_name = (h.get("dastgah") or h.get("avaz") or "").strip()[:80]
    if not mode_name:
        return None
    mode, _ = Mode.objects.get_or_create(name=mode_name, defaults={"kind": kind})
    name = (h.get("gusheh") or "").strip()[:120] or "(whole)"
    g, _ = Gusheh.objects.get_or_create(mode=mode, name=name)
    return g


def host_of(url):
    d = urlparse(url or "").netloc.lower()
    for k in ("youtube", "youtu.be", "soundcloud", "archive.org", "spotify"):
        if k in d:
            return "youtube" if k == "youtu.be" else k.split(".")[0]
    return d[:20]


def count_marks(sync):
    if isinstance(sync, dict):
        return len(sync)
    if isinstance(sync, list):
        return len(sync)
    return len(re.findall(r"=", sync or ""))


def place_in_book(h):
    """Where the piece stands in its book, to sort a book's pieces: its first page, then its place among the pieces
    that start on that page (order: 2 is the second gusheh starting there; none is the first). None without a page."""
    m = re.match(r"\s*(\d+)", h.get("page") or "")
    if not m:
        return None
    o = re.match(r"\s*(\d+)", h.get("order") or "")
    return int(m.group(1)) * 100 + (int(o.group(1)) if o else 1)


def reindex(p):
    """Makes the piece's corpus rows from its text and alignment again."""
    from .models import PageImage, Piece, Recording
    h = header(p.rt)
    book, gusheh = book_for(h.get("book")), gusheh_for(h)
    fields = {"book": book, "gusheh": gusheh, "number": (h.get("number") or "")[:20], "page": (h.get("page") or "")[:20],
              "place": place_in_book(h)}
    if any(getattr(p, k + ("_id" if k in ("book", "gusheh") else "")) != (v.pk if hasattr(v, "pk") else v) for k, v in fields.items()):
        Piece.objects.filter(pk=p.pk).update(**fields)
        for k, v in fields.items():
            setattr(p, k, v)
    a = p.align if isinstance(p.align, dict) else {}
    p.recordings.all().delete()
    recs = []
    for i, r in enumerate(a.get("recordings") or []):
        if not isinstance(r, dict) or not r.get("url"):
            continue
        rng = r.get("range") if isinstance(r.get("range"), list) and len(r.get("range")) == 2 else [None, None]
        recs.append(Recording(piece=p, n=i + 1, url=str(r["url"])[:500], host=host_of(r["url"]),
                              performer=str(r.get("performer") or r.get("label") or "")[:200],
                              instrument=str(r.get("instrument") or "")[:60], source=str(r.get("source") or "")[:300],
                              start=rng[0], end=rng[1], marks=count_marks(r.get("marks") or r.get("sync")),
                              onsets=len(r.get("onsets") or [])))
    Recording.objects.bulk_create(recs)
    p.pages.all().delete()
    page = a.get("page") if isinstance(a.get("page"), dict) else {}
    ims = [x for x in [page.get("image")] + list(page.get("images") or []) if isinstance(x, str) and x]
    seen, rows = set(), []
    for x in ims:
        if x in seen:
            continue
        seen.add(x)
        emb = x.startswith(("data:", "blob:"))
        rows.append(PageImage(piece=p, n=len(rows) + 1, src="" if emb else x[:500], embedded=emb,
                              notes=len(page.get("notes") or {}) if not rows else 0))
    PageImage.objects.bulk_create(rows)
