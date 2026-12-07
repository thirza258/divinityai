"""
Public, read-only explorer API for Quran, audio, tafsir, hadith, topics and
cross-references.  Contract: ``docs/phase4-api-contract.md``.

Only published data is served (see ``knowledge.explorer``).  With nothing
published, lists are empty and lookups return 404.  Source text is returned
exactly as stored; nothing here generates or alters it.
"""

from django.db.models import CharField, Count, Exists, Max, Min, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Concat
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from corpus.arabic_utils import fold_for_search

from .explorer import (
    ExplorerPagination, SearchRateThrottle, active_quran_dataset, dataset_ref, filter_folded, is_arabic,
    latest_first, latest_published, visible_relationships,
)
from .keys import hadith_key, quran_key, tafsir_key, topic_key
from .models import (
    HadithBook, HadithChapter, HadithCollection, HadithGrading, HadithRecord, HadithTranslation,
    KnowledgeRelationship, QuranSurah, QuranTranslation, QuranVerse, Reciter, TafsirEntry, TafsirWork, Topic,
)

MAX_QUERY_LENGTH = 200
MAX_TRANSLATIONS = 3


class PublicAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]


def _paginate(request, view, queryset, item):
    paginator = ExplorerPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response([item(obj) for obj in page])


def _search_query(request, required=True):
    q = request.query_params.get('q', '').strip()[:MAX_QUERY_LENGTH]
    if not q and not required:
        return ''
    if len(q) < 2 or not fold_for_search(q):
        raise ValidationError({'q': 'Enter at least 2 searchable characters.'})
    return q


def _int_param(request, name):
    value = request.query_params.get(name, '').strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        raise ValidationError({name: 'Must be an integer.'})


def _list_param(request, name):
    return list(dict.fromkeys(v.strip() for v in request.query_params.get(name, '').split(',') if v.strip()))


# ======================================================================
# Quran
# ======================================================================

def _translation_datasets(quran, identifiers=None):
    """Latest published translation dataset per identifier, among those translating *quran*."""
    if quran is None:
        return {}
    datasets = {d.identifier: d for d in latest_published(QuranTranslation, verse__dataset=quran)}
    if identifiers is None:
        return datasets
    return {i: datasets[i] for i in identifiers if i in datasets}


def _requested_translations(request):
    identifiers = _list_param(request, 'translations')
    if len(identifiers) > MAX_TRANSLATIONS:
        raise ValidationError({'translations': f'Request at most {MAX_TRANSLATIONS} translations.'})
    return identifiers


def _verses(quran, identifiers):
    """Published verses of *quran*; requested translations land in ``selected_translations``."""
    datasets = list(_translation_datasets(quran, identifiers).values())
    return (
        QuranVerse.objects.published().filter(dataset=quran).select_related('surah')
        .prefetch_related(Prefetch(
            'translations', to_attr='selected_translations',
            queryset=QuranTranslation.objects.published().filter(dataset__in=datasets).select_related('dataset'),
        ))
        .order_by('global_number')
    )


def _verse(verse, identifiers):
    by_identifier = {t.dataset.identifier: t for t in verse.selected_translations}
    return {
        'key': quran_key(verse.surah.number, verse.number), 'surah': verse.surah.number, 'number': verse.number,
        'global_number': verse.global_number, 'text_uthmani': verse.text_uthmani, 'juz': verse.juz,
        'hizb': verse.hizb, 'rub': verse.rub, 'sajdah': verse.sajdah, 'page': verse.page,
        'translations': [
            {'identifier': i, 'language': t.language, 'translator': t.translator, 'text': t.text}
            for i in identifiers if (t := by_identifier.get(i))
        ],
    }


class SurahListView(PublicAPIView):
    def get(self, request):
        quran = active_quran_dataset()
        surahs = QuranSurah.objects.published().filter(dataset=quran).order_by('number')
        return Response({
            'dataset': dataset_ref(quran),
            'results': [
                {'number': s.number, 'key': quran_key(s.number), 'name_ar': s.name_ar,
                 'transliteration': s.transliteration, 'translation': s.translation,
                 'revelation_type': s.revelation_type, 'verse_count': s.verse_count}
                for s in surahs
            ],
        })


class JuzListView(PublicAPIView):
    def get(self, request):
        verses = QuranVerse.objects.published().filter(dataset=active_quran_dataset())
        bounds = list(
            verses.values('juz')
            .annotate(first_verse=Min('global_number'), last_verse=Max('global_number'), verse_count=Count('pk'))
            .order_by('juz')
        )
        edges = [b[field] for b in bounds for field in ('first_verse', 'last_verse')]
        keys = {
            number: quran_key(surah, verse)
            for number, surah, verse in verses.filter(global_number__in=edges)
            .values_list('global_number', 'surah__number', 'number')
        }
        return Response({'results': [
            {'juz': b['juz'], 'start_key': keys[b['first_verse']], 'end_key': keys[b['last_verse']],
             'verse_count': b['verse_count']}
            for b in bounds
        ]})


class TranslationListView(PublicAPIView):
    def get(self, request):
        datasets = _translation_datasets(active_quran_dataset()).values()
        first_rows = (
            QuranTranslation.objects.published().filter(dataset__in=list(datasets))
            .values('dataset').annotate(first=Min('pk')).values('first')
        )
        rows = QuranTranslation.objects.filter(pk__in=first_rows).select_related('dataset').order_by('dataset__identifier')
        return Response({'results': [
            {'identifier': t.dataset.identifier, 'language': t.language, 'translator': t.translator,
             'publisher': t.publisher, 'edition': t.edition, 'publication_year': t.publication_year,
             'license': t.license, 'source_url': t.source_url, 'dataset': dataset_ref(t.dataset)}
            for t in rows
        ]})


class SurahVersesView(PublicAPIView):
    def get(self, request, number):
        quran = active_quran_dataset()
        get_object_or_404(QuranSurah.objects.published(), dataset=quran, number=number)
        identifiers = _requested_translations(request)
        verses = _verses(quran, identifiers).filter(surah__number=number)
        return _paginate(request, self, verses, lambda v: _verse(v, identifiers))


class JuzVersesView(PublicAPIView):
    def get(self, request, number):
        identifiers = _requested_translations(request)
        verses = _verses(active_quran_dataset(), identifiers).filter(juz=number)
        if not verses.exists():
            raise Http404
        return _paginate(request, self, verses, lambda v: _verse(v, identifiers))


class VerseDetailView(PublicAPIView):
    def get(self, request, surah, verse):
        quran = active_quran_dataset()
        identifiers = _requested_translations(request)
        obj = get_object_or_404(_verses(quran, identifiers), surah__number=surah, number=verse)
        works = (
            TafsirEntry.objects.published()
            .filter(dataset__in=latest_published(TafsirWork), surah=surah, verse_start__lte=verse, verse_end__gte=verse)
            .order_by('work__slug').values_list('work__slug', flat=True).distinct()
        )
        return Response({
            **_verse(obj, identifiers),
            'surah_info': {
                'number': obj.surah.number, 'name_ar': obj.surah.name_ar, 'transliteration': obj.surah.transliteration,
            },
            'tafsir_works': list(works),
            'dataset': dataset_ref(quran),
        })


class QuranSearchView(PublicAPIView):
    throttle_classes = [SearchRateThrottle]
    throttle_scope = 'quran_search'

    def get(self, request):
        q = _search_query(request)
        surah = _int_param(request, 'surah')
        identifier = request.query_params.get('translation', '').strip()
        quran = active_quran_dataset()
        verses = QuranVerse.objects.published().filter(dataset=quran).select_related('surah').order_by('global_number')
        if surah is not None:
            verses = verses.filter(surah__number=surah)
        datasets = list(_translation_datasets(quran, [identifier] if identifier else None).values())
        translations = QuranTranslation.objects.published().filter(dataset__in=datasets, verse=OuterRef('pk'))

        if is_arabic(q):
            match = 'arabic'
            verses = filter_folded(verses, 'text_search', q)
            shown = translations if identifier and datasets else None
        elif datasets:
            # Latin query: the chosen translation, or any published one when none is chosen.
            match = 'translation'
            shown = translations.filter(text__icontains=q).order_by('dataset__identifier')
            verses = verses.filter(Exists(shown))
        else:
            match, shown, verses = 'translation', None, verses.none()

        if shown is not None:
            verses = verses.annotate(
                translation_identifier=Subquery(shown.values('dataset__identifier')[:1]),
                translation_text=Subquery(shown.values('text')[:1]),
            )
        return _paginate(request, self, verses, lambda v: {
            'key': quran_key(v.surah.number, v.number), 'surah': v.surah.number, 'number': v.number,
            'text_uthmani': v.text_uthmani,
            'translation': (
                {'identifier': v.translation_identifier, 'text': v.translation_text}
                if getattr(v, 'translation_identifier', None) else None
            ),
            'match': match,
        })


# ======================================================================
# Audio
# ======================================================================

def _reciter(reciter):
    return {
        'slug': reciter.slug, 'name': reciter.name, 'style': reciter.style, 'license': reciter.license,
        'attribution': reciter.attribution, 'source_url': reciter.source_url,
        'offline_download_allowed': reciter.offline_download_allowed,
    }


def _reciters():
    return Reciter.objects.published().filter(dataset__in=latest_published(Reciter))


class ReciterListView(PublicAPIView):
    def get(self, request):
        return Response({'results': [_reciter(r) for r in _reciters().order_by('name', 'slug')]})


class SurahAudioView(PublicAPIView):
    def get(self, request, number):
        slug = request.query_params.get('reciter', '').strip()
        if not slug:
            raise ValidationError({'reciter': 'This parameter is required.'})
        reciter = _reciters().filter(slug=slug).order_by(*latest_first('dataset__')).first()
        if reciter is None:
            raise Http404
        quran = active_quran_dataset()
        surah = get_object_or_404(QuranSurah.objects.published(), dataset=quran, number=number)
        verses = (
            QuranVerse.objects.published().filter(dataset=quran, surah=surah)
            .order_by('number').values_list('number', flat=True)
        )
        return Response({
            'reciter': _reciter(reciter),
            'results': [{'key': quran_key(number, v), 'url': reciter.audio_url(number, v)} for v in verses],
        })


# ======================================================================
# Tafsir
# ======================================================================

def _work(work):
    return {
        'slug': work.slug, 'title': work.title, 'author': work.author, 'edition': work.edition,
        'language': work.language,
    }


class TafsirWorkListView(PublicAPIView):
    def get(self, request):
        works = (
            TafsirWork.objects.published().filter(dataset__in=latest_published(TafsirWork))
            .select_related('dataset').order_by('slug')
        )
        return Response({'results': [
            {**_work(w), 'license': w.license, 'attribution': w.attribution, 'dataset': dataset_ref(w.dataset)}
            for w in works
        ]})


class TafsirEntryListView(PublicAPIView):
    def get(self, request):
        surah, _, verse = request.query_params.get('verse', '').partition(':')
        try:
            surah, verse = int(surah), int(verse)
        except ValueError:
            raise ValidationError({'verse': 'Use <surah>:<verse>, e.g. 2:255.'})
        entries = (
            TafsirEntry.objects.published()
            .filter(dataset__in=latest_published(TafsirWork), surah=surah, verse_start__lte=verse, verse_end__gte=verse)
            .select_related('work').order_by('work__slug', 'verse_start', 'verse_end')
        )
        works = _list_param(request, 'works')
        if works:
            entries = entries.filter(work__slug__in=works)
        return Response({'results': [
            {'key': tafsir_key(e.work.slug, e.surah, e.verse_start, e.verse_end), 'work': _work(e.work),
             'surah': e.surah, 'verse_start': e.verse_start, 'verse_end': e.verse_end, 'volume': e.volume,
             'page': e.page, 'text_original': e.text_original, 'text_translation': e.text_translation}
            for e in entries
        ]})


# ======================================================================
# Hadith
# ======================================================================

def _hadith_records():
    return (
        HadithRecord.objects.published().filter(dataset__in=latest_published(HadithRecord))
        .select_related('collection', 'book', 'chapter')
        .prefetch_related(
            Prefetch('translations', queryset=HadithTranslation.objects.published().order_by('pk')),
            Prefetch('gradings', queryset=HadithGrading.objects.published().order_by('grading_authority', 'pk')),
        )
    )


def _hadith_translation(translation):
    return {'language': translation.language, 'translator': translation.translator, 'text': translation.text}


def _hadith_summary(record):
    translations = list(record.translations.all())
    return {
        'key': hadith_key(record.collection.slug, record.hadith_number),
        'collection': record.collection.slug,
        'book': (record.book.number or None) if record.book else None,
        'chapter': (record.chapter.number or None) if record.chapter else None,
        'hadith_number': record.hadith_number,
        'text_ar': record.text_ar,
        'translation': _hadith_translation(translations[0]) if translations else None,
        'gradings': [{'grade': g.grade, 'grading_authority': g.grading_authority} for g in record.gradings.all()],
        'narrator': record.narrator,
    }


def _filter_topic(records, slug):
    try:
        key = topic_key(slug)
    except ValueError:
        return records.none()
    subjects = visible_relationships().filter(
        predicate=KnowledgeRelationship.Predicate.HADITH_MENTIONS_TOPIC, object_key=key,
    ).values('subject_key')
    return records.annotate(
        canonical_key=Concat(Value('hadith:'), 'collection__slug', Value(':'), 'hadith_number', output_field=CharField()),
    ).filter(canonical_key__in=subjects)


class HadithCollectionListView(PublicAPIView):
    def get(self, request):
        datasets = latest_published(HadithRecord)
        hadith_counts = dict(
            HadithRecord.objects.published().filter(dataset__in=datasets)
            .values('collection').annotate(n=Count('pk')).order_by().values_list('collection', 'n')
        )
        book_counts = dict(
            HadithBook.objects.published().filter(dataset__in=datasets)
            .values('collection').annotate(n=Count('pk')).order_by().values_list('collection', 'n')
        )
        collections = HadithCollection.objects.filter(pk__in=hadith_counts).order_by('slug')
        return Response({'results': [
            {'slug': c.slug, 'name_en': c.name_en, 'name_ar': c.name_ar,
             'book_count': book_counts.get(c.pk, 0), 'hadith_count': hadith_counts[c.pk]}
            for c in collections
        ]})


class HadithBookListView(PublicAPIView):
    def get(self, request, slug):
        datasets = latest_published(HadithRecord)
        published = HadithRecord.objects.published().filter(dataset__in=datasets, collection=OuterRef('pk'))
        collection = get_object_or_404(HadithCollection.objects.filter(Exists(published)), slug=slug)
        books = (
            HadithBook.objects.published().filter(dataset__in=datasets, collection=collection)
            .annotate(hadith_count=Count('records')).order_by('pk')
        )
        return Response({'results': [
            {'number': b.number, 'name_en': b.name_en, 'name_ar': b.name_ar, 'hadith_count': b.hadith_count}
            for b in books
        ]})


class HadithChapterListView(PublicAPIView):
    def get(self, request, slug, book):
        books = HadithBook.objects.published().filter(
            dataset__in=latest_published(HadithRecord), collection__slug=slug, number=book,
        )
        if not books.exists():
            raise Http404
        chapters = HadithChapter.objects.published().filter(book__in=books).order_by('pk')
        return Response({'results': [
            {'number': c.number, 'title_en': c.title_en, 'title_ar': c.title_ar} for c in chapters
        ]})


class HadithListView(PublicAPIView):
    throttle_classes = [SearchRateThrottle]
    throttle_scope = 'hadith_search'

    def get(self, request):
        params = request.query_params
        records = _hadith_records().order_by('collection__slug', 'pk')
        for param, lookup in (
            ('collection', 'collection__slug'), ('book', 'book__number'),
            ('chapter', 'chapter__number'), ('number', 'hadith_number'),
        ):
            value = params.get(param, '').strip()
            if value:
                records = records.filter(**{lookup: value})
        narrator = params.get('narrator', '').strip()[:MAX_QUERY_LENGTH]
        if narrator:
            records = records.filter(narrator__icontains=narrator)
        grade = params.get('grade', '').strip()
        if grade:
            records = records.filter(Exists(
                HadithGrading.objects.published().filter(record=OuterRef('pk'), grade__iexact=grade)
            ))
        topic = params.get('topic', '').strip()
        if topic:
            records = _filter_topic(records, topic)
        q = _search_query(request, required=False)
        if q and is_arabic(q):
            records = filter_folded(records, 'text_search', q)
        elif q:
            records = records.filter(Exists(
                HadithTranslation.objects.published().filter(record=OuterRef('pk'), text__icontains=q)
            ))
        return _paginate(request, self, records, _hadith_summary)


class HadithDetailView(PublicAPIView):
    def get(self, request, slug, number):
        record = (
            _hadith_records().select_related('dataset').filter(collection__slug=slug, hadith_number=number)
            .order_by(*latest_first('dataset__')).first()
        )
        if record is None:
            raise Http404
        collection, book, chapter = record.collection, record.book, record.chapter
        return Response({
            'key': hadith_key(collection.slug, record.hadith_number),
            'collection': {'slug': collection.slug, 'name_en': collection.name_en, 'name_ar': collection.name_ar},
            'book': {'number': book.number, 'name_en': book.name_en, 'name_ar': book.name_ar} if book else None,
            'chapter': (
                {'number': chapter.number, 'title_en': chapter.title_en, 'title_ar': chapter.title_ar}
                if chapter else None
            ),
            'hadith_number': record.hadith_number,
            'alternate_numbers': record.alternate_numbers,
            'text_ar': record.text_ar,
            'narrator': record.narrator,
            'isnad': record.isnad,
            'source_edition': record.source_edition,
            'translations': [_hadith_translation(t) for t in record.translations.all()],
            'gradings': [
                {'grade': g.grade, 'grading_authority': g.grading_authority, 'source': g.source}
                for g in record.gradings.all()
            ],
            'dataset': dataset_ref(record.dataset),
        })


# ======================================================================
# Topics and cross-references
# ======================================================================

class TopicListView(PublicAPIView):
    def get(self, request):
        topics = Topic.objects.order_by('name')
        q = request.query_params.get('q', '').strip()[:MAX_QUERY_LENGTH]
        if q:
            topics = topics.filter(Q(name__icontains=q) | Q(slug__icontains=q))
        return Response({'results': [{'slug': t.slug, 'name': t.name, 'description': t.description} for t in topics]})


class CrossReferenceView(PublicAPIView):
    def get(self, request):
        key = request.query_params.get('key', '').strip()
        if not key:
            raise ValidationError({'key': 'This parameter is required.'})
        relationships = (
            visible_relationships().filter(Q(subject_key=key) | Q(object_key=key))
            .select_related('dataset').order_by('predicate', 'pk')
        )
        response = _paginate(request, self, relationships, lambda r: {
            'subject_key': r.subject_key, 'predicate': r.predicate, 'object_key': r.object_key,
            'direction': 'outgoing' if r.subject_key == key else 'incoming',
            'provenance': r.provenance, 'status': r.status, 'provenance_detail': r.provenance_detail,
            'dataset': dataset_ref(r.dataset),
        })
        response.data = {'key': key, **response.data}
        return response
