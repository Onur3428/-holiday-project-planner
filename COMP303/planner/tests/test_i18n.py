from pathlib import Path

from django.conf import settings
from django.test import Client

from .base import OfflineTestCase


class TurkishTests(OfflineTestCase):
    def tr_client(self):
        client = Client()
        client.cookies["django_language"] = "tr"
        return client

    def test_home_in_turkish(self):
        html = self.tr_client().get("/?vibe=romantic&budget=2&season=autumn&days=4").content.decode()
        for text in ("KISA LİSTENİZ", "Romantik Kaçamak", "GEZİ TOPLAMI · 4 GÜN", "Şunlar için uygun", 'lang="tr"'):
            with self.subTest(text=text):
                self.assertIn(text, html)

    def test_dates_and_django_messages_in_turkish(self):
        client = self.tr_client()
        self.assertIn("12 Nis 2027", client.get("/destination/istanbul/?start=2027-04-12").content.decode())
        html = client.post("/accounts/signup/", {"username": "", "password1": "a", "password2": "b"}).content.decode()
        self.assertIn("Bu alan zorunludur", html)

    def test_every_string_is_translated(self):
        po = Path(settings.BASE_DIR) / "locale" / "tr" / "LC_MESSAGES" / "django.po"
        mo = po.with_suffix(".mo")
        self.assertTrue(mo.exists(), "compiled translations are missing")
        text = po.read_text(encoding="utf-8")
        entries = text.split("\n\n")[1:]
        empty = [e for e in entries if 'msgstr ""' in e and "msgstr \"\"\n\"" not in e and "msgid_plural" not in e]
        self.assertEqual(empty, [])
        self.assertNotIn("#, fuzzy", text)
