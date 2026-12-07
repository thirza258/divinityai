"""
Data-quality checks over the canonical knowledge DB and the vector index.
Each check returns ``{'status': 'ok'|'issues'|'not_checked', 'issue_count',
'issues': [{'code', 'ref', 'message'}]}``; issue lists are capped.
"""

from collections import defaultdict

from chromadb.errors import NotFoundError
from django.db.models import Count, F, Q
from django.utils import timezone

from chroma.chroma_utils import get_chroma_client

from .keys import hadith_chapter_key, hadith_key, narrator_key, quran_key, tafsir_key, topic_key
from .models import (
    ArabicDictionaryEntry, DatasetVersion, HadithChapter, HadithCollection, HadithRecord, HadithTranslation,
    KnowledgeRelationship, Narrator, QuranSurah, QuranTranslation, QuranVerse, TafsirEntry, TafsirWork, Topic,
)
from .validators import arabic_text_issues, find_duplicates, license_issues, source_url_issues
from .vector_sync import COLLECTIONS, canonical_records, compute_plan, read_index_entries

MAX_ISSUES = 200


def _issue(code, ref, message):
    return {'code': code, 'ref': str(ref), 'message': message}


def _result(issues):
    return {'status': 'issues' if issues else 'ok', 'issue_count': len(issues), 'issues': issues[:MAX_ISSUES]}


def _not_checked(reason):
    return {'status': 'not_checked', 'reason': reason, 'issue_count': 0, 'issues': []}


def existing_keys() -> set[str]:
    keys = {quran_key(s) for s in QuranSurah.objects.values_list('number', flat=True)}
    keys |= {quran_key(s, v) for s, v in QuranVerse.objects.values_list('surah__number', 'number')}
    keys |= {hadith_key(slug) for slug in HadithCollection.objects.values_list('slug', flat=True)}
    keys |= {hadith_key(c, n) for c, n in HadithRecord.objects.values_list('collection__slug', 'hadith_number')}
    keys |= {
        hadith_chapter_key(c, b, n)
        for c, b, n in HadithChapter.objects.exclude(number='').exclude(book__number='')
        .values_list('book__collection__slug', 'book__number', 'number')
    }
    keys |= {
        tafsir_key(w, s, a, b)
        for w, s, a, b in TafsirEntry.objects.values_list('work__slug', 'surah', 'verse_start', 'verse_end')
    }
    keys |= {narrator_key(i) for i in Narrator.objects.values_list('identifier', flat=True)}
    keys |= {topic_key(s) for s in Topic.objects.values_list('slug', flat=True)}
    return keys


def check_missing_references():
    keys = existing_keys()
    issues = []
    for pk, subject, predicate, obj in KnowledgeRelationship.objects.order_by('pk').values_list(
        'pk', 'subject_key', 'predicate', 'object_key',
    ):
        for side, key in (('subject', subject), ('object', obj)):
            if key not in keys:
                issues.append(_issue('missing_reference', key, f'relationship {pk} ({predicate}) {side} does not resolve'))
    return _result(issues)


def check_duplicates():
    issues = []
    sources = (
        ('verse', QuranVerse.objects.published().values_list('surah__number', 'number', 'dataset__identifier'), quran_key),
        ('hadith', HadithRecord.objects.published().values_list(
            'collection__slug', 'hadith_number', 'dataset__identifier'), hadith_key),
    )
    for label, rows, make_key in sources:
        owners = defaultdict(set)
        for a, b, identifier in rows:
            owners[make_key(a, b)].add(identifier)
        for key in sorted(k for k, ids in owners.items() if len(ids) > 1):
            issues.append(_issue(
                'duplicate_published_key', key,
                f"{label} published by several datasets: {', '.join(sorted(owners[key]))}",
            ))
    unsourced = KnowledgeRelationship.objects.filter(dataset__isnull=True).values_list(
        'subject_key', 'predicate', 'object_key', 'provenance',
    )
    for subject, predicate, obj, provenance in find_duplicates(list(unsourced)):
        issues.append(_issue('duplicate_relationship', subject, f'{predicate} -> {obj} ({provenance}) stored twice'))
    return _result(issues)


def check_invalid_verse_references():
    issues = []
    for verse in QuranVerse.objects.filter(
        Q(number__gt=F('surah__verse_count')) | Q(number__lt=1) | ~Q(dataset=F('surah__dataset')),
    ).select_related('surah'):
        issues.append(_issue('invalid_verse', verse.canonical_key, f'invalid for surah in dataset {verse.dataset_id}'))
    for surah in QuranSurah.objects.annotate(stored=Count('verses')).exclude(stored=F('verse_count')):
        issues.append(_issue(
            'verse_count_mismatch', quran_key(surah.number),
            f'dataset {surah.dataset_id}: {surah.stored} verses stored, metadata says {surah.verse_count}',
        ))
    max_verses = defaultdict(int)
    for number, count in QuranSurah.objects.filter(dataset__status=DatasetVersion.Status.INGESTED).values_list(
        'number', 'verse_count',
    ):
        max_verses[number] = max(max_verses[number], count)
    for slug, surah, start, end in TafsirEntry.objects.values_list('work__slug', 'surah', 'verse_start', 'verse_end'):
        if surah not in max_verses or not 1 <= start <= end <= max_verses[surah]:
            issues.append(_issue('invalid_tafsir_range', tafsir_key(slug, surah, start, end), 'range is not a valid verse range'))
    return _result(issues)


def check_invalid_hadith_collection_references():
    issues = []
    for record in HadithRecord.objects.filter(
        (Q(book__isnull=False) & (~Q(book__collection=F('collection')) | ~Q(book__dataset=F('dataset'))))
        | (Q(chapter__isnull=False) & (Q(book__isnull=True) | ~Q(chapter__book=F('book')))),
    ).select_related('collection'):
        issues.append(_issue(
            'inconsistent_collection', hadith_key(record.collection.slug, record.hadith_number),
            'book/chapter do not belong to the record collection or dataset',
        ))
    slugs = set(HadithCollection.objects.values_list('slug', flat=True))
    for pk, subject, obj in KnowledgeRelationship.objects.order_by('pk').values_list('pk', 'subject_key', 'object_key'):
        for key in (subject, obj):
            parts = key.split(':')
            if parts[0] in ('hadith', 'hadith-chapter') and len(parts) > 1 and parts[1] not in slugs:
                issues.append(_issue('unknown_collection', key, f'relationship {pk} references an unknown collection'))
    return _result(issues)


def check_translation_attribution():
    issues = []
    for row in QuranTranslation.objects.filter(Q(translator='') | Q(source_url='')).values('dataset__identifier', 'dataset__version').annotate(n=Count('pk')):
        issues.append(_issue(
            'missing_translation_attribution', f"{row['dataset__identifier']}@{row['dataset__version']}",
            f"{row['n']} Quran translation(s) without translator or source_url",
        ))
    for row in HadithTranslation.objects.filter(translator='').values('dataset__identifier', 'dataset__version').annotate(n=Count('pk')):
        issues.append(_issue(
            'missing_translation_attribution', f"{row['dataset__identifier']}@{row['dataset__version']}",
            f"{row['n']} hadith translation(s) without translator",
        ))
    for work in TafsirWork.objects.filter(Q(author='') | Q(attribution='')):
        issues.append(_issue('missing_translation_attribution', work.slug, 'tafsir work without author or attribution'))
    return _result(issues)


def check_arabic_unicode():
    issues = []
    sources = (
        (QuranSurah.objects.all(), 'name_ar', lambda o: quran_key(o.number)),
        (QuranVerse.objects.select_related('surah'), 'text_uthmani', lambda o: o.canonical_key),
        (HadithRecord.objects.select_related('collection'), 'text_ar',
         lambda o: hadith_key(o.collection.slug, o.hadith_number)),
        (TafsirEntry.objects.filter(work__language='ar').select_related('work'), 'text_original',
         lambda o: tafsir_key(o.work.slug, o.surah, o.verse_start, o.verse_end)),
        (ArabicDictionaryEntry.objects.all(), 'word', lambda o: f'dictionary entry {o.pk}'),
    )
    for queryset, field, ref in sources:
        for obj in queryset.iterator(chunk_size=2000):
            for problem in arabic_text_issues(getattr(obj, field)):
                issues.append(_issue('corrupted_arabic', ref(obj), f'{field} (dataset {obj.dataset_id}): {problem}'))
    return _result(issues)


def check_provenance():
    issues = []
    for dataset in DatasetVersion.objects.order_by('pk'):
        if not dataset.provider.strip():
            issues.append(_issue('missing_provenance', dataset, 'missing provider'))
        for problem in source_url_issues(dataset.source_url):
            issues.append(_issue('missing_provenance', dataset, problem))
        if dataset.status == DatasetVersion.Status.INGESTED and not dataset.content_hash:
            issues.append(_issue('missing_provenance', dataset, 'ingested without an input content hash'))
    for rel in KnowledgeRelationship.objects.exclude(provenance=KnowledgeRelationship.Provenance.SOURCE).filter(
        provenance_detail='',
    ):
        issues.append(_issue('missing_provenance', rel.subject_key, f'relationship {rel.pk} has no provenance_detail'))
    return _result(issues)


def check_licenses():
    issues = []
    for dataset in DatasetVersion.objects.order_by('pk'):
        for problem in license_issues(dataset.license):
            issues.append(_issue('license', dataset, problem))
    for row in QuranTranslation.objects.filter(license='').values('dataset__identifier', 'dataset__version').annotate(n=Count('pk')):
        issues.append(_issue(
            'license', f"{row['dataset__identifier']}@{row['dataset__version']}",
            f"{row['n']} Quran translation(s) without license",
        ))
    for work in TafsirWork.objects.order_by('pk'):
        for problem in license_issues(work.license):
            issues.append(_issue('license', work.slug, f'tafsir work: {problem}'))
    return _result(issues)


def check_index_sync(translation=None):
    try:
        client = get_chroma_client()
    except Exception as exc:  # unreachable server, bad config
        return _not_checked(f'Chroma unavailable: {exc}')
    issues = []
    for corpus, name in COLLECTIONS.items():
        records, conflicts = canonical_records(corpus, translation if corpus == 'quran' else None)
        try:
            entries = read_index_entries(client.get_collection(name))
        except NotFoundError:
            if records:
                issues.append(_issue('index_collection_missing', name, f'{len(records)} published records, no collection'))
            continue
        except Exception as exc:
            return _not_checked(f'Chroma unavailable: {exc}')
        plan = compute_plan(corpus, records, conflicts, entries)
        issues += [_issue('missing_from_index', a['canonical_id'], f"not in '{name}'") for a in plan['add']]
        issues += [_issue('stale_index_entry', u['canonical_id'], f"{u['doc_id']}: {u['reason']}") for u in plan['update']]
        issues += [
            _issue('unpublished_in_index' if d['reason'] == 'not_published' else 'duplicate_index_entry',
                   d['canonical_id'], f"{d['doc_id']} in '{name}'")
            for d in plan['delete']
        ]
        issues += [_issue('untracked_index_entry', doc_id, f"no canonical_id in '{name}'") for doc_id in plan['untracked']]
        issues += [_issue('conflicting_sources', key, 'published by several datasets') for key in plan['conflicts']]
    return _result(issues)


def run_quality_checks(check_index=True, translation=None) -> dict:
    checks = {
        'missing_references': check_missing_references(),
        'duplicates': check_duplicates(),
        'invalid_verse_references': check_invalid_verse_references(),
        'invalid_hadith_collection_references': check_invalid_hadith_collection_references(),
        'missing_translation_attribution': check_translation_attribution(),
        'corrupted_arabic_unicode': check_arabic_unicode(),
        'missing_provenance': check_provenance(),
        'license_metadata': check_licenses(),
        'index_sync': check_index_sync(translation) if check_index else _not_checked('skipped (--skip-index)'),
    }
    return {
        'generated_at': timezone.now().isoformat(),
        'summary': {
            'total_issues': sum(c['issue_count'] for c in checks.values()),
            'checks_with_issues': [name for name, c in checks.items() if c['status'] == 'issues'],
            'not_checked': [name for name, c in checks.items() if c['status'] == 'not_checked'],
        },
        'checks': checks,
    }
