"""Extra trip details shown on the pages: trip length, hotels, routes and costs.

This module only prepares data for the templates. It does not choose or rank
destinations: the recommendation logic stays in views.py (score_destination,
filter_destinations, pick_destinations) so it can be changed independently.
"""

import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop, ngettext

# Season names shown in lists like "Spring, Autumn" (translated when shown).
SEASON_NAMES = {
    "spring": gettext_noop("Spring"),
    "summer": gettext_noop("Summer"),
    "autumn": gettext_noop("Autumn"),
    "winter": gettext_noop("Winter"),
}

SEASON_ORDER = ["spring", "summer", "autumn", "winter"]

DEFAULT_DAYS = 7
MIN_DAYS = 1
MAX_DAYS = 21


# ---------------------------------------------------------------------------
# Query string helpers
# ---------------------------------------------------------------------------

def parse_int(raw, default, low, high):
    """Turn a GET value into an int inside [low, high], or use the default."""
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return min(max(value, low), high)


def parse_days(request):
    """Read the trip length from the query string."""
    return parse_int(request.GET.get("days"), DEFAULT_DAYS, MIN_DAYS, MAX_DAYS)


MIN_BUDGET_USD = 100
MAX_BUDGET_USD = 100000
MAX_BUDGET_AMOUNT = 10_000_000  # in the display currency (lira amounts are large)


def parse_budget_amount(request):
    """Optional total trip budget as typed, in the display currency; None if empty."""
    raw = (request.GET.get("max_budget") or "").strip()
    if not raw:
        return None
    return parse_int(raw, None, 1, MAX_BUDGET_AMOUNT)


def build_query(**params):
    """Build a query string; empty values (like no budget) are left out."""
    params = {key: value for key, value in params.items() if value not in (None, "")}
    return urllib.parse.urlencode(params)


# ---------------------------------------------------------------------------
# Photos
# ---------------------------------------------------------------------------

def fetch_all(lookup, items):
    """Run lookup(item) for every item at the same time.

    Used for the city photos: fetching them one after another could make the
    page wait several seconds per card when the photo service is slow.
    """
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=len(items)) as pool:
        return list(pool.map(lookup, items))


# ---------------------------------------------------------------------------
# Match explanation
# ---------------------------------------------------------------------------

def match_percent(score, max_score):
    """Turn a score into a percentage of the best possible score."""
    if max_score <= 0:
        return 0
    return round(score * 100 / max_score)


def vibe_fit(destination, vibe):
    """Return "full", "partial" or "none" for how well the vibe matches."""
    if vibe in destination.get("vibes", []):
        return "full"
    if vibe in destination.get("related_vibes", []):
        return "partial"
    return "none"


def join_words(words):
    """["a", "b", "c"] -> "a, b and c" (the "and" is translated)."""
    if len(words) == 1:
        return words[0]
    return _("%(first)s and %(last)s") % {"first": ", ".join(words[:-1]), "last": words[-1]}


def build_summary(destination, vibe, vibe_text, budget, budget_text, season, season_text=None):
    """Explain in one sentence what matches the user's choices and what does not."""
    season_text = season_text or season
    matched, missed = [], []

    fit = vibe_fit(destination, vibe)
    if fit == "full":
        matched.append(_("%(style)s travel") % {"style": vibe_text})
    elif fit == "partial":
        matched.append(_("some %(style)s options") % {"style": vibe_text})
    else:
        missed.append(_("%(style)s travel") % {"style": vibe_text})

    spending = _("%(tier)s spending") % {"tier": budget_text}
    (matched if budget in destination.get("budget_fit", []) else missed).append(spending)

    # English needs "an autumn trip" but "a spring trip"; other languages ignore this.
    if season[:1] in "aeiou":
        trip = _("an %(season)s trip") % {"season": season_text}
    else:
        trip = _("a %(season)s trip") % {"season": season_text}
    (matched if season in destination.get("best_seasons", []) else missed).append(trip)

    parts = []
    if matched:
        parts.append(_("Good for %(things)s.") % {"things": join_words(matched)})
    if missed:
        parts.append(_("Less ideal for %(things)s.") % {"things": join_words(missed)})
    return " ".join(parts)


def best_seasons_display(destination):
    """Best seasons in calendar order, e.g. "Spring, Autumn" (translated)."""
    seasons = destination.get("best_seasons", [])
    return ", ".join(_(SEASON_NAMES[s]) for s in SEASON_ORDER if s in seasons)


def build_dates(destination, season, days):
    """Pick the travel window and make its note match the chosen trip length."""
    windows = destination.get("date_windows") or {}
    window = dict(windows.get(season) or windows.get("flexible") or {})
    if not window:
        return {}
    note_parts = window.get("note", "").split(" · ", 1)
    label = ngettext("%(count)s day", "%(count)s days", days) % {"count": days}
    if len(note_parts) == 2 and note_parts[0].endswith("days"):
        window["note"] = f"{label} · {note_parts[1]}"
    return window


# ---------------------------------------------------------------------------
# Maps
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


def maps_embed_place(query):
    """Google Maps page that can be shown inside an <iframe> (no API key needed)."""
    return "https://maps.google.com/maps?" + urllib.parse.urlencode(
        {"q": query, "z": 14, "output": "embed"}
    )


def maps_embed_route(origin, stops):
    """Embeddable walking route: origin -> stops -> back to origin."""
    destinations = " to:".join(stops + [origin])
    return "https://maps.google.com/maps?" + urllib.parse.urlencode(
        {"saddr": origin, "daddr": destinations, "dirflg": "w", "output": "embed"}
    )


def build_map_views(request, destination, hotel, routes):
    """Map choices for the page: the hotel, then one per itinerary day.

    The current choice comes from ?map=hotel|1|2|3; each choice links back
    to the same page with only that value changed.
    """
    city = destination.get("city", "")
    country = destination.get("country", "")
    if hotel:
        base = ", ".join(p for p in (hotel["name"], hotel.get("neighborhood"), city, country) if p)
        hotel_label = hotel["name"]
    else:
        base = f"{city}, {country}"
        hotel_label = city

    views = [{"key": "hotel", "label": f"📍 {hotel_label}", "url": maps_embed_place(base)}]
    route_label = _("Day %(number)s route")
    for day in routes:
        stops = [f"{block['activity']}, {city}, {country}" for block in day.get("blocks", [])]
        views.append(
            {"key": str(day["day"]), "label": route_label % {"number": day["day"]}, "url": maps_embed_route(base, stops)}
        )

    chosen = request.GET.get("map", "hotel")
    if chosen not in {view["key"] for view in views}:
        chosen = "hotel"
    for view in views:
        params = request.GET.copy()
        params["map"] = view["key"]
        view["query"] = params.urlencode()
        view["is_active"] = view["key"] == chosen
    active = next(view for view in views if view["is_active"])
    return views, active


# ---------------------------------------------------------------------------
# Hotels, routes and costs
# ---------------------------------------------------------------------------

def prepare_hotels(destination, budget):
    """Sort hotels by price, add map links, and pick one for the budget tier.

    $ gets the cheapest stay, $$ the middle one and $$$ the priciest.
    Returns (hotels, recommended_hotel).
    """
    city = destination.get("city", "")
    country = destination.get("country", "")
    hotels = sorted(destination.get("hotels", []), key=lambda hotel: hotel["price"])
    if not hotels:
        return [], None

    recommended_index = min(max(budget - 1, 0), len(hotels) - 1)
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


def select_hotel(hotels, recommended, raw_index):
    """Return the hotel the user picked on the page, or the recommended one."""
    if not hotels:
        return None
    default = recommended["index"] if recommended else 0
    index = parse_int(raw_index, default, 0, len(hotels) - 1)
    return hotels[index]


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
        blocks = day.get("blocks", [])
        stops = [f"{block['activity']}, {city}, {country}" for block in blocks]
        routes.append(
            {
                **day,
                "base_name": base_name,
                "stop_names": [block["activity"] for block in blocks],
                "route_url": maps_route_url(base, stops, base),
            }
        )
    return routes


def build_cost(destination, hotel, days):
    """Estimate trip cost for the chosen length and hotel.

    A trip of N days has N - 1 nights. Hotel prices in the data are in USD
    while daily budgets are in the local currency, so the two are shown
    separately instead of being added with a made-up exchange rate.
    Flights are not included.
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
        "hotel_total": hotel_total,
        "spend_display": f"{symbol}{daily['min'] * days:,} – {symbol}{daily['max'] * days:,}",
        "currency_code": currency["code"],
    }


def build_trip_plan(destination, hotels, recommended, raw_hotel_index, days):
    """Everything the detail page needs for the hotel choice, costs and routes."""
    selected = select_hotel(hotels, recommended, raw_hotel_index)
    for hotel in hotels:
        hotel["is_selected"] = hotel is selected

    itinerary_days = len(destination.get("itinerary", []))
    return {
        "selected_hotel": selected,
        "routes": build_routes(destination, selected, days),
        "cost": build_cost(destination, selected, days),
        "planned_days": min(days, itinerary_days),
        "free_days": max(days - itinerary_days, 0),
    }
