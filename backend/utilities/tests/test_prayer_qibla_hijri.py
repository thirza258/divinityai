from datetime import date, datetime, timedelta

from django.test import SimpleTestCase, TestCase

from utilities import hijri, prayer, qibla


class PrayerCalculationTests(SimpleTestCase):
    def test_equator_equinox_times_are_in_expected_ranges(self):
        result = prayer.calculate(
            date(2026, 3, 20), latitude=0, longitude=0, timezone_name='UTC', method='mwl',
        )
        self.assertEqual(result['timezone'], 'UTC')
        hours = {key: int(value.split(':')[0]) + int(value.split(':')[1]) / 60
                 for key, value in result['times'].items() if value}
        self.assertAlmostEqual(hours['dhuhr'], 12.1, delta=0.5)
        self.assertAlmostEqual(hours['sunrise'], 6.0, delta=0.5)
        self.assertAlmostEqual(hours['maghrib'], 18.1, delta=0.5)
        self.assertLess(hours['fajr'], hours['sunrise'])
        self.assertLess(hours['maghrib'], hours['isha'])

    def test_makkah_method_isha_is_ninety_minutes_after_maghrib(self):
        result = prayer.calculate(
            date(2026, 6, 21), latitude=21.4225, longitude=39.8262,
            timezone_name='Asia/Riyadh', method='makkah',
        )
        maghrib = datetime.fromisoformat(result['times_iso']['maghrib'])
        isha = datetime.fromisoformat(result['times_iso']['isha'])
        self.assertEqual((isha - maghrib), timedelta(minutes=90))

    def test_hanafi_asr_is_later_than_standard(self):
        standard = prayer.calculate(
            date(2026, 6, 21), latitude=51.5074, longitude=-0.1278,
            timezone_name='Europe/London', school='standard',
        )
        hanafi = prayer.calculate(
            date(2026, 6, 21), latitude=51.5074, longitude=-0.1278,
            timezone_name='Europe/London', school='hanafi',
        )
        self.assertGreater(hanafi['times']['asr'], standard['times']['asr'])

    def test_high_latitude_polar_day_is_reported_not_guessed(self):
        result = prayer.calculate(
            date(2026, 6, 21), latitude=69.6492, longitude=18.9553,
            timezone_name='Europe/Oslo', method='mwl', high_latitude='middle_of_night',
        )
        self.assertIsNone(result['times']['sunrise'])
        self.assertTrue(any('does not rise or set' in warning for warning in result['warnings']))
        self.assertEqual(result['method']['high_latitude_rule'], 'middle_of_night')

    def test_method_and_timezone_are_explicit(self):
        result = prayer.calculate(
            date(2026, 1, 15), latitude=-6.2088, longitude=106.8456,
            timezone_name='Asia/Jakarta', method=3, school='standard',
        )
        self.assertEqual(result['method']['key'], 'mwl')
        self.assertEqual(result['method']['asr_school'], 'standard')
        self.assertEqual(result['timezone'], 'Asia/Jakarta')
        self.assertEqual(result['method']['fajr_angle'], 18.0)
        self.assertEqual(result['method']['isha_angle'], 17.0)

    def test_invalid_method_and_high_latitude_are_rejected(self):
        with self.assertRaises(prayer.CalculationError):
            prayer.calculate(date(2026, 1, 1), latitude=0, longitude=0, method='not-a-method')
        with self.assertRaises(prayer.CalculationError):
            prayer.calculate(date(2026, 1, 1), latitude=0, longitude=0, high_latitude='made-up')
        with self.assertRaises(prayer.CalculationError):
            prayer.calculate(date(2026, 1, 1), latitude=0, longitude=0, method='custom')

    def test_month_returns_every_day(self):
        result = prayer.calculate_month(
            2026, 1, latitude=-6.2088, longitude=106.8456,
            timezone_name='Asia/Jakarta', method='mwl',
        )
        self.assertEqual(len(result['days']), 31)
        self.assertEqual(result['days'][0]['date'], '2026-01-01')
        self.assertEqual(result['days'][-1]['date'], '2026-01-31')


class QiblaTests(SimpleTestCase):
    def test_known_bearings(self):
        jakarta = qibla.calculate(-6.2088, 106.8456)
        london = qibla.calculate(51.5074, -0.1278)
        new_york = qibla.calculate(40.7128, -74.0060)
        self.assertAlmostEqual(jakarta['qibla']['bearing_degrees'], 295.1, delta=1.5)
        self.assertAlmostEqual(london['qibla']['bearing_degrees'], 119.0, delta=1.5)
        self.assertAlmostEqual(new_york['qibla']['bearing_degrees'], 58.5, delta=1.5)
        self.assertGreater(jakarta['qibla']['distance_km'], 7000)
        self.assertLess(jakarta['qibla']['distance_km'], 9000)

    def test_invalid_coordinates_are_rejected(self):
        with self.assertRaises(ValueError):
            qibla.calculate(91, 0)
        with self.assertRaises(ValueError):
            qibla.calculate(0, 181)


class HijriTests(SimpleTestCase):
    def test_tabular_epoch_and_round_trip(self):
        epoch, method = hijri.hijri_to_gregorian(1, 1, 1, convention='islamic-civil')
        self.assertEqual(epoch, date(622, 7, 16))
        self.assertIn('tabular', method)
        for offset in range(0, 400, 37):
            original = date(2020, 1, 1) + timedelta(days=offset)
            year, month, day, _method = hijri.gregorian_to_hijri(original, 'islamic-civil')
            converted, _method = hijri.hijri_to_gregorian(year, month, day, 'islamic-civil')
            self.assertEqual(converted, original)

    def test_adjustment_shifts_the_hijri_date(self):
        base = hijri.gregorian_to_hijri(date(2026, 12, 7), 'islamic-civil', 0)
        shifted = hijri.gregorian_to_hijri(date(2026, 12, 8), 'islamic-civil', 0)
        adjusted = hijri.gregorian_to_hijri(date(2026, 12, 7), 'islamic-civil', 1)
        self.assertEqual(adjusted[:3], shifted[:3])
        self.assertNotEqual(base[:3], adjusted[:3])

    def test_month_view_is_consistent(self):
        month = hijri.month_view(1447, 9, convention='islamic-civil')
        self.assertIn(month['day_count'], (29, 30))
        self.assertEqual(len(month['days']), month['day_count'])
        for entry in month['days']:
            value = date.fromisoformat(entry['gregorian'])
            year, month_number, day, _method = hijri.gregorian_to_hijri(value, 'islamic-civil')
            self.assertEqual((year, month_number, day), (1447, 9, entry['hijri_day']))

    def test_invalid_month_and_adjustment_are_rejected(self):
        with self.assertRaises(hijri.ConversionError):
            hijri.hijri_to_gregorian(1447, 13, 1)
        with self.assertRaises(hijri.ConversionError):
            hijri.gregorian_to_hijri(date(2026, 1, 1), adjustment=3)
        with self.assertRaises(hijri.ConversionError):
            hijri.gregorian_to_hijri(date(2026, 1, 1), convention='unknown')


class UtilityAPITests(TestCase):
    def test_prayer_times_endpoint(self):
        response = self.client.get('/api/v1/utilities/prayer-times', {
            'date': '2026-03-20', 'latitude': 0, 'longitude': 0,
            'timezone': 'UTC', 'method': 'mwl',
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn('fajr', body['times'])
        self.assertEqual(body['method']['key'], 'mwl')

    def test_prayer_times_invalid_location(self):
        response = self.client.get('/api/v1/utilities/prayer-times', {
            'latitude': 120, 'longitude': 0,
        })
        self.assertEqual(response.status_code, 400)

    def test_qibla_endpoint(self):
        response = self.client.get('/api/v1/utilities/qibla', {
            'latitude': -6.2088, 'longitude': 106.8456,
        })
        self.assertEqual(response.status_code, 200)
        self.assertAlmostEqual(response.json()['qibla']['bearing_degrees'], 295.1, delta=1.5)

    def test_hijri_endpoints(self):
        response = self.client.get('/api/v1/utilities/hijri', {
            'date': '2026-12-07', 'convention': 'islamic-civil',
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn('month_name', body['hijri'])
        self.assertTrue(body['calculated'])
        self.assertIn('note', body)

        converted = self.client.get('/api/v1/utilities/hijri/convert', {
            'direction': 'h2g', 'year': 1447, 'month': 9, 'day': 1,
            'convention': 'islamic-civil',
        })
        self.assertEqual(converted.status_code, 200)
        self.assertIn('gregorian', converted.json())

        month = self.client.get('/api/v1/utilities/hijri/month', {
            'year': 1447, 'month': 9, 'convention': 'islamic-civil',
        })
        self.assertEqual(month.status_code, 200)
        self.assertEqual(len(month.json()['days']), month.json()['day_count'])

    def test_config_documents_calculation_methods(self):
        response = self.client.get('/api/v1/utilities/config')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(any(item['key'] == 'mwl' for item in body['prayer']['methods']))
        self.assertEqual(len(body['hijri']['conventions']), 2)
        self.assertIn('inheritance', body)