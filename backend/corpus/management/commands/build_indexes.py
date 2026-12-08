"""
Django management command: rebuild BM25 indexes from ChromaDB data.

The index includes the Arabic canonical text, the English narration /
translation, and the division metadata (surah name/number, collection,
book/chapter).  That lets keyword retrieval match both Arabic words and
English queries such as "Surah Al-Fatihah" even though the dense vectors
were generated from the English narration only.

Usage::

    python manage.py build_indexes [--collection quran_collection] [--batch-size 1000]
"""

import logging
from pathlib import Path

from django.core.management.base import BaseCommand

from corpus.bm25_index import BM25Index
from chroma.chroma_utils import get_or_create_collection
from retrieval.dense_rag import QURAN_COLLECTION, HADITH_COLLECTION

logger = logging.getLogger(__name__)

MAX_FIELD_CHARS = 4000


def search_text(meta: dict, collection_name: str) -> str:
    """Text indexed for one chunk: canonical text plus division metadata.

    Both languages are indexed.  Fields are capped so a very long hadith does
    not make the in-memory BM25 index impractically large.
    """
    meta = meta or {}
    quran = (
        'quran' in collection_name.lower()
        or 'ayah_no_quran' in meta or 'surah_no' in meta or 'ayah_ar' in meta
    )
    if quran:
        parts = [
            meta.get('text_ar') or meta.get('ayah_ar') or '',
            meta.get('text_en') or meta.get('ayah_en') or meta.get('narration') or '',
            meta.get('surah_name_roman') or '',
            meta.get('surah_name_en') or '',
            meta.get('surah_name_ar') or '',
            f"Surah {meta.get('surah_no', '')}",
            f"Ayah {meta.get('ayah_no_surah', '')}",
        ]
    else:
        parts = [
            meta.get('text_ar') or '',
            meta.get('text_en') or meta.get('narration') or '',
            meta.get('source') or '',
            meta.get('chapter') or '',
            f"Hadith {meta.get('hadith_no', '')}",
        ]
    return ' '.join(str(part) for part in parts if part)[:MAX_FIELD_CHARS]


class Command(BaseCommand):
    help = 'Rebuild BM25 indexes from ChromaDB data (no re-embedding)'

    def add_arguments(self, parser):
        parser.add_argument(
            '--collection', type=str, default='',
            help='Rebuild a specific collection (default: all)',
        )
        parser.add_argument(
            '--batch-size', type=int, default=1000,
            help='Chroma page size (default: 1000)',
        )

    def handle(self, *args, **options):
        target = options['collection']

        if not target or target == QURAN_COLLECTION:
            self._rebuild(QURAN_COLLECTION, 'quran', options['batch_size'])

        if not target or target == HADITH_COLLECTION:
            self._rebuild(HADITH_COLLECTION, 'hadith', options['batch_size'])

    def _documents(self, collection, collection_name: str, batch_size: int):
        total = collection.count()
        offset = 0
        while offset < total:
            data = collection.get(
                limit=batch_size, offset=offset,
                include=['metadatas'],
            )
            ids = data.get('ids') or []
            if not ids:
                break
            metadatas = data.get('metadatas') or []
            for index, doc_id in enumerate(ids):
                meta = metadatas[index] if index < len(metadatas) else {}
                text = search_text(meta or {}, collection_name)
                if text:
                    yield {'id': doc_id, 'text_normalized': text}
            offset += len(ids)

    def _rebuild(self, name: str, corpus_type: str, batch_size: int):
        self.stdout.write(f"Rebuilding BM25 index for '{name}' ...")

        collection = get_or_create_collection(name=name)
        if collection.count() == 0:
            self.stderr.write(self.style.WARNING(f"No documents in '{name}' — skipping"))
            return

        bm25 = BM25Index(Path.home() / '.divinityai' / 'bm25_indexes')
        documents = list(self._documents(collection, name, batch_size))
        count = len(documents)
        bm25.build(documents)
        bm25_path = bm25.save(name)

        from corpus.models import IngestedCollection
        IngestedCollection.objects.update_or_create(
            name=name,
            defaults={
                'corpus_type': corpus_type,
                'document_count': count,
                'bm25_index_path': str(bm25_path),
            },
        )

        self.stdout.write(self.style.SUCCESS(
            f"Rebuilt BM25 index for '{name}': {count} docs → {bm25_path}"
        ))