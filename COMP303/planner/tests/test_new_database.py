"""The site with a database in Furkan's newer format (db_backend/seed.py, Dec 2026).

That format stores prices already in USD (destinations.currency = 'USD'),
adds hotel_per_night and avg_daily_spend columns, uses official country
names ('United Kingdom of Great Britain and Northern Ireland') and new
climates (Tropical, Subtropical, Continental).
"""

import sqlite3
import tempfile
from pathlib import Path
from unittest import mock

from planner import integration, views

from .base import OfflineTestCase, clear_caches

SCHEMA = """
CREATE TABLE destinations (id INTEGER PRIMARY KEY, city VARCHAR(100), country VARCHAR(100),
  climate VARCHAR(50), primary_vibe VARCHAR(50), avg_flight_cost INTEGER,
  hotel_per_night INTEGER, avg_daily_spend INTEGER, currency VARCHAR(3));
CREATE TABLE hotels (id INTEGER PRIMARY KEY, destination_id INTEGER, name VARCHAR(150),
  price_per_night INTEGER, star_rating INTEGER, property_type VARCHAR(50));
CREATE TABLE activities (id INTEGER PRIMARY KEY, destination_id INTEGER, name VARCHAR(150),
  cost INTEGER, duration_hours INTEGER);
"""

CITIES = [
    # id, city, country, climate, vibe, flight, daily spend (USD)
    (1, "London", "United Kingdom of Great Britain and Northern Ireland", "Temperate", "Cultural", 470, 130),
    (2, "Istanbul", "Türkiye", "Temperate", "Cultural", 400, 65),
    (3, "Singapore", "Singapore", "Tropical", "Cultural", 900, 110),
    (4, "Winnipeg", "Canada", "Continental", "Adventure", 740, 80),
]


def build_database(path):
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    for dest_id, city, country, climate, vibe, flight, spend in CITIES:
        connection.execute(
            "INSERT INTO destinations VALUES (?,?,?,?,?,?,?,?,?)",
            (dest_id, city, country, climate, vibe, flight, 0, spend, "USD"),
        )
        for n, price in enumerate((80, 120, 160, 200, 260)):  # already USD
            connection.execute(
                "INSERT INTO hotels (destination_id, name, price_per_night, star_rating, property_type) VALUES (?,?,?,?,?)",
                (dest_id, f"{city} stay {n}", price, 4, "Entire home/apt"),
            )
        for name in ("City Museum", "Old Market", "River Park", "Festival Week", "Bus Company"):
            connection.execute(
                "INSERT INTO activities (destination_id, name, cost, duration_hours) VALUES (?,?,?,?)",
                (dest_id, f"{city} {name}", 0, 2),
            )
    connection.commit()
    connection.close()


class NewDatabaseFormatTests(OfflineTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "travel_planner.db"
        build_database(path)
        patcher = mock.patch.object(integration, "DB_PATH", path)
        patcher.start()
        self.addCleanup(patcher.stop)
        clear_caches()

    def by_id(self):
        return {d["id"]: d for d in views.load_destinations()}

    def test_new_cities_appear_with_clean_country_names(self):
        cities = self.by_id()
        self.assertIn("london", cities)
        self.assertIn("singapore", cities)
        self.assertIn("winnipeg", cities)
        self.assertEqual(cities["london"]["country"], "United Kingdom")
        self.assertEqual(cities["london"]["name"], "London, United Kingdom")

    def test_usd_prices_are_not_converted_again(self):
        london = self.by_id()["london"]
        self.assertEqual(london["db_info"]["median_hotel_usd"], 160)
        self.assertEqual(sorted(h["price"] for h in london["hotels"]), [120, 160, 200])
        # Istanbul (JSON city) gets database facts in USD, not divided by the lira rate.
        self.assertEqual(self.by_id()["istanbul"]["db_info"]["median_hotel_usd"], 160)

    def test_local_currency_and_daily_spend(self):
        london = self.by_id()["london"]
        self.assertEqual(london["currency"]["code"], "GBP")
        self.assertEqual(london["currency"]["symbol"], "£")
        budget = london["currency"]["daily_budget"]
        self.assertEqual(budget["min"], integration.from_usd(130 * 0.75, "GBP"))
        self.assertIn("travel database", budget["note"])

    def test_new_climates_get_seasons(self):
        cities = self.by_id()
        self.assertEqual(cities["singapore"]["best_seasons"], ["winter", "spring"])
        self.assertEqual(cities["winnipeg"]["best_seasons"], ["summer"])

    def test_pages_work_for_new_cities(self):
        for page in ("/destination/london/", "/destination/london/stays/", "/destination/singapore/print/",
                     "/destination/winnipeg/calendar.ics", "/compare/?a=london&b=istanbul"):
            with self.subTest(page=page):
                self.assertEqual(self.client.get(page).status_code, 200)
        stays = self.client.get("/destination/london/stays/").context
        self.assertEqual(stays["total_count"], 5)

    def test_search_includes_new_cities(self):
        response = self.client.get("/?vibe=cultural&budget=2&season=summer&country=Singapore")
        self.assertEqual([d["id"] for d in response.context["destinations"]], ["singapore"])

    def test_old_format_prices_are_converted_from_local_currency(self):
        from .base import build_test_database
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        old = Path(folder.name) / "old.db"
        # Old format: same tables but prices in lira and no currency column.
        build_test_database(old, cities=[(3, "Istanbul", "Turkey", "Temperate", "Cultural", 400, 65)],
                            listings=3, price_currency=None)
        connection = sqlite3.connect(old)
        connection.executescript(
            "CREATE TABLE d2 AS SELECT id, city, country, climate, primary_vibe, avg_flight_cost FROM destinations;"
            "DROP TABLE destinations; ALTER TABLE d2 RENAME TO destinations;"
            "UPDATE hotels SET price_per_night = price_per_night * 100;"
        )
        connection.close()
        with mock.patch.object(integration, "DB_PATH", old):
            clear_caches()
            istanbul = self.by_id()["istanbul"]
        # median of 1500, 2000, 2500 lira = 2000 lira -> USD at the fallback rate
        self.assertEqual(istanbul["db_info"]["median_hotel_usd"], round(2000 / integration.USD_RATES["TRY"]))

    def test_the_database_with_more_cities_is_chosen(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        small, big = Path(folder.name) / "small.db", Path(folder.name) / "big.db"
        build_database(big)
        connection = sqlite3.connect(small)
        connection.executescript(SCHEMA)
        connection.close()
        with mock.patch.object(integration, "DB_CANDIDATES", (small, big)):
            self.assertEqual(integration.choose_database(), big)
