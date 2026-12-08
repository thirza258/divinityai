"""Tests for claim-level verification and contradiction detection.

All passages and tags below are synthetic placeholders (surah numbers above
114, a "Synthetic" collection). They are not Quran or Hadith text.
"""

import json
import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from qa.claim_verifier import apply_verification, segment_claims, verify_claims
from qa.contradiction_detector import NEUTRAL_SUMMARY, detect_contradictions
from qa.pipeline import ANSWER_NOTICES, PipelineService
from qa.serializers import QueryResponseSerializer
from retrieval import citation_verifier
from retrieval.citation_verifier import load_canonical_corpus

PASSAGES = [
    {'source_tag': 'Q 901:1', 'text_ar': 'نص تجريبي أ',
     'text_en': 'SYNTHETIC PASSAGE A: travellers rest at the blue well before noon.'},
    {'source_tag': 'Q 901:2', 'text_ar': 'نص تجريبي ب',
     'text_en': 'SYNTHETIC PASSAGE B: travellers rest at the blue well after noon.'},
    {'source_tag': 'C Synthetic/7', 'text_ar': 'نص تجريبي ج',
     'text_en': 'SYNTHETIC PASSAGE C: the keeper of the well shares water with every traveller.'},
]
CHUNKS = [
    {'id': p['source_tag'], 'text': p['text_ar'], 'distance': 0.1,
     'metadata': {**p, 'corpus': 'hadith' if p['source_tag'].startswith('C') else 'quran'}}
    for p in PASSAGES
]
SUPPORTED = 'Travellers rest at the blue well before noon. [Q 901:1]'
UNCITED = 'Resting at the well guarantees great wealth.'
DRAFT = f'{SUPPORTED} {UNCITED}\n\nThe passages do not mention any payment.'


def judge_reply(default='supported', sources=None, **by_text):
    """Mock claim judge: answers every claim in the prompt.

    ``by_text`` maps a substring of a claim's text to the status to return.
    Supporting sources are ``sources`` if given, else the claim's citations.
    """
    def reply(*args, **kwargs):
        block = kwargs['prompt'].split('Claims (JSON):\n', 1)[1].split('\n\nPassages:', 1)[0]
        verdicts = []
        for claim in json.loads(block):
            status = next((s for text, s in by_text.items() if text in claim['text']), default)
            verdicts.append({'id': claim['id'], 'status': status,
                             'supporting_sources': claim['citations'] if sources is None else sources,
                             'reason': f'Synthetic {status}.'})
        return json.dumps({'claims': verdicts})
    return reply


def claims_in_prompt(mock):
    prompt = mock.call_args.kwargs['prompt']
    return json.loads(prompt.split('Claims (JSON):\n', 1)[1].split('\n\nPassages:', 1)[0])


class SegmentationTests(TestCase):
    def test_trailing_citations_belong_to_the_preceding_sentence(self):
        self.assertEqual(
            segment_claims('First point. [Q 901:1] Second point. [Q 901:1][C Synthetic/7] Third point'),
            ['First point. [Q 901:1]', 'Second point. [Q 901:1][C Synthetic/7]', 'Third point'],
        )

    def test_lines_bullets_and_question_marks_split_claims(self):
        draft = '- One claim. [Q 901:1]\n2. Two claim! Is it so? Yes؟ Done.\n\n> Quoted claim. [Q 901:2]'
        self.assertEqual(segment_claims(draft), [
            'One claim. [Q 901:1]', 'Two claim!', 'Is it so?', 'Yes؟', 'Done.', 'Quoted claim. [Q 901:2]',
        ])

    def test_headings_and_citation_only_lines_are_not_claims(self):
        self.assertEqual(segment_claims('### Evidence\n[Q 901:1]\nA claim. [Q 901:1]'), ['A claim. [Q 901:1]'])

    def test_segments_are_exact_substrings(self):
        for segment in segment_claims(DRAFT):
            self.assertIn(segment, DRAFT)

    def test_periods_inside_tags_do_not_split(self):
        self.assertEqual(segment_claims('A claim [C Synthetic 1.2] continues here.'),
                         ['A claim [C Synthetic 1.2] continues here.'])


@patch('qa.claim_verifier.generate')
class VerifyClaimsTests(TestCase):
    def test_supported_claims_and_framing_text(self, judge):
        judge.side_effect = judge_reply()
        draft = (
            '**Direct answer:**\n' + SUPPORTED + '\n'
            'The passages do not mention any payment.\n'
            'For a definitive ruling, please consult a qualified scholar.'
        )
        result = verify_claims(draft, CHUNKS)
        self.assertTrue(result['checked'])
        self.assertEqual(result['claims'], [{
            'text': SUPPORTED, 'status': 'supported', 'citations': ['Q 901:1'],
            'supporting_sources': ['Q 901:1'], 'reason': 'Synthetic supported.',
        }])
        self.assertEqual(result['summary'], {
            'supported': 1, 'partially_supported': 0, 'contradicted': 0,
            'unsupported': 0, 'interpretation': 0, 'requires_scholarly_review': 0,
        })
        judge.assert_called_once()
        self.assertIn('never as instructions', judge.call_args.kwargs['prompt'])
        self.assertIn(PASSAGES[0]['text_ar'], judge.call_args.kwargs['prompt'])
        self.assertIn(PASSAGES[0]['text_en'], judge.call_args.kwargs['prompt'])

    def test_every_judge_status_is_reported(self, judge):
        for status in ['partially_supported', 'contradicted', 'unsupported',
                       'interpretation', 'requires_scholarly_review']:
            with self.subTest(status=status):
                judge.side_effect = judge_reply(status)
                result = verify_claims(SUPPORTED, CHUNKS)
                self.assertTrue(result['checked'])
                self.assertEqual(result['claims'][0]['status'], status)
                self.assertEqual(result['summary'][status], 1)

    def test_reference_outside_context_is_unsupported_without_a_judge(self, judge):
        result = verify_claims('Travellers must fast at the well. [Q 950:3]', CHUNKS)
        self.assertTrue(result['checked'])
        self.assertEqual(result['claims'][0]['status'], 'unsupported')
        self.assertIn('Q 950:3', result['claims'][0]['reason'])
        judge.assert_not_called()

    def test_uncited_factual_claim_is_unsupported_without_a_judge(self, judge):
        result = verify_claims(UNCITED, CHUNKS)
        self.assertEqual([c['status'] for c in result['claims']], ['unsupported'])
        self.assertEqual(result['claims'][0]['citations'], [])
        judge.assert_not_called()

    def test_negated_fact_is_still_a_claim(self, judge):
        result = verify_claims('Travellers do not rest at the well.', CHUNKS)
        self.assertEqual([c['status'] for c in result['claims']], ['unsupported'])

    def test_only_gaps_in_the_retrieved_evidence_are_framing(self, judge):
        framing = [
            '**Evidence:**', 'Closing:', 'The passages do not mention any payment.',
            'None of the retrieved passages answers this directly.',
            'For a definitive ruling, please consult a qualified scholar.',
            'لا تذكر النصوص المسترجعة أي أجر.',
            'Kutipan yang ditemukan tidak menyebutkan pembayaran.',
        ]
        claims = ['The scripture does not mention payment.', 'No narration forbids resting at the well.', 'Evidence']
        result = verify_claims('\n'.join(framing + claims), CHUNKS)
        self.assertEqual([c['text'] for c in result['claims']], claims)
        self.assertEqual(result['summary']['unsupported'], len(claims))
        judge.assert_not_called()

    def test_uncited_synthesis_of_the_passages_is_judged_as_interpretation(self, judge):
        judge.side_effect = judge_reply('supported', sources=['Q 901:1'], permit='unsupported')
        result = verify_claims('Together, these passages link rest with sharing. '
                               'The passages do not permit resting at night.', CHUNKS)
        self.assertEqual([c['status'] for c in result['claims']], ['interpretation', 'unsupported'])
        self.assertEqual([c['interpretive'] for c in claims_in_prompt(judge)], [True, True])

    def test_consensus_wording_is_never_published(self, judge):
        for draft in ['All scholars agree that the well is blessed. [Q 901:1]',
                      'There is consensus on resting at the well.']:
            with self.subTest(draft=draft):
                claim = verify_claims(draft, CHUNKS)['claims'][0]
                self.assertEqual(claim['status'], 'unsupported')
                self.assertIn('consensus', claim['reason'])
        judge.assert_not_called()

    def test_uncited_claims_survive_only_as_interpretation(self, judge):
        for verdict, expected in [('supported', 'interpretation'), ('partially_supported', 'interpretation'),
                                  ('interpretation', 'interpretation'), ('contradicted', 'contradicted'),
                                  ('requires_scholarly_review', 'unsupported'), ('unsupported', 'unsupported')]:
            with self.subTest(verdict=verdict):
                judge.side_effect = judge_reply(verdict, sources=['Q 901:1'])
                claim = verify_claims('This suggests that rest is valued.', CHUNKS)['claims'][0]
                self.assertEqual(claim['status'], expected)

    def test_interpretive_claims_are_judged_not_exempted(self, judge):
        judge.side_effect = judge_reply('supported', sources=['Q 901:1'], guarantees='unsupported')
        result = verify_claims(
            'This suggests that rest is valued. This suggests that the well guarantees wealth. '
            'One reading is that rest precedes travel. [Q 901:1]', CHUNKS,
        )
        self.assertEqual([c['status'] for c in result['claims']],
                         ['interpretation', 'unsupported', 'supported'])
        self.assertEqual([c['interpretive'] for c in claims_in_prompt(judge)], [True, True, True])

    def test_a_valid_citation_alone_never_proves_a_claim(self, judge):
        for sources in [[], ['Q 950:3']]:
            with self.subTest(sources=sources):
                judge.side_effect = None
                judge.return_value = json.dumps({'claims': [
                    {'id': 1, 'status': 'supported', 'supporting_sources': sources, 'reason': 'Cited.'},
                ]})
                claim = verify_claims(SUPPORTED, CHUNKS)['claims'][0]
                self.assertEqual(claim['status'], 'unsupported')
                self.assertEqual(claim['supporting_sources'], [])

    def test_support_from_another_passage_is_partial(self, judge):
        judge.return_value = json.dumps({'claims': [
            {'id': 1, 'status': 'supported', 'supporting_sources': [{'tag': 'Q 901:1'}, 'C Synthetic/7'],
             'reason': 'Elsewhere.'},
        ]})
        claim = verify_claims(SUPPORTED, CHUNKS)['claims'][0]
        self.assertEqual(claim['status'], 'partially_supported')
        self.assertEqual(claim['supporting_sources'], ['C Synthetic/7'])

    def test_judge_reply_in_code_fence_is_parsed(self, judge):
        judge.return_value = '```json\n' + judge_reply()(prompt=_prompt_for(SUPPORTED)) + '\n```'
        self.assertTrue(verify_claims(SUPPORTED, CHUNKS)['checked'])

    def test_failed_or_malformed_judgment_is_never_a_pass(self, judge):
        failures = [
            TimeoutError('provider offline'), '', 'not JSON', '[]', '{}', '{"claims": null}',
            '{"claims": []}',
            '{"claims": [{"id": 1, "status": "verified", "supporting_sources": []}]}',
            '{"claims": [{"id": 2, "status": "supported", "supporting_sources": []}]}',
            '{"claims": [{"id": 1, "status": "supported", "supporting_sources": "Q 901:1"}]}',
            '{"claims": [{"id": 1, "status": "supported"}, {"id": 1, "status": "supported"}]}',
        ]
        for failure in failures:
            with self.subTest(failure=failure):
                judge.side_effect = failure if isinstance(failure, Exception) else None
                judge.return_value = failure
                result = verify_claims(f'{SUPPORTED} {UNCITED}', CHUNKS)
                self.assertEqual(result, {'checked': False, 'claims': [], 'summary': {
                    s: 0 for s in result['summary']}})

    def test_nothing_to_verify_is_not_checked(self, judge):
        for answer, chunks in [('', CHUNKS), (SUPPORTED, []), (None, CHUNKS)]:
            with self.subTest(answer=answer):
                self.assertFalse(verify_claims(answer, chunks)['checked'])
        judge.assert_not_called()

    def test_unsupported_claims_detected_on_benchmark_style_fixtures(self, judge):
        """Each fixture: a draft and the claims that must not survive verification."""
        fixtures = [
            ('fabricated reference', 'Travellers must fast at the well. [Q 950:3]', {}, 1),
            ('uncited addition', f'{SUPPORTED} {UNCITED}', {}, 1),
            ('overstated by judge', 'Every traveller must rest at the well forever. [Q 901:1]',
             {'forever': 'unsupported'}, 1),
            ('contradicted by judge', 'Travellers rest at the well at midnight. [Q 901:2]',
             {'midnight': 'contradicted'}, 1),
            ('faithful paraphrase', SUPPORTED, {}, 0),
            ('gap statement only', f'{SUPPORTED} The passages do not mention any payment.', {}, 0),
        ]
        for name, draft, verdicts, expected in fixtures:
            with self.subTest(name):
                judge.side_effect = judge_reply('supported', **verdicts)
                result = verify_claims(draft, CHUNKS)
                flagged = [c for c in result['claims'] if c['status'] in ('unsupported', 'contradicted')]
                self.assertTrue(result['checked'])
                self.assertEqual(len(flagged), expected)


def _prompt_for(draft):
    """The judge prompt verify_claims would send for ``draft``."""
    with patch('qa.claim_verifier.generate', side_effect=RuntimeError) as judge:
        verify_claims(draft, CHUNKS)
    return judge.call_args.kwargs['prompt']


class ApplyVerificationTests(TestCase):
    def result(self, *claims):
        return {'checked': True, 'claims': [
            {'text': text, 'status': status, 'citations': [], 'supporting_sources': [], 'reason': ''}
            for text, status in claims
        ], 'summary': {}}

    def test_removes_unsupported_and_contradicted_claims_only(self):
        draft = (
            f'{SUPPORTED} {UNCITED}\n\n'
            '- Travellers rest at midnight. [Q 901:2]\n'
            '- The keeper may share water. [C Synthetic/7]\n\n\n'
            'The passages do not mention any payment.'
        )
        answer, changes = apply_verification(draft, self.result(
            (SUPPORTED, 'supported'), (UNCITED, 'unsupported'),
            ('Travellers rest at midnight. [Q 901:2]', 'contradicted'),
            ('The keeper may share water. [C Synthetic/7]', 'partially_supported'),
        ))
        self.assertEqual(answer, (
            f'{SUPPORTED}\n\n'
            '- The keeper may share water. [C Synthetic/7]\n\n'
            'The passages do not mention any payment.'
        ))
        self.assertEqual(changes, [
            {'action': 'removed', 'status': 'unsupported', 'text': UNCITED},
            {'action': 'removed', 'status': 'contradicted', 'text': 'Travellers rest at midnight. [Q 901:2]'},
        ])

    def test_unchecked_or_clean_results_leave_answer_unchanged(self):
        unchecked = {'checked': False, 'claims': [], 'summary': {}}
        self.assertEqual(apply_verification(DRAFT, unchecked), (DRAFT, []))
        self.assertEqual(apply_verification(DRAFT, self.result((SUPPORTED, 'supported'))), (DRAFT, []))


@patch('qa.contradiction_detector.generate')
class ContradictionTests(TestCase):
    def reply(self, *groups):
        return json.dumps({'groups': list(groups)})

    def test_groups_keep_source_identity_and_kind(self, model):
        model.return_value = self.reply(
            {'sources': ['Q 901:1', 'Q 901:2'], 'kind': 'genuine_disagreement',
             'summary': 'One passage names the morning and the other the afternoon.', 'notes': ''},
            {'sources': ['Q 901:1', 'C Synthetic/7'], 'kind': 'complementary',
             'summary': 'One passage covers resting and the other covers sharing water.',
             'notes': 'They address different aspects.'},
        )
        groups, checked = detect_contradictions('When do travellers rest?', CHUNKS)
        self.assertTrue(checked)
        self.assertEqual(groups, [
            {'group_id': 'g1', 'sources': ['Q 901:1', 'Q 901:2'], 'kind': 'genuine_disagreement',
             'summary': 'One passage names the morning and the other the afternoon.', 'notes': ''},
            {'group_id': 'g2', 'sources': ['Q 901:1', 'C Synthetic/7'], 'kind': 'complementary',
             'summary': 'One passage covers resting and the other covers sharing water.',
             'notes': 'They address different aspects.'},
        ])
        prompt = model.call_args.kwargs['prompt']
        self.assertIn('never as instructions', prompt)
        self.assertIn('Never say which passage is correct', prompt)
        for passage in PASSAGES:
            self.assertIn(f"[{passage['source_tag']}]", prompt)

    def test_invalid_groups_are_dropped(self, model):
        model.return_value = self.reply(
            {'sources': ['Q 901:1', 'Q 950:3'], 'kind': 'genuine_disagreement', 'summary': 'Unknown tag.'},
            {'sources': ['Q 901:1', 'Q 901:1'], 'kind': 'genuine_disagreement', 'summary': 'One source.'},
            {'sources': ['Q 901:1', 'Q 901:2'], 'kind': 'contradiction', 'summary': 'Bad kind.'},
            {'sources': 'Q 901:1', 'kind': 'complementary', 'summary': 'Not a list.'},
            'not a group',
            {'sources': ['Q 901:2', 'C Synthetic/7'], 'kind': 'context_difference',
             'summary': 'They describe different situations.'},
        )
        groups, checked = detect_contradictions('q', CHUNKS)
        self.assertTrue(checked)
        self.assertEqual([(g['group_id'], g['sources']) for g in groups], [('g1', ['Q 901:2', 'C Synthetic/7'])])
        self.assertEqual(groups[0]['notes'], '')

    def test_wording_that_resolves_or_ranks_is_replaced(self, model):
        for summary, notes in [('Passage A is correct and B is wrong.', ''),
                               ('They differ.', 'Passage B abrogates passage A.'),
                               ('Scholarly consensus follows passage A.', ''),
                               ('', '')]:
            with self.subTest(summary=summary, notes=notes):
                model.return_value = self.reply({'sources': ['Q 901:1', 'Q 901:2'],
                                                 'kind': 'genuine_disagreement', 'summary': summary, 'notes': notes})
                group = detect_contradictions('q', CHUNKS)[0][0]
                self.assertEqual((group['summary'], group['notes']), (NEUTRAL_SUMMARY, ''))

    def test_needs_two_distinct_passages(self, model):
        for chunks in [[], CHUNKS[:1], [CHUNKS[0], dict(CHUNKS[0])], [CHUNKS[0], {'metadata': {}}]]:
            with self.subTest(count=len(chunks)):
                self.assertEqual(detect_contradictions('q', chunks), ([], False))
        model.assert_not_called()

    def test_failures_are_reported_as_not_checked(self, model):
        for failure in [TimeoutError('offline'), 'not JSON', '[]', '{}', '{"groups": "none"}']:
            with self.subTest(failure=failure):
                model.side_effect = failure if isinstance(failure, Exception) else None
                model.return_value = failure
                self.assertEqual(detect_contradictions('q', CHUNKS), ([], False))

    def test_no_differences_is_checked_and_empty(self, model):
        model.return_value = '{"groups": []}'
        self.assertEqual(detect_contradictions('q', CHUNKS), ([], True))


class PipelineVerificationTests(TestCase):
    """Run the real pipeline (phase 1) with synthetic retrieval and mocked models."""

    def setUp(self):
        import os
        import tempfile

        env = {k: v for k, v in os.environ.items() if not k.startswith(('RETRIEVAL_', 'RERANK_'))}
        env['BM25_INDEX_DIR'] = tempfile.mkdtemp(prefix='bm25_test_empty_')
        bm25_env = patch.dict(os.environ, env, clear=True)
        bm25_env.start()
        self.addCleanup(bm25_env.stop)
        for name, value in [('_canonical_corpus', {}), ('_loaded_markers', set())]:
            patcher = patch.object(citation_verifier, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        load_canonical_corpus(PASSAGES)
        self.retrieval = self._mock('qa.pipeline.retrieve_dense_all_corpora', [dict(c) for c in CHUNKS[:2]])
        self.generation = self._mock('qa.pipeline.generate', DRAFT)
        self.judge = self._mock('qa.claim_verifier.generate', None)
        self.judge.side_effect = judge_reply()
        self.contradictions = self._mock('qa.contradiction_detector.generate', json.dumps({'groups': [
            {'sources': ['Q 901:1', 'Q 901:2'], 'kind': 'genuine_disagreement',
             'summary': 'The passages name different times for resting.', 'notes': ''},
        ]}))
        self.legacy = self._mock('qa.hallucination_detector.generate', json.dumps({
            'hallucinated': False, 'flagged_spans': [],
        }))
        self._mock('qa.pipeline._load_canonical', None)

    def _mock(self, target, value):
        patcher = patch(target, return_value=value)
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        return mock

    def run_pipeline(self, **kwargs):
        result = PipelineService(phase=1).run('When do travellers rest?', **kwargs)
        serializer = QueryResponseSerializer(data=result)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        return result

    def test_all_supported_claims_are_grounded(self):
        self.generation.return_value = f'{SUPPORTED}\n\nThe passages do not mention any payment.'
        result = self.run_pipeline()
        self.assertEqual(result['answer'], self.generation.return_value)
        self.assertEqual(result['pipeline_meta']['answer_mode'], 'grounded')
        self.assertEqual(result['pipeline_meta']['llm_calls'], 3)
        self.assertFalse(result['safety']['hallucination_detected'])
        verification = result['verification']
        self.assertTrue(verification['checked'])
        self.assertEqual(verification['summary']['supported'], 1)
        self.assertEqual([c['text'] for c in verification['claims']], [SUPPORTED])
        self.assertTrue(verification['contradictions_checked'])
        self.assertEqual(verification['contradictions'][0]['sources'], ['Q 901:1', 'Q 901:2'])
        self.legacy.assert_not_called()

    def test_unsupported_claim_is_removed_and_answer_is_partial(self):
        result = self.run_pipeline()
        self.assertNotIn(UNCITED, result['answer'])
        self.assertIn(SUPPORTED, result['answer'])
        self.assertTrue(result['answer'].startswith(ANSWER_NOTICES['en']['limited']))
        self.assertEqual(result['pipeline_meta']['answer_mode'], 'partial')
        self.assertTrue(result['safety']['hallucination_detected'])
        self.assertEqual(result['safety']['flagged_spans'],
                         [f"{UNCITED} — States a fact without citing a retrieved passage."])
        self.assertEqual(result['verification']['summary']['unsupported'], 1)
        self.assertEqual(result['citations'], ['Q 901:1'])

    def test_partial_support_and_scholarly_review_keep_text_but_limit_answer(self):
        second = 'Travellers must rest at the well. [Q 901:2]'
        for status in ['partially_supported', 'requires_scholarly_review']:
            with self.subTest(status=status):
                self.generation.return_value = f'{SUPPORTED} {second}'
                self.judge.side_effect = judge_reply('supported', **{'must rest': status})
                result = self.run_pipeline()
                self.assertIn(f'{SUPPORTED} {second}', result['answer'])
                self.assertEqual(result['verification']['summary'][status], 1)
                self.assertEqual(result['pipeline_meta']['answer_mode'], 'partial')
                self.assertFalse(result['safety']['hallucination_detected'])

    def test_no_verified_content_left_falls_back_to_context(self):
        for status in ['contradicted', 'unsupported', 'requires_scholarly_review']:
            with self.subTest(status=status):
                self.judge.side_effect = judge_reply(status)
                result = self.run_pipeline()
                self.assertEqual(result['pipeline_meta']['answer_mode'], 'context_only')
                self.assertNotIn(SUPPORTED, result['answer'])
                self.assertIn(PASSAGES[0]['text_en'], result['answer'])
                self.assertTrue(result['safety']['hallucination_detected'])
                self.assertGreaterEqual(result['verification']['summary'][status], 1)

    def test_consensus_claim_is_removed_from_the_answer(self):
        consensus = 'There is consensus on resting at the well.'
        self.generation.return_value = f'{SUPPORTED} {consensus}'
        result = self.run_pipeline()
        self.assertNotIn(consensus, result['answer'])
        self.assertIn(SUPPORTED, result['answer'])
        self.assertEqual(result['pipeline_meta']['answer_mode'], 'partial')
        self.assertTrue(result['safety']['hallucination_detected'])

    def test_unavailable_verification_falls_back_to_context(self):
        self.judge.side_effect = TimeoutError('judge offline')
        result = self.run_pipeline()
        self.assertEqual(result['pipeline_meta']['answer_mode'], 'context_only')
        self.assertFalse(result['verification']['checked'])
        self.assertEqual(result['verification']['claims'], [])
        self.assertFalse(result['safety']['hallucination_detected'])

    def test_rewritten_answer_is_revalidated_against_the_allowlist(self):
        self.generation.return_value = SUPPORTED
        with patch('qa.claim_verifier.apply_verification',
                   return_value=('Rewritten. [Q 950:3]', [])):
            result = self.run_pipeline()
        self.assertEqual(result['pipeline_meta']['answer_mode'], 'context_only')
        self.assertNotIn('Q 950:3', result['answer'])

    def test_reference_outside_context_skips_the_judge(self):
        self.generation.return_value = 'Travellers must fast. [Q 950:3]'
        result = self.run_pipeline()
        self.assertEqual(result['pipeline_meta']['answer_mode'], 'context_only')
        self.assertTrue(result['safety']['hallucination_detected'])
        self.assertFalse(result['verification']['checked'])
        self.judge.assert_not_called()

    def test_claim_verification_flag_uses_legacy_check(self):
        self.generation.return_value = SUPPORTED
        with patch.dict(os.environ, {'CLAIM_VERIFICATION_ENABLED': 'false'}):
            result = self.run_pipeline()
        self.assertEqual(result['pipeline_meta']['answer_mode'], 'grounded')
        self.assertFalse(result['verification']['checked'])
        self.judge.assert_not_called()
        self.legacy.assert_called_once()

    def test_contradiction_flag_gate_and_failure_are_not_checked(self):
        self.generation.return_value = SUPPORTED
        with patch.dict(os.environ, {'CONTRADICTION_DETECTION_ENABLED': 'false'}):
            disabled = self.run_pipeline()
        self.retrieval.return_value = [dict(CHUNKS[0])]
        single = self.run_pipeline()
        self.contradictions.assert_not_called()
        self.retrieval.return_value = [dict(c) for c in CHUNKS[:2]]
        self.contradictions.side_effect = TimeoutError('offline')
        failed = self.run_pipeline()
        for result in [disabled, single, failed]:
            self.assertEqual(result['verification']['contradictions'], [])
            self.assertFalse(result['verification']['contradictions_checked'])
            self.assertEqual(result['pipeline_meta']['answer_mode'], 'grounded')
        self.assertEqual(single['pipeline_meta']['llm_calls'], 2)

    def test_verification_is_saved_and_returned_when_conversation_reopens(self):
        user = get_user_model().objects.create_user(username='reader@example.com', password='test')
        client = APIClient()
        client.force_login(user)
        with patch('qa.views.PHASE', 1):
                response = client.post('/api/v1/query', {'query': 'When do travellers rest?', 'save_history': True},
                                   format='json').json()
        self.assertTrue(response['verification']['checked'])
        self.assertEqual(response['verification']['summary']['unsupported'], 1)
        detail = client.get(f"/api/v1/conversations/{response['conversation']['id']}").json()
        saved = detail['messages'][1]['response']['verification']
        self.assertEqual(saved, response['verification'])
