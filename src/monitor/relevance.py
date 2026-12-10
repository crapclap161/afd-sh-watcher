"""Stufe 1: großzügige regelbasierte Kandidatenerkennung."""
import re

from .config import Settings


def _word(term: str, blob: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", blob) is not None


def is_candidate(title: str, text: str, settings: Settings, regional_source: bool = False) -> bool:
    blob = f"{title} {text}".lower()
    if not any(_word(t, blob) for t in settings.party_terms):
        return False
    return regional_source or any(g.lower() in blob for g in settings.geo_terms)
