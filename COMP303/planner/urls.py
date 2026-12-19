from django.urls import path
from . import theme, views

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("theme/", theme.set_theme, name="set_theme"),
    path("destination/<slug:dest_id>/", views.destination_detail, name="destination_detail"),
]