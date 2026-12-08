"""Qibla direction — great-circle bearing from a location to the Kaaba."""

import math

KAABA_LATITUDE = 21.4225
KAABA_LONGITUDE = 39.8262
EARTH_RADIUS_KM = 6371.0088

COMPASS_POINTS = (
    'north', 'north-east', 'east', 'south-east',
    'south', 'south-west', 'west', 'north-west',
)

NOTE = (
    'The bearing is the great-circle direction to the Kaaba. A compass reading '
    'is affected by magnetic declination, nearby metal or electronics, and device '
    'calibration. Calibrate the device and verify the direction locally. '
    'This is a guidance aid, not a substitute for confirming the qibla.'
)


def compass_point(bearing: float) -> str:
    return COMPASS_POINTS[int((bearing + 22.5) % 360 // 45)]


def calculate(latitude: float, longitude: float) -> dict:
    if not -90 <= latitude <= 90:
        raise ValueError('latitude must be between -90 and 90.')
    if not -180 <= longitude <= 180:
        raise ValueError('longitude must be between -180 and 180.')

    phi1 = math.radians(latitude)
    phi2 = math.radians(KAABA_LATITUDE)
    delta_lambda = math.radians(KAABA_LONGITUDE - longitude)

    y = math.sin(delta_lambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(delta_lambda)
    bearing = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0

    hav = (math.sin((phi2 - phi1) / 2) ** 2
           + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2)
    distance = 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(hav)))

    return {
        'latitude': latitude,
        'longitude': longitude,
        'qibla': {
            'bearing_degrees': round(bearing, 2),
            'compass_point': compass_point(bearing),
            'distance_km': round(distance, 2),
        },
        'kaaba': {'latitude': KAABA_LATITUDE, 'longitude': KAABA_LONGITUDE},
        'method': 'Great-circle initial bearing (WGS84 spherical approximation).',
        'note': NOTE,
    }