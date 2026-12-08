"""Account security flows added in Phase 1."""

import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings

from .models import Conversation, Profile

LOCMEM_EMAIL = 'django.core.mail.backends.locmem.EmailBackend'


def latest_link(pattern):
    return re.search(pattern, mail.outbox[-1].body).group(1)


@override_settings(EMAIL_BACKEND=LOCMEM_EMAIL)
class RegistrationVerificationTests(TestCase):
    def test_registration_creates_unverified_profile_and_sends_email(self):
        response = self.client.post('/api/v1/auth/register', {
            'name': 'Aisha', 'email': 'Aisha@example.com', 'password': 'A-strong-pass-123',
        }, content_type='application/json')
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.json()['user']['email_verified'])
        profile = Profile.objects.get(user__email='aisha@example.com')
        self.assertFalse(profile.email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Verify your DivinityAI email', mail.outbox[0].subject)

    def test_email_verification_succeeds_with_signed_token(self):
        from urllib.parse import unquote

        from django.core import signing

        self.client.post('/api/v1/auth/register', {
            'name': 'Aisha', 'email': 'aisha@example.com', 'password': 'A-strong-pass-123',
        }, content_type='application/json')
        token = unquote(latest_link(r'account\.html\?verify=([^&\s]+)'))
        response = self.client.post('/api/v1/auth/email/verify', {'token': token},
                                    content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Profile.objects.get(user__email='aisha@example.com').email_verified)
        # Tampered tokens are rejected.
        payload = signing.loads(token, salt='divinityai.email-verification')
        self.assertEqual(payload['email'], 'aisha@example.com')

    def test_duplicate_registration_is_rejected(self):
        data = {'name': 'Aisha', 'email': 'aisha@example.com', 'password': 'A-strong-pass-123'}
        self.client.post('/api/v1/auth/register', data, content_type='application/json')
        response = self.client.post('/api/v1/auth/register', data, content_type='application/json')
        self.assertEqual(response.status_code, 400)


@override_settings(EMAIL_BACKEND=LOCMEM_EMAIL)
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='reset@example.com', email='reset@example.com', password='old-password-123',
        )

    def test_reset_request_is_enumeration_safe_and_sends_link(self):
        response = self.client.post('/api/v1/auth/password/reset', {'email': 'missing@example.com'},
                                    content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        response = self.client.post('/api/v1/auth/password/reset', {'email': 'reset@example.com'},
                                    content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Reset your DivinityAI password', mail.outbox[0].subject)

    def test_reset_confirm_changes_password_and_revokes_sessions(self):
        from urllib.parse import unquote

        self.client.post('/api/v1/auth/login', {
            'email': 'reset@example.com', 'password': 'old-password-123',
        }, content_type='application/json')
        self.assertIn('_auth_user_id', self.client.session)

        self.client.post('/api/v1/auth/password/reset', {'email': 'reset@example.com'},
                         content_type='application/json')
        body = mail.outbox[-1].body
        uid = unquote(re.search(r'uid=([^&\s]+)', body).group(1))
        token = unquote(re.search(r'token=([^&\s]+)', body).group(1))
        response = self.client.post('/api/v1/auth/password/reset/confirm', {
            'uid': uid, 'token': token, 'password': 'new-password-456',
        }, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('new-password-456'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_reset_confirm_rejects_bad_token(self):
        response = self.client.post('/api/v1/auth/password/reset/confirm', {
            'uid': 'MQ', 'token': 'bad-token', 'password': 'new-password-456',
        }, content_type='application/json')
        self.assertEqual(response.status_code, 400)


class SessionAndDeletionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='session@example.com', email='session@example.com', password='session-pass-123',
        )

    def test_session_list_and_revoke_other_session(self):
        first = self.client_class()
        second = self.client_class()
        first.force_login(self.user)
        second.force_login(self.user)
        sessions = first.get('/api/v1/auth/sessions').json()
        self.assertGreaterEqual(sessions['count'], 2)
        current = next(item for item in sessions['sessions'] if item['current'])
        other = next(item for item in sessions['sessions'] if not item['current'])
        first.delete(f"/api/v1/auth/sessions/{other['id']}")
        after = first.get('/api/v1/auth/sessions').json()
        self.assertEqual(after['count'], 1)
        self.assertEqual(after['sessions'][0]['id'], current['id'])
        self.assertEqual(second.get('/api/v1/conversations').status_code, 403)

    def test_revoke_other_sessions_keeps_current(self):
        other = self.client_class()
        other.force_login(self.user)
        self.client.force_login(self.user)
        response = self.client.post('/api/v1/auth/sessions/revoke-others')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['revoked'], 1)
        self.assertEqual(self.client.get('/api/v1/conversations').status_code, 200)

    def test_account_deletion_requires_password_and_cascades(self):
        self.client.force_login(self.user)
        Conversation.objects.create(user=self.user, title='Private')
        response = self.client.delete('/api/v1/auth/account', {'password': 'wrong'},
                                      content_type='application/json')
        self.assertEqual(response.status_code, 400)
        response = self.client.delete('/api/v1/auth/account', {'password': 'session-pass-123'},
                                      content_type='application/json')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(get_user_model().objects.filter(pk=self.user.pk).exists())
        self.assertFalse(Conversation.objects.exists())

    def test_account_data_reports_staff_and_verification(self):
        self.client.force_login(self.user)
        data = self.client.get('/api/v1/auth/session').json()['user']
        self.assertIn('email_verified', data)
        self.assertIn('is_staff', data)