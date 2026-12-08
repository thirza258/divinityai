"""Surah detection and explicit-surah retrieval promotion."""

from unittest.mock import MagicMock

from django.test import SimpleTestCase

from retrieval.config import RetrievalConfig
from retrieval.orchestrator import retrieve_evidence
from retrieval.surah_lookup import detect_surah


class SurahDetectionTests(SimpleTestCase):
    def test_detects_names_after_a_surah_keyword(self):
        cases = {
            'What is Surah Al-Fatihah about?': 1,
            'explain surah al-baqarah': 2,
            'chapter 112': 112,
            'surat an nas': 114,
            'surah yaseen': 36,
            'surah ke 18': 18,
            'سورة الكهف': 18,
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                match = detect_surah(query)
                self.assertIsNotNone(match)
                self.assertEqual(match.number, expected)

    def test_detects_quran_references(self):
        match = detect_surah('Explain Quran 2:153 about patience')
        self.assertEqual(match.number, 2)
        match = detect_surah('Q 36:1')
        self.assertEqual(match.number, 36)

    def test_does_not_force_a_surah_for_bare_names_or_common_terms(self):
        for query in (
            'Tell me about Al-Fatihah',
            'Who was Muhammad?',
            'What is the hajj pilgrimage?',
            'Explain the concept of light in the Quran',
            'surah 115 is invalid',
        ):
            with self.subTest(query=query):
                self.assertIsNone(detect_surah(query))


def _chunk(doc_id, tag, text_ar='نص', text_en='text'):
    return {
        'id': doc_id,
        'text': text_en,
        'metadata': {
            'source_tag': tag, 'corpus': 'quran',
            'text_ar': text_ar, 'text_en': text_en,
        },
        'distance': 0.5,
    }


def _config(**overrides):
    base = dict(
        use_dense=True, use_sparse=False, use_rerank=False, use_expansion=False,
        diversify=False, top_k=5, candidate_k=10, dense_k=5,
    )
    base.update(overrides)
    return RetrievalConfig(**base)


class SurahRetrievalTests(SimpleTestCase):
    def test_explicit_surah_verses_are_promoted(self):
        dense = MagicMock(return_value=[_chunk('q2', 'Q 2:255', text_ar='آية', text_en='verse')])
        surah = MagicMock(return_value=[
            _chunk('q1-1', 'Q 1:1', text_ar='بِسْمِ', text_en='In the name'),
            _chunk('q1-2', 'Q 1:2', text_ar='الحمد', text_en='Praise'),
        ])
        result = retrieve_evidence(
            'What is Surah Al-Fatihah about?', [], _config(),
            dense_retriever=dense, surah_retriever=surah,
        )
        self.assertEqual(result['chunks'][0]['metadata']['source_tag'], 'Q 1:1')
        self.assertEqual(result['surah']['number'], 1)
        self.assertEqual(result['status']['surah'], 'ok')
        self.assertEqual(result['counts']['surah'], 2)
        self.assertIn('surah', result['mode'])
        surah.assert_called_once()
        self.assertEqual(surah.call_args.args[0], 1)

    def test_surah_retrieval_failure_keeps_dense_results(self):
        dense = MagicMock(return_value=[_chunk('q2', 'Q 2:255')])
        surah = MagicMock(side_effect=RuntimeError('chroma down'))
        result = retrieve_evidence(
            'What is Surah Al-Fatihah about?', [], _config(),
            dense_retriever=dense, surah_retriever=surah,
        )
        self.assertEqual(result['status']['surah'], 'error')
        self.assertEqual([c['id'] for c in result['chunks']], ['q2'])

    def test_non_surah_query_does_not_call_surah_retriever(self):
        dense = MagicMock(return_value=[_chunk('q2', 'Q 2:255')])
        surah = MagicMock()
        result = retrieve_evidence(
            'What does the Quran say about patience?', [], _config(),
            dense_retriever=dense, surah_retriever=surah,
        )
        self.assertIsNone(result['surah'])
        surah.assert_not_called()