"""Zahlungs- und Lieferbedingungen in Weclapp anlegen (statt ~70 Formulare von Hand).

Quelle: Zahlungs-und-Lieferbedingungen_Weclapp.xlsx (Stammdaten-Export\\Ergebnis), nur Zeilen mit Empfehlung „Anlegen …“.
Name in Weclapp = „<SL-Nr.> – <Bezeichnung>“ – genau so heißen die Bedingungen in den Kunden-/Lieferanten-/Interessenten-
Importdateien, sonst findet der Import sie nicht.

Weclapp-API: Zahlungsbedingung = /termOfPayment (numberOfDays, dueDateOption, conditions = Skonto),
Lieferbedingung = /shipmentMethod (an Kunde/Lieferant als customer-/supplierShipmentMethodId).
Ablauf wie bei den technischen Werten: Vorschau (nur lesen) → eine Bedingung testweise anlegen → alle anlegen.
Bereits vorhandene Namen werden übersprungen – der Lauf kann gefahrlos wiederholt werden.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .weclapp import WeclappFehler, _liste

PFAD_ZAHLUNG = "/termOfPayment"
PFAD_LIEFER = "/shipmentMethod"


@dataclass
class Bedingung:
    art: str                      # "zahlung" | "liefer"
    nummer: str
    name: str
    daten: dict
    hinweis: str = ""

    @property
    def pfad(self) -> str:
        return PFAD_ZAHLUNG if self.art == "zahlung" else PFAD_LIEFER

    @property
    def art_text(self) -> str:
        return "Zahlungsbedingung" if self.art == "zahlung" else "Lieferbedingung"


@dataclass
class Plan:
    neu: list[Bedingung] = field(default_factory=list)
    vorhanden: list[Bedingung] = field(default_factory=list)


def _zahl(x) -> float:
    try:
        return float(str(x).replace(",", ".")) if x not in (None, "") else 0.0
    except ValueError:
        return 0.0


def _txt(x) -> str:
    return "" if x is None else str(x).strip()


def aus_excel(pfad: str | Path) -> list[Bedingung]:
    """Bedingungen mit Empfehlung „Anlegen …“ aus der Excel-Datei (Blätter Zahlungsbedingungen / Lieferbedingungen)."""
    import openpyxl
    wb = openpyxl.load_workbook(pfad, read_only=True, data_only=True)
    erg: list[Bedingung] = []
    for blatt, art in (("Zahlungsbedingungen", "zahlung"), ("Lieferbedingungen", "liefer")):
        if blatt not in wb.sheetnames:
            raise WeclappFehler(f"Blatt „{blatt}“ fehlt in {Path(pfad).name}.")
        zeilen = list(wb[blatt].iter_rows(values_only=True))
        kopf = [_txt(k) for k in zeilen[0]]
        sp = {k: i for i, k in enumerate(kopf)}
        for pflicht in ("SL-Nr.", "Bezeichnung (SelectLine)", "Empfehlung"):
            if pflicht not in sp:
                raise WeclappFehler(f"Spalte „{pflicht}“ fehlt im Blatt „{blatt}“.")
        for z in zeilen[1:]:
            if not z or not _txt(z[sp["SL-Nr."]]):
                continue
            if not _txt(z[sp["Empfehlung"]]).lower().startswith("anlegen"):
                continue
            nr, bez = _txt(z[sp["SL-Nr."]]), _txt(z[sp["Bezeichnung (SelectLine)"]])
            name = f"{nr} – {bez}"
            if art == "zahlung":
                tage = int(_zahl(z[sp["Zahlungsziel Tage"]])) if "Zahlungsziel Tage" in sp else 0
                sk_tage = int(_zahl(z[sp["Skonto Tage"]])) if "Skonto Tage" in sp else 0
                sk_proz = _zahl(z[sp["Skonto %"]]) if "Skonto %" in sp else 0.0
                daten = {"name": name, "numberOfDays": tage, "dueDateOption": "PERIOD" if tage > 0 else "IMMEDIATE"}
                zusatz = _txt(z[sp["Zusatz"]]) if "Zusatz" in sp else ""
                if zusatz:
                    daten["description"] = zusatz
                if sk_proz > 0 and sk_tage > 0:
                    daten["conditions"] = [{"name": f"{sk_proz:g} % Skonto", "numberOfDays": sk_tage,
                                            "discountPercentage": sk_proz}]
                hinweis = _txt(z[sp["Prüfen (Text ≠ Werte)"]]) if "Prüfen (Text ≠ Werte)" in sp else ""
            else:
                incoterm = _txt(z[sp["Incoterm (Vorschlag)"]]) if "Incoterm (Vorschlag)" in sp else ""
                daten = {"name": name, "active": True}
                if incoterm:
                    daten["description"] = f"Incoterm: {incoterm}"
                hinweis = ""
            erg.append(Bedingung(art, nr, name, daten, hinweis))
    return erg


def _namen(t, pfad: str) -> set[str]:
    namen, seite = set(), 1
    while True:
        teil = _liste(t("GET", pfad, {"page": seite, "pageSize": 200}))
        namen |= {str(x.get("name", "")).strip() for x in teil}
        if len(teil) < 200:
            return namen
        seite += 1


def planen(t, bedingungen: list[Bedingung]) -> Plan:
    """Nur lesen: welche Bedingungen gibt es in Weclapp schon (gleicher Name), welche sind neu?"""
    vorhanden = {"zahlung": _namen(t, PFAD_ZAHLUNG), "liefer": _namen(t, PFAD_LIEFER)}
    plan = Plan()
    for b in bedingungen:
        (plan.vorhanden if b.name in vorhanden[b.art] else plan.neu).append(b)
    return plan


def anlegen(t, b: Bedingung) -> dict:
    return t("POST", b.pfad, daten=b.daten)


def alle_anlegen(t, bedingungen: list[Bedingung], fortschritt=None) -> tuple[int, list[str]]:
    """Legt an; ein Fehler bricht nicht ab, sondern wird gesammelt. → (angelegt, Fehlerliste)."""
    ok, fehler = 0, []
    for i, b in enumerate(bedingungen, 1):
        try:
            anlegen(t, b)
            ok += 1
        except Exception as ex:  # noqa: BLE001 – Weclapp-Meldung soll im Dialog stehen
            fehler.append(f"{b.art_text} {b.name}: {ex}")
        if fortschritt:
            fortschritt(i, len(bedingungen))
    return ok, fehler


def zusammenfassung(plan: Plan) -> str:
    def zahl(lst, art):
        return sum(1 for b in lst if b.art == art)
    z = [f"Neu anzulegen: {zahl(plan.neu, 'zahlung')} Zahlungsbedingungen, {zahl(plan.neu, 'liefer')} Lieferbedingungen",
         f"Schon in Weclapp (gleicher Name, wird übersprungen): {zahl(plan.vorhanden, 'zahlung')} + {zahl(plan.vorhanden, 'liefer')}", ""]
    for b in plan.neu:
        if b.art == "zahlung":
            sk = b.daten.get("conditions")
            extra = f"{b.daten['numberOfDays']} Tage" + (f", {sk[0]['numberOfDays']} Tage {sk[0]['discountPercentage']:g} % Skonto" if sk else "")
        else:
            extra = b.daten.get("description", "")
        z.append(f"  {b.art_text}: {b.name}  ({extra})" + (f"  ⚠ {b.hinweis}" if b.hinweis else ""))
    return "\n".join(z)
