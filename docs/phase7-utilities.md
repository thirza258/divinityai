# Phase 7 — Islamic Utilities

All utilities expose the inputs, methodology and limitations alongside the
result. None silently changes the selected methodology.

## Prayer times

`utilities/prayer.py` implements standard solar calculations:

- Methods: MWL, ISNA, Egypt, Umm al-Qura (Makkah), Karachi, Tehran, Jafari,
  Gulf, Kuwait, Qatar, Singapore, France, Turkey, Russia, Moonsighting,
  Dubai, JAKIM, Kemenag, Tunisia, Algeria, Morocco and custom angles.
- Asr: standard (Shafiʿi/Maliki/Hanbali) or Hanafi shadow factor.
- High latitude: none, middle of the night, one seventh, angle-based.
- Timezone: IANA name (required for correct local times); the API reports the
  offset used.
- Makkah-style methods use an Isha interval after Maghrib. Tehran/Jafari use a
  Maghrib angle plus an Isha interval.
- Polar day/night is reported as missing, never guessed. High-latitude rules
  are applied only when configured and are named in the response.

```
GET /api/v1/utilities/prayer-times?date&latitude&longitude&timezone&method&school&high_latitude
GET /api/v1/utilities/prayer-times/month?year&month&...
```

## Qibla

Great-circle initial bearing to the Kaaba (21.4225, 39.8262) and distance.
The response includes the compass point and a warning about magnetic
declination, metal/electronics and device calibration. The frontend requests
`DeviceOrientationEvent` permission on iOS and shows the absolute bearing when
sensors are unavailable.

```
GET /api/v1/utilities/qibla?latitude&longitude
```

## Hijri calendar

- `islamic-civil` — arithmetic/tabular calendar, deterministic for all years.
- `islamic-umalqura` — Umm al-Qura when `hijri-converter` supports the year;
  otherwise the response says it fell back to the tabular calendar.
- Local adjustment of ±2 days is explicit.
- Every response states that dates are calculated, not announced, and that
  local moon sighting can differ.

```
GET /api/v1/utilities/hijri?date&convention&adjustment
GET /api/v1/utilities/hijri/convert?direction=g2h|h2g&...
GET /api/v1/utilities/hijri/month?year&month&convention&adjustment
```

## Zakat

Inputs: cash, savings, gold/silver grams and prices, business assets,
receivables, liabilities, currency, nisab basis, nisab gram weights, rate and
price timestamp. The result includes every intermediate line, nisab value,
whether nisab is met, zakat due, configuration, methodology, assumptions,
limitations and sources. Metal prices are user-supplied; the API does not
hardcode market prices.

```
POST /api/v1/utilities/zakat/calculate
```

## Inheritance

The calculator is a separately tested domain module with fixed-share and
residuary logic, ʿawl and radd where supported, a full step breakdown, and
explicit assumptions. It rejects unsupported circumstances rather than
guessing and is **disabled by default** until independent specialist review is
completed (`INHERITANCE_CALCULATOR_ENABLED=true` enables it). The UI displays
the unreviewed status and supported scope.

```
POST /api/v1/utilities/inheritance/calculate
```

## Configuration and preferences

```
GET /api/v1/utilities/config          # methods, conventions, zakat/inheritance metadata
GET|PUT /api/v1/utilities/preferences # signed-in user's settings
GET /api/v1/utilities/calculations    # saved zakat/inheritance history
```

Saved calculations are recomputed server-side; the client cannot store a
fabricated result.

## Frontend

`tools.html` (`src/tools/`) provides prayer times with monthly table, Qibla
compass, Hijri conversion/calendar, zakat calculator and (when enabled)
inheritance calculator. The existing static `salah.html` remains available.