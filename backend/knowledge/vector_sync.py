"""
Deterministic sync plan between published canonical records and the
Chroma vector index.

Source set: for each dataset identifier, only its latest published
(approved + ingested) version.  If two identifiers publish the same
canonical key, the key is reported as a conflict and left untouched.

Index entries are matched by ``canonical_id`` metadata:

- add      canonical key not in the index
- update   ``content_hash`` differs (re-embed), or ``dataset_version`` /
           ``translation_version`` differ (metadata only), or the default
           doc id is held by an entry without ``canonical_id`` (adopt, re-embed)
- delete   index ``canonical_id`` not published (or a duplicate doc for a key)
- untracked entries without ``canonical_id`` are reported, never deleted.

Chroma merges metadata on update, so ``text_en`` is written only when a
translation is known; otherwise an existing value is kept.  ``grade`` is
always written: without an attributed grading it becomes empty.
"""

from collections import defaultdict

from retrieval.dense_rag import HADITH_COLLECTION, QURAN_COLLECTION

from .keys import hadith_key, quran_key
from .models import DatasetVersion, HadithGrading, HadithRecord, HadithTranslation, QuranTranslation, QuranVerse

COLLECTIONS = {'quran': QURAN_COLLECTION, 'hadith': HADITH_COLLECTION}
INDEX_PAGE_SIZE = 5000
APPLY_BATCH_SIZE = 32
VERSION_FIELDS = ('dataset_version', 'translation_version')


def latest_published(queryset):
    latest = {}
    datasets = (
        DatasetVersion.objects.published()
        .filter(pk__in=queryset.values('dataset'))
        .order_by('identifier', '-ingested_at', '-pk')
    )
    for dataset in datasets:
        latest.setdefault(dataset.identifier, dataset)
    return list(latest.values())


def _entry(doc_id, document, metadata):
    return {
        'doc_id': doc_id,
        'document': document,
        'metadata': metadata,
        'content_hash': metadata['content_hash'],
        **{field: metadata[field] for field in VERSION_FIELDS},
    }


def _quran_entries(translation):
    verses = QuranVerse.objects.published()
    rows = (
        verses.filter(dataset__in=latest_published(verses))
        .select_related('surah', 'dataset').order_by('dataset__identifier', 'global_number')
    )
    texts = {}
    if translation is not None:
        texts = dict(QuranTranslation.objects.published().filter(dataset=translation).values_list('verse_id', 'text'))
    for verse in rows:
        key = quran_key(verse.surah.number, verse.number)
        metadata = {
            'source_tag': f"Q {verse.surah.number}:{verse.number}",
            'corpus': 'quran',
            'surah_number': verse.surah.number,
            'ayah_number': verse.number,
            'surah_name_ar': verse.surah.name_ar,
            'surah_name_en': verse.surah.transliteration,
            'juz': verse.juz,
            'text_ar': verse.text_uthmani,
            'canonical_id': key,
            'dataset_version': str(verse.dataset),
            'translation_version': str(translation) if verse.pk in texts else '',
            'content_hash': verse.content_hash,
        }
        if verse.pk in texts:
            metadata['text_en'] = texts[verse.pk]
        yield verse.dataset.identifier, key, _entry(f"q_{verse.surah.number}_{verse.number}", verse.text_uthmani, metadata)


def _hadith_entries():
    records = HadithRecord.objects.published()
    rows = (
        records.filter(dataset__in=latest_published(records))
        .select_related('collection', 'book', 'chapter', 'dataset').order_by('dataset__identifier', 'pk')
    )
    texts = {}
    for record_id, text in (
        HadithTranslation.objects.published().filter(record__in=rows, language='en')
        .order_by('-pk').values_list('record_id', 'text')
    ):
        texts[record_id] = text  # lowest pk wins
    grades = defaultdict(list)
    for record_id, grade, authority in (
        HadithGrading.objects.published().filter(record__in=rows)
        .order_by('grading_authority', 'pk').values_list('record_id', 'grade', 'grading_authority')
    ):
        grades[record_id].append(f"{grade} ({authority})")
    for record in rows:
        slug, number = record.collection.slug, record.hadith_number
        key = hadith_key(slug, number)
        metadata = {
            'source_tag': f"C {slug}/{number}",
            'corpus': 'hadith',
            'collection': slug,
            'hadith_number': number,
            'book': (record.book.name_en or record.book.number) if record.book else '',
            'chapter': (record.chapter.title_en or record.chapter.number) if record.chapter else '',
            'narrator': record.narrator,
            'grade': '; '.join(grades[record.pk]),
            'text_ar': record.text_ar,
            'canonical_id': key,
            'dataset_version': str(record.dataset),
            'translation_version': str(record.dataset) if record.pk in texts else '',
            'content_hash': record.content_hash,
        }
        if record.pk in texts:
            metadata['text_en'] = texts[record.pk]
        yield record.dataset.identifier, key, _entry(f"h_{slug}_{number}", record.text_ar, metadata)


def canonical_records(corpus: str, translation=None):
    """Return ``(records_by_canonical_id, sorted_conflicting_keys)``."""
    source = _quran_entries(translation) if corpus == 'quran' else _hadith_entries()
    records, owners, conflicts = {}, {}, set()
    for identifier, key, entry in source:
        if key in owners and owners[key] != identifier:
            conflicts.add(key)
            continue
        owners[key] = identifier
        records[key] = entry
    for key in conflicts:
        records.pop(key, None)
    return records, sorted(conflicts)


def read_index_entries(collection) -> list[dict]:
    entries, offset = [], 0
    while True:
        page = collection.get(include=['metadatas'], limit=INDEX_PAGE_SIZE, offset=offset)
        for doc_id, metadata in zip(page['ids'], page['metadatas'] or [{}] * len(page['ids'])):
            metadata = metadata or {}
            entries.append({
                'doc_id': doc_id,
                'canonical_id': metadata.get('canonical_id') or '',
                'content_hash': metadata.get('content_hash') or '',
                **{field: metadata.get(field) or '' for field in VERSION_FIELDS},
            })
        if len(page['ids']) < INDEX_PAGE_SIZE:
            return entries
        offset += INDEX_PAGE_SIZE


def compute_plan(corpus: str, records: dict, conflicts: list, index_entries: list) -> dict:
    by_key, untracked = defaultdict(list), set()
    for entry in sorted(index_entries, key=lambda e: e['doc_id']):
        if entry['canonical_id']:
            by_key[entry['canonical_id']].append(entry)
        else:
            untracked.add(entry['doc_id'])

    add, update, delete, unchanged = [], [], [], 0
    for key in sorted(records):
        record = records[key]
        # Prefer the doc already at the default id, then the lowest id.
        existing = sorted(by_key.get(key, []), key=lambda e: (e['doc_id'] != record['doc_id'], e['doc_id']))
        if existing:
            kept = existing[0]
            delete.extend({'doc_id': e['doc_id'], 'canonical_id': key, 'reason': 'duplicate'} for e in existing[1:])
            if kept['content_hash'] != record['content_hash']:
                update.append({'doc_id': kept['doc_id'], 'canonical_id': key, 'reason': 'content_changed'})
            elif any(kept[f] != record[f] for f in VERSION_FIELDS):
                update.append({'doc_id': kept['doc_id'], 'canonical_id': key, 'reason': 'metadata_changed'})
            else:
                unchanged += 1
        elif record['doc_id'] in untracked:
            untracked.discard(record['doc_id'])
            update.append({'doc_id': record['doc_id'], 'canonical_id': key, 'reason': 'untracked_doc_id'})
        else:
            add.append({'doc_id': record['doc_id'], 'canonical_id': key})

    skipped = set(conflicts)
    for key in sorted(by_key):
        if key not in records and key not in skipped:
            delete.extend({'doc_id': e['doc_id'], 'canonical_id': key, 'reason': 'not_published'} for e in by_key[key])
    delete.sort(key=lambda d: d['doc_id'])

    return {
        'corpus': corpus,
        'collection': COLLECTIONS[corpus],
        'summary': {
            'add': len(add), 'update': len(update), 'delete': len(delete),
            'unchanged': unchanged, 'untracked': len(untracked), 'conflicts': len(conflicts),
        },
        'add': add,
        'update': update,
        'delete': delete,
        'untracked': sorted(untracked),
        'conflicts': list(conflicts),
    }


def _batches(items, size=APPLY_BATCH_SIZE):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def apply_plan(plan: dict, records: dict, collection, embed) -> None:
    """Execute *plan*; *embed* maps a list of documents to vectors.

    Vectors are computed here, never by Chroma: an existing collection may
    resolve a different embedding function than the one queries use.
    """
    for batch in _batches([d['doc_id'] for d in plan['delete']]):
        collection.delete(ids=batch)

    reembed = [u for u in plan['update'] if u['reason'] != 'metadata_changed']
    for batch in _batches(reembed):
        documents = [records[u['canonical_id']]['document'] for u in batch]
        collection.update(
            ids=[u['doc_id'] for u in batch], documents=documents, embeddings=embed(documents),
            metadatas=[records[u['canonical_id']]['metadata'] for u in batch],
        )
    for batch in _batches([u for u in plan['update'] if u['reason'] == 'metadata_changed']):
        collection.update(
            ids=[u['doc_id'] for u in batch],
            metadatas=[records[u['canonical_id']]['metadata'] for u in batch],
        )
    for batch in _batches(plan['add']):
        documents = [records[a['canonical_id']]['document'] for a in batch]
        collection.add(
            ids=[a['doc_id'] for a in batch], documents=documents, embeddings=embed(documents),
            metadatas=[records[a['canonical_id']]['metadata'] for a in batch],
        )
