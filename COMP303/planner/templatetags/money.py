"""Show prices in the visitor's chosen currency (USD, TRY or EUR).

Prices are stored in USD. {{ amount|money:show }} converts a USD amount
with the same exchange rates as the rest of the site and adds the symbol;
{{ amount|in_currency:show }} only formats an amount that is already in
that currency (like the budget the visitor typed).
"""

from django import template

from planner import integration
from planner.currency_choice import SYMBOLS

register = template.Library()


def _format(amount, code):
    symbol = SYMBOLS.get(code, "$")
    return f"{symbol}{int(round(amount)):,}"


@register.filter
def money(amount_usd, code="USD"):
    if amount_usd is None or amount_usd == "":
        return "—"
    try:
        amount_usd = float(amount_usd)
    except (TypeError, ValueError):
        return "—"
    if code and code != "USD":
        amount_usd = integration.from_usd(amount_usd, code)
    return _format(amount_usd, code or "USD")


@register.filter
def in_currency(amount, code="USD"):
    if amount is None or amount == "":
        return "—"
    try:
        return _format(float(amount), code or "USD")
    except (TypeError, ValueError):
        return "—"
