# Datenblatt-Converter-Repo (EPS-Connector, Datenblatt-Converter, EPS-Homescreen)

## EPS-Map immer aktuell halten (Vorgabe Enton, 15.12.2026)
- Die EPS-Map im Homescreen zeigt alle Programme, Verbindungen und den Ablauf Anfrage → Rechnung.
- Daten: `src/eps_homescreen/web/eps-map.json` (Bereiche `cluster`, Programme `knoten`, Verbindungen `kanten`,
  Ablauf `tour`, Datum `stand`). Der Homescreen lädt die Datei beim Öffnen der Karte von GitHub (Zweig main) –
  eine Änderung braucht nur einen Push, keine neue Homescreen-Version.
- Ziel (Enton): Eine Änderung ist auf der Karte zu sehen, sobald das Feature live ist. Deshalb die Karte **im selben
  Commit/Push wie das Feature** ändern; eine offene Karte prüft alle 5 Minuten auf eine neue Fassung und lädt neu.
- **Bei jeder Änderung an Programmen, Schnittstellen, Datenflüssen oder Abläufen** (neues Tool, neue Anbindung,
  geplant → läuft, Umbenennung, neue Entscheidung zum Prozess) die Datei im selben Zug mitpflegen und `stand` auf
  das heutige Datum setzen. Kanten: `k` = `geplant` | `migration` | `start` (sonst läuft); Ablauf-Schritte: `st` =
  `läuft` | `teils` | `geplant`.
- Test: `tests/test_homescreen.py::test_eps_map_daten_gueltig_und_verknuepft` prüft Verweise und App-IDs.
- Prozessbeschreibung dazu: Claude-Projekt „Produktkonfigurator“, Dokument `claude/prozess-anfrage-bis-rechnung.md`.

## Arbeitsweise
- Push auf GitHub nur nach ausdrücklichem OK von Enton.
- Keine Tokens/Passwörter ins Repo oder in EXE-Dateien (Weclapp-Token nur in der Windows-Anmeldeinformationsverwaltung).
- Tests: `python -m pytest -q tests`.
