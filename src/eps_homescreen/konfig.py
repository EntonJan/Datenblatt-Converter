"""Einstellungen, App-Liste und Autostart des EPS-Homescreens (ohne Qt, damit testbar).

Programme werden nur aus der festen Liste APPS gestartet (Sicherheit: die Oberfläche schickt nur eine ID, nie einen
Pfad). Dateien und Ordner werden nur unter den erlaubten Wurzeln (Desktop) geöffnet.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

HEIM = Path(os.environ.get("USERPROFILE") or Path.home())
DESKTOP = HEIM / "Desktop"
ARBEIT = DESKTOP / "Berichtsheft" / "Arbeiten-ausserhalb-der-Berichtshefte"
DATEN = Path(os.environ.get("APPDATA") or (HEIM / ".config")) / "EPS-Homescreen"
NAME = "EPS-Homescreen"


def fav(domain: str) -> str:
    return f"https://www.google.com/s2/favicons?sz=64&domain={domain}"


# art: start | seite | ordner | datei | web | pc
APPS: list[dict] = [
    {"id": "start", "gruppe": "Homescreen", "titel": "Start", "art": "start", "ico": "eps", "dock": False},   # = Klick aufs EPS-Logo
    {"id": "map", "gruppe": "Homescreen", "titel": "EPS-Map", "art": "seite", "seite": "karte.html", "mono": "🕸️",
     "farbe": "#A9C8B8"},
    {"id": "suche", "gruppe": "Homescreen", "titel": "Gerätesuche", "art": "seite", "seite": "connector.html", "mono": "🔎",
     "farbe": "#B9CFEA"},
    {"id": "berichtsheft", "gruppe": "Homescreen", "titel": "Berichtsheft", "art": "ordner",
     "ziel": str(DESKTOP / "Berichtsheft"), "mono": "📒", "farbe": "#9DB7DA"},
    {"id": "desktop", "gruppe": "Homescreen", "titel": "Desktop", "art": "ordner", "ziel": str(DESKTOP),
     "mono": "🗂️", "farbe": "#A9D3C4"},
    {"id": "import", "gruppe": "Homescreen", "titel": "Import-Übersicht", "art": "datei", "ico": "eps",
     "ziel": str(ARBEIT / "EPS-Produktsuche" / "Weclapp-Vorbereitung" / "EPS_Weclapp-Import_Uebersicht.html")},
    {"id": "konfigurator", "gruppe": "Homescreen", "titel": "Konfigurator", "art": "datei", "ico": "eps",
     "ziel": str(ARBEIT / "Produktkonfigurator" / "dist" / "EPS-Produktkonfigurator_offline.html")},
    {"id": "assistent", "gruppe": "Homescreen", "titel": "Berichtsheft-Assistent", "art": "datei", "mono": "✍️",
     "farbe": "#E7C9A9", "ziel": str(DESKTOP / "Berichtsheft" / "Berichtsheft-Assistent.html")},
    {"id": "claude-sitzungen", "gruppe": "Claude", "titel": "Sitzungen", "art": "web", "ico": fav("claude.ai"),
     "ziel": "https://claude.ai/code"},
    {"id": "claude-chats", "gruppe": "Claude", "titel": "Chats", "art": "web", "ico": fav("claude.ai"),
     "ziel": "https://claude.ai/recents"},
    {"id": "claude-projekt", "gruppe": "Claude", "titel": "Projekt", "art": "web", "ico": fav("claude.ai"),
     "ziel": "https://claude.ai/project/01a0a3c9-6888-7605-9c05-b314689cbcf8"},
    {"id": "webmail", "gruppe": "Web", "titel": "Webmail", "art": "web", "mono": "✉️", "farbe": "#C9D8EE",
     "ziel": "https://webmail.your-server.de"},
    {"id": "teams-web", "gruppe": "Web", "titel": "Teams", "art": "web", "ico": fav("teams.microsoft.com"),
     "ziel": "https://teams.microsoft.com"},
    {"id": "weclapp", "gruppe": "Web", "titel": "Weclapp", "art": "web", "ico": fav("weclapp.com"),
     "ziel": "https://nokbtjnwznizheh.weclapp.com"},
    {"id": "homepage", "gruppe": "Web", "titel": "Homepage", "art": "web", "ico": "eps", "ziel": "https://www.eps-germany.de"},
    {"id": "github", "gruppe": "Web", "titel": "GitHub", "art": "web", "ico": fav("github.com"),
     "ziel": "https://github.com/EntonJan"},
    {"id": "outlook", "gruppe": "Programme", "titel": "Outlook klassisch", "art": "pc", "ico": fav("outlook.office.com"),
     "ziel": "outlook.exe"},
    {"id": "teams", "gruppe": "Programme", "titel": "Teams App", "art": "pc", "ico": fav("teams.microsoft.com"), "ziel": "msteams:"},
    {"id": "selectline", "gruppe": "Programme", "titel": "SelectLine", "art": "pc", "ico": fav("selectline.de"),
     "ziel": r"C:\Program Files (x86)\SelectLineSQL\WawiSQL.exe"},
    {"id": "produktsuche", "gruppe": "Programme", "titel": "EPS-Connector", "art": "pc", "ico": "eps",
     "ziel": str(ARBEIT / "EPS-Produktsuche" / "EPS-Produktsuche-v1.6.2.exe"), "muster": "EPS-Produktsuche-v*.exe"},
    {"id": "produktsuche-test", "gruppe": "Programme", "titel": "Connector TEST", "art": "pc", "ico": "eps",
     "ziel": str(ARBEIT / "EPS-Produktsuche" / "EPS-Produktsuche-TEST.exe")},
    {"id": "converter", "gruppe": "Programme", "titel": "Datenblatt-Converter", "art": "pc", "ico": "eps",
     "ziel": str(ARBEIT / "Datenblatt-Converter" / "Datenblatt-Converter-v0.12.1.exe"),
     "muster": "Datenblatt-Converter-v*.exe"},
    {"id": "chrome", "gruppe": "Programme", "titel": "Chrome", "art": "pc", "ico": fav("google.com/chrome"), "ziel": "chrome.exe"},
    {"id": "docker", "gruppe": "Programme", "titel": "Docker", "art": "pc", "ico": fav("docker.com"),
     "ziel": r"C:\Program Files\Docker\Docker\Docker Desktop.exe"},
]

ORDNER: list[dict] = [
    {"titel": "Weclapp-Vorbereitung", "info": "Importe, Vorlagen", "sym": "🧩", "farbe": "#DCE7F5",
     "ziel": str(ARBEIT / "EPS-Produktsuche" / "Weclapp-Vorbereitung")},
    {"titel": "Stammdaten · Ergebnis", "info": "Listen, Klärungen", "sym": "📊", "farbe": "#DDEFE6",
     "ziel": str(ARBEIT / "Stammdaten-Export" / "Ergebnis")},
    {"titel": "Webseiten-Relaunch", "info": "URL-Liste", "sym": "🌐", "farbe": "#E8E2F4", "ziel": str(ARBEIT / "Webseiten-Relaunch")},
    {"titel": "Produktkonfigurator", "info": "Plugin, Docker", "sym": "⚙️", "farbe": "#F4E7DA", "ziel": str(ARBEIT / "Produktkonfigurator")},
    {"titel": "SelectLine-Dokumente", "info": "Angebote, AB, Rechnungen", "sym": "📁", "farbe": "#F3E3E3",
     "ziel": str(DESKTOP / "Selectline Dokumente")},
    {"titel": "Berichtsheft 2026", "info": "Monatsordner", "sym": "📒", "farbe": "#E3EDF4", "ziel": str(DESKTOP / "Berichtsheft" / "2026")},
]

CLAUDE_URL = "https://claude.ai"
# Im App-Fenster anzeigen statt mit Windows öffnen
IM_REITER = {".pdf", ".html", ".htm", ".txt", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".csv", ".json", ".md"}
VERSTECKT = {"desktop.ini", "thumbs.db", ".env", "node_modules", ".git", "__pycache__"}


@dataclass
class Einstellungen:
    autostart: bool = False
    vollbild: bool = True
    claude_leiste: bool = True
    claude_breite: int = 440
    auto_update: bool = True
    zuletzt: list = field(default_factory=list)          # zuletzt gestartete Programme (IDs, neueste zuerst)

    @classmethod
    def laden(cls, ordner: Path = DATEN) -> "Einstellungen":
        try:
            d = json.loads((Path(ordner) / "einstellungen.json").read_text(encoding="utf-8"))
            return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
        except (OSError, ValueError, TypeError):
            return cls()

    def speichern(self, ordner: Path = DATEN) -> None:
        try:
            Path(ordner).mkdir(parents=True, exist_ok=True)
            tmp = Path(ordner) / "einstellungen.tmp"
            tmp.write_text(json.dumps(asdict(self), indent=1), encoding="utf-8")
            os.replace(tmp, Path(ordner) / "einstellungen.json")
        except OSError:
            pass


def merken(zuletzt: list, app_id: str, laenge: int = 10) -> list:
    return ([app_id] + [z for z in zuletzt if z != app_id])[:laenge]


def dock_apps(zuletzt: list, sichtbar: int = 3) -> list[dict]:
    """App-Liste für die Leiste: Programme nach „zuletzt genutzt“ sortiert, nur die ersten `sichtbar` direkt,
    der Rest mit „mehr“: True (kommt ins Aufklappmenü)."""
    progs = [a for a in APPS if a["gruppe"] == "Programme"]
    rang = {z: i for i, z in enumerate(zuletzt)}
    reihe = {a["id"]: i for i, a in enumerate(progs)}
    progs.sort(key=lambda a: (rang.get(a["id"], 99), reihe[a["id"]]))
    mehr = {a["id"] for a in progs[sichtbar:]}
    andere = [a for a in APPS if a["gruppe"] != "Programme"]
    return andere + [{**a, "mehr": a["id"] in mehr} for a in progs]


def neueste_exe(ordner: Path, muster: str) -> Path | None:
    """Höchste Version nach Muster, z. B. EPS-Produktsuche-v*.exe (v1.10 > v1.9)."""
    def ver(p: Path):
        import re
        m = re.search(r"v(\d+(?:\.\d+)*)", p.stem)
        return tuple(int(x) for x in m.group(1).split(".")) if m else ()
    try:
        treffer = [p for p in ordner.glob(muster) if p.is_file()]
    except OSError:
        return None
    return max(treffer, key=ver) if treffer else None


def app(app_id: str) -> dict | None:
    a = next((a for a in APPS if a["id"] == app_id), None)
    if a and a.get("muster"):
        p = neueste_exe(Path(a["ziel"]).parent, a["muster"])
        if p:
            a = {**a, "ziel": str(p)}
    return a


def erlaubt(pfad: str | Path, wurzeln: list[Path] | None = None) -> Path | None:
    """Pfad nur zurückgeben, wenn er (aufgelöst) unter einer erlaubten Wurzel liegt."""
    wurzeln = wurzeln if wurzeln is not None else [DESKTOP]
    try:
        p = Path(pfad).resolve()
    except (OSError, ValueError):
        return None
    for w in wurzeln:
        try:
            w = Path(w).resolve()
        except (OSError, ValueError):
            continue
        if p == w or w in p.parents:
            return p
    return None


def liste(pfad: str | Path, wurzeln: list[Path] | None = None) -> list[dict]:
    """Inhalt eines Ordners (Ordner zuerst, dann Dateien, je alphabetisch) – nur innerhalb der Wurzeln."""
    p = erlaubt(pfad, wurzeln)
    if p is None or not p.is_dir():
        return []
    aus = []
    try:
        for e in os.scandir(p):
            n = e.name
            if n.lower() in VERSTECKT or n.startswith("~$") or n.startswith("~WRL") or n.lower().endswith(".tmp"):
                continue
            try:
                ordner = e.is_dir()
            except OSError:
                continue
            aus.append({"name": n, "pfad": str(Path(p) / n), "ordner": ordner,
                        "endung": "" if ordner else Path(n).suffix.lower()})
    except OSError:
        return []
    aus.sort(key=lambda x: (not x["ordner"], x["name"].lower()))
    return aus


# ------------------------------------------------------------------ Autostart (nur Windows, ohne Admin: HKCU\…\Run)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_setzen(an: bool, exe: str | None = None) -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    exe = exe or sys.executable
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if an:
                winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, f'"{exe}"')
            else:
                try:
                    winreg.DeleteValue(k, NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
