# currency.py
# Converts amounts from the statement's currency to the one picked on the dashboard.
# Live rates come from the free Frankfurter API (European Central Bank data, no key needed).
# If that can't be reached, it uses rough built-in rates and says so.

import json
import urllib.request

CURRENCIES = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "AED": "AED ", "SGD": "S$", "AUD": "A$", "CAD": "C$"}

# rough fallback: how many INR one unit is worth (approximate, December 2026)
APPROX_IN_INR = {"INR": 1, "USD": 92, "EUR": 100, "GBP": 118, "AED": 25, "SGD": 70, "AUD": 60, "CAD": 66}


def get_rate(from_cur, to_cur):
    """Returns (rate, is_live). Multiply an amount in from_cur by rate to get to_cur."""
    if from_cur == to_cur:
        return 1.0, True
    try:
        url = f"https://api.frankfurter.app/latest?from={from_cur}&to={to_cur}"
        with urllib.request.urlopen(url, timeout=5) as r:
            return float(json.load(r)["rates"][to_cur]), True
    except Exception:
        return APPROX_IN_INR[from_cur] / APPROX_IN_INR[to_cur], False


def fmt(amount, cur):
    sign = "-" if amount < 0 else ""  # -₹450.00, not ₹-450.00
    return f"{sign}{CURRENCIES.get(cur, cur + ' ')}{abs(amount):,.2f}"
