"""Regression suite for Arabic search processing (corpus.arabic_utils).

Passages here are synthetic test sentences, not Quran or Hadith text.
"""

import copy
import tempfile

from django.test import SimpleTestCase

from corpus.arabic_utils import contains_phrase, fold_for_search, normalize_arabic, tokenize
from corpus.bm25_index import BM25Index

# (case, input, expected normalize_arabic output)
NORMALIZE_CASES = [
    ('harakat', 'بِسْمِ', 'بسم'),
    ('shadda and tanween', 'مُحَمَّدٌ', 'محمد'),
    ('dagger alef', 'ذَٰلِكَ', 'ذلك'),
    ('quranic pause mark', 'فِيهِ ' + chr(0x06DB) + ' هُدًى', 'فيه هدى'),
    ('honorific sign', 'نبي' + chr(0x0610), 'نبي'),
    ('small high meem', 'كلمة' + chr(0x06E2), 'كلمة'),
    ('end of ayah sign', chr(0x06DD) + '١', '1'),
    ('tatweel', 'اللــــه', 'الله'),
    ('alef variants', 'أ إ آ ٱ', 'ا ا ا ا'),
    ('hamza on waw', 'مؤمن', 'مومن'),
    ('hamza on ya', 'سائل', 'سايل'),
    ('standalone hamza kept', 'سماء', 'سماء'),
    ('alif maqsura kept', 'على', 'على'),
    ('ta marbuta kept', 'رحمة', 'رحمة'),
    ('persian keheh', 'کتاب', 'كتاب'),
    ('persian yeh', 'ی', 'ي'),
    ('urdu heh goal', 'ہ', 'ه'),
    ('arabic-indic digits', '١٢٣', '123'),
    ('persian digits', '۴۵۶', '456'),
    ('arabic comma', 'نص، نص', 'نص, نص'),
    ('arabic semicolon', 'نص؛ نص', 'نص; نص'),
    ('arabic question mark', 'لماذا؟', 'لماذا?'),
    ('guillemets', '«نص»', '"نص"'),
    ('lam-alef ligature', chr(0xFEFB), 'لا'),
    ('allah ligature', chr(0xFDF2), 'الله'),
    ('whitespace collapse', '  نص \n\t نص  ', 'نص نص'),
    ('latin untouched', 'Hello 123', 'Hello 123'),
    ('empty', '', ''),
]

# (case, input, expected fold_for_search output)
FOLD_CASES = [
    ('alif maqsura to ya', 'على', 'علي'),
    ('ta marbuta to ha', 'رحمة', 'رحمه'),
    ('arabic punctuation removed', 'ما معنى «الصبر»؟', 'ما معني الصبر'),
    ('english lowercased, apostrophe dropped', 'What does the Qur’an SAY?', 'what does the quran say'),
    ('indonesian lowercased', 'Apa Itu Ayat KURSI?', 'apa itu ayat kursi'),
    ('latin diacritics stripped', 'Café duʿāʾ', 'cafe dua'),
    ('arabic and latin split', 'Allahالله', 'allah الله'),
    ('digits folded and split', 'سورة ١١٢:٤', 'سوره 112 4'),
    ('reference', 'Q 2:255', 'q 2 255'),
    ('diacritics and wasla', 'ٱلرَّحْمَةُ', 'الرحمه'),
]


class NormalizeArabicTableTests(SimpleTestCase):
    def test_table(self):
        for case, text, expected in NORMALIZE_CASES:
            with self.subTest(case):
                self.assertEqual(normalize_arabic(text), expected)

    def test_idempotent(self):
        for case, text, _ in NORMALIZE_CASES:
            with self.subTest(case):
                once = normalize_arabic(text)
                self.assertEqual(normalize_arabic(once), once)


class FoldForSearchTableTests(SimpleTestCase):
    def test_table(self):
        for case, text, expected in FOLD_CASES:
            with self.subTest(case):
                self.assertEqual(fold_for_search(text), expected)

    def test_idempotent(self):
        for case, text, _ in NORMALIZE_CASES + FOLD_CASES:
            with self.subTest(case):
                once = fold_for_search(text)
                self.assertEqual(fold_for_search(once), once)

    def test_ta_marbuta_and_ha_spellings_match(self):
        self.assertEqual(fold_for_search('مدرسة'), fold_for_search('مدرسه'))

    def test_alif_maqsura_and_ya_spellings_match(self):
        self.assertEqual(fold_for_search('مستشفى'), fold_for_search('مستشفي'))

    def test_persian_and_arabic_letters_match(self):
        self.assertEqual(fold_for_search('کتابی'), fold_for_search('كتابي'))


class TokenizerTests(SimpleTestCase):
    def test_mixed_arabic_latin_query(self):
        self.assertEqual(tokenize('meaning of الصَّبْرِ in the Quran'), ['meaning', 'of', 'الصبر', 'in', 'the', 'quran'])

    def test_punctuation_only(self):
        self.assertEqual(tokenize('؟ ، « » ...'), [])

    def test_tokenizing_normalized_text_is_stable(self):
        text = 'نَصٌّ تَجْرِيبِيٌّ، عَلَى سَبِيلِ ٱلْمِثَالِ'
        self.assertEqual(tokenize(normalize_arabic(text)), tokenize(text))


class PhraseContainmentTests(SimpleTestCase):
    def test_diacritized_text_contains_plain_phrase(self):
        self.assertTrue(contains_phrase('هَذَا نَصٌّ تَجْرِيبِيٌّ لِلِاخْتِبَارِ', 'نص تجريبي'))

    def test_whole_words_only(self):
        self.assertFalse(contains_phrase('هذا نصوص تجريبية', 'نص تجريبي'))

    def test_word_order_matters(self):
        self.assertFalse(contains_phrase('نص تجريبي', 'تجريبي نص'))

    def test_spelling_variants_match(self):
        self.assertTrue(contains_phrase('مدرسة جديدة على التل', 'مدرسه جديده علي'))

    def test_empty_phrase_never_matches(self):
        self.assertFalse(contains_phrase('نص', '؟'))


class CanonicalTextUntouchedTests(SimpleTestCase):
    """Normalization builds search representations only."""

    def test_functions_leave_display_text_as_is(self):
        text = 'نَصٌّ تَجْرِيبِيٌّ عَلَى ٱلرَّحْمَةِ'
        original = str(text)
        normalize_arabic(text)
        fold_for_search(text)
        tokenize(text)
        contains_phrase(text, 'نص تجريبي')
        self.assertEqual(text, original)

    def test_bm25_build_does_not_modify_documents(self):
        docs = [{'id': 'd1', 'text_normalized': 'نَصٌّ تَجْرِيبِيٌّ'}]
        before = copy.deepcopy(docs)
        BM25Index(tempfile.mkdtemp(prefix='bm25_arabic_')).build(docs)
        self.assertEqual(docs, before)


class BM25ArabicMatchingTests(SimpleTestCase):
    """BM25 uses the same tokenizer for documents and queries."""

    def setUp(self):
        self.index = BM25Index(tempfile.mkdtemp(prefix='bm25_arabic_'))
        self.index.build([
            {'id': 'mercy', 'text_normalized': normalize_arabic('نَصٌّ تَجْرِيبِيٌّ عَنِ الرَّحْمَةِ الوَاسِعَةِ')},
            {'id': 'road', 'text_normalized': normalize_arabic('جُمْلَةٌ تَجْرِيبِيَّةٌ عَلَى الطَّرِيقِ')},
            {'id': 'school', 'text_normalized': normalize_arabic('مَدْرَسَةٌ جَدِيدَةٌ فِي القَرْيَةِ')},
            {'id': 'market', 'text_normalized': normalize_arabic('سُوقٌ كَبِيرٌ فِي المَدِينَةِ')},
        ])

    def _ids(self, query):
        return [doc_id for doc_id, _ in self.index.retrieve(query, k=4)]

    def test_ta_marbuta_spelled_with_ha(self):
        self.assertEqual(self._ids('الرحمه')[0], 'mercy')

    def test_alif_maqsura_spelled_with_ya(self):
        self.assertEqual(self._ids('علي')[0], 'road')

    def test_alef_wasla_and_diacritics_in_query(self):
        self.assertEqual(self._ids('ٱلرَّحْمَةُ')[0], 'mercy')

    def test_mixed_arabic_latin_query(self):
        self.assertEqual(self._ids('what is مدرسة')[0], 'school')

    def test_latin_only_query_has_no_arabic_hits(self):
        self.assertEqual(self._ids('school'), [])
