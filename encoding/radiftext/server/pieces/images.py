"""Page images kept as files on the server, not inside a piece's alignment.

An image the editor sends inside an alignment (a data: URI) is taken out when the piece is saved, kept once under the
hash of its bytes (data/images/<sha256>.<ext>), and its place in the alignment holds the file's address instead
(<API_URL>/api/images/<sha256>.jpg).

Who sees it: anyone, once a piece showing it is approved (public). Before that, only the people who may work on the
piece (its owner, its editors, an editor looking at the submitted pieces, a superuser): the server hands them the
address with a key (?k=…) that lasts a day or two, since an image request carries no sign-in. Without a key, a page
image of a piece that is not approved is not there.
"""
import base64
import binascii
import copy
import datetime
import hashlib
import hmac
import re
from pathlib import Path

from django.conf import settings

DATA_URI = re.compile(r"^data:image/(jpeg|jpg|png|webp);base64,(.+)$", re.S)
EXT = {"jpeg": "jpg", "jpg": "jpg", "png": "png", "webp": "webp"}
TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
NAME = re.compile(r"^[0-9a-f]{64}\.(jpg|png|webp)$")
MAX_IMAGE = 15_000_000


def images_dir():
    d = Path(settings.DATABASES["default"]["NAME"]).parent / "images"
    d.mkdir(parents=True, exist_ok=True)
    return d


def kind_of(raw):
    """What the bytes are (never what the URI says)."""
    if raw[:3] == b"\xff\xd8\xff":
        return "jpg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    return None


def keep(raw):
    """Stores the bytes once; returns the file's name, or None when they are not an image."""
    ext = kind_of(raw)
    if not ext or len(raw) > MAX_IMAGE:
        return None
    name = f"{hashlib.sha256(raw).hexdigest()}.{ext}"
    path = images_dir() / name
    if not path.exists():
        tmp = path.with_suffix(".part")
        tmp.write_bytes(raw)
        tmp.replace(path)
    return name


def take_out(align, base):
    """Puts each data: image in the alignment's page into a file and its address in its place. Returns how many."""
    pg = align.get("page") if isinstance(align, dict) else None
    if not isinstance(pg, dict):
        return 0
    n, seen = 0, {}

    def swap(v):
        nonlocal n
        if not isinstance(v, str) or not v.startswith("data:"):
            return v
        if v in seen:
            return seen[v]
        m = DATA_URI.match(v)
        if not m:
            return v
        try:
            raw = base64.b64decode(m.group(2), validate=False)
        except (binascii.Error, ValueError):
            return v
        name = keep(raw)
        if not name:
            return v
        n += 1
        seen[v] = f"{base.rstrip('/')}/api/images/{name}"
        return seen[v]

    if "image" in pg:
        pg["image"] = swap(pg["image"])
    if isinstance(pg.get("images"), list):
        pg["images"] = [swap(x) for x in pg["images"]]
    return n


KEYED = re.compile(r"(/api/images/[0-9a-f]{64}\.(?:jpg|png|webp))(?:\?k=[0-9A-Za-z._-]*)?$")


def _day():
    return datetime.datetime.now(datetime.timezone.utc).date().toordinal()


def key_for(name, day=None):
    day = _day() if day is None else day
    mac = hmac.new(settings.SECRET_KEY.encode(), f"page-image:{name}:{day}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{day}.{mac}"


def key_ok(name, k):
    try:
        day = int(str(k).split(".", 1)[0])
    except ValueError:
        return False
    return day in (_day(), _day() - 1) and hmac.compare_digest(key_for(name, day), str(k))


def page_urls(align):
    pg = align.get("page") if isinstance(align, dict) else None
    if not isinstance(pg, dict):
        return []
    return [x for x in [pg.get("image"), *(pg.get("images") or [])] if isinstance(x, str)]


def _map_page(align, fn):
    """A copy of the alignment with fn applied to each page image's address."""
    if not isinstance(align, dict) or not isinstance(align.get("page"), dict):
        return align
    a = copy.copy(align)
    pg = dict(a["page"])
    if isinstance(pg.get("image"), str):
        pg["image"] = fn(pg["image"])
    if isinstance(pg.get("images"), list):
        pg["images"] = [fn(x) if isinstance(x, str) else x for x in pg["images"]]
    a["page"] = pg
    return a


def bare(url):
    """The address without its key (what is saved)."""
    m = KEYED.search(url) if isinstance(url, str) else None
    return url[:m.start()] + m.group(1) if m else url


def unkeyed(align):
    return _map_page(align, bare)


def keyed_url(url):
    m = KEYED.search(url) if isinstance(url, str) else None
    if not m:
        return url
    name = m.group(1).rsplit("/", 1)[1]
    return url[:m.start()] + m.group(1) + "?k=" + key_for(name)


def keyed(align):
    """The alignment with a key on each of the server's page images (for someone who may see them)."""
    return _map_page(align, keyed_url)


def is_public(name):
    """A piece showing it is approved: in its alignment, or in its span of its book's scanned pages."""
    from .models import BookPage, PageImage, Piece
    if PageImage.objects.filter(src__endswith="/api/images/" + name, piece__status=Piece.PUBLIC).exists():
        return True
    return any(Piece.objects.filter(status=Piece.PUBLIC, book_id=x.book_id, span_first_page__lte=x.n, span_last_page__gte=x.n).exists()
               for x in BookPage.objects.filter(image=name))
