"""
Private library API.  Knowledge data is synthetic and imported through the
real import commands (see ``knowledge.tests.helpers``).
"""

import csv
import io
import json

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from knowledge.tests.helpers import SYNTHETIC, ExplorerImportMixin, approve

from .models import Bookmark, BookmarkCollection, ReadingProgress
from .views import csv_cell

BOOKMARK_FIELDS = {'id', 'target_key', 'kind', 'collection', 'note', 'label', 'created_at', 'updated_at'}


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class LibraryTestCase(ExplorerImportMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.import_quran()
        self.import_hadith({'hadiths': [{'hadith_number': '1', 'text_ar': f'{SYNTHETIC} حديث'}]})
        self.import_hadith({'hadiths': [{'hadith_number': '1', 'text_ar': f'{SYNTHETIC} حديث'}]},
                           identifier='hidden-hadith', collection='hidden-collection')
        self.import_tafsir([{'surah': 1, 'verse_start': 1, 'verse_end': 3, 'text_original': f'{SYNTHETIC} تفسير'}])
        for identifier in ('test-quran', 'test-hadith', 'test-tafsir'):
            approve(identifier)
        users = get_user_model().objects
        self.alice = users.create_user('alice@example.org', password='pw-alice-123')
        self.bob = users.create_user('bob@example.org', password='pw-bob-123')
        self.client = APIClient()
        self.client.force_login(self.alice)

    def bookmark(self, key='quran:1:2', **extra):
        return self.client.post('/api/v1/library/bookmarks/', {'target_key': key, **extra}, format='json')

    def as_bob(self):
        client = APIClient()
        client.force_login(self.bob)
        return client


class AuthTests(LibraryTestCase):
    def test_anonymous_is_denied(self):
        anonymous = APIClient()
        for method, url in (
            ('get', '/api/v1/library/collections/'), ('post', '/api/v1/library/collections/'),
            ('patch', '/api/v1/library/collections/1/'), ('delete', '/api/v1/library/collections/1/'),
            ('get', '/api/v1/library/bookmarks/'), ('post', '/api/v1/library/bookmarks/'),
            ('patch', '/api/v1/library/bookmarks/1/'), ('delete', '/api/v1/library/bookmarks/1/'),
            ('get', '/api/v1/library/bookmarks/export/'), ('get', '/api/v1/library/bookmarks/export/?format=csv'),
            ('get', '/api/v1/library/progress/'), ('put', '/api/v1/library/progress/quran/'),
        ):
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(anonymous, method)(url).status_code, 403)

    def test_csrf_is_enforced_for_sessions(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.alice)
        self.assertEqual(client.post('/api/v1/library/collections/', {'name': 'x'}, format='json').status_code, 403)

    def test_responses_are_not_cached(self):
        self.assertIn('no-store', self.client.get('/api/v1/library/bookmarks/')['Cache-Control'])


class CollectionTests(LibraryTestCase):
    def test_crud_and_ownership(self):
        response = self.client.post('/api/v1/library/collections/', {'name': 'Synthetic', 'description': 'd'},
                                    format='json')
        self.assertEqual(response.status_code, 201)
        created = response.json()
        self.assertEqual(set(created), {'id', 'name', 'description', 'created_at'})
        url = f"/api/v1/library/collections/{created['id']}/"
        self.assertEqual(self.client.get('/api/v1/library/collections/').json()['results'], [created])

        bob = self.as_bob()
        self.assertEqual(bob.get('/api/v1/library/collections/').json()['results'], [])
        self.assertEqual(bob.patch(url, {'name': 'stolen'}, format='json').status_code, 404)
        self.assertEqual(bob.delete(url).status_code, 404)

        self.assertEqual(self.client.patch(url, {'name': 'Renamed'}, format='json').json()['name'], 'Renamed')
        self.assertEqual(self.client.post('/api/v1/library/collections/', {}, format='json').status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(BookmarkCollection.objects.exists())

    def test_deleting_collection_keeps_bookmarks(self):
        collection = BookmarkCollection.objects.create(user=self.alice, name='c')
        bookmark_id = self.bookmark(collection=collection.pk).json()['id']
        self.client.delete(f'/api/v1/library/collections/{collection.pk}/')
        self.assertIsNone(Bookmark.objects.get(pk=bookmark_id).collection)


class BookmarkTests(LibraryTestCase):
    def test_create_derives_kind_and_label(self):
        for key, kind, label in (
            ('quran:1:2', 'quran_verse', 'Test-One 1:2'),
            ('hadith:synthetic-collection:1', 'hadith', 'synthetic-collection 1'),
            ('tafsir:synthetic-tafsir:1:1-3', 'tafsir', 'Synthetic Tafsir 1:1-3'),
        ):
            with self.subTest(key=key):
                response = self.bookmark(key, note='synthetic note')
                self.assertEqual(response.status_code, 201)
                data = response.json()
                self.assertEqual(set(data), BOOKMARK_FIELDS)
                self.assertEqual((data['kind'], data['label'], data['note'], data['collection']),
                                 (kind, label, 'synthetic note', None))

    def test_posting_again_returns_existing(self):
        first = self.bookmark(note='first')
        again = self.bookmark(note='second')
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(again.json()['id'], first.json()['id'])
        self.assertEqual(again.json()['note'], 'first')
        self.assertEqual(Bookmark.objects.count(), 1)
        # Another user's bookmark of the same key is separate.
        self.assertEqual(self.as_bob().post('/api/v1/library/bookmarks/', {'target_key': 'quran:1:2'},
                                            format='json').status_code, 201)

    def test_invalid_keys_are_rejected(self):
        for key in ('quran:9:9', 'quran:01:2', 'quran:1', 'quran:1:2:3', 'topic:x', 'garbage', '',
                    'hadith:hidden-collection:1', 'hadith:synthetic-collection:99', 'tafsir:synthetic-tafsir:1:1-2',
                    'tafsir:synthetic-tafsir:1:x-y', 'quran:99999999999999999999:1'):
            with self.subTest(key=key):
                response = self.bookmark(key)
                self.assertEqual(response.status_code, 400)
                self.assertIn('target_key', response.json())
        self.assertFalse(Bookmark.objects.exists())

    def test_collection_must_belong_to_user(self):
        bobs = BookmarkCollection.objects.create(user=self.bob, name='bob')
        mine = BookmarkCollection.objects.create(user=self.alice, name='mine')
        self.assertEqual(self.bookmark(collection=bobs.pk).status_code, 400)
        bookmark = self.bookmark(collection=mine.pk).json()
        self.assertEqual(bookmark['collection'], mine.pk)
        url = f"/api/v1/library/bookmarks/{bookmark['id']}/"
        self.assertEqual(self.client.patch(url, {'collection': bobs.pk}, format='json').status_code, 400)
        self.assertEqual(Bookmark.objects.get().collection, mine)

    def test_patch_and_delete_are_owner_only(self):
        bookmark = self.bookmark().json()
        url = f"/api/v1/library/bookmarks/{bookmark['id']}/"
        bob = self.as_bob()
        self.assertEqual(bob.patch(url, {'note': 'x'}, format='json').status_code, 404)
        self.assertEqual(bob.delete(url).status_code, 404)
        self.assertEqual(bob.get('/api/v1/library/bookmarks/').json()['count'], 0)
        self.assertEqual(self.client.delete('/api/v1/library/bookmarks/99999999999999999999/').status_code, 404)

        updated = self.client.patch(url, {'note': 'edited', 'target_key': 'quran:1:3', 'label': 'x'}, format='json')
        self.assertEqual(updated.status_code, 200)
        self.assertEqual((updated.json()['note'], updated.json()['target_key'], updated.json()['label']),
                         ('edited', 'quran:1:2', 'Test-One 1:2'))
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(Bookmark.objects.exists())

    def test_list_filters_and_pagination(self):
        collection = BookmarkCollection.objects.create(user=self.alice, name='c')
        self.bookmark('quran:1:1', note='alpha note')
        self.bookmark('quran:1:2', collection=collection.pk)
        self.bookmark('hadith:synthetic-collection:1')
        listing = self.client.get('/api/v1/library/bookmarks/').json()
        self.assertEqual(set(listing), {'count', 'next', 'previous', 'results'})
        self.assertEqual(listing['count'], 3)

        def keys(**params):
            return [b['target_key'] for b in self.client.get('/api/v1/library/bookmarks/', params).json()['results']]

        self.assertEqual(keys(q='ALPHA'), ['quran:1:1'])
        self.assertEqual(keys(q='synthetic-collection'), ['hadith:synthetic-collection:1'])
        self.assertEqual(sorted(keys(kind='quran_verse')), ['quran:1:1', 'quran:1:2'])
        self.assertEqual(keys(collection=collection.pk), ['quran:1:2'])
        self.assertEqual(len(keys(page_size=2)), 2)
        self.assertEqual(self.client.get('/api/v1/library/bookmarks/', {'collection': 'x'}).status_code, 400)
        self.assertEqual(keys(collection='99999999999999999999'), [])


class ExportTests(LibraryTestCase):
    def setUp(self):
        super().setUp()
        collection = BookmarkCollection.objects.create(user=self.alice, name='=Collection')
        self.bookmark('quran:1:1', note='=HYPERLINK("https://example.org")', collection=collection.pk)
        self.bookmark('quran:1:2', note='plain note')
        self.as_bob().post('/api/v1/library/bookmarks/', {'target_key': 'quran:1:3', 'note': 'bob'}, format='json')

    def test_json(self):
        response = self.client.get('/api/v1/library/bookmarks/export/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment; filename="divinityai-bookmarks.json"', response['Content-Disposition'])
        rows = json.loads(response.content)['bookmarks']
        self.assertEqual([r['target_key'] for r in rows], ['quran:1:1', 'quran:1:2'])
        self.assertEqual(set(rows[0]), {'target_key', 'kind', 'label', 'note', 'collection', 'created_at', 'updated_at'})
        self.assertEqual((rows[0]['collection'], rows[1]['collection']), ('=Collection', None))
        self.assertEqual(rows[0]['label'], 'Test-One 1:1')

    def test_csv_neutralizes_formulas(self):
        response = self.client.get('/api/v1/library/bookmarks/export/?format=csv')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        self.assertIn('filename="divinityai-bookmarks.csv"', response['Content-Disposition'])
        rows = list(csv.DictReader(io.StringIO(response.content.decode('utf-8'))))
        self.assertEqual([r['target_key'] for r in rows], ['quran:1:1', 'quran:1:2'])
        self.assertEqual(rows[0]['note'], '\'=HYPERLINK("https://example.org")')
        self.assertEqual(rows[0]['collection'], "'=Collection")
        self.assertEqual((rows[1]['note'], rows[1]['collection']), ('plain note', ''))
        for value in ('=1', '+1', '-1', '@SUM(A1)', '\t=1', '\r=1'):
            with self.subTest(value=value):
                self.assertEqual(csv_cell(value), f"'{value}")
        self.assertEqual(csv_cell('safe = text'), 'safe = text')

    def test_unknown_format(self):
        self.assertEqual(self.client.get('/api/v1/library/bookmarks/export/?format=xml').status_code, 400)


class ProgressTests(LibraryTestCase):
    def put(self, kind, key, client=None):
        return (client or self.client).put(f'/api/v1/library/progress/{kind}/', {'position_key': key}, format='json')

    def test_save_and_list_progress(self):
        response = self.put('quran', 'quran:1:2')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(set(data), {'kind', 'position_key', 'updated_at', 'percent'})
        # global_number 2 of 5 published synthetic verses
        self.assertEqual((data['position_key'], data['percent']), ('quran:1:2', 40.0))
        self.assertEqual(self.put('quran', 'quran:2:2').json()['percent'], 100.0)
        self.assertEqual(self.put('hadith', 'hadith:synthetic-collection:1').json()['percent'], None)
        self.assertEqual(ReadingProgress.objects.filter(user=self.alice).count(), 2)
        results = self.client.get('/api/v1/library/progress/').json()['results']
        self.assertEqual([(r['kind'], r['position_key']) for r in results],
                         [('hadith', 'hadith:synthetic-collection:1'), ('quran', 'quran:2:2')])
        self.assertEqual(self.as_bob().get('/api/v1/library/progress/').json()['results'], [])

    def test_invalid_positions(self):
        for kind, key in (('quran', 'hadith:synthetic-collection:1'), ('hadith', 'quran:1:1'),
                          ('quran', 'quran:9:9'), ('quran', ''), ('quran', 'tafsir:synthetic-tafsir:1:1-3')):
            with self.subTest(kind=kind, key=key):
                self.assertEqual(self.put(kind, key).status_code, 400)
        self.assertEqual(self.put('tafsir', 'tafsir:synthetic-tafsir:1:1-3').status_code, 404)
        self.assertFalse(ReadingProgress.objects.exists())
