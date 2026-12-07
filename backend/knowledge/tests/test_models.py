from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase

from backend.settings import _database_from_url
from knowledge.keys import hadith_chapter_key, hadith_key, narrator_key, quran_key, tafsir_key, topic_key
from knowledge.models import (
    CanonicalTextChanged, DatasetVersion, HadithCollection, HadithGrading, HadithRecord, HadithTranslation,
    KnowledgeRelationship, QuranTranslation, QuranVerse, TafsirEntry, TafsirWork, ingestion_context,
)
from knowledge.tests.helpers import make_dataset, make_verse, verse_text

Rel = KnowledgeRelationship


def make_hadith(dataset, number='1', slug='synthetic-collection'):
    collection, _ = HadithCollection.objects.get_or_create(slug=slug)
    text = f'نص تجريبي حديث {number}'
    return HadithRecord.objects.create(
        dataset=dataset, collection=collection, hadith_number=number, text_ar=text, text_search=text,
        content_hash='x',
    )


class KeySchemeTests(SimpleTestCase):
    def test_formats(self):
        self.assertEqual(quran_key(2, 255), 'quran:2:255')
        self.assertEqual(quran_key('2'), 'quran:2')
        self.assertEqual(hadith_key('bukhari', 52), 'hadith:bukhari:52')
        self.assertEqual(hadith_key('bukhari'), 'hadith:bukhari')
        self.assertEqual(hadith_chapter_key('c', 2, 39), 'hadith-chapter:c:2:39')
        self.assertEqual(tafsir_key('work', 2, 255, 257), 'tafsir:work:2:255-257')
        self.assertEqual(narrator_key('src-1'), 'narrator:src-1')
        self.assertEqual(topic_key('prayer'), 'topic:prayer')

    def test_rejects_ambiguous_segments(self):
        for bad in ('', ' ', 'a b', 'a:b'):
            with self.assertRaises(ValueError):
                hadith_key('c', bad)


class DatabaseUrlTests(SimpleTestCase):
    def test_parses_postgres_url(self):
        config = _database_from_url('postgres://user%40x:p%3Aw%2Fd@db.example:6543/know?sslmode=require')
        self.assertEqual(config['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual(config['NAME'], 'know')
        self.assertEqual(config['USER'], 'user@x')
        self.assertEqual(config['PASSWORD'], 'p:w/d')
        self.assertEqual(config['HOST'], 'db.example')
        self.assertEqual(config['PORT'], '6543')
        self.assertEqual(config['OPTIONS'], {'sslmode': 'require'})

    def test_rejects_other_schemes(self):
        with self.assertRaises(ValueError):
            _database_from_url('mysql://u:p@h/db')


class ImmutabilityTests(TestCase):
    def setUp(self):
        self.dataset = make_dataset()
        self.verse = make_verse(self.dataset)

    def test_save_with_changed_text_raises(self):
        self.verse.text_uthmani = verse_text(9, 9)
        with self.assertRaises(CanonicalTextChanged):
            self.verse.save()
        self.verse.refresh_from_db()
        self.assertEqual(self.verse.text_uthmani, verse_text(1, 1))

    def test_non_canonical_fields_stay_editable(self):
        self.verse.page = 7
        self.verse.text_search = 'recomputed'
        self.verse.save()
        self.verse.refresh_from_db()
        self.assertEqual(self.verse.page, 7)

    def test_queryset_update_and_bulk_update_raise(self):
        with self.assertRaises(CanonicalTextChanged):
            QuranVerse.objects.filter(pk=self.verse.pk).update(text_uthmani='x')
        self.verse.text_uthmani = 'x'
        with self.assertRaises(CanonicalTextChanged):
            QuranVerse.objects.bulk_update([self.verse], ['text_uthmani'])
        with self.assertRaises(CanonicalTextChanged):
            QuranVerse.objects.bulk_create(
                [self.verse], update_conflicts=True, update_fields=['text_uthmani'],
                unique_fields=['dataset', 'surah', 'number'],
            )

    def test_ingestion_context_allows_change(self):
        with ingestion_context():
            QuranVerse.objects.filter(pk=self.verse.pk).update(text_uthmani=verse_text(1, 1, 'fixed '))
        self.verse.refresh_from_db()
        self.assertEqual(self.verse.text_uthmani, verse_text(1, 1, 'fixed '))
        self.verse.text_uthmani = 'again'
        with self.assertRaises(CanonicalTextChanged):
            self.verse.save()

    def test_other_canonical_texts_are_guarded(self):
        hadith = make_hadith(self.dataset)
        translation = QuranTranslation.objects.create(
            dataset=self.dataset, verse=self.verse, language='en', translator='Test', text='synthetic translation',
        )
        hadith_translation = HadithTranslation.objects.create(
            dataset=self.dataset, record=hadith, language='en', text='synthetic hadith translation',
        )
        work = TafsirWork.objects.create(dataset=self.dataset, slug='w', title='t', author='a', language='en')
        entry = TafsirEntry.objects.create(
            dataset=self.dataset, work=work, surah=1, verse_start=1, verse_end=1, text_original='synthetic tafsir',
        )
        for obj, field in (
            (hadith, 'text_ar'), (hadith, 'isnad'), (translation, 'text'),
            (hadith_translation, 'text'), (entry, 'text_original'), (entry, 'text_translation'),
        ):
            with self.subTest(model=type(obj).__name__, field=field):
                setattr(obj, field, 'changed')
                with self.assertRaises(CanonicalTextChanged):
                    obj.save()
                obj.refresh_from_db()


class UniquenessTests(TestCase):
    def test_verse_unique_per_dataset(self):
        dataset = make_dataset()
        make_verse(dataset)
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_verse(dataset)
        make_verse(make_dataset(version='2'))  # same verse, new version: allowed
        self.assertEqual(QuranVerse.objects.count(), 2)

    def test_translations_never_overwrite_each_other(self):
        quran = make_dataset()
        verse = make_verse(quran)
        first, second = make_dataset('trans-a'), make_dataset('trans-b')
        QuranTranslation.objects.create(dataset=first, verse=verse, language='en', translator='A', text='a')
        with self.assertRaises(IntegrityError), transaction.atomic():
            QuranTranslation.objects.create(dataset=first, verse=verse, language='en', translator='B', text='b')
        QuranTranslation.objects.create(dataset=second, verse=verse, language='en', translator='B', text='b')
        self.assertEqual(sorted(verse.translations.values_list('text', flat=True)), ['a', 'b'])

    def test_dataset_identifier_version_unique(self):
        make_dataset()
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_dataset()

    def test_grading_requires_authority(self):
        dataset = make_dataset()
        hadith = make_hadith(dataset)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HadithGrading.objects.create(dataset=dataset, record=hadith, grade='synthetic-grade', grading_authority='')

    def test_cannot_approve_unless_ingested(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_dataset(ingested=False, approved=True)


class RelationshipProvenanceTests(TestCase):
    def setUp(self):
        self.dataset = make_dataset()

    def edge(self, provenance, status, dataset=None, predicate=Rel.Predicate.VERSE_REFERENCES_TOPIC):
        return Rel.objects.create(
            subject_key='quran:1:1', predicate=predicate, object_key='topic:test',
            provenance=provenance, status=status, dataset=dataset, provenance_detail='test',
        )

    def test_ai_inferred_can_never_be_established(self):
        for status in (Rel.Status.ESTABLISHED, Rel.Status.EDITORIAL):
            with self.subTest(status=status), self.assertRaises(IntegrityError), transaction.atomic():
                self.edge(Rel.Provenance.AI_INFERRED, status, dataset=self.dataset)
        edge = self.edge(Rel.Provenance.AI_INFERRED, Rel.Status.AI_SUGGESTED_UNREVIEWED)
        edge.status = Rel.Status.ESTABLISHED
        with self.assertRaises(IntegrityError), transaction.atomic():
            edge.save()

    def test_allowed_combinations(self):
        self.edge(Rel.Provenance.SOURCE, Rel.Status.ESTABLISHED, dataset=self.dataset)
        self.edge(Rel.Provenance.EDITORIAL, Rel.Status.EDITORIAL)
        self.edge(Rel.Provenance.AI_INFERRED, Rel.Status.AI_SUGGESTED_UNREVIEWED)
        self.assertEqual(Rel.objects.count(), 3)

    def test_source_requires_dataset_and_editorial_cannot_be_established(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.edge(Rel.Provenance.SOURCE, Rel.Status.ESTABLISHED)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.edge(Rel.Provenance.EDITORIAL, Rel.Status.ESTABLISHED)

    def test_unknown_predicate_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.edge(Rel.Provenance.EDITORIAL, Rel.Status.EDITORIAL, predicate='made_up')

    def test_source_and_ai_edges_are_distinguishable_both_directions(self):
        self.edge(Rel.Provenance.SOURCE, Rel.Status.ESTABLISHED, dataset=self.dataset)
        self.edge(Rel.Provenance.AI_INFERRED, Rel.Status.AI_SUGGESTED_UNREVIEWED)
        about_verse = Rel.objects.filter(subject_key='quran:1:1')
        about_topic = Rel.objects.filter(object_key='topic:test')
        self.assertEqual(about_verse.count(), 2)
        self.assertEqual(about_topic.count(), 2)
        self.assertEqual(
            list(about_topic.filter(status=Rel.Status.ESTABLISHED).values_list('provenance', flat=True)),
            [Rel.Provenance.SOURCE],
        )
        self.assertEqual(about_verse.filter(provenance=Rel.Provenance.AI_INFERRED).count(), 1)


class PublicationGatingTests(TestCase):
    def test_published_excludes_unapproved_datasets(self):
        approved, pending = make_dataset('a', approved=True), make_dataset('b')
        make_verse(approved)
        make_verse(pending)
        self.assertEqual(list(QuranVerse.objects.published().values_list('dataset', flat=True)), [approved.pk])
        self.assertEqual(list(DatasetVersion.objects.published()), [approved])

    def test_children_require_parent_dataset_approval(self):
        unapproved_quran = make_dataset('quran')
        approved_translation = make_dataset('translation', approved=True)
        verse = make_verse(unapproved_quran)
        QuranTranslation.objects.create(
            dataset=approved_translation, verse=verse, language='en', translator='T', text='synthetic',
        )
        self.assertFalse(QuranTranslation.objects.published().exists())
        unapproved_quran.status = DatasetVersion.Status.INGESTED
        unapproved_quran.publication_approved = True
        unapproved_quran.save()
        self.assertTrue(QuranTranslation.objects.published().exists())

    def test_grading_requires_record_dataset_approval(self):
        hadith_dataset, grading_dataset = make_dataset('hadith'), make_dataset('grades', approved=True)
        hadith = make_hadith(hadith_dataset)
        HadithGrading.objects.create(
            dataset=grading_dataset, record=hadith, grade='synthetic-grade', grading_authority='Synthetic authority',
        )
        self.assertFalse(HadithGrading.objects.published().exists())
