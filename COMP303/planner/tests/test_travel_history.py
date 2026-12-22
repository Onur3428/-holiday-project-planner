"""Step 6 of the trip form: where the visitor has been before."""

from planner import integration, live_data, packing, travel_history, views
from planner.tests.base import OfflineTestCase

QUERY = "/?vibe=cultural&budget=2&season=spring"
FORM = {"vibe": "cultural", "budget": "2", "season": "spring", "currency": "any",
        "country": "any", "days": "7", "show": "USD"}


class TravelHistoryTests(OfflineTestCase):
    def plan(self, **answers):
        """Send the trip form and return the results page."""
        return self.client.post("/plan/", {**FORM, **answers}, follow=True)

    def ids(self, response):
        return [d["id"] for d in response.context["destinations"]]

    def note(self, response, city):
        return next(d["history_note"] for d in response.context["destinations"] if d["id"] == city)

    def test_skipping_the_step_changes_nothing(self):
        expected, count = views.pick_destinations("cultural", 2, "spring", "any", "any")
        for answers in ({}, {"been": ""}, {"been": "yes"}, {"been": "", "visited": ["rome"]}):
            with self.subTest(answers=answers):
                response = self.plan(**answers)
                self.assertEqual(self.ids(response), [d["id"] for d in expected])
                self.assertEqual(response.context["match_count"], count)

    def test_answers_stay_out_of_the_address(self):
        response = self.client.post(
            "/plan/", {**FORM, "max_budget": "2000", "been": "yes", "home": "Turkey", "visited": ["rome"]}
        )
        self.assertEqual(response.status_code, 302)
        for private in ("rome", "Turkey", "been", "feeling"):
            self.assertNotIn(private, response.url)
        self.assertIn("max_budget=2000", response.url)
        cookie = self.client.cookies["travel_history"]
        self.assertIn("rome", cookie.value)
        self.assertTrue(cookie["httponly"])
        share = self.client.get("/destination/porto/").context["share"]
        self.assertNotIn("rome", str(share))

    def test_similar_cities_move_up_with_a_reason(self):
        before = self.ids(self.client.get(QUERY))
        response = self.plan(been="yes", visited=["rome"], **{"feeling-rome": "liked"})
        self.assertNotIn("porto", before)
        self.assertEqual(self.ids(response)[0], "porto")
        self.assertIn("Because you liked Rome", self.note(response, "porto")["reason"])

    def test_disliked_city_pushes_similar_cities_down(self):
        cities = views.load_destinations()
        by_id = {d["id"]: d for d in cities}
        disliked = travel_history.History(been="yes", visited={"rome": "disliked"})
        bonus, reason = travel_history.assess(by_id["porto"], disliked, cities, views.VIBE_LABELS)
        self.assertLess(bonus, 0)
        self.assertEqual(reason, "")
        self.assertLess(bonus, travel_history.assess(by_id["reykjavik"], disliked, cities, {})[0])

    def test_new_mood_prefers_different_cities(self):
        cities = views.load_destinations()
        by_id = {d["id"]: d for d in cities}
        history = travel_history.History(been="yes", mood="new", visited={"rome": "liked"})
        def bonus(city):
            return travel_history.assess(by_id[city], history, cities, {})[0]
        self.assertGreater(bonus("reykjavik"), bonus("porto"))

    def test_bonus_never_outweighs_a_budget_match(self):
        cities = views.load_destinations()
        histories = [
            travel_history.History(been="yes", mood=mood, visited={"rome": "liked", "ubud-bali": "disliked"})
            for mood in travel_history.MOODS
        ] + [travel_history.History(been="no", home="Turkey")]
        for history in histories:
            values = [
                travel_history.assess(d, history, cities, {})[0]
                for d in cities if d["id"] not in history.visited
            ]
            self.assertLessEqual(max(values) - min(values), 3)
            self.assertLessEqual(max(values), travel_history.MAX_BONUS)

    def test_visited_cities_are_marked_or_hidden(self):
        answers = {"been": "yes", "visited": ["istanbul"], "feeling-istanbul": "ok", "country": "Turkey"}
        marked = self.plan(**answers)
        self.assertIn("istanbul", self.ids(marked))
        self.assertEqual(self.note(marked, "istanbul")["visited"], "It was OK")
        self.assertContains(marked, "tag-visited")
        hidden = self.plan(**answers, hide="1")
        self.assertNotIn("istanbul", self.ids(hidden))
        self.assertEqual(hidden.context["match_count"], marked.context["match_count"] - 1)

    def test_home_country_is_not_abroad(self):
        response = self.plan(been="yes", home="Turkey", visited=["istanbul", "rome"])
        self.assertEqual(response.context["history"].visited, {"rome": "liked"})
        response = self.plan(been="no", home="Turkey", abroad="1")
        self.assertNotIn("Turkey", {d["country"] for d in response.context["destinations"]})
        # Filtering on the home country still shows it.
        response = self.plan(been="no", home="Turkey", abroad="1", country="Turkey")
        self.assertIn("istanbul", self.ids(response))

    def test_home_cities_are_not_offered_in_the_list(self):
        def listed(page):
            return {c["id"] for _name, cities in page.context["history_groups"] for c in cities}
        self.assertIn("istanbul", listed(self.client.get("/")))
        self.client.cookies["django_language"] = "tr"  # Turkey is pre-filled
        self.assertNotIn("istanbul", listed(self.client.get("/")))

    def test_first_trip_prefers_cities_close_to_home(self):
        response = self.plan(been="no", home="Turkey", abroad="1")
        self.assertEqual(self.ids(response)[0], "athens")
        self.assertIn("km from", self.note(response, "athens")["reason"])
        tips = " ".join(t["text"] for t in self.client.get("/destination/athens/").context["packing_tips"])
        self.assertIn("First trip abroad", tips)
        at_home = " ".join(t["text"] for t in self.client.get("/destination/istanbul/").context["packing_tips"])
        self.assertNotIn("First trip abroad", at_home)

    def test_city_page_button_adds_and_removes(self):
        self.client.post("/destination/rome/visited/", {"feeling": "liked", "next": "/destination/rome/"})
        self.assertEqual(self.client.get("/destination/rome/").context["visited_feeling"], "liked")
        self.client.post("/destination/rome/visited/", {"feeling": ""})
        self.assertEqual(self.client.get("/destination/rome/").context["visited_feeling"], "")
        response = self.client.post("/destination/rome/visited/", {"feeling": "ok", "next": "https://evil.example/"})
        self.assertEqual(response.url, "/")

    def test_clear_and_broken_cookies(self):
        self.plan(been="yes", visited=["rome"])
        self.client.post("/travel-history/clear/", {"next": QUERY})
        self.assertEqual(self.client.get(QUERY).context["history"].been, "")
        for value in ("%%%", "been=yes&liked=atlantis.<script>&mood=x", "been=maybe&home=Narnia"):
            with self.subTest(cookie=value):
                self.client.cookies["travel_history"] = value
                response = self.client.get(QUERY)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["history"].visited, {})

    def test_every_city_has_a_region_position_rate_and_plug(self):
        known = {country for _name, keys in travel_history.REGIONS for country in keys}
        for city in views.load_destinations():
            with self.subTest(city=city["id"]):
                key = integration._country_key(city["country"])
                self.assertIn(key, known)
                self.assertIn(key, packing.PLUGS)
                self.assertIn(city["id"], live_data.CITY_COORDINATES)
                self.assertIn(city["currency"]["code"], integration.USD_RATES)
