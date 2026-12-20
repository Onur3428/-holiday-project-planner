import json

# Sample data for testing, shaped like the rows in travel_planner.db.
# "hotel_per_night" is not a database column: later, load_destinations()
# will work it out from the hotels table (the median price per city).
# "avg_daily_spend" is the new column the database will get; the numbers
# here are placeholders until the real (AI-generated, checked) values exist.
# All prices are in euros. Istanbul and Tokyo hotel prices are rough
# guesses until the database currency is fixed.
DESTINATIONS = [
    {"city": "Amsterdam", "country": "The Netherlands", "climate": "Temperate",
     "primary_vibe": "Cultural", "avg_flight_cost": 450, "hotel_per_night": 226,
     "avg_daily_spend": 90},
    {"city": "Barcelona", "country": "Spain", "climate": "Mediterranean",
     "primary_vibe": "Cultural", "avg_flight_cost": 500, "hotel_per_night": 239,
     "avg_daily_spend": 70},
    {"city": "Istanbul", "country": "Turkey", "climate": "Temperate",
     "primary_vibe": "Cultural", "avg_flight_cost": 400, "hotel_per_night": 80,
     "avg_daily_spend": 45},
    {"city": "Rome", "country": "Italy", "climate": "Mediterranean",
     "primary_vibe": "Cultural", "avg_flight_cost": 480, "hotel_per_night": 176,
     "avg_daily_spend": 70},
    {"city": "Tokyo", "country": "Japan", "climate": "Temperate",
     "primary_vibe": "Adventure", "avg_flight_cost": 950, "hotel_per_night": 110,
     "avg_daily_spend": 80},
]


# Scoring settings
CLIMATE_WEIGHT = 3
STYLE_WEIGHT = 2
MAX_RESULT = 3

# Allowed answers: must match the words in the database exactly.
ALLOWED_CLIMATES = {"Temperate", "Mediterranean", "Tropical", "Subtropical", "Continental"}
ALLOWED_STYLES = {"Cultural", "Adventure"}
MAX_DAYS = 60

# Cost settings
# Fallback daily spend (food, local transport, entry tickets) in euros,
# used only when a destination has no "avg_daily_spend" value.
DEFAULT_DAILY_SPEND = 60


# Input checks

def is_number(value):
    """Check whether value is an int or float (True/False don't count)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_answers(answers):
    """
    Check the user's answers before any calculation happens.

    Returns:
        None if everything is fine, otherwise a short error message (str)
        that can be shown to the user.
    """
    if not isinstance(answers, dict):
        return "Answers must be a dictionary"

    for key in ("budget", "days", "climate", "style"):
        if key not in answers:
            return f"Missing answer: {key}"

    budget = answers["budget"]
    if not is_number(budget) or budget <= 0:
        return "Budget must be a number greater than 0"

    days = answers["days"]
    if not isinstance(days, int) or isinstance(days, bool):
        return "Days must be a whole number"
    if days < 1 or days > MAX_DAYS:
        return f"Days must be between 1 and {MAX_DAYS}"

    if answers["climate"] not in ALLOWED_CLIMATES:
        return f"Climate must be one of: {', '.join(sorted(ALLOWED_CLIMATES))}"

    if answers["style"] not in ALLOWED_STYLES:
        return f"Style must be one of: {', '.join(sorted(ALLOWED_STYLES))}"

    return None


# Algorithm logic

def flight_cost(dest):
    """Return the flight cost for the destination.

    TODO: waiting to hear whether avg_flight_cost is one-way or return.
    If it is one-way, this should be doubled.
    """
    return dest["avg_flight_cost"]


def hotel_cost(answers, dest):
    """Return the hotel cost for the whole trip.

    A trip of N days has N - 1 nights (a 7-day trip is 6 nights).
    max() stops a 1-day trip from giving a negative number of nights.
    """
    nights = max(answers["days"] - 1, 0)
    return dest["hotel_per_night"] * nights


def daily_spending_cost(answers, dest):
    """Return the spending on food, transport and tickets for the trip.

    Uses the city's own "avg_daily_spend". If the destination doesn't
    have one (for example, the column isn't in the database yet), it
    falls back to DEFAULT_DAILY_SPEND instead of crashing.
    """
    per_day = dest.get("avg_daily_spend", DEFAULT_DAILY_SPEND)
    return per_day * answers["days"]


def calculate_cost(answers, dest):
    """Return the total estimated cost of the trip: flight + hotel + daily spending."""
    return (
        flight_cost(dest)
        + hotel_cost(answers, dest)
        + daily_spending_cost(answers, dest)
    )


def is_within_budget(answers, dest):
    """Check whether the total trip cost fits within the user's budget."""
    return calculate_cost(answers, dest) <= answers["budget"]


def climate_points(answers, dest):
    """Return CLIMATE_WEIGHT if the climate matches the user's answer, else 0."""
    if dest["climate"] == answers["climate"]:
        return CLIMATE_WEIGHT
    else:
        return 0


def style_points(answers, dest):
    """Return STYLE_WEIGHT if the vibe matches the user's style answer, else 0."""
    if dest["primary_vibe"] == answers["style"]:
        return STYLE_WEIGHT
    else:
        return 0


def score_one_destination(answers, dest):
    """Return None if the trip is over budget, otherwise its match score."""
    if not is_within_budget(answers, dest):
        return None
    else:
        return climate_points(answers, dest) + style_points(answers, dest)


def match_destinations(answers, destinations):
    """Return up to MAX_RESULT (score, destination) pairs, highest score first.

    Destinations over budget are left out.
    """
    scored = []

    for dest in destinations:
        score = score_one_destination(answers, dest)
        if score is not None:
            scored.append((score, dest))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:MAX_RESULT]


def build_option(answers, dest, score):
    """Turn one destination into one result dictionary."""
    return {
        "destination": dest["city"],
        "country": dest["country"],
        "estimated_cost": calculate_cost(answers, dest),
        "cost_breakdown": {
            "flight": flight_cost(dest),
            "hotel": hotel_cost(answers, dest),
            "daily_spending": daily_spending_cost(answers, dest),
        },
        "is_match": score > 0,
        "itinerary": "coming soon",
    }


def create_plan(answers, destinations):
    """
    Return the destinations that fit the user's budget, best match first.

    Args:
        answers: the user's answers (dict) with these keys:
            "budget": total budget in euros (number)
            "days": length of the trip, at least 1 (int)
            "climate": "Temperate" or "Mediterranean" (str)
            "style": "Cultural" or "Adventure" (str)
        destinations: a list of dicts. Each one needs:
            "city": the city's name (str)
            "country": the country's name (str)
            "climate": same values as answers["climate"] (str)
            "primary_vibe": same values as answers["style"] (str)
            "avg_flight_cost": flight price in euros (number)
            "hotel_per_night": typical hotel price in euros (number)
            "avg_daily_spend": optional, daily spending in euros (number);
                DEFAULT_DAILY_SPEND is used if it's missing

    Returns:
        A dictionary in one of two shapes.

        If at least one destination fits the budget:
            {"options": [...]}
            A list of up to MAX_RESULT options, best match first.
            Each option is a dictionary with:
                "destination": the city's name (str)
                "country": the country's name (str)
                "estimated_cost": flight + hotel + daily spending (number)
                "cost_breakdown": a dict with "flight", "hotel" and
                    "daily_spending" (numbers)
                "is_match": True if it matches at least one answer,
                    False if it's only a budget backup (bool)
                "itinerary": always "coming soon" for now (str)

        If the answers are invalid (see validate_answers):
            {"error": "<what is wrong>"}

        If no destination fits the budget:
            {"error": "No destinations fit this budget"}
    """
    error = validate_answers(answers)
    if error:
        return {"error": error}

    top = match_destinations(answers, destinations)
    if not top:
        return {"error": "No destinations fit this budget"}

    options = []

    for score, dest in top:
        options.append(build_option(answers, dest, score))

    return {"options": options}


if __name__ == "__main__":
    test_answers = {"budget": 2000, "style": "Cultural", "climate": "Mediterranean", "days": 7}

    print("--- With sample data ---")
    print(json.dumps(create_plan(test_answers, DESTINATIONS), indent=2))

    # Same answers, but with the real database.
    from data import load_destinations

    print("--- With the database ---")
    real_destinations = load_destinations("travel_planner.db")
    print(json.dumps(create_plan(test_answers, real_destinations), indent=2))