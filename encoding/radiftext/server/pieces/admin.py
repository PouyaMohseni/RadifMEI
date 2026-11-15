from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone

from .models import ApiToken, Book, Gusheh, Mode, DetectJob, OnsetRun, PageImage, Piece, PieceVersion, Profile, Recording


class VersionInline(admin.TabularInline):
    model = PieceVersion
    fields = ("n", "saved_at", "saved_by", "note", "status", "size")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = True
    ordering = ("-n",)

    def size(self, v):
        return f"{len(v.rt or '')} characters"

    def has_add_permission(self, request, obj=None):
        return False


class RecordingInline(admin.TabularInline):
    model = Recording
    fields = ("n", "performer", "instrument", "url", "start", "end", "marks", "onsets")
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Piece)
class PieceAdmin(admin.ModelAdmin):
    list_display = ("title", "book", "gusheh", "status", "owner", "example", "updated_at")
    list_filter = ("status", "book", "gusheh__mode", ("example", admin.EmptyFieldListFilter))
    filter_horizontal = ("editors",)
    inlines = [RecordingInline, VersionInline]

    def save_model(self, request, obj, form, change):
        obj.save(by=request.user, note="edited in /admin/")

    def formfield_for_manytomany(self, db_field, request, **kw):
        if db_field.name == "editors":  # only people given the editor role
            kw["queryset"] = get_user_model().objects.filter(profile__role__in=[Profile.EDITOR, Profile.AGENT])
        return super().formfield_for_manytomany(db_field, request, **kw)
    formfield_overrides = {models.TextField: {"widget": forms.Textarea(attrs={"rows": 30, "cols": 110, "style": "font-family: monospace; font-size: 12px"})}}
    search_fields = ("id", "title", "folder", "owner__email", "book__name", "gusheh__name")
    readonly_fields = ("id", "book", "gusheh", "number", "page", "created_at", "updated_at", "reviewed_by", "reviewed_at")
    actions = ["approve", "send_back"]

    @admin.action(description="Approve: put in the menu")
    def approve(self, request, qs):
        n = qs.update(status=Piece.PUBLIC, reviewed_by=request.user, reviewed_at=timezone.now(), review_note="")
        self.message_user(request, f"{n} approved.")

    @admin.action(description="Send back: shared by link only")
    def send_back(self, request, qs):
        n = qs.update(status=Piece.LINK, reviewed_by=request.user, reviewed_at=timezone.now())
        self.message_user(request, f"{n} sent back.")


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "role", "can_run")
    list_editable = ("role", "can_run")
    list_filter = ("role", "can_run")
    search_fields = ("name", "user__email")
    actions = ["issue_token"]

    @admin.action(description="Issue an API token (for an agent: shown once, copy it now)")
    def issue_token(self, request, qs):
        from django.contrib import messages
        for prof in qs:
            key = ApiToken.issue(prof.user)
            self.message_user(request, f"{prof.name or prof.user.email}: {key}", messages.WARNING)


@admin.register(ApiToken)
class ApiTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "created_at", "last_used")
    readonly_fields = ("key_hash", "user", "created_at", "last_used")


@admin.register(PieceVersion)
class PieceVersionAdmin(admin.ModelAdmin):
    list_display = ("piece", "n", "saved_at", "saved_by", "note", "status")
    list_filter = ("piece__book",)
    search_fields = ("piece__id", "piece__title", "note")
    formfield_overrides = PieceAdmin.formfield_overrides
    readonly_fields = ("piece", "n", "title", "folder", "rt", "align", "status", "content_hash", "saved_by", "saved_at", "note")
    actions = ["restore"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Restore: make this the piece again (kept as a new version)")
    def restore(self, request, qs):
        done = set()
        for v in qs.order_by("-n"):
            if v.piece_id in done:
                continue
            p = v.piece
            p.title, p.folder, p.rt, p.align = v.title, v.folder, v.rt, v.align
            p.save(by=request.user, note=f"restored version {v.n}")
            done.add(v.piece_id)
        self.message_user(request, f"{len(done)} restored.")


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("name", "author", "year", "instrument", "school")
    search_fields = ("name", "author")


class GushehInline(admin.TabularInline):
    model = Gusheh
    extra = 0


@admin.register(Mode)
class ModeAdmin(admin.ModelAdmin):
    list_display = ("name", "kind")
    inlines = [GushehInline]


@admin.register(Gusheh)
class GushehAdmin(admin.ModelAdmin):
    list_display = ("name", "mode")
    list_filter = ("mode",)


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    list_display = ("piece", "n", "performer", "instrument", "host", "marks", "onsets")
    list_filter = ("host", "instrument")
    search_fields = ("performer", "url", "piece__title")
    readonly_fields = [f.name for f in Recording._meta.fields]


@admin.register(PageImage)
class PageImageAdmin(admin.ModelAdmin):
    list_display = ("piece", "n", "src", "embedded", "notes")
    readonly_fields = [f.name for f in PageImage._meta.fields]


@admin.register(OnsetRun)
class OnsetRunAdmin(admin.ModelAdmin):
    list_display = ("created_at", "by", "recording_url", "start", "end", "duration", "seconds")
    readonly_fields = [f.name for f in OnsetRun._meta.fields]


@admin.register(DetectJob)
class DetectJobAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "status", "gpu", "by", "input_name", "finished_at")
    list_filter = ("kind", "status", "gpu")
    readonly_fields = [f.name for f in DetectJob._meta.fields]
