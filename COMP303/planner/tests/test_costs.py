from planner import integration, live_data, views

from .base import FAKE_RATES, OfflineTestCase, OnlineTestCase


def destination(dest_id):
    return next(d for d in views.load_destinations() if d["id"] == dest_id)


class IntegrationTests(OfflineTestCase):
    def test_json_and_database_cities_are_combined(self):
        ids = [d["id"] for d in views.load_destinations()]
        self.assertEqual(len(ids), 20)  # 12 + 6 curated extra + 2 database-only
        self.assertIn("amsterdam", ids)
        self.assertIn("barcelona", ids)
        self.assertIn("db_info", destination("istanbul"))
        self.assertNotIn("db_info", destination("kyoto"))

    def test_database_prices_are_converted_with_fallback_rates(self):
        median_try = integration.backend_data().load_destinations(str(integration.DB_PATH))[2]["hotel_per_night"]
        self.assertEqual(destination("istanbul")["db_info"]["median_hotel_usd"], round(median_try / integration.USD_RATES["TRY"]))

    def test_trip_total_uses_the_backend_formula(self):
        rome = destination("rome")
        spend = integration.daily_spend_usd(rome)
        result = integration.trip_total(rome, 150, 5)
        self.assertEqual(result["total_usd"], 480 + 150 * 4 + spend * 5)
        self.assertTrue(result["includes_flight"])

    def test_trip_total_without_flight_data(self):
        result = integration.trip_total(destination("kyoto"), 200, 3)
        self.assertFalse(result["includes_flight"])

    def test_budget_check(self):
        rome = destination("rome")
        total = integration.trip_total(rome, 150, 5)["total_usd"]
        self.assertTrue(integration.budget_check(rome, 150, 5, total + 10)["fits"])
        over = integration.budget_check(rome, 150, 5, total - 10)
        self.assertFalse(over["fits"])
        self.assertEqual(over["difference_usd"], 10)
        self.assertIsNone(integration.budget_check(rome, 150, 5, None))

    def test_stays_are_not_counted_twice(self):
        self.assertEqual(views.count_stays(destination("barcelona")), 200)
        self.assertEqual(views.count_stays(destination("istanbul")), 203)
        self.assertEqual(views.count_stays(destination("kyoto")), 3)

    def test_rates_note_says_approximate_when_offline(self):
        html = self.client.get("/destination/istanbul/").content.decode()
        self.assertIn("approximate rates", html)


class LiveDataTests(OnlineTestCase):
    def test_live_rates_are_used(self):
        rates, info = integration.current_rates()
        self.assertTrue(info["live"])
        self.assertEqual(rates["TRY"], FAKE_RATES["TRY"])
        self.assertIn("2026-12-18", self.client.get("/destination/istanbul/").content.decode())

    def test_live_weather_shows_zero_degrees(self):
        html = self.client.get("/").content.decode()
        self.assertIn("0°C now", html)
        self.assertIn("light rain", self.client.get("/destination/rome/").content.decode())

    def test_weather_is_cached(self):
        live_data.current_weather()
        live_data.current_weather()
        weather_calls = [c for c in self.fetch.call_args_list if "open-meteo" in c.args[0]]
        self.assertEqual(len(weather_calls), 1)
