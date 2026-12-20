import re
import urllib.parse

from django.test import Client

from planner import packing
from planner.templatetags.money import in_currency, money

from .base import FAKE_RATES, OfflineTestCase, OnlineTestCase


def amounts(html, symbol):
    return [int(a.replace(",", "")) for a in re.findall(re.escape(symbol) + r"([\d,]+)", html)]


class DisplayCurrencyTests(OnlineTestCase):
    def test_money_filter_converts_from_usd(self):
        self.assertEqual(money(100, "USD"), "$100")
        self.assertEqual(money(100, "TRY"), f"₺{round(100 * FAKE_RATES['TRY']):,}")
        self.assertEqual(money(100, "EUR"), "€90")
        self.assertEqual(money(None, "EUR"), "—")
        self.assertEqual(in_currency(84000, "TRY"), "₺84,000")

    def test_choice_is_used_everywhere_and_remembered(self):
        client = Client()
        html = client.get("/?vibe=cultural&budget=2&season=spring&days=5&show=TRY").content.decode()
        self.assertIn("₺", html)
        self.assertEqual(client.cookies["show_currency"].value, "TRY")
        detail = client.get("/destination/istanbul/").content.decode()  # no ?show: the cookie decides
        self.assertIn("Prices are shown in TRY", detail)
        self.assertNotRegex(re.sub(r"<[^>]+>", " ", detail), r"≈ \$")

    def test_turkish_visitors_default_to_lira(self):
        client = Client()
        client.cookies["django_language"] = "tr"
        self.assertIn("₺", client.get("/").content.decode())

    def test_budget_is_typed_in_the_chosen_currency(self):
        # 90,000 lira = 2,000 USD with the fake rate (45): Istanbul (about $1,890) fits, Rome does not.
        response = self.client.get("/?vibe=cultural&budget=2&season=spring&days=5&show=TRY&max_budget=90000")
        cards = {d["id"]: d["budget_check"]["fits"] for d in response.context["destinations"]}
        self.assertTrue(cards["istanbul"])
        self.assertFalse(cards["rome"])
        self.assertIn("Fits your ₺90,000 budget", response.content.decode())

    def test_stays_price_limit_matches_the_shown_prices(self):
        html = self.client.get("/destination/istanbul/stays/?show=TRY&max_price=2500&sort=price_desc").content.decode()
        shown = [int(p.replace(",", "")) for p in re.findall(r'hotel-price">₺([\d,]+)', html)]
        self.assertTrue(shown)
        self.assertTrue(all(price <= 2500 for price in shown))


class ShareTests(OfflineTestCase):
    def test_share_link_reopens_the_same_plan(self):
        html = self.client.get("/destination/rome/?days=4&hotel=0&show=EUR&start=2027-05-03").content.decode()
        url = re.search(r'id="share-url"[^>]*value="([^"]+)"', html).group(1).replace("&amp;", "&")
        friend = Client().get(urllib.parse.urlsplit(url).path + "?" + urllib.parse.urlsplit(url).query)
        self.assertEqual(friend.context["selected_hotel"]["name"], "Trastevere Courtyard")
        self.assertEqual(str(friend.context["start_date"]), "2027-05-03")
        self.assertEqual(friend.context["show"], "EUR")

    def test_whatsapp_and_email_links(self):
        html = self.client.get("/destination/rome/").content.decode()
        whatsapp = re.search(r'href="(https://wa\.me/\?[^"]+)"', html).group(1).replace("&amp;", "&")
        text = urllib.parse.parse_qs(urllib.parse.urlsplit(whatsapp).query)["text"][0]
        self.assertIn("Rome, Italy", text)
        self.assertIn("/destination/rome/?", text)
        self.assertRegex(html, r'href="mailto:\?subject=')

    def test_local_note_only_on_this_computer(self):
        local = Client(HTTP_HOST="127.0.0.1:8000").get("/destination/rome/").content.decode()
        online = Client(HTTP_HOST="travel.example.com").get("/destination/rome/").content.decode()
        self.assertIn("only opens here", local)
        self.assertNotIn("only opens here", online)


class PackingTests(OfflineTestCase):
    def test_temperatures_are_read_from_text(self):
        self.assertEqual(packing.temperatures("Mild 16–20°C weather"), [16, 20])
        self.assertEqual(packing.temperatures("Cold 3°C mornings"), [3])
        self.assertEqual(packing.temperatures("no numbers"), [])

    def tips(self, url):
        return [t["text"] for t in self.client.get(url).context["packing_tips"]]

    def test_hot_rainy_trip(self):
        tips = " | ".join(self.tips("/destination/bangkok/?season=summer&days=8&vibe=food"))
        self.assertIn("sunscreen (about 34°C)", tips)
        self.assertIn("umbrella", tips)
        self.assertIn("laundry", tips)
        self.assertIn("Thai Baht", tips)

    def test_cold_snowy_short_trip(self):
        tips = " | ".join(self.tips("/destination/cappadocia/?season=winter&days=2&vibe=nature"))
        self.assertIn("warm coat", tips)
        self.assertIn("snow", tips)
        self.assertIn("hiking shoes", tips)
        self.assertIn("carry-on", tips)
        self.assertNotIn("long walks in the city", tips)

    def test_tips_follow_the_chosen_style(self):
        tips = " | ".join(self.tips("/destination/tokyo/?season=spring&vibe=cultural"))
        self.assertNotIn("children", tips)
        self.assertIn("bring an adapter", tips)  # Japan uses A/B plugs
        self.assertIn("plugs fit", " | ".join(self.tips("/destination/rome/")))

    def test_print_page_has_the_checklist(self):
        self.assertIn("Packing list", self.client.get("/destination/rome/print/").content.decode())
