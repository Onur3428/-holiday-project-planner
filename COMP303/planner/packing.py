"""Packing and weather tips for a trip, made from simple rules.

The rules read what the site already knows about the trip: the typical
weather text of the chosen travel window ("Hot 34°C days, rainy
afternoons"), today's weather, the city's travel styles, the trip length,
the country (for plugs) and the local currency.
"""

import re

from django.utils.translation import gettext as _

from .integration import _country_key

# Plug types, voltage and whether a Turkish/European (type C/F) plug needs
# an adapter, by country (from the IEC "World Plugs" list).
PLUGS = {
    "turkey": ("C, F", 230, False),
    "italy": ("C, F, L", 230, False),
    "portugal": ("C, F", 230, False),
    "spain": ("C, F", 230, False),
    "netherlands": ("C, F", 230, False),
    "germany": ("C, F", 230, False),
    "france": ("C, E", 230, False),
    "belgium": ("C, E", 230, False),
    "croatia": ("C, F", 230, False),
    "greece": ("C, F", 230, False),
    "czech republic": ("C, E", 230, False),
    "hungary": ("C, F", 230, False),
    "iceland": ("C, F", 230, False),
    "indonesia": ("C, F", 230, False),
    "denmark": ("C, E, F, K", 230, False),
    "austria": ("C, F", 230, False),
    "bosnia and herzegovina": ("C, F", 230, False),
    "georgia": ("C, F", 220, False),
    "south korea": ("C, F", 220, False),
    "egypt": ("C, F", 220, False),
    "morocco": ("C, E", 220, False),
    "switzerland": ("C, J", 230, True),
    "united arab emirates": ("G", 230, True),
    "thailand": ("A, B, C, F, O", 220, False),
    "japan": ("A, B", 100, True),
    "united kingdom": ("G", 230, True),
    "singapore": ("G", 230, True),
    "united states": ("A, B", 120, True),
    "canada": ("A, B", 120, True),
    "mexico": ("A, B", 127, True),
    "south africa": ("C, D, M, N", 230, True),
}

RAIN_WORDS = re.compile(r"\b(rain\w*|shower\w*|monsoon|storm\w*|wet|drizzle)\b", re.I)
SNOW_WORDS = re.compile(r"\bsnow\w*\b", re.I)
COOL_EVENING_WORDS = re.compile(r"\bcool evenings?\b", re.I)
LIVE_RAIN_WORDS = ("rain", "drizzle", "shower", "thunder")


def temperatures(text):
    """All °C numbers in a text like 'Mild 16–20°C weather' -> [16, 20]."""
    numbers = []
    for low, high in re.findall(r"(-?\d+)\s*(?:[–-]\s*(-?\d+))?\s*°C", text or ""):
        numbers.append(int(low))
        if high:
            numbers.append(int(high))
    return numbers


def build_tips(destination, days, chosen_vibe=None):
    """A short list of {icon, text} tips for this destination and trip length.

    Activity tips follow the travel style the visitor chose, not every
    style the city offers (a cultural trip to Tokyo needs no beach towel).
    """
    dates = destination.get("dates") or {}
    weather_text = " ".join(dates.get(key, "") for key in ("weather", "context", "note"))
    temps = temperatures(weather_text)
    live = destination.get("live_weather") or {}
    vibes = {chosen_vibe} if chosen_vibe else set(destination.get("vibes", []))
    tips = []

    def add(icon, text):
        tips.append({"icon": icon, "text": text})

    # Clothes for the temperature of the travel window.
    if temps:
        warmest, coldest = max(temps), min(temps)
        if warmest >= 27:
            add("☀️", _("Light, breathable clothes, a hat and sunscreen (about %(temp)s°C)") % {"temp": warmest})
            add("💧", _("A refillable water bottle for hot days"))
        elif warmest >= 18:
            add("👕", _("Light layers and a thin jacket (about %(temp)s°C)") % {"temp": warmest})
        elif warmest >= 10:
            add("🧥", _("Warm layers and a proper jacket (about %(temp)s°C)") % {"temp": warmest})
        else:
            add("🧣", _("A warm coat, hat and gloves (about %(temp)s°C)") % {"temp": coldest})
        if COOL_EVENING_WORDS.search(weather_text) and warmest >= 18:
            add("🌙", _("A sweater for cool evenings"))
    else:
        add("🌦️", _("Check the forecast a few days before you go and pack in layers"))

    # Rain and snow.
    live_condition = (live.get("condition") or "").lower()
    if RAIN_WORDS.search(weather_text) or any(word in live_condition for word in LIVE_RAIN_WORDS):
        add("☔", _("A small umbrella or rain jacket"))
    if SNOW_WORDS.search(weather_text):
        add("🥾", _("Waterproof shoes with good grip for snow"))

    # What you will do there.
    if "relaxing" in vibes:
        add("🩱", _("Swimwear, sandals and a beach towel"))
    if "nature" in vibes:
        add("🥾", _("Comfortable walking or hiking shoes"))
    if "nature" not in vibes:
        add("👟", _("Comfortable shoes for long walks in the city"))
    if "cultural" in vibes:
        add("🧕", _("Clothes that cover shoulders and knees for mosques, temples and churches"))
    if "nightlife" in vibes:
        add("👗", _("A smarter outfit for evenings out"))
    if "family" in vibes:
        add("🧸", _("Snacks and something to keep children busy on the way"))

    # Trip length.
    if days <= 3:
        add("🎒", _("A carry-on bag is enough for a short trip"))
    elif days >= 7:
        add("🧺", _("Pack for about a week and plan one laundry stop"))

    # Plugs and money.
    plug = PLUGS.get(_country_key(destination.get("country")))
    if plug:
        types, volts, needs_adapter = plug
        if not needs_adapter:
            add("🔌", _("Plugs: type %(types)s, %(volts)s V — Turkish and most European plugs fit") % {"types": types, "volts": volts})
        else:
            add("🔌", _("Plugs: type %(types)s, %(volts)s V — bring an adapter") % {"types": types, "volts": volts})
    currency = destination.get("currency") or {}
    if currency.get("name"):
        add("💵", _("Some cash in %(currency)s for markets and small shops") % {"currency": currency["name"]})

    add("🛂", _("Your passport or ID card, and check the entry rules on the official website before you book"))
    return tips
