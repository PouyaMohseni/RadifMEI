"""python manage.py load_examples [DIR] [--force]: the site's examples (examples/*.rt and *.align.json) become pieces
that superusers edit (in the editor: Save this piece › Site example; or here in /admin/). The editor shows these
versions instead of its built-in copies. An example already here is kept, unless --force."""
import json
import re
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from pieces.models import Piece

HERE = Path(__file__).resolve().parents[3]


def header(text, key):
    m = re.search(rf"^{key}:\s*(.+)$", text, re.M)
    return m.group(1).strip() if m else ""


class Command(BaseCommand):
    help = "Load the site's examples as pieces superusers can edit."

    def add_arguments(self, parser):
        # beside manage.py on the server (the package carries them); in the project, the editor's own examples/
        here = HERE / "examples"
        parser.add_argument("dir", nargs="?", default=str(here if here.is_dir() else HERE.parent / "examples"))
        parser.add_argument("--force", action="store_true", help="Replace examples already loaded (their edits are lost).")
        parser.add_argument("--only", default="", help="Just these examples (names, comma-separated).")

    def handle(self, dir, force, only, **kw):
        src = Path(dir)
        if not src.is_dir():
            raise CommandError(f"No folder {src}")
        owner = get_user_model().objects.filter(is_superuser=True).order_by("date_joined").first()
        if not owner:
            raise CommandError("Make a superuser first: python manage.py superuser you@example.org")
        made = kept = 0
        wanted = {x.strip() for x in only.split(",") if x.strip()}
        for rt in sorted(src.glob("*.rt")):
            name = rt.stem
            if wanted and name not in wanted:
                continue
            text = rt.read_text()
            al = src / f"{name}.align.json"
            align = json.loads(al.read_text()) if al.exists() else None
            dg, gu, book = header(text, "dastgah"), header(text, "gusheh"), header(text, "book")
            p = Piece.objects.filter(example=name).first()
            if p and not force:
                kept += 1
                continue
            p = p or Piece(example=name, owner=owner)
            p.title = book or name
            p.folder = " / ".join(x for x in (dg, gu) if x)
            p.rt, p.align, p.status = text, align, Piece.PUBLIC
            p.save(by=owner, note="loaded from the site's examples")
            made += 1
        self.stdout.write(f"{made} examples loaded, {kept} kept as they were.")
