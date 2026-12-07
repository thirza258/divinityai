"""Query expansion with provenance (qa.query_rewriter) and its wiring into
the pipeline's retrieval block.

Kept under retrieval/ so qa/tests.py stays untouched.  Passages and source
tags are synthetic.
"""

import json
import os
import tempfile
from unittest.mock import patch

from django.test import SimpleTestCase

from qa.pipeline import PipelineService
from qa.query_rewriter import expand_query, extract_keywords, rewrite_queries, transliterate_terms
from retrieval import citation_verifier

HYDE_TEXT = 'SYNTHETIC HYDE PASSAGE that must never become evidence'


class KeywordAndTransliterationTests(SimpleTestCase):
    def test_english_keywords(self):
        self.assertEqual(extract_keywords('What does the Quran say about patience?'), 'quran patience')

    def test_indonesian_keywords(self):
        self.assertEqual(extract_keywords('Apa yang dimaksud dengan sabar?'), 'dimaksud sabar')

    def test_arabic_keywords(self):
        self.assertEqual(extract_keywords('ما هو الصبر في القرآن؟'), 'الصبر القران')

    def test_reference_digits_survive(self):
        self.assertEqual(extract_keywords('What is 2:255?'), '2 255')

    def test_transliteration_finds_known_terms(self):
        self.assertEqual(transliterate_terms('How do I perform Salat and pay ZAKAT?'), 'صلاة زكاة')

    def test_transliteration_deduplicates(self):
        self.assertEqual(transliterate_terms('sholat shalat salat'), 'صلاة')

    def test_no_known_terms(self):
        self.assertEqual(transliterate_terms('What is patience?'), '')


class ExpandQueryTests(SimpleTestCase):
    @patch('qa.query_rewriter.rewrite_queries', return_value={'hyde': [HYDE_TEXT], 'sub_queries': ['When is sabr required?']})
    def test_variants_carry_kind_and_origin(self, mock_rewrite):
        query = 'What is the ruling on sabr?'
        variants = expand_query(query, 'fiqh')
        mock_rewrite.assert_called_once_with(query, 'fiqh')
        self.assertEqual(
            [(v['kind'], v['text']) for v in variants],
            [
                ('original', query),
                ('hyde', HYDE_TEXT),
                ('sub_query', 'When is sabr required?'),
                ('keywords', 'ruling sabr'),
                ('transliteration', 'صبر'),
            ],
        )
        self.assertTrue(all(v['origin_query'] == query for v in variants))

    @patch('qa.query_rewriter.rewrite_queries', return_value={'hyde': [], 'sub_queries': []})
    def test_duplicates_and_empty_variants_are_dropped(self, mock_rewrite):
        variants = expand_query('patience', 'general')
        self.assertEqual([v['kind'] for v in variants], ['original'])

    @patch('qa.query_rewriter.generate', return_value=HYDE_TEXT)
    def test_deterministic_variants_make_no_llm_calls(self, mock_generate):
        variants = expand_query('Explain zakat', 'general')
        self.assertEqual(mock_generate.call_count, 1)  # HyDE only
        self.assertEqual([v['kind'] for v in variants], ['original', 'hyde', 'keywords', 'transliteration'])

    @patch('qa.query_rewriter.generate', return_value=HYDE_TEXT)
    def test_rewrite_queries_contract_unchanged(self, mock_generate):
        self.assertEqual(rewrite_queries('q', 'general'), {'hyde': [HYDE_TEXT], 'sub_queries': []})


class PipelineRetrievalBlockTests(SimpleTestCase):
    """The pipeline delegates retrieval to the orchestrator and records it."""

    query = 'What does the Quran say about patience?'

    def setUp(self):
        for name, value in [('_canonical_corpus', {}), ('_loaded_markers', set())]:
            self._start(patch.object(citation_verifier, name, value))
        env = {k: v for k, v in os.environ.items() if not k.startswith(('RETRIEVAL_', 'RERANK_'))}
        env['BM25_INDEX_DIR'] = tempfile.mkdtemp(prefix='bm25_empty_')
        self._start(patch.dict(os.environ, env, clear=True))
        self.chunk = {
            'id': 'syn-1', 'text': 'نص تجريبي', 'distance': 0.2,
            'metadata': {'source_tag': 'Q 900:1', 'corpus': 'quran', 'text_ar': 'نص تجريبي', 'text_en': 'Synthetic text.'},
        }
        self.dense = self._start(patch('qa.pipeline.retrieve_dense_all_corpora', return_value=[self.chunk]))
        self.generation = self._start(patch('qa.pipeline.generate', return_value='Synthetic answer. [Q 900:1]'))
        self._start(patch('qa.hallucination_detector.generate',
                          return_value=json.dumps({'hallucinated': False, 'flagged_spans': []})))
        self.intent = self._start(patch('qa.intent_router.classify_intent',
                                        return_value={'type': 'general', 'confidence': 0.9}))
        self.rewrite = self._start(patch('qa.query_rewriter.generate', return_value=HYDE_TEXT))
        self._start(patch('qa.pipeline._load_canonical', return_value=None))

    def _start(self, patcher):
        started = patcher.start()
        self.addCleanup(patcher.stop)
        return started

    def test_phase2_records_retrieval_meta(self):
        result = PipelineService(phase=2).run(self.query)
        meta = result['pipeline_meta']['retrieval']
        self.assertEqual(meta['mode'], 'dense')
        self.assertEqual(meta['status'], {'dense': 'ok', 'sparse': 'unavailable'})
        self.assertEqual(meta['rerank_status'], 'disabled')
        self.assertEqual([v['kind'] for v in meta['variants']], ['original', 'hyde', 'keywords'])
        self.assertEqual(meta['variants'][0]['text'], self.query)
        self.assertEqual(meta['counts']['returned'], 1)
        self.assertIn('expansion', meta['timings'])
        json.dumps(result['pipeline_meta'])
        self.assertEqual([s['source_tag'] for s in result['sources']], ['Q 900:1'])

    def test_hyde_steers_retrieval_but_never_becomes_evidence(self):
        result = PipelineService(phase=2).run(self.query)
        variants = self.dense.call_args.kwargs['query_variants']
        self.assertEqual(variants[0], self.query)
        self.assertIn(HYDE_TEXT, variants)
        self.assertNotIn(HYDE_TEXT, json.dumps(result['sources'], ensure_ascii=False))
        self.assertNotIn(HYDE_TEXT, self.generation.call_args.kwargs['system'])

    def test_phase1_retrieves_with_original_query_only(self):
        result = PipelineService(phase=1).run(self.query)
        self.assertEqual(self.dense.call_args.kwargs['query_variants'], [self.query])
        self.assertEqual([v['kind'] for v in result['pipeline_meta']['retrieval']['variants']], ['original'])
        self.rewrite.assert_not_called()

    def test_expansion_can_be_disabled(self):
        with patch.dict(os.environ, {'RETRIEVAL_USE_EXPANSION': 'false'}):
            result = PipelineService(phase=2).run(self.query)
        self.assertEqual(self.dense.call_args.kwargs['query_variants'], [self.query])
        self.rewrite.assert_not_called()
        self.assertEqual(result['pipeline_meta']['llm_calls'], 3)  # intent, generation, claim check

    def test_verse_lookups_skip_expansion(self):
        self.intent.return_value = {'type': 'quran_verse', 'confidence': 0.9}
        PipelineService(phase=2).run(self.query)
        self.assertEqual(self.dense.call_args.kwargs['query_variants'], [self.query])
        self.rewrite.assert_not_called()

    def test_dense_outage_is_not_reported_as_missing_evidence(self):
        self.dense.side_effect = RuntimeError('ollama down')
        with self.assertRaises(RuntimeError):
            PipelineService(phase=2).run(self.query)
