"""EPS-Homescreen: App-Liste, Pfad-Schutz, Ordnerliste, Einstellungen (ohne Qt)."""
import json

from eps_homescreen import konfig as K


def test_apps_eindeutig_und_vollstaendig():
    ids = [a["id"] for a in K.APPS]
    assert len(ids) == len(set(ids))
    for a in K.APPS:
        assert a["art"] in {"start", "karte", "ordner", "datei", "web", "pc"} and a["titel"]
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


def _rel(tag, name="EPS-Homescreen.zip", **kw):
    return {"tag_name": tag, "assets": [{"name": name, "browser_download_url": f"https://x/{tag}/{name}"}], **kw}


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
    assert U.entpacken(z, tmp_path) == tmp_path / U.NEU / "EPS-Homescreen"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../boese.exe", "x")
    with pytest.raises(IOError):
        U.entpacken(z, tmp_path)


def test_uebernehmen_ersetzt_inhalt_und_raeumt_auf(tmp_path):
    alt = _app(tmp_path / "EPS-Homescreen", "alt")
    (alt / "_internal" / "veraltet.txt").write_text("weg")
    neu = _app(tmp_path / U.NEU / "EPS-Homescreen", "neu")
    tot = 999999                                                   # Prozess gibt es nicht
    assert U.uebernehmen(alt, tot, quelle=neu, warten=1, starten=False)
    assert (alt / "EPS-Homescreen.exe").read_text() == "neu" and not (alt / "_internal" / "veraltet.txt").exists()
    U.aufraeumen(neu, versuche=1)
    assert not (tmp_path / U.NEU).exists() and alt.exists()


def test_uebernehmen_laesst_alte_version_bei_sperre_stehen(tmp_path, monkeypatch):
    alt = _app(tmp_path / "EPS-Homescreen", "alt")
    neu = _app(tmp_path / U.NEU / "EPS-Homescreen", "neu")
    def gesperrt(*a, **k):
        raise PermissionError("gesperrt")
    monkeypatch.setattr(U.shutil, "copytree", gesperrt)
    monkeypatch.setattr(U.time, "sleep", lambda s: None)
    gestartet = []
    monkeypatch.setattr(U, "_starten", lambda exe, *a: gestartet.append((exe, a)))
    assert not U.uebernehmen(alt, 999999, quelle=neu, warten=0)
    assert (alt / "EPS-Homescreen.exe").read_text() == "alt"          # alte Version bleibt lauffähig
    assert gestartet == [(alt / "EPS-Homescreen.exe", ())]


def test_uebernehmen_fasst_fremde_ordner_nicht_an(tmp_path):
    fremd = tmp_path / "Dokumente"
    fremd.mkdir()
    (fremd / "wichtig.docx").write_text("x")
    neu = _app(tmp_path / U.NEU / "EPS-Homescreen", "neu")
    assert not U.uebernehmen(fremd, 999999, quelle=neu, warten=1, starten=False)
    assert (fremd / "wichtig.docx").exists()
    U.aufraeumen(fremd, versuche=1)                                # falscher Name → nichts löschen
    assert fremd.exists()


def test_neueste_exe(tmp_path):
    for n in ["EPS-Produktsuche-v1.6.0.exe", "EPS-Produktsuche-v1.10.1.exe", "EPS-Produktsuche-v1.9.9.exe", "EPS-Produktsuche-TEST.exe"]:
        (tmp_path / n).write_text("x")
    assert K.neueste_exe(tmp_path, "EPS-Produktsuche-v*.exe").name == "EPS-Produktsuche-v1.10.1.exe"
    assert K.neueste_exe(tmp_path / "fehlt", "*.exe") is None
