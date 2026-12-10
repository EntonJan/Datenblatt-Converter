"""Dialog „Zahlungs- und Lieferbedingungen in Weclapp anlegen“ (Einstellungen → Weclapp).

1. Excel wählen → 2. Vorschau (nur lesen) → 3. eine Bedingung testweise anlegen → 4. alle anlegen. Angelegt wird nur nach
Klick und Bestätigung; die Logik steht in weclapp_bedingungen.py."""
from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from . import thema as TH, weclapp_bedingungen as B, weclapp_dialog as WD


class BedingungenDialog(ctk.CTkToplevel):
    def __init__(self, app, einstellungen):
        super().__init__(app, fg_color=TH.BG)
        self.app, self.einst = app, einstellungen
        demo = einstellungen.weclapp_adresse.lower() == "demo"
        self.title("Zahlungs- und Lieferbedingungen anlegen" + ("  –  DEMO" if demo else ""))
        self.transient(app)
        self.geometry("900x640")
        self.minsize(700, 480)
        self.bedingungen: list[B.Bedingung] = []
        self.plan: B.Plan | None = None
        self.test_ok = False
        self.beschaeftigt = False

        fr = ctk.CTkFrame(self, fg_color="transparent")
        fr.pack(fill="both", expand=True, padx=18, pady=(16, 0))
        TH.text(fr, "Legt die Bedingungen mit Empfehlung „Anlegen“ aus Zahlungs-und-Lieferbedingungen_Weclapp.xlsx in Weclapp an. "
                    "Der Name ist „Nr. – Bezeichnung“, genau wie in den Importdateien. Vorhandene Namen werden übersprungen.",
                12, farbe=TH.GRAU, anchor="w", justify="left", wraplength=840).pack(fill="x")
        z1 = ctk.CTkFrame(fr, fg_color="transparent")
        z1.pack(fill="x", pady=(10, 0))
        TH.knopf(z1, "1. Excel wählen …", self.datei_waehlen, height=32).pack(side="left")
        self.datei_lbl = TH.text(z1, "noch keine Datei", 12, farbe=TH.GRAU, anchor="w")
        self.datei_lbl.pack(side="left", padx=10)
        z2 = ctk.CTkFrame(fr, fg_color="transparent")
        z2.pack(fill="x", pady=(10, 0))
        self.knopf_vorschau = TH.knopf(z2, "2. Vorschau", self.vorschau, height=32, state="disabled")
        self.knopf_vorschau.pack(side="left")
        self.knopf_test = TH.knopf(z2, "3. Eine testweise anlegen …", self.testen, height=32, state="disabled")
        self.knopf_test.pack(side="left", padx=8)
        self.knopf_alle = TH.knopf(z2, "4. Alle anlegen …", self.alle, haupt=True, height=34, state="disabled")
        self.knopf_alle.pack(side="left", padx=8)
        self.ausgabe = ctk.CTkTextbox(fr, font=TH.schrift(12), fg_color=TH.EINGABE, text_color=TH.TEXT,
                                      border_color=TH.RAND, border_width=1, wrap="word")
        self.ausgabe.pack(fill="both", expand=True, pady=(12, 0))
        unten = ctk.CTkFrame(self, fg_color="transparent")
        unten.pack(fill="x", padx=18, pady=12)
        TH.knopf(unten, "Schließen", self.destroy, width=110).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(80, self.lift)
        self._schreibe("Schritt 1: Zahlungs-und-Lieferbedingungen_Weclapp.xlsx wählen (Stammdaten-Export\\Ergebnis).")

    def _schreibe(self, text: str):
        self.ausgabe.configure(state="normal")
        self.ausgabe.delete("1.0", "end")
        self.ausgabe.insert("1.0", text)
        self.ausgabe.configure(state="disabled")

    def _knoepfe(self):
        an = not self.beschaeftigt
        self.knopf_vorschau.configure(state="normal" if an and self.bedingungen else "disabled")
        self.knopf_test.configure(state="normal" if an and self.plan and self.plan.neu else "disabled")
        self.knopf_alle.configure(state="normal" if an and self.plan and self.plan.neu and self.test_ok else "disabled")

    def _verbindung(self):
        return WD.verbindung(self.einst, self.app.geraete).t

    def datei_waehlen(self):
        pfad = filedialog.askopenfilename(parent=self, title="Zahlungs-und-Lieferbedingungen_Weclapp.xlsx wählen",
                                          filetypes=[("Excel", "*.xlsx")])
        if not pfad:
            return
        try:
            self.bedingungen = B.aus_excel(pfad)
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror("Bedingungen", f"Datei nicht lesbar: {ex}", parent=self)
            return
        self.plan, self.test_ok = None, False
        n_z = sum(1 for b in self.bedingungen if b.art == "zahlung")
        self.datei_lbl.configure(text=f"{Path(pfad).name}: {n_z} Zahlungs-, {len(self.bedingungen) - n_z} Lieferbedingungen")
        self._schreibe("Datei gelesen. Schritt 2: Vorschau (liest nur aus Weclapp).")
        self._knoepfe()

    def vorschau(self):
        self.beschaeftigt = True
        self._knoepfe()
        self._schreibe("Lese vorhandene Bedingungen aus Weclapp … (nur lesen)")

        def danach(plan, fehler):
            self.beschaeftigt = False
            if fehler:
                self._schreibe(f"Fehler: {fehler}")
            else:
                self.plan = plan
                self._schreibe(B.zusammenfassung(plan) + "\n\nNichts wurde verändert. Schritt 3: eine Bedingung testweise anlegen.")
            self._knoepfe()
        WD._hintergrund(self, lambda: B.planen(self._verbindung(), self.bedingungen), danach)

    def testen(self):
        b = next((x for x in self.plan.neu if x.art == "zahlung" and x.daten.get("conditions")),
                 next((x for x in self.plan.neu if x.art == "zahlung"), self.plan.neu[0]))
        if not messagebox.askyesno("Test", f"{b.art_text} „{b.name}“ in Weclapp anlegen?\n\nWeclapp: {self.einst.weclapp_adresse}",
                                   parent=self):
            return
        self.beschaeftigt = True
        self._knoepfe()

        def danach(_, fehler):
            self.beschaeftigt = False
            if fehler:
                self._schreibe(f"FEHLER beim Anlegen von „{b.name}“:\n{fehler}\n\n"
                               "Bitte den Text an Claude schicken – so sehen wir, was Weclapp ablehnt.")
            else:
                self.plan.neu.remove(b)
                self.plan.vorhanden.append(b)
                self.test_ok = True
                self._schreibe(f"Angelegt: {b.art_text} „{b.name}“. Bitte in Weclapp ansehen (Tage/Skonto). "
                               f"Passt es, Schritt 4: alle anlegen ({len(self.plan.neu)} übrig).")
            self._knoepfe()
        WD._hintergrund(self, lambda: B.anlegen(self._verbindung(), b), danach)

    def alle(self):
        zu = list(self.plan.neu)
        if not messagebox.askyesno("Alle anlegen", f"{len(zu)} Bedingungen in Weclapp anlegen?\n\nWeclapp: {self.einst.weclapp_adresse}\n\n"
                                   "Der Lauf kann wiederholt werden (vorhandene werden übersprungen).", icon="warning", parent=self):
            return
        self.beschaeftigt = True
        self._knoepfe()
        self._schreibe(f"Lege {len(zu)} Bedingungen an …")

        def danach(erg, fehler):
            self.beschaeftigt = False
            if fehler:
                self._schreibe(f"FEHLER: {fehler}")
            else:
                ok, f = erg
                text = f"Fertig: {ok} angelegt."
                if f:
                    text += f"\n\n{len(f)} Fehler:\n" + "\n".join(f[:40])
                self._schreibe(text + "\n\nZur Kontrolle die Vorschau noch einmal starten: „Neu anzulegen“ sollte 0 sein.")
                self.plan = None
            self._knoepfe()
        WD._hintergrund(self, lambda: B.alle_anlegen(self._verbindung(), zu), danach)
