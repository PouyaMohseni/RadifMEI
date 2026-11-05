from django.core.management.base import BaseCommand

from pieces.index import reindex
from pieces.models import Piece


class Command(BaseCommand):
    help = "Reads every piece's header and alignment into the corpus tables again, and keeps its state as a version."

    def handle(self, *args, **opts):
        n = 0
        for p in Piece.objects.all():
            reindex(p)
            p.keep_version(note="kept when versions began" if not p.versions.exists() else "")
            n += 1
        self.stdout.write(f"{n} pieces indexed.")
