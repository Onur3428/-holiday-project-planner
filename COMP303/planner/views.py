import json
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.shortcuts import render
from django.http import Http404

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
ANY = "any"
MAX_RESULTS = 6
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


@lru_cache(maxsize=64)
def get_city_image(dest_id, fallback_city=""):
    """Fetch and cache a real city photo URL from Wikipedia REST API."""
    title = WIKI_TITLES.get(dest_id) or fallback_city.replace(" ", "_")
    if not title:
        return ""
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title)}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "TravelAdvisorStudentProject/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode("utf-8"))
            original = data.get("originalimage", {}).get("source", "")
            thumbnail = data.get("thumbnail", {}).get("source", "")
            if original and not original.lower().endswith(".svg"):
                return original
            return thumbnail
    except Exception:
        return ""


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


def score_destination(destination, vibe, budget, season):
    """Transparent server-side scoring for vibe, budget, and season."""
    score = 0

    if vibe in destination.get("vibes", []):
        score += 4
    elif vibe in destination.get("related_vibes", []):
        score += 1

    if season in destination.get("best_seasons", []):
        score += 4

    if budget in destination.get("budget_fit", []):
        score += 3

    return score


def filter_destinations(destinations, currency, country):
    """Apply the currency and country GET filters before scoring."""
    return [
        destination
        for destination in destinations
        if (currency == ANY or destination["currency"]["code"] == currency)
        and (country == ANY or destination["country"] == country)
    ]


def pick_destinations(vibe, budget, season, currency, country):
    """Filter, rank, and limit destinations without any client-side code."""
    matches = filter_destinations(load_destinations(), currency, country)
    ranked = sorted(
        matches,
        key=lambda item: (
            score_destination(item, vibe, budget, season),
            item.get("base_score", 0),
        ),
        reverse=True,
    )
    return ranked[:MAX_RESULTS], len(matches)


def decorate_destination(destination, vibe, budget, season):
    """Add presentation-ready values that templates can render directly."""
    score = score_destination(destination, vibe, budget, season)
    date_window = destination["date_windows"].get(season) or destination["date_windows"]["flexible"]
    budget_info = destination["currency"]["daily_budget"]
    symbol = destination["currency"]["symbol"]
    image_url = destination.get("image_url") or get_city_image(
        destination["id"], destination.get("city", "")
    )

    return {
        **destination,
        "image_url": image_url,
        "match_score": min(98, 82 + score),
        "dates": date_window,
        "vibe_label": VIBE_LABELS[vibe],
        "budget_label": BUDGET_LABELS[budget],
        "season_label": SEASON_LABELS[season],
        "daily_budget_display": (
            f"{symbol}{budget_info['min']:,} – {symbol}{budget_info['max']:,}"
        ),
        "summary": (
            f"Matched for {VIBE_LABELS[vibe].lower()} travel, "
            f"{BUDGET_LABELS[budget]} spending, and a {SEASON_LABELS[season]} window."
        ),
    }


def home(request):
    """Render the preference form and server-rendered destination cards."""
    currency_options, country_options = get_filter_options()
    valid_currencies = {option["code"] for option in currency_options}
    valid_countries = set(country_options)

    vibe = request.GET.get("vibe", "cultural")
    budget_raw = request.GET.get("budget", "2")
    season = request.GET.get("season", "spring")
    currency = request.GET.get("currency", ANY)
    country = request.GET.get("country", ANY)

    if vibe not in VIBE_LABELS:
        vibe = "cultural"
    try:
        budget = int(budget_raw)
    except (TypeError, ValueError):
        budget = 2
    if budget not in BUDGET_LABELS:
        budget = 2
    if season not in SEASON_LABELS:
        season = "spring"
    if currency != ANY and currency not in valid_currencies:
        currency = ANY
    if country != ANY and country not in valid_countries:
        country = ANY

    ranked, match_count = pick_destinations(vibe, budget, season, currency, country)
    destinations = [
        decorate_destination(destination, vibe, budget, season) for destination in ranked
    ]

    context = {
        "destinations": destinations,
        "currency_options": currency_options,
        "country_options": country_options,
        "vibe": vibe,
        "budget": str(budget),
        "season": season,
        "currency": currency,
        "country": country,
        "destination_count": len(load_destinations()),
        "match_count": match_count,
        "budget_label": BUDGET_LABELS[budget],
        "season_label": SEASON_LABELS[season],
        "vibe_label": VIBE_LABELS[vibe],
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
    destinations = load_destinations()
    destination = next((d for d in destinations if d["id"] == dest_id), None)
    if destination is None:
        raise Http404("Destination not found")

    vibe = request.GET.get("vibe", "cultural")
    budget_raw = request.GET.get("budget", "2")
    season = request.GET.get("season", "spring")

    if vibe not in VIBE_LABELS:
        vibe = "cultural"
    try:
        budget = int(budget_raw)
    except (TypeError, ValueError):
        budget = 2
    if budget not in BUDGET_LABELS:
        budget = 2
    if season not in SEASON_LABELS:
        season = "spring"

    decorated = decorate_destination(destination, vibe, budget, season)

    return render(
        request,
        "destination_detail.html",
        {
            "destination": decorated,
            "vibe": vibe,
            "budget": str(budget),
            "season": season,
        },
    )