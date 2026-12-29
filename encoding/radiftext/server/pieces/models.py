"""Accounts, saved pieces, and the corpus they make.

Without an account: read only (public pieces, and a piece shared by link to whoever has the link).
With an account (a user): up to MAX_PIECES pieces of your own, private until you submit one (pending: shown as
submitted). An editor sees every submitted piece, and edits and approves the pieces a superuser assigns to them. A
superuser edits anything, assigns editors, replaces the site's examples, and is not limited. Runs on the server (the
cluster's GPU jobs and onset detection) are open only to the people a superuser lets run them (Profile.can_run).

The tables:

  Piece ── its text (rt) and alignment (align) as the editor writes them: the document itself
    ├── PieceVersion   every saved state, numbered 1, 2, 3 … (restoring one saves it again, as a new number)
    ├── Recording      the recordings in its alignment, in order (an index, made again on each save)
    └── PageImage      the page images in its alignment, in order (an index, made again on each save)
  Book ← Piece          the edition (book: During 1995), from the text's header
    └── BookPage       the edition's pages, scanned, each with its systems (staves); a piece spans some of them
  Mode ← Gusheh ← Piece the dastgah or avaz and the gusheh, from the header
  OnsetRun              onsets found by the server in an audio file (kept by the file's hash; the audio is not kept)

Piece.rt and Piece.align are the truth; Book, Mode, Gusheh, Recording and PageImage are read from them on each save
(pieces/index.py), so they are never out of step with what the editor shows.
"""
import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

MAX_VERSIONS = None  # every version is kept (people and agents edit; any state can be gone back to)

MAX_PIECES = 10
MAX_RT = 200_000
MAX_ALIGN = 2_000_000  # bytes of JSON: room for a page image or two until images get their own storage


def tokens(rt):
    """A piece's text as the history compares it: notes, signs [..], beams, slurs and box marks apart."""
    import re
    return re.findall(r"\[[^\]]*\]|<<|>>\[[^\]]*\]|[{}()]|[^\s\[{}()]+", rt or "")


def changes(old, new):
    """(tokens added, tokens taken out) from one text to the next, as `git diff --numstat` counts lines."""
    import difflib
    a, b = tokens(old), tokens(new)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    same = sum(n for _, _, n in sm.get_matching_blocks())
    return len(b) - same, len(a) - same


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def profile_of(user):
    return getattr(user, "profile", None) if user and user.is_authenticated else None


def is_agent(user):
    """An agent account: a program (a model) that reads and edits the pieces a superuser assigned to it, through the API."""
    prof = profile_of(user)
    return bool(user and user.is_authenticated and prof and prof.role == Profile.AGENT)


def is_editor(user):
    """The editor role (a superuser is above it)."""
    prof = profile_of(user)
    return bool(user and user.is_authenticated and (user.is_superuser or (prof and prof.role == Profile.EDITOR)))


def can_run(user):
    """Runs on the server: a superuser, and the people a superuser let run them."""
    prof = profile_of(user)
    return bool(user and user.is_authenticated and user.is_active and (user.is_superuser or (prof and prof.can_run)))


class Profile(models.Model):
    """The name shown beside a public piece (never the e-mail address), and what a superuser has let the person do:
    the editor role (sees every submitted piece; edits and approves the pieces assigned to them), and runs on the
    server."""
    EDITOR, AGENT = "editor", "agent"
    ROLES = [("", "user"), (EDITOR, "editor"), (AGENT, "agent (a program: edits the pieces assigned to it, approves nothing)")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    name = models.CharField(max_length=80, blank=True)
    role = models.CharField(max_length=12, choices=ROLES, blank=True, default="")
    can_run = models.BooleanField(default=False, verbose_name="may run on the server",
                                  help_text="GPU jobs on the cluster (page detection, onsets, alignment) and onset detection.")
    google_sub = models.CharField(max_length=64, blank=True, db_index=True, editable=False,
                                  help_text="The Google account this person signs in with (its id), once they have.")
    pending = models.BooleanField(default=False, verbose_name="not activated yet",
                                  help_text="Signed up with a password; the account opens when the link e-mailed to its address is opened.")

    def __str__(self):
        return self.name or self.user.email


class Book(models.Model):
    """An edition of the radif, named as a piece's header names it (book: During 1995)."""
    key = models.SlugField(max_length=60, unique=True, help_text="during-1995")
    name = models.CharField(max_length=120, unique=True, help_text="During 1995")
    author = models.CharField(max_length=120, blank=True)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    instrument = models.CharField(max_length=40, blank=True)
    school = models.CharField(max_length=40, blank=True, help_text="its notation: the font it is drawn in")

    class Meta:
        ordering = ["year", "name"]

    def __str__(self):
        return self.name


class BookPage(models.Model):
    """A scanned page of a book, in the scan's order (n from 1; a sheet of two pages is two), with its printed page
    number (label) when it has one, the image (a file of pieces/images.py) and its systems: [top, bottom] of each staff
    in the image's pixels, from the top of the page."""
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="scan_pages")
    n = models.PositiveSmallIntegerField()
    label = models.CharField(max_length=20, blank=True)
    image = models.CharField(max_length=80)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    staves = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["book", "n"]
        constraints = [models.UniqueConstraint(fields=["book", "n"], name="book_page_once")]

    def __str__(self):
        return f"{self.book} {self.n}"

    def band(self, first=None, last=None, head=False, tail=False):
        """[top, bottom] of the part of the page from system `first` to system `last` (whole page without them): half
        way to the staff above and below, the page's edge for the first and last staff. head/tail: `first`/`last` is a
        piece's own first/last system. A gusheh's title is printed in the gap just above its first staff; the next
        gusheh's title sits in the gap just below this piece's last staff. So split a piece-to-piece gap a third of the
        way down from the upper staff (not half): the title, which hangs near the lower staff, stays with its own
        gusheh and off the piece before it, while the upper piece keeps the syllables under its last staff."""
        st = [s for s in (self.staves or []) if isinstance(s, (list, tuple)) and len(s) >= 2]
        top, bot = 0, self.height
        if first and st and 1 < first <= len(st):
            a, b = st[first - 2][1], st[first - 1][0]
            top = round(a + (b - a) / 3) if head else round((a + b) / 2)
        if last and st and 1 <= last < len(st):
            a, b = st[last - 1][1], st[last][0]
            bot = round(a + (b - a) / 3) if tail else round((a + b) / 2)
        return [top, bot]


class Mode(models.Model):
    """A dastgah or an avaz."""
    DASTGAH, AVAZ = "dastgah", "avaz"
    name = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=8, choices=[(DASTGAH, "dastgah"), (AVAZ, "avaz")], default=DASTGAH)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Gusheh(models.Model):
    mode = models.ForeignKey(Mode, on_delete=models.CASCADE, related_name="gushehs")
    name = models.CharField(max_length=120)

    class Meta:
        ordering = ["mode__name", "name"]
        constraints = [models.UniqueConstraint(fields=["mode", "name"], name="gusheh_once_per_mode")]
        verbose_name_plural = "gushehs"

    def __str__(self):
        return f"{self.mode} / {self.name}"


def new_piece_id():
    while True:
        pid = "u" + secrets.token_hex(4)[:7]
        if not Piece.objects.filter(id=pid).exists():
            return pid


def same_text(a, b):
    """The same music: equal once runs of spaces and the ends of lines are evened out."""
    import re
    norm = lambda t: "\n".join(re.sub(r"[ \t]+", " ", l).strip() for l in (t or "").strip().splitlines())
    return norm(a) == norm(b)


def notes_index(texts):
    """The notes of each RadifText (notes_index.js, with Node): a list per text, or None (no Node here, or the text
    does not convert)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path
    node = shutil.which("node")
    if not node or not texts:
        return [None] * len(texts)
    try:
        r = subprocess.run([node, str(Path(__file__).with_name("notes_index.js"))], input=json.dumps(texts), capture_output=True,
                           text=True, timeout=120)
        out = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        out = None
    return out if isinstance(out, list) and len(out) == len(texts) else [None] * len(texts)


def span_words(book_id, span):
    """A span as people read it: "p. 85 system 2 | 140 – p. 86 system 1" (printed page numbers; | x: cut there)."""
    if not span:
        return "none"
    lab = dict(BookPage.objects.filter(book_id=book_id, n__in=[span["first"][0], span["last"][0]]).values_list("n", "label")) if book_id else {}
    def at(v):
        return f"p. {lab.get(v[0]) or v[0]} system {v[1]}" + (f" | {v[2]}" if len(v) > 2 else "")
    return f"{at(span['first'])} – {at(span['last'])}"


class Piece(models.Model):
    PRIVATE, LINK, PENDING, PUBLIC = "private", "link", "pending", "public"
    STATUS = [
        (PRIVATE, "Private: only its owner"),
        (LINK, "Anyone with the link"),
        (PENDING, "Public, waiting for approval"),
        (PUBLIC, "Public: in the menu"),
    ]
    id = models.CharField(primary_key=True, max_length=12, default=new_piece_id, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pieces")
    editors = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="editing", blank=True,
                                     help_text="Assigned by a superuser: they see the piece, find it in search and compare, edit it and approve it.")
    example = models.CharField(max_length=120, unique=True, null=True, blank=True,
                               help_text="The site example this piece replaces (superusers only).")
    title = models.CharField(max_length=200, blank=True)
    folder = models.CharField(max_length=200, blank=True, help_text='The menu folder: "Segah / Daramad 1".')
    rt = models.TextField(blank=True, verbose_name="music (.rt)")
    align = models.JSONField(null=True, blank=True, verbose_name="alignment (.align.json)")
    status = models.CharField(max_length=10, choices=STATUS, default=PRIVATE, db_index=True)
    # read from the header on each save (pieces/index.py)
    book = models.ForeignKey(Book, on_delete=models.SET_NULL, null=True, blank=True, related_name="pieces", editable=False)
    gusheh = models.ForeignKey(Gusheh, on_delete=models.SET_NULL, null=True, blank=True, related_name="pieces", editable=False)
    number = models.CharField(max_length=20, blank=True, editable=False)
    page = models.CharField(max_length=20, blank=True, editable=False)
    place = models.IntegerField(null=True, blank=True, editable=False,
                                help_text="where it stands in its book: page x 100 + its order among the pieces starting there")
    review_note = models.CharField(max_length=500, blank=True, help_text="Shown to the owner when a piece is sent back.")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    # proofreading, apart from who sees the piece (status): who or what transcribed it, its text as transcribed, and
    # whether a superuser has proofread it (then only a superuser changes it)
    transcriber = models.CharField(max_length=300, blank=True, help_text="Who or what transcribed it (free text: a person, a model).")
    transcription = models.TextField(blank=True, help_text="The music as the transcriber wrote it, before proofreading.")
    proofread = models.BooleanField(default=False, db_index=True)
    proofread_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    proofread_at = models.DateTimeField(null=True, blank=True)
    proof_note = models.TextField(blank=True, help_text="About the proofreading: what was changed and why (readers', agents' and people's notes).")
    proof_changes = models.JSONField(null=True, blank=True, help_text="What proofreading changed: notes, durations, signs.")
    # where it stands in its book's scanned pages (BookPage.n): from a system of one page to a system of another,
    # systems counted from 1 at the top of the page. Set by the book's division, changed by an editor in the book's
    # pages; two pieces may share a system.
    span_first_page = models.PositiveSmallIntegerField(null=True, blank=True)
    span_first_sys = models.PositiveSmallIntegerField(null=True, blank=True)
    span_last_page = models.PositiveSmallIntegerField(null=True, blank=True)
    span_last_sys = models.PositiveSmallIntegerField(null=True, blank=True)
    # a system two pieces share is cut ("|"): the piece starts at x on its first system, ends at x on its last (the
    # image's pixels from the left); none, the whole system
    span_first_x = models.PositiveIntegerField(null=True, blank=True)
    span_last_x = models.PositiveIntegerField(null=True, blank=True)
    notes = models.JSONField(null=True, blank=True, editable=False,
                             help_text="Its notes without the text ([letter, accidental, octave, dur, dots, grace, page, system, bar]): what search and compare get of a piece one may not open.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["folder", "title"]

    def __str__(self):
        return self.title or self.id

    def edited_by(self, user):
        """An editor a superuser assigned to this piece."""
        if not (user and user.is_authenticated and self.pk and (is_editor(user) or is_agent(user))):
            return False
        if hasattr(self, "_editors"):  # a list with its editors fetched (views.with_editors): no query a piece
            return any(e[0] == user.pk for e in self._editors)
        if "editors" in getattr(self, "_prefetched_objects_cache", {}):
            return any(x.pk == user.pk for x in self.editors.all())
        return self.editors.filter(pk=user.pk).exists()

    def readable_by(self, user):
        """Opened by its link: public, link and pending pieces; private ones only by the owner, its editors or a
        superuser."""
        if self.status != self.PRIVATE:
            return True
        return bool(user and user.is_authenticated and (user.is_superuser or user.pk == self.owner_id or self.edited_by(user)))

    def editable_by(self, user):
        """Its owner, a superuser, and the editors a superuser assigned to it (their saves are versions with their
        name); once proofread, a superuser only."""
        if self.proofread and not (user and user.is_authenticated and user.is_superuser):
            return False
        return bool(user and user.is_authenticated and (user.is_superuser or user.pk == self.owner_id or self.edited_by(user)))

    def approvable_by(self, user):
        """A superuser, or an editor assigned to it."""
        return bool(user and user.is_authenticated and (user.is_superuser or (self.edited_by(user) and not is_agent(user))))

    def approve(self, by):
        self.status, self.reviewed_by, self.reviewed_at, self.review_note = self.PUBLIC, by, timezone.now(), ""

    def send_back(self, by, note=""):
        self.status, self.reviewed_by, self.reviewed_at, self.review_note = self.LINK, by, timezone.now(), note[:500]

    @classmethod
    def from_db(cls, db, field_names, values):
        p = super().from_db(db, field_names, values)
        if "rt" in field_names and "notes" in field_names and p.notes is not None:
            p._indexed_rt = p.rt  # its notes are for this text: no new index unless the text changes
        return p

    def name_from_header(self):
        """A piece from a book is named by its text: folder "dastgah / gusheh", title "book, gusheh" (" (no. N)"
        when the header numbers it). Its stored title and folder are kept only when the header lacks book, gusheh or
        dastgah/avaz (a draft of one's own)."""
        from .index import header
        h = header(self.rt)
        book, gusheh, mode = (h.get("book") or "").strip(), (h.get("gusheh") or "").strip(), (h.get("dastgah") or h.get("avaz") or "").strip()
        if not (book and gusheh and mode):
            return
        num = (h.get("number") or "").strip()
        self.folder = f"{mode} / {gusheh}"[:200]
        self.title = (f"{book}, {gusheh}" + (f" (no. {num})" if num else ""))[:200]

    def save(self, *args, by=None, note="", **kw):
        """Saves, indexes, and keeps the state as a new version when the music, alignment or name changed: all in one
        transaction, so one commit (each commit waits on the disk)."""
        from django.db import transaction
        from .index import reindex
        self.name_from_header()
        if self.rt != getattr(self, "_indexed_rt", None):
            self.notes = notes_index([self.rt])[0]
            self._indexed_rt = self.rt
        with transaction.atomic():
            super().save(*args, **kw)
            reindex(self)
            event = getattr(self, "_proof_event", "")  # proofread (or taken back): a step in the history of its own
            self._proof_event = ""
            self.keep_version(by, ("; ".join(x for x in (note, event) if x)) if event else note, force=bool(event))

    def span_value(self):
        """{"first": [page, system(, x)], "last": [page, system(, x)]}, or None: on no pages."""
        if not (self.span_first_page and self.span_first_sys and self.span_last_page and self.span_last_sys):
            return None
        return {"first": [self.span_first_page, self.span_first_sys] + ([self.span_first_x] if self.span_first_x is not None else []),
                "last": [self.span_last_page, self.span_last_sys] + ([self.span_last_x] if self.span_last_x is not None else [])}

    def set_span(self, span):
        v = span or {}
        f, l = (list(v.get("first") or []) + [None] * 3)[:3], (list(v.get("last") or []) + [None] * 3)[:3]
        (self.span_first_page, self.span_first_sys, self.span_first_x), (self.span_last_page, self.span_last_sys, self.span_last_x) = f, l

    def content_hash(self):
        import json
        return sha(json.dumps([self.title, self.folder, self.rt, self.align], sort_keys=True, ensure_ascii=False))

    def keep_version(self, by=None, note="", force=False):
        h = self.content_hash()
        prev = self.versions.order_by("-n").first()
        span = self.span_value()
        # a new crop (where it stands on the book's pages) is a version of its own, waiting for a superuser's approval
        moved = bool(prev) and prev.span != span
        if moved:
            say = f"crop {span_words(self.book_id, prev.span)} → {span_words(self.book_id, span)}"
            note = f"{note}; {say}" if note else say
        if prev and not moved and not force and (prev.content_hash == h or ((prev.title, prev.folder, prev.align) == (self.title, self.folder, self.align)
                                                         and same_text(prev.rt, self.rt))):  # spaces or line ends alone are no change
            if prev.status != self.status:
                PieceVersion.objects.filter(pk=prev.pk).update(status=self.status)
            return prev
        # approving (or taking it back), or the proofreading's own notes, with the music unchanged: no new version (it
        # would change nothing); the last one takes the new state and says so
        bare = lambda a: {k: v for k, v in a.items() if k != "proof"} if isinstance(a, dict) else a
        # (a new name alone, as one taken from the header, is no new version either: the last one takes it)
        if prev and not moved and bare(prev.align) == bare(self.align) and same_text(prev.rt, self.rt):
            upd = {"align": self.align, "status": self.status, "content_hash": h, "title": self.title, "folder": self.folder}
            if force and note and note not in prev.note:
                upd["note"] = ((prev.note + "; " if prev.note else "") + note)[:200]
            PieceVersion.objects.filter(pk=prev.pk).update(**upd)
            return prev
        add, rem = changes(prev.rt, self.rt) if prev else (len(tokens(self.rt)), 0)
        v = PieceVersion.objects.create(piece=self, n=(prev.n + 1 if prev else 1), title=self.title, folder=self.folder,
                                        rt=self.rt, align=self.align, status=self.status, content_hash=h,
                                        saved_by=by if by and by.pk else None, note=note[:200], added=add, removed=rem, span=span)
        if moved:
            own = bool(by and by.pk and by.is_superuser and not is_agent(by))  # a superuser's own change: approved as made
            PieceVersion.objects.filter(pk=v.pk).update(crop=PieceVersion.APPROVED if own else PieceVersion.PENDING,
                                                        crop_by=by if own else None, crop_at=timezone.now() if own else None)
        if MAX_VERSIONS:
            old = list(self.versions.order_by("-n").values_list("pk", flat=True)[MAX_VERSIONS:])
            first = self.versions.order_by("n").values_list("pk", flat=True).first()
            PieceVersion.objects.filter(pk__in=[x for x in old if x != first]).delete()
        return v


class PieceVersion(models.Model):
    """A saved state of a piece. Nothing is lost by a save: the state before it is a version too."""
    piece = models.ForeignKey(Piece, on_delete=models.CASCADE, related_name="versions")
    n = models.PositiveIntegerField()
    title = models.CharField(max_length=200, blank=True)
    folder = models.CharField(max_length=200, blank=True)
    rt = models.TextField(blank=True)
    align = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Piece.STATUS, default=Piece.PRIVATE)
    content_hash = models.CharField(max_length=64)
    saved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    saved_at = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=200, blank=True)
    span = models.JSONField(null=True, blank=True, help_text="Where it stood on its book's pages (Piece.span_value).")
    PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"
    crop = models.CharField(max_length=10, blank=True, default="", choices=[("", "no new crop"), (PENDING, "waiting for approval"), (APPROVED, "approved"), (REJECTED, "rejected")],
                            help_text="A new crop (span) in this version: waiting, approved or rejected by a superuser.")
    crop_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    crop_at = models.DateTimeField(null=True, blank=True)
    added = models.PositiveIntegerField(default=0, help_text="Tokens added since the version before.")
    removed = models.PositiveIntegerField(default=0, help_text="Tokens taken out since the version before.")

    class Meta:
        ordering = ["piece", "-n"]
        constraints = [models.UniqueConstraint(fields=["piece", "n"], name="version_number_once")]

    def __str__(self):
        return f"{self.piece} v{self.n}"


class Recording(models.Model):
    """A recording in a piece's alignment (an index: the alignment is the truth)."""
    piece = models.ForeignKey(Piece, on_delete=models.CASCADE, related_name="recordings")
    n = models.PositiveSmallIntegerField()
    url = models.URLField(max_length=500)
    host = models.CharField(max_length=20, blank=True, help_text="youtube, soundcloud …")
    performer = models.CharField(max_length=200, blank=True)
    instrument = models.CharField(max_length=60, blank=True)
    source = models.CharField(max_length=300, blank=True)
    start = models.FloatField(null=True, blank=True)
    end = models.FloatField(null=True, blank=True)
    marks = models.PositiveIntegerField(default=0, help_text="notes tied to a time")
    onsets = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["piece", "n"]

    def __str__(self):
        return self.performer or self.url


class PageImage(models.Model):
    """A page image in a piece's alignment (an index). src is a path or address; an image added from a computer is kept
    inside the alignment and marked embedded."""
    piece = models.ForeignKey(Piece, on_delete=models.CASCADE, related_name="pages")
    n = models.PositiveSmallIntegerField()
    src = models.CharField(max_length=500, blank=True)
    embedded = models.BooleanField(default=False)
    notes = models.PositiveIntegerField(default=0, help_text="notes tied to a place on the page")

    class Meta:
        ordering = ["piece", "n"]


class OnsetRun(models.Model):
    """Onsets the server found in an audio file, by the file's hash and the range: the same file is not read twice."""
    audio_sha = models.CharField(max_length=64)
    start = models.FloatField(default=0)
    end = models.FloatField(null=True, blank=True)
    duration = models.FloatField(help_text="seconds of audio read")
    onsets = models.JSONField()
    recording_url = models.CharField(max_length=500, blank=True)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    seconds = models.FloatField(default=0, help_text="time the server took")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["audio_sha", "start", "end"])]


class ApiToken(models.Model):
    """What the editor sends (Authorization: Bearer …) once signed in. Only its hash is kept. A research token (scope
    "research") opens the research API alone (counts and shares, never a piece's text), with calls limited per minute
    and per day: the one a person gives an agent."""
    FULL, RESEARCH = "", "research"
    key_hash = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_tokens")
    created_at = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True, blank=True)
    scope = models.CharField(max_length=10, blank=True, default=FULL, choices=[(FULL, "editor (everything)"), (RESEARCH, "research API only")])
    name = models.CharField(max_length=80, blank=True, help_text="What the person called it (a research token).")
    per_minute = models.PositiveIntegerField(null=True, blank=True, help_text="Research calls a minute (empty: the server's default).")
    per_day = models.PositiveIntegerField(null=True, blank=True, help_text="Research calls a day (empty: the server's default).")
    expires_at = models.DateTimeField(null=True, blank=True, help_text="An app's access token (OAuth) ends; others do not.")
    grant = models.ForeignKey("OAuthGrant", null=True, blank=True, on_delete=models.CASCADE, related_name="tokens",
                              help_text="The connected app this access token belongs to (OAuth).")

    @classmethod
    def issue(cls, user, **kw):
        key = secrets.token_urlsafe(32)
        tok = cls.objects.create(key_hash=sha(key), user=user, **kw)
        return (key, tok) if kw else key


class OAuthClient(models.Model):
    """An app that registered itself (OAuth dynamic client registration), such as claude.ai's connector: a public
    client (no secret) that must use PKCE and send back to one of its own addresses."""
    client_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120, blank=True)
    redirect_uris = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name or self.client_id


class OAuthGrant(models.Model):
    """A person's connection of one app (approved once, so the next sign-in asks nothing): its refresh token, and the
    access tokens it has been given. Disconnecting deletes it, and with it every token."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="oauth_grants")
    client = models.ForeignKey(OAuthClient, on_delete=models.CASCADE, related_name="grants")
    scope = models.CharField(max_length=40, default="research")
    refresh_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    refresh_expires = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [("user", "client")]


class OAuthCode(models.Model):
    """An authorization code: one use, ten minutes, bound to the PKCE challenge and the address it was sent to."""
    code_hash = models.CharField(max_length=64, unique=True)
    grant = models.ForeignKey(OAuthGrant, on_delete=models.CASCADE, related_name="codes")
    redirect_uri = models.TextField()
    challenge = models.CharField(max_length=128)
    resource = models.TextField(blank=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)


def new_job_id():
    return secrets.token_hex(8)


class DetectJob(models.Model):
    """A detection the server hands to a worker (a Kubernetes Job): the staves and noteheads of a page image, or the
    onsets of a recording. The same file with the same settings is not run twice."""
    PAGE, ONSETS, ALIGN = "page", "onsets", "align"
    QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"
    id = models.CharField(primary_key=True, max_length=16, default=new_job_id, editable=False)
    kind = models.CharField(max_length=8, choices=[(PAGE, "page"), (ONSETS, "onsets"), (ALIGN, "align")])
    status = models.CharField(max_length=8, default=QUEUED, db_index=True,
                              choices=[(QUEUED, "queued"), (RUNNING, "running"), (DONE, "done"), (FAILED, "failed")])
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    input_sha = models.CharField(max_length=64, db_index=True)
    params = models.JSONField(default=dict, blank=True)
    input_name = models.CharField(max_length=200, blank=True, help_text="the file as it was sent")
    token_hash = models.CharField(max_length=64, editable=False, help_text="the worker's secret, hashed")
    k8s_name = models.CharField(max_length=63, blank=True, help_text="the Kubernetes Job")
    gpu = models.BooleanField(default=False, help_text="sent to a GPU node")
    result = models.JSONField(null=True, blank=True)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "detection job"
