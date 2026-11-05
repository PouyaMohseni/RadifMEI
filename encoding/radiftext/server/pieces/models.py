"""Accounts and saved pieces.

Without an account: read only (public pieces, and a piece shared by link to whoever has the link).
With an account: up to MAX_PIECES pieces of your own. A user may make a piece public: it waits (pending) until a
superuser approves it. A superuser edits anything, replaces the site's examples, and is not limited.
"""
import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

MAX_PIECES = 10
MAX_RT = 200_000
MAX_ALIGN = 2_000_000  # bytes of JSON: room for a page image or two until images get their own storage


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Profile(models.Model):
    """The name shown beside a public piece (never the e-mail address)."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    name = models.CharField(max_length=80, blank=True)

    def __str__(self):
        return self.name or self.user.email


def new_piece_id():
    while True:
        pid = "u" + secrets.token_hex(4)[:7]
        if not Piece.objects.filter(id=pid).exists():
            return pid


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
    example = models.CharField(max_length=120, unique=True, null=True, blank=True,
                               help_text="The site example this piece replaces (superusers only).")
    title = models.CharField(max_length=200, blank=True)
    folder = models.CharField(max_length=200, blank=True, help_text='The menu folder: "Segah / Daramad 1".')
    rt = models.TextField(blank=True, verbose_name="music (.rt)")
    align = models.JSONField(null=True, blank=True, verbose_name="alignment (.align.json)")
    status = models.CharField(max_length=10, choices=STATUS, default=PRIVATE, db_index=True)
    review_note = models.CharField(max_length=500, blank=True, help_text="Shown to the owner when a piece is sent back.")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["folder", "title"]

    def __str__(self):
        return self.title or self.id

    def readable_by(self, user):
        """Opened by its link: public, link and pending pieces; private ones only by the owner or a superuser."""
        if self.status != self.PRIVATE:
            return True
        return bool(user and user.is_authenticated and (user.is_superuser or user.pk == self.owner_id))

    def editable_by(self, user):
        return bool(user and user.is_authenticated and (user.is_superuser or user.pk == self.owner_id))

    def approve(self, by):
        self.status, self.reviewed_by, self.reviewed_at, self.review_note = self.PUBLIC, by, timezone.now(), ""

    def send_back(self, by, note=""):
        self.status, self.reviewed_by, self.reviewed_at, self.review_note = self.LINK, by, timezone.now(), note[:500]


class ApiToken(models.Model):
    """What the editor sends (Authorization: Bearer …) once signed in. Only its hash is kept."""
    key_hash = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_tokens")
    created_at = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True, blank=True)

    @classmethod
    def issue(cls, user):
        key = secrets.token_urlsafe(32)
        cls.objects.create(key_hash=sha(key), user=user)
        return key
