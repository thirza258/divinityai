"""
Plan (default) or apply a sync of a Chroma collection with the published
canonical records.  See ``knowledge.vector_sync`` for the plan rules.

Usage::

    python manage.py sync_vector_index --corpus quran [--translation-dataset <identifier>[:version]]
    python manage.py sync_vector_index --corpus hadith --apply

The plan is printed to stdout as JSON.  After ``--apply`` run
``build_indexes`` to rebuild BM25 from the updated collection.
"""

import json

from chromadb.errors import NotFoundError
from django.core.management.base import BaseCommand, CommandError

from chroma.chroma_utils import get_chroma_client, get_or_create_collection
from knowledge.importing import resolve_dataset
from knowledge.models import DatasetVersion, QuranTranslation, QuranVerse
from knowledge.vector_sync import (
    COLLECTIONS, apply_plan, canonical_records, compute_plan, latest_published, read_index_entries,
)
from retrieval.dense_rag import OllamaEmbeddingFunction


class Command(BaseCommand):
    help = 'Sync the vector index with published canonical records (dry run unless --apply)'

    def add_arguments(self, parser):
        parser.add_argument('--corpus', choices=sorted(COLLECTIONS), required=True)
        parser.add_argument(
            '--translation-dataset', default='',
            help='Published English Quran translation (identifier[:version]) used for text_en',
        )
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run', action='store_true', help='Print the plan without changes (default)')
        mode.add_argument('--apply', action='store_true', help='Execute the plan')

    def handle(self, *args, **options):
        corpus = options['corpus']
        translation = None
        if options['translation_dataset']:
            if corpus != 'quran':
                raise CommandError('--translation-dataset applies to --corpus quran only')
            translation = resolve_dataset(options['translation_dataset'])
            if not DatasetVersion.objects.published().filter(pk=translation.pk).exists():
                raise CommandError(f'{translation} is not approved for publication')
            if QuranTranslation.objects.filter(dataset=translation).exclude(language='en').exists():
                raise CommandError(f'{translation} is not an English translation (text_en)')
            active = latest_published(QuranVerse.objects.published())
            if QuranTranslation.objects.filter(dataset=translation).exclude(verse__dataset__in=active).exists():
                raise CommandError(f'{translation} translates a Quran version that is not the active published one')

        records, conflicts = canonical_records(corpus, translation)
        name = COLLECTIONS[corpus]
        try:
            collection = get_chroma_client().get_collection(name)
        except NotFoundError:
            collection = None
        entries = read_index_entries(collection) if collection is not None else []
        plan = compute_plan(corpus, records, conflicts, entries)
        self.stdout.write(json.dumps(plan, indent=2, ensure_ascii=False))

        if not options['apply']:
            self.stderr.write('Dry run: nothing changed. Re-run with --apply to execute this plan.')
            return
        if conflicts:
            raise CommandError(f'{len(conflicts)} canonical key(s) are published by more than one dataset; resolve first')
        if not records and plan['delete']:
            raise CommandError('No published canonical records for this corpus; refusing to delete index entries')
        if plan['untracked'] and plan['add']:
            raise CommandError(
                f"{len(plan['untracked'])} index entries have no canonical_id, so adding records could duplicate "
                f"them. Re-ingest with ingest_quran/ingest_hadith --reindex (which writes canonical_id) "
                f"or remove those entries first."
            )

        embedder = OllamaEmbeddingFunction()
        if collection is None:
            collection = get_or_create_collection(name=name, embedding_function=embedder)
        apply_plan(plan, records, collection, embedder)
        summary = plan['summary']
        self.stderr.write(self.style.SUCCESS(
            f"Applied: {summary['add']} added, {summary['update']} updated, {summary['delete']} deleted. "
            f"Run build_indexes to refresh BM25."
        ))
