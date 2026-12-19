"""Shared test setup: no real network, fresh caches for every test."""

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


class OnlineTestCase(OfflineTestCase):
    """The services answer with fixed fake data."""

    services = staticmethod(fake_services)
