"""Page images kept as files on the server, not inside a piece's alignment.

An image the editor sends inside an alignment (a data: URI) is taken out when the piece is saved, kept once under the
hash of its bytes (data/images/<sha256>.<ext>), and its place in the alignment holds the file's address instead
(<API_URL>/api/images/<sha256>.jpg). The address is the image's only key: it is given only to those who can read the
piece, and it is not listed anywhere.
"""
import base64
import binascii
import hashlib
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
