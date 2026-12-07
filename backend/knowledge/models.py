"""
Provenance-aware Islamic knowledge database.

Every scholarly record belongs to exactly one :class:`DatasetVersion`.
Old versions are kept, so any earlier state can be reproduced; corrections
arrive as a new dataset version, never as an in-place edit of source text.

Canonical source text (verse, hadith, translation and tafsir text) cannot be
changed through ordinary model or queryset operations.  Importers write
inside :func:`ingestion_context`.  See ``docs/knowledge-datasets.md``.
"""

import contextvars
from contextlib import contextmanager

from django.conf import settings
from django.db import models
from django.db.models import Q

from .keys import quran_key

_ingesting = contextvars.ContextVar('knowledge_ingesting', default=False)


@contextmanager
def ingestion_context():
    """Allow writes to canonical text fields (used by importers only)."""
    token = _ingesting.set(True)
    try:
        yield
    finally:
        _ingesting.reset(token)


class CanonicalTextChanged(Exception):
    """Raised when canonical source text would change outside ingestion."""


def _guard_canonical_fields(model, fields):
    changed = sorted(set(fields) & set(model.CANONICAL_TEXT_FIELDS))
    if changed and not _ingesting.get():
        raise CanonicalTextChanged(
            f"{model.__name__}.{', '.join(changed)} is canonical source text and "
            f"cannot be changed; import a corrected dataset version instead."
        )


# ======================================================================
# Dataset registry
# ======================================================================

class DatasetVersionQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=DatasetVersion.Status.INGESTED, publication_approved=True)


class DatasetVersion(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending'
        VALID = 'valid'
        INVALID = 'invalid'
        INGESTED = 'ingested'
        FAILED = 'failed'

    identifier = models.SlugField(max_length=100)
    name = models.TextField()
    provider = models.TextField(blank=True)
    source_url = models.URLField(max_length=500, blank=True)
    license = models.TextField(blank=True)
    attribution_requirements = models.TextField(blank=True)
    version = models.CharField(max_length=64)
    downloaded_at = models.DateTimeField(null=True, blank=True)
    ingested_at = models.DateTimeField(null=True, blank=True)
    content_hash = models.CharField(max_length=64, blank=True)
    record_count = models.PositiveIntegerField(default=0)
    validation_report = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    publication_approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='+',
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = DatasetVersionQuerySet.as_manager()

    class Meta:
        ordering = ['identifier', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['identifier', 'version'], name='knowledge_dataset_identifier_version',
            ),
            models.CheckConstraint(
                condition=Q(publication_approved=False) | Q(status='ingested'),
                name='knowledge_dataset_approved_only_if_ingested',
            ),
        ]

    def __str__(self):
        return f"{self.identifier}@{self.version}"


# ======================================================================
# Shared base for dataset-scoped records
# ======================================================================

class KnowledgeQuerySet(models.QuerySet):
    def published(self):
        """Records whose dataset (and parent record datasets) are approved."""
        filters = {}
        for prefix in self.model.PUBLISHED_VIA:
            filters[f'{prefix}__status'] = DatasetVersion.Status.INGESTED
            filters[f'{prefix}__publication_approved'] = True
        return self.filter(**filters)

    def update(self, **kwargs):
        # bulk_update() goes through update() as well.
        _guard_canonical_fields(self.model, kwargs)
        return super().update(**kwargs)

    def bulk_create(self, objs, *args, **kwargs):
        if kwargs.get('update_conflicts'):
            _guard_canonical_fields(self.model, kwargs.get('update_fields') or ())
        return super().bulk_create(objs, *args, **kwargs)


class DatasetRecord(models.Model):
    CANONICAL_TEXT_FIELDS: tuple[str, ...] = ()
    PUBLISHED_VIA: tuple[str, ...] = ('dataset',)

    dataset = models.ForeignKey(DatasetVersion, on_delete=models.PROTECT)

    objects = KnowledgeQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk is not None and self.CANONICAL_TEXT_FIELDS and not _ingesting.get():
            stored = (
                type(self)._base_manager.filter(pk=self.pk)
                .values(*self.CANONICAL_TEXT_FIELDS).first()
            )
            if stored is not None:
                _guard_canonical_fields(
                    type(self),
                    [f for f in self.CANONICAL_TEXT_FIELDS if stored[f] != getattr(self, f)],
                )
        super().save(*args, **kwargs)


# ======================================================================
# Quran
# ======================================================================

class QuranSurah(DatasetRecord):
    number = models.PositiveSmallIntegerField()
    name_ar = models.TextField()
    transliteration = models.TextField(blank=True)
    translation = models.TextField(blank=True)
    revelation_type = models.CharField(max_length=16, blank=True)
    verse_count = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ['dataset_id', 'number']
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'number'], name='knowledge_surah_unique'),
        ]

    def __str__(self):
        return f"{quran_key(self.number)} ({self.dataset_id})"


class QuranVerse(DatasetRecord):
    CANONICAL_TEXT_FIELDS = ('text_uthmani',)

    surah = models.ForeignKey(QuranSurah, on_delete=models.PROTECT, related_name='verses')
    number = models.PositiveSmallIntegerField()
    global_number = models.PositiveSmallIntegerField()
    text_uthmani = models.TextField()
    text_search = models.TextField()
    juz = models.PositiveSmallIntegerField()
    hizb = models.PositiveSmallIntegerField()
    rub = models.PositiveSmallIntegerField(help_text="Rub' al-hizb (quarter) number across the mushaf.")
    sajdah = models.CharField(max_length=16, null=True, blank=True)
    page = models.PositiveSmallIntegerField(null=True, blank=True)
    word_count = models.PositiveIntegerField()
    char_count = models.PositiveIntegerField()
    content_hash = models.CharField(max_length=64)

    class Meta:
        ordering = ['dataset_id', 'global_number']
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'surah', 'number'], name='knowledge_verse_unique'),
            models.UniqueConstraint(fields=['dataset', 'global_number'], name='knowledge_verse_global_unique'),
        ]

    @property
    def canonical_key(self):
        return quran_key(self.surah.number, self.number)

    def __str__(self):
        return f"{self.canonical_key} ({self.dataset_id})"


class QuranTranslation(DatasetRecord):
    CANONICAL_TEXT_FIELDS = ('text',)
    PUBLISHED_VIA = ('dataset', 'verse__dataset')

    verse = models.ForeignKey(QuranVerse, on_delete=models.PROTECT, related_name='translations')
    language = models.CharField(max_length=16)
    translator = models.TextField()
    publisher = models.TextField(blank=True)
    edition = models.TextField(blank=True)
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    license = models.TextField(blank=True)
    source_url = models.URLField(max_length=500, blank=True)
    text = models.TextField()

    class Meta:
        # One translation edition per dataset: a second translator is a new
        # dataset, so translations never overwrite each other.
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'verse'], name='knowledge_quran_translation_unique'),
        ]

    def __str__(self):
        return f"{self.translator} [{self.language}] {self.verse_id}"


class Reciter(DatasetRecord):
    """A reciter whose verse audio is served by its provider; DivinityAI hosts no audio.

    ``url_template`` is an ``https://`` URL with ``{surah}``, ``{verse}``,
    ``{surah3}`` and ``{verse3}`` (zero-padded to 3) placeholders, validated
    by ``import_reciter``.
    """

    slug = models.SlugField(max_length=100)
    name = models.TextField()
    style = models.TextField(blank=True)
    license = models.TextField(blank=True)
    attribution = models.TextField(blank=True)
    source_url = models.URLField(max_length=500, blank=True)
    url_template = models.CharField(max_length=500)
    offline_download_allowed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'slug'], name='knowledge_reciter_unique'),
        ]

    def audio_url(self, surah: int, verse: int) -> str:
        return self.url_template.format(surah=surah, verse=verse, surah3=f'{surah:03d}', verse3=f'{verse:03d}')

    def __str__(self):
        return f"{self.name} ({self.slug})"


# ======================================================================
# Hadith
# ======================================================================

class HadithCollection(models.Model):
    """A hadith collection's identity only.

    Deliberately carries no authenticity attribute: gradings are per
    record, per grading authority (:class:`HadithGrading`).
    """

    slug = models.SlugField(max_length=64, unique=True)
    name_en = models.TextField(blank=True)
    name_ar = models.TextField(blank=True)

    def __str__(self):
        return self.slug


class HadithBook(DatasetRecord):
    collection = models.ForeignKey(HadithCollection, on_delete=models.PROTECT, related_name='books')
    number = models.CharField(max_length=32, blank=True)
    name_en = models.TextField(blank=True)
    name_ar = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['dataset', 'collection', 'number', 'name_en'], name='knowledge_hadith_book_unique',
            ),
        ]

    def __str__(self):
        return f"{self.collection_id} book {self.number or self.name_en}"


class HadithChapter(DatasetRecord):
    book = models.ForeignKey(HadithBook, on_delete=models.PROTECT, related_name='chapters')
    number = models.CharField(max_length=32, blank=True)
    title_en = models.TextField(blank=True)
    title_ar = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['dataset', 'book', 'number', 'title_en'], name='knowledge_hadith_chapter_unique',
            ),
        ]

    def __str__(self):
        return f"chapter {self.number or self.title_en}"


class HadithRecord(DatasetRecord):
    CANONICAL_TEXT_FIELDS = ('text_ar', 'isnad')

    collection = models.ForeignKey(HadithCollection, on_delete=models.PROTECT, related_name='records')
    book = models.ForeignKey(HadithBook, null=True, blank=True, on_delete=models.PROTECT, related_name='records')
    chapter = models.ForeignKey(
        HadithChapter, null=True, blank=True, on_delete=models.PROTECT, related_name='records',
    )
    hadith_number = models.CharField(max_length=32)
    alternate_numbers = models.JSONField(default=dict, blank=True)
    text_ar = models.TextField()
    text_search = models.TextField()
    narrator = models.TextField(blank=True, help_text='Narrator text exactly as given by the source.')
    isnad = models.TextField(null=True, blank=True)
    source_edition = models.TextField(blank=True)
    content_hash = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['dataset', 'collection', 'hadith_number'], name='knowledge_hadith_unique',
            ),
        ]

    def __str__(self):
        return f"hadith:{self.collection_id}:{self.hadith_number} ({self.dataset_id})"


class HadithTranslation(DatasetRecord):
    CANONICAL_TEXT_FIELDS = ('text',)
    PUBLISHED_VIA = ('dataset', 'record__dataset')

    record = models.ForeignKey(HadithRecord, on_delete=models.PROTECT, related_name='translations')
    language = models.CharField(max_length=16)
    translator = models.TextField(blank=True)
    text = models.TextField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['dataset', 'record', 'language', 'translator'],
                name='knowledge_hadith_translation_unique',
            ),
        ]


class HadithGrading(DatasetRecord):
    """A grade exactly as stated by a named authority in the source.

    Never inferred: a record without a grading row has no known grading.
    """

    PUBLISHED_VIA = ('dataset', 'record__dataset')

    record = models.ForeignKey(HadithRecord, on_delete=models.PROTECT, related_name='gradings')
    grade = models.TextField()
    grading_authority = models.TextField()
    source = models.TextField(blank=True, help_text='Source/edition the grading is taken from.')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['dataset', 'record', 'grading_authority'], name='knowledge_hadith_grading_unique',
            ),
            models.CheckConstraint(
                condition=~Q(grade='') & ~Q(grading_authority=''),
                name='knowledge_hadith_grading_has_authority',
            ),
        ]


class Narrator(DatasetRecord):
    """A narrator as identified by the source dataset (never merged by name)."""

    identifier = models.CharField(max_length=100)
    name = models.TextField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'identifier'], name='knowledge_narrator_unique'),
        ]

    def __str__(self):
        return f"{self.name} ({self.identifier})"


# ======================================================================
# Tafsir
# ======================================================================

class TafsirWork(DatasetRecord):
    slug = models.SlugField(max_length=100)
    title = models.TextField()
    author = models.TextField()
    edition = models.TextField(blank=True)
    language = models.CharField(max_length=16)
    license = models.TextField(blank=True)
    attribution = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'slug'], name='knowledge_tafsir_work_unique'),
        ]

    def __str__(self):
        return f"{self.title} ({self.slug})"


class TafsirEntry(DatasetRecord):
    CANONICAL_TEXT_FIELDS = ('text_original', 'text_translation')

    work = models.ForeignKey(TafsirWork, on_delete=models.PROTECT, related_name='entries')
    surah = models.PositiveSmallIntegerField()
    verse_start = models.PositiveSmallIntegerField()
    verse_end = models.PositiveSmallIntegerField()
    volume = models.TextField(blank=True)
    page = models.TextField(blank=True)
    text_original = models.TextField()
    text_translation = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['work', 'surah', 'verse_start', 'verse_end'], name='knowledge_tafsir_entry_unique',
            ),
            models.CheckConstraint(
                condition=Q(verse_start__lte=models.F('verse_end')),
                name='knowledge_tafsir_entry_range',
            ),
        ]


# ======================================================================
# Arabic dictionary (kept separate from scripture tables)
# ======================================================================

class ArabicRoot(DatasetRecord):
    root = models.CharField(max_length=32)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'root'], name='knowledge_arabic_root_unique'),
        ]

    def __str__(self):
        return self.root


class ArabicDictionaryEntry(DatasetRecord):
    word = models.TextField()
    root = models.ForeignKey(ArabicRoot, null=True, blank=True, on_delete=models.PROTECT, related_name='entries')
    lemma = models.TextField(blank=True)
    part_of_speech = models.TextField(blank=True)
    morphology = models.JSONField(default=dict, blank=True)
    definitions = models.JSONField(default=list, blank=True)
    examples = models.JSONField(default=list, blank=True)
    attribution = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Arabic dictionary entries'
        constraints = [
            models.UniqueConstraint(
                fields=['dataset', 'word', 'lemma', 'part_of_speech'], name='knowledge_dictionary_entry_unique',
            ),
        ]

    def __str__(self):
        return self.word


# ======================================================================
# Topics and knowledge graph foundation
# ======================================================================

class Topic(models.Model):
    slug = models.SlugField(max_length=100, unique=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class RelationshipPredicate(models.TextChoices):
    VERSE_IN_CHAPTER = 'verse_in_chapter'
    HADITH_IN_COLLECTION = 'hadith_in_collection'
    HADITH_IN_CHAPTER = 'hadith_in_chapter'
    HADITH_MENTIONS_TOPIC = 'hadith_mentions_topic'
    VERSE_REFERENCES_TOPIC = 'verse_references_topic'
    TAFSIR_EXPLAINS_VERSE = 'tafsir_explains_verse'
    SOURCE_CITES_SOURCE = 'source_cites_source'
    NARRATOR_IN_CHAIN = 'narrator_in_chain'


class RelationshipProvenance(models.TextChoices):
    SOURCE = 'source'
    EDITORIAL = 'editorial'
    AI_INFERRED = 'ai_inferred'


class RelationshipStatus(models.TextChoices):
    ESTABLISHED = 'established'
    EDITORIAL = 'editorial'
    AI_SUGGESTED_UNREVIEWED = 'ai_suggested_unreviewed'
    REJECTED = 'rejected'


class KnowledgeRelationship(models.Model):
    """A typed edge between two canonical keys (see ``knowledge.keys``).

    ``provenance`` says where the edge comes from; ``status`` says how far it
    may be trusted.  Allowed combinations are enforced by the database:

    - source       -> established | rejected   (requires a dataset)
    - editorial    -> editorial | rejected
    - ai_inferred  -> ai_suggested_unreviewed | rejected   (never established)
    """

    Predicate = RelationshipPredicate
    Provenance = RelationshipProvenance
    Status = RelationshipStatus

    subject_key = models.CharField(max_length=255)
    predicate = models.CharField(max_length=32, choices=RelationshipPredicate.choices)
    object_key = models.CharField(max_length=255)
    provenance = models.CharField(max_length=16, choices=RelationshipProvenance.choices)
    status = models.CharField(max_length=32, choices=RelationshipStatus.choices)
    provenance_detail = models.TextField(
        blank=True, help_text='Who or what asserted this edge (source reference, editor, model).',
    )
    dataset = models.ForeignKey(DatasetVersion, null=True, blank=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['subject_key', 'predicate'], name='knowledge_rel_subject_idx'),
            models.Index(fields=['object_key', 'predicate'], name='knowledge_rel_object_idx'),
            models.Index(fields=['provenance', 'status'], name='knowledge_rel_provenance_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['subject_key', 'predicate', 'object_key', 'provenance', 'dataset'],
                name='knowledge_relationship_unique',
            ),
            models.CheckConstraint(
                condition=Q(predicate__in=RelationshipPredicate.values),
                name='knowledge_relationship_predicate_valid',
            ),
            models.CheckConstraint(
                condition=(
                    Q(provenance='source', status__in=['established', 'rejected'], dataset__isnull=False)
                    | Q(provenance='editorial', status__in=['editorial', 'rejected'])
                    | Q(provenance='ai_inferred', status__in=['ai_suggested_unreviewed', 'rejected'])
                ),
                name='knowledge_relationship_provenance_status',
            ),
        ]

    def __str__(self):
        return f"{self.subject_key} -{self.predicate}-> {self.object_key} [{self.provenance}/{self.status}]"
