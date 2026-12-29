"""Loads a book's scanned pages, and where its pieces stand on them, from a folder made by the book's division
(radif-omr): manifest.json and one image per page.

    manifest.json: {"book": "Vohdani 1997",
                    "pages": [{"n": 56, "label": "54", "file": "p056.jpg", "staves": [[top, bottom], ...]}, ...],
                    "spans": [{"mode": "Shur", "number": "1", "gusheh": "Daramad-e avval", "first": [56, 2], "last": [56, 3]}, ...]}

    python manage.py import_book_pages <folder> [--replace-spans]

A page already there is replaced. A piece's span is set only where it has none (an editor's change is kept), unless
--replace-spans. A span is matched to the piece of the same dastgah and number, else of the same gusheh name.
"""
import json
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from pieces.images import keep
from pieces.models import Book, BookPage, Piece


def jpeg_size(raw):
    i = 2
    while i < len(raw) - 9:
        if raw[i] != 0xFF:
            i += 1
            continue
        m = raw[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(raw[i + 7:i + 9], "big"), int.from_bytes(raw[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(raw[i + 2:i + 4], "big")
    return None


class Command(BaseCommand):
    help = "Loads a book's scanned pages and its pieces' spans (see the module's text)."

    def add_arguments(self, parser):
        parser.add_argument("folder")
        parser.add_argument("--replace-spans", action="store_true")

    def handle(self, folder, replace_spans=False, **kw):
        d = Path(folder)
        m = json.loads((d / "manifest.json").read_text())
        book = Book.objects.filter(name=m["book"]).first()
        if not book:
            raise CommandError(f"No book named {m['book']!r}.")
        pieces = list(Piece.objects.filter(book=book, gusheh__isnull=False).select_related("gusheh__mode"))
        # a span: whole systems on pages of this manifest, its first not after its last
        nsys = {int(pg["n"]): max(1, len(pg.get("staves") or [])) for pg in m.get("pages", [])}
        ok = lambda sp: (all(isinstance(x, list) and len(x) == 2 and x[0] in nsys and 1 <= x[1] <= nsys[x[0]] for x in (sp["first"], sp["last"]))
                         and tuple(sp["first"]) <= tuple(sp["last"]))
        by_num, by_name, missed, bad = {}, {}, 0, 0
        for sp in m.get("spans", []):
            if not ok(sp):
                bad += 1
                continue
            same = [p for p in pieces if p.gusheh.mode.name == sp.get("mode") and p.number == str(sp.get("number"))]
            if len(same) == 1:
                by_num.setdefault(same[0].id, (same[0], []))[1].append(sp)
                continue
            same = [p for p in pieces if p.gusheh.mode.name == sp.get("mode") and p.gusheh.name == sp.get("gusheh")]
            if len(same) == 1:
                by_name.setdefault(same[0].id, (same[0], []))[1].append(sp)
            else:
                missed += 1
        # by its number first; by its gusheh's name only a piece no number found, and only once. One piece in two
        # spans by number (a piece the reading cut in two): from the first's start to the last's end
        matched = []
        for pid, (p, sps) in by_num.items():
            matched.append((p, {"first": min(x["first"] for x in sps), "last": max(x["last"] for x in sps)}))
        for pid, (p, sps) in by_name.items():
            if pid in by_num:
                continue
            if len(sps) == 1:
                matched.append((p, sps[0]))
            else:
                missed += len(sps)
        # how the pieces' page numbers stand to the scan's (reported, not used)
        offs = Counter(int(p.page) - sp["first"][0] for p, sp in matched if p.page.isdigit())
        off = offs.most_common(1)[0][0] if offs else None
        n_pages = 0
        for pg in m.get("pages", []):
            raw = (d / pg["file"]).read_bytes()
            name = keep(raw)
            size = jpeg_size(raw) if name and name.endswith(".jpg") else None
            if not name or not size:
                raise CommandError(f"{pg['file']}: not a JPEG image.")
            n = int(pg["n"])
            label = pg.get("label") or ""  # printed page numbers only from the manifest: the pieces' pages mix printed and scan numbers
            BookPage.objects.update_or_create(book=book, n=n, defaults=dict(
                label=str(label)[:20], image=name, width=size[0], height=size[1],
                staves=[[round(v) for v in st[:3]] for st in pg.get("staves") or []]))  # [top, bottom(, cut above)]
            n_pages += 1
        set_n = kept = 0
        for p, sp in matched:
            if p.span_first_page and not replace_spans:
                kept += 1
                continue
            (p.span_first_page, p.span_first_sys), (p.span_last_page, p.span_last_sys) = sp["first"], sp["last"]
            p.save(update_fields=["span_first_page", "span_first_sys", "span_last_page", "span_last_sys", "updated_at"])
            set_n += 1
        self.stdout.write(f"{book.name}: {n_pages} pages (printed page = scan page {'+' if (off or 0) >= 0 else ''}{off}); "
                          f"spans set {set_n}, kept {kept}, not matched {missed}, not whole systems {bad}")
