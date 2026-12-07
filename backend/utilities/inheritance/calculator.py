"""Islamic inheritance (fara'id) for a deliberately narrow set of scenarios.

Educational aid only, shipped behind INHERITANCE_CALCULATOR_ENABLED (off by
default) until qualified specialists have reviewed it. Anything outside the
supported heirs or with a complicating circumstance is rejected with a
reason instead of being guessed. Shares are exact ``Fraction`` values; money
is only rounded to two decimals for display at the very end.
"""

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from math import lcm

REVIEW_STATUS = 'unreviewed — requires verification by qualified specialists'

# Canonical order of the supported heirs, with singular/plural labels.
HEIRS = {
    'husband': ('Husband', 'Husband'),
    'wife': ('Wife', 'Wives'),
    'son': ('Son', 'Sons'),
    'daughter': ('Daughter', 'Daughters'),
    'father': ('Father', 'Father'),
    'mother': ('Mother', 'Mother'),
    'full_brother': ('Full brother', 'Full brothers'),
    'full_sister': ('Full sister', 'Full sisters'),
}
MAX_COUNT = {'husband': 1, 'wife': 4, 'father': 1, 'mother': 1}

# Each must be answered explicitly; True means the case is rejected.
CIRCUMSTANCES = {
    'other_relatives': 'Other surviving relatives (grandparents, grandchildren, half-siblings, '
                       'nephews, uncles, cousins or more distant relatives) can inherit or change '
                       'shares in ways this calculator does not model.',
    'disqualified_heir': 'An heir who differs in religion from the deceased or who caused the death '
                         'needs individual review.',
    'missing_person': 'A missing heir (mafqud) requires shares to be held in reserve.',
    'unborn_child': 'An unborn child (haml) requires shares to be reserved under several assumptions.',
    'multiple_deaths': 'Relatives who died together, or an heir who died before the estate was '
                       'distributed (munasakhat), require a multi-stage calculation.',
    'intersex_heir': 'An heir whose sex is undetermined (khuntha mushkil) requires school-specific '
                     'handling.',
    'bequest_to_heir': 'A bequest to an heir is valid only with the other heirs’ consent, which this '
                       'calculator cannot assess.',
}

SUPPORTED_SCOPE = (
    'Supported heirs: husband, up to four wives, sons, daughters, father, mother, full brothers '
    'and full sisters — and no other surviving relatives. Not supported: grandparents, '
    'grandchildren, half-siblings and all other relatives, missing persons, unborn children, '
    'simultaneous or successive deaths, heirs of undetermined sex, disqualified heirs, '
    'bequests to heirs and insolvent estates.'
)
METHODOLOGY = {
    'school': 'Sunni positions shared by the Hanafi, Maliki, Shafi‘i and Hanbali schools for the '
              'supported scenarios.',
    'order': 'Funeral expenses, then debts, then bequests (capped at one-third of what remains), '
             'then the heirs.',
    'fixed_shares': 'Fixed shares (fard) follow Quran 4:11, 4:12 and 4:176.',
    'residue': 'What remains goes to the nearest male relative (asaba) — sons with daughters, '
               'then the father, then full brothers with full sisters, then full sisters with '
               'daughters — males taking twice the share of females in the same group.',
    'mother_and_siblings': 'Two or more siblings reduce the mother to one-sixth even when the '
                           'father excludes them (majority position).',
    'umariyyatan': 'With a spouse, the father and the mother and no children (and fewer than two '
                   'siblings), the mother takes one-third of what remains after the spouse '
                   '(the ‘Umariyyatan ruling, followed by the four Sunni schools).',
    'awl': 'When fixed shares add up to more than the estate, every fixed share is reduced '
           'in proportion (‘awl), following the ruling of Umar ibn al-Khattab.',
    'radd': 'When fixed shares leave a surplus and there is no residuary heir, the surplus '
            'returns to the fixed-share heirs other than a spouse, in proportion to their shares '
            '(Hanafi and Hanbali position). Classical Maliki and Shafi‘i positions give it to '
            'the public treasury; many later scholars of those schools allow radd when no '
            'properly administered treasury exists.',
}
ASSUMPTIONS = [
    'Every listed heir was alive at the time of death and is entitled to inherit.',
    'There are no surviving relatives other than those entered.',
    'Any bequest is to someone who is not an heir.',
    'Heirs of the same kind share their group’s portion equally; in a residuary group '
    'males take twice the share of females.',
    'Amounts are rounded to two decimals, so the rounded amounts may differ from the '
    'distributable estate by a few cents.',
]
SOURCES = [
    'Quran 4:11, 4:12 and 4:176 (fixed shares).',
    'Sahih al-Bukhari 6732: give the fixed shares to those entitled, and what remains to the '
    'nearest male relative.',
    'Sahih al-Bukhari 2742: a bequest is limited to one-third.',
    'Sunan Abi Dawud 2870: no bequest for an heir.',
]
LIMITATIONS = [
    'Educational aid only — not a ruling. Have every result checked by a qualified specialist '
    'and follow the law that applies to the estate.',
    'Only the scenarios listed in the supported scope are calculated; everything else is '
    'rejected.',
]

CENT = Decimal('0.01')


class UnsupportedScenario(Exception):
    """The situation is outside the supported scope; ``reasons`` explain why."""

    def __init__(self, reasons):
        super().__init__('; '.join(reasons))
        self.reasons = reasons


def _fraction(value):
    return f'{value.numerator}/{value.denominator}'


def _money(value):
    return str((Decimal(value.numerator) / Decimal(value.denominator)).quantize(CENT, ROUND_HALF_UP))


def _check_scope(deceased_sex, heirs, circumstances):
    reasons = []
    unknown = sorted(set(heirs) - set(HEIRS))
    if unknown:
        reasons.append(f'Unsupported relationship(s): {", ".join(unknown)}.')
    for key, message in CIRCUMSTANCES.items():
        if key not in circumstances:
            reasons.append(f'Not answered: {key.replace("_", " ")}. Every circumstance must be confirmed.')
        elif circumstances[key]:
            reasons.append(message)
    if deceased_sex not in ('male', 'female'):
        reasons.append('The sex of the deceased must be male or female.')
    if deceased_sex == 'male' and heirs.get('husband'):
        reasons.append('A deceased man cannot leave a husband.')
    if deceased_sex == 'female' and heirs.get('wife'):
        reasons.append('A deceased woman cannot leave a wife.')
    for key, count in heirs.items():
        if key in HEIRS and (count < 0 or count > MAX_COUNT.get(key, 100)):
            reasons.append(f'{HEIRS[key][1]}: count must be between 0 and {MAX_COUNT.get(key, 100)}.')
    if not reasons and not any(heirs.values()):
        reasons.append('No supported heir was entered; the estate would pass to relatives or '
                       'institutions outside the supported scope.')
    if reasons:
        raise UnsupportedScenario(reasons)


def _shares(h):
    """Return (fixed, residuary, excluded, steps) for the heir counts ``h``.

    ``fixed`` maps heir -> (Fraction, reason); ``residuary`` is a list of
    (heir, weight per person); ``excluded`` maps heir -> reason.
    """
    fixed, excluded, steps = {}, {}, []
    children = h['son'] + h['daughter'] > 0
    siblings = h['full_brother'] + h['full_sister']

    if h['husband']:
        fixed['husband'] = (Fraction(1, 4), 'one-quarter because the deceased left children (Quran 4:12)') \
            if children else (Fraction(1, 2), 'one-half because the deceased left no children (Quran 4:12)')
    if h['wife']:
        fixed['wife'] = (Fraction(1, 8), 'one-eighth, shared by the wives, because the deceased left children (Quran 4:12)') \
            if children else (Fraction(1, 4), 'one-quarter, shared by the wives, because the deceased left no children (Quran 4:12)')
    spouse_share = (fixed.get('husband') or fixed.get('wife') or (Fraction(0), ''))[0]

    if h['mother']:
        if children:
            fixed['mother'] = (Fraction(1, 6), 'one-sixth because the deceased left children (Quran 4:11)')
        elif siblings >= 2:
            fixed['mother'] = (Fraction(1, 6), 'one-sixth because the deceased left two or more siblings, '
                               'even if the father excludes them (Quran 4:11, majority position)')
        elif spouse_share and h['father']:
            fixed['mother'] = ((1 - spouse_share) / 3, 'one-third of what remains after the spouse '
                               '(‘Umariyyatan ruling)')
            steps.append('‘Umariyyatan: spouse, father and mother with no children, so the mother takes '
                         f'one-third of the {_fraction(1 - spouse_share)} left after the spouse.')
        else:
            fixed['mother'] = (Fraction(1, 3), 'one-third because there are no children and fewer than '
                               'two siblings (Quran 4:11)')

    if h['father']:
        if h['son']:
            fixed['father'] = (Fraction(1, 6), 'one-sixth because the deceased left a son (Quran 4:11)')
        elif h['daughter']:
            fixed['father'] = (Fraction(1, 6), 'one-sixth because the deceased left a daughter (Quran 4:11), '
                               'plus any residue as the nearest male relative')

    if h['daughter'] and not h['son']:
        fixed['daughter'] = (Fraction(1, 2), 'one-half for a single daughter with no son (Quran 4:11)') \
            if h['daughter'] == 1 else (Fraction(2, 3), 'two-thirds shared by two or more daughters with no son (Quran 4:11)')

    if siblings and (h['son'] or h['father']):
        blocker = 'a son' if h['son'] else 'the father'
        for key in ('full_brother', 'full_sister'):
            if h[key]:
                excluded[key] = f'excluded by {blocker}'
    elif h['full_sister'] and not h['full_brother'] and not h['daughter']:
        fixed['full_sister'] = (Fraction(1, 2), 'one-half for a single full sister (Quran 4:176)') \
            if h['full_sister'] == 1 else (Fraction(2, 3), 'two-thirds shared by two or more full sisters (Quran 4:176)')

    if h['son']:
        residuary = [('son', 2)] + ([('daughter', 1)] if h['daughter'] else [])
    elif h['father']:
        residuary = [('father', 1)]
    elif h['full_brother']:
        residuary = [('full_brother', 2)] + ([('full_sister', 1)] if h['full_sister'] else [])
    elif h['full_sister'] and h['daughter']:
        residuary = [('full_sister', 1)]
        steps.append('Full sisters with daughters take the residue (asaba ma‘a al-ghayr).')
    else:
        residuary = []
    return fixed, residuary, excluded, steps


def calculate(*, deceased_sex, heirs, circumstances, estate, funeral_expenses=Decimal('0'),
              debts=Decimal('0'), bequest=Decimal('0')):
    """Distribute ``estate`` among ``heirs`` (relationship -> count)."""
    _check_scope(deceased_sex, heirs, circumstances)
    h = {key: heirs.get(key, 0) for key in HEIRS}

    estate, funeral, debts, bequest = (Fraction(v) for v in (estate, funeral_expenses, debts, bequest))
    if funeral + debts > estate:
        raise UnsupportedScenario(['Funeral expenses and debts exceed the estate; insolvent estates '
                                   'need specialist handling.'])
    net = estate - funeral - debts
    bequest_cap = net / 3
    bequest_applied = min(bequest, bequest_cap)
    distributable = net - bequest_applied
    steps = [
        f'Estate {_money(estate)} − funeral expenses {_money(funeral)} − debts {_money(debts)} '
        f'= {_money(net)}.',
    ]
    if bequest > bequest_cap:
        steps.append(f'The bequest of {_money(bequest)} exceeds one-third of {_money(net)}, so only '
                     f'{_money(bequest_cap)} is applied; more needs the heirs’ consent after the death.')
    steps.append(f'Bequest applied {_money(bequest_applied)}; distributable to heirs {_money(distributable)}.')

    fixed, residuary, excluded, rule_steps = _shares(h)
    steps += rule_steps
    share = {key: value for key, (value, _reason) in fixed.items()}
    total_fixed = sum(share.values(), Fraction(0))
    base = lcm(*(value.denominator for value in share.values())) if share else 1
    adjustment = None
    residuary_note = None

    if total_fixed > 1:
        adjustment = 'awl'
        steps.append(f'‘Awl: the fixed shares add up to {_fraction(total_fixed)} of the estate. The base '
                     f'{base} is raised to {total_fixed * base}, reducing every fixed share in proportion.')
        share = {key: value / total_fixed for key, value in share.items()}
        if residuary:
            residuary_note = 'nothing remains for the residuary heirs'
    elif residuary:
        residue = 1 - total_fixed
        if not residue:
            residuary_note = 'nothing remains for the residuary heirs'
        weights = sum(weight * h[key] for key, weight in residuary)
        for key, weight in residuary:
            share[key] = share.get(key, Fraction(0)) + residue * weight * h[key] / weights
        steps.append(f'Fixed shares total {_fraction(total_fixed)}; the residue of {_fraction(residue)} goes to '
                     + ' and '.join(HEIRS[key][1].lower() for key, _w in residuary)
                     + (' at two shares per male to one per female.' if len(residuary) > 1 else '.'))
    elif total_fixed < 1:
        receivers = [key for key in share if key not in ('husband', 'wife')]
        if not receivers:
            raise UnsupportedScenario(['A surplus remains after the spouse’s share with no other supported '
                                       'heir; who receives it depends on more distant relatives and on the '
                                       'school followed.'])
        adjustment = 'radd'
        spouse_share = share.get('husband', share.get('wife', Fraction(0)))
        receivers_total = sum(share[key] for key in receivers)
        for key in receivers:
            share[key] = (1 - spouse_share) * share[key] / receivers_total
        steps.append(f'Radd: the fixed shares total only {_fraction(total_fixed)} and there is no residuary heir, '
                     f'so the remaining {_fraction(1 - spouse_share)} is divided among '
                     + ', '.join(HEIRS[key][1].lower() for key in receivers)
                     + ' in proportion to their fixed shares (a spouse does not receive radd).')
    assert sum(share.values()) == 1, share

    rows = []
    for key, (singular, plural) in HEIRS.items():
        count = h[key]
        if not count:
            continue
        group = share.get(key, Fraction(0))
        in_residue = any(key == r for r, _w in residuary)
        if key in excluded:
            basis, reason = 'excluded', excluded[key]
        elif key in fixed and in_residue and adjustment != 'awl':
            basis, reason = 'fixed_and_residuary', fixed[key][1]
        elif key in fixed:
            basis, reason = 'fixed', fixed[key][1]
        else:
            basis = 'residuary'
            reason = residuary_note or 'residuary heir (asaba): shares what remains after the fixed shares'
        if adjustment == 'awl' and key in fixed:
            reason += '; reduced proportionally by ‘awl'
        if adjustment == 'radd' and key in fixed and key not in ('husband', 'wife'):
            reason += '; increased proportionally by radd'
        per_person = group / count
        rows.append({
            'heir': key,
            'label': singular if count == 1 else plural,
            'count': count,
            'basis': basis,
            'share': _fraction(group),
            'share_per_person': _fraction(per_person),
            'amount': _money(distributable * group),
            'amount_per_person': _money(distributable * per_person),
            'reason': reason,
        })

    return {
        'heirs': rows,
        'estate': {
            'gross': _money(estate),
            'funeral_expenses': _money(funeral),
            'debts': _money(debts),
            'net_after_debts': _money(net),
            'bequest_requested': _money(bequest),
            'bequest_cap': _money(bequest_cap),
            'bequest_applied': _money(bequest_applied),
            'distributable': _money(distributable),
        },
        'base': base,
        'adjustment': adjustment,
        'steps': steps,
        'methodology': METHODOLOGY,
        'assumptions': ASSUMPTIONS,
        'limitations': LIMITATIONS,
        'sources': SOURCES,
        'supported_scope': SUPPORTED_SCOPE,
        'review_status': REVIEW_STATUS,
    }
