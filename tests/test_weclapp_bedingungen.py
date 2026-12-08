"""Zahlungs-/Lieferbedingungen anlegen: Excel lesen, Vorschau, Anlegen (Attrappe), Wiederholung ohne Doppelte."""
import openpyxl

from eps_produktsuche import weclapp_bedingungen as B
from eps_produktsuche.weclapp_attrappe import Attrappe


def _excel(pfad):
    wb = openpyxl.Workbook()
    z = wb.active
    z.title = "Zahlungsbedingungen"
    z.append(["SL-Nr.", "Bezeichnung (SelectLine)", "Zusatz", "Zahlungsziel Tage", "Skonto Tage", "Skonto %",
              "Prüfen (Text ≠ Werte)", "Kunden", "Lieferanten", "Interessenten", "Belege (zu migrieren)", "davon seit 2025",
              "Empfehlung", "Gegenstück DE/EN"])
    z.append(["10", "30 Tage netto", None, 30, 0, 0, None, 226, 27, 35, 10, 5, "Anlegen – an aktiven Adressen hinterlegt", None])
    z.append(["29", "10 Tage 2% Skonto, 30 Tage netto", None, 30, 10, 2, None, 0, 9, 0, 0, 0, "Anlegen – an aktiven Adressen hinterlegt", None])
    z.append(["11", "Vorauskasse bei Neukunden", None, 0, 0, 0, None, 129, 0, 188, 0, 0, "Anlegen – an aktiven Adressen hinterlegt", None])
    z.append(["05", "5 Tage 2% Skonto, 30 Tage netto", None, 30, 8, 2, "Text Skonto 5 Tage, hinterlegt 8", 0, 0, 0, 0, 0,
              "Nicht übernehmen (nie benutzt)", None])
    l = wb.create_sheet("Lieferbedingungen")
    l.append(["SL-Nr.", "Bezeichnung (SelectLine)", "Incoterm (Vorschlag)", "Versandartikel", "Kunden", "Lieferanten",
              "Interessenten", "Belege (zu migrieren)", "davon seit 2025", "Empfehlung", "Gegenstück DE/EN"])
    l.append(["10", "Ab Werk zzgl. Transport und Verpackung", "EXW", "VP", 352, 39, 222, 3115, 825, "Anlegen – an aktiven Adressen hinterlegt", None])
    l.append(["99", "alt", None, None, 0, 0, 0, 0, 0, "Nur für Altbelege (seit 2020)", None])
    wb.save(pfad)


def test_excel_lesen_nur_anlegen_und_namen_wie_import(tmp_path):
    p = tmp_path / "b.xlsx"
    _excel(p)
    b = B.aus_excel(p)
    namen = [x.name for x in b]
    assert namen == ["10 – 30 Tage netto", "29 – 10 Tage 2% Skonto, 30 Tage netto", "11 – Vorauskasse bei Neukunden",
                     "10 – Ab Werk zzgl. Transport und Verpackung"]
    z10, z29, z11, l10 = b
    assert z10.daten == {"name": "10 – 30 Tage netto", "numberOfDays": 30, "dueDateOption": "PERIOD"}
    assert z29.daten["conditions"] == [{"name": "2 % Skonto", "numberOfDays": 10, "discountPercentage": 2.0}]
    assert z11.daten["dueDateOption"] == "IMMEDIATE" and z11.daten["numberOfDays"] == 0
    assert l10.art == "liefer" and l10.pfad == "/shipmentMethod" and l10.daten["description"] == "Incoterm: EXW"


def test_vorschau_anlegen_und_wiederholen(tmp_path):
    p = tmp_path / "b.xlsx"
    _excel(p)
    b = B.aus_excel(p)
    w = Attrappe()
    w.daten["termOfPayment"] = [{"id": "1", "name": "10 – 30 Tage netto"}]
    w.daten["shipmentMethod"] = []
    plan = B.planen(w, b)
    assert [x.name for x in plan.vorhanden] == ["10 – 30 Tage netto"] and len(plan.neu) == 3
    assert all(m == "GET" for m, _ in w.aufrufe)                      # Vorschau liest nur
    assert "Neu anzulegen: 2 Zahlungsbedingungen, 1 Lieferbedingungen" in B.zusammenfassung(plan)
    ok, fehler = B.alle_anlegen(w, plan.neu)
    assert ok == 3 and not fehler and len(w.daten["termOfPayment"]) == 3 and len(w.daten["shipmentMethod"]) == 1
    assert not B.planen(w, b).neu                                     # zweiter Lauf: nichts mehr neu


def test_fehler_bricht_nicht_ab():
    def transport(methode, pfad, params=None, daten=None):
        if methode == "POST" and "Skonto" in daten["name"]:
            raise RuntimeError("Weclapp meldet 400")
        return {"id": "x"}
    b = [B.Bedingung("zahlung", "29", "29 – 2% Skonto", {"name": "29 – 2% Skonto"}),
         B.Bedingung("liefer", "10", "10 – Ab Werk", {"name": "10 – Ab Werk"})]
    ok, fehler = B.alle_anlegen(transport, b)
    assert ok == 1 and len(fehler) == 1 and "400" in fehler[0]
