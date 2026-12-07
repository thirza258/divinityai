import uuid

from django.conf import settings
from django.db import models


class UtilityPreference(models.Model):
    """A signed-in user's utility settings (prayer method, location, Hijri convention, …)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    settings = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)


class UtilityCalculation(models.Model):
    """A saved calculation: the validated input and the server-computed result."""

    KINDS = [('zakat', 'Zakat'), ('inheritance', 'Inheritance')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    kind = models.CharField(max_length=11, choices=KINDS)
    label = models.CharField(max_length=120, blank=True)
    input = models.JSONField()
    result = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['user', '-created_at'])]
