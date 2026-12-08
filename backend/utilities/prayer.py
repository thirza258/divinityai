"""Prayer time calculation with explicit methodology.

Implements the standard solar calculations used by PrayTimes/AlAdhan-style
services.  Results are computational estimates: local horizon, elevation,
atmospheric conditions and official announcements can differ.

Every response states the method, angles, Asr school, high-latitude rule,
timezone and coordinates used.  Nothing silently substitutes a different
method.
"""

import math
from datetime import date as date_cls, datetime, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PRAYERS = ('fajr', 'sunrise', 'dhuhr', 'asr', 'maghrib', 'isha')

# name -> (fajr angle, isha angle or None, isha minutes, maghrib angle or None,
#          maghrib minutes, default high-latitude rule)
METHODS = {
    'mwl': ('Muslim World League', 18.0, 17.0, None, None, 0, 'none'),
    'isna': ('Islamic Society of North America', 15.0, 15.0, None, None, 0, 'none'),
    'egypt': ('Egyptian General Authority of Survey', 19.5, 17.5, None, None, 0, 'none'),
    'makkah': ('Umm al-Qura University, Makkah', 18.5, None, 90, None, 0, 'none'),
    'karachi': ('University of Islamic Sciences, Karachi', 18.0, 18.0, None, None, 0, 'none'),
    'tehran': ('Institute of Geophysics, University of Tehran', 17.7, None, 14, 4.5, 0, 'angle_based'),
    'jafari': ('Shia Ithna-Ashari (Jafari)', 16.0, None, 14, 4.0, 0, 'angle_based'),
    'gulf': ('Gulf Region', 19.5, None, 90, None, 0, 'none'),
    'kuwait': ('Kuwait', 18.0, 17.5, None, None, 0, 'none'),
    'qatar': ('Qatar', 18.0, 18.0, None, None, 0, 'none'),
    'singapore': ('Majlis Ugama Islam Singapura', 20.0, 18.0, None, None, 0, 'none'),
    'france': ('Union des Organisations Islamiques de France', 12.0, 12.0, None, None, 0, 'none'),
    'turkey': ('Diyanet İşleri Başkanlığı', 18.0, 17.0, None, None, 0, 'none'),
    'russia': ('Spiritual Administration of Muslims of Russia', 16.0, 15.0, None, None, 0, 'none'),
    'moonsighting': ('Moonsighting Committee Worldwide', 18.0, 18.0, None, None, 0, 'none'),
    'dubai': ('Dubai', 18.2, 18.2, None, None, 0, 'none'),
    'jakim': ('JAKIM, Malaysia', 20.0, 18.0, None, None, 0, 'none'),
    'kemenag': ('Kementerian Agama, Indonesia', 20.0, 18.0, None, None, 0, 'none'),
    'tunisia': ('Tunisia', 18.0, 18.0, None, None, 0, 'none'),
    'algeria': ('Algeria', 18.0, 17.0, None, None, 0, 'none'),
    'morocco': ('Morocco', 19.0, 17.0, None, None, 0, 'none'),
    'custom': ('Custom angles', None, None, None, None, 0, 'none'),
}

# AlAdhan-style numeric ids used by clients that already store them.
METHOD_IDS = {
    1: 'karachi', 2: 'isna', 3: 'mwl', 4: 'makkah', 5: 'egypt', 7: 'tehran',
    8: 'gulf', 9: 'kuwait', 10: 'qatar', 11: 'singapore', 12: 'france',
    13: 'turkey', 14: 'russia', 15: 'moonsighting', 16: 'dubai', 17: 'jakim',
    18: 'tunisia', 19: 'algeria', 20: 'kemenag', 21: 'morocco',
}

HIGH_LATITUDE_RULES = ('none', 'middle_of_night', 'one_seventh', 'angle_based')
ASR_SCHOOLS = ('standard', 'hanafi')

KAABA = (21.4225, 39.8262)
METHOD_NOTE = (
    'Times are calculated from solar geometry using the selected method. '
    'Local moon sighting, horizon, elevation and official mosque announcements '
    'may differ; follow your local authority.'
)


class CalculationError(ValueError):
    """Invalid location, date or method parameters."""


def _sin(degrees):
    return math.sin(math.radians(degrees))


def _cos(degrees):
    return math.cos(math.radians(degrees))


def _tan(degrees):
    return math.tan(math.radians(degrees))


def _arcsin(value):
    return math.degrees(math.asin(max(-1.0, min(1.0, value))))


def _arccos(value):
    return math.degrees(math.acos(max(-1.0, min(1.0, value))))


def _arccot(value):
    return math.degrees(math.atan(1.0 / value)) if value else 90.0


def _fix_angle(angle):
    return angle - 360.0 * math.floor(angle / 360.0)


def _fix_hour(hour):
    return hour - 24.0 * math.floor(hour / 24.0)


def _julian_date(day: date_cls) -> float:
    year, month, dom = day.year, day.month, day.day
    if month <= 2:
        year -= 1
        month += 12
    a = year // 100
    b = 2 - a + a // 4
    return int(365.25 * (year + 4716)) + int(30.6001 * (month + 1)) + dom + b - 1524.5


def _sun_position(day: date_cls):
    jd = _julian_date(day)
    d = jd - 2451545.0
    g = _fix_angle(357.529 + 0.98560028 * d)
    q = _fix_angle(280.459 + 0.98564736 * d)
    l = _fix_angle(q + 1.915 * _sin(g) + 0.020 * _sin(2 * g))
    e = 23.439 - 0.00000036 * d
    ra = _fix_hour(math.degrees(math.atan2(_cos(e) * _sin(l), _cos(l))) / 15.0)
    declination = _arcsin(_sin(e) * _sin(l))
    equation_of_time = q / 15.0 - ra
    return declination, equation_of_time


def _mid_day(day: date_cls, longitude: float, tz_offset_hours: float) -> float:
    _decl, eqt = _sun_position(day)
    return _fix_hour(12.0 + tz_offset_hours - longitude / 15.0 - eqt)


def _hour_angle(angle: float, latitude: float, declination: float):
    numerator = -_sin(angle) - _sin(latitude) * _sin(declination)
    denominator = _cos(latitude) * _cos(declination)
    if denominator == 0:
        return None
    value = numerator / denominator
    if value < -1.0 or value > 1.0:
        return None
    return _arccos(value) / 15.0


def _asr_hour_angle(shadow_factor: float, latitude: float, declination: float):
    # The sun is above the horizon at Asr, so pass the negative altitude to
    # the depression-angle formula used for sunrise/sunset.
    altitude = _arccot(shadow_factor + _tan(abs(latitude - declination)))
    return _hour_angle(-altitude, latitude, declination)


def _tz_offset(day: date_cls, tz: ZoneInfo) -> float:
    noon = datetime(day.year, day.month, day.day, 12, 0, tzinfo=tz)
    return noon.utcoffset().total_seconds() / 3600.0


def _parse_date(value, tz: ZoneInfo) -> date_cls:
    if value is None or value == '':
        return datetime.now(tz).date()
    if isinstance(value, date_cls):
        return value
    try:
        return date_cls.fromisoformat(str(value))
    except ValueError as exc:
        raise CalculationError('date must be YYYY-MM-DD') from exc


def resolve_timezone(name: str | None):
    if not name:
        return dt_timezone.utc, 'UTC'
    try:
        return ZoneInfo(name), name
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise CalculationError(f'Unknown timezone {name!r}; use an IANA name such as Asia/Jakarta.') from exc


def method_parameters(method: str | int | None, *, fajr_angle=None, isha_angle=None,
                      isha_minutes=None, maghrib_angle=None, maghrib_minutes=None,
                      high_latitude: str | None = None):
    if method is None or method == '':
        key = 'mwl'
    elif isinstance(method, int) or str(method).isdigit():
        key = METHOD_IDS.get(int(method))
        if key is None:
            raise CalculationError(f'Unknown prayer method id {method}.')
    else:
        key = str(method).lower()
    if key not in METHODS:
        raise CalculationError(f'Unknown prayer method {method!r}.')
    name, default_fajr, default_isha, default_isha_minutes, default_maghrib_angle, \
        default_maghrib_minutes, default_rule = METHODS[key]

    if key == 'custom':
        if fajr_angle is None or (isha_angle is None and isha_minutes is None):
            raise CalculationError('Custom method requires fajr_angle and isha_angle or isha_minutes.')
        default_fajr, default_isha = fajr_angle, isha_angle

    params = {
        'key': key,
        'name': name,
        'fajr_angle': float(default_fajr if fajr_angle is None else fajr_angle),
        'isha_angle': None if (default_isha is None and isha_angle is None) else float(
            default_isha if isha_angle is None else isha_angle
        ),
        'isha_minutes': int(default_isha_minutes if isha_minutes is None else isha_minutes)
        if (default_isha_minutes is not None or isha_minutes is not None) else None,
        'maghrib_angle': None if (default_maghrib_angle is None and maghrib_angle is None) else float(
            default_maghrib_angle if maghrib_angle is None else maghrib_angle
        ),
        'maghrib_minutes': int(default_maghrib_minutes if maghrib_minutes is None else maghrib_minutes),
        'high_latitude': high_latitude or default_rule,
    }
    if params['high_latitude'] not in HIGH_LATITUDE_RULES:
        raise CalculationError(f'high_latitude must be one of {", ".join(HIGH_LATITUDE_RULES)}.')
    return params


def _night_portion(rule: str, angle: float, night_hours: float) -> float:
    if rule == 'middle_of_night':
        return night_hours / 2.0
    if rule == 'one_seventh':
        return night_hours / 7.0
    if rule == 'angle_based':
        return night_hours * angle / 60.0
    return 0.0


def _format_time(day: date_cls, hours: float | None, tz, tz_name: str):
    if hours is None:
        return None, None
    total_minutes = int(round((hours % 24.0) * 60))
    hh, mm = divmod(total_minutes, 60)
    if hh == 24:
        hh = 0
    local = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
    return local.strftime('%H:%M'), local.isoformat()


def calculate(day, *, latitude: float, longitude: float, timezone_name: str | None = None,
              method='mwl', school='standard', high_latitude=None, fajr_angle=None,
              isha_angle=None, isha_minutes=None, maghrib_angle=None, maghrib_minutes=None):
    if not -90 <= latitude <= 90:
        raise CalculationError('latitude must be between -90 and 90.')
    if not -180 <= longitude <= 180:
        raise CalculationError('longitude must be between -180 and 180.')
    if school not in ASR_SCHOOLS:
        raise CalculationError('school must be standard or hanafi.')

    tz, tz_name = resolve_timezone(timezone_name)
    day = _parse_date(day, tz)
    params = method_parameters(
        method, fajr_angle=fajr_angle, isha_angle=isha_angle, isha_minutes=isha_minutes,
        maghrib_angle=maghrib_angle, maghrib_minutes=maghrib_minutes, high_latitude=high_latitude,
    )
    tz_offset = _tz_offset(day, tz)
    declination, _eqt = _sun_position(day)
    noon = _mid_day(day, longitude, tz_offset)

    sunrise_angle = 0.833
    rise_set = _hour_angle(-sunrise_angle, latitude, declination)
    sunrise = noon - rise_set if rise_set is not None else None
    sunset = noon + rise_set if rise_set is not None else None

    fajr_angle_hour = _hour_angle(params['fajr_angle'], latitude, declination)
    fajr = noon - fajr_angle_hour if fajr_angle_hour is not None else None

    shadow = 2.0 if school == 'hanafi' else 1.0
    asr_hour = _asr_hour_angle(shadow, latitude, declination)
    asr = noon + asr_hour if asr_hour is not None else None

    if params['maghrib_angle'] is not None:
        maghrib_hour = _hour_angle(-params['maghrib_angle'], latitude, declination)
        maghrib = noon + maghrib_hour if maghrib_hour is not None else None
    else:
        maghrib = sunset

    if params['isha_angle'] is not None:
        isha_hour = _hour_angle(params['isha_angle'], latitude, declination)
        isha = noon + isha_hour if isha_hour is not None else None
    else:
        isha = (maghrib + params['isha_minutes'] / 60.0) if maghrib is not None else None

    if maghrib is not None and params['maghrib_minutes']:
        maghrib += params['maghrib_minutes'] / 60.0
    if maghrib is not None and params['isha_minutes'] and params['isha_angle'] is not None:
        isha = maghrib + params['isha_minutes'] / 60.0

    warnings = []
    high_latitude_applied = False
    if sunrise is None or sunset is None:
        warnings.append(
            'The sun does not rise or set at this latitude on this date; '
            'sunrise, sunset and dependent times cannot be calculated.'
        )
    elif fajr is None or (isha is None and params['isha_minutes'] is None):
        rule = params['high_latitude']
        if rule != 'none' and sunset > sunrise:
            night = sunset - sunrise
            portion_fajr = _night_portion(rule, params['fajr_angle'], night)
            portion_isha = _night_portion(rule, params['isha_angle'] or 18.0, night)
            if fajr is None:
                fajr = sunrise - portion_fajr
            if isha is None:
                isha = sunset + portion_isha
            high_latitude_applied = True
            warnings.append(
                f'Fajr/Isha were adjusted using the {rule.replace("_", " ")} high-latitude rule.'
            )
        else:
            if fajr is None:
                warnings.append('Fajr could not be calculated at this latitude on this date.')
            if isha is None:
                warnings.append('Isha could not be calculated at this latitude on this date.')

    if fajr is not None and sunrise is not None and fajr > sunrise:
        fajr = None
        warnings.append('Fajr could not be calculated reliably at this latitude on this date.')
    if isha is not None and isha < sunset:
        isha = None
        warnings.append('Isha could not be calculated reliably at this latitude on this date.')

    times = {}
    iso = {}
    for key, value in (
        ('fajr', fajr), ('sunrise', sunrise), ('dhuhr', noon), ('asr', asr),
        ('maghrib', maghrib), ('isha', isha),
    ):
        times[key], iso[key] = _format_time(day, value, tz, tz_name)

    return {
        'date': day.isoformat(),
        'timezone': tz_name,
        'latitude': latitude,
        'longitude': longitude,
        'times': times,
        'times_iso': iso,
        'method': {
            'key': params['key'],
            'name': params['name'],
            'fajr_angle': params['fajr_angle'],
            'isha_angle': params['isha_angle'],
            'isha_minutes': params['isha_minutes'],
            'maghrib_angle': params['maghrib_angle'],
            'asr_school': school,
            'high_latitude_rule': params['high_latitude'],
            'high_latitude_applied': high_latitude_applied,
        },
        'calculation': {
            'solar_declination': round(declination, 4),
            'solar_noon_hours': round(noon, 4),
            'utc_offset_hours': tz_offset,
        },
        'warnings': warnings,
        'note': METHOD_NOTE,
    }


def calculate_month(year: int, month: int, **kwargs):
    if not 1900 <= year <= 2100:
        raise CalculationError('year must be between 1900 and 2100.')
    if not 1 <= month <= 12:
        raise CalculationError('month must be between 1 and 12.')
    start = date_cls(year, month, 1)
    next_month = date_cls(year + (month == 12), (month % 12) + 1, 1)
    days = []
    cursor = start
    while cursor < next_month:
        days.append(calculate(cursor, **kwargs))
        cursor += timedelta(days=1)
    return {
        'year': year,
        'month': month,
        'days': days,
        'method': days[0]['method'] if days else None,
        'timezone': days[0]['timezone'] if days else kwargs.get('timezone_name'),
        'note': METHOD_NOTE,
    }


def methods_catalogue():
    return [
        {
            'key': key,
            'name': params[0],
            'fajr_angle': params[1],
            'isha_angle': params[2],
            'isha_minutes': params[3],
            'maghrib_angle': params[4],
            'default_high_latitude': params[6],
            'ids': sorted(alias_id for alias_id, name in METHOD_IDS.items() if name == key),
        }
        for key, params in METHODS.items()
    ]