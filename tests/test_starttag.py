"""Weclapp-Start-Checkliste: Stand speichern, rot ↔ grün umschalten, Erkennung, Liste aus dem Repo."""
import json
from pathlib import Path
from types import SimpleNamespace

from eps_produktsuche import starttag as ST

ROOT = Path(__file__).resolve().parents[1]


def _app(adresse="", datenquelle="shop"):
    return SimpleNamespace(einstellungen=SimpleNamespace(weclapp_adresse=adresse, datenquelle=datenquelle))


def _p():
    return {x.id: x for x in ST.PUNKTE}


def test_standard_und_zaehlen(tmp_path):
    st = ST.Stand(tmp_path / ST.DATEI)
    ok, n = st.zaehlen(_app())
    assert ok == sum(1 for p in ST.PUNKTE if p.standard) and n == len(ST.PUNKTE)


def test_umschalten_in_beide_richtungen_und_speichern(tmp_path):
    st, p, app = ST.Stand(tmp_path / ST.DATEI), _p(), _app()
    assert not st.gruen(p["k-vk"], app)
    assert st.umschalten(p["k-vk"], app) is True and st.gruen(p["k-vk"], app)
    assert st.umschalten(p["k-vk"], app) is False and not st.gruen(p["k-vk"], app)
    assert st.gruen(p["v-paket"], app)                                   # Standard grün …
    st.umschalten(p["v-paket"], app)                                     # … lässt sich auf rot setzen
    neu = ST.Stand(tmp_path / ST.DATEI)                                  # nach Neustart noch da
    assert not neu.gruen(p["v-paket"], app) and not neu.gruen(p["k-vk"], app)
    neu.setzen("v-paket", None)
    assert ST.Stand(tmp_path / ST.DATEI).gruen(p["v-paket"], app)


def test_altes_format_bleibt_gueltig(tmp_path):
    (tmp_path / ST.DATEI).write_text(json.dumps({"erledigt": {"t6": True, "paket": True}}), encoding="utf-8")
    st = ST.Stand(tmp_path / ST.DATEI)
    assert st.gruen(_p()["t6"], _app()) and st.erledigt == {"t6": True, "paket": True}


def test_automatisch_erkannt_und_von_hand_ueberstimmbar(tmp_path, monkeypatch):
    from eps_produktsuche import zugang
    st, p = ST.Stand(tmp_path / ST.DATEI), _p()
    monkeypatch.setattr(zugang, "laden", lambda adresse: "geheim" if adresse == "https://eps.weclapp.com" else "")
    assert not st.gruen(p["t5"], _app("demo"))
    assert st.gruen(p["t5"], _app("https://eps.weclapp.com"))
    assert st.gruen(p["d2"], _app(datenquelle="weclapp")) and not st.gruen(p["d2"], _app())
    st.umschalten(p["d2"], _app(datenquelle="weclapp"))                  # erkannt, aber von Hand auf rot
    assert not st.gruen(p["d2"], _app(datenquelle="weclapp"))


def test_alles_gruen(tmp_path):
    st, app = ST.Stand(tmp_path / ST.DATEI), _app()
    for x in ST.PUNKTE:
        if not st.gruen(x, app):
            st.umschalten(x, app)
    ok, n = st.zaehlen(app)
    assert ok == n


def test_repo_datei_entspricht_eingebauter_liste():
    d = json.loads((ROOT / "checkliste" / "weclapp-start.json").read_text(encoding="utf-8"))
    assert ST.aus_json(d) == ST.PUNKTE


def test_liste_laden_und_kaputte_datei(tmp_path):
    assert ST.liste_laden(tmp_path) == ST.PUNKTE                          # nichts gespeichert → eingebaut
    eigene = ST.als_json([ST.Punkt("x", "G", "Titel", "", "Enton", True)])
    (tmp_path / ST.LISTE_DATEI).write_text(json.dumps(eigene), encoding="utf-8")
    assert [p.id for p in ST.liste_laden(tmp_path)] == ["x"]
    for kaputt in ({"format": 2, "punkte": []}, {"format": 1, "punkte": [{"id": "a", "titel": "A"}, {"id": "a", "titel": "B"}]},
                   {"format": 1}, []):
        assert ST.aus_json(kaputt) is None
    (tmp_path / ST.LISTE_DATEI).write_text("{kaputt", encoding="utf-8")
    assert ST.liste_laden(tmp_path) == ST.PUNKTE


def test_liste_holen_offline(tmp_path, monkeypatch):
    def fehler(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(ST.urllib.request, "urlopen", fehler)
    assert ST.liste_holen(tmp_path, timeout=0.1) is None and not (tmp_path / ST.LISTE_DATEI).exists()
