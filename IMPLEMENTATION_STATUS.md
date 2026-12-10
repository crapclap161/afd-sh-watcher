# Implementierungsstatus (Zwischenstand, Sitzung abgebrochen)

Spezifikation: CLAUDE_CODE_PROJEKTSPEZIFIKATION_V1_1.md (Projektdateien).

## Entscheidungen
- KI-Anbieter: **OpenAI** (nicht Gemini/Anthropic), Secret `OPENAI_API_KEY`, Variablen `AI_PROVIDER=openai`, `AI_MODEL` (explizit, vorher in OpenAI-Doku verifizieren).
- KI nur in GitHub Actions, nie im Browser. Default `AI_PROVIDER=none`.
- Alle Quellen in config/sources.yaml zunächst `enabled: false` (Live-Zugriff in der ersten Sitzung blockiert).
- Deployment: GitHub Pages via Actions (deploy-pages), BASE_URL aus Pages-URL.

## Fertig (ungetestet)
pyproject, .gitignore, .env.example, config/*, prompts/analyze_de.md,
src/monitor: models, util, config, fetch (SSRF/robots), sources/rss+base, relevance, evidence.

## Offen
status.py, matching.py, storage.py, ai/(base, fake, openai, budget), pipeline.py, rss.py, export.py, health.py, cli.py,
Schemas, Website (Theme hell/dunkel/system), Tests, ci.yml, update.yml, README mit Betreiberanleitung, Live-Verifikation der Quellen.
