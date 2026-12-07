"""Tests for the Phase 2 retrieval orchestrator, reranker, config and the
dense helpers it relies on.

Passages are synthetic test sentences, not Quran or Hadith text.
"""

import copy
import json
import os
import sys
import tempfile
import types
from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase

from corpus.arabic_utils import normalize_arabic
from corpus.bm25_index import BM25Index
from retrieval import orchestrator, reranker
from retrieval.config import RetrievalConfig
from retrieval.dense_rag import (
    HADITH_COLLECTION,
    QURAN_COLLECTION,
    fetch_chunks,
    retrieve_dense_all_corpora,
)
from retrieval.orchestrator import _rrf_fuse, diversify, retrieve_evidence

HYDE_TEXT = 'SYNTHETIC HYDE PASSAGE that must never become evidence'


def _chunk(chunk_id, tag, text_ar='نص تجريبي', distance=0.1, ranks=None, text_en='synthetic text'):
    chunk = {
        'id': chunk_id,
        'text': text_ar,
        'metadata': {'source_tag': tag, 'corpus': 'quran' if tag.startswith('Q') else 'hadith',
                     'text_ar': text_ar, 'text_en': text_en},
        'distance': distance,
    }
    if ranks is not None:
        chunk['variant_ranks'] = ranks
    return chunk


def _variants(*kinds):
    texts = {'original': 'synthetic question', 'hyde': HYDE_TEXT, 'keywords': 'synthetic', 'sub_query': 'sub question'}
    return [{'text': texts[k], 'kind': k, 'origin_query': 'synthetic question'} for k in kinds]


def _config(**overrides):
    # Sparse off by default so tests never read a developer's real indexes.
    return RetrievalConfig(**{'use_sparse': False, **overrides})


def _scored(chunks):
    """Give hand-built chunks the retrieval_scores the orchestrator adds."""
    for chunk in chunks:
        chunk.setdefault('retrieval_scores', {})
    return chunks


class RRFFusionTests(SimpleTestCase):
    def test_scores_match_hand_computed_rrf(self):
        a, b, c = _chunk('a', 'Q 1:1'), _chunk('b', 'Q 1:2'), _chunk('c', 'Q 1:3')
        fused = _rrf_fuse([('dense', (0,), [a, b]), ('sparse', (0,), [b, c])], ['original'], 60)
        self.assertEqual([f['id'] for f in fused], ['b', 'a', 'c'])
        scores = {f['id']: f['retrieval_scores']['rrf'] for f in fused}
        self.assertAlmostEqual(scores['b'], 1 / 62 + 1 / 61, places=6)
        self.assertAlmostEqual(scores['a'], 1 / 61, places=6)
        self.assertAlmostEqual(scores['c'], 1 / 62, places=6)

    def test_ranks_are_best_rank_per_retriever(self):
        a, b = _chunk('a', 'Q 1:1'), _chunk('b', 'Q 1:2')
        fused = _rrf_fuse([
            ('dense', (0,), [a, b]), ('dense', (1,), [b, a]), ('sparse', (1,), [b]),
        ], ['original', 'hyde'], 60)
        by_id = {f['id']: f['retrieval_scores'] for f in fused}
        self.assertEqual(by_id['b']['dense_rank'], 1)
        self.assertEqual(by_id['b']['sparse_rank'], 1)
        self.assertEqual(by_id['a']['dense_rank'], 1)
        self.assertIsNone(by_id['a']['sparse_rank'])

    def test_dedup_by_source_tag_counts_once_per_list(self):
        first, same_source = _chunk('id-1', 'C Synthetic/7'), _chunk('id-2', 'C Synthetic/7')
        other = _chunk('id-3', 'C Synthetic/8')
        fused = _rrf_fuse([('dense', (0,), [first, same_source, other])], ['original'], 60)
        self.assertEqual([f['id'] for f in fused], ['id-1', 'id-3'])
        # 'id-3' keeps rank 2: the duplicate did not take a rank slot.
        self.assertAlmostEqual(fused[1]['retrieval_scores']['rrf'], 1 / 62, places=6)

    def test_untagged_chunks_dedup_by_id(self):
        fused = _rrf_fuse([('dense', (0,), [{'id': 'x', 'metadata': {}}, {'id': 'x', 'metadata': {}}])], ['original'], 60)
        self.assertEqual(len(fused), 1)

    def test_internal_variant_ranks_are_not_exposed(self):
        fused = _rrf_fuse([('dense', (0,), [_chunk('a', 'Q 1:1', ranks={0: 1})])], ['original'], 60)
        self.assertNotIn('variant_ranks', fused[0])


class DiversifyTests(SimpleTestCase):
    def test_caps_per_surah_and_keeps_overflow_at_the_end(self):
        chunks = [_chunk(f'q2-{i}', f'Q 2:{i}', text_ar=f'نص رقم {i}') for i in range(1, 6)]
        chunks += [_chunk(f'q3-{i}', f'Q 3:{i}', text_ar=f'جملة رقم {i}') for i in range(1, 3)]
        result = diversify(chunks, max_per_group=3)
        self.assertEqual(
            [c['id'] for c in result],
            ['q2-1', 'q2-2', 'q2-3', 'q3-1', 'q3-2', 'q2-4', 'q2-5'],
        )

    def test_caps_per_hadith_collection(self):
        chunks = [
            _chunk('b1', 'C SynthA/1', text_ar='نص أول'),
            _chunk('b2', 'C SynthA/2', text_ar='نص ثان'),
            _chunk('m5', 'C SynthB/5', text_ar='نص ثالث'),
        ]
        self.assertEqual([c['id'] for c in diversify(chunks, max_per_group=1)], ['b1', 'm5', 'b2'])

    def test_near_duplicates_are_demoted(self):
        chunks = [
            _chunk('a', 'C SynthA/1', text_ar='نص تجريبي مكرر في مجموعتين'),
            _chunk('b', 'C SynthB/9', text_ar='نَصٌّ تَجْرِيبِيٌّ مُكَرَّرٌ فِي مَجْمُوعَتَيْنِ'),
            _chunk('c', 'Q 4:1', text_ar='جملة مختلفة تماما'),
        ]
        self.assertEqual([c['id'] for c in diversify(chunks, max_per_group=3)], ['a', 'c', 'b'])

    def test_untagged_chunks_are_never_capped(self):
        chunks = [{'id': f'x{i}', 'metadata': {}, 'text': f'نص {i} مختلف'} for i in range(4)]
        self.assertEqual(diversify(chunks, max_per_group=1), chunks)


class RerankerTests(SimpleTestCase):
    def _config(self, **overrides):
        return RetrievalConfig(**{
            'use_rerank': True, 'rerank_provider': 'http', 'rerank_url': 'http://reranker.test/rerank',
            **overrides,
        })

    def _response(self, payload):
        resp = MagicMock()
        resp.json.return_value = payload
        resp.raise_for_status.return_value = None
        return resp

    @patch('retrieval.reranker.requests.post')
    def test_disabled_makes_no_request(self, mock_post):
        result = reranker.rerank('q', ['d'], RetrievalConfig())
        self.assertEqual(result.status, 'disabled')
        self.assertIsNone(result.scores)
        mock_post.assert_not_called()

    @patch('retrieval.reranker.requests.post')
    def test_tei_style_request_and_response(self, mock_post):
        mock_post.return_value = self._response([{'index': 1, 'score': 0.9}, {'index': 0, 'score': 0.1}])
        result = reranker.rerank('q', ['d0', 'd1'], self._config(rerank_api_key='secret', rerank_timeout=3.0))
        self.assertEqual(result.status, 'applied')
        self.assertEqual(result.scores, [0.1, 0.9])
        kwargs = mock_post.call_args.kwargs
        self.assertEqual(kwargs['json']['texts'], ['d0', 'd1'])
        self.assertEqual(kwargs['json']['query'], 'q')
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer secret')
        self.assertEqual(kwargs['timeout'], 3.0)

    @patch('retrieval.reranker.requests.post')
    def test_cohere_style_request_and_response(self, mock_post):
        mock_post.return_value = self._response({'results': [
            {'index': 0, 'relevance_score': 0.2}, {'index': 1, 'relevance_score': 0.7},
        ]})
        result = reranker.rerank('q', ['d0', 'd1'], self._config(rerank_api_style='cohere', rerank_model='m'))
        self.assertEqual(result.scores, [0.2, 0.7])
        payload = mock_post.call_args.kwargs['json']
        self.assertEqual(payload['documents'], ['d0', 'd1'])
        self.assertEqual(payload['model'], 'm')
        self.assertNotIn('Authorization', mock_post.call_args.kwargs['headers'])

    @patch('retrieval.reranker.requests.post')
    def test_batches_keep_document_positions(self, mock_post):
        mock_post.side_effect = [
            self._response([{'index': 0, 'score': 0.5}, {'index': 1, 'score': 0.6}]),
            self._response([{'index': 0, 'score': 0.7}]),
        ]
        result = reranker.rerank('q', ['d0', 'd1', 'd2'], self._config(rerank_batch_size=2))
        self.assertEqual(result.scores, [0.5, 0.6, 0.7])
        self.assertEqual(mock_post.call_count, 2)

    @patch('retrieval.reranker.requests.post', side_effect=requests.Timeout('slow'))
    def test_timeout_reports_error(self, mock_post):
        result = reranker.rerank('q', ['d0'], self._config())
        self.assertEqual(result.status, 'error')
        self.assertIsNone(result.scores)
        self.assertIn('slow', result.error)

    @patch('retrieval.reranker.requests.post')
    def test_missing_scores_reports_error(self, mock_post):
        mock_post.return_value = self._response([{'index': 0, 'score': 0.5}])
        self.assertEqual(reranker.rerank('q', ['d0', 'd1'], self._config()).status, 'error')

    @patch('retrieval.reranker.requests.post')
    def test_out_of_range_index_reports_error(self, mock_post):
        mock_post.return_value = self._response([{'index': 5, 'score': 0.5}])
        self.assertEqual(reranker.rerank('q', ['d0'], self._config()).status, 'error')

    def test_http_without_url_is_unavailable(self):
        self.assertEqual(reranker.rerank('q', ['d0'], self._config(rerank_url='')).status, 'unavailable')

    def test_local_without_sentence_transformers_is_unavailable(self):
        with patch.dict(sys.modules, {'sentence_transformers': None}):
            result = reranker.rerank('q', ['d0'], self._config(rerank_provider='local'))
        self.assertEqual(result.status, 'unavailable')

    def test_local_cross_encoder_is_used_when_installed(self):
        model = MagicMock()
        model.predict.return_value = [0.3, 0.8]
        fake_module = types.SimpleNamespace(CrossEncoder=MagicMock(return_value=model))
        with patch.dict(sys.modules, {'sentence_transformers': fake_module}), \
                patch.dict(reranker._local_models, {}, clear=True):
            result = reranker.rerank('q', ['d0', 'd1'], self._config(rerank_provider='local', rerank_model='local-model'))
        self.assertEqual(result.status, 'applied')
        self.assertEqual(result.scores, [0.3, 0.8])
        fake_module.CrossEncoder.assert_called_once_with('local-model')
        self.assertEqual(model.predict.call_args.args[0], [('q', 'd0'), ('q', 'd1')])


class RetrieveEvidenceTests(SimpleTestCase):
    def _dense(self, results):
        return MagicMock(return_value=results)

    def test_dense_called_once_with_all_variants_original_first(self):
        dense = self._dense([_chunk('a', 'Q 1:1')])
        retrieve_evidence('synthetic question', _variants('original', 'hyde'), _config(), dense_retriever=dense)
        dense.assert_called_once()
        kwargs = dense.call_args.kwargs
        self.assertEqual(kwargs['query_variants'], ['synthetic question', HYDE_TEXT])
        self.assertIsNone(kwargs['max_distance'])

    def test_empty_variants_mean_original_query(self):
        dense = self._dense([])
        result = retrieve_evidence('synthetic question', [], _config(), dense_retriever=dense)
        self.assertEqual(dense.call_args.kwargs['query_variants'], ['synthetic question'])
        self.assertEqual(result['variants'][0]['kind'], 'original')

    def test_matched_variants_recorded_by_index_and_kind(self):
        dense = self._dense([
            _chunk('a', 'Q 1:1', ranks={0: 1}),
            _chunk('b', 'Q 1:2', ranks={1: 1}),
            _chunk('c', 'Q 1:3', ranks={0: 2, 1: 2}),
        ])
        result = retrieve_evidence('synthetic question', _variants('original', 'hyde'), _config(diversify=False),
                                   dense_retriever=dense)
        matched = {c['id']: c['matched_variants'] for c in result['chunks']}
        self.assertEqual(matched['a'], [{'index': 0, 'kind': 'original'}])
        self.assertEqual(matched['b'], [{'index': 1, 'kind': 'hyde'}])
        self.assertEqual(matched['c'], [{'index': 0, 'kind': 'original'}, {'index': 1, 'kind': 'hyde'}])
        # Matched by both variants: c outranks single-variant hits.
        self.assertEqual(result['chunks'][0]['id'], 'c')

    def test_hyde_text_never_appears_in_chunks(self):
        dense = self._dense([_chunk('a', 'Q 1:1', ranks={0: 1, 1: 1}), _chunk('b', 'Q 1:2', ranks={1: 2})])
        result = retrieve_evidence('synthetic question', _variants('original', 'hyde', 'keywords'), _config(),
                                   dense_retriever=dense)
        self.assertTrue(result['chunks'])
        self.assertNotIn(HYDE_TEXT, json.dumps(result['chunks'], ensure_ascii=False))
        self.assertEqual({c['id'] for c in result['chunks']}, {'a', 'b'})

    def test_retrieved_text_and_metadata_are_unchanged(self):
        retrieved = [
            _chunk('a', 'Q 1:1', text_ar='نَصٌّ تَجْرِيبِيٌّ عَلَى ٱلرَّحْمَةِ', ranks={0: 1}),
            _chunk('b', 'C SynthA/2', text_ar='جُمْلَةٌ أُخْرَى', ranks={0: 2}),
        ]
        before = copy.deepcopy(retrieved)
        result = retrieve_evidence('نص تجريبي', [], _config(), dense_retriever=self._dense(retrieved))
        self.assertEqual(retrieved, before)
        for chunk, original in zip(sorted(result['chunks'], key=lambda c: c['id']), before):
            self.assertEqual(chunk['text'], original['text'])
            self.assertEqual(chunk['metadata'], original['metadata'])
            self.assertEqual(chunk['distance'], original['distance'])

    def test_retriever_without_variant_ranks_is_credited_to_all_variants(self):
        result = retrieve_evidence('synthetic question', _variants('original', 'hyde'), _config(),
                                   dense_retriever=self._dense([_chunk('a', 'Q 1:1')]))
        self.assertEqual([m['kind'] for m in result['chunks'][0]['matched_variants']], ['original', 'hyde'])
        self.assertEqual(result['chunks'][0]['retrieval_scores']['dense_rank'], 1)

    def test_top_k_limits_results(self):
        chunks = [_chunk(f'c{i}', f'Q {i}:1', text_ar=f'نص {i} مختلف', ranks={0: i}) for i in range(1, 8)]
        result = retrieve_evidence('q', [], _config(top_k=3), dense_retriever=self._dense(chunks))
        self.assertEqual([c['id'] for c in result['chunks']], ['c1', 'c2', 'c3'])
        self.assertEqual(result['counts']['returned'], 3)
        self.assertEqual(result['counts']['fused'], 7)

    def test_quran_verse_intent_skips_diversification(self):
        chunks = [_chunk(f'c{i}', f'Q 1:{i}', text_ar=f'نص {i} مختلف', ranks={0: i}) for i in range(1, 4)]
        chunks.append(_chunk('other', 'Q 2:1', text_ar='جملة أخرى', ranks={0: 4}))
        dense = self._dense(chunks)
        lookup = retrieve_evidence('q', [], _config(max_per_group=2), intent='quran_verse', dense_retriever=dense)
        general = retrieve_evidence('q', [], _config(max_per_group=2), dense_retriever=dense)
        self.assertEqual([c['id'] for c in lookup['chunks']], ['c1', 'c2', 'c3', 'other'])
        self.assertEqual([c['id'] for c in general['chunks']], ['c1', 'c2', 'other', 'c3'])

    def test_dense_failure_without_other_candidates_raises(self):
        dense = MagicMock(side_effect=RuntimeError('ollama down'))
        with self.assertRaises(RuntimeError):
            retrieve_evidence('q', [], _config(), dense_retriever=dense)

    def test_dense_failure_degrades_to_sparse_hits(self):
        dense = MagicMock(side_effect=RuntimeError('ollama down'))
        sparse_chunk = _chunk('s1', 'Q 5:5', distance=None)
        with patch.object(orchestrator, '_sparse_lists', return_value=([('sparse', (0,), [sparse_chunk])], 'ok')):
            result = retrieve_evidence('q', [], _config(use_sparse=True), dense_retriever=dense)
        self.assertEqual(result['status'], {'dense': 'error', 'sparse': 'ok'})
        self.assertEqual(result['mode'], 'sparse')
        self.assertEqual([c['id'] for c in result['chunks']], ['s1'])

    def test_everything_disabled_returns_nothing(self):
        result = retrieve_evidence('q', [], _config(use_dense=False))
        self.assertEqual(result['chunks'], [])
        self.assertEqual(result['mode'], 'none')

    def test_result_metadata_is_plain_json(self):
        result = retrieve_evidence('q', _variants('original'), _config(),
                                   dense_retriever=self._dense([_chunk('a', 'Q 1:1')]))
        json.dumps({k: result[k] for k in ('mode', 'status', 'rerank_status', 'timings', 'counts', 'variants')})
        self.assertEqual(set(result['timings']), {'dense', 'fusion', 'rerank', 'total'})


class RetrieveEvidenceRerankTests(SimpleTestCase):
    def _config(self):
        return _config(use_rerank=True, rerank_provider='http', rerank_url='http://reranker.test/rerank',
                       diversify=False)

    @patch('retrieval.reranker.requests.post')
    def test_rerank_uses_original_query_and_reorders(self, mock_post):
        mock_post.return_value = MagicMock(json=MagicMock(return_value=[
            {'index': 0, 'score': 0.1}, {'index': 1, 'score': 0.9},
        ]))
        dense = MagicMock(return_value=[_chunk('a', 'Q 1:1', ranks={0: 1, 1: 1}), _chunk('b', 'Q 1:2', ranks={1: 2})])
        result = retrieve_evidence('synthetic question', _variants('original', 'hyde'), self._config(),
                                   dense_retriever=dense)
        self.assertEqual(mock_post.call_args.kwargs['json']['query'], 'synthetic question')
        self.assertNotIn(HYDE_TEXT, json.dumps(mock_post.call_args.kwargs['json']))
        self.assertEqual([c['id'] for c in result['chunks']], ['b', 'a'])
        self.assertEqual(result['chunks'][0]['retrieval_scores']['rerank'], 0.9)
        self.assertEqual(result['rerank_status'], 'applied')
        self.assertEqual(result['mode'], 'dense+rerank')

    @patch('retrieval.reranker.requests.post', side_effect=requests.ConnectionError('refused'))
    def test_rerank_failure_keeps_fused_order(self, mock_post):
        dense = MagicMock(return_value=[_chunk('a', 'Q 1:1', ranks={0: 1}), _chunk('b', 'Q 1:2', ranks={0: 2})])
        result = retrieve_evidence('q', [], self._config(), dense_retriever=dense)
        self.assertEqual([c['id'] for c in result['chunks']], ['a', 'b'])
        self.assertEqual(result['rerank_status'], 'error')
        self.assertIsNone(result['chunks'][0]['retrieval_scores']['rerank'])


class PhrasePromotionTests(SimpleTestCase):
    def test_arabic_phrase_in_query_promotes_containing_passage(self):
        dense = MagicMock(return_value=[
            _chunk('other', 'Q 1:1', text_ar='جملة لا تحتوي العبارة', ranks={0: 1}),
            _chunk('match', 'Q 1:2', text_ar='هَذَا نَصٌّ تَجْرِيبِيٌّ لِلِاخْتِبَارِ', ranks={0: 2}),
        ])
        result = retrieve_evidence('What does نص تجريبي mean?', [], _config(), dense_retriever=dense)
        self.assertEqual([c['id'] for c in result['chunks']], ['match', 'other'])
        self.assertTrue(result['chunks'][0]['retrieval_scores']['phrase_match'])
        self.assertFalse(result['chunks'][1]['retrieval_scores']['phrase_match'])
        self.assertEqual(result['chunks'][0]['metadata']['text_ar'], 'هَذَا نَصٌّ تَجْرِيبِيٌّ لِلِاخْتِبَارِ')

    def test_single_arabic_word_does_not_promote(self):
        dense = MagicMock(return_value=[
            _chunk('first', 'Q 1:1', text_ar='جملة أولى', ranks={0: 1}),
            _chunk('second', 'Q 1:2', text_ar='نص ثان', ranks={0: 2}),
        ])
        result = retrieve_evidence('meaning of نص', [], _config(), dense_retriever=dense)
        self.assertEqual([c['id'] for c in result['chunks']], ['first', 'second'])
        self.assertNotIn('phrase_match', result['chunks'][0]['retrieval_scores'])


class SparseRetrievalTests(SimpleTestCase):
    def setUp(self):
        cache = patch.dict(orchestrator._bm25_cache, {}, clear=True)
        cache.start()
        self.addCleanup(cache.stop)
        self.index_dir = tempfile.mkdtemp(prefix='bm25_orchestrator_')

    def _build_quran_index(self):
        index = BM25Index(self.index_dir)
        index.build([
            {'id': 'syn-1', 'text_normalized': normalize_arabic('نَصٌّ تَجْرِيبِيٌّ عَنِ الرَّحْمَةِ')},
            {'id': 'syn-2', 'text_normalized': normalize_arabic('جُمْلَةٌ عَنِ الطَّرِيقِ')},
            {'id': 'syn-3', 'text_normalized': normalize_arabic('كَلِمَاتٌ أُخْرَى')},
        ])
        index.save(QURAN_COLLECTION)

    def test_missing_index_files_are_skipped(self):
        dense = MagicMock(return_value=[_chunk('a', 'Q 1:1')])
        result = retrieve_evidence('q', [], _config(use_sparse=True, bm25_index_dir=self.index_dir),
                                   dense_retriever=dense)
        self.assertEqual(result['status']['sparse'], 'unavailable')
        self.assertEqual(result['mode'], 'dense')
        self.assertEqual([c['id'] for c in result['chunks']], ['a'])

    def test_bm25_hits_are_hydrated_and_ranked(self):
        self._build_quran_index()
        stored = {'syn-1': _chunk('syn-1', 'Q 9:1', distance=None), 'syn-2': _chunk('syn-2', 'Q 9:2', distance=None)}

        def fake_fetch(ids, collection):
            return [stored[i] for i in ids if collection == QURAN_COLLECTION and i in stored]

        with patch('retrieval.orchestrator.fetch_chunks', side_effect=fake_fetch) as fetch:
            result = retrieve_evidence('الرحمه', [], _config(use_dense=False, use_sparse=True,
                                                             bm25_index_dir=self.index_dir))
        self.assertEqual(result['mode'], 'sparse')
        self.assertEqual([c['id'] for c in result['chunks']], ['syn-1'])
        self.assertEqual(result['chunks'][0]['retrieval_scores']['sparse_rank'], 1)
        self.assertIsNone(result['chunks'][0]['retrieval_scores']['dense_rank'])
        self.assertIsNone(result['chunks'][0]['distance'])
        fetch.assert_any_call(['syn-1'], QURAN_COLLECTION)

    def test_sparse_hit_already_found_by_dense_is_not_refetched(self):
        self._build_quran_index()
        dense = MagicMock(return_value=[_chunk('syn-1', 'Q 9:1', distance=0.2, ranks={0: 1})])
        with patch('retrieval.orchestrator.fetch_chunks', return_value=[]) as fetch:
            result = retrieve_evidence('الرحمه', [], _config(use_sparse=True, bm25_index_dir=self.index_dir),
                                       dense_retriever=dense)
        fetch.assert_any_call([], QURAN_COLLECTION)
        scores = result['chunks'][0]['retrieval_scores']
        self.assertEqual((scores['dense_rank'], scores['sparse_rank']), (1, 1))
        self.assertEqual(result['chunks'][0]['distance'], 0.2)
        self.assertEqual(result['mode'], 'dense+sparse')

    def test_hydration_failure_reports_error_and_keeps_dense(self):
        self._build_quran_index()
        dense = MagicMock(return_value=[_chunk('a', 'Q 1:1', ranks={0: 1})])
        with patch('retrieval.orchestrator.fetch_chunks', side_effect=RuntimeError('chroma down')):
            result = retrieve_evidence('الرحمه', [], _config(use_sparse=True, bm25_index_dir=self.index_dir),
                                       dense_retriever=dense)
        self.assertEqual(result['status']['sparse'], 'error')
        self.assertEqual([c['id'] for c in result['chunks']], ['a'])


class RetrievalConfigTests(SimpleTestCase):
    ENV_KEYS = [
        'RETRIEVAL_USE_DENSE', 'RETRIEVAL_USE_SPARSE', 'RETRIEVAL_USE_RERANK', 'RETRIEVAL_USE_EXPANSION',
        'RETRIEVAL_DIVERSIFY', 'RETRIEVAL_CANDIDATE_K', 'RETRIEVAL_TOP_K', 'RETRIEVAL_DENSE_K',
        'RETRIEVAL_SPARSE_K', 'RETRIEVAL_MAX_PER_GROUP', 'BM25_INDEX_DIR', 'RERANK_PROVIDER', 'RERANK_URL',
        'RERANK_MODEL', 'RERANK_API_KEY', 'RERANK_API_STYLE', 'RERANK_TIMEOUT', 'RERANK_BATCH_SIZE',
    ]

    def _env(self, **values):
        env = {k: v for k, v in os.environ.items() if k not in self.ENV_KEYS}
        return patch.dict(os.environ, {**env, **values}, clear=True)

    def test_defaults_keep_existing_behaviour(self):
        with self._env():
            config = RetrievalConfig.from_env()
        self.assertEqual(config, RetrievalConfig())
        self.assertTrue(config.use_dense and config.use_expansion)
        self.assertFalse(config.use_rerank)
        self.assertEqual(config.rerank_provider, 'none')

    def test_env_overrides(self):
        with self._env(RETRIEVAL_USE_SPARSE='false', RETRIEVAL_USE_RERANK='1', RETRIEVAL_TOP_K='7',
                       RERANK_PROVIDER='HTTP', RERANK_URL='http://r/rerank', RERANK_TIMEOUT='2.5',
                       BM25_INDEX_DIR='/tmp/idx'):
            config = RetrievalConfig.from_env()
        self.assertFalse(config.use_sparse)
        self.assertTrue(config.use_rerank)
        self.assertEqual(config.top_k, 7)
        self.assertEqual(config.rerank_provider, 'http')
        self.assertEqual(config.rerank_url, 'http://r/rerank')
        self.assertEqual(config.rerank_timeout, 2.5)
        self.assertEqual(config.bm25_index_dir, '/tmp/idx')


class DenseVariantRankTests(SimpleTestCase):
    @patch('retrieval.dense_rag.embed_texts', return_value=[[0.0], [1.0]])
    @patch('retrieval.dense_rag.query_dense')
    def test_variant_ranks_per_variant(self, mock_qd, mock_embed):
        def make(doc_id, distance):
            return {'id': doc_id, 'text': '', 'metadata': {}, 'distance': distance}
        mock_qd.side_effect = [
            [make('a', 0.3)], [make('b', 0.1)],   # variant 0: quran, hadith
            [make('a', 0.2)], [make('c', 0.0)],   # variant 1: quran, hadith
        ]
        result = retrieve_dense_all_corpora(['v0', 'v1'], top_n=10)
        ranks = {r['id']: r['variant_ranks'] for r in result}
        self.assertEqual(ranks['a'], {0: 2, 1: 2})
        self.assertEqual(ranks['b'], {0: 1})
        # Distance 0.0 is the best match, not a missing distance.
        self.assertEqual(ranks['c'], {1: 1})


class FetchChunksTests(SimpleTestCase):
    @patch('retrieval.dense_rag.get_chroma_client')
    def test_fetches_by_id_with_normalized_metadata(self, mock_client):
        collection = mock_client.return_value.get_collection.return_value
        collection.get.return_value = {
            'ids': ['h1'],
            'documents': ['synthetic document'],
            'metadatas': [{'source': 'SynthA', 'hadith_no': '3', 'text_ar': 'نص', 'text_en': 'text'}],
        }
        chunks = fetch_chunks(['h1'], HADITH_COLLECTION)
        self.assertEqual(chunks[0]['metadata']['source_tag'], 'C SynthA/3')
        self.assertIsNone(chunks[0]['distance'])
        self.assertEqual(collection.get.call_args.kwargs['ids'], ['h1'])

    @patch('retrieval.dense_rag.get_chroma_client')
    def test_no_ids_no_request(self, mock_client):
        self.assertEqual(fetch_chunks([], QURAN_COLLECTION), [])
        mock_client.assert_not_called()
