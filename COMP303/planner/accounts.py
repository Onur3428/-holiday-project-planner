"""Sign up, log in, log out and saved trips (plain HTML forms, no JavaScript)."""

from functools import lru_cache

from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import LoginView, LogoutView
from django.db import DatabaseError, connection
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

SETUP_TEMPLATE = "registration/setup_needed.html"


def accounts_ready():
    """True once the account tables exist (after "python manage.py migrate")."""
    if _ready_cache():
        return True
    _ready_cache.cache_clear()
    return False


@lru_cache(maxsize=1)
def _ready_cache():
    try:
        tables = connection.introspection.table_names()
    except DatabaseError:
        return False
    return {"auth_user", "django_session", "planner_savedtrip"} <= set(tables)


def account_context(request):
    """Header values: is the visitor logged in, and are accounts set up yet?"""
    ready = accounts_ready()
    user = getattr(request, "user", None)
    logged_in = False
    if ready and user is not None:
        try:
            logged_in = user.is_authenticated
        except DatabaseError:
            logged_in = False
    return {"accounts_ready": ready, "logged_in": logged_in}


def _setup_needed(request):
    return render(request, SETUP_TEMPLATE, status=503)


def _safe_next(request, fallback):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return fallback


def signup(request):
    if not accounts_ready():
        return _setup_needed(request)
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect(_safe_next(request, "my_trips"))
    else:
        form = UserCreationForm()
    return render(request, "registration/signup.html", {"form": form, "next": _safe_next(request, "")})


class SiteLoginView(LoginView):
    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        if not accounts_ready():
            return _setup_needed(request)
        return super().dispatch(request, *args, **kwargs)


class SiteLogoutView(LogoutView):
    """Log out with a POST from the header button."""


@require_POST
def save_trip(request):
    from . import views  # avoid an import loop

    dest_id = request.POST.get("destination", "")
    if not request.user.is_authenticated:
        # Back to the plan after logging in (the save address only takes forms).
        plan_url = f"/destination/{dest_id}/?{request.POST.get('query', '')}"
        if not url_has_allowed_host_and_scheme(plan_url, allowed_hosts={request.get_host()}):
            plan_url = "/"
        return redirect_to_login(plan_url)
    destination = next((d for d in views.load_destinations() if d["id"] == dest_id), None)
    if destination is None:
        raise Http404("Destination not found")

    def number(name):
        try:
            return int(request.POST.get(name, ""))
        except ValueError:
            return None

    from . import calendar_export

    request.user.saved_trips.create(
        destination_id=dest_id,
        destination_name=destination.get("name", dest_id)[:150],
        query=request.POST.get("query", "")[:2000],
        days=number("days") or 7,
        hotel_name=request.POST.get("hotel_name", "")[:200],
        total_usd=number("total_usd"),
        start_date=calendar_export.parse_start(request.POST.get("start")),
    )
    return redirect("my_trips")


@login_required
def my_trips(request):
    if not accounts_ready():
        return _setup_needed(request)
    return render(request, "my_trips.html", {"trips": request.user.saved_trips.all()})


@require_POST
@login_required
def delete_trip(request, trip_id):
    trip = get_object_or_404(request.user.saved_trips, pk=trip_id)
    trip.delete()
    return redirect("my_trips")
