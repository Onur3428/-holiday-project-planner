"""Live data from free public services: current weather and exchange rates.

Both are optional extras. If a service cannot be reached (no internet, the
service is down, a slow answer), the site keeps working: weather falls back
to the typical seasonal weather and prices use the fixed rates in
integration.USD_RATES.

* Weather: Open-Meteo (https://open-meteo.com), free, no API key.
  One request covers every city; answers are cached for 30 minutes.
* Exchange rates: Frankfurter (https://frankfurter.dev), European Central
  Bank reference rates, free, no API key. Fetched once per server start so
  that all prices on the site use the same rates; restart the server to
  refresh them.
"""

import json
import logging
import threading
import time
import urllib.parse
import urllib.request

from django.utils.translation import gettext_noop

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 3
USER_AGENT = "TravelAdvisorStudentProject/1.0"

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_CACHE_SECONDS = 30 * 60
WEATHER_RETRY_SECONDS = 5 * 60  # after a failure, wait before trying again

RATES_URLS = (
    "https://api.frankfurter.dev/v1/latest",
    "https://api.frankfurter.app/latest",
)

# City centre coordinates (latitude, longitude) by destination id.
CITY_COORDINATES = {
    "istanbul": (41.01, 28.98),
    "cappadocia": (38.64, 34.83),
    "antalya": (36.90, 30.70),
    "izmir-ephesus": (37.94, 27.37),
    "kyoto": (35.01, 135.77),
    "tokyo": (35.68, 139.69),
    "rome": (41.90, 12.50),
    "florence": (43.77, 11.26),
    "lisbon": (38.72, -9.14),
    "porto": (41.15, -8.61),
    "chiang-mai": (18.79, 98.98),
    "bangkok": (13.76, 100.50),
    "amsterdam": (52.37, 4.90),
    "barcelona": (41.39, 2.17),
    # Cities in Furkan's newer database
    "berlin": (52.52, 13.40),
    "copenhagen": (55.68, 12.57),
    "london": (51.51, -0.13),
    "paris": (48.86, 2.35),
    "san-francisco": (37.77, -122.42),
    "singapore": (1.29, 103.85),
    "lyon": (45.76, 4.84),
    "madrid": (40.42, -3.70),
    "venice": (45.44, 12.33),
    "cape-town": (-33.92, 18.42),
    "bristol": (51.45, -2.59),
    "brussels": (50.85, 4.35),
    "austin": (30.27, -97.74),
    "mexico-city": (19.43, -99.13),
    "winnipeg": (49.90, -97.14),
    # Curated cities in data/extra_destinations.json
    "prague": (50.08, 14.44),
    "budapest": (47.50, 19.04),
    "dubrovnik": (42.65, 18.09),
    "santorini": (36.42, 25.43),
    "ubud-bali": (-8.51, 115.26),
    "reykjavik": (64.15, -21.94),
    "vienna": (48.21, 16.37),
    "athens": (37.98, 23.73),
    "sarajevo": (43.86, 18.41),
    "tbilisi": (41.72, 44.79),
    "seoul": (37.57, 126.98),
    "marrakech": (31.63, -7.99),
    "dubai": (25.20, 55.27),
    "cairo": (30.04, 31.24),
    "new-york": (40.71, -74.01),
    "interlaken": (46.69, 7.86),
}

# WMO weather codes used by Open-Meteo -> (icon, description)
WEATHER_CODES = {
    0: ("☀️", gettext_noop("Clear sky")),
    1: ("🌤️", gettext_noop("Mainly clear")),
    2: ("⛅", gettext_noop("Partly cloudy")),
    3: ("☁️", gettext_noop("Overcast")),
    45: ("🌫️", gettext_noop("Fog")),
    48: ("🌫️", gettext_noop("Fog")),
    51: ("🌦️", gettext_noop("Light drizzle")),
    53: ("🌦️", gettext_noop("Drizzle")),
    55: ("🌧️", gettext_noop("Heavy drizzle")),
    56: ("🌧️", gettext_noop("Freezing drizzle")),
    57: ("🌧️", gettext_noop("Freezing drizzle")),
    61: ("🌦️", gettext_noop("Light rain")),
    63: ("🌧️", gettext_noop("Rain")),
    65: ("🌧️", gettext_noop("Heavy rain")),
    66: ("🌧️", gettext_noop("Freezing rain")),
    67: ("🌧️", gettext_noop("Freezing rain")),
    71: ("🌨️", gettext_noop("Light snow")),
    73: ("🌨️", gettext_noop("Snow")),
    75: ("❄️", gettext_noop("Heavy snow")),
    77: ("🌨️", gettext_noop("Snow grains")),
    80: ("🌦️", gettext_noop("Rain showers")),
    81: ("🌧️", gettext_noop("Rain showers")),
    82: ("⛈️", gettext_noop("Violent rain showers")),
    85: ("🌨️", gettext_noop("Snow showers")),
    86: ("❄️", gettext_noop("Heavy snow showers")),
    95: ("⛈️", gettext_noop("Thunderstorm")),
    96: ("⛈️", gettext_noop("Thunderstorm with hail")),
    99: ("⛈️", gettext_noop("Thunderstorm with hail")),
}


def fetch_json(url, params):
    """GET a JSON answer, or None on any network or format problem."""
    full_url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(full_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as error:  # network errors, timeouts, bad JSON
        logger.info("Live data not available from %s: %s", url, error)
        return None


# ---------------------------------------------------------------------------
# Weather
# ---------------------------------------------------------------------------

_weather_lock = threading.Lock()
_weather_cache = {"time": 0.0, "data": {}, "ok": False}


def _parse_weather(answer, ids):
    """Open-Meteo returns one object, or a list when several places are asked."""
    items = answer if isinstance(answer, list) else [answer]
    weather = {}
    for dest_id, item in zip(ids, items):
        current = (item or {}).get("current") or {}
        temp = current.get("temperature_2m")
        if temp is None:
            continue
        icon, condition = WEATHER_CODES.get(current.get("weather_code"), ("🌡️", gettext_noop("Current weather")))
        weather[dest_id] = {"temp": round(temp), "condition": condition, "icon": icon}
    return weather


def current_weather():
    """Current weather for every known city: {dest_id: {temp, condition, icon}}."""
    now = time.monotonic()
    with _weather_lock:
        age = now - _weather_cache["time"]
        wait = WEATHER_CACHE_SECONDS if _weather_cache["ok"] else WEATHER_RETRY_SECONDS
        if _weather_cache["time"] and age < wait:
            return _weather_cache["data"]

        ids = list(CITY_COORDINATES)
        answer = fetch_json(
            WEATHER_URL,
            {
                "latitude": ",".join(str(CITY_COORDINATES[i][0]) for i in ids),
                "longitude": ",".join(str(CITY_COORDINATES[i][1]) for i in ids),
                "current": "temperature_2m,weather_code",
            },
        )
        data = _parse_weather(answer, ids) if answer else {}
        _weather_cache.update(time=now, data=data, ok=bool(data))
        return data


def weather_for(dest_id):
    return current_weather().get(dest_id)


# ---------------------------------------------------------------------------
# Exchange rates
# ---------------------------------------------------------------------------

_rates_lock = threading.Lock()
_rates_cache = {}


def usd_rates(fallback):
    """Units of each currency per 1 USD, plus where they came from.

    Returns (rates, info). info is {"live": bool, "date": str, "source": str}.
    The first call fetches; later calls reuse the same answer.
    """
    with _rates_lock:
        if "rates" in _rates_cache:
            return _rates_cache["rates"], _rates_cache["info"]

        wanted = [code for code in fallback if code != "USD"]
        rates, info = dict(fallback), {"live": False, "date": "", "source": "fixed estimates"}
        for url in RATES_URLS:
            answer = fetch_json(url, {"from": "USD", "to": ",".join(wanted)})
            live = (answer or {}).get("rates") or {}
            usable = {
                code: float(live[code])
                for code in wanted
                if isinstance(live.get(code), (int, float)) and live[code] > 0
            }
            if usable:
                # Use every live rate we got; any currency the service lacks
                # keeps its fallback rate.
                rates.update(usable)
                info = {
                    "live": True,
                    "date": answer.get("date", ""),
                    "source": "European Central Bank (via Frankfurter)",
                    "missing": sorted(set(wanted) - set(usable)),
                }
                break

        _rates_cache["rates"], _rates_cache["info"] = rates, info
        return rates, info


def reset_caches():
    """Forget cached answers (used by tests)."""
    with _weather_lock:
        _weather_cache.update(time=0.0, data={}, ok=False)
    with _rates_lock:
        _rates_cache.clear()
