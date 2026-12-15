"""EPS-Produktsuche (eigenes Programm): Shop-Texte lesen, Seiten auswerten, Anfragen bewerten."""
import json
from pathlib import Path
import pytest

from eps_produktsuche import shop as S, suche as Q
from eps_produktsuche.shop import Geraet

SERIENSEITE = """<html><body><h1>E/PSI 10000 4U Labornetzgerät 30-1920 kW</h1>
<div class="cat_desc">Die Geräte bieten standardmäßig die Möglichkeit der Parallelschaltung im Share-Bus-Betrieb sowie eine
echte Master-Slave-Verbindung. Über diese Betriebsart lassen sich bis zu 64 Geräte zu einem System verbinden.
Eine Reihenschaltung ist ebenfalls möglich bei Anhebung der DC Minus- oder Pluspole gegenüber PE.</div>
<div class="pagination_bar clearfix"><div class="pagination pagination-sm pull-left"><span class="small">Zeige <strong>1</strong> bis
<strong>2</strong> (von insgesamt <strong>2</strong> Artikeln)</span></div></div>
<div class="row"><div class="listingrow col-xs-12"><div class="panel-body row">
<div class="lr_content mb col-xs-8 col-sm-5"><div class="lr_title mb"><strong>E/PSI 10060-1000 4U Labornetzgerät</strong></div>
<div class="lr_desc mb"> <span><strong>Bestellnr.:</strong> 200360<br></span> <span><strong>Spannung:</strong>&nbsp; 0-60 VDC <br> </span>
<span><strong>Strom:</strong>&nbsp; 0-1000 A <br> </span> <span> <strong>Ausgangsleistung:</strong>&nbsp;30000 W<br> </span>
<span> <strong>Bauart:</strong>&nbsp;19 Zoll<br> </span> <span> <strong>Betriebseigenschaft:</strong>&nbsp;Unidirektional<br> </span> </div>
</div><a href="/shop/media/products/a200360_0.pdf?MODsid=abc123"><button>Datenblatt (PDF)</button></a></div></div>
<div class="listingrow col-xs-12"><div class="panel-body row">
<div class="lr_content mb col-xs-8 col-sm-5"><div class="lr_title mb"><strong>E/PSI 11000-80 4U Labornetzgerät</strong></div>
<div class="lr_desc mb"> <span><strong>Bestellnr.:</strong> 200367<br></span> <span><strong>Spannung:</strong>&nbsp; 0-1000 VDC <br> </span>
<span><strong>Strom:</strong>&nbsp; 0-80 A <br> </span> <span> <strong>Ausgangsleistung:</strong>&nbsp;30 kW/18 kW derating<br> </span>
<span> <strong>Bauart:</strong>&nbsp;19 Zoll<br> </span></div></div></div></div></div></body></html>"""

URL = "https://www.eps-germany.de/shop/AC-DC/E-PSI-10000-4U-Labornetzgeraet-30-1920-kW:::1_500.html?MODsid=abc123"


def test_serienseite_lesen():
    serie = S.serie_lesen(SERIENSEITE, URL)
    assert serie.titel == "E/PSI 10000 4U Labornetzgerät 30-1920 kW" and serie.geraetetyp == "AC/DC"
    assert serie.parallel and serie.parallel_max == 64 and serie.reihe
    assert "MODsid" not in serie.url
    g = S.geraete_lesen(SERIENSEITE, serie)
    assert [x.bestellnummer for x in g] == ["200360", "200367"]
    a = g[0]
    assert (a.umax, a.imax, a.pmax, a.ac) == (60, 1000, 30000, False)
    assert a.pdf_url == "https://www.eps-germany.de/shop/media/products/a200360_0.pdf"
    assert g[1].pmax == 30000 and g[1].spannung == "0-1000 VDC"


@pytest.mark.parametrize("text,basis,erwartet", [
    ("0-750 VDC", "V", 750), ("5-1000 VDC", "V", 1000), ("0-42 VDC / 0-42 VDC / 3-6 VDC", "V", 42),
    ("0-1000 A", "A", 1000), ("0-170 A / +-170 A / +-170 A", "A", 170), ("2x +-200A", "A", 200), ("+- 1000 A", "A", 1000),
    ("156A/Ph", "A", 156), ("8,7A", "A", 8.7), ("2.17A", "A", 2.17), ("1,45", "A", 1.45), ("4,3Arms/ph(500V L-L)", "A", 4.3),
    ("3Aeff/8App@0-150V / 1.5Aeff/4Ap@150-300V", "A", 3), ("200A/100A (150/300V) / 250A/125A (120/240V)", "A", 250),
    ("30kW / 18kW derating", "W", 30000), ("1500W/1200W derating", "W", 1500), ("10 kW/ 6kW derating", "W", 10000),
    ("2x160W+1x12W", "W", 160), ("10000 VA (cos f_0.8)", "W", 10000), ("265 kVA", "W", 265000),
    ("2000Wpeak/1500W@21°C", "W", 2000), ("3600W/3600VA cos.1.0", "W", 3600), ("0-30000W", "W", 30000),
])
def test_werte(text, basis, erwartet):
    assert S.maximum(text, basis) == pytest.approx(erwartet)


def test_kurzzeitleistung_ignoriert():
    g = Geraet("400000", "EPS/ACS 0400-PS", geraetetyp="AC/AC", spannung="0-300 VAC / 0-425 VDC",
               strom="3Aeff/8App@0-150V", leistung="400 VA, 500 VA 1 min")
    S.auswerten(g)
    assert g.pmax == 400


@pytest.mark.parametrize("text,fest,bereiche", [
    ("200/115 VAC 3ph.+N", [115, 200], []),
    ("3x 400V AC (L-L)", [400], []),
    ("1-150V AC (L-N),3ph.+PE / 1-300V AC (L-N),3ph.+PE", [], [[1, 150], [1, 300]]),
    ("120VAC (100-120V) +-3% se", [120], [[100, 120]]),
    ("200/220/230/240 VAC", [200, 220, 230, 240], []),
    ("1ph. 125VAC+-25A,250VAC+- / Remote: 2-150 V, 3-300 V", [125, 250], [[2, 150], [3, 300]]),
])
def test_ac_spannungen(text, fest, bereiche):
    _, _, f, b = S.spannung_lesen(text, True)
    assert f == fest and b == bereiche


@pytest.mark.parametrize("name,erwartet", [
    ("EPS/ELR 10080-510 3U Elektronische Last mit Netzrückspeisung", (80, 510, None)),
    ("EPS/ELR 12000-40 4U Elektronische Last", (2000, 40, None)),
    ("EPS/EL 9750-40 B Elektronische Last", (750, 40, None)),
    ("EPS/EL 3200-25 B Elektronische Last", (200, 25, None)),
    ("EPS/PUL 10360-480 6U Elektronische Last", (360, 480, None)),
    ("EPS/TSDCR 06003000200 Regeneratives DC Lastsystem", (300, 200, 60000)),
    ("EPS/HC 50010-5000-WC DC Stromquelle", (None, None, None)),
])
def test_aus_typbezeichnung(name, erwartet):
    assert S.aus_typbezeichnung(name) == erwartet


def last(name, nr, leistung, bidir=False, typ="Elektronische Last"):
    g = Geraet(nr, name, geraetetyp=typ, leistung=leistung, bidirektional=bidir, parallel=True, parallel_max=64)
    S.auswerten(g)
    return g


def quelle(name, nr, u, i, p, typ="AC/DC", parallel=False, pmax=None, reihe=False):
    g = Geraet(nr, name, geraetetyp=typ, spannung=u, strom=i, leistung=p, parallel=parallel, parallel_max=pmax, reihe=reihe)
    S.auswerten(g)
    return g


def katalog():
    return [
        quelle("E/PSI 10060-1000 4U", "200360", "0-60 VDC", "0-1000 A", "30000 W", parallel=True, pmax=64, reihe=True),
        quelle("E/PSI 10080-1000 4U", "200361", "0-80 VDC", "0-1000 A", "30000 W", parallel=True, pmax=64),
        quelle("EPS/HC 40030-1000-WC DC Stromquelle", "202307", "0-30 VDC", "0-1000 A", "30000 W"),
        quelle("EPS/HC 40030-1200-M DC Stromquelle", "200961", "0-30 VDC", "0-1200 A", "36000 W"),
        quelle("EPS/HC 40030-600-M DC Stromquelle", "200960", "0-30 VDC", "0-600 A", "18000 W"),
        quelle("E/PSI 10060-510 3U", "200252", "0-60 VDC", "0-510 A", "15kW/ 9kW derating", parallel=True, pmax=64),
        quelle("EPS/HC 50030-2000 DC Stromquelle", "200709", "0-30 VDC", "0-2000 A", "60000 W"),
        quelle("EPS/HC 40024-1000-M DC Stromquelle", "200957", "0-24 VDC", "0-1000 A", "24000 W"),
        last("EPS/ELR 10080-1000 4U Elektronische Last mit Netzrückspeisung", "300311", "0-30000W"),
        quelle("E/PSB 10060-1000 4U Bidirektionales DC-Netzgerät", "200300", "0-60 VDC", "0-1000 A", "30kW / 18kW derating"),
        quelle("EPS/FC 1000-UE AC/AC Frequenzwandler", "400272", "230 VAC", "4,35A", "1000 VA", typ="AC/AC"),
        quelle("EPS/FTP 6000-AE-19 AC/AC Frequenzwandler", "400231", "400/230 VAC 3ph+N", "8,7A", "6000 VA", typ="AC/AC"),
        quelle("EPS/CTP 3000-48-400 Sinus-Wechselrichter", "600144", "3x 400V AC (L-L)", "4,3A", "3000 VA", typ="DC/AC"),
    ]


def test_beispiel_stromquelle_30v_1ka_30kw():
    alle = katalog()
    alle[-4].bidirektional = True
    t = Q.suchen(alle, Q.anfrage_lesen("Stromquelle 0-30V 1kA 30kW"))
    namen = [x.g.name for x in t]
    assert namen[0] == "EPS/HC 40030-1000-WC DC Stromquelle" and t[0].kategorie == Q.PASST
    assert t[1].g.name == "EPS/HC 40030-1200-M DC Stromquelle" and t[1].kategorie == Q.PASST
    assert "EPS/ELR 10080-1000 4U Elektronische Last mit Netzrückspeisung" not in namen   # Quelle → keine reine Last
    assert "EPS/HC 40030-600-M DC Stromquelle" not in namen          # 600 A, keine Parallelschaltung laut Shop
    par = next(x for x in t if x.g.name == "E/PSI 10060-510 3U")
    assert par.kategorie == Q.PARALLEL and par.anzahl == 2
    assert "EPS/HC 40024-1000-M DC Stromquelle" not in namen         # 24 V = 20 % zu wenig
    t = Q.suchen(alle, Q.anfrage_lesen("Stromquelle 0-26V 1kA"))
    assert next(x for x in t if x.g.name == "EPS/HC 40024-1000-M DC Stromquelle").kategorie == Q.KNAPP_DARUNTER
    assert namen.index("E/PSI 10060-1000 4U") < namen.index("EPS/HC 50030-2000 DC Stromquelle")


def test_last_inkl_bidirektional():
    alle = katalog()
    alle[9].bidirektional = True
    t = Q.suchen(alle, Q.anfrage_lesen("E-Last 60V 500A"))
    namen = [x.g.name for x in t]
    assert "EPS/ELR 10080-1000 4U Elektronische Last mit Netzrückspeisung" in namen
    assert "E/PSB 10060-1000 4U Bidirektionales DC-Netzgerät" in namen
    assert "E/PSI 10060-1000 4U" not in namen
    elr = next(x for x in t if x.g.bestellnummer == "300311")
    assert "U, I aus Typbezeichnung" in elr.hinweis


def test_ac_festspannung():
    alle = katalog()
    assert [x.g.bestellnummer for x in Q.suchen(alle, Q.anfrage_lesen("230VAC 1kVA"))] == ["400272", "400231"]
    assert [x.g.bestellnummer for x in Q.suchen(alle, Q.anfrage_lesen("400 VAC 3kVA"))] == ["600144", "400231"]
    assert Q.suchen(alle, Q.anfrage_lesen("115VAC 1kVA")) == []
    assert [x.g.bestellnummer for x in Q.suchen(alle, Q.anfrage_lesen("Wechselrichter 400V 3kW"))] == ["600144"]


def test_anfrage_varianten():
    a = Q.anfrage_lesen("DC/DC 48VDC 20,5A 1,5 kW")
    assert (a.spannung, a.strom, a.leistung, a.geraetetyp, a.ausgang) == (48, 20.5, 1500, "DC/DC", "DC")
    assert Q.anfrage_lesen("Netzgerät 30 kVA").leistung == 30000
    a = Q.anfrage_lesen("Last 500V 100A")
    assert a.last and a.leistung_bedarf == 50000


def test_textsuche_und_max_parallel():
    alle = katalog()
    assert [g.bestellnummer for g in Q.textsuche(alle, "hc 40030")] == ["202307", "200961", "200960"]
    assert [g.bestellnummer for g in Q.textsuche(alle, "200361")] == ["200361"]
    t = Q.suchen(alle, Q.anfrage_lesen("Stromquelle 60V 2000A"))          # P = 120 kW
    assert {x.g.bestellnummer: x.anzahl for x in t if x.kategorie == Q.PARALLEL} == {"200360": 4, "200361": 4, "200252": 8}
    t = Q.suchen(alle, Q.anfrage_lesen("Stromquelle 60V 2000A"), max_parallel=4)
    assert {x.g.bestellnummer for x in t if x.kategorie == Q.PARALLEL} == {"200360", "200361"}


def test_empfehlung():
    alle = katalog()
    a = Q.anfrage_lesen("Stromquelle 0-30V 1kA 30kW")
    t = [x for x in Q.suchen(alle, a) if x.g.name == "E/PSI 10060-510 3U"]
    t[0].g.pdf_url = "https://www.eps-germany.de/shop/media/products/a200252_0.pdf"
    de = Q.empfehlung(t, a)
    assert de.startswith("Für Ihre Anforderung (30 V, 1000 A, 30 kW) empfehlen wir:")
    assert "E/PSI 10060-510 3U (Best.-Nr. 200252): 0-60 VDC / 0-510 A / 15kW/ 9kW derating – 2 Geräte parallel (gesamt 1020 A, 30 kW)" in de
    assert "Datenblatt: https://www.eps-germany.de/shop/media/products/a200252_0.pdf" in de
    assert "2 units in parallel" in Q.empfehlung(t, a, "en")


def test_cache(tmp_path):
    alle = katalog()
    S.speichern(alle, tmp_path / "d.json")
    zurueck, stand = S.laden(tmp_path / "d.json")
    assert len(zurueck) == len(alle) and zurueck[0].umax == 60 and stand and not S.veraltet(stand)
    assert S.laden(tmp_path / "fehlt.json") == ([], "")
    assert S.veraltet("2020-01-01T10:00")


def test_einlesen_mit_attrappe():
    start = ('<a href="https://www.eps-germany.de/shop/AC-DC:::1.html?MODsid=x">AC/DC</a>'
             '<a href="https://www.eps-germany.de/shop/AC-DC/E-PSI-10000-4U-Labornetzgeraet-30-1920-kW:::1_500.html?MODsid=x">S</a>')
    seiten = {S.BASIS: start, "https://www.eps-germany.de/shop/AC-DC:::1.html": start,
              "https://www.eps-germany.de/shop/AC-DC/E-PSI-10000-4U-Labornetzgeraet-30-1920-kW:::1_500.html": SERIENSEITE}

    class Attrappe(S.Leser):
        def holen(self, url):
            return seiten[url]
    meldungen = []
    g = S.einlesen(Attrappe(pause=0), lambda *a: meldungen.append(a))
    assert len(g) == 2 and meldungen[-1][0] == "fertig"


ECHTE_LAST = """<h1 class="well well-sm b #C39FAC">EPS/ELR 10000 3U Elektronische Last Netzrückspeisung 5-15kW</h1>
<div class="listingrow col-xs-12">
<div class="lr_content mb col-xs-8 col-sm-5">
<div class="lr_title mb"> <strong>EPS/ELR 10080-510 3U Elektronische Last mit Netzrückspeisung</strong></div>
<div class="lr_desc mb">
<span><strong>Bestellnr.:</strong> 300297<br></span>
<span>
<strong>Eingangsleistung:</strong>&nbsp;0-15000W<br>
</span>
<span>
<strong>Bauart:</strong>&nbsp;19 Zoll<br>
</span>
<span>
<strong>Betriebseigenschaft:</strong>&nbsp;Unidirektional<br>
</span>

</div>
</div>
<div id="prod_desc3764" class="panel-collapse collapse in" role="tabpanel" aria-labelledby="acc1">
<div class="panel-body">
<div itemprop="description">Konstant I-, U-, P- und R-Betrieb<br/>Lastgleichspannung: 0 V bis 80V<br/>Lastgleichstrom: 0,01 A bis 510A<br/>Lastleistung: 0-15000W<br/>Widerstand:0,02-25 Ohm<br/>Netzspannung: 380V/400V/480V AC +-10% 3ph., <br/>Share Bus für Parallelschaltung<br/></div>
<br/>
<a href="/shop/media/products/a300297_0.pdf" target="_blank">
<button>Datenblatt (PDF)</button>
</a>
</div></div>
<div class="listingbox col-xs-6 col-sm-4"><div class="lb_title mb"><a href="x"><strong>EPS/ELR CAL Kalibrierung mit Protokoll</strong></a></div></div>
"""


def test_echte_lastseite():
    serie = S.serie_lesen(ECHTE_LAST, "https://www.eps-germany.de/shop/E-Last/EPS-ELR-10000-3U-Elektronische-Last-Netzrueckspeisung-5-15kW:::76_504.html")
    assert serie.geraetetyp == "Elektronische Last" and not serie.parallel
    g = S.geraete_lesen(ECHTE_LAST, serie)
    assert len(g) == 1
    e = g[0]
    assert (e.bestellnummer, e.umax, e.imax, e.pmax, e.aus_name) == ("300297", 80, 510, 15000, "")
    assert e.spannung == "0 V bis 80V" and e.strom == "0,01 A bis 510A" and e.parallel
    assert e.pdf_url == "https://www.eps-germany.de/shop/media/products/a300297_0.pdf"


def test_kleiner_groesser_zeichen_bleiben_erhalten():
    seite = ('<h1>EPS/B AC/AC</h1><div class="listingrow"><div class="lr_title mb"><strong>EPS/BB1.5-SSR-AU</strong></div>'
             '<div class="lr_desc mb"><span><strong>Bestellnr.:</strong> 400040<br></span>'
             '<span><strong>Strom:</strong>&nbsp;10Aeff/15App@<150V / 5Aeff/7.5App@>150V<br></span></div></div>')
    g = S.geraete_lesen(seite, S.serie_lesen(seite, "https://www.eps-germany.de/shop/AC-AC/x:::22_577.html"))
    assert g[0].strom == "10Aeff/15App@<150V / 5Aeff/7.5App@>150V"


# ------------------------------------------------------------------ Kunden-/Fremddatenblatt (v1.1.0)
import os
from pathlib import Path

BEISPIELE = Path(os.environ.get("EPS_BEISPIELE", "/nicht/vorhanden"))


def test_angegebene_leistung_gilt_autoranging():
    a = Q.anfrage_lesen("60V 1000A 30kW")
    assert a.leistung_bedarf == 30000                      # nicht 60 kW
    t = Q.suchen(katalog(), a)
    assert t[0].g.bestellnummer == "200360" and t[0].kategorie == Q.PASST
    assert Q.anfrage_lesen("Ladegeräte 230VAC 1kW").geraetetyp == "Ladegeräte"


def test_ohne_leistung_autoranging_nicht_ausschliessen():
    """Ohne Leistungsangabe ist U × I nur eine Annahme – leistungsgeführte Geräte (EA, Autoranging) bleiben Treffer."""
    g = Geraet(bestellnummer="X1", name="E/PSI 10080-1000 4U", serie="E/PSI 10000", geraetetyp="AC/DC",
               umin=0, umax=80, imax=1000, pmax=30000)
    t = Q.suchen([g], Q.anfrage_lesen("Netzgerät 80V 1000A"))
    assert t and t[0].kategorie == Q.LEISTUNGSBEGRENZT
    assert "bei 80 V max. 375 A" in t[0].hinweis and "bei 1000 A max. 30 V" in t[0].hinweis
    assert not Q.suchen([g], Q.anfrage_lesen("Netzgerät 80V 1000A 80kW"))      # angegebene Leistung gilt weiter
    gross = Geraet(bestellnummer="X2", name="groß", serie="Y", geraetetyp="AC/DC", umin=0, umax=1500, imax=1000, pmax=650000)
    # gleiche Stufe wie „größer“; das passende Autoranging-Gerät steht vor dem stark überdimensionierten
    assert [x.g.bestellnummer for x in Q.suchen([gross, g], Q.anfrage_lesen("Netzgerät 80V 1000A"))] == ["X1", "X2"]


def test_autoranging_schalter_und_gleichzeitig():
    """Schalter „Autoranging zulassen“ aus bzw. „Spannung und Strom gleichzeitig“ im Text: P = U × I ist Pflicht."""
    ea = Geraet(bestellnummer="X1", name="E/PSI 10080-1000 4U", serie="E/PSI", geraetetyp="AC/DC",
                umin=0, umax=80, imax=1000, pmax=30000)
    voll = Geraet(bestellnummer="X2", name="EPS/HC 50080-1000", serie="EPS/HC", geraetetyp="AC/DC",
                  umin=0, umax=80, imax=1000, pmax=80000)
    a = Q.anfrage_lesen("Netzgerät 80V 1000A")
    assert [t.g.bestellnummer for t in Q.suchen([ea, voll], a)] == ["X2", "X1"]
    assert [t.g.bestellnummer for t in Q.suchen([ea, voll], a, autoranging=False)] == ["X2"]
    assert not a.gleichzeitig                                       # Schalter ändert die Anfrage selbst nicht
    for text in ("Netzgerät 80V 1000A, Spannung und Strom gleichzeitig benötigt", "80V 1000A kein Autoranging",
                 "Strom und Spannung gleichzeitig: 80 V, 1000 A", "80 V / 1000 A gleichzeitig",
                 "power supply 80V 1000A, voltage and current at the same time", "0-80 V und 0-1000 A gleichzeitig"):
        g = Q.anfrage_lesen(text)
        assert g.gleichzeitig, text
        assert [t.g.bestellnummer for t in Q.suchen([ea, voll], g)] == ["X2"], text
        assert any("(gleichzeitig)" in c for c in g.erkannt), text
        assert not Q.rueckfrage_noetig(Q.suchen([ea, voll], g), g)
    for text in ("Bitte gleichzeitig eine Kalibrierung anbieten, 80V 1000A", "80V 1000A Autoranging ok",
                 "Spannung und Strom bitte nicht gleichzeitig, 80V 1000A", "mit oder ohne Autoranging, 80V 1000A",
                 "voltage and current not at the same time 80V 1000A"):
        assert not Q.anfrage_lesen(text).gleichzeitig, text
    g = Q.gleichzeitig_setzen(Q.anfrage_lesen("80V 1000A"))
    assert g.gleichzeitig and "P = U × I = 80 kW (gleichzeitig)" in g.erkannt


def test_rueckfrage_und_varianten():
    ea = Geraet(bestellnummer="200301", name="E/PSB 10080-1000 4U", serie="E/PSB 10000", geraetetyp="AC/DC",
                spannung="0-80 V", strom="0-1000 A", leistung="30 kW", umin=0, umax=80, imax=1000, pmax=30000)
    hc = Geraet(bestellnummer="201999", name="EPS/HC 50080-1000", serie="EPS/HC", geraetetyp="AC/DC",
                umin=0, umax=80, imax=1000, pmax=80000)
    a = Q.anfrage_lesen("Netzgerät 0-80V 0-1000A")
    tr = Q.suchen([ea, hc], a)
    assert Q.rueckfrage_noetig(tr, a)
    assert not Q.rueckfrage_noetig(Q.suchen([ea, hc], Q.anfrage_lesen("80V 1000A 30kW")), Q.anfrage_lesen("80V 1000A 30kW"))
    assert not Q.rueckfrage_noetig(Q.suchen([hc], a), a)        # nur Geräte mit voller Leistung → keine Rückfrage
    r = Q.rueckfrage(tr, a)
    assert "80 V und 1000 A gleichzeitig" in r and "80 kW" in r and "1000 A bei bis zu 30 V" in r and "80 V bei bis zu 375 A" in r
    assert "at the same time" in Q.rueckfrage(tr, a, "en")
    v = Q.varianten(tr, a)
    assert "Variante A" in v and "200301" in v and "Variante B" in v and "201999" in v
    assert "nicht beides gleichzeitig" in v
    nur_a = Q.varianten(Q.suchen([ea], a), a)
    assert "Variante B" not in nur_a and "auf Anfrage" in nur_a
    assert "nicht beides gleichzeitig" in Q.empfehlung(Q.suchen([ea], a), a)    # auch in der normalen Empfehlung


def test_hilfsfunktionen_datenblatt():
    from eps_produktsuche import datenblatt as D
    assert D._tausender("max. 10.000 A bzw. 2 x 5000 A") == "max. 10000 A bzw. 2 x 5000 A"
    assert D._tausender("2.17 A") == "2.17 A"
    assert D._strangspannung("3/N/PE AC 420/242 V") == 242
    assert D._strangspannung("400/230 VAC 3ph+N") == 230
    assert D._strangspannung("200/220/230/240 VAC") is None
    fg = D.Fremdgeraet("x.pdf", umax=80, imax=360, pmax=15000, geraetetyp=["AC/DC", "Elektronische Last"])
    assert fg.anfrage() == "Last 80V 360A 15kW"
    fg = D.Fremdgeraet("x.pdf", umax=115, imax=8.7, pmax=3000, ac=True, geraetetyp=["AC/AC"])
    assert fg.anfrage() == "AC/AC 115VAC 8,7A 3kW"


def test_empfehlung_als_alternative():
    t = Q.suchen(katalog(), Q.anfrage_lesen("Stromquelle 0-30V 1kA 30kW"))[:1]
    txt = Q.empfehlung(t, Q.anfrage_lesen("Stromquelle 0-30V 1kA 30kW"), alternative_zu="Delta SM 30-1000")
    assert txt.startswith("Als Alternative zu Delta SM 30-1000 (30 V, 1000 A, 30 kW) empfehlen wir:")


@pytest.mark.skipif(not BEISPIELE.exists(), reason="Beispiel-PDFs fehlen")
def test_fremddatenblatt_ftp3k(tmp_path, monkeypatch):
    monkeypatch.setenv("EPS_CONVERTER_HOME", str(tmp_path))
    from eps_produktsuche import datenblatt as D
    p = next(BEISPIELE.glob("Absopulse/*FTP3K*.pdf"))
    mods, hat_text = D.modelle(p)
    assert hat_text and not mods
    fg = D.lesen(p)
    assert (fg.umax, fg.imax, fg.pmax, fg.ac, fg.geraetetyp) == (115, 8.7, 3000, True, ["AC/AC"])
    assert fg.anfrage() == "AC/AC 115VAC 8,7A 3kW"


@pytest.mark.skipif(not BEISPIELE.exists(), reason="Beispiel-PDFs fehlen")
def test_fremddatenblatt_serie_mit_modell():
    from eps_produktsuche import datenblatt as D
    p = next(BEISPIELE.glob("EA-Tektronix/*.pdf"))
    mods, _ = D.modelle(p)
    m = next(x for x in mods if "9080-360" in x.label)
    fg = D.lesen(p, m)
    assert (fg.umax, fg.imax, fg.pmax) == (80, 360, 15000) and "Elektronische Last" in fg.geraetetyp


@pytest.mark.skipif(not BEISPIELE.exists(), reason="Beispiel-PDFs fehlen")
def test_fremddatenblatt_drehstrom_und_tausender():
    from eps_produktsuche import datenblatt as D
    fg = D.lesen(next(BEISPIELE.glob("Gustav Klein/Datenblatt TS-AC-5446-120.pdf")))
    assert fg.umax == 242 and fg.imax == 165.1 and 119000 < fg.pmax < 121000
    fg = D.lesen(next(BEISPIELE.glob("Plating Electronics/*pe5910*.pdf")),
                 next(m for m in D.modelle(next(BEISPIELE.glob("Plating Electronics/*pe5910*.pdf")))[0] if m.label == "unipolar"))
    assert fg.imax == 10000 and fg.pmax == 200000


def test_unplausible_shopdaten_markiert():
    g = quelle("EPS/FTP 3000-UM-19-CT-OF", "400232", "115 VAC", "8,7A", "3000 VA", typ="AC/AC")
    t = Q.bewerten(g, Q.anfrage_lesen("115VAC 3kVA"))
    assert "Shopdaten unplausibel" in t.hinweis
    assert not Q.unplausibel(quelle("EPS/FTP 3000-UM-19", "400227", "200/115 VAC 3ph+N", "8,7A", "3000 VA", typ="AC/AC"))


# ------------------------------------------------------------------ allgemeine Erkennung (v1.1.1)
ARGOS_AEHNLICH = """XYZ 1200
Hochleistungs-Netzgeräteserie
Merkmale
 1200W Dauerausgangsleistung
U-Aus (V ) 0-30 0-40 0-60 0-100 0-160 0-200
DC
I-Aus (A ) 0-40 0-30 0-20 0-12 0-7,5 0-6
DC
Netzausregelung: 0,01% bei 10% Netzschwankung
Restwelligkeit: 30mV , 120mV
Netzeingang:
230V 10%, 47..65Hz
Primärstromaufnahme: Ca. 7A bei 230V und Nennlast"""


def test_allgemein_variantentabelle():
    from eps_produktsuche import allgemein as A
    e = A.erkennen(ARGOS_AEHNLICH)
    assert e.pmax == 1200 and not e.ac
    assert [(v.umax, v.imax, v.pmax) for v in e.varianten][:3] == [(30, 40, 1200), (40, 30, 1200), (60, 20, 1200)]
    assert len(e.varianten) == 6 and e.varianten[4].label == "0-160 V / 0-7,5 A / 1,2 kW"


def test_allgemein_einzelwerte_und_ausschluesse():
    from eps_produktsuche import allgemein as A
    e = A.erkennen("Nenndaten AC-Anschluss\nAC-Netzspannung 3/PE AC 400 V 50 Hz\nAC-Strom max. 1102 A\n"
                   "Nenndaten DC-Anschluss\nLeistung ± 1440 kW (Auf 650kW durch GL begrenzt)\n"
                   "Spannung DC 10 – 1 200 V\nStrom ± 1 200 A\nRestwelligkeit Spannung < 0,1 % fs")
    assert (e.umax, e.imax, e.pmax) == (1200, 1200, 650000)
    e = A.erkennen("Ausgangsspannung 3 5-800VDC einstellbar\nAusgangsstrom ± 1.000 A einstellbar\n"
                   "Schaltspannung maximal 400 VAC\nAusgangsleistung 160kW")
    assert (e.umax, e.imax, e.pmax) == (800, 1000, 160000)
    e = A.erkennen("VOLTAGE\nInput Range [PH-N] 190 - 267 Vac\nLOW 2-150Vac / HIGH 4-300Vac\nPower 1.5 kVA 3 kVA 5 kVA 7.5 kVA")
    assert e.umax == 300 and e.ac and e.pmax == 7500


def test_typ_aus_text():
    from eps_produktsuche import datenblatt as D
    assert D._typ_aus_text(ARGOS_AEHNLICH, False) == ["AC/DC"]
    assert D._typ_aus_text("Sinus-Wechselrichter 24 VDC", True) == ["DC/AC"]
    assert D._typ_aus_text("Netzanschluss 3x400V, Ausgang 115 VAC 400 Hz", True) == ["AC/AC"]


# ---------------------------------------------------------------- gemeinsame Suchfälle (auch im Produktkonfigurator)
_FAELLE = json.loads((Path(__file__).with_name("gemeinsame-suchfaelle.json")).read_text(encoding="utf-8"))
_KAT = {Q.PASST: "exact", Q.GROESSER: "larger", Q.LEISTUNGSBEGRENZT: "autoranging", Q.PARALLEL: "parallel", Q.REIHE: "series", Q.KNAPP_DARUNTER: "slightly_below"}


def _gemeinsame_geraete():
    return [Geraet(**g) for g in _FAELLE["geraete"]]


@pytest.mark.parametrize("fall", _FAELLE["faelle"], ids=[f["anfrage"] for f in _FAELLE["faelle"]])
def test_gemeinsame_suchfaelle(fall):
    treffer = Q.suchen(_gemeinsame_geraete(), Q.anfrage_lesen(fall["anfrage"]))
    nach_nr = {t.g.bestellnummer: t for t in treffer}
    for nr, erwartet in fall["ergebnis"].items():
        t = nach_nr.get(nr)
        ist = None if t is None else _KAT[t.kategorie] + (f":{t.anzahl}" if t.kategorie in (Q.PARALLEL, Q.REIHE) else "")
        assert ist == erwartet, f"{fall['anfrage']}: {nr} ist {ist}, erwartet {erwartet}"
    if "erster" in fall:
        assert treffer[0].g.bestellnummer == fall["erster"]
    for nr, art in fall.get("merkmal", {}).items():
        h = nach_nr[nr].hinweis
        assert ("Option" in h) if art == "option" else ("nicht im Shop angegeben" in h), f"{nr}: {h}"


# ---------------------------------------------------------------- v1.2: Absicherung, Update, Verlauf, Gegenüberstellung
def test_shop_pruefen():
    alt = _gemeinsame_geraete() * 50                 # 650 Geräte
    assert S.pruefen(alt, alt) == ""
    assert "Nur" in S.pruefen(alt[:3], alt)
    assert "80" in S.pruefen(alt[:400], alt) or "%" in S.pruefen(alt[:400], alt)
    leer = [Geraet(f"X{i}", "X") for i in range(700)]
    assert S.pruefen(leer, alt)                      # kaum Werte → unplausibel


def test_aktualisierung(tmp_path, monkeypatch):
    from eps_produktsuche import aktualisierung as A
    rel = [{"tag_name": "v9.9.9", "assets": [{"name": A.ASSET, "browser_download_url": A.DOWNLOAD_PREFIX + "c"}]},
           {"tag_name": "produktsuche-v1.0.0", "assets": [{"name": A.ASSET, "browser_download_url": A.DOWNLOAD_PREFIX + "a"}]},
           {"tag_name": "produktsuche-v99.1.0", "assets": [{"name": A.ASSET, "browser_download_url": A.DOWNLOAD_PREFIX + "b"}]},
           {"tag_name": "produktsuche-v99.2.0", "draft": True, "assets": [{"name": A.ASSET, "browser_download_url": A.DOWNLOAD_PREFIX + "d"}]}]
    assert A.neueste(releases=rel) == ("99.1.0", A.DOWNLOAD_PREFIX + "b")
    assert A.neueste(releases=rel[:2]) is None
    for n in ["EPS-Produktsuche.exe", "EPS-Produktsuche-v1.1.0.exe", "EPS-Produktsuche-v99.0.0.exe", "anderes.exe"]:
        (tmp_path / n).write_bytes(b"x")
    eigene = tmp_path / "EPS-Produktsuche-v1.2.0.exe"
    eigene.write_bytes(b"x")
    monkeypatch.setattr(A, "__version__", "1.2.0")
    assert sorted(A.alte_entfernen(tmp_path, eigene, versuche=1)) == ["EPS-Produktsuche-v1.1.0.exe", "EPS-Produktsuche.exe"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["EPS-Produktsuche-v1.2.0.exe", "EPS-Produktsuche-v99.0.0.exe", "anderes.exe"]


def test_verlauf(tmp_path):
    from datetime import datetime, timedelta
    from eps_produktsuche import verlauf as V
    p = tmp_path / "verlauf.json"
    t = datetime(2026, 10, 29, 10, 0)
    V.hinzufuegen(p, "60V 100A", "Suche", jetzt=t)
    V.hinzufuegen(p, "60V 100A", "Empfehlung DE", [{"bestellnummer": "T-001", "name": "TEST"}], jetzt=t + timedelta(minutes=5))
    V.hinzufuegen(p, "60V 100A", "Suche", jetzt=t + timedelta(hours=2))
    e = V.laden(p)
    assert len(e) == 2 and e[1]["aktionen"] == ["Suche", "Empfehlung DE"] and e[1]["geraete"][0]["bestellnummer"] == "T-001"
    V.notiz_setzen(p, 1, "Kunde Muster, Angebot 4711")
    assert V.passt(V.laden(p)[1], "muster t-001") and not V.passt(V.laden(p)[0], "muster")
    V.loeschen(p, 0)
    assert len(V.laden(p)) == 1


def test_gegenueberstellung(tmp_path):
    pytest.importorskip("reportlab")
    from eps_produktsuche import vergleich, datenblatt
    a = Q.anfrage_lesen("60V 100A 3kW 19 Zoll")
    tr = Q.suchen(_gemeinsame_geraete(), a)[:4]
    fg = datenblatt.Fremdgeraet("kunde.pdf", hersteller_typ="FREMD 1000", umax=60, imax=100, pmax=3000, merkmale=["19Zoll"])
    for sp in ("de", "en"):
        ziel = vergleich.erzeugen(tmp_path / vergleich.dateiname(fg, a, sp), tr, a, fg, sp)
        assert ziel.stat().st_size > 5000 and ziel.name.startswith("Gegenueberstellung_FREMD")


def test_nach_serie():
    tr = Q.suchen(_gemeinsame_geraete(), Q.anfrage_lesen("wassergekühlt 30V 1000A 30kW"))
    gruppen = Q.nach_serie(tr)
    assert [s for s, _ in gruppen] == ["TEST-Serie F"] and len(gruppen[0][1]) == 2


def test_einlesen_parallel_und_wiederholung(monkeypatch):
    """v1.2.1: 20 langsame Serienseiten werden gleichzeitig geholt; ein Timeout wird wiederholt statt die Serie zu verlieren."""
    import threading
    import time as _t
    serien = [f"https://www.eps-germany.de/shop/AC-DC/Serie-{i}:::1_5{i:02d}.html" for i in range(20)]
    start = "".join(f'<a href="{u}">S</a>' for u in serien)
    seite = SERIENSEITE
    versuche: dict[str, int] = {}
    sperre = threading.Lock()

    class Antwort:
        def __init__(self, text):
            self.text, self.headers = text.encode(), type("H", (), {"get_content_charset": lambda s: "utf-8"})()
        def read(self):
            return self.text
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    class Langsam:
        def open(self, req, timeout):
            url = req.full_url
            with sperre:
                versuche[url] = versuche.get(url, 0) + 1
                n = versuche[url]
            if url == serien[3] and n == 1:
                raise TimeoutError("hängt")
            if url == serien[7] and n <= 3:              # erst im zweiten (langsamen) Durchgang erreichbar
                raise TimeoutError("überlastet")
            if url == serien[9]:                         # gar nicht erreichbar
                raise TimeoutError("weg")
            schlafen(0.2)
            return Antwort(start if url == S.BASIS else seite.replace("200360", f"9{serien.index(url):05d}") if url in serien else "")

    schlafen = _t.sleep
    monkeypatch.setattr(S.time, "sleep", lambda s: schlafen(min(s, 0.01)))
    leser = S.Leser(pause=0)
    leser.opener = Langsam()
    t = _t.time()
    fehlend = []
    g = S.einlesen(leser, unvollstaendig=fehlend)
    dauer = _t.time() - t
    assert versuche[serien[3]] == 2                       # einmal wiederholt
    assert versuche[serien[7]] == 4                       # zweiter Durchgang hat sie geholt
    assert fehlend == [serien[9]]
    nummern = {x.bestellnummer for x in g}
    assert len(nummern) >= 19 and "900007" in nummern and "900009" not in nummern
    alt = [Geraet("900009", "ALT 9", shop_url=serien[9]), Geraet("900001", "ALT 1", shop_url=serien[1])]
    ergaenzt, n = S.ergaenzen(g, alt, fehlend)
    assert n == 1 and "900009" in {x.bestellnummer for x in ergaenzt}
    assert dauer < 0.2 * 21 / 2                           # deutlich schneller als nacheinander (≈ 4,2 s)


# ---------------------------------------------------------------- v1.3: Anforderungsdokumente (Word) mit Markierungen
def _docx(pfad, zeilen, titel="TEST Lastenheft Netzgerät"):
    """Minimale Word-Datei: Tabelle mit (Nr, Parameter, Anforderung, markiert?)."""
    import zipfile

    def lauf(t, gelb=False):
        rpr = '<w:rPr><w:highlight w:val="yellow"/></w:rPr>' if gelb else ""
        return f'<w:r>{rpr}<w:t xml:space="preserve">{t}</w:t></w:r>'

    def zelle(*laeufe):
        return "<w:tc><w:tcPr/><w:p>" + "".join(laeufe) + "</w:p></w:tc>"
    tr = "".join("<w:tr>" + zelle(lauf(nr)) + zelle(lauf(p, gelb == "beide")) +
                 zelle(*(lauf(a, gelb in ("beide", "wert")) if isinstance(a, str) else lauf(a[0], True) for a in
                         (anf if isinstance(anf, list) else [anf]))) + "</w:tr>"
                 for nr, p, anf, gelb in zeilen)
    xml = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f'<w:body><w:p w:rsidR="1"/><w:p>{lauf(titel)}</w:p><w:tbl><w:tblPr/>{tr}</w:tbl></w:body></w:document>')
    with zipfile.ZipFile(pfad, "w") as z:
        z.writestr("word/document.xml", xml)
    return pfad


def test_word_anforderung(tmp_path):
    from eps_produktsuche import datenblatt, anforderung as A
    p = _docx(tmp_path / "lastenheft.docx", [
        ("S. No.", "Parameter", "Requirement", ""),
        ("1", "DC Output Voltage", "0 V to ≥60 V", "beide"),
        ("2", "DC Output Current", "≥100 A for 3 kW configuration and up to ≥300 A for 9 kW configuration", ""),
        ("3", "DC Output Power", "≥3 kW, expandable to ≥9 kW", ""),
        ("4", "Interfaces", ["USB, Ethernet, ", ("SCPI and LabVIEW",)], ""),
        ("5", "Safety & Interlock", "External emergency shutdown", "beide"),
        ("6", "Display", "Colour touch display", ""),
    ])
    d = A.docx_lesen(p)
    assert "DC Output Voltage: 0 V to ≥60 V" in d.text and not d.text.startswith("S. No")
    assert d.markiert == ["DC Output Voltage: 0 V to ≥60 V", "Interfaces: SCPI and LabVIEW  (aus: USB, Ethernet, SCPI and LabVIEW)",
                          "Safety & Interlock: External emergency shutdown"]
    a = datenblatt.analysieren(p)
    assert [v.label for v in a.varianten] == ["60 V / 100 A / 3 kW", "60 V / 300 A / 9 kW"]
    fg = datenblatt.lesen(p, variante=a.varianten[1])
    assert fg.anfrage() == "Quelle 60V 300A 9kW" and fg.hersteller_typ.startswith("TEST Lastenheft")
    offen = A.offene_punkte(fg, ["+2 weitere der Serie; Bauform nicht im Shop angegeben"])
    assert offen == ["Pflicht (markiert): Interfaces: SCPI and LabVIEW  (aus: USB, Ethernet, SCPI and LabVIEW)",
                     "Pflicht (markiert): Safety & Interlock: External emergency shutdown",
                     "Beste Treffer: Bauform nicht im Shop angegeben"]       # Spannung prüft die Suche selbst
    tr = Q.suchen(_gemeinsame_geraete(), Q.anfrage_lesen(fg.anfrage()))
    assert tr[0].g.bestellnummer == "T-004"


def test_word_ohne_markierung_und_pdf_ohne_anmerkungen(tmp_path):
    from eps_produktsuche import anforderung as A
    p = _docx(tmp_path / "x.docx", [("1", "Output voltage", "48 V", "")])
    assert A.docx_lesen(p).markiert == []
    assert A.pdf_markierungen(tmp_path / "gibtsnicht.pdf") == []


def test_pdf_markierungen(tmp_path):
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas
    from eps_produktsuche import anforderung as A
    c = canvas.Canvas(str(tmp_path / "m.pdf"))
    c.drawString(72, 700, "TEST Output voltage: 0-60 V")
    c.drawString(72, 680, "TEST Safety interlock required")
    c.highlightAnnotation("gelb", (70, 676, 260, 692))
    c.save()
    assert A.pdf_markierungen(tmp_path / "m.pdf") == ["TEST Safety interlock required"]


def test_fremd_anfrage_geschaetzter_typ_und_bauform():
    from eps_produktsuche import datenblatt
    fg = datenblatt.Fremdgeraet("x.pdf", umax=1200, imax=1, pmax=1200, geraetetyp=["AC/DC"], typ_geschaetzt=True,
                                merkmale=["19Zoll", "bidirektional"])
    assert fg.anfrage() == "Quelle 1200V 1A 1,2kW bidirektional"           # 19 Zoll nur Info
    fg.typ_geschaetzt = False
    assert fg.anfrage().startswith("AC/DC ")                               # aus dem Datenblatt erkannt → bleibt


def test_dc_eingangsspannung():
    """Wechselrichter-Varianten unterscheiden sich nur im DC-Eingang (CTP 6000-110-400 vs. 6000-125-400)."""
    from eps_produktsuche import datenblatt
    assert S.eingang_aus_name("EPS/CTP 6000-125-400 Sinus-Wechselrichter", "DC/AC") == 125
    assert S.eingang_aus_name("EPS/CSI 1000-48-230 Sinus-Wechselrichter", "DC/AC") == 48
    assert S.eingang_aus_name("EPS/S1600 Plus-124R Sinuswechselrichter", "DC/AC") == 24
    assert S.eingang_aus_name("EPS/Sx400-212 Sinuswechselrichter", "DC/AC") == 12
    assert S.eingang_aus_name("E/PS 10060-1000 4U", "AC/DC") is None
    geraete = []
    for nr, ue in (("T-110", 110), ("T-125", 125), ("T-048", 48)):
        g = Geraet(nr, f"TEST CTP 6000-{ue}-400 Wechselrichter", geraetetyp="DC/AC", spannung="3x 400V AC (L-L)",
                   strom="8,6A", leistung="6000 VA")
        S.auswerten(g)
        geraete.append(g)
    a = Q.anfrage_lesen("DC/AC 400VAC 8,6A 5,96kW Eingang 125VDC")
    assert a.eingang == 125 and a.spannung == 400
    assert [t.g.bestellnummer for t in Q.suchen(geraete, a)] == ["T-125"]
    a = Q.anfrage_lesen("125Vdc to 400Vac 6kVA")
    assert (a.eingang, a.spannung, a.geraetetyp) == (125, 400, "DC/AC")
    assert len(Q.suchen(geraete, Q.anfrage_lesen("DC/AC 400VAC 8,6A 5,96kW"))) == 3     # ohne Eingang: alle
    assert datenblatt.dc_eingang("6000VA Inverter\n125Vdc to 400Vac, 3-phase") == 125
    assert datenblatt.dc_eingang("Input Voltage: 48 VDC nominal") == 48
    fg = datenblatt.Fremdgeraet("x.pdf", umax=400, imax=8.6, pmax=5960, ac=True, geraetetyp=["DC/AC"], eingang=125)
    assert fg.anfrage() == "DC/AC 400VAC 8,6A 5,96kW Eingang 125VDC"


def test_shoplink_springt_zum_geraet():
    url = "https://www.eps-germany.de/shop/E-Last/EPS-ELR-10000-3U-Elektronische-Last-Netzrueckspeisung-5-15kW:::76_504.html"
    serie = S.serie_lesen(ECHTE_LAST, url)
    g = S.geraete_lesen(ECHTE_LAST, serie)[0]
    assert g.shop_url == url and g.seite_url == url + "#prod_desc3764"
    folge = url[:-5] + ":2.html?MODsid=abc"
    assert S.geraete_lesen(ECHTE_LAST, serie, folge)[0].seite_url == url[:-5] + ":2.html#prod_desc3764"


def test_einlesen_ohne_startseite():
    """Hängt die Startseite, werden die Serien aus dem letzten Stand direkt gelesen."""
    url = "https://www.eps-germany.de/shop/AC-DC/E-PSI-10000-4U-Labornetzgeraet-30-1920-kW:::1_500.html"

    class Attrappe(S.Leser):
        def holen(self, u):
            if u == S.BASIS:
                raise TimeoutError("The read operation timed out")
            return SERIENSEITE
    with pytest.raises(OSError):
        S.einlesen(Attrappe(pause=0))
    meldungen = []
    g = S.einlesen(Attrappe(pause=0), lambda *a: meldungen.append(a), bekannte_serien=[url])
    assert len(g) == 2 and "Startseite" in meldungen[0][0]


def test_netzrueckspeisung_nur_aus_name_und_serie():
    assert S.ist_rueckspeisend("E/PSB 10060-340 3U Bidirektionales DC-Netzgerät+Netzrückspeisung", "")
    assert S.ist_rueckspeisend("EPS/ACS 3000-PS AC/AC und DC Quelle rückspeisend", "")
    assert S.ist_rueckspeisend("EPS/TSDCR 65012001200", "EPS/TSDCR Regeneratives DC Lastsystem 60kW-2,6MW")
    assert not S.ist_rueckspeisend("EPS/CSI 1000-48-230 Sinus-Wechselrichter", "EPS/CSI DC/AC Wechselrichter 50-11000 VA")
    assert not S.ist_rueckspeisend("E/PS 10060-1000 4U Labornetzgerät", "E/PS 10000 4U Labornetzgerät 30-1920 kW")


# ---------------------------------------------------------------- 1.4: Shop-Änderungen und Verlauf-Zahlen

def test_shop_aenderungen():
    from eps_produktsuche.shop import Geraet, aenderungen
    alt = [Geraet("1", "A"), Geraet("2", "B", leistung="1000 W"), Geraet("3", "C"), Geraet("4", "D alt")]
    neu = [Geraet("1", "A"), Geraet("2", "B", leistung="1500 W"), Geraet("5", "E"), Geraet("4", "D neu")]
    a = aenderungen(alt, neu)
    assert [g.bestellnummer for g in a["neu"]] == ["5"]
    assert [g.bestellnummer for g in a["weg"]] == ["3"]
    geaendert = {g.bestellnummer: felder for _, g, felder in a["geaendert"]}
    assert geaendert == {"2": ["Leistung"], "4": ["Name"]}


def test_verlauf_kunde_und_kennzahlen(tmp_path):
    from datetime import datetime
    from eps_produktsuche import verlauf
    pfad = tmp_path / "verlauf.json"
    mo = datetime(2026, 10, 26, 9, 0)           # Montag
    verlauf.hinzufuegen(pfad, "alt", "Suche", jetzt=datetime(2026, 10, 20, 9, 0))
    verlauf.hinzufuegen(pfad, "30V 10A", "Empfehlung DE", kunde="Muster GmbH", jetzt=mo)
    verlauf.hinzufuegen(pfad, "60V 5A", "In Weclapp vorbereitet", jetzt=datetime(2026, 10, 28, 9, 0))
    e = verlauf.laden(pfad)
    assert e[1]["kunde"] == "Muster GmbH" and verlauf.passt(e[1], "muster")
    z = verlauf.kennzahlen(e, datetime(2026, 10, 30, 12, 0))
    assert z == {"woche": 2, "mit_kunde": 1, "empfohlen": 1, "weclapp": 1}


def test_einstellungen_dunkelmodus(tmp_path):
    from eps_produktsuche.einstellungen import Einstellungen
    e = Einstellungen(dunkelmodus=True)
    e.speichern(tmp_path / "e.json")
    assert Einstellungen.laden(tmp_path / "e.json").dunkelmodus is True


# ---------------------------------------------------------------- 1.4.1: Phasenzahl des AC-Ausgangs

def test_phasen_aus_shoptexten():
    from eps_produktsuche.shop import Geraet, phasen_aus
    def ph(name, spannung, typ="AC/AC"):
        return phasen_aus(Geraet("1", name, geraetetyp=typ, spannung=spannung, ac=True))
    assert ph("EPS/FC 1040033 10 kVA Avionik Konverter", "200/115 VAC 3ph.+N") == 3
    assert ph("EPS/ACS 4800-3P AC/AC und DC Quelle", "0-300VAC,L-N/0-520VAC,L-L / 0-425V DC") == 3
    assert ph("EPS/FTT 6000-AE-19 AC/AC Frequenzwandler", "3x 400V AC (L-L)") == 3
    assert ph("EPS/BB3.0-SSR-AU AC/AC Frequenzwandler", "1ph. 125VAC+-25A,250VAC+-") == 1
    assert ph("EPS/CSI 300-24-230 Sinus-Wechselrichter", "230 VAC", "DC/AC") is None
    assert phasen_aus(Geraet("2", "EPS/PS 10060-1000 3U", geraetetyp="AC/DC", spannung="0-60 V")) is None


def test_dreiphasig_in_der_suche():
    from eps_produktsuche.shop import Geraet
    a = Q.anfrage_lesen("AC/AC 230VAC 10kVA 3-phasig")
    assert a.phasen == 3 and "3-phasig" in a.erkannt
    assert Q.anfrage_lesen("AC/AC 230VAC 10kVA").phasen is None
    def g(ph):
        x = Geraet("1", "X", geraetetyp="AC/AC", ac=True, spannung="0-300 VAC", umax=300, pmax=12000)
        x.phasen = ph
        return x
    assert Q.merkmale_pruefen(g(3), a) == (True, [])
    assert Q.merkmale_pruefen(g(1), a)[0] is False
    assert Q.merkmale_pruefen(g(None), a) == (True, ["Phasenzahl nicht im Shop angegeben – prüfen"])


def test_drehstrom_beim_netzgeraet_meint_den_anschluss():
    """„Netzgerät … Drehstrom“: kein AC-Ausgang erzwingen, DC-Geräte nicht prüfen; „400V 3-phasig“ bei AC = L-L."""
    from eps_produktsuche.shop import Geraet
    a = Q.anfrage_lesen("Netzgerät 60V 100A Drehstrom")
    assert a.phasen == 3 and a.ausgang == "" and "3-phasig (gilt für AC-Ausgänge)" in a.erkannt
    dc = Geraet("1", "PS 10060-100", geraetetyp="AC/DC", spannung="0-60 V")
    assert Q.merkmale_pruefen(dc, a) == (True, [])
    assert "3-phasiger Netzanschluss (nicht geprüft)" in Q.anfrage_lesen("AC/DC 60V 100A 3-phasig").erkannt
    assert Q.anfrage_lesen("AC/AC 230VAC 10kVA 3 Phasen").phasen == 3
    a = Q.anfrage_lesen("AC/AC 400VAC 10kVA 3-phasig")
    assert a.spannung == 230 and a.erkannt[0] == "U = 400 V (L-L) → 230 V je Phase"
    assert Q.anfrage_lesen("AC/AC 400VAC 10kVA").spannung == 400          # ohne Drehstrom-Angabe bleibt es


def test_reste_alter_updates_werden_entfernt(tmp_path):
    from eps_produktsuche import aktualisierung as A
    for n in ("EPS-Produktsuche-TEST.exe", "EPS-Produktsuche-TEST.alt103405.exe", "EPS-Produktsuche-v1.5.0.exe",
              "EPS-Produktsuche-TEST.alt.exe", "Notizen.alt1.exe"):
        (tmp_path / n).write_text("x")
    for d in ("EPS-Produktsuche-TEST-Ordner", "EPS-Produktsuche-TEST-Ordner.alt121726", "EPS-Produktsuche-Daten"):
        (tmp_path / d).mkdir()
    (tmp_path / "EPS-Produktsuche-TEST-Ordner.alt121726" / "_internal").mkdir()
    (tmp_path / "EPS-Produktsuche-TEST-Ordner" / "EPS-Produktsuche.exe").write_text("x")
    (tmp_path / "EPS-Produktsuche-TEST-Ordner" / "_internal").mkdir()
    # Ordner-Variante: läuft aus dem Unterordner, räumt im Ordner darüber auf
    weg = A.reste_entfernen(tmp_path / "EPS-Produktsuche-TEST-Ordner" / "EPS-Produktsuche.exe", versuche=1)
    assert sorted(weg) == ["EPS-Produktsuche-TEST-Ordner.alt121726", "EPS-Produktsuche-TEST.alt.exe",
                           "EPS-Produktsuche-TEST.alt103405.exe"]
    rest = sorted(p.name for p in tmp_path.iterdir())
    assert rest == ["EPS-Produktsuche-Daten", "EPS-Produktsuche-TEST-Ordner", "EPS-Produktsuche-TEST.exe",
                    "EPS-Produktsuche-v1.5.0.exe", "Notizen.alt1.exe"]


def test_update_waehlt_ordner_zip_und_installiert_ordner(tmp_path, monkeypatch):
    import io
    import zipfile
    from eps_produktsuche import aktualisierung as A
    rel = [{"tag_name": "produktsuche-v99.0.0", "assets": [
        {"name": "EPS-Produktsuche.exe", "browser_download_url": A.DOWNLOAD_PREFIX + "x/EPS-Produktsuche.exe"},
        {"name": "EPS-Produktsuche-Ordner.zip", "browser_download_url": A.DOWNLOAD_PREFIX + "x/EPS-Produktsuche-Ordner.zip"}]}]
    assert A.neueste(releases=rel, ordner=False)[1].endswith(".exe")
    assert A.neueste(releases=rel, ordner=True)[1].endswith("Ordner.zip")
    alt = [{"tag_name": "produktsuche-v99.0.0", "assets": rel[0]["assets"][:1]}]
    assert A.neueste(releases=alt, ordner=True)[1].endswith(".exe")       # ältere Releases ohne ZIP
    # laufende Ordner-Variante 1.0.0 in <basis>/EPS-Produktsuche-v1.0.0/
    basis = tmp_path
    lauf = basis / "EPS-Produktsuche-v1.0.0"
    (lauf / "_internal").mkdir(parents=True)
    (lauf / "EPS-Produktsuche.exe").write_text("alt")
    (basis / "EPS-Produktsuche-Daten").mkdir()
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        z.writestr("EPS-Produktsuche/EPS-Produktsuche.exe", "neu")
        z.writestr("EPS-Produktsuche/_internal/x.dll", "d")

    def laden(url, ziel, fortschritt=None):
        ziel.write_bytes(puffer.getvalue())
        return ziel
    monkeypatch.setattr(A, "herunterladen", laden)
    neu = A.ordner_installieren(A.DOWNLOAD_PREFIX + "x/EPS-Produktsuche-Ordner.zip", "EPS-Produktsuche-v99.0.0",
                                exe=lauf / "EPS-Produktsuche.exe")
    assert neu == basis / "EPS-Produktsuche-v99.0.0" / "EPS-Produktsuche.exe" and neu.read_text() == "neu"
    assert sorted(p.name for p in basis.iterdir()) == ["EPS-Produktsuche-Daten", "EPS-Produktsuche-v1.0.0",
                                                         "EPS-Produktsuche-v99.0.0"]
    # die neue Version räumt den alten Ordner weg (eigene Version > 1.0.0)
    weg = A.alte_ordner_entfernen(exe=neu, versuche=1)
    assert weg == ["EPS-Produktsuche-v1.0.0"]
    assert sorted(p.name for p in basis.iterdir()) == ["EPS-Produktsuche-Daten", "EPS-Produktsuche-v99.0.0"]


def test_mehrere_angaben_in_einer_zeile_werden_getrennt():
    """Anfrage-PDF (Kundenanfrage, 06.11.2026): „Spannung 24V; Strom 40A“ – Strom fehlte, alles hing an der Spannung."""
    from eps_produktsuche import allgemein
    e = allgemein.erkennen("Elektronischer Lenkungsregler; Modell 1220-2201; Teilenummer 17728700;\n"
                           "Spannung 24V; Strom 40A")
    assert (e.umax, e.imax) == (24.0, 40.0)
    assert e.spannung == "Spannung 24V" and e.strom == "Strom 40A"
    e = allgemein.erkennen("Ausgangsspannung 0-60 V | Ausgangsstrom 0-20 A | Leistung 1200 W")
    assert (e.umax, e.imax, e.pmax) == (60.0, 20.0, 1200.0)


def test_suchtext_aus_mail_behaelt_gleichzeitig():
    from eps_produktsuche import kunde as K
    st = K.suchtext("Wir benötigen ein Netzgerät mit 80 V und 1000 A gleichzeitig.")
    assert Q.anfrage_lesen(st).gleichzeitig
    st = K.suchtext("Bitte ein Netzteil 80V 1000A, gleichzeitig ein Angebot für die Kalibrierung.")
    assert not Q.anfrage_lesen(st).gleichzeitig
    assert K.suchtext("Guten Tag, bitte ein Gerät ohne Autoranging, Daten siehe Betreff.") == ""   # Betreff bleibt Quelle
