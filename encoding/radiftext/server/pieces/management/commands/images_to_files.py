"""Takes the page images kept inside pieces' alignments (and their versions) out into files (pieces/images.py).

  python manage.py images_to_files --base https://radif.example.org [--dry-run]
"""
import copy
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from pieces.images import take_out
from pieces.models import Piece, PieceVersion


class Command(BaseCommand):
    help = "Page images inside alignments → files on the server."

    def add_arguments(self, parser):
        parser.add_argument("--base", default="", help="the server's public address (default: API_URL)")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, base, dry_run, **kw):
        base = (base or settings.API_URL).rstrip("/")
        if not base.startswith("https://") and not base.startswith("http://"):
            raise CommandError("Give --base https://… (or set API_URL).")
        before = after = pieces = versions = images = 0
        for model, label in ((Piece, "piece"), (PieceVersion, "version")):
            for obj in model.objects.exclude(align=None).iterator():
                a = obj.align
                if not isinstance(a, dict) or "data:" not in json.dumps(a.get("page") or {})[:200000]:
                    continue
                b = copy.deepcopy(a)
                n = take_out(b, base)
                if not n:
                    continue
                before += len(json.dumps(a)); after += len(json.dumps(b)); images += n
                if label == "piece":
                    pieces += 1
                else:
                    versions += 1
                if not dry_run:  # the alignment only: no new version, no new date
                    model.objects.filter(pk=obj.pk).update(align=b)
        self.stdout.write(f"{pieces} pieces and {versions} versions, {images} images: alignments {before // 1000} kB → {after // 1000} kB"
                          + (" (dry run)" if dry_run else ""))
