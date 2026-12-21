from unittest import mock

from django.test import Client

from planner import integration, views

from .base import OfflineTestCase

FAKE_PLAN = {"days": [{"day": 1, "title": "Old town", "area": "Centre",
                       "blocks": [{"period": "MORNING", "time": "09:00 AM", "activity": "City Museum",
                                   "detail": "Start with the museum.", "tip": "Go early."}],
                       "meals": {"lunch": {"place": "Market hall", "dish": "Local soup"}}}]}


class FakeItinerary:
    calls = []

    @classmethod
    def generate_itinerary(cls, city, country, days, answers, activities):
        cls.calls.append((city, country, days, answers, activities))
        return FAKE_PLAN


class AiItineraryTests(OfflineTestCase):
    def setUp(self):
        super().setUp()
        FakeItinerary.calls = []
        views._ai_cache.clear()
        self.fake = mock.patch.object(integration, "backend_itinerary", return_value=FakeItinerary)
        self.fake.start()
        self.addCleanup(mock.patch.stopall)

    def test_form_page_is_filled_from_a_city_link(self):
        html = self.client.get("/itinerary/?city=Istanbul&country=Turkey&days=20&style=Foodie").content.decode()
        self.assertIn('value="Istanbul"', html)
        self.assertIn('value="14"', html)  # days kept within 1-14

    def test_city_pages_link_to_the_ai_page(self):
        html = self.client.get("/destination/rome/?vibe=food&days=5").content.decode()
        self.assertIn("/itinerary/?city=Rome&amp;country=Italy&amp;days=5&amp;style=Foodie", html)

    def test_plan_is_shown_with_database_activities(self):
        response = self.client.post("/itinerary/generate/", {"city": "Istanbul", "country": "Turkey", "days": "2", "style": "Cultural"})
        self.assertContains(response, "City Museum")
        self.assertContains(response, "Local soup")
        city, country, days, answers, activities = FakeItinerary.calls[0]
        self.assertEqual((city, days, answers["style"]), ("Istanbul", 2, "Cultural"))
        names = [a["name"] for a in activities]
        self.assertIn("Istanbul City Museum", names)
        self.assertNotIn("Istanbul Bus Company", names)  # transport left out

    def test_same_plan_is_not_generated_twice(self):
        data = {"city": "Rome", "country": "Italy", "days": "3", "style": "Cultural"}
        self.client.post("/itinerary/generate/", data)
        self.client.post("/itinerary/generate/", data)
        self.assertEqual(len(FakeItinerary.calls), 1)

    def test_errors_are_shown_not_cached(self):
        with mock.patch.object(FakeItinerary, "generate_itinerary", return_value={"error": "Itinerary unavailable: API key is not set"}):
            response = self.client.post("/itinerary/generate/", {"city": "Rome"})
        self.assertContains(response, "API key is not set")
        self.assertEqual(views._ai_cache, {})

    def test_only_post_and_csrf_protected(self):
        self.assertEqual(self.client.get("/itinerary/generate/").status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/itinerary/generate/", {"city": "Rome"}).status_code, 403)

    def test_without_api_key_the_real_module_reports_it(self):
        self.fake.stop()  # use Kaan's real backend/itinerary.py
        with mock.patch.dict("os.environ", {}, clear=True):
            response = self.client.post("/itinerary/generate/", {"city": "Rome", "country": "Italy", "days": "1"})
        self.assertContains(response, "API key is not set")
