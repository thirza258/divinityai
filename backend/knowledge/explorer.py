"""
Read helpers shared by the public explorer API (``public_views``) and the
private ``library`` app: which published dataset versions are served,
dataset reference objects, Arabic search folding and canonical-key lookup.

Only approved (``.published()``) data is ever returned.  Where several
versions of one dataset identifier are approved, the most recently
approved version is served.
"""

import os
import re

from django.db.models import Exists, F, OuterRef, Q, TextField, Value
from django.db.models.functions import Replace
from rest_framework.pagination import PageNumberPagination
from rest_framework.throttling import ScopedRateThrottle

from corpus.arabic_utils import fold_for_search

from .keys import hadith_key, quran_key, tafsir_key
from .models import DatasetVersion, HadithRecord, KnowledgeRelationship, QuranVerse, TafsirEntry, TafsirWork

_ARABIC_LETTER = re.compile('[؀-ۿ]')


def latest_first(prefix=''):
    """Ordering: most recently approved first (NULL approval times last on every database)."""
    return (F(f'{prefix}approved_at').desc(nulls_last=True), f'-{prefix}ingested_at', f'-{prefix}pk')


def latest_published(model, **filters) -> list[DatasetVersion]:
    """The latest approved version of each dataset identifier that has *model* rows (matching *filters*)."""
    datasets = (
        DatasetVersion.objects.published()
        .filter(Exists(model.objects.filter(dataset=OuterRef('pk'), **filters)))
        .order_by('identifier', *latest_first())
    )
    latest = {}
    for dataset in datasets:
        latest.setdefault(dataset.identifier, dataset)
    return list(latest.values())


def active_quran_dataset() -> DatasetVersion | None:
    """Most recently approved dataset with verses; ``KNOWLEDGE_QURAN_DATASET`` pins the identifier."""
    datasets = DatasetVersion.objects.published().filter(Exists(QuranVerse.objects.filter(dataset=OuterRef('pk'))))
    identifier = os.getenv('KNOWLEDGE_QURAN_DATASET', '').strip()
    if identifier:
        datasets = datasets.filter(identifier=identifier)
    return datasets.order_by(*latest_first()).first()


def dataset_ref(dataset: DatasetVersion | None) -> dict | None:
    if dataset is None:
        return None
    return {
        'identifier': dataset.identifier, 'version': dataset.version, 'name': dataset.name,
        'license': dataset.license, 'attribution': dataset.attribution_requirements,
        'source_url': dataset.source_url,
    }


def is_arabic(text: str) -> bool:
    return bool(_ARABIC_LETTER.search(text))


def filter_folded(queryset, field: str, query: str):
    """Rows whose *field* contains every search token of *query*.

    Stored ``text_search`` columns hold ``normalize_arabic`` output, which
    keeps ة and ى; ``fold_for_search`` turns them into ه and ي.  The same
    two folds are applied to the column in SQL so both sides compare equal.
    """
    folded = Replace(
        Replace(F(field), Value('ة'), Value('ه'), output_field=TextField()), Value('ى'), Value('ي'),
        output_field=TextField(),
    )
    queryset = queryset.annotate(search_folded=folded)
    for token in fold_for_search(query).split():
        queryset = queryset.filter(search_folded__contains=token)
    return queryset


def visible_relationships():
    """Relationships that may be shown: never ``rejected``, never from an unpublished dataset."""
    return (
        KnowledgeRelationship.objects.exclude(status=KnowledgeRelationship.Status.REJECTED)
        .filter(Q(dataset__isnull=True) | Q(dataset__status=DatasetVersion.Status.INGESTED,
                                            dataset__publication_approved=True))
    )


class ExplorerPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = 'page_size'
    max_page_size = 100


class SearchRateThrottle(ScopedRateThrottle):
    """Scoped throttle (``throttle_scope`` on the view) counting only requests that carry ``q``."""

    def allow_request(self, request, view):
        if not request.query_params.get('q', '').strip():
            return True
        return super().allow_request(request, view)


# ----------------------------------------------------------------------
# Canonical key lookup (published data only)
# ----------------------------------------------------------------------

def find_verse(surah, number):
    quran = active_quran_dataset()
    if quran is None:
        return None
    return (
        QuranVerse.objects.published().filter(dataset=quran, surah__number=surah, number=number)
        .select_related('surah').first()
    )


def find_hadith(collection, number):
    return (
        HadithRecord.objects.published()
        .filter(dataset__in=latest_published(HadithRecord), collection__slug=collection, hadith_number=number)
        .select_related('collection').order_by(*latest_first('dataset__')).first()
    )


def find_tafsir(work, surah, start, end):
    return (
        TafsirEntry.objects.published()
        .filter(dataset__in=latest_published(TafsirWork), work__slug=work, surah=surah,
                verse_start=start, verse_end=end)
        .select_related('work').order_by(*latest_first('dataset__')).first()
    )


def _resolve(key: str):
    parts = key.split(':')
    try:
        if parts[0] == 'quran' and len(parts) == 3 and quran_key(parts[1], parts[2]) == key:
            return 'quran_verse', find_verse(int(parts[1]), int(parts[2]))
        if parts[0] == 'hadith' and len(parts) == 3 and hadith_key(parts[1], parts[2]) == key:
            return 'hadith', find_hadith(parts[1], parts[2])
        if parts[0] == 'tafsir' and len(parts) == 4:
            start, _, end = parts[3].partition('-')
            if tafsir_key(parts[1], parts[2], start, end) == key:
                return 'tafsir', find_tafsir(parts[1], int(parts[2]), int(start), int(end))
    except ValueError:
        pass
    return None, None


def describe_key(key: str):
    """``(kind, label)`` for a verse, hadith or tafsir key present in published data, else ``None``."""
    kind, obj = _resolve(key)
    if obj is None:
        return None
    if kind == 'quran_verse':
        return kind, f'{obj.surah.transliteration or obj.surah.name_ar} {obj.surah.number}:{obj.number}'
    if kind == 'hadith':
        return kind, f'{obj.collection.slug} {obj.hadith_number}'
    return kind, f'{obj.work.title} {obj.surah}:{obj.verse_start}-{obj.verse_end}'


def quran_percent(key: str):
    """Position of a verse key in the active Quran text, as a percentage (``None`` if not found)."""
    kind, verse = _resolve(key)
    if kind != 'quran_verse' or verse is None:
        return None
    total = QuranVerse.objects.published().filter(dataset=verse.dataset_id).count()
    return round(verse.global_number / total * 100, 2)
