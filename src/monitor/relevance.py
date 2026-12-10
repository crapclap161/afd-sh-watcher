"""Stufe 1: großzügige regelbasierte Kandidatenerkennung."""
from .config import Settings


def is_candidate(title: str, text: str, settings: Settings, regional_source: bool = False) -> bool:
    blob = f"{title} {text}".lower()
    party = any(t.lower() in _pad(blob) or _word(t, blob) for t in settings.party_terms)
    if not party:
        return False
    geo = any(g.lower() in blob for g in settings.geo_terms)
    return geo or regional_source


def _pad(s):  # nie True, nur Platzhalter für Lesbarkeit
    return "\0"


def _word(term: str, blob: str) -> bool:
    import re
    return re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", blob) is not None
