"""Light / dark mode switch, without JavaScript.

The header button is a normal link to set_theme. The choice is stored in a
cookie and the browser is sent back to the page it came from. With no
cookie ("auto") the site follows the computer's own light or dark setting.
"""

from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

COOKIE_NAME = "theme"
COOKIE_MAX_AGE = 365 * 24 * 60 * 60  # one year

THEMES = {
    "auto": {"label": "Auto (follows your computer)", "icon": "🖥️"},
    "dark": {"label": "Dark", "icon": "🌙"},
    "light": {"label": "Light", "icon": "☀️"},
}
# Each click moves to the next mode.
NEXT_THEME = {"auto": "dark", "dark": "light", "light": "auto"}


def current_theme(request):
    value = request.COOKIES.get(COOKIE_NAME, "auto")
    return value if value in THEMES else "auto"


def theme_context(request):
    """Template values for the <html> tag and the header button."""
    theme = current_theme(request)
    next_theme = NEXT_THEME[theme]
    return {
        "theme": theme,
        "theme_icon": THEMES[theme]["icon"],
        "theme_label": THEMES[theme]["label"],
        "next_theme": next_theme,
        "next_theme_label": THEMES[next_theme]["label"],
    }


def set_theme(request):
    """Save the chosen theme and go back to the page the user was on."""
    choice = request.GET.get("theme")
    if choice not in THEMES:
        choice = NEXT_THEME[current_theme(request)]

    next_url = request.GET.get("next") or "/"
    # Only go back to pages on this site, never to another website.
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = "/"

    response = redirect(next_url)
    if choice == "auto":
        response.delete_cookie(COOKIE_NAME)
    else:
        response.set_cookie(COOKIE_NAME, choice, max_age=COOKIE_MAX_AGE, samesite="Lax")
    return response


def rates_context(request):
    """Where the USD conversions on the page come from (live or estimated)."""
    from . import integration  # imported here so settings are ready

    return {"rates_info": integration.rates_info()}
