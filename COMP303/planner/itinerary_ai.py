import json
import os
import urllib.error
import urllib.request

# Check the exact model ID in Google AI Studio and change it here if needed.
GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)

# The key is read from an environment variable, never written in the code.
API_KEY_NAME = "GEMINI_API_KEY"

# Detailed plans are long, so Gemini can need more than half a minute.
REQUEST_TIMEOUT_SECONDS = 90
MAX_ACTIVITIES_IN_PROMPT = 30
MAX_ITINERARY_DAYS = 14


def build_prompt(city, country, days, answers, activities):
    """Return the text we send to Gemini for a day-by-day plan."""
    activity_lines = "\n".join(
        f"- {a['name']} (cost: {a['cost']}, about {a['duration_hours']} h)"
        for a in activities[:MAX_ACTIVITIES_IN_PROMPT]
    )
    if not activity_lines:
        activity_lines = "- (no list available, suggest well-known places)"

    return f"""
You are a friendly local travel guide.
Plan a detailed {days}-day trip to {city}, {country}.
The traveller prefers a {answers['style'].lower()} trip.

Prefer activities from this list when they fit:
{activity_lines}

Rules:
- Exactly {days} days.
- Keep each day in one or two nearby neighbourhoods, so there is little travelling.
- Each day has 3 blocks: MORNING, AFTERNOON, EVENING.
- "detail": 2 or 3 sentences on what to see or do there and why it is worth it.
- "tip": one practical tip (best time to go, tickets, what to avoid).
- Add breakfast, lunch and dinner suggestions near that day's activities,
  each with a local dish to try.
- For food, only name places you are confident really exist. If you are not
  sure, describe the kind of place and the street or area instead.
- Avoid festivals or events that only happen on certain dates.
- Answer only with JSON in this shape:
{{
  "days": [
    {{
      "day": 1,
      "title": "short title for the day",
      "area": "neighbourhood(s) for the day",
      "blocks": [
        {{"period": "MORNING", "time": "09:00 AM",
          "activity": "name of the activity",
          "detail": "2-3 sentences",
          "tip": "one practical tip"}}
      ],
      "meals": {{
        "breakfast": {{"place": "where", "dish": "what to try"}},
        "lunch": {{"place": "where", "dish": "what to try"}},
        "dinner": {{"place": "where", "dish": "what to try"}}
      }}
    }}
  ]
}}
""".strip()


def call_gemini(prompt, api_key):
    """Send the prompt to Gemini and return the text it answers with."""
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        # Ask Gemini to reply with JSON only, so we can read it reliably.
        "generationConfig": {"responseMimeType": "application/json"},
    }
    request = urllib.request.Request(
        GEMINI_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data["candidates"][0]["content"]["parts"][0]["text"]


def is_valid_itinerary(itinerary, days):
    """Check that Gemini's answer has the shape we asked for."""
    if not isinstance(itinerary, dict):
        return False
    plan = itinerary.get("days")
    if not isinstance(plan, list) or len(plan) != days:
        return False
    for day in plan:
        if not isinstance(day, dict) or not isinstance(day.get("blocks"), list):
            return False
    return True


def generate_itinerary(city, country, days, answers, activities):
    """
    Ask Gemini for a day-by-day plan.

    Args:
        city, country: where the trip goes (str)
        days: number of days (int)
        answers: the user's answers (dict), used for their travel style
        activities: list of dicts from data.load_activities

    Returns:
        On success: {"days": [{"day", "title", "blocks": [...]}, ...]}
        On failure: {"error": "<message that can be shown to the user>"}
        This function never raises, so a failed AI call can't crash the app.
    """
    api_key = os.environ.get(API_KEY_NAME)
    if not api_key:
        return {"error": "Itinerary unavailable: API key is not set"}

    days = min(days, MAX_ITINERARY_DAYS)
    prompt = build_prompt(city, country, days, answers, activities)

    try:
        text = call_gemini(prompt, api_key)
        itinerary = json.loads(text)
    except urllib.error.HTTPError as error:
        # Gemini answered, but with an error code. The body says why.
        reason = error.read().decode("utf-8", errors="replace")[:300]
        return {"error": f"Itinerary unavailable (HTTP {error.code}): {reason}"}
    except TimeoutError:
        return {"error": "Itinerary unavailable: the AI took too long to answer"}
    except urllib.error.URLError as error:
        return {"error": f"Itinerary unavailable: could not reach the AI ({error.reason})"}
    except (KeyError, IndexError, json.JSONDecodeError):
        return {"error": "Itinerary unavailable: unexpected answer from the AI"}

    if not is_valid_itinerary(itinerary, days):
        return {"error": "Itinerary unavailable: unexpected answer from the AI"}

    return itinerary


if __name__ == "__main__":
    from pathlib import Path
    from data import load_activities

    db_path = Path(__file__).parent / "travel_planner.db"
    test_answers = {"budget": 2000, "style": "Cultural", "climate": "Mediterranean", "days": 3}

    activities = load_activities(db_path, "Rome")
    print(f"Found {len(activities)} activities for Rome")

    result = generate_itinerary("Rome", "Italy", 3, test_answers, activities)
    print(json.dumps(result, indent=2))