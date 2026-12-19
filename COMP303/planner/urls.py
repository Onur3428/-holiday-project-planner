from django.urls import path
from . import theme, views

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("theme/", theme.set_theme, name="set_theme"),
    path("compare/", views.compare, name="compare"),
    path("destination/<slug:dest_id>/", views.destination_detail, name="destination_detail"),
    path("destination/<slug:dest_id>/stays/", views.destination_stays, name="destination_stays"),
    path("destination/<slug:dest_id>/print/", views.destination_print, name="destination_print"),
    path("destination/<slug:dest_id>/calendar.ics", views.destination_calendar, name="destination_calendar"),
]