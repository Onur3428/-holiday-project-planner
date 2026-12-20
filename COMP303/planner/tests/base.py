"""Shared test setup: no real network, fresh caches for every test."""

import sqlite3
import tempfile
from functools import lru_cache
from pathlib import Path
from unittest import mock

from django.test import TestCase

from planner import integration, live_data, views

FAKE_RATES = {"EUR": 0.9, "TRY": 45.0, "JPY": 155.0, "THB": 33.0}


def fake_services(url, params):
    """Stand-in for the weather and exchange-rate services."""
    if "open-meteo" in url:
        count = len(params["latitude"].split(","))
        return [{"current": {"temperature_2m": 0.2, "weather_code": 61}} for _ in range(count)]
    return {"base": "USD", "date": "2026-12-18", "rates": dict(FAKE_RATES)}


# A small fixed database in the current format (prices in USD), so the tests
# do not depend on the real backend/travel_planner.db, which the team updates.
TEST_CITIES = [
    # id, city, country, climate, vibe, flight, daily spend
    (1, "Amsterdam", "The Netherlands", "Temperate", "Cultural", 450, 139),
    (2, "Barcelona", "Spain", "Mediterranean", "Cultural", 500, 76),
    (3, "Istanbul", "Turkey", "Temperate", "Cultural", 400, 65),
    (4, "Rome", "Italy", "Mediterranean", "Cultural", 480, 118),
]
ROOM_TYPES = ("Private room", "Entire home/apt", "Hotel room")
SIGHTS = ("City Museum", "Old Market", "Cathedral Square", "River Park", "Castle Hill",
          "Art Gallery", "Bus Company", "Summer Festival", "Harbour Walk", "Palace Garden")


def build_test_database(path, cities=TEST_CITIES, listings=200, price_currency="USD"):
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE destinations (id INTEGER PRIMARY KEY, city TEXT, country TEXT, climate TEXT,
          primary_vibe TEXT, avg_flight_cost INTEGER, hotel_per_night INTEGER,
          avg_daily_spend INTEGER, currency TEXT);
        CREATE TABLE hotels (id INTEGER PRIMARY KEY, destination_id INTEGER, name TEXT,
          price_per_night INTEGER, star_rating INTEGER, property_type TEXT);
        CREATE TABLE activities (id INTEGER PRIMARY KEY, destination_id INTEGER, name TEXT,
          cost INTEGER, duration_hours INTEGER);
        """
    )
    for dest_id, city, country, climate, vibe, flight, spend in cities:
        connection.execute(
            "INSERT INTO destinations VALUES (?,?,?,?,?,?,?,?,?)",
            (dest_id, city, country, climate, vibe, flight, 0, spend, price_currency),
        )
        for n in range(listings):
            connection.execute(
                "INSERT INTO hotels (destination_id, name, price_per_night, star_rating, property_type) VALUES (?,?,?,?,?)",
                (dest_id, f"{city} stay {n}", 15 + n * 5, 3 + n % 2, ROOM_TYPES[n % 3]),
            )
        for sight in SIGHTS:
            connection.execute(
                "INSERT INTO activities (destination_id, name, cost, duration_hours) VALUES (?,?,?,?)",
                (dest_id, f"{city} {sight}", 0, 2),
            )
    connection.commit()
    connection.close()


@lru_cache(maxsize=1)
def test_database():
    folder = Path(tempfile.mkdtemp(prefix="travel-test-"))
    path = folder / "travel_planner.db"
    build_test_database(path)
    return path


def clear_caches():
    live_data.reset_caches()
    views.load_destinations.cache_clear()
    views.get_filter_options.cache_clear()
    integration.load_database_cities.cache_clear()
    integration.all_listings.cache_clear()


class OfflineTestCase(TestCase):
    """Every test runs without internet. By default the services are 'down'."""

    services = staticmethod(lambda url, params: None)

    def setUp(self):
        super().setUp()
        clear_caches()
        patcher = mock.patch.object(live_data, "fetch_json", side_effect=self.services)
        self.fetch = patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(clear_caches)
        images = mock.patch.object(views, "get_city_image", return_value="")
        images.start()
        self.addCleanup(images.stop)
        database = mock.patch.object(integration, "DB_PATH", test_database())
        database.start()
        self.addCleanup(database.stop)
        clear_caches()


class OnlineTestCase(OfflineTestCase):
    """The services answer with fixed fake data."""

    services = staticmethod(fake_services)
