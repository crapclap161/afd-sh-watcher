# AfD Monitor Sachsen-Anhalt

Neutrale, statische Website mit RSS-Feeds über Nachrichten und politische Vorhaben mit direktem AfD-Bezug in Sachsen-Anhalt. Jede Meldung und jede Statusänderung verweist auf einen Originalbeleg. Die Seite läuft ohne eigenen Server auf GitHub Pages; ein GitHub-Actions-Workflow ruft Quellen ab, lässt die Texte per KI (OpenAI) strukturieren, prüft die Belege deterministisch und veröffentlicht nur Geprüftes.

Details zu Umfang, Entscheidungen und Teststand: [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).

## Einrichtung in GitHub (einmalig, ca. 10 Minuten)

Alle Pfade beziehen sich auf das Repository `crapclap161/afd-sh-watcher`.

1. **Code auf den Standard-Branch bringen.** Den Pull Request mit diesem Stand mergen. Der Update-Workflow läuft nur auf dem Standard-Branch (meist `main`).
2. **GitHub Pages aktivieren:** *Settings → Pages → Build and deployment → Source: **GitHub Actions***.
3. **Workflow-Rechte:** *Settings → Actions → General → Workflow permissions → **Read and write permissions*** → Save. (Der Workflow committet die Daten nach `data/`.)
4. **OpenAI-Key anlegen** (https://platform.openai.com/api-keys) und im Anbieter-Konto ein **Ausgabenlimit** setzen. Ein ChatGPT-Abo ist nicht dasselbe wie API-Guthaben: die API braucht eigenes Guthaben.
5. **Secret speichern:** *Settings → Secrets and variables → Actions → Tab „Secrets“ → New repository secret*: Name `OPENAI_API_KEY`, Wert = der Key. Den Key niemals in den Chat oder ins Repository schreiben.
6. **Variablen speichern:** *Settings → Secrets and variables → Actions → Tab „Variables“ → New repository variable*:

   | Variable | Wert |
   |---|---|
   | `AI_PROVIDER` | `openai` |
   | `AI_MODEL` | ein aktuelles, günstiges Modell mit Unterstützung für strukturierte Ausgaben, Name exakt aus der [OpenAI-Modellliste](https://platform.openai.com/docs/models) |
   | `AI_ALLOW_PAID` | `true` (Freigabe für kostenpflichtige Aufrufe; ohne diese Variable wird nichts an OpenAI gesendet) |
   | `AI_INPUT_PRICE_PER_MTOK` | Preis pro 1 Mio. Eingabe-Tokens in USD laut [OpenAI-Preisseite](https://platform.openai.com/docs/pricing) (ohne Preis: keine Aufrufe) |
   | `AI_OUTPUT_PRICE_PER_MTOK` | Preis pro 1 Mio. Ausgabe-Tokens in USD |
   | `AI_DAILY_BUDGET_USD` | z. B. `0.25` |
   | `AI_MONTHLY_BUDGET_USD` | z. B. `5` |
   | optional | `AI_MAX_REQUESTS_PER_DAY` (30), `AI_MAX_REQUESTS_PER_RUN` (12), `AI_MAX_INPUT_TOKENS_PER_DAY` (120000), `AI_MAX_OUTPUT_TOKENS_PER_DAY` (30000) |

   Hinweis: Mit der KI werden Quellentexte (Pressemitteilungen, Anreißer) an OpenAI übermittelt. Bitte die Datenbedingungen von OpenAI prüfen.
7. **Ersten Lauf starten:** *Actions → Update → Run workflow* (Modus `update`). Danach prüfen: Job-Zusammenfassung, Pages-URL (steht im Deploy-Job), `feed.xml`, Seite „Quellen“.
8. Die Seite liegt dann unter `https://crapclap161.github.io/afd-sh-watcher/`. Optional die Variable `BASE_URL` setzen (nur nötig bei eigener Domain).

Ohne Schritte 4 bis 6 läuft alles trotzdem: Quellen werden abgerufen, aber es wird nichts veröffentlicht (kein Beleg ohne geprüfte Extraktion), die Seite zeigt ehrlich den leeren Zustand.

## Zeitplan und Betrieb
- Geplant: täglich 09:00, 15:00 und 21:00 Uhr (Europe/Berlin). Technisch UTC-Cron für Sommer- und Winterzeit plus Guard; GitHub führt Schedules „best effort“ aus, Verspätungen sind möglich, der nächste Lauf holt Versäumtes nach.
- GitHub deaktiviert Schedules in öffentlichen Repositories nach 60 Tagen ohne Repository-Aktivität (Regel bitte aktuell prüfen). Daten-Commits zählen als Aktivität; die Seite „Quellen“ zeigt eine Warnung, wenn der letzte erfolgreiche Lauf länger als 16 Stunden zurückliegt.
- Manuell: *Actions → Update → Run workflow*, Modus `update`, `backfill` (mit Von/Bis-Datum) oder `rebuild` (nur Website neu bauen).
- KI abschalten: Variable `AI_PROVIDER` auf `none` setzen. Key rotieren: neues Secret setzen, alten Key beim Anbieter löschen.
- Wiederherstellung: alle Daten liegen als JSON in `data/` und sind per Git-Historie wiederherstellbar.

## Quellen
Aktiv und live geprüft (10.12.2026): Landtag-Pressemitteilungen (HTML-Liste/PDF), MDR Sachsen-Anhalt RSS und tagesschau.de Innenpolitik RSS. Bewusst deaktiviert: PADOKA (robots.txt verbietet Abruf), Volksstimme und Mitteldeutsche Zeitung (Abruf/Data-Mining ausdrücklich untersagt), AfD-Fraktion (nicht verifiziert). Details und Gründe: `config/sources.yaml`. Eine Quelle darf erst aktiviert werden, wenn Endpunkt, robots.txt und Nutzungsbedingungen geprüft sind (`python -m monitor.cli verify-sources`). Als Betreiber sind Sie selbst für die Einhaltung von Urheber- und Nutzungsrechten verantwortlich. Gespeichert werden nur Metadaten, eigene Kurzfassungen und Links.

## Lokal arbeiten
```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock && pip install -e . --no-deps
pytest -q && ruff check src tests
python -m monitor.cli verify-sources          # Live-Prüfung der Quellen
python -m monitor.cli update --dry-run        # Abruf ohne Speichern und ohne KI
python -m monitor.cli update --no-ai
python -m monitor.cli validate
python -m monitor.cli build --base-url http://localhost:8000/
python -m http.server 8000 --directory dist
```

## Kosten (Beispielrechnung)
900 Dokumente/Monat × (4000 Eingabe- + 500 Ausgabe-Tokens) = 3,6 Mio. Eingabe- und 0,45 Mio. Ausgabe-Tokens. Multiplizieren Sie diese Werte mit den aktuellen Preisen pro Million Ihres Modells. Die Budgetgrenzen oben stoppen Aufrufe vorher; lokale Limits sind keine Abrechnungsgarantie, daher zusätzlich das Limit im OpenAI-Konto setzen. GitHub Pages/Actions sind für öffentliche Repositories im Rahmen der aktuellen GitHub-Limits nutzbar, ohne Garantie.

## Rechtliches
Impressum und Datenschutzerklärung sind **nicht** enthalten und müssen vom Betreiber vor Veröffentlichung geprüft und ergänzt werden (kein Rechtsrat). Es gibt kein Tracking, keine Cookies; gespeichert wird nur die Theme-Wahl im Browser (`afd-monitor-theme`). MIT-Lizenz für den Code, keine Lizenz für Fremdinhalte.
