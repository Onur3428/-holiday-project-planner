import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.http import Http404
from django.shortcuts import render

VIBE_LABELS = {
    "cultural": "Cultural City",
    "relaxing": "Relaxing Beach",
    "nature": "Nature & Adventure",
    "food": "Food & Culinary",
}
BUDGET_LABELS = {1: "value-conscious", 2: "mid-range", 3: "premium"}
SEASON_LABELS = {
    "spring": "spring",
    "summer": "summer",
    "autumn": "autumn",
    "winter": "winter",
}
SEASON_ORDER = list(SEASON_LABELS)
ANY = "any"
MAX_RESULTS = 6

# Scoring weights. MAX_SCORE is the best possible total, used for the match %.
VIBE_POINTS = 4
RELATED_VIBE_POINTS = 1
SEASON_POINTS = 4
BUDGET_POINTS = 3
MAX_SCORE = VIBE_POINTS + SEASON_POINTS + BUDGET_POINTS

DEFAULT_DAYS = 7
MIN_DAYS = 1
MAX_DAYS = 21

IMAGE_TIMEOUT = 3
WIKI_TITLES = {
    "istanbul": "Istanbul",
    "cappadocia": "Cappadocia",
    "antalya": "Antalya",
    "izmir-ephesus": "Ephesus",
    "kyoto": "Kyoto",
    "tokyo": "Tokyo",
    "rome": "Rome",
    "florence": "Florence",
    "lisbon": "Lisbon",
    "porto": "Porto",
    "chiang-mai": "Chiang_Mai",
    "bangkok": "Bangkok",
}

# Only successful lookups are cached, so a temporary network error does not
# leave a city without a photo until the server restarts.
_image_cache = {}


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def get_city_image(dest_id, fallback_city=""):
    """Fetch a real city photo URL from the Wikipedia REST API."""
    if dest_id in _image_cache:
        return _image_cache[dest_id]

    title = WIKI_TITLES.get(dest_id) or fallback_city.replace(" ", "_")
    if not title:
        return ""
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title)}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "TravelAdvisorStudentProject/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=IMAGE_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception:
        return ""

    original = data.get("originalimage", {}).get("source", "")
    thumbnail = data.get("thumbnail", {}).get("source", "")
    image = original if original and not original.lower().endswith(".svg") else thumbnail
    if image:
        _image_cache[dest_id] = image
    return image


def get_images(destinations):
    """Look up photos for several destinations at the same time.

    Fetching one after another could make the page wait several seconds per
    card when Wikipedia is slow; in parallel the wait is at most one timeout.
    """
    def lookup(destination):
        return destination.get("image_url") or get_city_image(
            destination["id"], destination.get("city", "")
        )

    if not destinations:
        return []
    with ThreadPoolExecutor(max_workers=len(destinations)) as pool:
        return list(pool.map(lookup, destinations))


@lru_cache(maxsize=1)
def load_destinations():
    """Read the curated destination data once, entirely on the server."""
    path = Path(settings.BASE_DIR) / "data" / "destinations.json"
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)["destinations"]


@lru_cache(maxsize=1)
def get_filter_options():
    """Build the currency and country choices used by the GET form."""
    destinations = load_destinations()
    currencies = {}
    for destination in destinations:
        currency = destination["currency"]
        currencies.setdefault(
            currency["code"],
            {
                "code": currency["code"],
                "name": currency["name"],
                "symbol": currency["symbol"],
            },
        )
    countries = sorted({destination["country"] for destination in destinations})
    return sorted(currencies.values(), key=lambda item: item["code"]), countries


# ---------------------------------------------------------------------------
# Reading the user's choices
# ---------------------------------------------------------------------------

def parse_int(raw, default, low, high):
    """Turn a GET value into an int inside [low, high], or use the default."""
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return min(max(value, low), high)


def parse_preferences(request):
    """Read and validate every preference from the query string."""
    currency_options, country_options = get_filter_options()
    valid_currencies = {option["code"] for option in currency_options}

    vibe = request.GET.get("vibe", "cultural")
    season = request.GET.get("season", "spring")
    currency = request.GET.get("currency", ANY)
    country = request.GET.get("country", ANY)
    budget = parse_int(request.GET.get("budget"), 2, 0, 99)

    return {
        "vibe": vibe if vibe in VIBE_LABELS else "cultural",
        "budget": budget if budget in BUDGET_LABELS else 2,
        "season": season if season in SEASON_LABELS else "spring",
        "currency": currency if currency in valid_currencies else ANY,
        "country": country if country in country_options else ANY,
        "days": parse_int(request.GET.get("days"), DEFAULT_DAYS, MIN_DAYS, MAX_DAYS),
    }


def preference_query(prefs, **extra):
    """Build a query string that keeps every choice when moving between pages."""
    params = {**prefs, **extra}
    return urllib.parse.urlencode(params)


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

def score_destination(destination, vibe, budget, season):
    """Transparent server-side scoring for vibe, budget, and season."""
    score = 0

    if vibe in destination.get("vibes", []):
        score += VIBE_POINTS
    elif vibe in destination.get("related_vibes", []):
        score += RELATED_VIBE_POINTS

    if season in destination.get("best_seasons", []):
        score += SEASON_POINTS

    if budget in destination.get("budget_fit", []):
        score += BUDGET_POINTS

    return score


def filter_destinations(destinations, currency, country):
    """Apply the currency and country GET filters before scoring."""
    return [
        destination
        for destination in destinations
        if (currency == ANY or destination["currency"]["code"] == currency)
        and (country == ANY or destination["country"] == country)
    ]


def pick_destinations(prefs):
    """Filter, rank, and limit destinations without any client-side code."""
    matches = filter_destinations(load_destinations(), prefs["currency"], prefs["country"])
    ranked = sorted(
        matches,
        key=lambda item: (
            score_destination(item, prefs["vibe"], prefs["budget"], prefs["season"]),
            item.get("base_score", 0),
        ),
        reverse=True,
    )
    return ranked[:MAX_RESULTS], len(matches)


def vibe_fit(destination, vibe):
    """Return "full", "partial" or "none" for how well the vibe matches."""
    if vibe in destination.get("vibes", []):
        return "full"
    if vibe in destination.get("related_vibes", []):
        return "partial"
    return "none"


def build_summary(destination, prefs):
    """Explain in one sentence what matches and what does not."""
    vibe_text = VIBE_LABELS[prefs["vibe"]].lower()
    fit = vibe_fit(destination, prefs["vibe"])
    matched, missed = [], []

    if fit == "full":
        matched.append(f"{vibe_text} travel")
    elif fit == "partial":
        matched.append(f"some {vibe_text} options")
    else:
        missed.append(f"{vibe_text} travel")

    if prefs["budget"] in destination.get("budget_fit", []):
        matched.append(f"{BUDGET_LABELS[prefs['budget']]} spending")
    else:
        missed.append(f"{BUDGET_LABELS[prefs['budget']]} spending")

    if prefs["season"] in destination.get("best_seasons", []):
        matched.append(f"a {prefs['season']} trip")
    else:
        missed.append(f"a {prefs['season']} trip")

    parts = []
    if matched:
        parts.append("Good for " + join_words(matched) + ".")
    if missed:
        parts.append("Less ideal for " + join_words(missed) + ".")
    return " ".join(parts)


def join_words(words):
    """["a", "b", "c"] -> "a, b and c"."""
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + " and " + words[-1]


# ---------------------------------------------------------------------------
# Hotels, routes and costs
# ---------------------------------------------------------------------------

def maps_search_url(*parts):
    """Google Maps link that searches for a place."""
    query = ", ".join(part for part in parts if part)
    return "https://www.google.com/maps/search/?" + urllib.parse.urlencode(
        {"api": 1, "query": query}
    )


def maps_route_url(origin, stops, destination, travelmode="walking"):
    """Google Maps directions link: origin -> every stop -> destination."""
    params = {
        "api": 1,
        "origin": origin,
        "destination": destination,
        "travelmode": travelmode,
    }
    if stops:
        params["waypoints"] = "|".join(stops)
    return "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(params)


def prepare_hotels(destination, budget):
    """Sort hotels by price, add map links, and pick one for the budget tier.

    $ gets the cheapest stay, $$ the middle one and $$$ the priciest.
    """
    city = destination.get("city", "")
    country = destination.get("country", "")
    hotels = sorted(destination.get("hotels", []), key=lambda hotel: hotel["price"])
    if not hotels:
        return [], None

    recommended_index = min(budget - 1, len(hotels) - 1)
    prepared = []
    for index, hotel in enumerate(hotels):
        prepared.append(
            {
                **hotel,
                "index": index,
                "is_recommended": index == recommended_index,
                "map_url": maps_search_url(hotel["name"], hotel.get("neighborhood"), city, country),
            }
        )
    return prepared, prepared[recommended_index]


def build_routes(destination, hotel, days):
    """Build one walking route per itinerary day, starting and ending at the hotel."""
    city = destination.get("city", "")
    country = destination.get("country", "")
    if hotel:
        base = ", ".join(p for p in (hotel["name"], hotel.get("neighborhood"), city, country) if p)
        base_name = hotel["name"]
    else:
        base = f"{city}, {country}"
        base_name = city

    routes = []
    for day in destination.get("itinerary", [])[:days]:
        stops = [f"{block['activity']}, {city}, {country}" for block in day.get("blocks", [])]
        routes.append(
            {
                **day,
                "base_name": base_name,
                "stop_names": [block["activity"] for block in day.get("blocks", [])],
                "route_url": maps_route_url(base, stops, base),
            }
        )
    return routes


def build_cost(destination, hotel, days):
    """Estimate trip cost for the chosen length and hotel.

    Same rule as the backend planner: a trip of N days has N - 1 nights.
    Hotel prices in the data are in USD while daily budgets are in the
    local currency, so the two are shown separately instead of being added
    with a made-up exchange rate. Flights are not included.
    """
    nights = max(days - 1, 0)
    currency = destination["currency"]
    symbol = currency["symbol"]
    daily = currency["daily_budget"]
    hotel_total = hotel["price"] * nights if hotel else 0
    return {
        "days": days,
        "nights": nights,
        "hotel_name": hotel["name"] if hotel else "",
        "hotel_price": hotel["price"] if hotel else 0,
        "hotel_total_display": f"${hotel_total:,}",
        "spend_display": f"{symbol}{daily['min'] * days:,} – {symbol}{daily['max'] * days:,}",
        "currency_code": currency["code"],
    }


def build_dates(destination, season, days):
    """Pick the travel window and make its note match the chosen trip length."""
    window = dict(destination["date_windows"].get(season) or destination["date_windows"]["flexible"])
    note_parts = window.get("note", "").split(" · ", 1)
    label = f"{days} day" if days == 1 else f"{days} days"
    if len(note_parts) == 2 and note_parts[0].endswith("days"):
        window["note"] = f"{label} · {note_parts[1]}"
    return window


# ---------------------------------------------------------------------------
# Presentation
# ---------------------------------------------------------------------------

def decorate_destination(destination, prefs, image_url=""):
    """Add presentation-ready values that templates can render directly."""
    vibe, budget, season = prefs["vibe"], prefs["budget"], prefs["season"]
    score = score_destination(destination, vibe, budget, season)
    budget_info = destination["currency"]["daily_budget"]
    symbol = destination["currency"]["symbol"]
    hotels, recommended_hotel = prepare_hotels(destination, budget)
    fit = vibe_fit(destination, vibe)

    return {
        **destination,
        "image_url": image_url,
        "match_score": round(score * 100 / MAX_SCORE),
        "dates": build_dates(destination, season, prefs["days"]),
        "vibe_label": VIBE_LABELS[vibe],
        "vibe_fit": fit,
        "destination_vibe_labels": [VIBE_LABELS[v] for v in destination.get("vibes", []) if v in VIBE_LABELS],
        "budget_label": BUDGET_LABELS[budget],
        "budget_fits": budget in destination.get("budget_fit", []),
        "season_label": SEASON_LABELS[season],
        "season_fits": season in destination.get("best_seasons", []),
        "best_seasons_display": ", ".join(
            s.capitalize() for s in SEASON_ORDER if s in destination.get("best_seasons", [])
        ),
        "daily_budget_display": (
            f"{symbol}{budget_info['min']:,} – {symbol}{budget_info['max']:,}"
        ),
        "hotels": hotels,
        "cheapest_hotel": hotels[0] if hotels else None,
        "recommended_hotel": recommended_hotel,
        "map_url": maps_search_url(destination.get("city"), destination.get("country")),
        "summary": build_summary(destination, prefs),
    }


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def home(request):
    """Render the preference form and server-rendered destination cards."""
    currency_options, country_options = get_filter_options()
    prefs = parse_preferences(request)

    ranked, match_count = pick_destinations(prefs)
    images = get_images(ranked)
    query = preference_query(prefs)
    destinations = []
    for destination, image in zip(ranked, images):
        decorated = decorate_destination(destination, prefs, image)
        decorated["detail_query"] = query
        destinations.append(decorated)

    context = {
        "destinations": destinations,
        "currency_options": currency_options,
        "country_options": country_options,
        **prefs,
        "budget": str(prefs["budget"]),
        "min_days": MIN_DAYS,
        "max_days": MAX_DAYS,
        "destination_count": len(load_destinations()),
        "match_count": match_count,
        "budget_label": BUDGET_LABELS[prefs["budget"]],
        "season_label": SEASON_LABELS[prefs["season"]],
        "vibe_label": VIBE_LABELS[prefs["vibe"]],
    }
    return render(request, "home.html", context)


def about(request):
    """Render the About Us / How It Works page."""
    currency_options, country_options = get_filter_options()
    return render(
        request,
        "about.html",
        {
            "destination_count": len(load_destinations()),
            "currency_count": len(currency_options),
            "country_count": len(country_options),
        },
    )


def destination_detail(request, dest_id):
    """Render a dedicated detail page for a single destination."""
    destination = next((d for d in load_destinations() if d["id"] == dest_id), None)
    if destination is None:
        raise Http404("Destination not found")

    prefs = parse_preferences(request)
    decorated = decorate_destination(destination, prefs, get_images([destination])[0])

    # The user can pick another hotel on the page; routes and costs follow it.
    hotels = decorated["hotels"]
    selected_index = parse_int(
        request.GET.get("hotel"),
        decorated["recommended_hotel"]["index"] if hotels else 0,
        0,
        max(len(hotels) - 1, 0),
    )
    selected_hotel = hotels[selected_index] if hotels else None
    for hotel in hotels:
        hotel["is_selected"] = hotel is selected_hotel
        hotel["select_query"] = preference_query(prefs, hotel=hotel["index"])

    itinerary_days = len(destination.get("itinerary", []))
    planned_days = min(prefs["days"], itinerary_days)

    return render(
        request,
        "destination_detail.html",
        {
            "destination": decorated,
            **prefs,
            "budget": str(prefs["budget"]),
            "back_query": preference_query(prefs),
            "selected_hotel": selected_hotel,
            "routes": build_routes(destination, selected_hotel, prefs["days"]),
            "cost": build_cost(destination, selected_hotel, prefs["days"]),
            "planned_days": planned_days,
            "free_days": max(prefs["days"] - itinerary_days, 0),
            "min_days": MIN_DAYS,
            "max_days": MAX_DAYS,
        },
    )
