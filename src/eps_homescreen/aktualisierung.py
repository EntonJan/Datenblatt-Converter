"""Selbst-Update des EPS-Homescreens über GitHub-Releases (Tag „homescreen-v<Version>“, Asset EPS-Homescreen.zip).

Ablauf ohne Admin-Rechte und ohne Skripte – der Programmordner behält seinen Namen (Autostart und Taskleiste bleiben
gültig):
1. ZIP laden und neben dem Programmordner nach „EPS-Homescreen-neu“ entpacken.
2. Die neue EXE startet mit „--uebernehmen <Programmordner> <PID>“, die alte App beendet sich.
3. Die neue Version wartet, bis die alte zu ist, ersetzt den Inhalt des Programmordners durch sich selbst (kopieren)
   und startet dort mit „--aufraeumen <neu-Ordner>“; diese Instanz löscht den neu-Ordner.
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
        url = next((a.get("browser_download_url") for a in rel.get("assets", []) if a.get("name") == ASSET), None)
        if url and (beste is None or tupel(tag[len(PREFIX):]) > tupel(beste["version"])):
            beste = {"version": tag[len(PREFIX):], "url": url, "seite": rel.get("html_url", "")}
    return beste


def ist_neuer(info: dict | None) -> bool:
    return bool(info) and tupel(info["version"]) > tupel(__version__)


def herunterladen(url: str, ziel: Path, fortschritt=None) -> Path:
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
    ziel.unlink(missing_ok=True)
    teil.rename(ziel)
    return ziel


def entpacken(zip_datei: Path, basis: Path) -> Path:
    """ZIP nach <basis>/EPS-Homescreen-neu auspacken; gibt den Ordner mit EXE + _internal zurück."""
    ziel = basis / NEU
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


def vorbereiten(info: dict, fortschritt=None, ordner: Path | None = None) -> Path:
    """Laden + entpacken. Gibt die neue EXE zurück; die laufende App bleibt unangetastet."""
    ordner = ordner or app_ordner()
    basis = ordner.parent
    zip_datei = herunterladen(info["url"], basis / "EPS-Homescreen-Update.zip", fortschritt)
    try:
        return entpacken(zip_datei, basis) / EXE
    finally:
        zip_datei.unlink(missing_ok=True)


def _starten(exe: Path, *argumente: str) -> None:
    env = os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([str(exe), *argumente], cwd=str(exe.parent), close_fds=True, env=env,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def neu_starten(neue_exe: Path, ordner: Path | None = None) -> None:
    _starten(neue_exe, "--uebernehmen", str(ordner or app_ordner()), str(os.getpid()))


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


def uebernehmen(ziel: Path, pid: int, quelle: Path | None = None, warten: float = 30.0, starten: bool = True) -> bool:
    """Läuft in der NEUEN Version: alten Programmordner durch den eigenen Inhalt ersetzen, dort neu starten."""
    quelle = Path(quelle or app_ordner())
    ziel = Path(ziel)
    if not ist_app(quelle) or not ist_app(ziel) or quelle.resolve() == ziel.resolve():
        return False                                            # nur echte App-Ordner anfassen
    ende = time.time() + warten
    while _laeuft(pid) and time.time() < ende:
        time.sleep(0.5)
    ok = False
    for _ in range(60):                                         # Dateien können noch gesperrt sein (WebEngine, Virenscanner)
        try:
            # Nichts vorher löschen: neue Dateien überschreiben die alten. Scheitert es, bleibt die alte Version lauffähig.
            shutil.copytree(quelle, ziel, dirs_exist_ok=True)
            ok = True
            break
        except (OSError, shutil.Error):
            time.sleep(1)
    if ok:
        _veraltete_entfernen(quelle, ziel)
    if starten:
        if ok and (ziel / EXE).exists():
            _starten(ziel / EXE, "--aufraeumen", str(quelle))
        elif (ziel / EXE).exists():
            _starten(ziel / EXE)                                # Übernahme gescheitert: alte Version wieder öffnen
        else:
            _starten(quelle / EXE)                              # Notfall: neue Version aus dem Update-Ordner
    return ok


def _veraltete_entfernen(quelle: Path, ziel: Path) -> None:
    """Nach erfolgreicher Übernahme: Dateien der alten Version entfernen, die es in der neuen nicht mehr gibt (best effort)."""
    for p in sorted(ziel.rglob("*"), key=lambda x: len(x.parts), reverse=True):
        if not (quelle / p.relative_to(ziel)).exists():
            try:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
            except OSError:
                pass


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
