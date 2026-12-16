from __future__ import annotations

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("django_ai_sdk", "0011_agentsettings_oversight_policy"),
    ]

    operations = [
        migrations.CreateModel(
            name="AgentLimits",
            fields=[
                (
                    "agent",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="limits",
                        serialize=False,
                        to="django_ai_sdk.agentsettings",
                    ),
                ),
                ("compaction", models.BooleanField(blank=True, null=True)),
                (
                    "max_total_tokens",
                    models.PositiveIntegerField(
                        blank=True,
                        null=True,
                    ),
                ),
                (
                    "remind_within_steps",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        null=True,
                    ),
                ),
                ("backup_answer", models.BooleanField(default=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name_plural": "agent limits",
            },
        ),
    ]
