# Sun Times: design plan

## Goal
A single self-contained `index.html` that gives sunrise, sunset and total daylight for any city and date,
plus a chart of daylight hours across the whole year. It has no network calls and no libraries.

## Algorithm (NOAA Solar Calculator, after Meeus, *Astronomical Algorithms*)
For a date, a latitude and a longitude:
1. Julian day → Julian century T.
2. Sun's geometric mean longitude and anomaly → equation of center → true and apparent longitude
   (with the nutation/aberration term) → obliquity (corrected) → **declination δ**.
3. **Equation of time** (minutes) from the mean longitude, anomaly, eccentricity and obliquity.
4. Sunrise/sunset hour angle at the standard altitude **−0.833°** (refraction plus the solar semi-diameter):
   `cos H = cos(90.833°)/(cos φ cos δ) − tan φ tan δ`.
5. Times in UTC minutes: `noon = 720 − 4·lon − EoT`; `rise/set = noon ∓ 4·H`.
6. **Refinement:** recompute δ and EoT at the estimated event time itself, not at local midnight, and iterate twice.
   This is what NOAA's own web calculator does. It matters most at high latitudes such as Reykjavik.
7. Edge cases: `cos H > 1` → polar night (no sunrise); `cos H < −1` → midnight sun (24 h).
   An event that falls after local midnight is shown with "+1 day", e.g. Reykjavik's 00:04 sunset.

## Time zones
Each city carries an IANA zone. The UTC offset for the chosen date comes from `Intl.DateTimeFormat`
(`timeZoneName: 'longOffset'`), so daylight saving is handled per date. A "Custom" option takes latitude,
longitude and a zone.

## UI
- City dropdown (~40 world cities plus Custom), a date picker (defaults to today) and a "today" button.
- Result cards: sunrise, sunset, daylight (h m), and solar noon as secondary.
- Chart: inline SVG, daylight hours for each day of the selected year, with a marker on the chosen date and a
  12 h reference line. Hovering reads out the date and hours. Clicking a day selects that date.

## Test cases (expected = USNO API, aa.usno.navy.mil, published 2026 data)
| Case | Sunrise | Sunset | Daylight |
|---|---|---|---|
| New York (40.7128, −74.0060), 2026-06-21, EDT | 05:25 | 20:31 | 15 h 06 m |
| New York, 2026-12-21, EST | 07:17 | 16:32 | 9 h 15 m |
| Reykjavik (64.1466, −21.9426), 2026-06-21, GMT | 02:55 | 00:04 (+1 day) | 21 h 09 m |

Pass criterion: each time is within 2 minutes of expected. I'll check by running the page's own JS in headless Chromium.
