from django import forms
from django.contrib import admin
from django.db import models
from django.utils import timezone

from .models import ApiToken, Piece, Profile


@admin.register(Piece)
class PieceAdmin(admin.ModelAdmin):
    list_display = ("title", "folder", "status", "owner", "example", "updated_at")
    list_filter = ("status", ("example", admin.EmptyFieldListFilter))
    formfield_overrides = {models.TextField: {"widget": forms.Textarea(attrs={"rows": 30, "cols": 110, "style": "font-family: monospace; font-size: 12px"})}}
    search_fields = ("id", "title", "folder", "owner__email")
    readonly_fields = ("id", "created_at", "updated_at", "reviewed_by", "reviewed_at")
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
    list_display = ("name", "user")
    search_fields = ("name", "user__email")


@admin.register(ApiToken)
class ApiTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "created_at", "last_used")
    readonly_fields = ("key_hash", "user", "created_at", "last_used")
