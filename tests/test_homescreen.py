"""EPS-Homescreen: App-Liste, Pfad-Schutz, Ordnerliste, Einstellungen (ohne Qt)."""
import json

from eps_homescreen import konfig as K


def test_apps_eindeutig_und_vollstaendig():
    ids = [a["id"] for a in K.APPS]
    assert len(ids) == len(set(ids))
    for a in K.APPS:
        assert a["art"] in {"start", "ordner", "datei", "web", "pc"} and a["titel"]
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
