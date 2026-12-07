"""Tests for the evaluation package (metrics, dataset, runner, report).

``evaluation`` is not an installed app, so its tests live here.  Retrievers
and the pipeline are mocked; source tags in runner fixtures are synthetic.
"""

import json
import re
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from evaluation import metrics
from evaluation.__main__ import DEFAULT_DATASET
from evaluation.runner import (
    build_report,
    load_dataset,
    render_markdown,
    run_e2e_eval,
    run_retrieval_eval,
    write_report,
)
from retrieval.config import RetrievalConfig


def _item(item_id, tags, language='en', category='general', should_abstain=False, relevant_passages=None):
    return {
        'id': item_id, 'query': f'query {item_id}', 'language': language, 'category': category,
        'expected_source_tags': tags, 'relevant_passages': relevant_passages or [],
        'expected_answer_characteristics': [], 'should_abstain': should_abstain, 'notes': '',
        'review_status': 'unreviewed_seed',
    }


def _chunks(*tags):
    return [{'id': tag, 'text': '', 'metadata': {'source_tag': tag}, 'distance': 0.1} for tag in tags]


class RankingMetricTests(SimpleTestCase):
    def test_recall_at_k(self):
        self.assertAlmostEqual(metrics.recall_at_k(['a', 'b', 'c'], {'a', 'c', 'd'}, 2), 1 / 3)
        self.assertAlmostEqual(metrics.recall_at_k(['a', 'b', 'c'], {'a', 'c', 'd'}, 3), 2 / 3)
        self.assertIsNone(metrics.recall_at_k(['a'], set(), 5))

    def test_hit_at_k(self):
        self.assertEqual(metrics.hit_at_k(['x', 'a'], {'a'}, 1), 0.0)
        self.assertEqual(metrics.hit_at_k(['x', 'a'], {'a'}, 2), 1.0)

    def test_reciprocal_rank(self):
        self.assertAlmostEqual(metrics.reciprocal_rank(['x', 'y', 'a'], {'a'}), 1 / 3)
        self.assertEqual(metrics.reciprocal_rank(['x'], {'a'}), 0.0)
        self.assertIsNone(metrics.reciprocal_rank(['x'], set()))

    def test_ndcg_hand_computed(self):
        # DCG = 1/log2(2) + 2/log2(3); IDCG = 2/log2(2) + 1/log2(3)
        self.assertAlmostEqual(metrics.ndcg_at_k(['b', 'a'], {'a': 2, 'b': 1}, 2), 0.859719, places=6)
        self.assertEqual(metrics.ndcg_at_k(['a', 'b'], {'a': 2, 'b': 1}, 2), 1.0)

    def test_ndcg_counts_repeated_tag_once(self):
        self.assertEqual(metrics.ndcg_at_k(['a', 'a'], {'a': 1}, 2), 1.0)

    def test_ndcg_without_gains(self):
        self.assertIsNone(metrics.ndcg_at_k(['a'], {}, 10))

    def test_mean_skips_none(self):
        self.assertEqual(metrics.mean([1.0, None, 0.0]), 0.5)
        self.assertIsNone(metrics.mean([None]))


class AnswerMetricTests(SimpleTestCase):
    VERIFICATIONS = [
        {'checked': True, 'claims': [
            {'text': 'c1', 'status': 'supported', 'citations': ['Q 900:1'], 'supporting_sources': ['Q 900:1']},
            {'text': 'c2', 'status': 'unsupported', 'citations': ['Q 900:2'], 'supporting_sources': []},
            {'text': 'c3', 'status': 'supported', 'citations': [], 'supporting_sources': []},
            {'text': 'c4', 'status': 'contradicted', 'citations': [], 'supporting_sources': []},
        ]},
        None,
        {'checked': False, 'claims': [{'text': 'ignored', 'status': 'unsupported', 'citations': ['x']}]},
    ]

    def test_citation_precision(self):
        self.assertEqual(metrics.citation_precision(['Q 900:1', 'Q 900:9'], {'Q 900:1'}), 0.5)
        self.assertIsNone(metrics.citation_precision([], {'Q 900:1'}))

    def test_citation_support_rate(self):
        # Cited claims: c1 (supported), c2 (unsupported); unchecked answers ignored.
        self.assertEqual(metrics.citation_support_rate(self.VERIFICATIONS), 0.5)
        self.assertIsNone(metrics.citation_support_rate([None]))

    def test_unsupported_claim_rate(self):
        # c2 unsupported + c4 contradicted out of 4 checked claims.
        self.assertEqual(metrics.unsupported_claim_rate(self.VERIFICATIONS), 0.5)
        self.assertIsNone(metrics.unsupported_claim_rate([{'checked': True, 'claims': []}]))

    def test_abstention_accuracy(self):
        self.assertAlmostEqual(metrics.abstention_accuracy([(True, True), (False, True), (False, False)]), 2 / 3)
        self.assertIsNone(metrics.abstention_accuracy([]))

    def test_p95_nearest_rank(self):
        self.assertEqual(metrics.percentile(list(range(1, 21)), 95), 19)
        self.assertEqual(metrics.percentile([0.5], 95), 0.5)
        self.assertIsNone(metrics.percentile([], 95))

    def test_cost_per_query(self):
        self.assertAlmostEqual(metrics.cost_per_query([2, 4], 0.01), 0.03)
        self.assertIsNone(metrics.cost_per_query([2, 4], None))


class DatasetTests(SimpleTestCase):
    def test_seed_dataset_loads_and_is_marked_unreviewed(self):
        data = load_dataset(DEFAULT_DATASET)
        self.assertTrue(data['dataset_version'])
        self.assertEqual(data['review_status'], 'unreviewed_seed')
        self.assertTrue(data['items'])
        for item in data['items']:
            with self.subTest(item['id']):
                self.assertEqual(item['review_status'], 'unreviewed_seed')

    def test_seed_dataset_holds_references_only(self):
        for item in load_dataset(DEFAULT_DATASET)['items']:
            with self.subTest(item['id']):
                for tag in item['expected_source_tags']:
                    self.assertRegex(tag, r'^Q \d+:\d+$')
                for passage in item['relevant_passages']:
                    self.assertEqual(set(passage), {'source_tag', 'grade'})
                if item['should_abstain']:
                    self.assertEqual(item['expected_source_tags'], [])

    def test_missing_item_keys_are_rejected(self):
        path = Path(tempfile.mkdtemp()) / 'bad.json'
        path.write_text(json.dumps({'dataset_version': '1', 'items': [{'id': 'x', 'query': 'q'}]}))
        with self.assertRaisesRegex(ValueError, 'item x is missing'):
            load_dataset(path)

    def test_dataset_version_is_required(self):
        path = Path(tempfile.mkdtemp()) / 'bad.json'
        path.write_text(json.dumps({'items': []}))
        with self.assertRaisesRegex(ValueError, 'dataset_version'):
            load_dataset(path)


class RetrievalRunnerTests(SimpleTestCase):
    ITEMS = [
        _item('i1', ['Q 900:1', 'Q 900:2']),
        _item('i2', ['Q 901:1'], language='ar'),
        _item('i3', [], category='off_domain', should_abstain=True),
    ]
    RETRIEVED = {
        'query i1': _chunks('Q 900:9', 'Q 900:1'),
        'query i2': _chunks('Q 901:1'),
        'query i3': _chunks('Q 999:1'),
    }

    def _fake_retrieve(self, query, variants, config, intent='general'):
        return {'chunks': self.RETRIEVED[query], 'mode': 'dense+sparse', 'rerank_status': 'disabled'}

    def test_metrics_per_mode(self):
        with patch('evaluation.runner.retrieve_evidence', side_effect=self._fake_retrieve):
            results = run_retrieval_eval(self.ITEMS, ['hybrid'], RetrievalConfig())
        m = results['hybrid']['metrics']
        self.assertEqual(m['scored_items'], 2)  # the abstain item is not ranked
        self.assertAlmostEqual(m['recall@5'], (0.5 + 1.0) / 2)
        self.assertAlmostEqual(m['mrr'], (0.5 + 1.0) / 2)
        self.assertEqual(m['arabic_hit@10'], 1.0)
        self.assertEqual(m['errors'], 0)
        self.assertEqual((m['ran'], m['rerank']), ('dense+sparse', 'disabled'))
        self.assertEqual(results['hybrid']['records'][0]['retrieved'], ['Q 900:9', 'Q 900:1'])

    def test_modes_set_retrieval_flags(self):
        seen = {}

        def capture(query, variants, config, intent='general'):
            seen.setdefault('configs', []).append(config)
            return {'chunks': [], 'mode': 'none', 'rerank_status': 'disabled'}

        with patch('evaluation.runner.retrieve_evidence', side_effect=capture):
            run_retrieval_eval(self.ITEMS[:1], ['dense_only', 'sparse_only', 'hybrid_rerank'], RetrievalConfig())
        flags = [(c.use_dense, c.use_sparse, c.use_rerank) for c in seen['configs']]
        self.assertEqual(flags, [(True, False, False), (False, True, False), (True, True, True)])

    def test_expansion_mode_expands_non_lookup_queries_only(self):
        items = [_item('g', ['Q 900:1']), _item('v', ['Q 900:1'], category='quran_lookup')]
        variants = [{'text': 'query g', 'kind': 'original', 'origin_query': 'query g'}]
        with patch('evaluation.runner.expand_query', return_value=variants) as expand, \
                patch('evaluation.runner.retrieve_evidence', return_value={
                    'chunks': [], 'mode': 'dense', 'rerank_status': 'disabled'}) as retrieve:
            run_retrieval_eval(items, ['hybrid_rerank_expansion'], RetrievalConfig())
        expand.assert_called_once_with('query g', 'general')
        self.assertEqual(retrieve.call_args_list[0].args[1], variants)
        self.assertEqual(retrieve.call_args_list[1].args[1], [])
        self.assertEqual(retrieve.call_args_list[1].kwargs['intent'], 'quran_verse')

    def test_existing_mode_is_rewriting_plus_dense_only(self):
        with patch('evaluation.runner.rewrite_queries', return_value={'hyde': ['h'], 'sub_queries': []}), \
                patch('evaluation.runner.retrieve_dense_all_corpora', return_value=_chunks('Q 900:1')) as dense:
            results = run_retrieval_eval(self.ITEMS[:1], ['existing'], RetrievalConfig())
        self.assertEqual(dense.call_args.kwargs['query_variants'], ['query i1', 'h'])
        self.assertEqual(results['existing']['records'][0]['retrieved'], ['Q 900:1'])

    def test_errors_are_recorded_not_raised(self):
        with patch('evaluation.runner.retrieve_evidence', side_effect=RuntimeError('chroma down')):
            results = run_retrieval_eval(self.ITEMS[:1], ['hybrid'], RetrievalConfig())
        record = results['hybrid']['records'][0]
        self.assertEqual(record['retrieved'], [])
        self.assertIn('chroma down', record['error'])
        self.assertEqual(results['hybrid']['metrics']['errors'], 1)

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            run_retrieval_eval(self.ITEMS, ['magic'], RetrievalConfig())


class EndToEndRunnerTests(SimpleTestCase):
    ITEMS = [_item('a', ['Q 900:1']), _item('b', [], category='off_domain', should_abstain=True)]

    def _response(self, answer, sources, answer_mode, verification=None):
        response = {
            'answer': answer,
            'sources': [{'source_tag': tag, 'verification_status': status} for tag, status in sources],
            'pipeline_meta': {'answer_mode': answer_mode, 'llm_calls': 4},
        }
        if verification is not None:
            response['verification'] = verification
        return response

    def _run(self, responses, **kwargs):
        service = MagicMock()
        service.return_value.run.side_effect = responses
        with patch('qa.pipeline.PipelineService', service):
            return run_e2e_eval(self.ITEMS, phase=2, **kwargs)

    def test_scores_answers_with_verification(self):
        verification = {'checked': True, 'claims': [
            {'text': 'c', 'status': 'supported', 'citations': ['Q 900:1'], 'supporting_sources': ['Q 900:1']},
        ], 'summary': {'supported': 1}, 'contradictions': []}
        result = self._run([
            self._response('Synthetic. [Q 900:1] [Q 900:7]', [('Q 900:1', 'exact')], 'grounded', verification),
            self._response('Out of scope.', [], 'out_of_scope'),
        ], price_per_call=0.001)
        m = result['metrics']
        self.assertEqual(m['citation_precision'], 0.5)
        self.assertEqual(m['citation_support_rate'], 1.0)
        self.assertEqual(m['unsupported_claim_rate'], 0.0)
        self.assertEqual(m['abstention_accuracy'], 1.0)
        self.assertEqual(m['recall@5'], 1.0)
        self.assertAlmostEqual(m['cost_per_query'], 0.004)
        self.assertTrue(m['verification_available'])

    def test_missing_verification_block_is_handled(self):
        result = self._run([
            self._response('Synthetic. [Q 900:1]', [('Q 900:1', 'unknown')], 'partial'),
            self._response('Here are passages.', [('Q 900:2', 'exact')], 'context_only'),
        ])
        m = result['metrics']
        self.assertIsNone(m['citation_support_rate'])
        self.assertIsNone(m['unsupported_claim_rate'])
        self.assertFalse(m['verification_available'])
        self.assertEqual(m['citation_precision'], 0.0)  # unverified source
        self.assertEqual(m['abstention_accuracy'], 0.5)  # off-domain item answered
        self.assertIsNone(m['cost_per_query'])

    def test_pipeline_errors_are_recorded(self):
        result = self._run([RuntimeError('provider down'), self._response('Out of scope.', [], 'out_of_scope')])
        self.assertEqual(result['metrics']['errors'], 1)
        self.assertEqual(result['metrics']['abstention_accuracy'], 1.0)  # errored item excluded


class ReportTests(SimpleTestCase):
    MODES = {'hybrid': {'metrics': {
        'recall@5': 0.5, 'recall@10': 1.0, 'mrr': None, 'ndcg@10': 0.25, 'arabic_hit@10': None,
        'p95_latency_s': 0.012, 'errors': 0, 'ran': 'dense', 'rerank': 'disabled',
    }, 'records': []}}

    def _dataset(self, *items):
        return {'dataset_version': '9.9', 'review_status': 'unreviewed_seed', 'items': list(items)}

    def test_markdown_and_json_written(self):
        report = build_report(self._dataset(_item('a', ['Q 900:1']), _item('b', [])), self.MODES)
        md = render_markdown(report)
        self.assertIn('| mode | recall@5 | recall@10 | mrr | ndcg@10 | arabic_hit@10 | p95_latency_s | errors | ran | rerank |', md)
        self.assertIn('| hybrid | 0.500 | 1.000 | n/a | 0.250 | n/a | 0.012 | 0 | dense | disabled |', md)
        self.assertIn('unreviewed_seed', md)
        self.assertNotIn('No item is eligible for query expansion', md)

        json_path, md_path = write_report(report, tempfile.mkdtemp())
        self.assertEqual(json.loads(json_path.read_text())['modes']['hybrid']['metrics']['recall@5'], 0.5)
        self.assertTrue(re.search(r'retrieval_eval_9\.9_.*\.md$', md_path.name))

    def test_flags_datasets_that_cannot_exercise_expansion(self):
        report = build_report(self._dataset(
            _item('v', ['Q 900:1'], category='quran_lookup'),
            _item('o', [], category='off_domain', should_abstain=True),
        ), self.MODES)
        self.assertEqual(report['expansion_eligible_items'], 0)
        self.assertIn('No item is eligible for query expansion', render_markdown(report))
