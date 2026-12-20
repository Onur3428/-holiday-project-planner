from django.conf import settings
from django.db import models


class SavedTrip(models.Model):
    """A trip plan a user saved: the destination plus the page settings."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_trips"
    )
    destination_id = models.CharField(max_length=64)
    destination_name = models.CharField(max_length=150)
    # Query string of the plan page (days, hotel, budget, start date, ...).
    query = models.TextField(blank=True)
    days = models.PositiveSmallIntegerField(default=7)
    hotel_name = models.CharField(max_length=200, blank=True)
    total_usd = models.PositiveIntegerField(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.destination_name} ({self.user})"
