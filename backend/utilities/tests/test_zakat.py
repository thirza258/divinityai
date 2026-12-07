from datetime import datetime, timezone
from decimal import Decimal as D

from django.test import SimpleTestCase

from utilities import zakat


def inputs(**overrides):
    data = {
        'currency': 'USD', 'cash': D('0'), 'savings': D('0'), 'gold_grams': D('0'), 'silver_grams': D('0'),
        'gold_price_per_gram': None, 'silver_price_per_gram': None, 'business_assets': D('0'),
        'receivables': D('0'), 'liabilities': D('0'), 'nisab_basis': 'gold',
        'nisab_gold_grams': zakat.DEFAULT_NISAB_GOLD_GRAMS, 'nisab_silver_grams': zakat.DEFAULT_NISAB_SILVER_GRAMS,
        'rate': zakat.DEFAULT_RATE, 'prices_as_of': datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
    }
    return {**data, **overrides}


class ZakatCalculationTests(SimpleTestCase):
    def test_above_nisab_includes_every_asset_and_deducts_liabilities(self):
        result = zakat.calculate(inputs(
            cash=D('1000'), savings=D('9000'), gold_grams=D('10'), gold_price_per_gram=D('100'),
            silver_grams=D('100'), silver_price_per_gram=D('1.25'), business_assets=D('500'),
            receivables=D('300'), liabilities=D('925'),
        ))
        lines = {line['key']: line['value'] for line in result['lines']}
        self.assertEqual(lines['gold'], '1000.00')
        self.assertEqual(lines['silver'], '125.00')
        self.assertEqual(result['total_assets'], '11925.00')
        self.assertEqual(result['net_wealth'], '11000.00')
        self.assertEqual(result['nisab'], {'basis': 'gold', 'grams': '85', 'price_per_gram': '100', 'value': '8500.00'})
        self.assertTrue(result['meets_nisab'])
        self.assertEqual(result['zakat_due'], '275.00')
        self.assertEqual(lines['zakat_due'], '275.00')
        self.assertEqual(result['configuration']['prices_as_of'], '2026-12-01T09:00:00+00:00')
        for key in ('methodology', 'assumptions', 'limitations', 'sources'):
            self.assertTrue(result[key])

    def test_below_nisab_is_zero_with_explanation(self):
        result = zakat.calculate(inputs(cash=D('8499.99'), gold_price_per_gram=D('100')))
        self.assertFalse(result['meets_nisab'])
        self.assertEqual(result['zakat_due'], '0.00')
        self.assertIn('below nisab', result['lines'][-1]['formula'])

    def test_exactly_nisab_is_due(self):
        result = zakat.calculate(inputs(cash=D('8500'), gold_price_per_gram=D('100')))
        self.assertTrue(result['meets_nisab'])
        self.assertEqual(result['zakat_due'], '212.50')

    def test_liabilities_can_take_wealth_below_nisab_and_never_below_zero(self):
        self.assertFalse(zakat.calculate(inputs(cash=D('9000'), liabilities=D('600'), gold_price_per_gram=D('100')))['meets_nisab'])
        result = zakat.calculate(inputs(cash=D('100'), liabilities=D('500'), gold_price_per_gram=D('100')))
        self.assertEqual(result['net_wealth'], '0.00')
        self.assertEqual(result['zakat_due'], '0.00')

    def test_silver_nisab_and_custom_weights_and_rate(self):
        result = zakat.calculate(inputs(
            cash=D('1000'), nisab_basis='silver', silver_price_per_gram=D('1'),
            nisab_silver_grams=D('612.36'), rate=D('0.02577'),
        ))
        self.assertEqual(result['nisab']['value'], '612.36')
        self.assertEqual(result['zakat_due'], '25.77')
        self.assertEqual(result['configuration']['rate'], '0.02577')
        self.assertIn('2.577%', result['lines'][-1]['formula'])

    def test_rounds_half_up_to_cents(self):
        result = zakat.calculate(inputs(cash=D('10000.30'), gold_price_per_gram=D('1')))
        self.assertEqual(result['zakat_due'], '250.01')  # 250.0075
