"""Daten der EPS-Map: werden in web/eps-map.json gepflegt (GitHub, Zweig main). Der Homescreen holt beim Öffnen der
Karte die aktuelle Fassung, merkt sie sich für unterwegs/offline und fällt sonst auf die mitgelieferte Datei zurück –
so ist die Karte aktuell, ohne dass für jede Änderung eine neue Homescreen-Version nötig ist."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from . import konfig as K

URL = "https://raw.githubusercontent.com/EntonJan/Datenblatt-Converter/main/src/eps_homescreen/web/eps-map.json"
MITGELIEFERT = Path(__file__).parent / "web" / "eps-map.json"


def _gueltig(d) -> bool:
    return isinstance(d, dict) and all(isinstance(d.get(k), list) and d[k] for k in ("knoten", "kanten", "cluster"))


def laden_lokal(cache: Path | None = None, mitgeliefert: Path = MITGELIEFERT) -> dict:
    """Ohne Netz: Zwischenspeicher, sonst mitgelieferte Datei – sofort, blockiert die Oberfläche nicht."""
    cache = cache or (K.DATEN / "eps-map.json")
    for pfad, quelle in ((cache, "zwischengespeichert"), (mitgeliefert, "mitgeliefert")):
        try:
            d = json.loads(Path(pfad).read_text(encoding="utf-8"))
            if _gueltig(d):
                return {**d, "quelle": quelle}
        except (OSError, ValueError):
            continue
    return {}


def laden(url: str = URL, cache: Path | None = None, mitgeliefert: Path = MITGELIEFERT, timeout: float = 4) -> dict:
    cache = cache or (K.DATEN / "eps-map.json")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
        if _gueltig(d):
            try:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
            return {**d, "quelle": "aktuell"}
    except Exception:  # noqa: BLE001 – offline, gesperrt, kaputt: dann Zwischenspeicher
        pass
    for pfad, quelle in ((cache, "zwischengespeichert"), (mitgeliefert, "mitgeliefert")):
        try:
            d = json.loads(Path(pfad).read_text(encoding="utf-8"))
            if _gueltig(d):
                return {**d, "quelle": quelle}
        except (OSError, ValueError):
            continue
    return {}
