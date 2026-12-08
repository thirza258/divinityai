from decimal import Decimal

from django.db import models


class LLMUsage(models.Model):
    """One model call: latency, token usage and estimated cost.

    Only operational metadata is stored. Prompts and model output are never
    recorded here.
    """

    class Status(models.TextChoices):
        OK = 'ok'
        FALLBACK = 'fallback'
        ERROR = 'error'

    provider = models.CharField(max_length=40, default='openrouter')
    model = models.CharField(max_length=120, blank=True)
    purpose = models.CharField(max_length=40, default='generation')
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    estimated_cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal('0'))
    latency_ms = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OK)
    error_type = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['-created_at']),
            models.Index(fields=['provider', 'model']),
            models.Index(fields=['status', '-created_at']),
        ]

    def __str__(self):
        return f"{self.provider}/{self.model or '?'} {self.status} {self.total_tokens}t"