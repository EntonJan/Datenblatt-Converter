# MCP-Server „EPS-Weclapp“ (EXE `EPS-Weclapp-Server.exe`, nur lesen)

Gibt Claude (Claude-Desktop-App auf deinem Rechner) Werkzeuge für dein Weclapp. **Er schreibt nichts**: alle Zugriffe
sind GET-Abfragen. Das Schreiben der `eps_…`-Werte bleibt in der Produktsuche (Einstellungen → Weclapp → Werte schreiben).

## Werkzeuge

| Werkzeug | Zweck |
|---|---|
| `weclapp_verbindung_testen` | Token und Adresse prüfen |
| `weclapp_zaehlen` | Anzahl Datensätze (z. B. Artikel, Parteien) – zum Gegenprüfen von Importen |
| `weclapp_abfragen` | Allgemeine Leseabfrage auf freigegebene Ressourcen (Artikel, Parteien, Angebote, Aufträge, Rechnungen, Lieferungen, Lager …), max. 50 pro Seite |
| `weclapp_artikel_suchen` / `weclapp_artikel_lesen` | Artikel mit `eps_`-Zusatzfeldern (lesbar) und Bezugsquellen |
| `weclapp_zusatzfelder` | Die `eps_`-Zusatzfelder, die es in Weclapp gibt |
| `weclapp_partei_suchen` | Kunden/Lieferanten nach Firma oder E-Mail (ohne Ansprechpartner) |
| `weclapp_geraete_suchen` | Gerätesuche wie in der Produktsuche („Stromquelle 0-30V 1kA 30kW“ oder Bestellnummer) |
| `weclapp_eps_werte_planen` | Vorschau aus `Weclapp-eps-Werte.csv`: was „Werte schreiben“ ändern würde. Verändert nichts. |

## Einrichten (Windows) – mit der fertigen EXE (empfohlen, ohne Python)

1. `EPS-Weclapp-Server.exe` vom GitHub-Release `weclapp-mcp-v…` in den Ordner
   `…\Arbeiten-ausserhalb-der-Berichtshefte\EPS-Produktsuche` legen (neben den EPS-Connector).
2. Im EPS-Connector ist Adresse und Token schon eingetragen. Die EXE liest den Token aus der
   Windows-Anmeldeinformationsverwaltung – sie muss **unter demselben Windows-Benutzer** laufen.
3. Claude-Desktop-App → Einstellungen → Entwickler → Konfiguration bearbeiten. In `claude_desktop_config.json` ergänzen
   (gibt es schon einen Block `"mcpServers"`, nur den Eintrag `"eps-weclapp"` hineinsetzen):

```json
{
  "mcpServers": {
    "eps-weclapp": {
      "command": "C:\\Users\\Enkelmann\\Desktop\\Berichtsheft\\Arbeiten-ausserhalb-der-Berichtshefte\\EPS-Produktsuche\\EPS-Weclapp-Server.exe",
      "args": ["--adresse", "https://nokbtjnwznizheh.weclapp.com"]
    }
  }
}
```

   * `--adresse` muss **genau so** geschrieben sein wie im EPS-Connector (Einstellungen → Weclapp-Adresse), sonst findet
     die EXE den Token nicht. Den Token **niemals** in diese Datei schreiben.
4. Claude-Desktop-App ganz beenden (auch im Infobereich) und neu starten. Unter den Werkzeugen erscheint „eps-weclapp“.
5. Test im Chat: „Zähle die Artikel in Weclapp“ oder „Suche Kunde 10002“.

Selbsttest ohne Weclapp: `EPS-Weclapp-Server.exe --selbsttest` (prüft gegen ein nachgebautes Weclapp).

## Einrichten mit Python (Entwicklung)

`pip install -r requirements-mcp.txt keyring`, dann wie oben, aber `"command"`: Pfad zu `python.exe`,
`"args": ["-m", "eps_produktsuche.mcp_server", "--adresse", "https://nokbtjnwznizheh.weclapp.com"]` und
`"env": {"PYTHONPATH": "<…>\\Datenblatt-Converter\\src"}`.

Zum Ausprobieren ohne echtes System: `"--adresse", "demo"` (nachgebautes Weclapp, nur im Speicher).

## Sicherheit

* Nur GET. Freigegebene Ressourcen stehen in `mcp_server.RESSOURCEN`; alles andere wird abgelehnt.
* Seitengröße ≤ 50, damit nicht ganze Kundenstämme in einen Chat laufen. Antworten von `weclapp_abfragen` auf
  Parteien/Kontakte enthalten personenbezogene Daten: nur gezielt abfragen.
* Der Token liegt nur in der Windows-Anmeldeinformationsverwaltung, nicht in der Konfiguration, nicht im Repo und nicht in
  Fehlermeldungen.
* Schreibwerkzeuge (Einzelwert, Plan ausführen) kommen erst nach erfolgreichem Einzeltest in der Produktsuche, dann über
  dieselben geprüften Funktionen (`weclapp_schreiben`): erst Plan, dann Ausführung mit Bestätigung.

## Tests

`python -m pytest tests/test_mcp_server.py` (gegen die Attrappe; läuft mit mcp 1.x und 2.x, ohne mcp wird der
Registrierungstest übersprungen).
