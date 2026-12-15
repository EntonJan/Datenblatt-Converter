"""Kundenanfragen per Mail (Branch weclapp, experimentell): Mail lesen, Kunde erkennen, Outlook-Ordner (Attrappe)."""
from datetime import datetime
from email.message import EmailMessage

from eps_produktsuche import kunde as K, outlook, suche as Q
from eps_produktsuche.einstellungen import Einstellungen, Anfrageordner
from eps_produktsuche.mail import Mail, datei_lesen, html_zu_text

SIGNATUR_DE = """Sehr geehrte Damen und Herren,

wir suchen ein Labornetzgerät mit 0-60V, 100A und 3kW im 19" Gehäuse. Benötigt werden 2 Stück.
Liefertermin: KW 50

Mit freundlichen Grüßen

Max Mustermann
Einkauf

TEST Muster Testtechnik GmbH & Co. KG
Beispielstraße 12a
86150 Augsburg
Deutschland
Tel.: +49 (0)821 123456-0
Mobil: +49 170 1234567
Fax: +49 821 123456-99
www.muster-testtechnik.de
USt-IdNr.: DE123456789

Von: Vertrieb EPS
Gesendet: Montag
Betreff: alte Mail mit 999V 999A
"""

SIGNATUR_EN = """Hello,
please quote an inverter 125Vdc to 400Vac 6kVA, qty 3 pcs.

Best regards
Jane Doe
Purchasing Manager
TEST Example Rail Systems Ltd.
Unit 4, Test Park
Phone +44 1234 567890
"""


def test_kunde_aus_deutscher_signatur():
    e = K.erkennen(Mail(absender_name="Mustermann, Max", absender_email="Max.Mustermann@muster-testtechnik.de",
                        text=SIGNATUR_DE))
    k = e.kunde
    assert (k.firma, k.rechtsform) == ("TEST Muster Testtechnik", "GmbH & Co. KG")
    assert (k.vorname, k.nachname, k.email) == ("Max", "Mustermann", "max.mustermann@muster-testtechnik.de")
    assert (k.strasse, k.plz, k.ort, k.land) == ("Beispielstraße 12a", "86150", "Augsburg", "DE")
    assert (k.telefon, k.mobil, k.web, k.ust_id) == ("+49 (0)821 123456-0", "+49 170 1234567",
                                                     "www.muster-testtechnik.de", "DE123456789")
    assert e.unsicher == [] and e.menge == 2 and e.termin == "KW 50"
    assert e.suchtext == "Quelle 0-60V 100A 3kW"            # zitierte Mail (999V) zählt nicht, Bauform nicht in die Suche
    assert "999" not in e.anfrage


def test_kunde_aus_englischer_signatur_mit_dc_eingang():
    e = K.erkennen(Mail(absender_name="Jane Doe", absender_email="jane.doe@example-rail.co.uk", text=SIGNATUR_EN))
    k = e.kunde
    assert (k.firma, k.rechtsform, k.vorname, k.nachname, k.land) == ("TEST Example Rail Systems", "Ltd.", "Jane", "Doe", "GB")
    assert e.menge == 3 and e.termin == "ASAP"
    assert any("Adresse" in u for u in e.unsicher) and any("USt-IdNr" in u for u in e.unsicher)
    a = Q.anfrage_lesen(e.suchtext)
    assert (a.eingang, a.spannung, a.leistung, a.geraetetyp) == (125, 400, 6000, "DC/AC")


def test_homepage_formular():
    text = "Neue Anfrage über die Homepage\n\n" + K.FORMULAR_VORLAGE.format(
        firma="TEST Elektronik AG", rechtsform="", anrede="Frau", vorname="Erika", nachname="Musterfrau",
        email="e.musterfrau@test-elektronik.ch", telefon="+41 44 1234567", strasse="Teststrasse 5", plz="8000",
        ort="Zürich", land="Schweiz", ust_id="CHE-123.456.789", produkt="EPS/CTP 6000-125-400 (600149)", menge="2",
        termin="", nachricht="Bitte Angebot.\nDanke")
    e = K.erkennen(Mail(absender_email="noreply@eps-germany.de", text=text))
    assert e.formular and e.unsicher == [] and e.suchtext == "600149" and e.menge == 2 and e.termin == "ASAP"
    assert (e.kunde.firma, e.kunde.rechtsform, e.kunde.land, e.kunde.web) == ("TEST Elektronik", "AG", "CH",
                                                                              "www.test-elektronik.ch")
    assert e.anfrage.endswith("Bitte Angebot.\nDanke")


def test_freemail_ohne_firma():
    e = K.erkennen(Mail(absender_name="Hans Test", absender_email="hans.test@gmail.com",
                        text="Hallo,\nhaben Sie eine E-Last 500V 100A?\n\nViele Grüße\nHans Test"))
    assert e.kunde.firma == "" and "Firma nicht gefunden" in e.unsicher and e.kunde.web == ""
    assert e.suchtext == "Last 500V 100A"


def test_eml_mit_anhang_und_html(tmp_path):
    msg = EmailMessage()
    msg["From"] = "Max Mustermann <max@muster-testtechnik.de>"
    msg["Subject"] = "Anfrage Netzgerät"
    msg["Date"] = "Thu, 29 Oct 2026 10:15:00 +0100"
    msg.set_content("Text")
    msg.add_alternative("<p>Wir suchen <b>60V 100A</b></p><p>Mit freundlichen Grüßen<br>Max Mustermann</p>",
                        subtype="html")
    msg.add_attachment(b"%PDF-1.4 test", maintype="application", subtype="pdf", filename="kunde datenblatt.pdf")
    msg.add_attachment(b"x", maintype="image", subtype="png", filename="logo.png")
    p = tmp_path / "anfrage.eml"
    p.write_bytes(bytes(msg))
    m = datei_lesen(p, tmp_path / "anh")
    assert m.absender_email == "max@muster-testtechnik.de" and m.betreff == "Anfrage Netzgerät"
    assert m.empfangen.startswith("2026-10-29T10:15")
    assert [a.name for a in m.anhaenge] == ["kunde datenblatt.pdf"]       # Logos/Bilder nicht
    assert html_zu_text("<p>A<br>B</p><style>x{}</style>") == "A\nB"


# ---------------------------------------------------------------- Outlook-Attrappe
class _Liste:
    def __init__(self, eintraege):
        self.e = eintraege

    @property
    def Count(self):
        return len(self.e)

    def Item(self, i):
        return self.e[i - 1]

    def Sort(self, *a):
        self.e.sort(key=lambda x: x.ReceivedTime, reverse=True)


class _Ordner:
    def __init__(self, name, parent=None):
        self.Name, self.Parent, self._kinder, self._items = name, parent, [], []
        self.Folders = self
        self.Items = _Liste(self._items)

    @property
    def Count(self):
        return len(self._kinder)

    def Item(self, i):
        return self._kinder[i - 1]

    def Add(self, name):
        k = _Ordner(name, self)
        self._kinder.append(k)
        return k


class _Anhang:
    def __init__(self, name, daten):
        self.FileName, self._d = name, daten

    def SaveAsFile(self, pfad):
        open(pfad, "wb").write(self._d)


class _Item:
    zaehler = 0

    def __init__(self, ordner, betreff, text, anhaenge=()):
        _Item.zaehler += 1
        self.EntryID, self.Class, self.Subject, self.Body, self.HTMLBody = f"ID{_Item.zaehler}", 43, betreff, text, ""
        self.SenderName, self.SenderEmailAddress = "Max Mustermann", "/O=EXCHANGELABS/OU=TEST"
        self.ReceivedTime = datetime(2026, 10, 29, 9, _Item.zaehler % 60)
        self.Attachments = _Liste([_Anhang(n, d) for n, d in anhaenge])
        self.Sender = type("S", (), {"GetExchangeUser": lambda s: type("U", (), {"PrimarySmtpAddress": "Max@Test.de"})()})()
        self.ordner = ordner
        ordner._items.append(self)

    def Move(self, ziel):
        self.ordner._items.remove(self)
        neu = _Item(ziel, self.Subject, self.Body)
        return neu

    def Delete(self):
        self.ordner._items.remove(self)


class _Namespace:
    """Wie bei Enton: lokale „Outlook-Datendatei“ ist Standard und steht vorn, das Konto (IMAP) dahinter."""
    def __init__(self):
        self.pst = _Ordner("Outlook-Datendatei")
        self.pst_eingang = self.pst.Add("Posteingang")
        self.wurzel = _Ordner("jandean.enkelmann@eps-germany.de")
        self.eingang = self.wurzel.Add("Posteingang")
        self.gemeinsam = _Ordner("vertrieb@eps-germany.de")
        self.Folders = _Liste([self.pst, self.wurzel, self.gemeinsam])

    def GetDefaultFolder(self, n):
        return self.pst_eingang

    def GetItemFromID(self, i):
        for o in self._alle(self.pst) + self._alle(self.wurzel) + self._alle(self.gemeinsam):
            for it in o._items:
                if it.EntryID == i:
                    return it
        raise LookupError(i)

    def _alle(self, o):
        return [o] + [x for k in o._kinder for x in self._alle(k)]


def test_outlook_ordner_lesen_und_verschieben(tmp_path):
    ns = _Namespace()
    auto = ns.eingang.Add("Anfragen").Add("Automatisch")
    _Item(auto, "Anfrage 1", SIGNATUR_DE, [("datenblatt.pdf", b"%PDF"), ("bild.jpg", b"x")])
    _Item(auto, "Anfrage 2", SIGNATUR_EN)
    geteilt = ns.gemeinsam.Add("Posteingang").Add("Anfragen")
    _Item(geteilt, "Homepage", "x")
    ol = outlook.Outlook(namespace=ns)
    mails = ol.mails("Posteingang/Anfragen/Automatisch", tmp_path)
    assert [m.betreff for m in mails] == ["Anfrage 2", "Anfrage 1"]           # neueste zuerst
    assert mails[1].absender_email == "max@test.de"                            # Exchange-Adresse aufgelöst
    assert [a.name for a in mails[1].anhaenge] == ["datenblatt.pdf"]
    assert len(ol.mails("vertrieb@eps-germany.de/Posteingang/Anfragen", tmp_path)) == 1
    neu = ol.verschieben(mails[0].quelle, outlook.unterordner("Posteingang/Anfragen/Automatisch", "Erledigt"))
    assert [m.betreff for m in ol.mails("Posteingang/Anfragen/Automatisch/Erledigt", tmp_path)] == ["Anfrage 2"]
    assert len(auto._items) == 1 and neu.startswith("ID")
    assert ol.ordner("jandean.enkelmann@eps-germany.de/Posteingang/Anfragen/Automatisch") is auto
    assert ol.ordner("Inbox/Anfragen/Automatisch") is auto                     # englischer Name
    erledigt = ol.ordner("Posteingang/Anfragen/Erledigt", anlegen=True)          # wird im Konto angelegt, nicht in der PST
    assert erledigt.Parent is auto.Parent and ns.pst_eingang._kinder == []
    try:
        ol.mails("Posteingang/gibtsnicht", tmp_path)
        raise AssertionError("Fehler erwartet")
    except outlook.OutlookFehler as e:
        assert "gibtsnicht" in str(e)


def test_outlook_loeschen(tmp_path):
    ns = _Namespace()
    auto = ns.eingang.Add("Anfragen").Add("Automatisch")
    _Item(auto, "Spam", "x")
    ol = outlook.Outlook(namespace=ns)
    m = ol.mails("Posteingang/Anfragen/Automatisch", tmp_path)[0]
    ol.loeschen(m.quelle)
    assert auto._items == []
    try:
        ol.loeschen(m.quelle)
        raise AssertionError("Fehler erwartet")
    except outlook.OutlookFehler:
        pass


def test_einstellungen(tmp_path):
    p = tmp_path / "einstellungen.json"
    e = Einstellungen.laden(p)
    assert not e.experimentell and len(e.anfrageordner) == 4
    assert [o.typ for o in e.anfrageordner] == ["anfrage", "anfrage", "bestellung", "bestellung"]
    e.experimentell = True
    e.anfrageordner.append(Anfrageordner("vertrieb@eps-germany.de/Posteingang/Anfragen", "automatisch", True))
    e.speichern(p)
    e2 = Einstellungen.laden(p)
    assert e2.experimentell and e2.anfrageordner[-1].gemeinsam and e2.anfrageordner[-1].art == "automatisch"


def test_zielordner_name_oder_pfad():
    assert outlook.unterordner("Posteingang/Anfragen/Automatisch", "Erledigt") == "Posteingang/Anfragen/Automatisch/Erledigt"
    assert outlook.unterordner("Posteingang/Anfragen/Automatisch", "Posteingang/Anfragen/Erledigt") == \
        "Posteingang/Anfragen/Erledigt"


def test_testkanal(tmp_path, monkeypatch):
    from eps_produktsuche import aktualisierung as A
    rel = [{"tag_name": "produktsuche-v1.3.5", "assets": [{"name": A.ASSET, "browser_download_url": A.DOWNLOAD_PREFIX + "stabil"}]},
           {"tag_name": "produktsuche-test-16", "prerelease": True,
            "assets": [{"name": A.TEST_ASSET, "browser_download_url": A.DOWNLOAD_PREFIX + "t16"}]},
           {"tag_name": "produktsuche-test-18", "prerelease": True,
            "assets": [{"name": A.TEST_ASSET, "browser_download_url": A.DOWNLOAD_PREFIX + "t18"}]}]
    assert A.neueste_test(releases=rel, eigener_build=17) == (18, A.DOWNLOAD_PREFIX + "t18")
    assert A.neueste_test(releases=rel, eigener_build=18) is None
    assert A.neueste(releases=rel) is None or A.neueste(releases=rel)[1] == A.DOWNLOAD_PREFIX + "stabil"   # stabil sieht nie Testversionen
    exe = tmp_path / "EPS-Produktsuche-TEST.exe"
    exe.write_bytes(b"alt")
    monkeypatch.setattr(A, "herunterladen", lambda url, ziel, fortschritt=None: ziel.write_bytes(b"neu") or ziel)
    A.test_ersetzen("t18", exe=exe)
    assert exe.read_bytes() == b"neu" and exe.with_name("EPS-Produktsuche-TEST.alt.exe").exists()
    A.test_aufraeumen(exe, versuche=1)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["EPS-Produktsuche-TEST.exe"]


# ---------------------------------------------------------------- Weiterleitungen (z. B. vom Chef)
WEITERLEITUNG = """Hallo Jan-Dean,

bitte kümmere dich darum, gerne 3 Stück anbieten.

Gruß
TEST Chef
EPS Stromversorgung GmbH

Von: Max Mustermann <max.mustermann@muster-testtechnik.de>
Gesendet: Mittwoch, 28. Oktober 2026 14:02
An: TEST Chef <chef@eps-germany.de>
Betreff: Anfrage Netzgerät

""" + SIGNATUR_DE.split("\nVon: Vertrieb EPS")[0]


def test_weiterleitung_vom_chef():
    m = Mail(absender_name="TEST Chef", absender_email="chef@eps-germany.de", betreff="WG: Anfrage Netzgerät",
             text=WEITERLEITUNG)
    e = K.erkennen(m)
    assert e.weitergeleitet_von == "TEST Chef" and "3 Stück" in e.notiz
    assert (e.kunde.firma, e.kunde.rechtsform, e.kunde.email) == ("TEST Muster Testtechnik", "GmbH & Co. KG",
                                                                  "max.mustermann@muster-testtechnik.de")
    assert e.suchtext == "Quelle 0-60V 100A 3kW" and e.menge == 2            # Menge aus der Kundenmail hat Vorrang


def test_weiterleitung_englisch_und_mailto():
    text = ("FYI\n\n---------- Forwarded message ---------\nFrom: Jane Doe [mailto:jane.doe@example-rail.co.uk]\n"
            "Sent: Tuesday, October 27, 2026 9:00 AM\nTo: info@eps-germany.de\nSubject: RFQ inverter\n\n" + SIGNATUR_EN)
    e = K.erkennen(Mail(absender_name="TEST Chef", absender_email="chef@eps-germany.de", text=text))
    assert e.kunde.email == "jane.doe@example-rail.co.uk" and e.kunde.firma == "TEST Example Rail Systems"
    assert e.notiz == "FYI"


def test_weiterleitung_als_anhang(tmp_path):
    innen = EmailMessage()
    innen["From"] = "Max Mustermann <max.mustermann@muster-testtechnik.de>"
    innen["Subject"] = "Anfrage"
    innen.set_content(SIGNATUR_DE)
    innen.add_attachment(b"%PDF-1.4", maintype="application", subtype="pdf", filename="spec.pdf")
    aussen = EmailMessage()
    aussen["From"] = "TEST Chef <chef@eps-germany.de>"
    aussen["Subject"] = "WG: Anfrage"
    aussen.set_content("Bitte bearbeiten.\n\nGruß\nTEST Chef")
    aussen.add_attachment(innen)
    p = tmp_path / "wg.eml"
    p.write_bytes(bytes(aussen))
    m = datei_lesen(p, tmp_path / "anh")
    assert len(m.eingebettet) == 1 and [a.name for a in m.anhaenge] == ["spec.pdf"]
    e = K.erkennen(m)
    assert e.weitergeleitet_von == "TEST Chef" and e.kunde.firma == "TEST Muster Testtechnik"
    assert e.notiz == "Bitte bearbeiten."


def test_interne_mail_ohne_original():
    e = K.erkennen(Mail(absender_name="TEST Chef", absender_email="chef@eps-germany.de",
                        text="Kannst du mal 60V 100A raussuchen?\n\nGruß\nTEST Chef"))
    assert not e.weitergeleitet_von and e.unsicher[0].startswith("Absender ist EPS-intern")
    assert e.suchtext == "60V 100A"
    assert K.ist_intern("x@eps-germany.de") and K.ist_intern("x@mail.eps-germany.de") and not K.ist_intern("x@eps.de")


def test_outlook_json_anhang_eps_anfrage(tmp_path):
    from pathlib import Path
    ns = _Namespace()
    auto = ns.eingang.Add("Anfragen").Add("Automatisch")
    daten = (Path(__file__).parent / "eps-anfrage" / "1_konfigurator_anfragekorb.json").read_bytes()
    _Item(auto, "Anfrage über die Homepage", "Neue Anfrage", [("EPS-Anfrage.json", daten)])
    m = outlook.Outlook(namespace=ns).mails("Posteingang/Anfragen/Automatisch", tmp_path)[0]
    assert m.daten["positionen"][1]["bestellnummer"] == "200961" and m.anhaenge == []


def test_outlook_bestellungen_ordner_anlegen(tmp_path):
    """Neue Ordnerstruktur Bestellungen/…: zwei Ebenen werden im Konto angelegt, nicht in der lokalen Datendatei."""
    ns = _Namespace()
    auto = ns.eingang.Add("Anfragen").Add("Automatisch")
    _Item(auto, "Bestellung 4500123", "hiermit bestellen wir")
    ol = outlook.Outlook(namespace=ns)
    m = ol.mails("Posteingang/Anfragen/Automatisch", tmp_path)[0]
    ol.verschieben(m.quelle, "Posteingang/Bestellungen/Selbst prüfen")
    neu = ol.ordner("Posteingang/Bestellungen/Selbst prüfen")
    assert neu.Parent.Parent is ns.eingang and len(neu._items) == 1 and ns.pst_eingang._kinder == []
    try:
        ol.ordner("Postausgang/X/Y/Z", anlegen=True)                 # Tippfehler: nichts anlegen
        raise AssertionError("Fehler erwartet")
    except outlook.OutlookFehler:
        pass


def test_outlook_fehlende_ordner_anlegen():
    """Knopf „Fehlende Ordner in Outlook anlegen“: Struktur wie bei Enton (Posteingang/Anfragen/… vorhanden)."""
    from eps_produktsuche.einstellungen import Einstellungen
    ns = _Namespace()
    anfragen = ns.eingang.Add("Anfragen")
    for n in ("Automatisch", "Erledigt", "Selbst prüfen"):
        anfragen.Add(n)
    e = Einstellungen(ordner_erledigt="Posteingang/Anfragen/Erledigt")
    pfade = outlook.benoetigte_ordner(e)
    assert pfade == ["Posteingang/Anfragen/Automatisch", "Posteingang/Anfragen/Erledigt",
                     "Posteingang/Anfragen/Rückfrage Kunde",
                     "Posteingang/Anfragen/Selbst prüfen", "Posteingang/Bestellungen/Automatisch",
                     "Posteingang/Bestellungen/Erledigt", "Posteingang/Bestellungen/Selbst prüfen"]
    ergebnis = dict(outlook.Outlook(namespace=ns).ordner_anlegen(pfade))
    assert [p for p, st in ergebnis.items() if st == "angelegt"] == [pfade[2], *pfade[4:]]
    bestellungen = [k for k in ns.eingang._kinder if k.Name == "Bestellungen"]
    assert len(bestellungen) == 1 and sorted(k.Name for k in bestellungen[0]._kinder) == \
        ["Automatisch", "Erledigt", "Selbst prüfen"]
    assert set(dict(outlook.Outlook(namespace=ns).ordner_anlegen(pfade)).values()) == {"vorhanden"}   # zweiter Klick


# ---------------------------------------------------------------- englisches Shop-Kontaktformular (ohne Klammer)
ENGLISCHES_FORMULAR = """
----- Weitergeleitete Nachricht von EPS - Contact form <info@eps-germany.de> -----
     Datum: Mon, 16 Nov 2026 13:25:09 +0100
       Von: EPS - Contact form <info@eps-germany.de <mailto:info@eps-germany.de> >
Antwort an: Carla Ejemplo <carla.ejemplo@beispielfirma.example <mailto:carla.ejemplo@beispielfirma.example> >
   Betreff: Your inquiry at EPS
        An: EPS - Contact form <info@eps-germany.de <mailto:info@eps-germany.de> >

 <https://www.eps-germany.de/shop/templates/bootstrap3/img/logo.gif> \t
You have received a request for quotation\t 

Below are the details of the request:

First name: Carla
Last name: Ejemplo
E-mail: carla.ejemplo@beispielfirma.example
Company: Beispielfirma SpA
Street: Calle Ficticia 1
Postcode: 4000000
City: Muestra
Country: Chile
Telephone: 900000000\t 
Product: E/PS 2384-05B Triple Laboratory Power Supply
ID: 4451
Product model: 123461
Quantity: 1\t 
Message:\t 





EPS Stromversorgung GmbH - Electronic Power Supplies
Alter Postweg 101
86159 Augsburg
E-Mail: info@eps-germany.de
USt-IdNr.: DE157793348
Handelsregister Amtsgericht Augsburg HRB 15799

----- Ende der weitergeleiteten Nachricht -----
"""


def test_englisches_kontaktformular_weitergeleitet():
    e = K.erkennen(Mail(absender_name="SALES", absender_email="info@eps-germany.de", text=ENGLISCHES_FORMULAR))
    k = e.kunde
    assert e.formular and e.suchtext == "123461" and e.menge == 1       # nicht „Quelle“, nicht die Shop-ID 4451
    assert (k.firma, k.rechtsform, k.vorname, k.nachname, k.land) == ("Beispielfirma", "SpA", "Carla", "Ejemplo", "CL")
    assert k.email == "carla.ejemplo@beispielfirma.example" and k.plz == "4000000" and k.ort == "Muestra"
    assert k.ust_id == "" and "eps-germany" not in k.web                # EPS-Fußzeile ist nie Kundendaten
    assert not any("EPS-intern" in u for u in e.unsicher)
    assert "123461" in e.anfrage and "4451" not in e.suchtext


def test_artikelnummer_labels_deutsch_und_englisch():
    for label in ("Artikelnummer", "Bestellnummer", "Product number", "Part number", "Product model", "Article no."):
        text = (f"First name: A\nLast name: B\nE-mail: a.b@firma-x.de\nCompany: Firma X GmbH\nProduct: Netzgerät\n"
                f"{label}: 200423\nQuantity: 2\nMessage: Bitte Angebot")
        e = K.erkennen(Mail(absender_email="a.b@firma-x.de", text=text))
        assert e.suchtext == "200423" and e.menge == 2, label


def test_normale_mail_mit_zwei_labels_ist_kein_formular():
    text = "Hallo,\nName: Max\nE-mail: max@firma-x.de\nwir brauchen 60V 100A.\n\nGrüße Max"
    assert K._formular(text) is None


def test_rueckfrage_ordner():
    """„Rückfrage Kunde“: fester Pfad im eigenen Postfach, bei gemeinsamem Postfach im selben Postfach."""
    from eps_produktsuche.einstellungen import Anfrageordner, Einstellungen
    e = Einstellungen()
    assert e.rueckfrage_fuer(e.anfrageordner[0]) == "Posteingang/Anfragen/Rückfrage Kunde"
    sales = Anfrageordner("sales@eps-germany.de/Posteingang/Anfragen/Automatisch", "automatisch", gemeinsam=True)
    assert e.rueckfrage_fuer(sales) == "sales@eps-germany.de/Posteingang/Anfragen/Rückfrage Kunde"
    e.ordner_rueckfrage = "Rückfrage Kunde"                       # nur Name = Unterordner
    assert e.rueckfrage_fuer(sales) == "sales@eps-germany.de/Posteingang/Anfragen/Automatisch/Rückfrage Kunde"
