"""Research workspaces, evidence, tasks, notes and reports.

Canonical source records live in the ``knowledge`` app.  Research rows only
reference them by canonical key or by a copied excerpt with provenance, so
user annotations can never alter canonical source text.
"""

import uuid

from django.conf import settings
from django.db import models


class ResearchWorkspace(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft'
        ACTIVE = 'active'
        COMPLETED = 'completed'
        ARCHIVED = 'archived'

    class Visibility(models.TextChoices):
        PRIVATE = 'private'
        SHARED = 'shared'
        PUBLIC = 'public'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='research_workspaces')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    question = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    visibility = models.CharField(max_length=8, choices=Visibility.choices, default=Visibility.PRIVATE)
    shared_with = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='shared_research_workspaces',
    )
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-id']
        indexes = [models.Index(fields=['user', '-updated_at'])]

    def __str__(self):
        return self.title


class ResearchSource(models.Model):
    """A source attached to a workspace, with the excerpt that was saved."""

    class Kind(models.TextChoices):
        QURAN = 'quran'
        HADITH = 'hadith'
        TAFSIR = 'tafsir'
        DICTIONARY = 'dictionary'
        EXTERNAL = 'external'
        NOTE = 'note'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(ResearchWorkspace, on_delete=models.CASCADE, related_name='sources')
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    kind = models.CharField(max_length=12, choices=Kind.choices)
    source_key = models.CharField(max_length=255, blank=True)
    label = models.CharField(max_length=255)
    reference = models.CharField(max_length=255, blank=True)
    snippet = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    provenance = models.CharField(
        max_length=16, default='source',
        choices=[('source', 'Source'), ('editorial', 'Editorial metadata'), ('user', 'User supplied')],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [models.Index(fields=['workspace', 'kind'])]
        constraints = [
            models.UniqueConstraint(
                fields=['workspace', 'kind', 'source_key', 'reference'],
                name='research_source_unique',
            ),
        ]

    def __str__(self):
        return f'{self.label} ({self.reference or self.source_key})'


class ResearchNote(models.Model):
    """A user annotation. Never modifies canonical source content."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(ResearchWorkspace, on_delete=models.CASCADE, related_name='notes')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='research_notes')
    source = models.ForeignKey(ResearchSource, null=True, blank=True, on_delete=models.SET_NULL, related_name='notes')
    source_key = models.CharField(max_length=255, blank=True)
    quote = models.TextField(blank=True, help_text='Highlighted source excerpt.')
    note = models.TextField()
    tags = models.JSONField(default=list, blank=True)
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['workspace', '-created_at'])]


class ResearchTask(models.Model):
    class Status(models.TextChoices):
        AWAITING_PLAN = 'awaiting_plan'
        READY = 'ready'
        RUNNING = 'running'
        COMPLETED = 'completed'
        CANCELLED = 'cancelled'
        FAILED = 'failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(ResearchWorkspace, on_delete=models.CASCADE, related_name='tasks')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    question = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.AWAITING_PLAN)
    plan = models.JSONField(default=dict, blank=True)
    budget = models.JSONField(default=dict, blank=True)
    usage = models.JSONField(default=dict, blank=True)
    result = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['workspace', '-created_at']), models.Index(fields=['status'])]


class ResearchStep(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending'
        RUNNING = 'running'
        COMPLETED = 'completed'
        SKIPPED = 'skipped'
        FAILED = 'failed'
        CANCELLED = 'cancelled'

    task = models.ForeignKey(ResearchTask, on_delete=models.CASCADE, related_name='steps')
    index = models.PositiveSmallIntegerField()
    key = models.CharField(max_length=40)
    label = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    detail = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['index']
        constraints = [
            models.UniqueConstraint(fields=['task', 'index'], name='research_step_unique'),
        ]


class ResearchReport(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft'
        READY = 'ready'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(ResearchWorkspace, on_delete=models.CASCADE, related_name='reports')
    task = models.ForeignKey(ResearchTask, null=True, blank=True, on_delete=models.SET_NULL, related_name='reports')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    title = models.CharField(max_length=300)
    content_md = models.TextField()
    citations = models.JSONField(default=list, blank=True)
    audit = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.READY)
    edited = models.BooleanField(default=False, help_text='Edited by a user after generation.')
    generated_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-generated_at', '-id']
        indexes = [models.Index(fields=['workspace', '-generated_at'])]