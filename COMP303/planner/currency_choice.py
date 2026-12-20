"""Which currency prices are shown in: USD, TRY or EUR.

Chosen in the trip form (?show=TRY) and remembered in a cookie, so every
page, including My trips, uses it. Without a choice, Turkish visitors see
lira and everyone else dollars.
"""

from django.utils.translation import get_language

DISPLAY_CURRENCIES = ("USD", "TRY", "EUR")
SYMBOLS = {"USD": "$", "TRY": "₺", "EUR": "€"}
COOKIE_NAME = "show_currency"
COOKIE_MAX_AGE = 365 * 24 * 60 * 60


def default_currency():
    return "TRY" if (get_language() or "").startswith("tr") else "USD"


class DisplayCurrencyMiddleware:
    """Sets request.display_currency and remembers an explicit choice."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        chosen = request.GET.get("show")
        if chosen not in DISPLAY_CURRENCIES:
            chosen = None
        saved = request.COOKIES.get(COOKIE_NAME)
        request.display_currency = chosen or (saved if saved in DISPLAY_CURRENCIES else default_currency())
        response = self.get_response(request)
        if chosen and chosen != saved:
            response.set_cookie(COOKIE_NAME, chosen, max_age=COOKIE_MAX_AGE, samesite="Lax")
        return response


def currency_context(request):
    code = getattr(request, "display_currency", "USD")
    return {
        "show": code,
        "show_symbol": SYMBOLS[code],
        "display_currencies": [(c, SYMBOLS[c]) for c in DISPLAY_CURRENCIES],
    }
