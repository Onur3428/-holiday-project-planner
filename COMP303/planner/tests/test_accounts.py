from django.contrib.auth.models import User
from django.test import Client

from planner.models import SavedTrip

from .base import OfflineTestCase

PASSWORD = "Trip-2027-plan!"


class AccountTests(OfflineTestCase):
    def test_signup_logs_in_and_goes_to_my_trips(self):
        response = self.client.post(
            "/accounts/signup/", {"username": "new_user", "password1": PASSWORD, "password2": PASSWORD}
        )
        self.assertRedirects(response, "/my-trips/")
        self.assertTrue(User.objects.filter(username="new_user").exists())

    def test_save_open_and_delete_a_trip(self):
        user = User.objects.create_user("ali", password=PASSWORD)
        self.client.force_login(user)
        response = self.client.post("/my-trips/save/", {
            "destination": "istanbul", "query": "days=5&hotel=0", "days": "5",
            "start": "2027-05-01", "hotel_name": "Karaköy Port Hotel", "total_usd": "1567",
        })
        self.assertRedirects(response, "/my-trips/")
        trip = SavedTrip.objects.get(user=user)
        self.assertEqual(trip.destination_name, "Istanbul, Turkey")
        self.assertIn("Karaköy Port Hotel", self.client.get("/my-trips/").content.decode())
        self.client.post(f"/my-trips/{trip.pk}/delete/")
        self.assertFalse(SavedTrip.objects.exists())

    def test_users_cannot_delete_each_others_trips(self):
        owner = User.objects.create_user("owner", password=PASSWORD)
        trip = SavedTrip.objects.create(user=owner, destination_id="rome", destination_name="Rome, Italy")
        self.client.force_login(User.objects.create_user("other", password=PASSWORD))
        self.assertEqual(self.client.post(f"/my-trips/{trip.pk}/delete/").status_code, 404)
        self.assertTrue(SavedTrip.objects.filter(pk=trip.pk).exists())

    def test_logged_out_save_goes_to_login_and_back_to_the_plan(self):
        response = self.client.post("/my-trips/save/", {"destination": "rome", "query": "days=4"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/?next=/destination/rome/", response["Location"])

    def test_forms_are_csrf_protected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(User.objects.create_user("csrf", password=PASSWORD))
        self.assertEqual(client.post("/my-trips/save/", {"destination": "rome"}).status_code, 403)

    def test_login_ignores_outside_redirects(self):
        User.objects.create_user("safe", password=PASSWORD)
        response = self.client.post("/accounts/login/", {"username": "safe", "password": PASSWORD, "next": "https://evil.example"})
        self.assertEqual(response["Location"], "/my-trips/")
