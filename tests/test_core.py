from datetime import datetime, timezone

import httpx
import pytest

from monitor.evidence import EvidenceError, validate_claims
from monitor.export import csv_safe
from monitor.fetch import Blocked, Fetcher, FetchError, check_url
from monitor.health import next_planned
from monitor.models import AIClaim, AIEvidence, SourceDocument
from monitor.relevance import is_candidate
from monitor.sources.landtag_pm import parse_list
from monitor.sources.rss import parse_feed
from monitor.status import evaluate

PUB = lambda ip: (lambda host, port: [(0, 0, 0, "", (ip, port))])  # noqa: E731


# ---- Relevanz ----
def test_relevance(settings):
    assert not is_candidate("AfD-Bundesparteitag", "Beschluss in Berlin", settings)  # Bund ohne Land
    assert not is_candidate("Landtag Sachsen-Anhalt berät Haushalt", "CDU und SPD", settings)  # keine AfD
    assert is_candidate("AfD-Antrag im Landtag Sachsen-Anhalt", "", settings)
    assert is_candidate("AfD fordert", "x", settings, regional_source=True)
    assert not is_candidate("Kaffee", "Das Wort Afdruck", settings, regional_source=True)  # Wortgrenze


# ---- Status ----
OFF, PAR, MED = {"official"}, {"party"}, {"media"}
D = "2026-01-10"


def ev(stage, status, kinds, instrument="motion", date=D, cur=None, curst=None, today="2026-06-01"):
    return evaluate(stage, status, instrument, date, kinds, cur, curst, today)


def test_status_matrix():
    assert ev("submitted", "in_progress", OFF).status == "in_progress"          # Landtagsantrag mit amtlichem Beleg
    assert ev("announced", "planned", PAR).status == "planned"                  # Parteiforderung
    assert ev("announced", "planned", MED).status == "planned"                  # Medien: nur als unbestätigte Ankündigung
    assert ev("adopted", "in_progress", OFF).status == "in_progress"           # Beschluss != done
    assert not ev("adopted", "done", OFF).accepted                             # Mismatch -> Review
    d = ev("submitted", "in_progress", PAR)                                    # Medien/Partei: höchstens "In Arbeit", gekennzeichnet
    assert (d.status, d.stage) == ("in_progress", "submitted") and d.reason == "media_only_in_progress"
    d = ev("implemented", "done", MED)                                         # Medien setzen nie "Umgesetzt"
    assert (d.status, d.stage) == ("in_progress", "implementing") and d.reason == "media_done_capped_in_progress"
    assert not ev("rejected", "rejected", MED).accepted                        # Gescheitert braucht amtlichen Beleg
    assert not ev("submitted", "in_progress", MED, cur="done", curst="implemented").accepted
    d = ev("effective", "done", OFF, instrument="law")
    assert d.status == "done"
    d = ev("effective", "done", OFF, instrument="law", date="2026-12-01")      # Zukunft
    assert (d.status, d.stage) == ("in_progress", "promulgated")
    assert not ev("effective", "done", OFF, instrument="motion").accepted      # Antrag: nur implemented
    assert ev("implemented", "done", OFF, instrument="motion").status == "done"
    assert ev("rejected", "rejected", OFF).status == "rejected"
    assert not ev("rejected", "rejected", MED).accepted
    assert not ev("submitted", "in_progress", OFF, date=None).accepted         # Datum fehlt
    assert not ev("submitted", "in_progress", OFF, cur="rejected", curst="rejected").accepted
    assert not ev("submitted", "in_progress", OFF, cur="done", curst="effective").accepted
    r = ev("repealed", "done", OFF, instrument="law", cur="done", curst="effective")
    assert (r.status, r.stage) == ("done", "repealed")


# ---- Evidenz ----
def _doc():
    return SourceDocument(id="doc_1", source_id="s", url="https://quelle.test/a", title="t", source_kind="official",
                          first_seen_at="2026-01-01T00:00:00Z", last_fetched_at="2026-01-01T00:00:00Z", content_hash="h")


def test_evidence_fail_closed():
    docs = {"doc_1": (_doc(), "Die  Fraktion   bringt einen Antrag ein.")}
    ok = AIClaim(text="x", evidence=[AIEvidence(document_id="doc_1", locator=None, exact_support_span="Fraktion bringt einen Antrag")])
    assert validate_claims([ok], docs, "p", lambda k: "direct")[0].evidence[0].document_revision == "h"
    for bad in (AIEvidence(document_id="doc_X", locator=None, exact_support_span="Fraktion bringt einen Antrag"),
                AIEvidence(document_id="doc_1", locator=None, exact_support_span="erfundene Belegstelle hier")):
        with pytest.raises(EvidenceError):
            validate_claims([AIClaim(text="x", evidence=[bad])], docs, "p", lambda k: "direct")
    with pytest.raises(EvidenceError):
        validate_claims([AIClaim(text="x", evidence=[])], docs, "p", lambda k: "direct")


# ---- Fetch ----
def test_ssrf():
    for url in ("http://localhost/x", "https://user:pw@quelle.test/", "ftp://quelle.test/", "https://x.example.invalid/"):
        with pytest.raises(Blocked):
            check_url(url, ["quelle.test", "localhost", "x.example.invalid"], PUB("93.184.216.34"))
    with pytest.raises(Blocked):
        check_url("https://quelle.test/", ["quelle.test"], PUB("10.0.0.5"))
    with pytest.raises(Blocked):
        check_url("https://quelle.test/", ["quelle.test"], PUB("127.0.0.1"))
    with pytest.raises(Blocked):
        check_url("https://fremd.test/", ["quelle.test"], PUB("93.184.216.34"))


def mk(handler):
    return Fetcher("test-agent", 0, 1000, transport=httpx.MockTransport(handler), resolver=PUB("93.184.216.34"), sleep=lambda s: None)


def test_fetch_robots_redirect_status():
    def h(req):
        p = req.url.path
        if p == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /privat")
        if p == "/ok":
            return httpx.Response(200, text="hi")
        if p == "/privat":
            return httpx.Response(200, text="no")
        if p == "/redir":
            return httpx.Response(302, headers={"location": "https://intern.test/x"})
        if p == "/big":
            return httpx.Response(200, content=b"x" * 5000)
        return httpx.Response(int(p[1:]))
    f = mk(h)
    A = ["quelle.test"]
    assert f.get("https://quelle.test/ok", A).text == "hi"
    with pytest.raises(Blocked):
        f.get("https://quelle.test/privat", A)           # robots
    with pytest.raises(Blocked):
        f.get("https://quelle.test/redir", A)            # Redirect auf nicht erlaubten Host
    with pytest.raises(FetchError):
        f.get("https://quelle.test/big", A)              # Größenlimit
    for code in (403, 429, 404):
        with pytest.raises(FetchError, match=str(code)):
            f.get(f"https://quelle.test/{code}", A)


def test_fetch_timeout_and_retry():
    n = {"c": 0}

    def h(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        n["c"] += 1
        if n["c"] < 3:
            raise httpx.ConnectTimeout("t")
        return httpx.Response(200, text="spät")
    assert mk(h).get("https://quelle.test/a", ["quelle.test"]).text == "spät"


# ---- Parser ----
RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>AfD-Antrag &amp; mehr</title><link>https://quelle.test/a?utm_source=x</link><description>&lt;b&gt;Text&lt;/b&gt;</description><pubDate>Mon, 05 Jan 2026 10:00:00 +0100</pubDate></item>
<item><title>Ohne Datum</title><link>https://quelle.test/b</link></item></channel></rss>"""


def test_rss_parse():
    items = parse_feed(RSS)
    assert items[0].published_date == "2026-01-05" and items[0].text == "Text"
    assert items[1].published_date is None  # kein "heute" einsetzen


def test_landtag_list():
    html = '<main><a href="/fileadmin/Downloads/Pressemitteilungen_2026/a.pdf">03.12.2026 - Konstituierung X (PDF; 200 KB)</a><a href="/x">nein</a></main>'
    it = parse_list(html, "https://www.landtag.sachsen-anhalt.de/service/pressemitteilungen")
    assert len(it) == 1 and it[0].published_date == "2026-12-03" and it[0].title == "Konstituierung X"
    assert it[0].url.startswith("https://www.landtag.sachsen-anhalt.de/fileadmin")


# ---- Sonstiges ----
def test_csv_injection():
    assert csv_safe("=1+1") == "'=1+1" and csv_safe("@x") == "'@x" and csv_safe("-5") == "'-5" and csv_safe("ok") == "ok"


def test_next_planned_dst(settings):
    f = lambda y, mo, d, h, mi: next_planned(settings, datetime(y, mo, d, h, mi, tzinfo=timezone.utc))  # noqa: E731
    assert f(2026, 7, 1, 7, 30) == "2026-07-01T13:00:00Z"   # 09:30 CEST -> 15:00 CEST
    assert f(2026, 1, 15, 7, 30) == "2026-01-15T08:00:00Z"  # 08:30 CET -> 09:00 CET
    assert f(2026, 1, 15, 20, 30) == "2026-01-16T08:00:00Z"  # nach 21:00 -> 09:00 Folgetag
    assert f(2026, 3, 28, 20, 30) == "2026-03-29T07:00:00Z"  # Wechsel auf Sommerzeit
    assert f(2026, 10, 24, 20, 0) == "2026-10-25T08:00:00Z"  # Wechsel auf Winterzeit


def test_should_run_guard(root, monkeypatch):
    from pathlib import Path

    from monitor import cli
    monkeypatch.setattr(cli, "load_settings", lambda r: __import__("monitor.config", fromlist=["x"]).load_settings(Path(__file__).resolve().parents[1]))
    import contextlib
    import io

    def run(h, m=5, month=7):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.cmd_should_run(root, datetime(2026, month, 1, h, m, tzinfo=timezone.utc))
        return buf.getvalue().strip()
    assert run(7) == "true" and run(12) == "false" and run(13) == "true"  # Sommerzeit: 09/15 Uhr
    assert run(7, month=1) == "false" and run(8, month=1) == "true"  # Winterzeit: nur 08Z (=09 Uhr)
