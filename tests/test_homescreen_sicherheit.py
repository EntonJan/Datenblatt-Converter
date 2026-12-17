"""Zugriffsrechte und Sicherheitsregeln des EPS-Homescreens (ohne Qt-Fenster)."""
import json
import os
import sys
from pathlib import Path

import pytest

from eps_homescreen import konfig as K, sicherheit as S, karte

WEB = Path(__file__).resolve().parents[1] / "src" / "eps_homescreen" / "web"


# ---------------------------------------------------------------- Seiten mit Brücke: nur eigene Dateien
@pytest.mark.parametrize("url,ok", [
    ((WEB / "start.html").as_uri(), True),
    ((WEB / "start.html").as_uri() + "?aktualisiert=1", True),
    ((WEB / "connector.html").as_uri() + "?q=30V", True),
    ("about:blank", True),
    ((WEB / "eps-map.json").as_uri(), False),                     # keine Nicht-HTML-Dateien als Seite
    ((WEB / ".." / "app.py").as_uri(), False),
    ((WEB / ".." / ".." / ".." / "README.md").as_uri(), False),
    ((Path(WEB.anchor) / "etc" / "passwd").as_uri(), False),   # absolut auf Linux und Windows
    ("https://evil.example/start.html", False),
    ("http://localhost/start.html", False),
    ("file://server/freigabe/start.html", False),                 # UNC-Pfad
    ("javascript:alert(1)", False),
    ("data:text/html,<script>1</script>", False),
    ("qrc:///qtwebchannel/qwebchannel.js", False),
])
def test_bruecke_nur_fuer_eigene_seiten(url, ok):
    assert S.darf_navigieren(url, WEB) is ok


def test_bruecke_auch_nicht_ueber_umweg(tmp_path):
    fremd = tmp_path / "web-fremd" / "start.html"
    fremd.parent.mkdir()
    fremd.write_text("<script>eps</script>")
    assert not S.darf_navigieren(fremd.as_uri(), WEB)
    assert not S.darf_navigieren((WEB / ".." / "web-fremd" / "start.html").as_uri(), WEB)


# ---------------------------------------------------------------- Rechte für Webseiten
@pytest.mark.parametrize("host,recht,ok", [
    ("teams.microsoft.com", "MediaAudioCapture", True),
    ("claude.ai", "Notifications", True),
    ("x.weclapp.com", "DesktopVideoCapture", True),
    ("teams.microsoft.com", "Geolocation", False),               # Standort nie
    ("teams.microsoft.com", "ClipboardReadWrite", False),
    ("evil.example", "MediaVideoCapture", False),
    ("microsoft.com.evil.example", "MediaAudioCapture", False),  # nur echte Subdomains
    ("evilmicrosoft.com", "MediaAudioCapture", False),
    ("", "MediaAudioCapture", False),
])
def test_rechte_nur_vertraut_und_noetig(host, recht, ok):
    assert S.recht_erlaubt(host, recht) is ok


@pytest.mark.parametrize("name,ok", [
    ("Rechnung.pdf", False), ("Liste.xlsx", False), ("bild.PNG", False),
    ("setup.exe", True), ("SETUP.EXE", True), ("tool.bat", True), ("x.ps1", True), ("a.lnk", True),
    ("rechnung.pdf.exe", True), ("trick.exe.", True), ("x.vbs", True), ("y.hta", True), ("z.msi", True),
])
def test_riskante_dateien(name, ok):
    assert S.riskant(name) is ok


@pytest.mark.parametrize("url,ok", [
    ("https://www.eps-germany.de/shop/a.pdf", True),
    ("https://eps-germany.de/x", True),
    ("http://www.eps-germany.de/x", False),
    ("https://www.eps-germany.de.evil.example/x", False),
    ("https://evil.example/?u=https://www.eps-germany.de/", False),
    ("https://user:pw@www.eps-germany.de/x", False),
    ("javascript:alert(1)", False),
    ("", False),
])
def test_https_nur_erlaubte_hosts(url, ok):
    assert S.https_url(url, ("eps-germany.de",)) is ok


# ---------------------------------------------------------------- Dateien nur unter dem Desktop
def test_erlaubt_blockiert_ausbruch(tmp_path):
    desk = tmp_path / "Desktop"
    (desk / "a").mkdir(parents=True)
    (tmp_path / "geheim").mkdir()
    assert K.erlaubt(desk / "a", [desk]) == (desk / "a").resolve()
    assert K.erlaubt(desk / "a" / ".." / ".." / "geheim", [desk]) is None
    assert K.erlaubt(tmp_path / "Desktop2", [desk]) is None          # Präfix-Trick
    assert K.liste(tmp_path / "geheim", [desk]) == []


@pytest.mark.skipif(sys.platform == "win32", reason="Symlinks brauchen unter Windows Rechte")
def test_erlaubt_folgt_keinem_link_nach_draussen(tmp_path):
    desk = tmp_path / "Desktop"
    desk.mkdir()
    (tmp_path / "geheim").mkdir()
    os.symlink(tmp_path / "geheim", desk / "link")
    assert K.erlaubt(desk / "link", [desk]) is None


def test_zuletzt_dateien_nur_desktop(tmp_path, monkeypatch):
    desk = tmp_path / "Desktop"
    desk.mkdir()
    (desk / "a.pdf").write_text("x")
    monkeypatch.setattr(K, "DESKTOP", desk)
    d = K.merken_datei([], desk / "a.pdf")
    d = K.merken_datei(d, tmp_path / "fremd.txt")                   # außerhalb → nicht gemerkt
    assert d == [str((desk / "a.pdf").resolve())]
    (desk / "b.pdf").write_text("x")
    d = K.merken_datei(d, desk / "b.pdf")
    assert [x["name"] for x in K.zuletzt_dateien(d + ["/etc/passwd", str(desk / "weg.pdf")])] == ["b.pdf", "a.pdf"]


def test_einstellungen_verwerfen_kaputte_listen(tmp_path):
    (tmp_path / "einstellungen.json").write_text(json.dumps({"dateien": "C:/", "genutzt": [1, 2], "vollbild": False}))
    e = K.Einstellungen.laden(tmp_path)
    assert e.dateien == [] and e.genutzt == [] and e.vollbild is False


def test_desktop_suche_begrenzt_und_ohne_versteckte(tmp_path, monkeypatch):
    desk = tmp_path / "Desktop"
    (desk / "Angebote" / "2026").mkdir(parents=True)
    (desk / "Angebote" / "2026" / "Angebot 4711.pdf").write_text("x")
    (desk / "~$Angebot.docx").write_text("x")
    (desk / ".env").write_text("TOKEN=x")
    (desk / "node_modules").mkdir()
    (desk / "node_modules" / "angebot.js").write_text("x")
    monkeypatch.setattr(K, "DESKTOP", desk)
    namen = [t["name"] for t in K.desktop_suche("angebot", desk)]
    assert "Angebote" in namen and "Angebot 4711.pdf" in namen
    assert not any(n.startswith("~$") or n == ".env" or n == "angebot.js" for n in namen)
    assert K.desktop_suche("", desk) == [] and K.desktop_suche("x", tmp_path / "fremd") == []
    assert len(K.desktop_suche("a", desk, treffer=1)) == 1


def test_schnellzugriff_nur_bekannte_apps():
    s = K.schnellzugriff(["gibt-es-nicht", "github", "start"])
    ids = [a["id"] for a in s]
    assert ids[0] == "github" and "gibt-es-nicht" not in ids and "start" not in ids and len(ids) <= 8


def test_keine_externen_symbole_und_keine_cdns():
    """Keine Abrufe bei Google & Co. (Datenschutz): Symbole liegen in der App, Seiten laden keine fremden Skripte."""
    for a in K.APPS:
        assert not str(a.get("ico", "")).startswith("http"), a["id"]
    for f in WEB.glob("*.html"):
        t = f.read_text(encoding="utf-8")
        assert "https://" not in "".join(l for l in t.splitlines() if "src=" in l or "href=" in l), f.name
    for f in list(WEB.glob("*.css")) + list(WEB.glob("*.js")):
        t = f.read_text(encoding="utf-8")
        assert "fonts.googleapis" not in t and "@import url(http" not in t


def test_karte_lokal_ohne_netz(tmp_path):
    d = karte.laden_lokal(cache=tmp_path / "fehlt.json")
    assert d["quelle"] == "mitgeliefert" and d["knoten"]
    (tmp_path / "c.json").write_text(json.dumps({"knoten": [1], "kanten": [1], "cluster": [1]}))
    assert karte.laden_lokal(cache=tmp_path / "c.json")["quelle"] == "zwischengespeichert"
    (tmp_path / "kaputt.json").write_text("{")
    assert karte.laden_lokal(cache=tmp_path / "kaputt.json")["quelle"] == "mitgeliefert"


# ---------------------------------------------------------------- Updates nur aus dem eigenen Repository, mit Prüfsumme
def test_update_nur_eigenes_repo_und_pruefsumme(tmp_path, monkeypatch):
    from eps_homescreen import aktualisierung as U
    fremd = {"tag_name": "homescreen-v9.9.9", "assets": [{"name": U.ASSET, "browser_download_url": "https://evil.example/x.zip"}]}
    assert U.neueste([fremd]) is None
    rel = {"tag_name": "homescreen-v9.9.9", "assets": [{"name": U.ASSET, "browser_download_url": U.DOWNLOAD_PREFIX + "a/b.zip",
                                                        "digest": "sha256:" + "AB" * 32}]}
    assert U.neueste([rel])["sha256"] == "ab" * 32

    class Antwort:
        headers = {"Content-Length": "5"}
        def __init__(self): self.teile = [b"hallo", b""]
        def read(self, n): return self.teile.pop(0)
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(U.urllib.request, "urlopen", lambda *a, **k: Antwort())
    with pytest.raises(IOError):
        U.herunterladen("https://x", tmp_path / "u.zip", sha256="00" * 32)
    assert not (tmp_path / "u.zip").exists() and not (tmp_path / "u.part").exists()
    import hashlib
    ok = U.herunterladen("https://x", tmp_path / "u.zip", sha256=hashlib.sha256(b"hallo").hexdigest())
    assert ok.read_bytes() == b"hallo"


# ---------------------------------------------------------------- Brücke: jede Methode prüft ihre Eingaben selbst
class _Fenster:
    """Ersatz für das Hauptfenster: merkt sich, was die Brücke auslösen wollte."""
    def __init__(self, einst):
        self.einst, self.aufrufe = einst, []

    def __getattr__(self, name):
        return lambda *a, **k: self.aufrufe.append((name, a, k))


@pytest.fixture
def bruecke(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from eps_homescreen import app as A
    desk = tmp_path / "Desktop"
    (desk / "Ordner").mkdir(parents=True)
    monkeypatch.setattr(K, "DESKTOP", desk)
    monkeypatch.setattr(K, "DATEN", tmp_path / "daten")
    monkeypatch.setattr(K.Einstellungen, "speichern", lambda self, ordner=None: None)
    gestartet = []
    monkeypatch.setattr(A, "oeffne_mit_windows", lambda z: gestartet.append(z) or True)
    f = _Fenster(K.Einstellungen(dateien=[str(desk / "Ordner")], genutzt=["weclapp"]))
    b = A.Bruecke(f)
    return b, f, desk, gestartet


def test_bruecke_einstellungen_nur_erlaubte_schalter(bruecke):
    b, f, _, _ = bruecke
    assert b.setzeEinstellung("vollbild", False) and f.einst.vollbild is False
    for name in ("claude_breite", "dateien", "genutzt", "__class__", "zuletzt"):
        assert not b.setzeEinstellung(name, True)
    assert f.einst.dateien and f.einst.genutzt == ["weclapp"]


def test_bruecke_gibt_keine_verlaufsdaten_in_einstellungen_aus(bruecke):
    b, *_ = bruecke
    e = json.loads(b.einstellungen())
    assert set(e) == {"autostart", "vollbild", "claude_leiste", "auto_update", "version", "desktop"}


def test_bruecke_ordner_nur_unter_desktop(bruecke, tmp_path):
    b, _, desk, gestartet = bruecke
    assert json.loads(b.liste(str(desk)))[0]["name"] == "Ordner"
    assert "fehler" in json.loads(b.liste(str(tmp_path)))
    assert "fehler" in json.loads(b.liste(str(desk / ".." )))
    b.explorer(str(tmp_path))
    b.explorer(str(desk / "gibt-es-nicht"))
    assert gestartet == []
    b.explorer(str(desk / "Ordner"))
    assert gestartet == [str((desk / "Ordner").resolve())]


def test_bruecke_webseiten_nur_erlaubte_ziele(bruecke):
    b, f, _, _ = bruecke
    b.oeffneSeite("https://evil.example/x.pdf", "x")
    b.oeffneSeite("http://www.eps-germany.de/x.pdf", "x")
    b.oeffneSeite("https://www.eps-germany.de.evil.example/x", "x")
    b.oeffneUrl("https://github.com/Fremd/x")
    b.oeffneUrl("https://evil.example/https://github.com/EntonJan/")
    assert f.aufrufe == []
    b.oeffneSeite("https://www.eps-germany.de/a.pdf", "A")
    b.oeffneUrl("https://github.com/EntonJan/Datenblatt-Converter/releases")
    assert [a[0] for a in f.aufrufe] == ["web_reiter", "web_reiter"]


def test_bruecke_startdaten_und_fehler_als_json(bruecke, monkeypatch):
    b, _, desk, _ = bruecke
    d = json.loads(b.startDaten())
    assert d["zuletzt"][0]["name"] == "Ordner" and d["schnell"][0]["id"] == "weclapp"
    monkeypatch.setattr(K, "schnellzugriff", lambda *a: 1 / 0)
    assert "fehler" in json.loads(b.startDaten())          # Fehler kommt als JSON, die Seite hängt nicht


def test_bruecke_dateisuche_liefert_letzte_anfrage(bruecke):
    b, _, desk, _ = bruecke
    (desk / "Angebot.pdf").write_text("x")
    erg = []
    from PySide6.QtCore import Qt
    b.suchErgebnis.connect(lambda nr, j: erg.append((nr, json.loads(j))), Qt.ConnectionType.DirectConnection)
    b.sucheDateien("1", "angebot")
    import time
    for _ in range(50):
        if erg:
            break
        time.sleep(0.05)
    assert erg and erg[-1][0] == "1" and erg[-1][1]["treffer"][0]["name"] == "Angebot.pdf"


def test_nur_eigene_html_dateien_im_homescreen(tmp_path, monkeypatch):
    desk = tmp_path / "Desktop"
    arbeit = desk / "Berichtsheft" / "Arbeiten-ausserhalb-der-Berichtshefte"
    arbeit.mkdir(parents=True)
    (arbeit / "uebersicht.html").write_text("x")
    (desk / "anhang.html").write_text("x")
    (desk / "Berichtsheft" / "Berichtsheft-Assistent.html").write_text("x")
    monkeypatch.setattr(K, "DESKTOP", desk)
    monkeypatch.setattr(K, "ARBEIT", arbeit)
    monkeypatch.setattr(K, "APPS", [{"id": "a", "art": "datei", "ziel": str(desk / "Berichtsheft" / "Berichtsheft-Assistent.html")}])
    assert K.vertraute_html(arbeit / "uebersicht.html")
    assert K.vertraute_html(desk / "Berichtsheft" / "Berichtsheft-Assistent.html")
    assert not K.vertraute_html(desk / "anhang.html")
    assert not K.vertraute_html(arbeit / "bild.png")
    assert not K.vertraute_html(tmp_path / "fremd.html")


def test_bruecke_verlauf_loeschen(bruecke):
    b, f, _, _ = bruecke
    b.verlaufLeeren()
    assert f.einst.dateien == [] and f.einst.genutzt == []


def test_schulhefter_nur_auf_der_startseite():
    from eps_homescreen import konfig as K
    h = K.app("hefter")
    assert h["art"] == "web" and S.https_url(h["ziel"], S.VERTRAUT) and h["dock"] is False
    assert "hefter" not in [a["id"] for a in K.dock_apps([]) if a.get("dock", True) is not False]
    assert 'ruf("oeffneApp", "hefter")' in (WEB / "start.html").read_text(encoding="utf-8")
