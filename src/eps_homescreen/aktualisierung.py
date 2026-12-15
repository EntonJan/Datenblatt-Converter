"""Selbst-Update des EPS-Homescreens über GitHub-Releases (Tag „homescreen-v<Version>“, Asset EPS-Homescreen.zip).

Ablauf ohne Admin-Rechte (ab 0.3.1): jede Version bekommt einen EIGENEN Ordner – nichts wird überschrieben, gesperrte
Dateien der alten Version stören nicht.
1. ZIP laden, nach „<Wurzel>/EPS-Homescreen-v<Version>“ entpacken.
2. Neue EXE startet mit „--nach-update <alter Ordner> <PID>“, die alte App beendet sich.
3. Die neue Version wartet, bis die alte zu ist, löscht ältere Versionsordner (nur „EPS-Homescreen-v…“ und den
   alten Programmordner, wenn er eine echte App ist) und biegt Desktop-Verknüpfung und Autostart auf sich um.
Ältere Versionen (bis 0.3.0) rufen die neue mit „--uebernehmen“ auf: die kopiert sich dann in ihren Versionsordner
und macht dort mit Schritt 3 weiter.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from . import __version__

API = "https://api.github.com/repos/EntonJan/Datenblatt-Converter/releases?per_page=30"
PREFIX = "homescreen-v"
ASSET = "EPS-Homescreen.zip"
DOWNLOAD_PREFIX = "https://github.com/EntonJan/Datenblatt-Converter/releases/download/"
EXE = "EPS-Homescreen.exe"
NEU = "EPS-Homescreen-neu"


def tupel(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def app_ordner() -> Path:
    return Path(sys.executable).resolve().parent


def ist_app(ordner: Path) -> bool:
    return (ordner / EXE).is_file() and (ordner / "_internal").is_dir()


def neueste(releases: list | None = None, timeout: float = 8.0) -> dict | None:
    """{"version", "url", "seite"} der neuesten Version, oder None (offline / nichts gefunden)."""
    if releases is None:
        try:
            req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "EPS-Homescreen"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                releases = json.loads(r.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return None
    beste = None
    for rel in releases or []:
        tag = rel.get("tag_name", "")
        if not tag.startswith(PREFIX) or rel.get("draft") or rel.get("prerelease"):
            continue
        asset = next((a for a in rel.get("assets", []) if a.get("name") == ASSET), None)
        url = (asset or {}).get("browser_download_url", "")
        if not url.startswith(DOWNLOAD_PREFIX):                  # nur Downloads aus dem eigenen Repository
            continue
        if beste is None or tupel(tag[len(PREFIX):]) > tupel(beste["version"]):
            digest = str((asset or {}).get("digest") or "")
            beste = {"version": tag[len(PREFIX):], "url": url, "seite": rel.get("html_url", ""),
                     "sha256": digest.split(":", 1)[1].lower() if digest.lower().startswith("sha256:") else ""}
    return beste


def ist_neuer(info: dict | None) -> bool:
    return bool(info) and tupel(info["version"]) > tupel(__version__)


def herunterladen(url: str, ziel: Path, fortschritt=None, sha256: str = "") -> Path:
    teil = ziel.with_suffix(".part")
    req = urllib.request.Request(url, headers={"User-Agent": "EPS-Homescreen"})
    with urllib.request.urlopen(req, timeout=30) as r:
        gesamt = int(r.headers.get("Content-Length") or 0)
        geladen = 0
        with teil.open("wb") as fh:
            while block := r.read(512 * 1024):
                fh.write(block)
                geladen += len(block)
                if fortschritt:
                    fortschritt(geladen, gesamt)
    if gesamt and teil.stat().st_size != gesamt:
        teil.unlink(missing_ok=True)
        raise IOError("Download unvollständig")
    if sha256 and _sha256(teil) != sha256.lower():               # Prüfsumme aus dem GitHub-Release
        teil.unlink(missing_ok=True)
        raise IOError("Prüfsumme des Updates stimmt nicht – Update verworfen")
    ziel.unlink(missing_ok=True)
    teil.rename(ziel)
    return ziel


def _sha256(datei: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with Path(datei).open("rb") as fh:
        while block := fh.read(1 << 20):
            h.update(block)
    return h.hexdigest()


ENTPACKEN = "EPS-Homescreen-entpacken"


def entpacken(zip_datei: Path, basis: Path, name: str = ENTPACKEN) -> Path:
    """ZIP nach <basis>/<name> auspacken; gibt den Ordner mit EXE + _internal zurück."""
    ziel = basis / name
    shutil.rmtree(ziel, ignore_errors=True)
    with zipfile.ZipFile(zip_datei) as z:
        for n in z.namelist():                                   # Schutz gegen ../ in der ZIP
            if n.startswith(("/", "\\")) or ".." in Path(n).parts:
                raise IOError(f"Ungültiger Pfad in der ZIP: {n}")
        z.extractall(ziel)
    kandidaten = [p.parent for p in ziel.rglob(EXE) if ist_app(p.parent)]
    if not kandidaten:
        raise IOError("Die ZIP enthält keine EPS-Homescreen.exe mit _internal-Ordner")
    return kandidaten[0]


VERSION_ORDNER = re.compile(r"^EPS-Homescreen-v(\d+(?:\.\d+)*)$", re.I)


def wurzel(ordner: Path) -> Path:
    """Ordner, in dem die Versionsordner liegen (bei einer Version im alten „EPS-Homescreen-neu“ eine Ebene höher)."""
    ordner = Path(ordner)
    return ordner.parent.parent if ordner.parent.name == NEU else ordner.parent


def versionsordner(basis: Path, version: str) -> Path:
    return Path(basis) / f"EPS-Homescreen-v{version}"


def vorbereiten(info: dict, fortschritt=None, ordner: Path | None = None) -> Path:
    """Laden + in einen eigenen Versionsordner entpacken. Gibt die neue EXE zurück; die laufende App bleibt unangetastet."""
    basis = wurzel(ordner or app_ordner())
    zip_datei = herunterladen(info["url"], basis / "EPS-Homescreen-Update.zip", fortschritt, info.get("sha256", ""))
    try:
        quelle = entpacken(zip_datei, basis)
        ziel = versionsordner(basis, info["version"])
        if ziel.exists():
            shutil.rmtree(ziel, ignore_errors=True)
        if ziel.exists():                                        # Reste gesperrt → anderer Name
            ziel = ziel.with_name(ziel.name + f"-{int(time.time())}")
        quelle.rename(ziel)
        return ziel / EXE
    finally:
        zip_datei.unlink(missing_ok=True)
        shutil.rmtree(basis / ENTPACKEN, ignore_errors=True)


def _starten(exe: Path, *argumente: str) -> None:
    env = os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([str(exe), *argumente], cwd=str(exe.parent), close_fds=True, env=env,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def neu_starten(neue_exe: Path, ordner: Path | None = None) -> None:
    _starten(neue_exe, "--nach-update", str(ordner or app_ordner()), str(os.getpid()))


def _laeuft(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)        # SYNCHRONIZE
        if not h:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(h, 0) == 0x102    # WAIT_TIMEOUT = läuft noch
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _warten(pid: int, sekunden: float) -> None:
    ende = time.time() + sekunden
    while pid and _laeuft(pid) and time.time() < ende:
        time.sleep(0.5)


def uebernehmen(ziel: Path, pid: int, quelle: Path | None = None, warten: float = 30.0, starten: bool = True) -> Path | None:
    """Aufruf durch eine alte Version (≤ 0.3.0): sich selbst in einen eigenen Versionsordner kopieren und dort mit
    „--nach-update“ starten. Der alte Programmordner wird NICHT überschrieben. Gibt den neuen Ordner zurück."""
    quelle = Path(quelle or app_ordner())
    ziel = Path(ziel)
    if not ist_app(quelle):
        return None
    _warten(pid, warten)
    neu = versionsordner(wurzel(ziel), __version__)
    if neu.resolve() != quelle.resolve():
        if neu.exists():
            neu = neu.with_name(neu.name + f"-{int(time.time())}")
        try:
            shutil.copytree(quelle, neu)
        except (OSError, shutil.Error):
            neu = quelle                                        # Kopieren klappt nicht → von hier aus weiterlaufen
    if starten:
        _starten(neu / EXE, "--nach-update", str(ziel), "0")
    return neu


def nach_update(alt: Path | None, pid: int, eigen: Path | None = None, warten: float = 30.0, versuche: int = 20) -> list[str]:
    """Läuft in der NEUEN Version: warten, bis die alte zu ist, dann alte Versionsordner, den alten Programmordner
    (nur wenn er eine echte EPS-Homescreen-App ist) und „EPS-Homescreen-neu“ entfernen. Gibt die gelöschten zurück."""
    eigen = Path(eigen or app_ordner()).resolve()
    alt = Path(alt) if alt else None
    _warten(pid, warten)
    basis = wurzel(eigen)
    weg = []
    eigene_v = tupel(__version__)
    kandidaten = [p for p in basis.iterdir() if p.is_dir()] if basis.is_dir() else []
    if alt is not None and alt.is_dir():
        kandidaten.append(alt)
        if alt.parent.name == NEU:
            kandidaten.append(alt.parent)
    for p in dict.fromkeys(kandidaten):
        try:
            if eigen.is_relative_to(p.resolve()):
                continue                                        # nie den eigenen Ordner (oder einen darüber)
        except OSError:
            continue
        m = VERSION_ORDNER.match(p.name)
        loeschen = (m and tupel(m.group(1)) < eigene_v) or p.name in (NEU, ENTPACKEN) \
            or (p == alt and ist_app(p) and p.name.lower().startswith("eps-homescreen"))
        if not loeschen:
            continue
        for _ in range(versuche):
            shutil.rmtree(p, ignore_errors=True)
            if not p.exists():
                weg.append(p.name)
                break
            time.sleep(1)
    return weg


def verknuepfung_setzen(lnk: Path, exe: Path) -> bool:
    """Vorhandene Desktop-Verknüpfung auf die neue EXE umbiegen (PowerShell/WScript.Shell, ohne Admin)."""
    if sys.platform != "win32" or not Path(lnk).exists():
        return False
    p = lambda x: str(x).replace("'", "''")                  # noqa: E731
    befehl = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{p(lnk)}');$s.TargetPath='{p(exe)}';"
              f"$s.WorkingDirectory='{p(Path(exe).parent)}';$s.IconLocation='{p(exe)},0';$s.Save()")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", befehl], timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def aufraeumen(neu: Path, versuche: int = 20) -> None:
    neu = Path(neu)
    if neu.name != NEU and neu.parent.name != NEU:
        return
    wurzel = neu if neu.name == NEU else neu.parent
    for _ in range(versuche):
        shutil.rmtree(wurzel, ignore_errors=True)
        if not wurzel.exists():
            return
        time.sleep(1)
