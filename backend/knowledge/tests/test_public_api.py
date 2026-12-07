"""
Public explorer API (docs/phase4-api-contract.md).  All data is synthetic
and imported through the real import commands.
"""

import os
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from knowledge.explorer import SearchRateThrottle
from knowledge.models import DatasetVersion, KnowledgeRelationship, Reciter, Topic
from knowledge.public_views import HadithListView, QuranSearchView
from knowledge.tests.helpers import (
    RECITER, SYNTHETIC, VERSE_REFS, ExplorerImportMixin, approve, tanzil_text, verse_text,
)
from knowledge.validators import url_template_issues

DATASET_FIELDS = {'identifier', 'version', 'name', 'license', 'attribution', 'source_url'}
VERSE_FIELDS = {
    'key', 'surah', 'number', 'global_number', 'text_uthmani', 'juz', 'hizb', 'rub', 'sajdah', 'page', 'translations',
}
Status = KnowledgeRelationship.Status
Provenance = KnowledgeRelationship.Provenance
Predicate = KnowledgeRelationship.Predicate

# Verse 1:2 carries diacritics, a hamza-seated alef, ta marbuta and alif maqsura.
DIACRITIZED = f'{SYNTHETIC} أَمَانَةٌ مَقْهًى'


def quran_with_diacritics():
    lines = [f'{s}|{a}|{DIACRITIZED if (s, a) == (1, 2) else verse_text(s, a)}' for s, a in VERSE_REFS]
    return '\n'.join(lines) + '\n'


def hadith(number, **extra):
    return {'hadith_number': number, 'text_ar': f'{SYNTHETIC} حديث {number}', **extra}


HADITH_PAYLOAD = {'hadiths': [
    hadith('1', text_ar=f'{SYNTHETIC} حديث أَمَانَةٌ', narrator='synthetic narrator alpha',
           book={'number': '1', 'name_en': 'Synthetic Book One', 'name_ar': 'كتاب تجريبي'},
           chapter={'number': '1', 'title_en': 'Synthetic Chapter', 'title_ar': 'باب تجريبي'},
           isnad=f'{SYNTHETIC} إسناد', alternate_numbers={'scheme-b': '10'},
           translations=[{'language': 'en', 'translator': 'Synthetic Translator', 'text': 'Synthetic hadith text one'}],
           gradings=[{'grade': 'synthetic-grade', 'grading_authority': 'Synthetic Authority', 'source': 'Synthetic src'},
                     {'grade': 'other-grade', 'grading_authority': 'Second Authority'}]),
    hadith('2', narrator='synthetic narrator beta', book={'number': '1', 'name_en': 'Synthetic Book One'},
           translations=[{'language': 'en', 'translator': 'Synthetic Translator', 'text': 'synthetic hadith text two'}]),
    hadith('3a', book={'number': '2', 'name_en': 'Synthetic Book Two'}),
]}


class ExplorerTestCase(ExplorerImportMixin, TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()

    def get(self, url, status=200, **params):
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, status, response.content)
        return response.json()


class NothingPublishedTests(ExplorerTestCase):
    """Imported but unapproved datasets are never served."""

    def setUp(self):
        super().setUp()
        self.import_quran()
        self.import_translation()
        self.import_tafsir([{'surah': 1, 'verse_start': 1, 'verse_end': 1, 'text_original': f'{SYNTHETIC} تفسير'}])
        self.import_hadith(HADITH_PAYLOAD)
        self.import_reciter()

    def test_lists_are_empty_and_lookups_404(self):
        self.assertEqual(self.get('/api/v1/quran/surahs/'), {'dataset': None, 'results': []})
        for url in ('/api/v1/quran/juz/', '/api/v1/quran/translations/', '/api/v1/quran/reciters/',
                    '/api/v1/tafsir/works/', '/api/v1/hadith/collections/'):
            with self.subTest(url=url):
                self.assertEqual(self.get(url)['results'], [])
        self.assertEqual(self.get('/api/v1/tafsir/entries/', verse='1:1')['results'], [])
        self.assertEqual(self.get('/api/v1/hadith/')['count'], 0)
        self.assertEqual(self.get('/api/v1/quran/search/', q=SYNTHETIC)['count'], 0)
        for url in ('/api/v1/quran/surahs/1/verses/', '/api/v1/quran/juz/1/verses/', '/api/v1/quran/verses/1/1/',
                    '/api/v1/hadith/synthetic-collection/1/', '/api/v1/hadith/collections/synthetic-collection/books/',
                    '/api/v1/hadith/collections/synthetic-collection/books/1/chapters/'):
            with self.subTest(url=url):
                self.get(url, status=404)
        self.get('/api/v1/quran/surahs/1/audio/', status=404, reciter='synthetic-reciter')

    def test_source_edges_of_unpublished_datasets_are_hidden(self):
        self.assertEqual(self.get('/api/v1/xref/', key='quran:1:1')['results'], [])


class QuranFixture(ExplorerTestCase):
    def setUp(self):
        super().setUp()
        self.import_quran(text=quran_with_diacritics())
        self.import_translation('test-trans-a', 'Synthetic Translator A')
        self.import_translation('test-trans-b', 'Synthetic Translator B', language='id')
        self.import_translation('test-trans-hidden', 'Hidden Translator')
        for identifier in ('test-quran', 'test-trans-a', 'test-trans-b'):
            approve(identifier)


class QuranApiTests(QuranFixture):
    def test_surahs(self):
        data = self.get('/api/v1/quran/surahs/')
        self.assertEqual(data['dataset'], {
            'identifier': 'test-quran', 'version': '1', 'name': 'Synthetic test dataset', 'license': 'CC-BY-4.0',
            'attribution': '', 'source_url': 'https://example.org/synthetic',
        })
        self.assertEqual(data['results'][0], {
            'number': 1, 'key': 'quran:1', 'name_ar': 'سورة تجريبية', 'transliteration': 'Test-One',
            'translation': 'Synthetic One', 'revelation_type': 'Meccan', 'verse_count': 3,
        })
        self.assertEqual([s['number'] for s in data['results']], [1, 2])

    def test_juz(self):
        self.assertEqual(self.get('/api/v1/quran/juz/')['results'], [
            {'juz': 1, 'start_key': 'quran:1:1', 'end_key': 'quran:1:3', 'verse_count': 3},
            {'juz': 2, 'start_key': 'quran:2:1', 'end_key': 'quran:2:2', 'verse_count': 2},
        ])

    def test_translations_lists_published_latest_versions(self):
        self.import_translation('test-trans-a', 'Synthetic Translator A2', version='2')
        approve('test-trans-a', '2')
        results = self.get('/api/v1/quran/translations/')['results']
        self.assertEqual([t['identifier'] for t in results], ['test-trans-a', 'test-trans-b'])
        self.assertEqual(set(results[0]), {
            'identifier', 'language', 'translator', 'publisher', 'edition', 'publication_year', 'license',
            'source_url', 'dataset',
        })
        self.assertEqual(results[0]['translator'], 'Synthetic Translator A2')
        self.assertEqual(results[0]['dataset']['version'], '2')
        self.assertEqual(results[1]['language'], 'id')

    def test_surah_verses_with_translations_in_request_order(self):
        data = self.get('/api/v1/quran/surahs/1/verses/', translations='test-trans-b,test-trans-hidden,test-trans-a')
        self.assertEqual(data['count'], 3)
        verse = data['results'][1]
        self.assertEqual(set(verse), VERSE_FIELDS)
        self.assertEqual(
            {k: verse[k] for k in ('key', 'surah', 'number', 'global_number', 'juz', 'hizb', 'rub', 'sajdah', 'page')},
            {'key': 'quran:1:2', 'surah': 1, 'number': 2, 'global_number': 2, 'juz': 1, 'hizb': 1, 'rub': 2,
             'sajdah': None, 'page': 1},
        )
        self.assertEqual(verse['text_uthmani'], DIACRITIZED)
        self.assertEqual(verse['translations'], [
            {'identifier': 'test-trans-b', 'language': 'id', 'translator': 'Synthetic Translator B',
             'text': 'synthetic translation test-trans-b 1:2'},
            {'identifier': 'test-trans-a', 'language': 'en', 'translator': 'Synthetic Translator A',
             'text': 'synthetic translation test-trans-a 1:2'},
        ])
        self.assertEqual(self.get('/api/v1/quran/surahs/1/verses/')['results'][0]['translations'], [])

    def test_at_most_three_translations(self):
        self.get('/api/v1/quran/surahs/1/verses/', status=400, translations='a,b,c,d')

    def test_pagination(self):
        data = self.get('/api/v1/quran/surahs/1/verses/', page_size=2)
        self.assertEqual((data['count'], len(data['results'])), (3, 2))
        self.assertIsNotNone(data['next'])
        self.assertIsNone(data['previous'])
        page2 = self.get('/api/v1/quran/surahs/1/verses/', page_size=2, page=2)
        self.assertEqual([v['key'] for v in page2['results']], ['quran:1:3'])
        self.get('/api/v1/quran/surahs/1/verses/', status=404, page=9)

    def test_verse_list_has_no_n_plus_one(self):
        counts = []
        for size in (1, 3):
            with CaptureQueriesContext(connection) as queries:
                self.get('/api/v1/quran/surahs/1/verses/', page_size=size, translations='test-trans-a,test-trans-b')
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])

    def test_juz_verses(self):
        data = self.get('/api/v1/quran/juz/2/verses/', translations='test-trans-a')
        self.assertEqual([v['key'] for v in data['results']], ['quran:2:1', 'quran:2:2'])
        self.assertEqual(data['results'][1]['sajdah'], 'recommended')
        self.get('/api/v1/quran/juz/9/verses/', status=404)

    def test_unknown_surah_or_verse(self):
        self.get('/api/v1/quran/surahs/9/verses/', status=404)
        self.get('/api/v1/quran/verses/1/9/', status=404)
        self.get('/api/v1/quran/verses/99999999999999999999/1/', status=404)
        self.get('/api/v1/quran/search/', status=200, q=SYNTHETIC, surah='99999999999999999999')

    def test_verse_detail(self):
        self.import_tafsir([{'surah': 1, 'verse_start': 1, 'verse_end': 3, 'text_original': f'{SYNTHETIC} تفسير'}])
        self.import_tafsir([{'surah': 1, 'verse_start': 2, 'verse_end': 2, 'text_original': f'{SYNTHETIC} تفسير'}],
                           slug='hidden-tafsir', identifier='test-tafsir-hidden')
        approve('test-tafsir')
        data = self.get('/api/v1/quran/verses/1/2/', translations='test-trans-a')
        self.assertEqual(set(data), VERSE_FIELDS | {'surah_info', 'tafsir_works', 'dataset'})
        self.assertEqual(data['surah_info'], {'number': 1, 'name_ar': 'سورة تجريبية', 'transliteration': 'Test-One'})
        self.assertEqual(data['tafsir_works'], ['synthetic-tafsir'])
        self.assertEqual(data['dataset']['identifier'], 'test-quran')
        self.assertEqual([t['identifier'] for t in data['translations']], ['test-trans-a'])

    def test_active_dataset_is_most_recently_approved_and_env_override(self):
        self.import_quran(identifier='other-quran', text=tanzil_text(label='other '))
        DatasetVersion.objects.filter(identifier='test-quran').update(approved_at=timezone.now())
        approve('other-quran')
        DatasetVersion.objects.filter(identifier='other-quran').update(
            approved_at=timezone.now() + timedelta(minutes=1))
        self.assertEqual(self.get('/api/v1/quran/surahs/')['dataset']['identifier'], 'other-quran')
        self.assertIn('other', self.get('/api/v1/quran/verses/1/1/')['text_uthmani'])
        # Translations attach to verses of one Quran dataset only.
        self.assertEqual(self.get('/api/v1/quran/translations/')['results'], [])
        with mock.patch.dict(os.environ, {'KNOWLEDGE_QURAN_DATASET': 'test-quran'}):
            self.assertEqual(self.get('/api/v1/quran/surahs/')['dataset']['identifier'], 'test-quran')
        with mock.patch.dict(os.environ, {'KNOWLEDGE_QURAN_DATASET': 'not-published'}):
            self.assertEqual(self.get('/api/v1/quran/surahs/'), {'dataset': None, 'results': []})


class QuranSearchTests(QuranFixture):
    def search(self, status=200, **params):
        return self.get('/api/v1/quran/search/', status=status, **params)

    def test_arabic_search_folds_alef_ta_marbuta_alif_maqsura_and_diacritics(self):
        for q in ('امانه', 'أَمَانَة', 'مقهي', 'مَقْهَى', 'امانة مقهى'):
            with self.subTest(q=q):
                data = self.search(q=q)
                self.assertEqual([r['key'] for r in data['results']], ['quran:1:2'])
                self.assertEqual(data['results'][0], {
                    'key': 'quran:1:2', 'surah': 1, 'number': 2, 'text_uthmani': DIACRITIZED,
                    'translation': None, 'match': 'arabic',
                })
        self.assertEqual(self.search(q='امانه غائب')['count'], 0)

    def test_arabic_search_with_translation_and_surah_filter(self):
        data = self.search(q=SYNTHETIC, translation='test-trans-a', surah=2)
        self.assertEqual([r['key'] for r in data['results']], ['quran:2:1', 'quran:2:2'])
        self.assertEqual(data['results'][0]['translation'],
                         {'identifier': 'test-trans-a', 'text': 'synthetic translation test-trans-a 2:1'})
        self.search(status=400, q=SYNTHETIC, surah='two')

    def test_latin_search_in_chosen_translation_is_case_insensitive(self):
        data = self.search(q='TEST-TRANS-A 2:1', translation='test-trans-a')
        self.assertEqual(data['results'], [{
            'key': 'quran:2:1', 'surah': 2, 'number': 1, 'text_uthmani': verse_text(2, 1),
            'translation': {'identifier': 'test-trans-a', 'text': 'synthetic translation test-trans-a 2:1'},
            'match': 'translation',
        }])
        self.assertEqual(self.search(q='test-trans-a 2:1', translation='test-trans-b')['count'], 0)

    def test_latin_search_without_translation_uses_published_translations(self):
        data = self.search(q='test-trans-b 1:3')
        self.assertEqual([(r['key'], r['translation']['identifier']) for r in data['results']],
                         [('quran:1:3', 'test-trans-b')])
        self.assertEqual(self.search(q='test-trans-hidden')['count'], 0)
        self.assertEqual(self.search(q='test-trans', translation='unknown')['count'], 0)

    def test_query_validation(self):
        for params in ({}, {'q': 'a'}, {'q': ' x '}, {'q': '؟؟'}, {'q': 'َُ'}):
            with self.subTest(params=params):
                self.search(status=400, **params)


class AudioTests(ExplorerTestCase):
    def setUp(self):
        super().setUp()
        self.import_quran()
        approve('test-quran')

    def test_reciter_list_and_surah_audio_urls(self):
        self.import_reciter()
        self.assertEqual(self.get('/api/v1/quran/reciters/')['results'], [])
        approve('test-reciter')
        self.assertEqual(self.get('/api/v1/quran/reciters/')['results'], [{
            'slug': 'synthetic-reciter', 'name': 'Synthetic Reciter', 'style': 'synthetic style',
            'license': 'CC-BY-4.0', 'attribution': 'Synthetic audio notice',
            'source_url': 'https://example.org/synthetic', 'offline_download_allowed': False,
        }])
        data = self.get('/api/v1/quran/surahs/2/audio/', reciter='synthetic-reciter')
        self.assertEqual(data['reciter']['slug'], 'synthetic-reciter')
        self.assertEqual(data['results'], [
            {'key': 'quran:2:1', 'url': 'https://audio.example.org/synthetic/002001.mp3'},
            {'key': 'quran:2:2', 'url': 'https://audio.example.org/synthetic/002002.mp3'},
        ])
        self.get('/api/v1/quran/surahs/2/audio/', status=400)
        self.get('/api/v1/quran/surahs/2/audio/', status=404, reciter='unknown')
        self.get('/api/v1/quran/surahs/9/audio/', status=404, reciter='synthetic-reciter')

    def test_unpadded_placeholders(self):
        reciter = Reciter(url_template='https://audio.example.org/{surah}/{verse}.mp3')
        self.assertEqual(reciter.audio_url(2, 7), 'https://audio.example.org/2/7.mp3')

    def test_import_rejects_invalid_templates(self):
        for template in (
            'http://audio.example.org/{surah}/{verse}.mp3',
            'https://{surah}.example.org/{verse}.mp3',
            'https://audio.example.org/{surah}/{reciter}/{verse}.mp3',
            'https://audio.example.org/{surah}.mp3',
            'https://audio.example.org/{verse3}.mp3',
            'https://audio.example.org/{surah:>9}/{verse}.mp3',
            'https://audio.example.org/{surah.__class__}/{verse}.mp3',
            'https://audio.example.org/{surah!r}/{verse}.mp3',
            'https://audio.example.org/{}/{verse}.mp3',
            'https://audio.example.org/{surah}/{verse',
            '/relative/{surah}/{verse}.mp3',
        ):
            with self.subTest(template=template):
                self.assertTrue(url_template_issues(template))
        with self.assertRaises(CommandError):
            self.import_reciter({**RECITER, 'url_template': 'http://audio.example.org/{surah3}{verse3}.mp3'})
        report = DatasetVersion.objects.get(identifier='test-reciter').validation_report
        self.assertEqual([e['code'] for e in report['errors']], ['url_template'])
        self.assertFalse(Reciter.objects.exists())

    def test_import_rejects_bad_fields(self):
        with self.assertRaises(CommandError):
            self.import_reciter({**RECITER, 'slug': 'not a slug', 'offline_download_allowed': 'yes'})
        self.assertEqual(url_template_issues('https://audio.example.org/{surah}/{verse}.mp3'), [])


class TafsirApiTests(ExplorerTestCase):
    def setUp(self):
        super().setUp()
        self.import_quran()
        approve('test-quran')
        self.import_tafsir([
            {'surah': 1, 'verse_start': 1, 'verse_end': 3, 'volume': 1, 'page': 5,
             'text_original': f'{SYNTHETIC} تفسير', 'text_translation': 'synthetic tafsir translation'},
            {'surah': 2, 'verse_start': 1, 'verse_end': 1, 'text_original': f'{SYNTHETIC} تفسير ثان'},
        ])
        self.import_tafsir([{'surah': 1, 'verse_start': 2, 'verse_end': 2, 'text_original': f'{SYNTHETIC} آخر'}],
                           slug='other-tafsir', identifier='test-tafsir-2', title='Other Synthetic Tafsir')
        self.import_tafsir([{'surah': 1, 'verse_start': 2, 'verse_end': 2, 'text_original': f'{SYNTHETIC} مخفي'}],
                           slug='hidden-tafsir', identifier='test-tafsir-hidden')
        approve('test-tafsir')
        approve('test-tafsir-2')

    def test_works(self):
        results = self.get('/api/v1/tafsir/works/')['results']
        self.assertEqual([w['slug'] for w in results], ['other-tafsir', 'synthetic-tafsir'])
        self.assertEqual(results[1], {
            'slug': 'synthetic-tafsir', 'title': 'Synthetic Tafsir', 'author': 'Synthetic Author', 'edition': '',
            'language': 'ar', 'license': 'CC-BY-4.0', 'attribution': 'Synthetic notice',
            'dataset': results[1]['dataset'],
        })
        self.assertEqual(set(results[1]['dataset']), DATASET_FIELDS)

    def test_entries_covering_verse(self):
        results = self.get('/api/v1/tafsir/entries/', verse='1:2')['results']
        self.assertEqual([e['key'] for e in results], ['tafsir:other-tafsir:1:2-2', 'tafsir:synthetic-tafsir:1:1-3'])
        self.assertEqual(results[1], {
            'key': 'tafsir:synthetic-tafsir:1:1-3',
            'work': {'slug': 'synthetic-tafsir', 'title': 'Synthetic Tafsir', 'author': 'Synthetic Author',
                     'edition': '', 'language': 'ar'},
            'surah': 1, 'verse_start': 1, 'verse_end': 3, 'volume': '1', 'page': '5',
            'text_original': f'{SYNTHETIC} تفسير', 'text_translation': 'synthetic tafsir translation',
        })
        filtered = self.get('/api/v1/tafsir/entries/', verse='1:2', works='synthetic-tafsir,hidden-tafsir')
        self.assertEqual([e['key'] for e in filtered['results']], ['tafsir:synthetic-tafsir:1:1-3'])
        self.assertEqual(self.get('/api/v1/tafsir/entries/', verse='2:2')['results'], [])

    def test_verse_parameter_required(self):
        for verse in ('', '1', 'a:b', '1:'):
            with self.subTest(verse=verse):
                self.get('/api/v1/tafsir/entries/', status=400, verse=verse)


class HadithApiTests(ExplorerTestCase):
    def setUp(self):
        super().setUp()
        self.import_hadith(HADITH_PAYLOAD, collection_name_en='Synthetic Collection', collection_name_ar='مجموعة')
        self.import_hadith({'hadiths': [hadith('1')]}, identifier='test-hadith-hidden', collection='hidden-collection')
        approve('test-hadith')

    def hadith_list(self, status=200, **params):
        return self.get('/api/v1/hadith/', status=status, **params)

    def numbers(self, **params):
        return [r['hadith_number'] for r in self.hadith_list(**params)['results']]

    def test_collections_books_and_chapters(self):
        self.assertEqual(self.get('/api/v1/hadith/collections/')['results'], [{
            'slug': 'synthetic-collection', 'name_en': 'Synthetic Collection', 'name_ar': 'مجموعة',
            'book_count': 2, 'hadith_count': 3,
        }])
        self.assertEqual(self.get('/api/v1/hadith/collections/synthetic-collection/books/')['results'], [
            {'number': '1', 'name_en': 'Synthetic Book One', 'name_ar': 'كتاب تجريبي', 'hadith_count': 2},
            {'number': '2', 'name_en': 'Synthetic Book Two', 'name_ar': '', 'hadith_count': 1},
        ])
        self.assertEqual(
            self.get('/api/v1/hadith/collections/synthetic-collection/books/1/chapters/')['results'],
            [{'number': '1', 'title_en': 'Synthetic Chapter', 'title_ar': 'باب تجريبي'}],
        )
        self.assertEqual(self.get('/api/v1/hadith/collections/synthetic-collection/books/2/chapters/')['results'], [])
        self.get('/api/v1/hadith/collections/synthetic-collection/books/9/chapters/', status=404)
        self.get('/api/v1/hadith/collections/hidden-collection/books/', status=404)
        self.get('/api/v1/hadith/collections/unknown/books/', status=404)

    def test_list_summary_shape(self):
        data = self.hadith_list()
        self.assertEqual(data['count'], 3)
        self.assertEqual(data['results'][0], {
            'key': 'hadith:synthetic-collection:1', 'collection': 'synthetic-collection', 'book': '1', 'chapter': '1',
            'hadith_number': '1', 'text_ar': f'{SYNTHETIC} حديث أَمَانَةٌ',
            'translation': {'language': 'en', 'translator': 'Synthetic Translator', 'text': 'Synthetic hadith text one'},
            'gradings': [{'grade': 'other-grade', 'grading_authority': 'Second Authority'},
                         {'grade': 'synthetic-grade', 'grading_authority': 'Synthetic Authority'}],
            'narrator': 'synthetic narrator alpha',
        })
        last = data['results'][2]
        self.assertEqual((last['chapter'], last['translation'], last['gradings']), (None, None, []))

    def test_filters(self):
        self.assertEqual(self.numbers(collection='synthetic-collection'), ['1', '2', '3a'])
        self.assertEqual(self.numbers(collection='hidden-collection'), [])
        self.assertEqual(self.numbers(book='1'), ['1', '2'])
        self.assertEqual(self.numbers(book='1', chapter='1'), ['1'])
        self.assertEqual(self.numbers(number='3a'), ['3a'])
        self.assertEqual(self.numbers(narrator='NARRATOR BETA'), ['2'])

    def test_grade_matches_attributed_gradings_only(self):
        self.assertEqual(self.numbers(grade='Synthetic-Grade'), ['1'])
        self.assertEqual(self.numbers(grade='synthetic'), [])
        self.assertEqual(self.numbers(grade='Synthetic Authority'), [])

    def test_topic_uses_non_rejected_relationships(self):
        Topic.objects.create(slug='synthetic-topic', name='Synthetic Topic')
        for number, provenance, status in (
            ('1', Provenance.AI_INFERRED, Status.AI_SUGGESTED_UNREVIEWED),
            ('2', Provenance.EDITORIAL, Status.EDITORIAL),
            ('3a', Provenance.AI_INFERRED, Status.REJECTED),
        ):
            KnowledgeRelationship.objects.create(
                subject_key=f'hadith:synthetic-collection:{number}', predicate=Predicate.HADITH_MENTIONS_TOPIC,
                object_key='topic:synthetic-topic', provenance=provenance, status=status, provenance_detail='test',
            )
        self.assertEqual(self.numbers(topic='synthetic-topic'), ['1', '2'])
        self.assertEqual(self.numbers(topic='other-topic'), [])
        self.assertEqual(self.numbers(topic='bad slug'), [])

    def test_search(self):
        self.assertEqual(self.numbers(q='امانه'), ['1'])
        self.assertEqual(self.numbers(q='HADITH TEXT'), ['1', '2'])
        self.assertEqual(self.numbers(q='text two', collection='synthetic-collection'), ['2'])
        self.hadith_list(status=400, q='a')

    def test_list_has_no_n_plus_one(self):
        counts = []
        for size in (1, 3):
            with CaptureQueriesContext(connection) as queries:
                self.hadith_list(page_size=size)
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])

    def test_detail(self):
        data = self.get('/api/v1/hadith/synthetic-collection/1/')
        self.assertEqual(data, {
            'key': 'hadith:synthetic-collection:1',
            'collection': {'slug': 'synthetic-collection', 'name_en': 'Synthetic Collection', 'name_ar': 'مجموعة'},
            'book': {'number': '1', 'name_en': 'Synthetic Book One', 'name_ar': 'كتاب تجريبي'},
            'chapter': {'number': '1', 'title_en': 'Synthetic Chapter', 'title_ar': 'باب تجريبي'},
            'hadith_number': '1', 'alternate_numbers': {'scheme-b': '10'},
            'text_ar': f'{SYNTHETIC} حديث أَمَانَةٌ', 'narrator': 'synthetic narrator alpha',
            'isnad': f'{SYNTHETIC} إسناد', 'source_edition': '',
            'translations': [{'language': 'en', 'translator': 'Synthetic Translator',
                              'text': 'Synthetic hadith text one'}],
            'gradings': [
                {'grade': 'other-grade', 'grading_authority': 'Second Authority', 'source': ''},
                {'grade': 'synthetic-grade', 'grading_authority': 'Synthetic Authority', 'source': 'Synthetic src'},
            ],
            'dataset': data['dataset'],
        })
        self.assertEqual(data['dataset']['identifier'], 'test-hadith')

    def test_detail_without_grading_or_book(self):
        data = self.get('/api/v1/hadith/synthetic-collection/3a/')
        self.assertEqual((data['gradings'], data['chapter'], data['isnad']), ([], None, None))
        self.get('/api/v1/hadith/synthetic-collection/99/', status=404)
        self.get('/api/v1/hadith/hidden-collection/1/', status=404)


class TopicAndCrossReferenceTests(ExplorerTestCase):
    def setUp(self):
        super().setUp()
        self.import_quran()
        approve('test-quran')
        Topic.objects.create(slug='patience-synthetic', name='Synthetic Patience', description='synthetic')
        Topic.objects.create(slug='other-synthetic', name='Another Synthetic')

    def edge(self, provenance, status, subject='quran:1:1', obj='topic:patience-synthetic', **extra):
        return KnowledgeRelationship.objects.create(
            subject_key=subject, predicate=Predicate.VERSE_REFERENCES_TOPIC, object_key=obj,
            provenance=provenance, status=status, provenance_detail=f'{provenance} detail', **extra,
        )

    def test_topics(self):
        self.assertEqual([t['slug'] for t in self.get('/api/v1/topics/')['results']],
                         ['other-synthetic', 'patience-synthetic'])
        self.assertEqual(self.get('/api/v1/topics/', q='patience')['results'],
                         [{'slug': 'patience-synthetic', 'name': 'Synthetic Patience', 'description': 'synthetic'}])

    def test_xref_provenance_and_exclusions(self):
        self.edge(Provenance.EDITORIAL, Status.EDITORIAL)
        self.edge(Provenance.AI_INFERRED, Status.AI_SUGGESTED_UNREVIEWED, subject='quran:1:2', obj='quran:1:1')
        self.edge(Provenance.AI_INFERRED, Status.REJECTED, obj='topic:other-synthetic')
        hidden = DatasetVersion.objects.create(identifier='hidden', version='1', name='hidden',
                                               status=DatasetVersion.Status.INGESTED)
        self.edge(Provenance.SOURCE, Status.ESTABLISHED, obj='topic:other-synthetic', dataset=hidden)

        data = self.get('/api/v1/xref/', key='quran:1:1')
        self.assertEqual(data['key'], 'quran:1:1')
        self.assertEqual(data['count'], 3)
        by_predicate = {r['predicate']: r for r in data['results']}
        source = by_predicate[Predicate.VERSE_IN_CHAPTER]
        self.assertEqual((source['object_key'], source['direction'], source['provenance'], source['status']),
                         ('quran:1', 'outgoing', 'source', 'established'))
        self.assertEqual(source['dataset']['identifier'], 'test-quran')
        rows = sorted((r['subject_key'], r['object_key'], r['direction'], r['provenance'], r['status'])
                      for r in data['results'] if r['predicate'] == Predicate.VERSE_REFERENCES_TOPIC)
        self.assertEqual(rows, [
            ('quran:1:1', 'topic:patience-synthetic', 'outgoing', 'editorial', 'editorial'),
            ('quran:1:2', 'quran:1:1', 'incoming', 'ai_inferred', 'ai_suggested_unreviewed'),
        ])
        editorial = next(r for r in data['results'] if r['provenance'] == 'editorial')
        self.assertEqual(set(editorial), {'subject_key', 'predicate', 'object_key', 'direction', 'provenance',
                                          'status', 'provenance_detail', 'dataset'})
        self.assertEqual((editorial['dataset'], editorial['provenance_detail']), (None, 'editorial detail'))
        self.get('/api/v1/xref/', status=400)


class SearchThrottleTests(ExplorerTestCase):
    def test_scopes_and_rates_are_configured(self):
        self.assertEqual((QuranSearchView.throttle_scope, HadithListView.throttle_scope),
                         ('quran_search', 'hadith_search'))
        self.assertEqual(QuranSearchView.throttle_classes, [SearchRateThrottle])
        rates = settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']
        self.assertIn('quran_search', rates)
        self.assertIn('hadith_search', rates)
        self.assertNotIn('DEFAULT_THROTTLE_CLASSES', settings.REST_FRAMEWORK)

    def test_search_requests_are_throttled_per_scope(self):
        with mock.patch.object(SearchRateThrottle, 'THROTTLE_RATES', {'quran_search': '2/min', 'hadith_search': '2/min'}):
            codes = [self.client.get('/api/v1/quran/search/', {'q': 'abc'}).status_code for _ in range(3)]
            self.assertEqual(codes, [200, 200, 429])
            # Browsing hadith without q is not counted; searching is.
            codes = [self.client.get('/api/v1/hadith/').status_code for _ in range(3)]
            self.assertEqual(codes, [200, 200, 200])
            codes = [self.client.get('/api/v1/hadith/', {'q': 'abc'}).status_code for _ in range(3)]
            self.assertEqual(codes, [200, 200, 429])
            codes = [self.client.get('/api/v1/quran/surahs/').status_code for _ in range(3)]
            self.assertEqual(codes, [200, 200, 200])
