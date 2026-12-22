"""Connects the team's backend work to the Django site.

The files in ../backend (Kaan's planner.py and data.py, and the shared
travel_planner.db built from the Airbnb data) are used as they are: this
module imports and reads them but never changes them.

What it does:
  * reads the database cities, hotels and activities;
  * converts their prices to USD (the database stores local currency);
  * adds the database facts to the matching JSON cities (Istanbul, Rome,
    Tokyo) and adds database-only cities (Amsterdam, Barcelona) as new
    destinations;
  * uses planner.calculate_cost from backend/planner.py for the full trip
    total (flight + hotel nights + daily spending).

If the backend folder or the database is missing, the site keeps working
with the JSON data only.
"""

import importlib.util
import logging
import sqlite3
import statistics
from functools import lru_cache
from pathlib import Path

from django.conf import settings

from . import live_data

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(settings.BASE_DIR).parent / "backend"
# Kaan's database (backend/) and Furkan's newer one (db_backend/, made by
# db_backend/seed.py). The one with more cities is used.
DB_CANDIDATES = (
    Path(settings.BASE_DIR).parent / "db_backend" / "travel_planner.db",
    BACKEND_DIR / "travel_planner.db",
)


def _city_count(path):
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            return connection.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]
        finally:
            connection.close()
    except sqlite3.Error:
        return -1


def choose_database():
    existing = [path for path in DB_CANDIDATES if path.exists()]
    if not existing:
        return BACKEND_DIR / "travel_planner.db"
    return max(existing, key=_city_count)


DB_PATH = choose_database()

# Fallback exchange rates: units of each currency per 1 USD.
# Live European Central Bank rates are used instead when they can be
# fetched (see live_data.usd_rates); these numbers are only the backup.
USD_RATES = {
    "USD": 1.0,
    "EUR": 0.87,
    "TRY": 42.0,
    "JPY": 150.0,
    "THB": 32.0,
    "GBP": 0.79,
    "DKK": 6.9,
    "SGD": 1.35,
    "ZAR": 18.0,
    "MXN": 19.5,
    "CAD": 1.38,
    "CZK": 23.0,
    "HUF": 370.0,
    "ISK": 138.0,
    "IDR": 16000.0,
    "CHF": 0.81,
    "KRW": 1430.0,
    # Not in the European Central Bank list, so these stay fixed:
    "AED": 3.67,  # pegged to the US dollar
    "BAM": 1.70,  # pegged to the euro (1.956 per EUR)
    "EGP": 48.0,
    "GEL": 2.7,
    "MAD": 9.2,
}

CURRENCY_INFO = {
    "USD": {"name": "US Dollar", "symbol": "$"},
    "EUR": {"name": "Euro", "symbol": "€"},
    "TRY": {"name": "Turkish Lira", "symbol": "₺"},
    "JPY": {"name": "Japanese Yen", "symbol": "¥"},
    "THB": {"name": "Thai Baht", "symbol": "฿"},
    "GBP": {"name": "British Pound", "symbol": "£"},
    "DKK": {"name": "Danish Krone", "symbol": "kr "},
    "SGD": {"name": "Singapore Dollar", "symbol": "S$"},
    "ZAR": {"name": "South African Rand", "symbol": "R "},
    "MXN": {"name": "Mexican Peso", "symbol": "MX$"},
    "CAD": {"name": "Canadian Dollar", "symbol": "C$"},
    "CZK": {"name": "Czech Koruna", "symbol": "Kč "},
    "HUF": {"name": "Hungarian Forint", "symbol": "Ft "},
    "ISK": {"name": "Icelandic Króna", "symbol": "kr "},
    "IDR": {"name": "Indonesian Rupiah", "symbol": "Rp "},
    "CHF": {"name": "Swiss Franc", "symbol": "CHF "},
    "KRW": {"name": "South Korean Won", "symbol": "₩"},
    "AED": {"name": "UAE Dirham", "symbol": "AED "},
    "BAM": {"name": "Convertible Mark", "symbol": "KM "},
    "EGP": {"name": "Egyptian Pound", "symbol": "E£"},
    "GEL": {"name": "Georgian Lari", "symbol": "₾"},
    "MAD": {"name": "Moroccan Dirham", "symbol": "DH "},
}

# Local currency of each country (keys as normalised by _country_key).
COUNTRY_CURRENCY = {
    "netherlands": "EUR",
    "spain": "EUR",
    "italy": "EUR",
    "portugal": "EUR",
    "germany": "EUR",
    "france": "EUR",
    "belgium": "EUR",
    "croatia": "EUR",
    "greece": "EUR",
    "turkey": "TRY",
    "japan": "JPY",
    "thailand": "THB",
    "united kingdom": "GBP",
    "denmark": "DKK",
    "singapore": "SGD",
    "south africa": "ZAR",
    "mexico": "MXN",
    "canada": "CAD",
    "united states": "USD",
    "czech republic": "CZK",
    "hungary": "HUF",
    "iceland": "ISK",
    "indonesia": "IDR",
    "austria": "EUR",
    "switzerland": "CHF",
    "south korea": "KRW",
    "united arab emirates": "AED",
    "bosnia and herzegovina": "BAM",
    "egypt": "EGP",
    "georgia": "GEL",
    "morocco": "MAD",
}

# Official country names (as in Furkan's data source) -> the short form.
COUNTRY_ALIASES = {
    "united states of america": "united states",
    "usa": "united states",
    "united kingdom of great britain and northern ireland": "united kingdom",
    "uk": "united kingdom",
    "türkiye": "turkey",
    "turkiye": "turkey",
    "czechia": "czech republic",
}
COUNTRY_DISPLAY = {
    "united states": "United States",
    "united kingdom": "United Kingdom",
    "turkey": "Turkey",
    "netherlands": "The Netherlands",
    "czech republic": "Czech Republic",
}


def _country_key(name):
    """'The Netherlands' -> 'netherlands', 'United States of America' -> 'united states'."""
    key = (name or "").strip().lower()
    if key.startswith("the "):
        key = key[4:]
    return COUNTRY_ALIASES.get(key, key)


def display_country(name):
    return COUNTRY_DISPLAY.get(_country_key(name), name)

# Mapping from the database's words to the site's quiz values.
VIBE_MAP = {"cultural": "cultural", "adventure": "nature"}
CLIMATE_SEASONS = {
    "temperate": ["spring", "summer", "autumn"],
    "mediterranean": ["spring", "summer", "autumn"],
    # Dry, cooler months are the usual best time in the tropics.
    "tropical": ["winter", "spring"],
    "subtropical": ["spring", "autumn"],
    "continental": ["summer"],
}
NEW_CITY_BASE_SCORE = 85  # below the hand-curated JSON cities

# The activities table mixes sights with bus companies, boat rentals and
# yearly festivals. Sights are put first; the rest is left out of the
# day plans (they still count in the "things to do" total).
SIGHT_WORDS = (
    "museum", "museu", "park", "parc", "garden", "house", "casa", "palace", "palau",
    "church", "kerk", "cathedral", "basilica", "synagogue", "mosque", "temple", "shrine",
    "tower", "torre", "market", "mercat", "square", "plaça", "plein", "bridge", "brug",
    "monument", "gallery", "castle", "hill", "beach", "harbour", "port", "rambla",
)
NOT_A_SIGHT_WORDS = (
    "bus", "boat", "rent", "company", "b.v.", "cruise", "segway", "festival", "week",
    "new year", "day", "fashion", "film", "event", "fira", "gym", "hall", "arena",
)

ACTIVITY_SLOTS = [("MORNING", "09:30 AM"), ("AFTERNOON", "02:00 PM"), ("EVENING", "06:30 PM")]


# ---------------------------------------------------------------------------
# Loading the team's backend modules (without editing them)
# ---------------------------------------------------------------------------

def _load_module(file_name, module_name):
    """Import a file from ../backend under a unique name.

    A plain "import planner" would pick up this Django app (also called
    planner), so the file is loaded by path instead.
    """
    path = BACKEND_DIR / file_name
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@lru_cache(maxsize=1)
def backend_planner():
    """Kaan's backend/planner.py, or None if it cannot be loaded."""
    try:
        return _load_module("planner.py", "team_backend_planner")
    except (FileNotFoundError, ImportError, SyntaxError) as error:
        logger.warning("backend/planner.py not loaded: %s", error)
        return None


@lru_cache(maxsize=1)
def backend_itinerary():
    """Kaan's backend/itinerary.py (Gemini AI day plans), or None."""
    try:
        return _load_module("itinerary.py", "team_backend_itinerary")
    except (FileNotFoundError, ImportError, SyntaxError) as error:
        logger.warning("backend/itinerary.py not loaded: %s", error)
        return None


def city_activities(city):
    """Activities of one database city, for the AI prompt (Kaan's data.load_activities)."""
    data_module = backend_data()
    if data_module is None or not hasattr(data_module, "load_activities") or not DB_PATH.exists():
        return []
    try:
        activities = data_module.load_activities(str(DB_PATH), city)
    except sqlite3.Error:
        return []
    # Sights first, transport and festivals left out, as for the database day plans.
    ranked = rank_activities(
        [{"name": a["name"], "is_free": a.get("cost") == 0, "hours": a.get("duration_hours"), **a} for a in activities]
    )
    return [{"name": a["name"], "cost": a.get("cost", 0), "duration_hours": a.get("duration_hours", 2)} for a in ranked]


@lru_cache(maxsize=1)
def backend_data():
    """Kaan's backend/data.py, or None if it cannot be loaded."""
    try:
        return _load_module("data.py", "team_backend_data")
    except (FileNotFoundError, ImportError, SyntaxError) as error:
        logger.warning("backend/data.py not loaded: %s", error)
        return None


# ---------------------------------------------------------------------------
# Money helpers
# ---------------------------------------------------------------------------

def current_rates():
    """(rates, info): live rates if available, otherwise USD_RATES."""
    return live_data.usd_rates(USD_RATES)


def rates_info():
    return current_rates()[1]


def to_usd(amount, currency_code):
    """Convert an amount in local currency to USD (rounded)."""
    rate = current_rates()[0].get(currency_code)
    if not rate:
        return None
    return round(amount / rate)


def budget_to_usd(amount, currency_code):
    """A budget typed in the display currency, in USD (kept within sensible limits)."""
    if not amount:
        return None
    usd = amount if currency_code == "USD" else to_usd(amount, currency_code)
    if usd is None:
        return None
    return min(max(usd, 100), 100000)


def from_usd(amount, currency_code):
    rate = current_rates()[0].get(currency_code, 1.0)
    return round(amount * rate)


def daily_spend_usd(destination):
    """Middle of the destination's daily budget range, in USD."""
    currency = destination.get("currency", {})
    daily = currency.get("daily_budget")
    if not daily:
        return None
    middle = (daily["min"] + daily["max"]) / 2
    return to_usd(middle, currency.get("code"))


# ---------------------------------------------------------------------------
# Reading the database
# ---------------------------------------------------------------------------

def _connect():
    """Open the database read-only, so the site can never change it."""
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


def _percentile_rows(rows, fractions=(0.25, 0.5, 0.75)):
    """Pick rows at given positions of a price-sorted list (cheap, typical, upper)."""
    if not rows:
        return []
    picked = []
    for fraction in fractions:
        row = rows[min(int(len(rows) * fraction), len(rows) - 1)]
        if row not in picked:
            picked.append(row)
    return picked


def _city_details(connection, destination_id, currency_code):
    """Hotels and activities of one database city, prices in USD."""
    hotel_rows = connection.execute(
        "SELECT name, price_per_night, star_rating, property_type FROM hotels "
        "WHERE destination_id = ? ORDER BY price_per_night",
        (destination_id,),
    ).fetchall()
    listings = [
        {
            "name": name,
            "neighborhood": property_type,
            "price": to_usd(price, currency_code),
            "rating": str(stars),
            "source": "database",
        }
        for name, price, stars, property_type in _percentile_rows(hotel_rows)
    ]

    activity_rows = connection.execute(
        "SELECT name, cost, duration_hours FROM activities WHERE destination_id = ? ORDER BY id",
        (destination_id,),
    ).fetchall()
    activities = [
        {"name": name, "is_free": cost == 0, "hours": hours}
        for name, cost, hours in activity_rows
    ]
    return listings, rank_activities(activities), len(activity_rows), len(hotel_rows)


def _has_word(name, words):
    lowered = name.lower()
    return any(word in lowered for word in words)


def rank_activities(activities):
    """Sights first, then other places; transport, rentals and events left out."""
    places = [a for a in activities if not _has_word(a["name"], NOT_A_SIGHT_WORDS)]
    sights = [a for a in places if _has_word(a["name"], SIGHT_WORDS)]
    others = [a for a in places if not _has_word(a["name"], SIGHT_WORDS)]
    return sights + others


@lru_cache(maxsize=1)
def load_database_cities():
    """All database cities, keyed by lower-case city name.

    The city list and the median hotel price come from Kaan's
    backend/data.py (load_destinations); hotels and activities are read
    here because data.py does not return them.
    """
    data_module = backend_data()
    if data_module is None or not DB_PATH.exists():
        return {}

    try:
        base_rows = data_module.load_destinations(str(DB_PATH))
        connection = _connect()
    except (FileNotFoundError, sqlite3.Error) as error:
        logger.warning("Database not loaded: %s", error)
        return {}

    cities = {}
    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(destinations)")}
        price_column = "currency" if "currency" in columns else "NULL"
        ids, price_codes = {}, {}
        for destination_id, city, price_code in connection.execute(
            f"SELECT id, city, {price_column} FROM destinations"
        ):
            ids[city.lower()] = destination_id
            price_codes[city.lower()] = price_code
        for row in base_rows:
            key = row["city"].lower()
            local_code = COUNTRY_CURRENCY.get(_country_key(row["country"]))
            # Furkan's newer database stores prices already in USD (currency
            # column); the older one stores them in the local currency.
            price_code = price_codes.get(key) or local_code
            if key not in ids or price_code is None:
                continue
            listings, activities, activity_count, listing_count = _city_details(
                connection, ids[key], price_code
            )
            cities[key] = {
                "city": row["city"],
                "country": display_country(row["country"]),
                "climate": row["climate"],
                "primary_vibe": row["primary_vibe"],
                "currency_code": local_code or price_code,
                "price_currency": price_code,
                "flight_cost_usd": row["avg_flight_cost"],
                "median_hotel_usd": to_usd(row["hotel_per_night"], price_code),
                "daily_spend_usd": row.get("avg_daily_spend"),
                "listing_count": listing_count,
                "listings": listings,
                "activities": activities,
                "activity_count": activity_count,
            }
    finally:
        connection.close()
    return cities


@lru_cache(maxsize=32)
def all_listings(city):
    """Every database listing for a city (by name), prices in USD, cheapest first."""
    db_city = load_database_cities().get(city.lower())
    if not db_city or not DB_PATH.exists():
        return ()
    code = db_city["price_currency"]
    connection = _connect()
    try:
        rows = connection.execute(
            "SELECT h.id, h.name, h.price_per_night, h.star_rating, h.property_type "
            "FROM hotels h JOIN destinations d ON d.id = h.destination_id "
            "WHERE lower(d.city) = ? ORDER BY h.price_per_night",
            (city.lower(),),
        ).fetchall()
    finally:
        connection.close()
    return tuple(
        {
            "stay_id": stay_id,
            "name": name,
            "neighborhood": property_type,
            "room_type": property_type,
            "price": to_usd(price, code),
            "rating": str(stars),
            "source": "database",
        }
        for stay_id, name, price, stars, property_type in rows
    )


def find_listing(city, stay_id):
    """One database listing by its id, or None."""
    try:
        stay_id = int(stay_id)
    except (TypeError, ValueError):
        return None
    return next((dict(s) for s in all_listings(city) if s["stay_id"] == stay_id), None)


# ---------------------------------------------------------------------------
# Combining the database with the JSON destinations
# ---------------------------------------------------------------------------

def _slug(text):
    return "-".join("".join(ch if ch.isalnum() else " " for ch in text.lower()).split())


def _activity_itinerary(activities):
    """Build up to 3 days (morning / afternoon / evening) from database activities."""
    days = []
    for day_index in range(3):
        chunk = activities[day_index * 3:(day_index + 1) * 3]
        if not chunk:
            break
        blocks = [
            {
                "period": period,
                "time": time,
                "activity": activity["name"],
                "detail": f"About {activity['hours']} h · "
                + ("free entry" if activity["is_free"] else "ticket required"),
            }
            for (period, time), activity in zip(ACTIVITY_SLOTS, chunk)
        ]
        days.append(
            {
                "day": day_index + 1,
                "title": " & ".join(activity["name"] for activity in chunk[:2]),
                "blocks": blocks,
            }
        )
    return days


def _budget_fit(median_usd):
    """Which budget tiers ($, $$, $$$) a typical stay suits."""
    if median_usd is None:
        return [2]
    if median_usd < 90:
        return [1, 2]
    if median_usd < 180:
        return [2]
    return [2, 3]


def _daily_budget(db_city, json_destinations):
    """Daily budget for a database city, in its local currency."""
    code = db_city["currency_code"]
    spend = db_city.get("daily_spend_usd")
    if spend:
        # Furkan's database gives a typical daily spend in USD; show a range around it.
        return {
            "min": from_usd(spend * 0.75, code),
            "max": from_usd(spend * 1.5, code),
            "note": "per person / day, from our travel database",
        }
    return _average_daily_budget(json_destinations, code)


def _average_daily_budget(json_destinations, currency_code):
    """Daily budget for a new city: the average of JSON cities with the same currency."""
    same = [
        d["currency"]["daily_budget"]
        for d in json_destinations
        if d["currency"]["code"] == currency_code
    ]
    if not same:
        default_usd = getattr(backend_planner(), "DEFAULT_DAILY_SPEND", 60)
        amount = from_usd(default_usd, currency_code)
        return {"min": amount, "max": amount * 2, "note": "per person / day, estimate"}
    return {
        "min": round(statistics.mean(b["min"] for b in same)),
        "max": round(statistics.mean(b["max"] for b in same)),
        "note": f"per person / day, average of other {currency_code} cities",
    }


def _new_city(db_city, json_destinations):
    """Turn a database-only city into a destination the templates can show."""
    code = db_city["currency_code"]
    vibe = VIBE_MAP.get(db_city["primary_vibe"].lower())
    return {
        "id": _slug(db_city["city"]),
        "city": db_city["city"],
        "country": db_city["country"],
        "name": f"{db_city['city']}, {db_city['country']}",
        "region": db_city["country"],
        "descriptor": f"{db_city['primary_vibe']} · {db_city['climate']} climate",
        "vibes": [vibe] if vibe else [],
        "related_vibes": [],
        "best_seasons": CLIMATE_SEASONS.get(db_city["climate"].lower(), []),
        "budget_fit": _budget_fit(db_city["median_hotel_usd"]),
        "base_score": NEW_CITY_BASE_SCORE,
        "seasons_estimated": True,
        "hotels": [dict(listing) for listing in db_city["listings"]],
        "itinerary": _activity_itinerary(db_city["activities"]),
        "currency": {
            "code": code,
            **CURRENCY_INFO.get(code, {"name": code, "symbol": ""}),
            "daily_budget": _daily_budget(db_city, json_destinations),
        },
        "source": "database",
    }


def combine_destinations(json_destinations):
    """JSON destinations plus database facts and database-only cities."""
    db_cities = load_database_cities()
    combined = []
    used = set()

    for destination in json_destinations:
        key = destination.get("city", "").lower()
        db_city = db_cities.get(key)
        if db_city:
            used.add(key)
            destination = {**destination, "db_info": db_city}
        combined.append(destination)

    for key, db_city in db_cities.items():
        if key not in used:
            combined.append({**_new_city(db_city, json_destinations), "db_info": db_city})

    return combined


# ---------------------------------------------------------------------------
# Trip total with the backend planner's formula
# ---------------------------------------------------------------------------

def _backend_destination(destination, hotel_price_usd):
    """The destination in the shape backend/planner.py expects."""
    db_info = destination.get("db_info") or {}
    backend_destination = {
        "avg_flight_cost": db_info.get("flight_cost_usd") or 0,
        "hotel_per_night": hotel_price_usd,
    }
    spend = daily_spend_usd(destination)
    if spend is not None:
        backend_destination["avg_daily_spend"] = spend
    return backend_destination


def budget_check(destination, hotel_price_usd, days, budget_usd):
    """Is the trip within the user's total budget? Uses planner.is_within_budget.

    Returns None when there is no budget or the backend planner is missing.
    """
    planner_module = backend_planner()
    if planner_module is None or hotel_price_usd is None or not budget_usd:
        return None
    answers = {"budget": budget_usd, "days": days}
    backend_destination = _backend_destination(destination, hotel_price_usd)
    total = round(planner_module.calculate_cost(answers, backend_destination))
    return {
        "budget_usd": budget_usd,
        "fits": planner_module.is_within_budget(answers, backend_destination),
        "difference_usd": abs(budget_usd - total),
        "includes_flight": bool(backend_destination["avg_flight_cost"]),
    }


def trip_total(destination, hotel_price_usd, days):
    """Full trip estimate in USD using planner.calculate_cost from backend/planner.py.

    Returns None when the backend planner is not available.
    """
    planner_module = backend_planner()
    if planner_module is None or hotel_price_usd is None:
        return None

    flight = (destination.get("db_info") or {}).get("flight_cost_usd")
    spend = daily_spend_usd(destination)
    backend_destination = _backend_destination(destination, hotel_price_usd)
    total = planner_module.calculate_cost({"days": days}, backend_destination)
    return {
        "total_usd": round(total),
        "flight_usd": flight,
        "includes_flight": bool(flight),
        "daily_spend_usd": spend,
    }
