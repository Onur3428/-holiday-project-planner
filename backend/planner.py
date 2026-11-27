import json

# fake data change it with database later

DESTINATIONS = [

    {"name": "Bali", "climate": "warm", "style": "relaxing", "cost_per_day": 90},
    {"name": "Japan", "climate": "warm", "style": "culture", "cost_per_day": 100},
    {"name": "Germany", "climate": "mild", "style": "culture", "cost_per_day": 120},
    {"name": "Interlaken", "climate": "cold","style": "adventure", "cost_per_day": 220}

]

test_answers = {"budget": 1000, "style": "culture", "climate": "mild", "days": 7}

#Alghorithm logic

def within_budget(answers, dest):
    total_expanses = dest["cost_per_day"] * answers["days"]
    if total_expanses > answers["budget"]:
        return False
    else:
        return True

def climate_options(answers,dest):
    if dest["climate"] == answers["climate"]:
        return 3
    else:
        return 0

def style_points(answers,dest):
    if dest["style"] == answers["style"]:
        return 2
    else:
        return 0

def score_destinations(answers,dest):
    if not within_budget(answers,dest):
        return None
    else:
        return climate_options(answers, dest) + style_points(answers, dest)


def match_destinations(answers,destinations):

    scored = []

    for dest in destinations:
        score = score_destinations(answers,dest)
        if score is not None:
            scored.append((score, dest))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:3]



def build_option(answers, dest):
    return {
        "destination": dest["name"],
        "estimated_cost": dest["cost_per_day"] * answers["days"],
        "itinerary": "coming soon"
    }



def create_plan(answers):

    top = match_destinations(answers,DESTINATIONS)
    if not top:
        return {"error": "No destinations fit this budget"}

    options = []

    for score,dest in top:
        options.append(build_option(answers,dest))

    return {"options": options}



print(json.dumps(create_plan(test_answers), indent=2))