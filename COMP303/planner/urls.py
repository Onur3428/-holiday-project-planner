from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("destination/<slug:dest_id>/", views.destination_detail, name="destination_detail"),
]