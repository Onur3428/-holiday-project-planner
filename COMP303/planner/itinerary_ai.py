"""AI day-by-day itinerary (Gemini).

The code lives in backend/itinerary.py (Kaan); this module only loads it,
so there is one copy to maintain. Its generate_itinerary() never raises:
on any problem it returns {"error": "..."}.
"""

from . import integration


def generate_itinerary(city, country, days, answers, activities):
    module = integration.backend_itinerary()
    if module is None:
        return {"error": "Itinerary unavailable: backend/itinerary.py could not be loaded"}
    return module.generate_itinerary(city, country, days, answers, activities)
