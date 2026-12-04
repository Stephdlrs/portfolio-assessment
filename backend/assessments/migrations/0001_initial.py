import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Assessment",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("submission_id", models.UUIDField(editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("answers", models.JSONField(editable=False)),
                ("result", models.JSONField(editable=False)),
            ],
        ),
        migrations.RunSQL(
            sql=[
                """CREATE TRIGGER assessment_prevent_update
                   BEFORE UPDATE ON assessments_assessment
                   BEGIN SELECT RAISE(ABORT, 'Completed assessments are immutable'); END""",
                """CREATE TRIGGER assessment_prevent_delete
                   BEFORE DELETE ON assessments_assessment
                   BEGIN SELECT RAISE(ABORT, 'Completed assessments are immutable'); END""",
            ],
            reverse_sql=[
                "DROP TRIGGER assessment_prevent_update",
                "DROP TRIGGER assessment_prevent_delete",
            ],
        ),
    ]
