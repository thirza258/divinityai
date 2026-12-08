"""Hijri calendar conversion.

Two conventions are offered:

- ``islamic-civil`` — the arithmetic/tabular calendar. Deterministic and
  available for every year.
- ``islamic-umalqura`` — Umm al-Qura, used in Saudi Arabia, when the optional
  ``hijri-converter`` package is installed. Falls back to the civil calendar
  with an explicit flag when the package or year is unavailable.

Hijri months begin with local moon sighting, so a calculated date can differ
from an officially announced date by a day. The API always says which
convention was used and that the result is calculated, not announced.
"""

import math
from datetime import date, timedelta

MONTH_NAMES = (
    'Muharram', 'Safar', 'Rabi al-Awwal', 'Rabi al-Thani',
    'Jumada al-Ula', 'Jumada al-Akhirah', 'Rajab', "Sha'ban",
    'Ramadan', 'Shawwal', "Dhu al-Qa'dah", 'Dhu al-Hijjah',
)
MONTH_NAMES_AR = (
    'محرم', 'صفر', 'ربيع الأول', 'ربيع الآخر', 'جمادى الأولى', 'جمادى الآخرة',
    'رجب', 'شعبان', 'رمضان', 'شوال', 'ذو القعدة', 'ذو الحجة',
)
CONVENTIONS = ('islamic-umalqura', 'islamic-civil')
IMPORTANT_DATES = (
    {'month': 1, 'day': 1, 'name': 'Islamic New Year'},
    {'month': 1, 'day': 10, 'name': 'Ashura'},
    {'month': 9, 'day': 1, 'name': 'First day of Ramadan'},
    {'month': 10, 'day': 1, 'name': 'Eid al-Fitr'},
    {'month': 12, 'day': 9, 'name': 'Day of Arafah'},
    {'month': 12, 'day': 10, 'name': 'Eid al-Adha'},
)
ISLAMIC_EPOCH = 1948439.5

NOTE = (
    'This is a calculated Hijri date. Local moon sighting and official '
    'announcements can shift the start of a month by a day; follow your local authority.'
)


class ConversionError(ValueError):
    pass


def _islamic_to_jd(year: int, month: int, day: int) -> float:
    return (day + math.ceil(29.5 * (month - 1)) + (year - 1) * 354
            + math.floor((3 + 11 * year) / 30) + ISLAMIC_EPOCH - 1)


def _jd_to_islamic(jd: float):
    jd = math.floor(jd) + 0.5
    year = math.floor((30 * (jd - ISLAMIC_EPOCH) + 10646) / 10631)
    month = min(12, math.ceil((jd - (29 + _islamic_to_jd(year, 1, 1))) / 29.5) + 1)
    day = int(jd - _islamic_to_jd(year, month, 1) + 1)
    return int(year), int(month), int(day)


def _gregorian_to_jd(value: date) -> float:
    year, month, day = value.year, value.month, value.day
    if month <= 2:
        year -= 1
        month += 12
    a = year // 100
    b = 2 - a + a // 4
    return int(365.25 * (year + 4716)) + int(30.6001 * (month + 1)) + day + b - 1524.5


def _jd_to_gregorian(jd: float) -> date:
    jd += 0.5
    z = math.floor(jd)
    f = jd - z
    if z < 2299161:
        a = z
    else:
        alpha = math.floor((z - 1867216.25) / 36524.25)
        a = z + 1 + alpha - math.floor(alpha / 4)
    b = a + 1524
    c = math.floor((b - 122.1) / 365.25)
    d = math.floor(365.25 * c)
    e = math.floor((b - d) / 30.6001)
    day = b - d - math.floor(30.6001 * e) + f
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715
    return date(int(year), int(month), int(day))


def _valid_convention(convention: str | None) -> str:
    convention = convention or 'islamic-umalqura'
    if convention not in CONVENTIONS:
        raise ConversionError(f'convention must be one of {", ".join(CONVENTIONS)}.')
    return convention


def _valid_adjustment(adjustment: int | None) -> int:
    adjustment = int(adjustment or 0)
    if not -2 <= adjustment <= 2:
        raise ConversionError('adjustment must be between -2 and 2 days.')
    return adjustment


def _umalqura_available(convention: str) -> bool:
    if convention != 'islamic-umalqura':
        return False
    try:
        import hijri_converter  # noqa: F401
        return True
    except ImportError:
        return False


def gregorian_to_hijri(value: date, convention: str = 'islamic-umalqura', adjustment: int = 0):
    convention = _valid_convention(convention)
    adjustment = _valid_adjustment(adjustment)
    method = 'tabular (islamic-civil)'
    if _umalqura_available(convention):
        try:
            from hijri_converter import Gregorian

            result = Gregorian(value.year, value.month, value.day).to_hijri()
            year, month, day = result.year, result.month, result.day
            method = 'Umm al-Qura (hijri-converter)'
        except Exception:
            year, month, day = _jd_to_islamic(_gregorian_to_jd(value))
    else:
        year, month, day = _jd_to_islamic(_gregorian_to_jd(value))
        if convention == 'islamic-umalqura':
            method = 'tabular fallback (Umm al-Qura library or year unavailable)'
    if adjustment:
        year, month, day = _jd_to_islamic(_islamic_to_jd(year, month, day) + adjustment)
        method += f'; adjusted {adjustment:+d} day(s)'
    return year, month, day, method


def hijri_to_gregorian(year: int, month: int, day: int,
                       convention: str = 'islamic-umalqura', adjustment: int = 0):
    convention = _valid_convention(convention)
    adjustment = _valid_adjustment(adjustment)
    if not 1 <= month <= 12:
        raise ConversionError('Hijri month must be between 1 and 12.')
    if not 1 <= day <= 30:
        raise ConversionError('Hijri day must be between 1 and 30.')
    if not 1 <= year <= 1600:
        raise ConversionError('Hijri year must be between 1 and 1600.')
    method = 'tabular (islamic-civil)'
    result = None
    if _umalqura_available(convention):
        try:
            from hijri_converter import Hijri

            converted = Hijri(year, month, day).to_gregorian()
            result = date(converted.year, converted.month, converted.day)
            method = 'Umm al-Qura (hijri-converter)'
        except Exception:
            result = None
    if result is None:
        result = _jd_to_gregorian(_islamic_to_jd(year, month, day))
        if convention == 'islamic-umalqura':
            method = 'tabular fallback (Umm al-Qura library or year unavailable)'
    if adjustment:
        result += timedelta(days=adjustment)
        method += f'; adjusted {adjustment:+d} day(s)'
    return result, method


def today_view(value: date | None = None, convention: str = 'islamic-umalqura', adjustment: int = 0):
    value = value or date.today()
    year, month, day, method = gregorian_to_hijri(value, convention, adjustment)
    return {
        'hijri': {
            'year': year, 'month': month, 'day': day,
            'month_name': MONTH_NAMES[month - 1],
            'month_name_ar': MONTH_NAMES_AR[month - 1],
            'formatted': f'{day} {MONTH_NAMES[month - 1]} {year} AH',
        },
        'gregorian': value.isoformat(),
        'convention': convention,
        'adjustment_days': adjustment,
        'calculated': True,
        'method': method,
        'note': NOTE,
    }


def month_view(year: int, month: int, convention: str = 'islamic-umalqura', adjustment: int = 0):
    if not 1 <= month <= 12:
        raise ConversionError('Hijri month must be between 1 and 12.')
    days = []
    for day in range(1, 31):
        gregorian, method = hijri_to_gregorian(year, month, day, convention, adjustment)
        check_year, check_month, _day, _method = gregorian_to_hijri(gregorian, convention, 0)
        if (check_year, check_month) != (year, month):
            break
        days.append({
            'hijri_day': day,
            'gregorian': gregorian.isoformat(),
            'weekday': gregorian.strftime('%A'),
            'weekday_number': gregorian.weekday(),
        })
    if not days:
        raise ConversionError('That Hijri month could not be calculated.')
    important = [
        {**entry, 'gregorian': next(
            (item['gregorian'] for item in days if item['hijri_day'] == entry['day']), None,
        )}
        for entry in IMPORTANT_DATES if entry['month'] == month
    ]
    return {
        'year': year,
        'month': month,
        'month_name': MONTH_NAMES[month - 1],
        'month_name_ar': MONTH_NAMES_AR[month - 1],
        'days': days,
        'day_count': len(days),
        'important_dates': important,
        'convention': convention,
        'adjustment_days': adjustment,
        'method': days and ('Umm al-Qura (hijri-converter)' if _umalqura_available(convention)
                            else 'tabular (islamic-civil)'),
        'calculated': True,
        'note': NOTE,
    }


def conventions_catalogue():
    return {
        'conventions': [
            {
                'key': 'islamic-umalqura',
                'name': 'Umm al-Qura',
                'available': _umalqura_available('islamic-umalqura'),
                'description': 'Saudi Umm al-Qura calendar; falls back to the tabular calendar '
                               'when the optional conversion library or the year is unavailable.',
            },
            {
                'key': 'islamic-civil',
                'name': 'Tabular Islamic (civil)',
                'available': True,
                'description': 'Arithmetic Islamic calendar; deterministic for all years.',
            },
        ],
        'important_dates': [
            {**entry, 'name': entry['name'], 'month_name': MONTH_NAMES[entry['month'] - 1]}
            for entry in IMPORTANT_DATES
        ],
        'note': NOTE,
    }