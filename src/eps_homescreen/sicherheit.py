"""Sicherheitsregeln des EPS-Homescreens – ohne Qt, damit sie einzeln getestet werden können.

- Eigene Seiten (mit Zugriff auf die App-Brücke „eps“) dürfen nur Dateien aus dem web-Ordner der App laden.
  Alles andere wird nicht in dieser Seite geladen (fremde Inhalte bekämen sonst die Brücke).
- Kamera, Mikrofon, Bildschirmfreigabe und Benachrichtigungen nur für bekannte Dienste; alles andere (z. B. Standort)
  wird abgelehnt.
- Ausführbare Dateien und Skripte werden nie ohne Rückfrage gestartet bzw. heruntergeladen.
- Webseiten aus der App heraus nur per HTTPS und nur von erlaubten Hosts.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote, urlsplit

VERTRAUT = ("microsoft.com", "office.com", "office365.com", "live.com", "microsoftonline.com", "sharepoint.com",
            "teams.cloud.microsoft", "cloud.microsoft", "claude.ai", "anthropic.com", "weclapp.com")

# Rechte, die vertraute Dienste bekommen dürfen (Teams-/Claude-Anrufe, Bildschirm teilen, Hinweise)
ERLAUBTE_RECHTE = {"MediaAudioCapture", "MediaVideoCapture", "MediaAudioVideoCapture", "DesktopVideoCapture",
                   "DesktopAudioVideoCapture", "Notifications"}

# Dateien, die Programme starten oder Code ausführen können
RISKANT = {".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi",
           ".msp", ".scr", ".pif", ".hta", ".cpl", ".jar", ".reg", ".lnk", ".url", ".appref-ms", ".dll", ".sys",
           ".iso", ".img", ".vhd", ".vhdx", ".application", ".msix", ".appx", ".py", ".pyw"}


def host_vertraut(host: str, liste: tuple[str, ...] = VERTRAUT) -> bool:
    host = (host or "").lower().rstrip(".")
    return bool(host) and any(host == d or host.endswith("." + d) for d in liste)


def recht_erlaubt(host: str, recht: str) -> bool:
    """recht = Name der Qt-Berechtigung (z. B. „MediaAudioCapture“, „Geolocation“)."""
    return host_vertraut(host) and recht in ERLAUBTE_RECHTE


def riskant(name: str | Path) -> bool:
    n = str(name).lower().rstrip(". ")
    return any(n.endswith(e) for e in RISKANT)


def _datei_pfad(url: str) -> Path | None:
    teile = urlsplit(url)
    if teile.scheme != "file":
        return None
    pfad = unquote(teile.path)
    if len(pfad) > 2 and pfad[0] == "/" and pfad[2] == ":":       # file:///C:/… → C:/…
        pfad = pfad[1:]
    if teile.netloc and teile.netloc.lower() != "localhost":     # file://server/freigabe → UNC, nie erlaubt
        return None
    return Path(pfad)


def darf_navigieren(url: str, web_ordner: Path) -> bool:
    """Darf eine Seite MIT Brücke diese Adresse laden? Nur Dateien aus dem eigenen web-Ordner (plus about:blank)."""
    if url in ("about:blank", ""):
        return True
    p = _datei_pfad(url)
    if p is None:
        return False
    try:
        p, w = p.resolve(), Path(web_ordner).resolve()
    except (OSError, ValueError):
        return False
    return w in p.parents and p.suffix.lower() in (".html", ".htm")


def https_url(url: str, hosts: tuple[str, ...]) -> bool:
    """Nur https:// und nur die angegebenen Hosts (inkl. Subdomains)."""
    t = urlsplit(url or "")
    return t.scheme == "https" and not t.username and not t.password and host_vertraut(t.hostname or "", hosts)
