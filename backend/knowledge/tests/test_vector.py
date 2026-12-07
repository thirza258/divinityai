import json
import random
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import chromadb
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from knowledge.keys import content_hash
from knowledge.models import DatasetVersion
from knowledge.vector_sync import COLLECTIONS, canonical_records, compute_plan, read_index_entries
from knowledge.tests.helpers import (
    SYNTHETIC, VERSE_REFS, QuranImportMixin, approve, run_import, tanzil_text, verse_text,
)

SYNC = 'knowledge.management.commands.sync_vector_index'


class FakeEmbedder:
    """Deterministic stand-in for Ollama; records every embedded batch."""

    calls: list = []

    def __call__(self, documents):
        FakeEmbedder.calls.append(list(documents))
        return [[float(len(d)), 1.0, 0.5] for d in documents]


class ChromaMixin:
    """Real in-memory Chroma with fresh collections per test."""

    def setUp(self):
        super().setUp()
        self.client = chromadb.EphemeralClient()
        for name in COLLECTIONS.values():
            self._drop(name)
            self.addCleanup(self._drop, name)
        FakeEmbedder.calls = []

    def _drop(self, name):
        try:
            self.client.delete_collection(name)
        except Exception:
            pass

    def collection(self, corpus='quran'):
        return self.client.get_or_create_collection(COLLECTIONS[corpus], embedding_function=None)

    def put(self, doc_id, **metadata):
        self.collection().add(ids=[doc_id], documents=['old'], embeddings=[[0.0, 0.0, 0.0]],
                              metadatas=[{'source_tag': 'old', **metadata}])

    def sync(self, *args):
        out = StringIO()
        with patch(f'{SYNC}.get_chroma_client', return_value=self.client), \
                patch(f'{SYNC}.OllamaEmbeddingFunction', FakeEmbedder), \
                patch(f'{SYNC}.get_or_create_collection',
                      side_effect=lambda name, embedding_function: self.collection()):
            call_command('sync_vector_index', *args, stdout=out, stderr=StringIO())
        return json.loads(out.getvalue())


class IngestTraceabilityTests(TestCase):
    """ingest_quran / ingest_hadith keep ids and add canonical_id + content_hash."""

    def ingest(self, command, filename, records, **options):
        with tempfile.TemporaryDirectory() as data_dir:
            Path(data_dir, filename).write_text(json.dumps(records, ensure_ascii=False), encoding='utf-8')
            module = f'corpus.management.commands.{command}'
            with patch(f'{module}.add_documents') as add_documents, \
                    patch(f'{module}.get_or_create_collection'), \
                    patch(f'{module}.OllamaEmbeddingFunction'), \
                    patch(f'{module}.BM25Index') as bm25:
                bm25.return_value.save.return_value = Path(data_dir, 'bm25.pkl')
                call_command(command, data_dir=data_dir, stdout=StringIO(), **options)
        return add_documents.call_args.kwargs

    def test_ingest_quran_adds_canonical_metadata(self):
        kwargs = self.ingest('ingest_quran', 'quran_ayahs.json', [
            {'id': 'custom-id', 'surah_number': 1, 'ayah_number': 1, 'text_ar': verse_text(1, 1), 'text_en': 'en'},
            {'surah_number': 1, 'ayah_number': 2, 'text_ar': verse_text(1, 2)},
        ])
        self.assertEqual(kwargs['ids'], ['custom-id', 'q_1_2'])
        first, second = kwargs['metadatas']
        self.assertEqual(first['canonical_id'], 'quran:1:1')
        self.assertEqual(first['content_hash'], content_hash(verse_text(1, 1)))
        self.assertEqual((first['source_tag'], first['text_en']), ('Q 1:1', 'en'))
        self.assertEqual(second['canonical_id'], 'quran:1:2')
        self.assertNotIn('dataset_version', first)

    def test_ingest_hadith_adds_canonical_metadata(self):
        kwargs = self.ingest('ingest_hadith', 'hadith_synthetic.json', [
            {'collection': 'synthetic', 'hadith_number': 7, 'text_ar': f'{SYNTHETIC} 7'},
            {'collection': '', 'hadith_number': 8, 'text_ar': f'{SYNTHETIC} 8'},
        ], collections='synthetic')
        self.assertEqual(kwargs['ids'], ['h_synthetic_7', 'h__8'])
        first, second = kwargs['metadatas']
        self.assertEqual(first['canonical_id'], 'hadith:synthetic:7')
        self.assertEqual(first['content_hash'], content_hash(f'{SYNTHETIC} 7'))
        self.assertNotIn('canonical_id', second)  # no collection slug: no key, still ingested


class SyncPlanTests(ChromaMixin, QuranImportMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.import_quran()
        approve('test-quran')

    def test_ingested_index_matches_imported_canonical_records(self):
        ayahs = [{'surah_number': s, 'ayah_number': a, 'juz': s, 'text_ar': verse_text(s, a)} for s, a in VERSE_REFS]
        kwargs = IngestTraceabilityTests.ingest(self, 'ingest_quran', 'quran_ayahs.json', ayahs)
        self.collection().add(ids=kwargs['ids'], documents=kwargs['documents'],
                              embeddings=[[0.0, 0.0, 0.0]] * len(ayahs), metadatas=kwargs['metadatas'])
        records, conflicts = canonical_records('quran')
        plan = compute_plan('quran', records, conflicts, read_index_entries(self.collection()))
        self.assertEqual(plan['summary']['add'], 0)
        self.assertEqual(plan['summary']['delete'], 0)
        # Same ids and hashes: only the dataset version mark is missing, so no re-embedding.
        self.assertEqual({u['reason'] for u in plan['update']}, {'metadata_changed'})
        self.assertEqual([u['doc_id'] for u in plan['update']], [f'q_{s}_{a}' for s, a in VERSE_REFS])

    def test_plan_categories(self):
        good = {'content_hash': content_hash(verse_text(1, 1)), 'dataset_version': 'test-quran@1'}
        self.put('q_1_1', canonical_id='quran:1:1', **good)
        self.put('dup-of-1-1', canonical_id='quran:1:1', **good)
        self.put('q_1_2', canonical_id='quran:1:2', content_hash='stale', dataset_version='test-quran@1')
        self.put('q_1_3', canonical_id='quran:1:3', content_hash=content_hash(verse_text(1, 3)))
        self.put('q_2_1')  # untracked doc at a default id: adopted
        self.put('legacy-doc')  # untracked elsewhere: reported, never deleted
        self.put('q_9_9', canonical_id='quran:9:9', content_hash='x')
        records, conflicts = canonical_records('quran')
        plan = compute_plan('quran', records, conflicts, read_index_entries(self.collection()))
        self.assertEqual(plan['add'], [{'doc_id': 'q_2_2', 'canonical_id': 'quran:2:2'}])
        self.assertEqual(plan['update'], [
            {'doc_id': 'q_1_2', 'canonical_id': 'quran:1:2', 'reason': 'content_changed'},
            {'doc_id': 'q_1_3', 'canonical_id': 'quran:1:3', 'reason': 'metadata_changed'},
            {'doc_id': 'q_2_1', 'canonical_id': 'quran:2:1', 'reason': 'untracked_doc_id'},
        ])
        self.assertEqual(plan['delete'], [
            {'doc_id': 'dup-of-1-1', 'canonical_id': 'quran:1:1', 'reason': 'duplicate'},
            {'doc_id': 'q_9_9', 'canonical_id': 'quran:9:9', 'reason': 'not_published'},
        ])
        self.assertEqual(plan['untracked'], ['legacy-doc'])
        self.assertEqual(plan['summary']['unchanged'], 1)

    def test_plan_is_deterministic(self):
        for s, a in VERSE_REFS[:3]:
            self.put(f'q_{s}_{a}', canonical_id=f'quran:{s}:{a}', content_hash='stale')
        self.put('q_7_7', canonical_id='quran:7:7')
        records, conflicts = canonical_records('quran')
        entries = read_index_entries(self.collection())
        expected = compute_plan('quran', records, conflicts, entries)
        for seed in range(5):
            shuffled = entries[:]
            random.Random(seed).shuffle(shuffled)
            self.assertEqual(compute_plan('quran', records, conflicts, shuffled), expected)

    def test_uses_latest_published_version_only(self):
        self.import_quran(text=tanzil_text(label='v2 '), version='2')
        records, _ = canonical_records('quran')
        self.assertEqual(records['quran:1:1']['dataset_version'], 'test-quran@1')  # v2 not approved yet
        approve('test-quran', '2')
        records, _ = canonical_records('quran')
        self.assertEqual({r['dataset_version'] for r in records.values()}, {'test-quran@2'})
        self.assertEqual(records['quran:1:1']['document'], verse_text(1, 1, 'v2 '))

    def test_unpublished_records_are_never_indexed(self):
        self.import_quran(identifier='unapproved-quran')
        records, conflicts = canonical_records('quran')
        self.assertEqual({r['dataset_version'] for r in records.values()}, {'test-quran@1'})
        self.assertEqual(conflicts, [])

    def test_two_published_sources_for_one_key_conflict(self):
        self.import_quran(identifier='other-quran')
        approve('other-quran')
        self.put('q_1_1', canonical_id='quran:1:1')
        records, conflicts = canonical_records('quran')
        self.assertEqual(records, {})
        self.assertEqual(conflicts, [f'quran:{s}:{a}' for s, a in VERSE_REFS])
        plan = compute_plan('quran', records, conflicts, read_index_entries(self.collection()))
        self.assertEqual(plan['delete'], [])  # conflicting keys are left untouched


class SyncCommandTests(ChromaMixin, QuranImportMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.import_quran()
        approve('test-quran')

    def snapshot(self):
        return self.collection().get(include=['metadatas', 'documents', 'embeddings'])

    def test_dry_run_is_default_and_writes_nothing(self):
        self.put('q_1_1', canonical_id='quran:1:1', content_hash='stale')
        before = self.snapshot()
        plan = self.sync('--corpus', 'quran')
        self.assertEqual(plan['summary']['add'], 4)
        self.assertEqual(plan['summary']['update'], 1)
        after = self.snapshot()
        self.assertEqual(after['ids'], before['ids'])
        self.assertEqual(after['metadatas'], before['metadatas'])
        self.assertEqual(FakeEmbedder.calls, [])

    def test_apply_executes_plan_and_converges(self):
        self.put('q_1_1', canonical_id='quran:1:1', content_hash='stale')
        self.put('q_1_2', canonical_id='quran:1:2', content_hash=content_hash(verse_text(1, 2)))
        self.put('q_9_9', canonical_id='quran:9:9')
        self.sync('--corpus', 'quran', '--apply')

        # Only content changes and additions are embedded; metadata-only updates are not.
        embedded = sorted(doc for batch in FakeEmbedder.calls for doc in batch)
        self.assertEqual(embedded, sorted(verse_text(s, a) for s, a in VERSE_REFS if (s, a) != (1, 2)))
        data = self.collection().get(ids=['q_1_1', 'q_1_2'], include=['metadatas', 'documents'])
        by_id = dict(zip(data['ids'], zip(data['documents'], data['metadatas'])))
        self.assertEqual(by_id['q_1_1'][0], verse_text(1, 1))
        self.assertEqual(by_id['q_1_1'][1]['content_hash'], content_hash(verse_text(1, 1)))
        self.assertEqual(by_id['q_1_2'][0], 'old')  # not re-embedded
        self.assertEqual(by_id['q_1_2'][1]['dataset_version'], 'test-quran@1')
        self.assertEqual(self.collection().get(ids=['q_9_9'])['ids'], [])

        plan = self.sync('--corpus', 'quran')
        self.assertEqual(
            {k: plan['summary'][k] for k in ('add', 'update', 'delete', 'unchanged')},
            {'add': 0, 'update': 0, 'delete': 0, 'unchanged': 5},
        )

    def test_apply_refuses_to_add_beside_untracked_entries(self):
        self.put('legacy-doc')  # e.g. written by an external ingest script without canonical_id
        with self.assertRaisesMessage(CommandError, '--reindex'):
            self.sync('--corpus', 'quran', '--apply')
        self.assertEqual(self.collection().get()['ids'], ['legacy-doc'])
        self.assertEqual(FakeEmbedder.calls, [])

    def test_metadata_only_update_keeps_existing_text_en(self):
        for s, a in VERSE_REFS:
            self.put(f'q_{s}_{a}', canonical_id=f'quran:{s}:{a}', content_hash=content_hash(verse_text(s, a)),
                     text_en='legacy english')
        plan = self.sync('--corpus', 'quran', '--apply')
        self.assertEqual({u['reason'] for u in plan['update']}, {'metadata_changed'})
        metadata = self.collection().get(ids=['q_1_1'], include=['metadatas'])['metadatas'][0]
        self.assertEqual(metadata['text_en'], 'legacy english')
        self.assertEqual(metadata['dataset_version'], 'test-quran@1')
        self.assertEqual(FakeEmbedder.calls, [])

    def test_translation_of_inactive_quran_version_rejected(self):
        content = '\n'.join(f'{s}|{a}|synthetic english {s}:{a}' for s, a in VERSE_REFS)
        run_import('import_quran_translation', text=self.path('en.txt', content), quran_dataset='test-quran:1',
                   language='en', translator='Synthetic', identifier='test-en', dataset_version='1')
        approve('test-en')
        self.import_quran(text=tanzil_text(label='v2 '), version='2')
        approve('test-quran', '2')
        with self.assertRaisesMessage(CommandError, 'not the active published one'):
            self.sync('--corpus', 'quran', '--translation-dataset', 'test-en')

    def test_apply_creates_missing_collection(self):
        self._drop(COLLECTIONS['quran'])
        self.sync('--corpus', 'quran', '--apply')
        self.assertEqual(self.collection().count(), 5)

    def test_translation_dataset_fills_text_en(self):
        content = '\n'.join(f'{s}|{a}|synthetic english {s}:{a}' for s, a in VERSE_REFS)
        run_import('import_quran_translation', text=self.path('en.txt', content), quran_dataset='test-quran',
                   language='en', translator='Synthetic', identifier='test-en', dataset_version='1')
        with self.assertRaisesMessage(CommandError, 'not approved'):
            self.sync('--corpus', 'quran', '--translation-dataset', 'test-en')
        approve('test-en')
        self.sync('--corpus', 'quran', '--translation-dataset', 'test-en', '--apply')
        metadata = self.collection().get(ids=['q_2_2'], include=['metadatas'])['metadatas'][0]
        self.assertEqual(metadata['text_en'], 'synthetic english 2:2')
        self.assertEqual(metadata['translation_version'], 'test-en@1')

    def test_apply_refuses_conflicts(self):
        self.import_quran(identifier='other-quran')
        approve('other-quran')
        with self.assertRaisesMessage(CommandError, 'more than one dataset'):
            self.sync('--corpus', 'quran', '--apply')

    def test_apply_refuses_to_empty_index_without_published_records(self):
        self.put('q_1_1', canonical_id='quran:1:1')
        DatasetVersion.objects.update(publication_approved=False)
        with self.assertRaisesMessage(CommandError, 'refusing to delete'):
            self.sync('--corpus', 'quran', '--apply')
        self.assertEqual(self.collection().get(ids=['q_1_1'])['ids'], ['q_1_1'])
