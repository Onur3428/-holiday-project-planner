import json


# fake data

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

# Algorithm logic

CLIMATE_WEIGHT = 3
STYLE_WEIGHT = 2
MAX_RESULT = 3

ALLOWED_CLIMATES = {"Temperate", "Mediterranean"}
ALLOWED_STYLES = {"Cultural", "Adventure"}
MAX_DAYS = 60

DEFAULT_DAILY_SPEND = 60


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




def flight_cost(dest):
    """
    Return the flight cost for the destination.
    TODO: waiting to hear whether avg_flight_cost is one-way or return.
    If it is one-way, this should be doubled.
    """
    return dest["avg_flight_cost"]

def hotel_cost(answers,dest):
    """Return the hotel cost for the whole trip.

       A trip of N days has N - 1 nights (a 7-day trip is 6 nights).
       max() stops a 1-day trip from giving a negative number of nights.
       """
    night = max(answers["days"] - 1, 0)
    return dest["hotel_per_night"] * night

def daily_spending_cost(answers,dest):
    """Return the spending on food, transport and tickets for the trip.

       Uses the city's own "avg_daily_spend". If the destination doesn't
       have one (for example, the column isn't in the database yet), it
       falls back to DEFAULT_DAILY_SPEND instead of crashing.
       """
    per_day = dest.get("avg_daily_spend",DEFAULT_DAILY_SPEND)
    return per_day * answers["days"]

def calculate_cost(answers,dest):
    """Calculates the total cost of the vacation"""
    return (
        flight_cost(dest)
        + hotel_cost(answers,dest)
        + daily_spending_cost(answers, dest)
    )


def is_within_budget(answers, dest):
    """Finds if the total cost is within the user budget of vacation"""
    total_expenses = calculate_cost(answers,dest)
    return total_expenses <= answers["budget"]



def climate_points(answers,dest):
    """Returns a score of climate based on user answer"""
    if dest["climate"] == answers["climate"]:
        return CLIMATE_WEIGHT
    else:
        return 0

def style_points(answers,dest):
    """returns a score of style based on user answer"""
    if dest["primary_vibe"] == answers["style"]:
        return STYLE_WEIGHT
    else:
        return 0


def score_one_destination(answers,dest):
    """Returns None if cost is not within budget else it returns the total points of the destination"""
    if not is_within_budget(answers,dest):
        return None
    else:
        return climate_points(answers, dest) + style_points(answers, dest)


def match_destinations(answers,destinations):
    """Gives a list of suitable destinations"""

    scored = []

    for dest in destinations:
        score = score_one_destination(answers,dest)
        if score is not None:
            scored.append((score, dest))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:MAX_RESULT]



def build_option(answers, dest,score):
    """Make destination list organized"""
    return {
        "destination": dest["city"],
        "estimated_cost": calculate_cost(answers,dest),
        "is_match": score > 0,
        "itinerary": "coming soon"
    }



def create_plan(answers,destinations):
    """
    This function returns a list of destinations that fits the users budget and most suitable for the user



    Args:
        answers: data which contains the answers of the user, type of dictionary, it must contain int "budget",
        a string "style", a string "climate" and a int "days"
        destinations: data which contains the destinations, type of list, it must contain a string "name"(name
        of the place),a string "style", a string "climate" and a int "cost_per_day"

    Returns:
        A dictionary in one of two shapes.

        If at least one destination fits the budget:
            {"options": [...]}
            A list of up to MAX_RESULT options, best match first.
            Each option is a dictionary with:
                "destination": the destination's name (str)
                "estimated_cost": cost_per_day * days (number)
                "is_match": True if it matches at least one answer,
                            False if it's only a budget backup (bool)
                "itinerary": always "coming soon" for now (str)

        If no destination fits the budget:
            {"error": "No destinations fit this budget"}

    """
    top = match_destinations(answers,destinations)
    if not top:
        return {"error": "No destinations fit this budget"}

    options = []

    for score,dest in top:
     options.append(build_option(answers,dest,score))

    return {"options": options}



if __name__ == "__main__":
    test_answers = {"budget": 2000, "style": "Adventure", "climate": "Temperate", "days": 7}
    print(json.dumps(create_plan(test_answers,DESTINATIONS), indent=2))