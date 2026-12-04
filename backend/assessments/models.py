from uuid import uuid4

from django.db import models


class Assessment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    submission_id = models.UUIDField(unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    answers = models.JSONField(editable=False)
    result = models.JSONField(editable=False)
