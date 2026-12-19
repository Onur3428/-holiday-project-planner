from django.test import Client

from .base import OfflineTestCase

PAGES = [
    "/",
    "/?vibe=romantic&budget=1&season=autumn&days=4&max_budget=1500&fits=1&order=price",
    "/?vibe=bad&budget=99&season=x&days=abc&max_budget=abc&currency=XXX&country=Mars",
    "/about/",
    "/destination/istanbul/?days=5&max_budget=900",
    "/destination/barcelona/?days=2&map=1",
    "/destination/kyoto/?days=1&hotel=99&stay=abc&start=bad-date",
    "/destination/istanbul/stays/?page=2&sort=rating&room=Private+room&max_price=80",
    "/destination/rome/print/",
    "/compare/?a=istanbul&b=kyoto&max_budget=2000",
    "/accounts/login/",
    "/accounts/signup/",
]


class PagesLoadTests(OfflineTestCase):
    def test_all_pages_load_in_both_languages(self):
        for language in ("en", "tr"):
            client = Client()
            client.cookies["django_language"] = language
            for page in PAGES:
                with self.subTest(language=language, page=page):
                    self.assertEqual(client.get(page).status_code, 200)

    def test_unknown_destination_is_404(self):
        for page in ("/destination/atlantis/", "/destination/atlantis/stays/",
                     "/destination/atlantis/print/", "/destination/atlantis/calendar.ics"):
            with self.subTest(page=page):
                self.assertEqual(self.client.get(page).status_code, 404)

    def test_home_shows_six_results_of_fourteen(self):
        response = self.client.get("/?vibe=cultural&budget=2&season=spring")
        self.assertEqual(len(response.context["destinations"]), 6)
        self.assertEqual(response.context["match_count"], 14)

    def test_back_link_keeps_filters(self):
        html = self.client.get(
            "/destination/rome/?vibe=food&budget=1&season=summer&currency=EUR&country=Italy&days=4"
        ).content.decode()
        self.assertIn("currency=EUR&amp;country=Italy&amp;days=4", html)
