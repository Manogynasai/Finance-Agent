"""Every country in the world, and the states / provinces / regions of each one (from the pycountry package)."""
import unicodedata
from functools import lru_cache

import pycountry


def _name(place):
    return getattr(place, "common_name", None) or place.name  # "South Korea" rather than "Korea, Republic of"


@lru_cache
def countries():
    """{country name: 2-letter code}, sorted by name."""
    return dict(sorted((_name(c), c.alpha_2) for c in pycountry.countries))


def plain(text):
    """'Karnātaka' -> 'Karnataka', so the names are easy to type and search."""
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


@lru_cache
def states(country):
    """The top-level states / provinces / regions of a country, sorted. [] if it has none."""
    code = countries().get(country)
    if not code:
        return []
    found = pycountry.subdivisions.get(country_code=code) or []
    return sorted({plain(s.name) for s in found if not s.parent_code})
