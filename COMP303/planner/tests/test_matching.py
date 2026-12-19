from planner import trip_details as td
from planner import views

from .base import OfflineTestCase


class MatchingTests(OfflineTestCase):
    def test_ranking_functions_still_rank_istanbul_first_for_cultural_spring(self):
        ranked, count = views.pick_destinations("cultural", 2, "spring", "any", "any")
        self.assertEqual(ranked[0]["id"], "istanbul")
        self.assertEqual(count, 14)

    def test_travel_style_decides_the_winner(self):
        # Tokyo also fits summer and $$ and has a higher base score, so only
        # the travel style puts Antalya first.
        ranked, _ = views.pick_destinations("relaxing", 2, "summer", "any", "any")
        self.assertEqual(ranked[0]["id"], "antalya")

    def test_currency_and_country_filters(self):
        ranked, count = views.pick_destinations("cultural", 2, "spring", "EUR", "Italy")
        self.assertEqual({d["id"] for d in ranked}, {"rome", "florence"})
        self.assertEqual(count, 2)

    def test_match_percent_follows_the_score(self):
        self.assertEqual(td.match_percent(11, 11), 100)
        self.assertEqual(td.match_percent(0, 11), 0)
        self.assertEqual(td.match_percent(5, 0), 0)

    def test_summary_says_what_fits_and_what_does_not(self):
        destination = {"vibes": ["cultural"], "related_vibes": [], "budget_fit": [2], "best_seasons": ["spring"]}
        text = td.build_summary(destination, "cultural", "cultural city", 1, "value-conscious", "autumn", "autumn")
        self.assertEqual(
            text,
            "Good for cultural city travel. Less ideal for value-conscious spending and an autumn trip.",
        )

    def test_extra_travel_styles_are_loaded(self):
        for style in ("nightlife", "romantic", "family"):
            with self.subTest(style=style):
                self.assertIn(style, views.VIBE_LABELS)
                strong = [d for d in views.load_destinations() if style in d["vibes"]]
                self.assertGreaterEqual(len(strong), 3)

    def test_result_options_filter_and_sort(self):
        response = self.client.get("/?vibe=cultural&budget=2&season=spring&days=5&max_budget=2000&fits=1&order=price")
        cards = response.context["destinations"]
        totals = [d["trip_total"]["total_usd"] for d in cards]
        self.assertEqual(totals, sorted(totals))
        self.assertTrue(all(d["budget_check"]["fits"] for d in cards))
        self.assertLess(response.context["match_count"], 14)

    def test_fits_filter_needs_a_budget(self):
        response = self.client.get("/?fits=1")
        self.assertFalse(response.context["fits_only"])
        self.assertEqual(len(response.context["destinations"]), 6)
