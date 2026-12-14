"""Weclapp-Start-Checkliste als Seitenleiste rechts im Hauptfenster (ab 1.5.3, neu in 1.6.3).

Grün = erledigt, Rot = offen. Jeder Punkt lässt sich per Klick umschalten (rot ↔ grün); die eigenen Häkchen stehen in
weclapp-starttag.json im Datenordner und haben immer Vorrang. Ohne eigenes Häkchen gilt der Standard aus der Liste
bzw. – bei einigen Punkten – was das Programm selbst erkennt (Token eingetragen, Datenquelle Weclapp, „Verbindung
testen“, Probevorgang).

Die Liste selbst kommt aus checkliste/weclapp-start.json im GitHub-Repo (beim Start im Hintergrund geladen, im
Datenordner zwischengespeichert). So lässt sie sich aktualisieren, ohne eine neue Version zu bauen. Ohne Internet gilt
die zuletzt geladene Liste, sonst die eingebaute (PUNKTE unten = Stand der Datei bei Erstellung dieser Version).
"""
from __future__ import annotations

import json
import os
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import customtkinter as ctk

from . import thema as TH

DATEI = "weclapp-starttag.json"                 # eigene Häkchen
LISTE_DATEI = "weclapp-checkliste.json"         # zwischengespeicherte Liste aus dem Repo
LISTE_URL = "https://raw.githubusercontent.com/EntonJan/Datenblatt-Converter/main/checkliste/weclapp-start.json"


@dataclass(frozen=True)
class Punkt:
    id: str
    gruppe: str
    titel: str
    detail: str
    wer: str
    standard: bool = False                  # Stand laut Liste, solange man nichts selbst anklickt
    auto: str | None = None                 # Name einer Erkennung in AUTO


def _eingetragen(app) -> bool:
    e = app.einstellungen
    adresse = (e.weclapp_adresse or "").strip()
    if not adresse or adresse.lower() == "demo":
        return False
    try:
        from . import zugang
        return bool(zugang.laden(adresse))
    except Exception:  # noqa: BLE001 – Anmeldeinformationsverwaltung nicht erreichbar
        return False


def _weclapp_daten(app) -> bool:
    return getattr(app.einstellungen, "datenquelle", "") == "weclapp"


AUTO: dict[str, Callable] = {"eingetragen": _eingetragen, "weclapp_daten": _weclapp_daten}

V, K, E, P, D = ("Schon erledigt", "Klären (Chef)", "In Weclapp einrichten", "Produktsuche anbinden", "Danach")
PUNKTE: list[Punkt] = [
    Punkt("v-anbindung", V, "Weclapp-Anbindung der Produktsuche", "Kunde, Artikel + EK, Angebot, Herstelleranfrage", "Claude", True),
    Punkt("v-token", V, "Token sicher speichern", "Windows-Anmeldeinformationsverwaltung", "Claude", True),
    Punkt("v-paket", V, "Paket ERP Handel, Echtsystem läuft", "Testsystem wurde übernommen", "Chef", True),
    Punkt("v-nummern", V, "Artikelnummern festgelegt", "2xxxxx–7xxxxx nach Gerätetyp, Optionen 80xyyy", "Chef + Enton", True),
    Punkt("v-feldliste", V, "Feldliste", "Weclapp-Feldliste.xlsx: 117 + 10 Felder", "Claude", True),
    Punkt("v-importpaket", V, "Import-Paket", "913 Geräte, 86 Optionen, Serien (Stand 14.12.)", "Claude", True),
    Punkt("v-lieferanten", V, "Lieferanten-Importdatei", "Weclapp-Lieferanten.csv", "Claude", True),
    Punkt("v-belege", V, "Belegvorlagen + Signatur-Vorlage", "14 Muster, Anleitung, Hintergrundbild", "Claude", True),
    Punkt("k-vk", K, "Verkaufspreis-Formel EK → VK", "wird am Artikel in Weclapp hinterlegt", "Chef"),
    Punkt("k-einrichter", K, "Wer richtet Weclapp ein, wer hat welche Rechte?", "Benutzer, Rollen, Freigaben", "Chef"),
    Punkt("k-altartikel", K, "Nummern der Altartikel freigeben", "258 Vorschläge (Weclapp-Geraete-Altartikel-Vorschlag.csv)", "Chef"),
    Punkt("k-500010", K, "Neue Nummer für 500010 (E/PS 812-150)", "fehlt noch im Import", "Chef"),
    Punkt("k-e-artikel", K, "E-Artikel übernehmen?", "430 Artikel seit 2020 (Weclapp-E-Artikel.csv)", "Chef"),
    Punkt("k-erechnung", K, "E-Rechnung ab 01.01.2027", "über 800.000 € Umsatz? ZUGFeRD aus Weclapp", "Chef / Steuerberater"),
    Punkt("k-pflicht", K, "Pflichtangaben für Belege und Mails", "Geschäftsführer, HRB, USt-IdNr., Bank, Sitz", "Chef"),
    Punkt("k-incoterms", K, "Lieferbedingung Export", "Vorschlag FCA Augsburg", "Chef"),
    Punkt("e-warengruppen", E, "Warengruppen anlegen", "7 Namen exakt laut LIESMICH", "Enton"),
    Punkt("t2", E, "Artikelfelder laut Feldliste", "Stand 18.11.: 23 von 117 angelegt", "Enton"),
    Punkt("e-serie-feld", E, "Zusatzfeld eps_serie anlegen", "Text, Bezeichnung „Warenuntergruppe / Serie“", "Enton"),
    Punkt("e-optionen", E, "01_Optionsartikel_86.csv importieren", "danach alte Optionsartikel deaktivieren", "Enton"),
    Punkt("t3", E, "02_Geraete_913.csv importieren", "Stichprobe 3–5 Artikel, Zahlen je Warengruppe prüfen", "Enton"),
    Punkt("e-serie", E, "03_eps_serie_913.csv importieren", "Zusatzfelder (CSV), Objekt Artikel", "Enton"),
    Punkt("e-lieferanten", E, "Lieferanten importieren", "Weclapp-Lieferanten.csv", "Enton"),
    Punkt("e-bezugsquellen", E, "Bezugsquellen (Lieferant + EK je Artikel)", "Datei wird nach dem Lieferanten-Import neu erzeugt", "Enton + Claude"),
    Punkt("e-lager", E, "Lagerbestand übernehmen", "Lager → Inventuren (Export, ausfüllen, Import)", "Enton"),
    Punkt("e-formular", E, "Formularwesen einrichten", "Hintergrund, Logo, Carlito, Fußzeile (Belegvorlagen-LIESMICH)", "Enton"),
    Punkt("e-zugferd", E, "Testrechnung als E-Rechnung prüfen", "ZUGFeRD im Validator: XML da, ohne Fehler", "Enton"),
    Punkt("e-mail", E, "E-Mail-Konten verbinden + Signaturen", "Microsoft 365, je Mitarbeiter", "Alle"),
    Punkt("t4", E, "Benutzer + API-Token je Mitarbeiter", "jeder seinen eigenen", "Einrichter"),
    Punkt("t5", P, "Adresse + Token eintragen", "Einstellungen → Weclapp (erkennt das Programm)", "Enton", auto="eingetragen"),
    Punkt("t6", P, "„Verbindung testen“", "hakt sich bei Erfolg selbst ab", "Enton"),
    Punkt("t7", P, "Probevorgang anlegen", "„In Weclapp vorbereiten …“ → Anlegen", "Enton"),
    Punkt("t8", P, "Feld- und Endpunktnamen abgleichen", "Abweichungen an Claude", "Enton + Claude"),
    Punkt("t9", P, "Testdatensätze löschen", "alles mit [EPS-Produktsuche]", "Enton"),
    Punkt("d2", P, "Datenquelle auf Weclapp umstellen", "Gerätedaten nur noch aus Weclapp (erkennt das Programm)", "Enton", auto="weclapp_daten"),
    Punkt("d1", D, "Übersetzungen DE/EN prüfen", "Beschreibungen, Auswahlwerte", "Enton"),
    Punkt("d-farben", D, "Farbschema im Postfach einführen", "Kategorien anlegen, Kürzel festlegen", "Team"),
    Punkt("d3", D, "Kollegen einrichten", "Programm, Token, Kurzanleitung", "Enton"),
]
SELBST = {"t6", "t7"}                     # setzt das Programm nach erfolgreichem Test / Probevorgang


def als_json(punkte: list[Punkt] = PUNKTE, stand: str = "") -> dict:
    """Die Liste im Format von checkliste/weclapp-start.json."""
    aus = []
    for p in punkte:
        d = {"id": p.id, "gruppe": p.gruppe, "titel": p.titel, "detail": p.detail, "wer": p.wer}
        if p.standard:
            d["standard"] = True
        if p.auto:
            d["auto"] = p.auto
        aus.append(d)
    return {"format": 1, "stand": stand, "punkte": aus}


def aus_json(d) -> list[Punkt] | None:
    """Liste aus der JSON-Datei; None, wenn sie unbrauchbar ist (dann gilt die bisherige)."""
    try:
        if int(d.get("format", 0)) != 1:
            return None
        punkte, ids = [], set()
        for x in d["punkte"]:
            pid = str(x["id"]).strip()
            if not pid or pid in ids:
                return None
            ids.add(pid)
            auto = x.get("auto")
            punkte.append(Punkt(pid, str(x.get("gruppe", "")), str(x["titel"]), str(x.get("detail", "")),
                                str(x.get("wer", "")), bool(x.get("standard", False)), auto if auto in AUTO else None))
        return punkte or None
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def liste_laden(ordner: Path) -> list[Punkt]:
    """Zuletzt geladene Liste aus dem Datenordner, sonst die eingebaute."""
    try:
        p = aus_json(json.loads((Path(ordner) / LISTE_DATEI).read_text(encoding="utf-8")))
        if p:
            return p
    except (OSError, ValueError):
        pass
    return list(PUNKTE)


def liste_holen(ordner: Path, timeout: float = 6.0) -> list[Punkt] | None:
    """Aktuelle Liste aus dem Repo holen und zwischenspeichern; None ohne Internet oder bei kaputter Datei."""
    try:
        req = urllib.request.Request(LISTE_URL, headers={"User-Agent": "EPS-Produktsuche"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            roh = r.read(512_000).decode("utf-8")
        punkte = aus_json(json.loads(roh))
    except Exception:  # noqa: BLE001 – offline, Proxy, kaputte Datei: alte Liste behalten
        return None
    if punkte:
        try:
            ziel = Path(ordner) / LISTE_DATEI
            tmp = ziel.with_suffix(".tmp")
            tmp.write_text(roh, encoding="utf-8")
            os.replace(tmp, ziel)
        except OSError:
            pass
    return punkte


class Stand:
    """Eigene Häkchen je Punkt (True = grün, False = rot) in weclapp-starttag.json; sie gehen immer vor."""

    def __init__(self, pfad: Path):
        self.pfad = Path(pfad)
        self.status: dict[str, bool] = {}
        try:
            d = json.loads(self.pfad.read_text(encoding="utf-8"))
            for k, v in (d.get("erledigt") or {}).items():          # Format bis 1.6.2: nur erledigte Punkte
                if v:
                    self.status[k] = True
            for k, v in (d.get("status") or {}).items():
                self.status[k] = bool(v)
        except (OSError, ValueError, AttributeError):
            pass

    @property
    def erledigt(self) -> dict[str, bool]:
        return {k: True for k, v in self.status.items() if v}

    def setzen(self, pid: str, an: bool | None) -> None:
        """an=True/False: eigenes Häkchen; None: zurück auf den Standard der Liste."""
        if an is None:
            self.status.pop(pid, None)
        else:
            self.status[pid] = bool(an)
        try:
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.pfad.with_suffix(".tmp")
            tmp.write_text(json.dumps({"status": self.status}, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.pfad)
        except OSError:
            pass

    def gruen(self, p: Punkt, app) -> bool:
        if p.id in self.status:
            return self.status[p.id]
        if p.auto and p.auto in AUTO:
            try:
                if AUTO[p.auto](app):
                    return True
            except Exception:  # noqa: BLE001
                pass
        return p.standard

    def umschalten(self, p: Punkt, app) -> bool:
        neu = not self.gruen(p, app)
        self.setzen(p.id, neu)
        return neu

    def zaehlen(self, app, punkte: list[Punkt] | None = None) -> tuple[int, int]:
        punkte = PUNKTE if punkte is None else punkte
        ok = sum(1 for p in punkte if self.gruen(p, app))
        return ok, len(punkte)


class StarttagLeiste(ctk.CTkFrame):
    """Rechte Seitenleiste. Einklappbar; jeder Punkt per Klick rot ↔ grün. Alles grün → klappt sich ein."""

    BREITE = 300

    def __init__(self, master, app):
        super().__init__(master, fg_color=TH.SEITE, corner_radius=0, width=self.BREITE)
        self.app = app
        self.ordner = app.pfad.parent
        self.stand = Stand(self.ordner / DATEI)
        self.punkte = liste_laden(self.ordner)
        self.offen = True
        kopf = ctk.CTkFrame(self, fg_color="transparent")
        kopf.pack(fill="x", padx=14, pady=(16, 6))
        self.titel = TH.text(kopf, "Weclapp-Start", 15, True, anchor="w")
        self.titel.pack(side="left")
        self.zu_knopf = ctk.CTkButton(kopf, text="›", width=28, height=28, corner_radius=6, fg_color="transparent",
                                      hover_color=TH.KNOPF_HOVER, text_color=TH.GRAU, font=TH.schrift(16, True),
                                      command=self.umschalten)
        self.zu_knopf.pack(side="right")
        self.zahl = TH.text(self, "", 12, farbe=TH.GRAU, anchor="w")
        self.zahl.pack(fill="x", padx=14)
        self.balken = ctk.CTkProgressBar(self, height=6, progress_color=TH.GRUEN_RAND, fg_color=("#FDE2E1", "#4A1616"))
        self.balken.pack(fill="x", padx=14, pady=(6, 2))
        self.hinweis = TH.text(self, "Klick auf einen Punkt: rot ↔ grün", 11, farbe=TH.GRAU, anchor="w")
        self.hinweis.pack(fill="x", padx=14, pady=(0, 6))
        self.liste = ctk.CTkScrollableFrame(self, fg_color="transparent", width=self.BREITE - 20)
        self.liste.pack(fill="both", expand=True, padx=(6, 2), pady=(0, 10))
        self.zeilen: dict[str, tuple] = {}
        self._aufbauen()
        threading.Thread(target=self._nachladen, daemon=True).start()

    # ------------------------------------------------------------------
    def _aufbauen(self):
        for w in self.liste.winfo_children():
            w.destroy()
        self.zeilen = {}
        gruppe = None
        for p in self.punkte:
            if p.gruppe != gruppe:
                gruppe = p.gruppe
                TH.text(self.liste, gruppe.upper(), 10, True, farbe=TH.GRAU, anchor="w").pack(fill="x", padx=8, pady=(10, 2))
            z = ctk.CTkFrame(self.liste, fg_color=TH.FLAECHE, corner_radius=8, border_width=1, border_color=TH.RAND,
                             cursor="hand2")
            z.pack(fill="x", padx=4, pady=2)
            marke = ctk.CTkButton(z, text="", width=22, height=22, corner_radius=6, font=TH.schrift(12, True),
                                  command=lambda pid=p.id: self.klick(pid))
            marke.pack(side="left", padx=(8, 8), pady=8, anchor="n")
            txt = ctk.CTkFrame(z, fg_color="transparent", cursor="hand2")
            txt.pack(side="left", fill="x", expand=True, pady=6, padx=(0, 8))
            t1 = TH.text(txt, p.titel, 12, True, anchor="w", justify="left", wraplength=210, cursor="hand2")
            t1.pack(fill="x")
            t2 = TH.text(txt, f"{p.detail} · {p.wer}" if p.detail else p.wer, 11, farbe=TH.GRAU, anchor="w",
                         justify="left", wraplength=210, cursor="hand2")
            t2.pack(fill="x")
            for w in (z, txt, t1, t2):                         # ganze Zeile anklickbar
                w.bind("<Button-1>", lambda _e, pid=p.id: self.klick(pid))
            self.zeilen[p.id] = (p, z, marke)

    def _nachladen(self):
        neu = liste_holen(self.ordner)
        if neu and neu != self.punkte:
            try:
                self.after(0, lambda: self._liste_setzen(neu))
            except RuntimeError:                                  # Fenster schon zu
                pass

    def _liste_setzen(self, punkte: list[Punkt]):
        self.punkte = punkte
        self._aufbauen()
        self.aktualisieren()

    def klick(self, pid: str):
        if pid in self.zeilen:
            self.stand.umschalten(self.zeilen[pid][0], self.app)
            self.aktualisieren()

    def melden(self, pid: str):
        """Das Programm meldet einen erledigten Schritt (Verbindung testen, Probevorgang)."""
        if self.stand.status.get(pid) is not True:
            self.stand.setzen(pid, True)
        self.aktualisieren()

    def umschalten(self):
        self.offen = not self.offen
        if self.offen:
            self.zahl.pack(fill="x", padx=14)
            self.balken.pack(fill="x", padx=14, pady=(6, 2))
            self.hinweis.pack(fill="x", padx=14, pady=(0, 6))
            self.liste.pack(fill="both", expand=True, padx=(6, 2), pady=(0, 10))
            self.titel.configure(text="Weclapp-Start")
            self.configure(width=self.BREITE)
            self.zu_knopf.configure(text="›")
        else:
            for w in (self.liste, self.zahl, self.balken, self.hinweis):
                w.pack_forget()
            ok, n = self.stand.zaehlen(self.app, self.punkte)
            self.titel.configure(text=f"{ok}/{n}")
            self.configure(width=70)
            self.zu_knopf.configure(text="‹")

    def aktualisieren(self):
        rot_bg, rot_text = ("#FDE2E1", "#4A1616"), ("#8B1A1A", "#FFB4AB")
        for pid, (p, z, marke) in self.zeilen.items():
            ok = self.stand.gruen(p, self.app)
            z.configure(border_color=TH.GRUEN_RAND if ok else rot_text)
            marke.configure(text="✓" if ok else "!", fg_color=TH.GRUEN_BG if ok else rot_bg,
                            hover_color=TH.GRUEN_BG if ok else rot_bg, text_color=TH.GRUEN if ok else rot_text)
        ok, n = self.stand.zaehlen(self.app, self.punkte)
        self.zahl.configure(text=f"{ok} von {n} erledigt · {n - ok} offen")
        self.balken.set(ok / n if n else 1)
        if ok == n and self.offen:
            self.umschalten()                                     # alles grün: einklappen, bleibt erreichbar
        elif not self.offen:
            self.titel.configure(text=f"{ok}/{n}")
        self.app.starttag_sichtbar(True)
