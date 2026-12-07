from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from knowledge.models import DatasetVersion
from knowledge.tests.helpers import make_dataset, make_verse


class DatasetApiTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.staff = users.create_user('staff@example.org', password='pw-staff-123', is_staff=True)
        self.user = users.create_user('user@example.org', password='pw-user-123')
        self.dataset = make_dataset(validation_report={'valid': True, 'errors': [], 'stats': {'verses': 5}})

    def test_anonymous_and_regular_users_are_denied(self):
        for url in ('/api/v1/knowledge/datasets/', f'/api/v1/knowledge/datasets/{self.dataset.pk}/'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.client.force_login(self.user)
                self.assertEqual(self.client.get(url).status_code, 403)
                self.client.logout()

    def test_staff_can_list_and_read_detail(self):
        self.client.force_login(self.staff)
        listing = self.client.get('/api/v1/knowledge/datasets/').json()
        self.assertEqual([d['identifier'] for d in listing], ['synthetic'])
        self.assertNotIn('validation_report', listing[0])
        detail = self.client.get(f'/api/v1/knowledge/datasets/{self.dataset.pk}/').json()
        self.assertEqual(detail['validation_report']['stats'], {'verses': 5})
        self.assertEqual(detail['status'], 'ingested')
        self.assertFalse(detail['publication_approved'])
        self.assertEqual(self.client.get('/api/v1/knowledge/datasets/999999/').status_code, 404)

    def test_api_is_read_only(self):
        self.client.force_login(self.staff)
        response = self.client.post('/api/v1/knowledge/datasets/', {'identifier': 'x'})
        self.assertEqual(response.status_code, 405)


class DatasetAdminTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('admin@example.org', 'admin@example.org', 'pw-admin-123')
        self.client.force_login(self.admin)

    def run_action(self, action, *datasets):
        return self.client.post(reverse('admin:knowledge_datasetversion_changelist'), {
            'action': action, '_selected_action': [d.pk for d in datasets],
        })

    def test_approve_records_who_and_when(self):
        ingested, pending = make_dataset(), make_dataset('pending', ingested=False)
        self.run_action('approve_for_publication', ingested, pending)
        ingested.refresh_from_db()
        pending.refresh_from_db()
        self.assertTrue(ingested.publication_approved)
        self.assertEqual(ingested.approved_by, self.admin)
        self.assertIsNotNone(ingested.approved_at)
        self.assertFalse(pending.publication_approved)

    def test_revoke(self):
        dataset = make_dataset(approved=True)
        self.run_action('revoke_publication', dataset)
        dataset.refresh_from_db()
        self.assertFalse(dataset.publication_approved)
        self.assertIsNone(dataset.approved_at)

    def test_dataset_page_shows_validation_report(self):
        dataset = make_dataset(validation_report={'valid': False, 'error_count': 1, 'warning_count': 0,
                                                  'errors': [{'code': 'missing_verse', 'ref': 'quran:1:2'}]})
        page = self.client.get(reverse('admin:knowledge_datasetversion_change', args=[dataset.pk])).content.decode()
        self.assertIn('missing_verse', page)
        self.assertIn('1 error(s), 0 warning(s)', page)

    def test_source_records_are_view_only(self):
        verse = make_verse(make_dataset())
        url = reverse('admin:knowledge_quranverse_change', args=[verse.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {'text_uthmani': 'changed'})
        verse.refresh_from_db()
        self.assertNotEqual(verse.text_uthmani, 'changed')
        self.assertEqual(self.client.get(reverse('admin:knowledge_quranverse_add')).status_code, 403)

    def test_non_staff_cannot_use_admin(self):
        user = get_user_model().objects.create_user('plain@example.org', password='pw-plain-123')
        self.client.force_login(user)
        dataset = make_dataset()
        self.run_action('approve_for_publication', dataset)
        self.assertFalse(DatasetVersion.objects.get(pk=dataset.pk).publication_approved)
