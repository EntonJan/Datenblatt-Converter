"""EPS-Homescreen: App-Liste, Pfad-Schutz, Ordnerliste, Einstellungen (ohne Qt)."""
import json

from eps_homescreen import konfig as K


def test_apps_eindeutig_und_vollstaendig():
    ids = [a["id"] for a in K.APPS]
    assert len(ids) == len(set(ids))
    for a in K.APPS:
        assert a["art"] in {"start", "seite", "ordner", "datei", "web", "pc"} and a["titel"]
        if a["art"] == "web":
            assert a["ziel"].startswith("https://")
    assert K.app("selectline")["ziel"].endswith("WawiSQL.exe") and K.app("gibtsnicht") is None


def test_pfad_schutz(tmp_path):
    wurzel = tmp_path / "Desktop"
    (wurzel / "A").mkdir(parents=True)
    (tmp_path / "geheim").mkdir()
    assert K.erlaubt(wurzel / "A", [wurzel]) is not None
    assert K.erlaubt(wurzel / "A" / ".." / ".." / "geheim", [wurzel]) is None
    assert K.erlaubt(tmp_path / "geheim", [wurzel]) is None
    assert K.liste(tmp_path / "geheim", [wurzel]) == []


def test_liste_sortiert_und_filtert(tmp_path):
    (tmp_path / "Z-Ordner").mkdir()
    for n in ("b.docx", "a.pdf", "desktop.ini", "~$offen.docx", ".env", "x.tmp"):
        (tmp_path / n).write_text("x")
    namen = [e["name"] for e in K.liste(tmp_path, [tmp_path])]
    assert namen == ["Z-Ordner", "a.pdf", "b.docx"]
    assert K.liste(tmp_path, [tmp_path])[1]["endung"] == ".pdf"


def test_einstellungen(tmp_path):
    e = K.Einstellungen.laden(tmp_path)
    assert e.vollbild and not e.autostart
    e.autostart = True
    e.speichern(tmp_path)
    assert K.Einstellungen.laden(tmp_path).autostart
    (tmp_path / "einstellungen.json").write_text(json.dumps({"autostart": False, "unbekannt": 1}))
    assert not K.Einstellungen.laden(tmp_path).autostart


def test_autostart_ausserhalb_windows():
    import sys
    if sys.platform != "win32":
        assert K.autostart_setzen(True, "x.exe") is False


# ------------------------------------------------------------------ Selbst-Update
import os
import zipfile

import pytest

from eps_homescreen import aktualisierung as U


def _rel(tag, name="EPS-Homescreen.zip", basis=None, digest=None, **kw):
    a = {"name": name, "browser_download_url": f"{basis or U.DOWNLOAD_PREFIX}{tag}/{name}"}
    if digest:
        a["digest"] = digest
    return {"tag_name": tag, "assets": [a], **kw}


def test_neueste_version_waehlen():
    rels = [_rel("homescreen-v0.1.0"), _rel("homescreen-v0.2.0"), _rel("homescreen-v0.9.0", prerelease=True),
            _rel("produktsuche-v9.9.9"), _rel("homescreen-v0.3.0", name="anders.zip")]
    info = U.neueste(rels)
    assert info["version"] == "0.2.0" and info["url"].endswith("homescreen-v0.2.0/EPS-Homescreen.zip")
    assert U.ist_neuer({"version": "99.0.0"}) and not U.ist_neuer({"version": "0.0.1"}) and not U.ist_neuer(None)


def _app(ordner, inhalt="alt"):
    (ordner / "_internal").mkdir(parents=True)
    (ordner / "EPS-Homescreen.exe").write_text(inhalt)
    (ordner / "_internal" / "x.txt").write_text(inhalt)
    return ordner


def test_entpacken_und_zip_slip(tmp_path):
    z = tmp_path / "u.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("EPS-Homescreen/EPS-Homescreen.exe", "neu")
        f.writestr("EPS-Homescreen/_internal/x.txt", "neu")
    assert U.entpacken(z, tmp_path) == tmp_path / U.ENTPACKEN / "EPS-Homescreen"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../boese.exe", "x")
    with pytest.raises(IOError):
        U.entpacken(z, tmp_path)


def test_vorbereiten_legt_eigenen_versionsordner_an(tmp_path, monkeypatch):
    laufend = _app(tmp_path / U.NEU / "EPS-Homescreen", "0.3.0")          # wie auf dem PC: läuft aus „…-neu“
    def laden(url, ziel, fortschritt=None, sha256=""):
        with zipfile.ZipFile(ziel, "w") as f:
            f.writestr("EPS-Homescreen/EPS-Homescreen.exe", "0.3.1")
            f.writestr("EPS-Homescreen/_internal/x.txt", "0.3.1")
        return ziel
    monkeypatch.setattr(U, "herunterladen", laden)
    exe = U.vorbereiten({"version": "0.3.1", "url": "x"}, ordner=laufend)
    assert exe == tmp_path / "EPS-Homescreen-v0.3.1" / "EPS-Homescreen.exe" and exe.read_text() == "0.3.1"
    assert (laufend / "EPS-Homescreen.exe").read_text() == "0.3.0"         # laufende Version unangetastet
    assert not (tmp_path / U.ENTPACKEN).exists() and not (tmp_path / "EPS-Homescreen-Update.zip").exists()


def test_uebernehmen_von_alter_version_kopiert_in_versionsordner(tmp_path, monkeypatch):
    alt = _app(tmp_path / "EPS-Homescreen", "alt")
    neu = _app(tmp_path / U.NEU / "EPS-Homescreen", "neu")
    gestartet = []
    monkeypatch.setattr(U, "_starten", lambda exe, *a: gestartet.append((exe, a)))
    ziel = U.uebernehmen(alt, 999999, quelle=neu, warten=0)
    assert ziel == tmp_path / f"EPS-Homescreen-v{U.__version__}" and (ziel / "EPS-Homescreen.exe").read_text() == "neu"
    assert (alt / "EPS-Homescreen.exe").read_text() == "alt"               # nichts überschrieben
    assert gestartet == [(ziel / "EPS-Homescreen.exe", ("--nach-update", str(alt), "0"))]


def test_nach_update_raeumt_nur_alte_versionen_weg(tmp_path):
    eigen = _app(tmp_path / f"EPS-Homescreen-v{U.__version__}", "neu")
    aelter = _app(tmp_path / "EPS-Homescreen-v0.0.1", "alt")
    neuer = _app(tmp_path / "EPS-Homescreen-v99.0.0", "zukunft")
    alt = _app(tmp_path / "EPS-Homescreen", "alt")
    rest = _app(tmp_path / U.NEU / "EPS-Homescreen", "rest")
    fremd = tmp_path / "Dokumente"
    fremd.mkdir()
    (fremd / "wichtig.docx").write_text("x")
    weg = U.nach_update(alt, 0, eigen=eigen, warten=0, versuche=1)
    assert sorted(weg) == sorted(["EPS-Homescreen-v0.0.1", "EPS-Homescreen", U.NEU])
    assert eigen.exists() and neuer.exists() and fremd.exists() and not aelter.exists() and not rest.exists()


def test_nach_update_loescht_keinen_fremden_alten_ordner(tmp_path):
    eigen = _app(tmp_path / f"EPS-Homescreen-v{U.__version__}", "neu")
    fremd = tmp_path / "Dokumente"
    fremd.mkdir()
    (fremd / "wichtig.docx").write_text("x")
    U.nach_update(fremd, 0, eigen=eigen, warten=0, versuche=1)
    assert (fremd / "wichtig.docx").exists()


def test_neueste_exe(tmp_path):
    for n in ["EPS-Produktsuche-v1.6.0.exe", "EPS-Produktsuche-v1.10.1.exe", "EPS-Produktsuche-v1.9.9.exe", "EPS-Produktsuche-TEST.exe"]:
        (tmp_path / n).write_text("x")
    assert K.neueste_exe(tmp_path, "EPS-Produktsuche-v*.exe").name == "EPS-Produktsuche-v1.10.1.exe"
    assert K.neueste_exe(tmp_path / "fehlt", "*.exe") is None


def test_dock_zeigt_outlook_fest_und_drei_zuletzt_genutzte_programme():
    z = K.merken(K.merken(K.merken([], "docker"), "chrome"), "selectline")
    assert z == ["selectline", "chrome", "docker"] and K.merken(z, "chrome")[0] == "chrome"
    progs = [a for a in K.dock_apps(z) if a["gruppe"] == "Programme"]
    sichtbar = [a["id"] for a in progs if not a["mehr"]]
    assert sichtbar == ["outlook-neu", "selectline", "chrome", "docker"]       # neues Outlook immer vorn
    assert sum(a["mehr"] for a in progs) == len(progs) - 4
    assert "outlook" in [a["id"] for a in progs if a["mehr"]]                  # Outlook klassisch unter „Weitere“
    assert K.app("outlook-neu")["ziel"] == "olk.exe" and K.app("outlook")["ziel"] == "outlook.exe"


def test_geraetesuche_mit_connector_daten(tmp_path):
    import json as _j
    from eps_homescreen import geraetesuche as G
    geraete = [{"bestellnummer": "200001", "name": "EPS Test 30V 100A", "serie": "Test", "geraetetyp": "AC/DC",
                "umin": 0, "umax": 30, "imax": 100, "pmax": 3000, "spannung": "0-30 V", "strom": "0-100 A", "leistung": "3000 W"},
               {"bestellnummer": "200002", "name": "EPS Test 60V 50A", "serie": "Test2", "geraetetyp": "AC/DC",
                "umin": 0, "umax": 60, "imax": 50, "pmax": 3000}]
    (tmp_path / "shopdaten.json").write_text(_j.dumps({"stand": "2026-12-14T10:00", "format": 2, "geraete": geraete}))
    (tmp_path / "einstellungen.json").write_text(_j.dumps({"datenquelle": "weclapp"}))   # Weclapp leer → Shop
    e = G.suchen("30V 100A", ordner=tmp_path)
    assert e["quelle"] == "Shop" and e["anzahl"] == 2 and e["modus"] == "werte"
    assert e["top"][0]["nr"] == "200001" and "200001" in e["empfehlung_de"]
    t = G.suchen("200002", ordner=tmp_path)
    assert t["modus"] == "text" and [x["nr"] for x in t["treffer"]] == ["200002"]


def test_aufraeumen_beim_start_ohne_alten_ordner(tmp_path, monkeypatch):
    eigen = _app(tmp_path / f"EPS-Homescreen-v{U.__version__}", "neu")
    rest = _app(tmp_path / U.NEU / "EPS-Homescreen", "rest")
    anderer = _app(tmp_path / "EPS-Homescreen", "legacy")
    monkeypatch.chdir(anderer)                                   # aktuelles Verzeichnis darf nie gelöscht werden
    U.nach_update(None, 0, eigen=eigen, warten=0, versuche=1)
    assert eigen.exists() and anderer.exists() and not rest.exists()


def test_eps_map_daten_gueltig_und_verknuepft():
    import json as _j
    from eps_homescreen import karte
    d = _j.loads(karte.MITGELIEFERT.read_text(encoding="utf-8"))
    ids = {k["id"] for k in d["knoten"]}
    assert d["stand"] and karte._gueltig(d)
    assert all(e["a"] in ids and e["b"] in ids for e in d["kanten"])
    assert all(k in ids for s in d["tour"] for k in s["k"])
    apps = {a["id"] for a in K.APPS}
    assert all(k["app"] in apps for k in d["knoten"] if k.get("app"))


def test_eps_map_laden_faellt_zurueck(tmp_path):
    from eps_homescreen import karte
    d = karte.laden(url="http://127.0.0.1:9/nix", cache=tmp_path / "c.json", timeout=0.5)
    assert d["quelle"] == "mitgeliefert" and d["knoten"]
