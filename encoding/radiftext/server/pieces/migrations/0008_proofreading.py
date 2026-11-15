from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
from django.utils.dateparse import parse_datetime


def carry_over(apps, schema_editor):
    """The proofreading that lived in align.proof: its reader, reading, approval (by whom, when), note and changes."""
    Piece = apps.get_model("pieces", "Piece")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Profile = apps.get_model("pieces", "Profile")
    for p in Piece.objects.exclude(align__isnull=True):
        pr = (p.align or {}).get("proof") if isinstance(p.align, dict) else None
        if not pr:
            continue
        p.transcriber = (pr.get("reader") or "")[:300]
        p.transcription = pr.get("reading") or ""
        p.proof_note = (pr.get("note") or "")[:1000]
        p.proof_changes = pr.get("stats")
        if pr.get("status") == "approved":
            p.proofread = True
            by = pr.get("by") or ""
            u = User.objects.filter(email=by).first() if by else None
            if not u and by:
                prof = Profile.objects.filter(name=by).first()
                u = User.objects.filter(pk=prof.user_id).first() if prof else None
            p.proofread_by = u or User.objects.filter(is_superuser=True).order_by("pk").first()
            p.proofread_at = parse_datetime(pr.get("at") or "") or p.updated_at
        Piece.objects.filter(pk=p.pk).update(transcriber=p.transcriber, transcription=p.transcription, proof_note=p.proof_note,
                                             proof_changes=p.proof_changes, proofread=p.proofread, proofread_by=p.proofread_by,
                                             proofread_at=p.proofread_at)


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("pieces", "0007_place_in_book"),
    ]
    operations = [
        migrations.AddField("piece", "transcriber", models.CharField(blank=True, max_length=300, help_text="Who or what transcribed it (free text: a person, a model).")),
        migrations.AddField("piece", "transcription", models.TextField(blank=True, help_text="The music as the transcriber wrote it, before proofreading.")),
        migrations.AddField("piece", "proofread", models.BooleanField(db_index=True, default=False)),
        migrations.AddField("piece", "proofread_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
        migrations.AddField("piece", "proofread_at", models.DateTimeField(blank=True, null=True)),
        migrations.AddField("piece", "proof_note", models.CharField(blank=True, max_length=1000, help_text="About the proofreading: what was changed and why.")),
        migrations.AddField("piece", "proof_changes", models.JSONField(blank=True, null=True, help_text="What proofreading changed: notes, durations, signs.")),
        migrations.RunPython(carry_over, migrations.RunPython.noop),
    ]
