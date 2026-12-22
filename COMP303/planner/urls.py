from django.urls import path
from . import accounts, theme, views

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("theme/", theme.set_theme, name="set_theme"),
    path("language/", theme.set_language_link, name="set_language_link"),
    path("plan/", views.plan_trip, name="plan_trip"),
    path("travel-history/clear/", views.clear_travel_history, name="clear_travel_history"),
    path("compare/", views.compare, name="compare"),
    path("accounts/signup/", accounts.signup, name="signup"),
    path("accounts/login/", accounts.SiteLoginView.as_view(), name="login"),
    path("accounts/logout/", accounts.SiteLogoutView.as_view(), name="logout"),
    path("my-trips/", accounts.my_trips, name="my_trips"),
    path("my-trips/save/", accounts.save_trip, name="save_trip"),
    path("my-trips/<int:trip_id>/delete/", accounts.delete_trip, name="delete_trip"),
    path("destination/<slug:dest_id>/", views.destination_detail, name="destination_detail"),
    path("destination/<slug:dest_id>/visited/", views.mark_visited, name="mark_visited"),
    path("destination/<slug:dest_id>/stays/", views.destination_stays, name="destination_stays"),
    path("destination/<slug:dest_id>/print/", views.destination_print, name="destination_print"),
    path("destination/<slug:dest_id>/calendar.ics", views.destination_calendar, name="destination_calendar"),
    path("itinerary/", views.itinerary_page_view, name="itinerary_page"),
    path("itinerary/generate/", views.generate_itinerary_view, name="generate_itinerary_view"),
]