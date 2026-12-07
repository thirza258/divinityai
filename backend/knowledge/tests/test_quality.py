import json
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from knowledge import quality
from knowledge.keys import content_hash
from knowledge.models import (
    ArabicDictionaryEntry, HadithBook, HadithCollection, HadithRecord, HadithTranslation, KnowledgeRelationship,
    QuranTranslation, TafsirEntry, TafsirWork, ingestion_context,
)
from knowledge.tests.helpers import SYNTHETIC, QuranImportMixin, approve, make_dataset, make_verse, verse_text
from knowledge.tests.test_vector import ChromaMixin
from knowledge.validators import (
    arabic_text_issues, find_duplicates, format_character_warnings, license_issues, source_url_issues, text_issues,
)

Rel = KnowledgeRelationship


class ValidatorTests(SimpleTestCase):
    def test_arabic_text(self):
        self.assertEqual(arabic_text_issues(SYNTHETIC), [])
        self.assertEqual(arabic_text_issues('بَ ۞ ۩'), [])  # letters with marks and annotation signs
        self.assertEqual(arabic_text_issues(''), ['empty text'])
        self.assertEqual(arabic_text_issues(None), ['empty text'])
        self.assertIn('contains U+FFFD replacement character', arabic_text_issues(SYNTHETIC + '�'))
        self.assertTrue(any('U+0007' in p for p in arabic_text_issues(SYNTHETIC + '\x07')))
        self.assertTrue(any('U+E000' in p for p in arabic_text_issues(SYNTHETIC + '')))
        self.assertEqual(arabic_text_issues('latin only'), ['contains no Arabic letters'])

    def test_text_allows_whitespace_controls(self):
        self.assertEqual(text_issues('line one\nline two\tend'), [])

    def test_format_characters(self):
        self.assertEqual(format_character_warnings(SYNTHETIC), [])
        self.assertEqual(format_character_warnings(SYNTHETIC + '‍'), ['contains format characters: U+200D'])

    def test_license_and_url(self):
        self.assertEqual(license_issues('CC-BY-4.0'), [])
        self.assertEqual(license_issues(''), ['missing license'])
        self.assertEqual(license_issues('Unknown'), ["placeholder license 'Unknown'"])
        self.assertEqual(source_url_issues('https://example.org/x'), [])
        self.assertEqual(source_url_issues(''), ['missing source_url'])
        self.assertEqual(source_url_issues('ftp://example.org'), ["invalid source_url 'ftp://example.org'"])

    def test_find_duplicates(self):
        self.assertEqual(find_duplicates([1, 2, 1, 3, 2, 1]), [1, 2])


class QualityCheckTests(TestCase):
    def codes(self, check):
        return [i['code'] for i in check()['issues']]

    def test_clean_database_has_no_issues(self):
        make_verse(make_dataset(approved=True), verse_count=1)
        report = quality.run_quality_checks(check_index=False)
        self.assertEqual(report['summary']['total_issues'], 0, report)
        self.assertEqual(report['summary']['not_checked'], ['index_sync'])

    def test_missing_references(self):
        dataset = make_dataset()
        make_verse(dataset)
        Rel.objects.create(subject_key='quran:1:1', predicate=Rel.Predicate.VERSE_REFERENCES_TOPIC,
                           object_key='topic:absent', provenance='editorial', status='editorial',
                           provenance_detail='editor')
        issues = quality.check_missing_references()['issues']
        self.assertEqual([(i['code'], i['ref']) for i in issues], [('missing_reference', 'topic:absent')])

    def test_duplicates(self):
        make_verse(make_dataset('quran-a', approved=True))
        make_verse(make_dataset('quran-b', approved=True))
        for _ in range(2):
            Rel.objects.create(subject_key='quran:1:1', predicate=Rel.Predicate.VERSE_REFERENCES_TOPIC,
                               object_key='topic:t', provenance='ai_inferred', status='ai_suggested_unreviewed',
                               provenance_detail='model-x')
        self.assertEqual(sorted(self.codes(quality.check_duplicates)),
                         ['duplicate_published_key', 'duplicate_relationship'])

    def test_invalid_verse_references(self):
        dataset = make_dataset()
        make_verse(dataset, number=1, verse_count=1)
        make_verse(dataset, number=2, verse_count=1)  # beyond the surah's verse count
        work = TafsirWork.objects.create(dataset=dataset, slug='w', title='t', author='a', language='en',
                                         license='CC-BY-4.0', attribution='x')
        TafsirEntry.objects.create(dataset=dataset, work=work, surah=9, verse_start=1, verse_end=1,
                                   text_original='synthetic')
        self.assertEqual(sorted(self.codes(quality.check_invalid_verse_references)),
                         ['invalid_tafsir_range', 'invalid_verse', 'verse_count_mismatch'])

    def test_invalid_hadith_collection_references(self):
        dataset = make_dataset()
        own, other = HadithCollection.objects.create(slug='own'), HadithCollection.objects.create(slug='other')
        book = HadithBook.objects.create(dataset=dataset, collection=other, number='1')
        HadithRecord.objects.create(dataset=dataset, collection=own, book=book, hadith_number='1',
                                    text_ar=SYNTHETIC, text_search=SYNTHETIC, content_hash='x')
        Rel.objects.create(subject_key='hadith:missing:1', predicate=Rel.Predicate.HADITH_IN_COLLECTION,
                           object_key='hadith:missing', provenance='editorial', status='editorial',
                           provenance_detail='editor')
        self.assertEqual(self.codes(quality.check_invalid_hadith_collection_references),
                         ['inconsistent_collection', 'unknown_collection', 'unknown_collection'])

    def test_missing_translation_attribution(self):
        dataset = make_dataset()
        verse = make_verse(dataset)
        QuranTranslation.objects.create(dataset=dataset, verse=verse, language='en', translator='', text='synthetic',
                                        source_url='https://example.org', license='CC-BY-4.0')
        hadith = HadithRecord.objects.create(
            dataset=dataset, collection=HadithCollection.objects.create(slug='c'), hadith_number='1',
            text_ar=SYNTHETIC, text_search=SYNTHETIC, content_hash='x',
        )
        HadithTranslation.objects.create(dataset=dataset, record=hadith, language='en', text='synthetic')
        issues = quality.check_translation_attribution()['issues']
        self.assertEqual([i['code'] for i in issues], ['missing_translation_attribution'] * 2)

    def test_corrupted_arabic(self):
        dataset = make_dataset()
        with ingestion_context():
            make_verse(dataset, text=verse_text(1, 1) + '�')
        ArabicDictionaryEntry.objects.create(dataset=dataset, word='latin')
        refs = [i['ref'] for i in quality.check_arabic_unicode()['issues']]
        self.assertEqual(len(refs), 2)
        self.assertIn('quran:1:1', refs)

    def test_missing_provenance(self):
        make_dataset(provider='', source_url='')
        Rel.objects.create(subject_key='quran:1:1', predicate=Rel.Predicate.VERSE_REFERENCES_TOPIC,
                           object_key='topic:t', provenance='ai_inferred', status='ai_suggested_unreviewed')
        messages = [i['message'] for i in quality.check_provenance()['issues']]
        self.assertEqual(len(messages), 3)
        self.assertIn('missing provider', messages)
        self.assertIn('missing source_url', messages)

    def test_license_metadata(self):
        make_dataset(license='n/a')
        make_dataset('other', license='')
        self.assertEqual(
            [i['message'] for i in quality.check_licenses()['issues']],
            ["placeholder license 'n/a'", 'missing license'],
        )

    def test_issue_lists_are_capped_but_counted(self):
        dataset = make_dataset()
        with ingestion_context():
            for n in range(1, quality.MAX_ISSUES + 6):
                make_verse(dataset, number=n, text='latin', verse_count=quality.MAX_ISSUES + 5)
        result = quality.check_arabic_unicode()
        self.assertEqual(result['issue_count'], quality.MAX_ISSUES + 5)
        self.assertEqual(len(result['issues']), quality.MAX_ISSUES)


class IndexSyncCheckTests(ChromaMixin, QuranImportMixin, TestCase):
    def test_reports_not_checked_when_chroma_unreachable(self):
        out = StringIO()
        with patch('knowledge.quality.get_chroma_client', side_effect=ConnectionError('refused')):
            call_command('check_knowledge_quality', stdout=out)
        report = json.loads(out.getvalue())
        self.assertEqual(report['checks']['index_sync']['status'], 'not_checked')
        self.assertIn('refused', report['checks']['index_sync']['reason'])
        self.assertEqual(set(report['checks']), {
            'missing_references', 'duplicates', 'invalid_verse_references', 'invalid_hadith_collection_references',
            'missing_translation_attribution', 'corrupted_arabic_unicode', 'missing_provenance', 'license_metadata',
            'index_sync',
        })

    def test_detects_index_drift(self):
        self.import_quran()
        approve('test-quran')
        self.import_quran(identifier='unapproved')
        self.put('q_1_1', canonical_id='quran:1:1', content_hash='stale', dataset_version='test-quran@1')
        self.put('q_x', canonical_id='quran:9:9', content_hash=content_hash('x'))
        self.put('legacy')
        with patch('knowledge.quality.get_chroma_client', return_value=self.client):
            result = quality.check_index_sync()
        codes = sorted({i['code'] for i in result['issues']})
        self.assertEqual(codes, ['missing_from_index', 'stale_index_entry', 'unpublished_in_index',
                                 'untracked_index_entry'])
        self.assertEqual(result['status'], 'issues')
