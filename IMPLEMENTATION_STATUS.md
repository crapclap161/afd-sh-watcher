# Implementierungsstatus

Spezifikation: CLAUDE_CODE_PROJEKTSPEZIFIKATION_V1_1.md. Stand: 2026-12-10.

## Entscheidungen
- KI-Anbieter **OpenAI** (Wunsch des Betreibers), Responses API mit strukturierter Ausgabe; Modell explizit per `AI_MODEL`, kein Default (Modellnamen ändern sich, Preise per `AI_*_PRICE_PER_MTOK`).
- Bezahlte Calls nur bei `AI_ALLOW_PAID=true` + bekannten Preisen + Budgets; sonst Queue bleibt.
- Zeitplan: UTC-Cron für Sommer-/Winterzeit + Guard `should-run` (die `timezone`-Syntax von GitHub konnte hier nicht verifiziert werden, docs.github.com war gesperrt).
- Pages-Deploy im selben Workflow (`actions/deploy-pages`). Actions-Versionen (checkout@v4, setup-python@v5, configure-pages@v5, upload-pages-artifact@v3, deploy-pages@v4) nicht live verifiziert (nicht pinning auf SHAs).
- Rohtexte werden nicht gespeichert; Queue-Dokumente werden beim nächsten Lauf aus der Quelle erneut abgerufen (RSS: nur solange im Feed).

## Quellen (Live-Prüfung 2026-12-10)
| Quelle | Status | Grund |
|---|---|---|
| Landtag Pressemitteilungen (HTML-Liste + PDF) | **aktiv, live getestet** | robots.txt erlaubt, PDFs mit Text |
| MDR Sachsen-Anhalt RSS (`index~rss2.xml`) | **aktiv, live getestet** | öffentlicher Feed, robots.txt erlaubt |
| tagesschau.de Innenpolitik RSS | **aktiv, live getestet** | robots.txt erlaubt; ARD-Vorbehalt gilt für KI-Training, Betreiber prüft |
| PADOKA | deaktiviert | robots.txt: `Disallow: /` für alle |
| Volksstimme, MZ | deaktiviert | robots.txt/Vorbehalt untersagt automatisierten Abruf (§ 44b UrhG); kein RSS verifiziert |
| AfD-Fraktion (afdfraktion-lsa.de) | deaktiviert, unverifiziert | Host in Entwicklungsumgebung nicht erreichbar |

## Tests
- `pytest -q`: siehe unten (offline, fiktive Fixtures). `ruff check`: sauber.
- Live-Smoke: `update --no-ai` gegen beide aktiven Quellen: 131 Dokumente abgerufen, 44 Kandidaten, Build und Validierung ok.
- Browser-Smoke (Playwright, Unterpfad /repo/, mobil): hell/dunkel/System, Persistenz nach Reload, XSS-Titel als Text, Detailseite, keine Konsolenfehler.

## Nicht verifiziert / offen
- Kein echter OpenAI-Aufruf (kein Key); Anbindung nur gegen Fake-Client getestet. Modellname/Preise vom Betreiber zu prüfen.
- Kein GitHub-Actions-Lauf, kein Pages-Deployment (Freigabe/Einstellungen durch den Betreiber nötig).
- Backfill: nur Datumsfilter + Resume über bekannte Dokumente; kein historisches Archiv-Crawling.
- Kontrast nicht mit Messwerkzeug geprüft (Paletten nach WCAG-AA-Zielen gewählt).
- Impressum/Datenschutz nicht erstellt (Betreiberpflicht).

## Fokus auf Vorhaben (Folgeauftrag 2026-12-10)
- Prompt auf Vorhaben der AfD in Sachsen-Anhalt ausgerichtet; allgemeine Meldungen werden nicht mehr veröffentlicht (Meldungen dienen als Belege unter Vorhaben).
- Nur Medien-/Parteibelege: Vorhaben erscheint als „Geplant“ mit Hinweis „unbestätigt“; „In Arbeit/Umgesetzt/Gescheitert“ weiter nur mit amtlichem Beleg.
- Fehlendes Ereignisdatum: Berichtsdatum der Quelle. Volltext der Artikel wird (nur im Speicher) für die Analyse nachgeladen.
- Prompt-Änderung reiht bereits analysierte Dokumente automatisch neu ein.
- Nicht gelöst: amtliche Belege (Drucksachen) automatisch zuordnen; PADOKA ist per robots.txt gesperrt.

## Zusammenführung und UI-Überarbeitung (2026-12-10)
- Doppelte Vorhaben: bekannte Vorhaben werden pro Dokument neu an die KI gegeben (vorher nur pro Lauf), zusätzlich ein KI-Konsolidierungslauf (ein Aufruf, nur bei geänderter Vorhabenliste). Zusammenführungen stehen als `merge`-Override im Audit-Log (`data/overrides.json`); Ereignisse und Belege bleiben erhalten.
- Neue Oberfläche: Statuskacheln oben (klickbar als Filter), Karten mit Statusfarbe, Quellen-Zähler und aufklappbaren Quellen, Detailseite mit Fakten und Zeitleiste.
