from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("pieces", "0005_align_jobs"),
    ]

    operations = [
        migrations.AddField(
            model_name="profile",
            name="role",
            field=models.CharField(blank=True, choices=[("", "user"), ("editor", "editor")], default="", max_length=12),
        ),
        migrations.AddField(
            model_name="profile",
            name="can_run",
            field=models.BooleanField(default=False, verbose_name="may run on the server",
                                      help_text="GPU jobs on the cluster (page detection, onsets, alignment) and onset detection."),
        ),
        migrations.AddField(
            model_name="piece",
            name="editors",
            field=models.ManyToManyField(blank=True, help_text="Assigned by a superuser: they see the piece, find it in search and compare, edit it and approve it.",
                                         related_name="editing", to=settings.AUTH_USER_MODEL),
        ),
    ]
