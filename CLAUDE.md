# CLAUDE.md – dauerhafte Invarianten
- Spezifikation: CLAUDE_CODE_PROJEKTSPEZIFIKATION_V1_1.md (Projektdateien). Sprache: Deutsch (UI, Doku).
- Veröffentlicht wird nur, was die deterministische Belegprüfung besteht (src/monitor/evidence.py). Fail closed. Keine erfundenen Quellen, URLs, Daten.
- Statusregeln stehen in src/monitor/status.py (Python-Code), nicht im Prompt. Medien allein setzen höchstens in_progress (in der Oberfläche als unbestätigt gekennzeichnet); done/rejected nur mit amtlichem Beleg.
- KI: nur OpenAI (oder Fake in Tests), nur in Actions/CLI, nie im Browser, nie URLs ins Modell. Default AI_PROVIDER=none; bezahlte Calls nur mit AI_ALLOW_PAID=true, bekannten Preisen und Budgets.
- Quellen nur aktivieren nach Live-Prüfung (robots.txt, Nutzungsbedingungen). robots.txt wird immer beachtet.
- Daten (data/) sind öffentlich: keine Rohtexte, keine Secrets, keine Personendossiers.
- Tests offline: `pytest -q`; Lint: `ruff check src tests`. Fixtures sind ausdrücklich fiktiv.
- Site nutzt nur relative Pfade (GitHub-Pages-Unterpfad) und rendert Daten ausschließlich mit textContent.
