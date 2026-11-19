"""Fills Piece.notes (the notes without the text) for every piece, in batches: after an upgrade, or with --all again."""
from django.core.management.base import BaseCommand

from pieces.models import Piece, notes_index


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="every piece, not only those without notes")

    def handle(self, *args, **opts):
        qs = Piece.objects.all() if opts["all"] else Piece.objects.filter(notes__isnull=True)
        ids = list(qs.values_list("id", flat=True))
        done = 0
        for k in range(0, len(ids), 40):
            ps = list(Piece.objects.filter(id__in=ids[k:k + 40]).only("id", "rt"))
            for p, n in zip(ps, notes_index([p.rt for p in ps])):
                Piece.objects.filter(pk=p.pk).update(notes=n)  # no save(): no version, no new name
                done += n is not None
        self.stdout.write(f"{done} of {len(ids)} pieces indexed")
