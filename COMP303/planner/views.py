import datetime
import json
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.shortcuts import redirect, render
from django.http import Http404, HttpResponse
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.utils.translation import gettext as _
from django.utils.translation import get_language, gettext_lazy, gettext_noop

from . import calendar_export, integration, live_data, packing, theme, travel_history
from . import trip_details as td
from .itinerary_ai import generate_itinerary

VIBE_LABELS = {
    "cultural": gettext_lazy("Cultural City"),
    "relaxing": gettext_lazy("Relaxing Beach"),
    "nature": gettext_lazy("Nature & Adventure"),
    "food": gettext_lazy("Food & Culinary"),
}
# Names of the extra styles in data/extra_vibes.json, listed here so the
# translation tools find them.
EXTRA_STYLE_NAMES = (
    gettext_noop("Nightlife & Fun"),
    gettext_noop("Romantic Getaway"),
    gettext_noop("Family Friendly"),
)


def _load_extra_vibes():
    """Extra travel styles and city tags from data/extra_vibes.json (optional file)."""
    path = Path(settings.BASE_DIR) / "data" / "extra_vibes.json"
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, ValueError):
        return {"styles": {}, "destinations": {}}


EXTRA_VIBES = _load_extra_vibes()
VIBE_LABELS.update(
    {key: gettext_lazy(label) for key, label in EXTRA_VIBES.get("styles", {}).items()}
)
BUDGET_LABELS = {
    1: gettext_lazy("value-conscious"),
    2: gettext_lazy("mid-range"),
    3: gettext_lazy("premium"),
}
SEASON_LABELS = {
    "spring": gettext_lazy("spring"),
    "summer": gettext_lazy("summer"),
    "autumn": gettext_lazy("autumn"),
    "winter": gettext_lazy("winter"),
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


_image_cache = {}


def get_city_image(dest_id, fallback_city=""):
    """Fetch and cache a real city photo URL from Wikipedia REST API.

    Only successful lookups are cached, so a temporary network error does
    not leave a city without a photo until the server restarts.
    """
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
        with urllib.request.urlopen(req, timeout=3) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception:
        return ""
    original = data.get("originalimage", {}).get("source", "")
    thumbnail = data.get("thumbnail", {}).get("source", "")
    image = original if original and not original.lower().endswith(".svg") else thumbnail
    if image:
        _image_cache[dest_id] = image
    return image


def destination_image(destination):
    """Photo for one destination: its own image_url, or one from Wikipedia."""
    return destination.get("image_url") or get_city_image(
        destination["id"], destination.get("city", "")
    )


@lru_cache(maxsize=1)
def load_destinations():
    """Read the destination data once, entirely on the server.

    The curated JSON cities are combined with the team database
    (backend/travel_planner.db) by integration.combine_destinations.
    """
    path = Path(settings.BASE_DIR) / "data" / "destinations.json"
    with path.open(encoding="utf-8") as handle:
        curated = json.load(handle)["destinations"]
    # More curated cities, kept in their own file so destinations.json stays as the team wrote it.
    extra_path = Path(settings.BASE_DIR) / "data" / "extra_destinations.json"
    if extra_path.exists():
        with extra_path.open(encoding="utf-8") as handle:
            known = {d["id"] for d in curated}
            curated += [d for d in json.load(handle)["destinations"] if d["id"] not in known]
    return add_extra_vibes(integration.combine_destinations(curated))


def add_extra_vibes(destinations):
    """Add the tags from data/extra_vibes.json to each destination's vibe lists."""
    tags = EXTRA_VIBES.get("destinations", {})
    result = []
    for destination in destinations:
        extra = tags.get(destination["id"])
        if extra:
            vibes = list(destination.get("vibes", []))
            related = list(destination.get("related_vibes", []))
            vibes += [v for v in extra.get("vibes", []) if v not in vibes]
            related += [v for v in extra.get("related_vibes", []) if v not in vibes + related]
            destination = {**destination, "vibes": vibes, "related_vibes": related}
        result.append(destination)
    return result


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


RESULT_SORTS = {"match": gettext_lazy("Best match"), "price": gettext_lazy("Cheapest trip")}


def pick_with_options(
    vibe, budget, season, currency, country, days, max_budget, order, fits_only, history=None
):
    """Like pick_destinations, plus the visitor's options and travel history.

    The order starts from the same ranking as pick_destinations (score, then
    base_score). The travel history adds a small bonus to the score; the
    other options only filter or re-sort that list.
    """
    everything = load_destinations()
    matches = filter_destinations(everything, currency, country)
    bonus = {}
    if history and history.is_active:
        matches = [item for item in matches if travel_history.keep(item, history, country)]
        bonus = {
            item["id"]: travel_history.assess(item, history, everything, VIBE_LABELS)[0]
            for item in matches
        }
    ranked = sorted(
        matches,
        key=lambda item: (
            score_destination(item, vibe, budget, season) + bonus.get(item["id"], 0),
            item.get("base_score", 0),
        ),
        reverse=True,
    )
    estimated = []
    for item in ranked:
        hotel = td.prepare_hotels(item, budget)[1]
        price = hotel["price"] if hotel else None
        total = integration.trip_total(item, price, days)
        check = integration.budget_check(item, price, days, max_budget)
        if fits_only and not (check and check["fits"]):
            continue
        estimated.append((item, total["total_usd"] if total else None))

    if order == "price":
        # Stable sort: equal totals keep their match order; unknown totals last.
        estimated.sort(key=lambda pair: (pair[1] is None, pair[1] or 0))
    chosen = [item for item, _ in estimated]
    return chosen[:MAX_RESULTS], len(chosen)


def translated_weather(dest_id):
    """Current weather with its description in the visitor's language."""
    weather = live_data.weather_for(dest_id)
    if not weather:
        return None
    return {**weather, "condition": _(weather["condition"])}


def decorate_destination(destination, vibe, budget, season, days=td.DEFAULT_DAYS, image_url=None):
    """Add presentation-ready values that templates can render directly."""
    score = score_destination(destination, vibe, budget, season)
    # Best possible score for these choices, so the % follows score_destination
    # even if its weights change.
    best_score = score_destination(
        {"vibes": [vibe], "best_seasons": [season], "budget_fit": [budget]},
        vibe, budget, season,
    )
    budget_info = destination["currency"]["daily_budget"]
    symbol = destination["currency"]["symbol"]
    if image_url is None:
        image_url = destination_image(destination)
    hotels, recommended_hotel = td.prepare_hotels(destination, budget)

    return {
        **destination,
        "image_url": image_url,
        "live_weather": translated_weather(destination["id"]),
        "match_score": td.match_percent(score, best_score),
        "dates": td.build_dates(destination, season, days),
        "vibe_label": str(VIBE_LABELS[vibe]),
        "destination_vibe_labels": [
            str(VIBE_LABELS[v]) for v in destination.get("vibes", []) if v in VIBE_LABELS
        ],
        "budget_label": str(BUDGET_LABELS[budget]),
        "season_label": str(SEASON_LABELS[season]),
        "best_seasons_display": td.best_seasons_display(destination),
        "daily_budget_display": (
            f"{symbol}{budget_info['min']:,} – {symbol}{budget_info['max']:,}"
        ),
        "hotels": hotels,
        "cheapest_hotel": hotels[0] if hotels else None,
        "recommended_hotel": recommended_hotel,
        "map_url": td.maps_search_url(destination.get("city"), destination.get("country")),
        "summary": td.build_summary(
            destination, vibe, str(VIBE_LABELS[vibe]).lower(),
            budget, str(BUDGET_LABELS[budget]), season, str(SEASON_LABELS[season]),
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
    days = td.parse_days(request)
    max_budget = td.parse_budget_amount(request)
    show = request.display_currency
    budget_usd = integration.budget_to_usd(max_budget, show)
    order = request.GET.get("order", "match")
    if order not in RESULT_SORTS:
        order = "match"
    fits = "1" if request.GET.get("fits") == "1" else ""
    fits_only = bool(fits and budget_usd)

    history = travel_history.from_cookie(request, load_destinations())

    if order == "match" and not fits_only and not history.is_active:
        ranked, match_count = pick_destinations(vibe, budget, season, currency, country)
    else:
        ranked, match_count = pick_with_options(
            vibe, budget, season, currency, country, days, budget_usd, order, fits_only, history
        )
    images = td.fetch_all(destination_image, ranked)
    detail_query = td.build_query(
        vibe=vibe, budget=budget, season=season, currency=currency, country=country,
        days=days, max_budget=max_budget, order=order if order != "match" else None, fits=fits,
        show=show,
    )
    destinations = []
    for destination, image_url in zip(ranked, images):
        decorated = decorate_destination(destination, vibe, budget, season, days, image_url)
        decorated["detail_query"] = detail_query
        decorated["history_note"] = travel_history.card_note(
            destination, history, load_destinations(), VIBE_LABELS
        )
        # Card estimate uses the hotel recommended for the chosen budget tier.
        hotel = decorated["recommended_hotel"]
        price = hotel["price"] if hotel else None
        decorated["trip_total"] = integration.trip_total(destination, price, days)
        decorated["budget_check"] = integration.budget_check(destination, price, days, budget_usd)
        destinations.append(decorated)

    context = {
        "destinations": destinations,
        "currency_options": currency_options,
        "country_options": country_options,
        "vibe": vibe,
        "budget": str(budget),
        "season": season,
        "currency": currency,
        "country": country,
        "days": days,
        "max_budget": max_budget,
        "order": order,
        "order_options": RESULT_SORTS.items(),
        "vibe_options": VIBE_LABELS.items(),
        "fits": fits,
        "fits_only": fits_only,
        "min_days": td.MIN_DAYS,
        "max_days": td.MAX_DAYS,
        "max_budget_amount": td.MAX_BUDGET_AMOUNT,
        "destination_count": len(load_destinations()),
        "all_destinations": sorted(load_destinations(), key=lambda d: d["name"]),
        "compare_query": detail_query,
        "match_count": match_count,
        "budget_label": str(BUDGET_LABELS[budget]),
        "season_label": str(SEASON_LABELS[season]),
        "vibe_label": str(VIBE_LABELS[vibe]),
        **travel_history.form_context(
            history, load_destinations(), turkish=(get_language() or "").startswith("tr")
        ),
    }
    return render(request, "home.html", context)


TRIP_FORM_FIELDS = (
    "vibe", "budget", "season", "currency", "country", "days", "max_budget", "show", "order", "fits",
)


# No CSRF check: it only sets the visitor's own preference cookie, like the
# theme link, and the main form must keep working when cookies are blocked.
@csrf_exempt
@require_POST
def plan_trip(request):
    """Receive the trip form: history to the cookie, the rest to the address."""
    answers = {name: request.POST[name] for name in TRIP_FORM_FIELDS if request.POST.get(name)}
    response = redirect(f"{reverse('home')}?{urllib.parse.urlencode(answers)}#results")
    travel_history.save(response, travel_history.from_form(request.POST, load_destinations()))
    return response


@require_POST
def clear_travel_history(request):
    response = redirect(theme.safe_url(request, request.POST.get("next")))
    travel_history.save(response, travel_history.History())
    return response


@require_POST
def mark_visited(request, dest_id):
    """"Have you been here?" on a city page: add, change or remove the city."""
    destination = get_destination(dest_id)
    history = travel_history.from_cookie(request, load_destinations())
    feeling = request.POST.get("feeling")
    if feeling in travel_history.FEELINGS and not history.is_home(destination):
        history.been = "yes"
        history.visited[destination["id"]] = feeling
    else:
        history.visited.pop(destination["id"], None)
    response = redirect(theme.safe_url(request, request.POST.get("next")))
    travel_history.save(response, history)
    return response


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


def count_stays(destination):
    """Recommended hotels plus database listings, without counting any twice.

    For database-only cities the recommended stays are copies of database
    listings, so only the listings are counted.
    """
    listings = len(integration.all_listings(destination.get("city", "")))
    if destination.get("source") == "database":
        return listings
    return listings + len(destination.get("hotels", []))


def get_destination(dest_id):
    destination = next((d for d in load_destinations() if d["id"] == dest_id), None)
    if destination is None:
        raise Http404("Destination not found")
    return destination


def read_preferences(request):
    """The quiz choices carried between pages in the query string."""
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

    # Keep the home page filters so "Back" returns to the same results.
    currency_options, country_options = get_filter_options()
    currency = request.GET.get("currency", ANY)
    country = request.GET.get("country", ANY)
    if currency not in {option["code"] for option in currency_options}:
        currency = ANY
    if country not in country_options:
        country = ANY

    start = calendar_export.parse_start(request.GET.get("start"))
    order = request.GET.get("order")
    return {
        "order": order if order in RESULT_SORTS and order != "match" else "",
        "fits": "1" if request.GET.get("fits") == "1" else "",
        "vibe": vibe,
        "budget": budget,
        "season": season,
        "currency": currency,
        "country": country,
        "days": td.parse_days(request),
        "max_budget": td.parse_budget_amount(request),
        "show": request.display_currency,
        # Trip start date for the calendar; kept only when it is a real date.
        "start": start.isoformat() if start else "",
    }


def budget_usd(prefs):
    """The typed budget (in the display currency) converted to USD, or None."""
    return integration.budget_to_usd(prefs.get("max_budget"), prefs.get("show", "USD"))


def preference_context(prefs):
    """Values every page with the trip form needs."""
    return {
        **prefs,
        "budget": str(prefs["budget"]),
        "min_days": td.MIN_DAYS,
        "max_days": td.MAX_DAYS,
        "max_budget_amount": td.MAX_BUDGET_AMOUNT,
        "back_query": td.build_query(**prefs),
    }


def build_plan(request, destination, prefs):
    """Decorated destination plus the hotel choice, routes and costs.

    The hotel is one of the recommended stays (?hotel=<index>) or any
    database listing picked on the stays page (?stay=<id>).
    """
    days = prefs["days"]
    decorated = decorate_destination(
        destination, prefs["vibe"], prefs["budget"], prefs["season"], days
    )
    hotels = decorated["hotels"]

    stay = integration.find_listing(destination.get("city", ""), request.GET.get("stay"))
    raw_index = request.GET.get("hotel")
    if stay:
        stay["index"] = len(hotels)
        stay["is_recommended"] = False
        stay["map_url"] = td.maps_search_url(
            stay["name"], destination.get("city"), destination.get("country")
        )
        stay["from_stays_page"] = True
        hotels.append(stay)
        # The dropdown on the page can still pick one of the other hotels.
        raw_index = request.GET.get("hotel") or stay["index"]

    plan = td.build_trip_plan(destination, hotels, decorated["recommended_hotel"], raw_index, days)
    extra = {"stay": stay["stay_id"]} if stay else {}
    for hotel in hotels:
        if hotel.get("from_stays_page"):
            hotel["select_query"] = td.build_query(**prefs, **extra)
        else:
            hotel["select_query"] = td.build_query(**prefs, hotel=hotel["index"])

    selected = plan["selected_hotel"]
    selected_price = selected["price"] if selected else None
    plan["trip_total"] = integration.trip_total(destination, selected_price, days)
    plan["budget_check"] = integration.budget_check(
        destination, selected_price, days, budget_usd(prefs)
    )
    plan["map_views"], plan["active_map"] = td.build_map_views(
        request, destination, selected, plan["routes"]
    )
    start = calendar_export.parse_start(prefs.get("start")) or calendar_export.default_start(
        decorated["dates"].get("range")
    )
    plan["start_date"] = start
    plan["end_date"] = start + datetime.timedelta(days=days - 1)
    plan["calendar_query"] = td.build_query(
        **{**prefs, "start": start.isoformat()},
        **({"stay": stay["stay_id"]} if stay else {}),
        hotel=plan["selected_hotel"]["index"] if plan["selected_hotel"] else None,
    )
    plan["share"] = build_share(request, destination, plan["calendar_query"])
    plan["packing_tips"] = packing.build_tips(decorated, days, prefs["vibe"])
    history = travel_history.from_cookie(request, load_destinations())
    decorated["history_note"] = travel_history.card_note(
        destination, history, load_destinations(), VIBE_LABELS
    )
    plan["visited_feeling"] = history.visited.get(destination["id"], "")
    plan["history_feelings"] = travel_history.FEELINGS.items()
    if history.first_trip and not history.is_home(destination):
        plan["packing_tips"] = travel_history.first_trip_tips() + plan["packing_tips"]
    plan["ai_query"] = td.build_query(
        city=destination.get("city", ""), country=destination.get("country", ""),
        days=min(days, AI_MAX_DAYS), style=AI_STYLE_FOR_VIBE.get(prefs["vibe"], "Cultural"),
    )
    plan["stay_id"] = stay["stay_id"] if stay else None
    plan["stays_count"] = count_stays(destination)
    return decorated, plan


LOCAL_HOSTS = ("127.0.0.1", "localhost", "0.0.0.0", "[::1]")


def build_share(request, destination, query):
    """Link to this exact plan, plus ready-made WhatsApp and e-mail links."""
    url = request.build_absolute_uri(f"/destination/{destination['id']}/?{query}")
    message = _("My trip plan for %(city)s on Travel Advisor: %(url)s") % {
        "city": destination.get("name", ""), "url": url,
    }
    subject = _("Trip plan: %(city)s") % {"city": destination.get("name", "")}
    return {
        "url": url,
        "whatsapp": "https://wa.me/?" + urllib.parse.urlencode({"text": message}),
        "email": "mailto:?" + urllib.parse.urlencode({"subject": subject, "body": message}, quote_via=urllib.parse.quote),
        "is_local": request.get_host().split(":")[0] in LOCAL_HOSTS
        or request.get_host().startswith("[::1]"),
    }


def destination_detail(request, dest_id):
    """Render a dedicated detail page for a single destination."""
    destination = get_destination(dest_id)
    prefs = read_preferences(request)
    decorated, plan = build_plan(request, destination, prefs)
    return render(
        request,
        "destination_detail.html",
        {"destination": decorated, **preference_context(prefs), **plan},
    )


def destination_calendar(request, dest_id):
    """Download the plan as an .ics calendar file."""
    destination = get_destination(dest_id)
    prefs = read_preferences(request)
    decorated, plan = build_plan(request, destination, prefs)
    content = calendar_export.build_ics(
        decorated, plan["selected_hotel"], plan["routes"], plan["start_date"], prefs["days"]
    )
    response = HttpResponse(content, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{destination["id"]}-trip.ics"'
    return response


def destination_print(request, dest_id):
    """A clean one-page version of the plan for printing or saving as PDF."""
    destination = get_destination(dest_id)
    prefs = read_preferences(request)
    decorated, plan = build_plan(request, destination, prefs)
    for offset, day in enumerate(plan["routes"]):
        day["date"] = plan["start_date"] + datetime.timedelta(days=offset)
    free_dates = [
        plan["start_date"] + datetime.timedelta(days=offset)
        for offset in range(len(plan["routes"]), prefs["days"])
    ]
    return render(
        request,
        "destination_print.html",
        {"destination": decorated, **preference_context(prefs), **plan, "free_dates": free_dates},
    )


def compare_summary(destination, prefs, image_url):
    """Everything the comparison table shows for one city."""
    days = prefs["days"]
    decorated = decorate_destination(
        destination, prefs["vibe"], prefs["budget"], prefs["season"], days, image_url
    )
    hotel = decorated["recommended_hotel"]
    price = hotel["price"] if hotel else None
    db_info = destination.get("db_info") or {}
    return {
        "destination": decorated,
        "hotel": hotel,
        "trip_total": integration.trip_total(destination, price, days),
        "budget_check": integration.budget_check(destination, price, days, budget_usd(prefs)),
        "stays_count": count_stays(destination),
        "things_to_do": db_info.get("activity_count"),
        "detail_query": td.build_query(**prefs),
    }


def compare(request):
    """Two destinations side by side."""
    prefs = read_preferences(request)
    destinations = load_destinations()
    by_id = {d["id"]: d for d in destinations}
    first = request.GET.get("a") if request.GET.get("a") in by_id else destinations[0]["id"]
    second = request.GET.get("b")
    if second not in by_id or second == first:
        second = next(d["id"] for d in destinations if d["id"] != first)
    chosen = [by_id[first], by_id[second]]
    images = td.fetch_all(destination_image, chosen)
    cities = [compare_summary(d, prefs, image) for d, image in zip(chosen, images)]

    # Only call one trip cheaper when both totals are worked out the same way
    # (both with a flight, or both without).
    totals = [c["trip_total"]["total_usd"] for c in cities if c["trip_total"]]
    same_basis = len(totals) == 2 and (
        cities[0]["trip_total"]["includes_flight"] == cities[1]["trip_total"]["includes_flight"]
    )
    if same_basis and totals[0] != totals[1]:
        cheaper = 0 if totals[0] < totals[1] else 1
        cities[cheaper]["is_cheaper"] = True
    scores = [c["destination"]["match_score"] for c in cities]
    if scores[0] != scores[1]:
        cities[0 if scores[0] > scores[1] else 1]["is_better_match"] = True

    return render(
        request,
        "compare.html",
        {
            **preference_context(prefs),
            "cities": cities,
            "a": first,
            "b": second,
            "all_destinations": sorted(destinations, key=lambda d: d["name"]),
        },
    )


STAYS_PER_PAGE = 24
STAY_SORTS = {
    "price": (gettext_lazy("Cheapest first"), lambda s: (s["price"] or 0, s["name"])),
    "price_desc": (gettext_lazy("Most expensive first"), lambda s: (-(s["price"] or 0), s["name"])),
    "rating": (gettext_lazy("Best rated first"), lambda s: (-float(s.get("rating") or 0), s["price"] or 0)),
}


def destination_stays(request, dest_id):
    """Every stay for a city with sorting, a price limit, a room type filter and pages."""
    destination = get_destination(dest_id)
    prefs = read_preferences(request)
    city = destination.get("city", "")

    curated = [
        {**hotel, "index": index, "room_type": "Hotel", "source": "curated"}
        for index, hotel in enumerate(sorted(destination.get("hotels", []), key=lambda h: h["price"]))
        if destination.get("source") != "database"
    ]
    stays = curated + [dict(s) for s in integration.all_listings(city)]

    room_types = sorted({s["room_type"] for s in stays})
    room = request.GET.get("room", "")
    if room not in room_types:
        room = ""
    sort = request.GET.get("sort", "price")
    if sort not in STAY_SORTS:
        sort = "price"
    prices = [s["price"] for s in stays if s["price"]]
    # The price limit is typed in the display currency; listings are in USD.
    max_price = td.parse_int(request.GET.get("max_price"), None, 1, td.MAX_BUDGET_AMOUNT) if request.GET.get("max_price") else None
    show = request.display_currency

    def shown_price(stay):
        """The price exactly as the page shows it, so the filter matches what you see."""
        price = stay["price"] or 0
        return price if show == "USD" else integration.from_usd(price, show)

    shown = [
        s for s in stays
        if (not room or s["room_type"] == room)
        and (max_price is None or shown_price(s) <= max_price)
    ]
    shown.sort(key=STAY_SORTS[sort][1])

    page_count = max(1, -(-len(shown) // STAYS_PER_PAGE))
    page = td.parse_int(request.GET.get("page"), 1, 1, page_count)
    page_items = shown[(page - 1) * STAYS_PER_PAGE: page * STAYS_PER_PAGE]

    for stay in page_items:
        if stay["source"] == "curated":
            stay["use_query"] = td.build_query(**prefs, hotel=stay["index"])
        else:
            stay["use_query"] = td.build_query(**prefs, stay=stay["stay_id"])
        stay["map_url"] = td.maps_search_url(stay["name"], city, destination.get("country"))

    filter_values = dict(sort=sort, room=room, max_price=max_price)
    return render(
        request,
        "destination_stays.html",
        {
            "destination": destination,
            **preference_context(prefs),
            "stays": page_items,
            "total_count": len(stays),
            "shown_count": len(shown),
            "room_types": room_types,
            "room": room,
            "sort": sort,
            "sort_options": [(key, label) for key, (label, _) in STAY_SORTS.items()],
            "max_price": max_price,
            "price_min": min(prices) if prices else 0,
            "price_max": max(prices) if prices else 0,
            "page": page,
            "page_count": page_count,
            "prev_query": td.build_query(**prefs, **filter_values, page=page - 1) if page > 1 else "",
            "next_query": td.build_query(**prefs, **filter_values, page=page + 1) if page < page_count else "",
        },
    )


# ---------------------------------------------------------------------------
# AI itinerary (Iman: page and form; Kaan: backend/itinerary.py with Gemini)
# ---------------------------------------------------------------------------

AI_MAX_DAYS = 14
AI_STYLES = ("Cultural", "Adventure", "Relaxing", "Foodie", "Nightlife", "Romantic", "Family")
AI_STYLE_FOR_VIBE = {
    "cultural": "Cultural", "nature": "Adventure", "relaxing": "Relaxing", "food": "Foodie",
    "nightlife": "Nightlife", "romantic": "Romantic", "family": "Family",
}
_ai_cache = {}
AI_CACHE_SIZE = 50


def itinerary_form_values(source):
    """City, country, days and style from a form or a link, cleaned up."""
    city = (source.get("city") or "Rome").strip()[:80]
    country = (source.get("country") or "Italy").strip()[:80]
    style = (source.get("style") or "Cultural").strip()[:30]
    days = td.parse_int(source.get("days"), 3, 1, AI_MAX_DAYS)
    return city, country, days, style


def itinerary_context(city, country, days, style):
    return {
        "destination": {"city": city, "country": country},
        "days": days,
        "style": style,
        "ai_styles": AI_STYLES,
        "ai_max_days": AI_MAX_DAYS,
    }


def itinerary_page_view(request):
    """The AI itinerary form; city pages link here with the city filled in."""
    return render(request, "itinerary.html", itinerary_context(*itinerary_form_values(request.GET)))


@require_POST
def generate_itinerary_view(request):
    city, country, days, style = itinerary_form_values(request.POST)
    key = (city.lower(), country.lower(), days, style.lower())
    result = _ai_cache.get(key)
    if result is None:
        activities = integration.city_activities(city)
        result = generate_itinerary(city, country, days, {"style": style, "days": days}, activities)
        # Keep good answers so the same plan does not call Gemini again.
        if "error" not in result:
            if len(_ai_cache) >= AI_CACHE_SIZE:
                _ai_cache.pop(next(iter(_ai_cache)))
            _ai_cache[key] = result
    context = itinerary_context(city, country, days, style)
    context.update({
        "itinerary": None if "error" in result else result,
        "itinerary_error": result.get("error"),
    })
    return render(request, "itinerary.html", context)
