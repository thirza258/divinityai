from django.test import TestCase, override_settings


class CoreEndpointTests(TestCase):
    def test_liveness_returns_request_id_header_and_envelope(self):
        response = self.client.get('/api/v1/health/', HTTP_X_REQUEST_ID='trace-01234567')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Request-ID'], 'trace-01234567')
        self.assertEqual(response.json()['data']['status'], 'ok')
        self.assertEqual(response.json()['meta']['request_id'], 'trace-01234567')

    def test_invalid_request_id_is_replaced(self):
        response = self.client.get('/api/v1/version/', HTTP_X_REQUEST_ID='bad id!')
        self.assertNotEqual(response['X-Request-ID'], 'bad id!')
        self.assertEqual(len(response['X-Request-ID']), 32)

    def test_readiness_checks_database(self):
        response = self.client.get('/api/v1/ready/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['data']['checks']['database'], 'ok')

    @override_settings(DEBUG=False)
    def test_api_errors_carry_request_id(self):
        response = self.client.get('/api/v1/does-not-exist/', HTTP_X_REQUEST_ID='trace-error-123')
        self.assertIn(response.status_code, (401, 403, 404))
        self.assertEqual(response['X-Request-ID'], 'trace-error-123')