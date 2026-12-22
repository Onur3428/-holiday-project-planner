"""Where the visitor has already been, and what that says about the next trip.

Optional step 6 of the trip form. This is a separate layer on top of the
team's ranking: score_destination() is not changed, a small bonus is added
next to it. Without an answer the results are exactly the same as before.

  * Been abroad, "places like the ones I liked": cities that share styles and
    best seasons with liked cities move up, cities like disliked ones move
    slightly down.
  * Been abroad, "something new": cities least like the visited ones move up.
  * First trip abroad: cities closer to home move up.

The answers are kept in a cookie on the visitor's own computer. They are
never part of the page address, so a shared trip link does not reveal them.
"""

import math
import urllib.parse
from dataclasses import dataclass, field

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from . import integration, live_data

COOKIE_NAME = "travel_history"
COOKIE_MAX_AGE = 365 * 24 * 60 * 60  # one year

FEELINGS = {
    "liked": gettext_lazy("Loved it"),
    "ok": gettext_lazy("It was OK"),
    "disliked": gettext_lazy("Not for me"),
}
MOODS = {
    "similar": gettext_lazy("Places like the ones I liked"),
    "new": gettext_lazy("Something new"),
}

# The bonus stays below the 3 points score_destination gives for the budget,
# so style, season and budget still decide first.
MAX_BONUS = 2.0
DISLIKED_PENALTY = 1.0
FEELING_WEIGHT = {"liked": 1.0, "ok": 0.5}
# Two random cities on the site score about 0.5, so a card only claims
# "similar" or "different" clearly above or below that.
SIMILAR_ENOUGH = 0.6
DIFFERENT_ENOUGH = 0.4

# First trip: full bonus next door, no bonus from this distance on.
FAR_AWAY_KM = 6000
NEARBY_KM = 3000

REGIONS = (
    (gettext_lazy("Europe"), (
        "austria", "belgium", "bosnia and herzegovina", "croatia", "czech republic", "denmark", "france", "germany",
        "greece", "hungary", "iceland", "italy", "netherlands", "portugal", "spain",
        "switzerland", "turkey", "united kingdom",
    )),
    (gettext_lazy("Asia"), (
        "georgia", "india", "indonesia", "japan", "singapore", "south korea", "thailand",
    )),
    (gettext_lazy("Africa & Middle East"), (
        "egypt", "morocco", "south africa", "united arab emirates",
    )),
    (gettext_lazy("Americas"), ("argentina", "brazil", "canada", "mexico", "peru", "united states")),
    (gettext_lazy("Oceania"), ("australia", "new zealand")),
)
OTHER_REGION = gettext_lazy("Other places")


@dataclass
class History:
    been: str = ""  # "yes", "no" or "" (not answered)
    home: str = ""  # country the visitor lives in, "" if unknown
    mood: str = "similar"
    hide: bool = False  # leave out cities already visited
    abroad: bool = False  # leave out cities in the home country
    visited: dict = field(default_factory=dict)  # city id -> feeling

    @property
    def first_trip(self):
        return self.been == "no"

    @property
    def is_active(self):
        """Does this history change the results at all?"""
        return bool(self.visited) or bool(self.home and (self.first_trip or self.abroad))

    def is_home(self, destination):
        return bool(self.home) and _key(destination.get("country")) == _key(self.home)


def _key(country):
    return integration._country_key(country)


def clean(been, home, mood, hide, abroad, visited, destinations):
    """Keep only valid answers. Cities at home are not trips abroad."""
    countries = {item["country"] for item in destinations}
    history = History(
        been=been if been in ("yes", "no") else "",
        home=home if home in countries else "",
        mood=mood if mood in MOODS else "similar",
        hide=bool(hide),
        abroad=bool(abroad),
    )
    if history.been == "yes":
        history.visited = {
            item["id"]: visited[item["id"]]
            for item in destinations
            if visited.get(item["id"]) in FEELINGS and not history.is_home(item)
        }
    return history


def from_cookie(request, destinations):
    data = dict(urllib.parse.parse_qsl(request.COOKIES.get(COOKIE_NAME, "")))
    visited = {
        city_id: feeling
        for feeling in FEELINGS
        for city_id in data.get(feeling, "").split(".")
        if city_id
    }
    return clean(
        data.get("been"), data.get("home"), data.get("mood"), data.get("hide") == "1",
        data.get("abroad") == "1", visited, destinations,
    )


def from_form(data, destinations):
    """Step 6 of the trip form: a tick per city plus how it was."""
    ticked = set(data.getlist("visited"))
    visited = {
        city_id: data.get(f"feeling-{city_id}", "liked") for city_id in ticked
    }
    return clean(
        data.get("been"), data.get("home"), data.get("mood"), data.get("hide") == "1",
        data.get("abroad") == "1", visited, destinations,
    )


def save(response, history):
    """Store the history, or remove the cookie when there is nothing to store."""
    if not history.been:
        response.delete_cookie(COOKIE_NAME)
        return
    data = {"been": history.been, "home": history.home, "mood": history.mood}
    if history.hide:
        data["hide"] = "1"
    if history.abroad:
        data["abroad"] = "1"
    for feeling in FEELINGS:
        ids = [city_id for city_id, value in history.visited.items() if value == feeling]
        if ids:
            data[feeling] = ".".join(ids)
    response.set_cookie(
        COOKIE_NAME, urllib.parse.urlencode(data),
        max_age=COOKIE_MAX_AGE, samesite="Lax", httponly=True,
    )


# ---------- How alike are two cities? ----------

def _styles(destination):
    """Main styles count fully, related styles half."""
    styles = {style: 0.5 for style in destination.get("related_vibes", [])}
    styles.update({style: 1.0 for style in destination.get("vibes", [])})
    return styles


def similarity(first, second):
    """0 (nothing in common) to 1 (same styles, same best seasons)."""
    a, b = _styles(first), _styles(second)
    names = set(a) | set(b)
    styles = (
        sum(min(a.get(n, 0), b.get(n, 0)) for n in names)
        / sum(max(a.get(n, 0), b.get(n, 0)) for n in names)
        if names else 0
    )
    seasons_a, seasons_b = set(first.get("best_seasons", [])), set(second.get("best_seasons", []))
    union = seasons_a | seasons_b
    seasons = len(seasons_a & seasons_b) / len(union) if union else 0
    return 0.7 * styles + 0.3 * seasons


def distance_km(first_id, second_id):
    """Straight-line distance between two cities, or None if unknown."""
    if first_id not in live_data.CITY_COORDINATES or second_id not in live_data.CITY_COORDINATES:
        return None
    lat1, lon1 = map(math.radians, live_data.CITY_COORDINATES[first_id])
    lat2, lon2 = map(math.radians, live_data.CITY_COORDINATES[second_id])
    a = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371 * math.asin(math.sqrt(a))


def _nearest_home_city(destination, history, destinations):
    """(km, city name) from the closest listed city in the home country."""
    found = [
        (km, item["city"])
        for item in destinations
        if history.is_home(item)
        and (km := distance_km(item["id"], destination["id"])) is not None
    ]
    return min(found) if found else None


# ---------- Filters, bonus points and the reason shown on the card ----------

def keep(destination, history, chosen_country=""):
    """False for cities the visitor asked to leave out.

    Somebody who filters on their own country wants to see it, whatever
    "only abroad" says.
    """
    if history.hide and destination["id"] in history.visited:
        return False
    if history.abroad and history.is_home(destination):
        return _key(chosen_country) == _key(history.home)
    return True


def assess(destination, history, destinations, style_labels):
    """(bonus, reason) for one city. The reason is "" when there is none."""
    if history.first_trip:
        if not history.home or history.is_home(destination):
            return 0.0, ""
        nearest = _nearest_home_city(destination, history, destinations)
        if nearest is None:
            return 0.0, ""
        km, city = nearest
        bonus = MAX_BONUS * max(0.0, 1 - km / FAR_AWAY_KM)
        reason = ""
        if km <= NEARBY_KM:
            reason = _("Good first trip: about %(km)s km from %(city)s") % {
                "km": f"{round(km, -1):,.0f}", "city": city,
            }
        return bonus, reason

    if not history.visited:
        return 0.0, ""
    own_feeling = history.visited.get(destination["id"])
    if own_feeling:
        # Already seen: no bonus for being like itself.
        return (-MAX_BONUS if own_feeling == "disliked" else 0.0), ""

    alike = [
        (similarity(destination, item), history.visited[item["id"]], item)
        for item in destinations
        if item["id"] in history.visited
    ]
    if history.mood == "new":
        closest = max(value for value, _feeling, _item in alike)
        reason = _("Something new: unlike the places you have been") if closest <= DIFFERENT_ENOUGH else ""
        return MAX_BONUS * (1 - closest), reason

    good = [(value * FEELING_WEIGHT[f], value, item) for value, f, item in alike if f != "disliked"]
    bad = max((value for value, f, _item in alike if f == "disliked"), default=0.0)
    signal, value, source = max(good, key=lambda entry: entry[0], default=(0.0, 0.0, None))
    bonus = MAX_BONUS * signal - DISLIKED_PENALTY * bad
    reason = ""
    if source and value >= SIMILAR_ENOUGH and bonus > 0:
        shared = [
            str(style_labels[style]) for style in destination.get("vibes", [])
            if style in source.get("vibes", []) and style in style_labels
        ]
        text = (
            _("Because you liked %(city)s") if history.visited[source["id"]] == "liked"
            else _("Similar to %(city)s, where you have been")
        ) % {"city": source["city"]}
        reason = f"{text}: {', '.join(shared)}" if shared else text
    return bonus, reason


def card_note(destination, history, destinations, style_labels):
    """What the history adds to a card or to the city page."""
    if not history.been:
        return None
    feeling = history.visited.get(destination["id"])
    return {
        "visited": str(FEELINGS[feeling]) if feeling else "",
        "home": history.is_home(destination),
        "reason": assess(destination, history, destinations, style_labels)[1],
    }


# ---------- Values for the templates ----------

def form_context(history, destinations, turkish=False):
    """Everything step 6 needs, with the cities grouped by part of the world."""
    countries = sorted({item["country"] for item in destinations})
    home = history.home
    if not history.been and turkish:
        # Only a pre-filled suggestion; the visitor can change it.
        home = next((c for c in countries if _key(c) == "turkey"), "")
    region_of = {country: name for name, keys in REGIONS for country in keys}
    groups = {}
    for item in sorted(destinations, key=lambda d: (d["country"], d["city"])):
        if home and _key(item["country"]) == _key(home):
            continue  # not a trip abroad, so a tick would not count
        name = region_of.get(_key(item["country"]), OTHER_REGION)
        groups.setdefault(name, []).append({
            "id": item["id"], "city": item["city"], "country": item["country"],
            "feeling": history.visited.get(item["id"], ""),
        })
    order = [name for name, _keys in REGIONS] + [OTHER_REGION]
    return {
        "history": history,
        "history_home": home,
        "history_countries": countries,
        "history_groups": [(name, groups[name]) for name in order if name in groups],
        "history_feelings": FEELINGS.items(),
        "history_moods": MOODS.items(),
        "history_cities": len(history.visited),
        "history_country_count": len(
            {item["country"] for item in destinations if item["id"] in history.visited}
        ),
    }


def first_trip_tips():
    """Extra packing tips for somebody who has never been abroad."""
    return [
        {"icon": "📘", "text": _("First trip abroad: check your passport's expiry date now — many countries ask for six more months of validity")},
        {"icon": "🗓️", "text": _("If you need a visa, apply early; appointments can take weeks")},
        {"icon": "🏥", "text": _("Travel health insurance, with the policy saved on your phone and on paper")},
        {"icon": "📱", "text": _("Check your phone's roaming prices or get an eSIM, and download offline maps")},
        {"icon": "💳", "text": _("Tell your bank you are travelling and keep a second card in a different bag")},
    ]
