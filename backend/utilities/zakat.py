"""Zakat on wealth — an educational calculation aid, not a ruling.

This module is the single source of truth for the zakat arithmetic: the API
calculates with it and saved history is recalculated with it, never taken
from the client. Inputs are validated Decimal values
(see ``serializers.ZakatInputSerializer``); all amounts share one currency.
"""

from decimal import ROUND_HALF_UP, Decimal

DEFAULT_NISAB_GOLD_GRAMS = Decimal('85')
DEFAULT_NISAB_SILVER_GRAMS = Decimal('595')
DEFAULT_RATE = Decimal('0.025')
CENT = Decimal('0.01')

METHODOLOGY = (
    'Zakatable wealth = cash + savings + gold value + silver value + business assets '
    '+ receivables, less deductible liabilities due now. Metal value = weight in grams '
    '× the price per gram you entered. Nisab = the nisab weight of the selected metal '
    '× its price per gram. If net zakatable wealth is at or above nisab, zakat due = '
    'net zakatable wealth × the rate; otherwise nothing is due.'
)
ASSUMPTIONS = [
    'Your net zakatable wealth has stayed at or above nisab for one full lunar year (hawl).',
    'Gold and silver weights are of the pure metal; adjust alloyed jewellery by its purity.',
    'Receivables include only debts owed to you that you expect to be repaid.',
    'Liabilities include only debts due now (for example this month’s instalment), '
    'not the full balance of long-term loans — scholars differ on this.',
    'The 2.5% rate applies to a lunar year; some scholars use about 2.577% for a solar year.',
]
LIMITATIONS = [
    'Educational aid only. It is not a fatwa; consult a qualified scholar for your situation.',
    'Scholars differ on personal-use jewellery, debts, retirement funds, shares and '
    'other assets. Enter only what you have been advised is zakatable.',
    'Metal prices are entered by you and are not checked; the result is only as current '
    'as the prices and their timestamp.',
    'Livestock, crops, minerals and zakat al-fitr are not covered.',
]
SOURCES = [
    'Nisab of 20 dinars of gold and 200 dirhams of silver, with 5 dirhams due on 200 '
    '(2.5%): Sunan Abi Dawud 1573.',
    'Gram equivalents of 85 g gold and 595 g silver are commonly cited contemporary '
    'conversions (for example Yusuf al-Qaradawi, Fiqh al-Zakah); others use 87.48 g and '
    '612.36 g. Both weights are configurable.',
]


def _money(value):
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def calculate(data):
    """Return the zakat result with every input and intermediate value."""
    gold_price = data.get('gold_price_per_gram') or Decimal('0')
    silver_price = data.get('silver_price_per_gram') or Decimal('0')
    gold_value = data['gold_grams'] * gold_price
    silver_value = data['silver_grams'] * silver_price
    assets = [
        ('cash', 'Cash on hand', data['cash'], None),
        ('savings', 'Savings and bank balances', data['savings'], None),
        ('gold', 'Gold', gold_value, f"{data['gold_grams']} g × {gold_price} per g"),
        ('silver', 'Silver', silver_value, f"{data['silver_grams']} g × {silver_price} per g"),
        ('business_assets', 'Business assets (stock at market value)', data['business_assets'], None),
        ('receivables', 'Receivables expected to be repaid', data['receivables'], None),
    ]
    total_assets = sum((value for _key, _label, value, _formula in assets), Decimal('0'))
    net_wealth = max(total_assets - data['liabilities'], Decimal('0'))

    basis = data['nisab_basis']
    nisab_grams = data[f'nisab_{basis}_grams']
    nisab_price = gold_price if basis == 'gold' else silver_price
    nisab_value = nisab_grams * nisab_price
    meets_nisab = net_wealth >= nisab_value
    zakat_due = net_wealth * data['rate'] if meets_nisab else Decimal('0')
    rate_percent = f"{(data['rate'] * 100).normalize():f}%"

    lines = [
        {'key': key, 'label': label, 'value': _money(value), 'formula': formula}
        for key, label, value, formula in assets
    ]
    lines += [
        {'key': 'total_assets', 'label': 'Total zakatable assets', 'value': _money(total_assets),
         'formula': 'Sum of the lines above'},
        {'key': 'liabilities', 'label': 'Less deductible liabilities', 'value': _money(data['liabilities']),
         'formula': None},
        {'key': 'net_wealth', 'label': 'Net zakatable wealth', 'value': _money(net_wealth),
         'formula': 'Total assets − liabilities (not below zero)'},
        {'key': 'nisab', 'label': f'Nisab ({basis})', 'value': _money(nisab_value),
         'formula': f'{nisab_grams} g × {nisab_price} per g'},
        {'key': 'zakat_due', 'label': 'Zakat due', 'value': _money(zakat_due),
         'formula': f'{_money(net_wealth)} × {rate_percent}' if meets_nisab
         else 'Net wealth is below nisab, so no zakat is due'},
    ]
    return {
        'currency': data['currency'],
        'lines': lines,
        'total_assets': _money(total_assets),
        'net_wealth': _money(net_wealth),
        'nisab': {'basis': basis, 'grams': str(nisab_grams), 'price_per_gram': str(nisab_price),
                  'value': _money(nisab_value)},
        'meets_nisab': meets_nisab,
        'zakat_due': _money(zakat_due),
        'configuration': {
            'nisab_basis': basis,
            'nisab_gold_grams': str(data['nisab_gold_grams']),
            'nisab_silver_grams': str(data['nisab_silver_grams']),
            'rate': str(data['rate']),
            'currency': data['currency'],
            'prices_as_of': data['prices_as_of'].isoformat() if data.get('prices_as_of') else None,
        },
        'methodology': METHODOLOGY,
        'assumptions': ASSUMPTIONS,
        'limitations': LIMITATIONS,
        'sources': SOURCES,
    }
