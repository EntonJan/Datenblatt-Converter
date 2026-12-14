"""Gerätesuche des EPS-Connectors im Homescreen (ohne Qt, damit testbar).

Nutzt dieselbe Suchlogik wie der EPS-Connector (eps_produktsuche.suche) und dessen Gerätedaten aus
„EPS-Produktsuche-Daten“ – Shopdaten bzw. Weclapp-Daten, je nach Einstellung im Connector. Eingelesen/aktualisiert
werden die Daten weiterhin im Connector.
"""
from __future__ import annotations

import json
from pathlib import Path

from eps_produktsuche import shop, suche as Q

from . import konfig as K

DATEN = K.ARBEIT / "EPS-Produktsuche" / "EPS-Produktsuche-Daten"
MIN_WECLAPP = 10          # weniger Geräte in den Weclapp-Daten = Import noch nicht fertig → Shopdaten nehmen

_cache: dict = {"pfad": None, "mtime": None, "geraete": [], "stand": ""}


def datei(ordner: Path = DATEN) -> tuple[Path, str]:
    """(Datei, Quelle) – die Datenquelle des Connectors, solange sie genug Geräte hat."""
    try:
        quelle = json.loads((ordner / "einstellungen.json").read_text(encoding="utf-8")).get("datenquelle", "shop")
    except (OSError, ValueError):
        quelle = "shop"
    if quelle == "weclapp":
        p = ordner / "weclappdaten.json"
        try:
            if len(json.loads(p.read_text(encoding="utf-8")).get("geraete", [])) >= MIN_WECLAPP:
                return p, "Weclapp"
        except (OSError, ValueError):
            pass
    return ordner / "shopdaten.json", "Shop"


def geraete(ordner: Path = DATEN) -> tuple[list, str, str]:
    """(Geräte, Stand, Quelle) – zwischengespeichert, neu gelesen, wenn sich die Datei ändert."""
    p, quelle = datei(ordner)
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return [], "", quelle
    if _cache["pfad"] != p or _cache["mtime"] != mtime:
        g, stand = shop.laden(p)
        _cache.update(pfad=p, mtime=mtime, geraete=g, stand=stand)
    return _cache["geraete"], _cache["stand"], quelle


def _geraet(g, t=None) -> dict:
    return {
        "nr": g.bestellnummer, "name": g.name, "serie": g.serie, "typ": g.geraetetyp,
        "werte": " / ".join(x for x in (g.spannung, g.strom, g.leistung) if x)
                 or " / ".join(Q.zahl_text(x, e) for x, e in ((g.umax, "V"), (g.imax, "A"), (g.pmax, "W")) if x),
        "bauart": g.bauart, "pdf": g.pdf_url, "shop": g.seite_url or g.shop_url,
        "bewertung": t.bewertung if t else "", "kategorie": t.kategorie if t else "",
        "reserve": t.reserve_text() if t else "", "hinweis": t.hinweis if t else "",
    }


def suchen(text: str, autoranging: bool = True, knapp: bool = True, ordner: Path = DATEN, max_zeilen: int = 150) -> dict:
    alle, stand, quelle = geraete(ordner)
    erg = {"stand": stand, "quelle": quelle, "anzahl": len(alle), "modus": "", "erkannt": [], "top": [],
           "treffer": [], "gesamt": 0, "empfehlung_de": "", "empfehlung_en": ""}
    text = (text or "").strip()
    if not alle or not text:
        return erg
    a = Q.anfrage_lesen(text)
    if a.leer():
        gef = Q.textsuche(alle, text)
        erg.update(modus="text", gesamt=len(gef), treffer=[_geraet(g) for g in gef[:max_zeilen]])
        return erg
    if not autoranging:
        a = Q.gleichzeitig_setzen(a)
    treffer = Q.suchen(alle, a, knapp, autoranging=autoranging)
    gruppen = Q.nach_serie(treffer)
    gute = [(s, l) for s, l in gruppen if l[0].kategorie != Q.KNAPP_DARUNTER] or gruppen
    top = [l[0] for _, l in gute[:3]]
    oben = {id(t.g) for t in top}
    rest = [t for t in treffer if id(t.g) not in oben]
    erg.update(modus="werte", erkannt=list(a.erkannt), gesamt=len(treffer),
               top=[{**_geraet(t.g, t), "weitere": len(l) - 1} for t, (_, l) in zip(top, gute)],
               treffer=[_geraet(t.g, t) for t in rest[:max_zeilen]])
    if top:
        erg["empfehlung_de"] = Q.empfehlung(top, a, "de")
        erg["empfehlung_en"] = Q.empfehlung(top, a, "en")
    return erg
