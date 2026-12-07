"""
Private per-user library: bookmark collections, bookmarks of published
verses, hadith and tafsir passages (by canonical key), and reading progress.
"""

from django.conf import settings
from django.db import models


class BookmarkCollection(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name', 'id']


class Bookmark(models.Model):
    class Kind(models.TextChoices):
        QURAN_VERSE = 'quran_verse'
        HADITH = 'hadith'
        TAFSIR = 'tafsir'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    target_key = models.CharField(max_length=255)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    # Derived from published data when the bookmark is created.
    label = models.TextField()
    collection = models.ForeignKey(
        BookmarkCollection, null=True, blank=True, on_delete=models.SET_NULL, related_name='bookmarks',
    )
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(fields=['user', 'target_key'], name='library_bookmark_unique'),
        ]


class ReadingProgress(models.Model):
    class Kind(models.TextChoices):
        QURAN = 'quran'
        HADITH = 'hadith'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    kind = models.CharField(max_length=8, choices=Kind.choices)
    position_key = models.CharField(max_length=255)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'kind'], name='library_progress_unique'),
        ]
