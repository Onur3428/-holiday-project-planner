import datetime as dt
import re

from planner import calendar_export

from .base import OfflineTestCase


class StaysPageTests(OfflineTestCase):
    def test_lists_every_stay_with_pages(self):
        response = self.client.get("/destination/istanbul/stays/")
        self.assertEqual(response.context["total_count"], 203)
        self.assertEqual(len(response.context["stays"]), 24)
        self.assertEqual(response.context["page_count"], 9)

    def test_filters_and_sorting(self):
        response = self.client.get("/destination/istanbul/stays/?room=Private+room&max_price=60&sort=price_desc")
        stays = response.context["stays"]
        self.assertTrue(stays)
        self.assertTrue(all(s["room_type"] == "Private room" and s["price"] <= 60 for s in stays))
        prices = [s["price"] for s in stays]
        self.assertEqual(prices, sorted(prices, reverse=True))

    def test_picked_stay_is_used_for_the_plan(self):
        listing = self.client.get("/destination/istanbul/stays/").context["stays"][0]
        response = self.client.get(f"/destination/istanbul/?days=4&stay={listing['stay_id']}")
        self.assertEqual(response.context["selected_hotel"]["name"], listing["name"])
        self.assertEqual(response.context["cost"]["nights"], 3)
        # The dropdown can still choose another hotel.
        other = self.client.get(f"/destination/istanbul/?stay={listing['stay_id']}&hotel=0")
        self.assertNotEqual(other.context["selected_hotel"]["name"], listing["name"])


class MapTests(OfflineTestCase):
    def test_map_choices(self):
        response = self.client.get("/destination/rome/?map=2")
        self.assertEqual(response.context["active_map"]["key"], "2")
        self.assertIn("output=embed", response.context["active_map"]["url"])
        fallback = self.client.get("/destination/rome/?map=nonsense")
        self.assertEqual(fallback.context["active_map"]["key"], "hotel")


class CalendarTests(OfflineTestCase):
    def test_default_start_is_the_next_window(self):
        self.assertEqual(calendar_export.default_start("Apr 12 – Apr 19", dt.date(2026, 12, 19)), dt.date(2027, 4, 12))
        self.assertEqual(calendar_export.default_start("Apr 12 – Apr 19", dt.date(2026, 3, 1)), dt.date(2026, 4, 12))
        self.assertEqual(calendar_export.default_start("", dt.date(2026, 12, 19)), dt.date(2027, 1, 18))

    def test_ics_file(self):
        response = self.client.get("/destination/istanbul/calendar.ics?days=5&start=2027-04-12")
        self.assertEqual(response["Content-Type"], "text/calendar; charset=utf-8")
        text = response.content.decode()
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))
        self.assertEqual(text.count("BEGIN:VEVENT"), 1 + 9 + 2)  # stay + 3 days x 3 blocks + 2 free days
        events = text.split("BEGIN:VEVENT")[1:]
        stay = next(e for e in events if "SUMMARY:Stay: " in e)
        self.assertIn("DTSTART;VALUE=DATE:20270412", stay)
        self.assertIn("DTEND;VALUE=DATE:20270416", stay)  # 5 days = 4 nights, check-out on day 5
        free_days = [e for e in events if "SUMMARY:Free day" in e]
        self.assertEqual([re.search(r"DTSTART;VALUE=DATE:(\d+)", e).group(1) for e in free_days], ["20270415", "20270416"])
        first_block = next(e for e in events if "DTSTART:20270412T" in e)
        self.assertIn("DTSTART:20270412T090000", first_block)
        self.assertTrue(all(len(line.encode()) <= 75 for line in text.split("\r\n")))


class PrintAndCompareTests(OfflineTestCase):
    def test_print_page(self):
        html = self.client.get("/destination/rome/print/?days=4&start=2027-05-03").content.decode()
        self.assertIn("Monday 3 May 2027", html)
        self.assertEqual(len(re.findall(r'class="day-start"', html)), 4)

    def test_compare_never_shows_the_same_city_twice(self):
        response = self.client.get("/compare/?a=rome&b=rome")
        ids = [c["destination"]["id"] for c in response.context["cities"]]
        self.assertEqual(ids[0], "rome")
        self.assertNotEqual(ids[1], "rome")

    def test_cheaper_label_only_for_same_basis(self):
        cities = self.client.get("/compare/?a=istanbul&b=kyoto").context["cities"]
        self.assertFalse(any(c.get("is_cheaper") for c in cities))
        cities = self.client.get("/compare/?a=istanbul&b=barcelona&days=5").context["cities"]
        self.assertTrue(cities[0].get("is_cheaper"))


class ThemeAndLanguageTests(OfflineTestCase):
    def test_theme_cycle_and_safe_redirect(self):
        response = self.client.get("/theme/?theme=dark&next=/about/")
        self.assertEqual(response["Location"], "/about/")
        self.assertEqual(response.cookies["theme"].value, "dark")
        self.assertIn('data-theme="dark"', self.client.get("/").content.decode())
        evil = self.client.get("/theme/?theme=light&next=https://evil.example")
        self.assertEqual(evil["Location"], "/")

    def test_language_switch(self):
        response = self.client.get("/language/?lang=tr&next=/about/")
        self.assertEqual(response["Location"], "/about/")
        self.assertIn("Hakkımızda", self.client.get("/about/").content.decode())
        self.assertEqual(self.client.get("/language/?lang=tr&next=https://evil.example")["Location"], "/")
