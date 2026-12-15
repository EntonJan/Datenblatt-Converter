// Reine Hilfsfunktionen (ohne DOM) – im Homescreen und in Node-Tests nutzbar (tests/homescreen_hilfen.test.js)
(function (wurzel) {
  "use strict";
  const ESC = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"};

  /** Text sicher für innerHTML/Attribute machen. */
  function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ESC[c]); }

  /** Kleinbuchstaben, ohne Akzente (ä → a), für die Suche. */
  function norm(s) { return String(s ?? "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }

  /** Punktzahl für einen Eintrag: alle Suchwörter müssen vorkommen; Wortanfang und Titelanfang zählen mehr. */
  function punkte(eintrag, anfrage) {
    const worte = norm(anfrage).split(/\s+/).filter(Boolean);
    if (!worte.length) return 1;
    const titel = norm(eintrag.titel), alles = titel + " " + norm(eintrag.stichworte || "");
    let p = 0;
    for (const w of worte) {
      const i = alles.indexOf(w);
      if (i < 0) return 0;
      p += i === 0 ? 30 : /[\s\-_./]/.test(alles[i - 1]) ? 15 : 5;
    }
    if (titel.startsWith(worte[0])) p += 20;
    return p + (eintrag.gewicht || 0);
  }

  /** Einträge filtern, sortieren und je Gruppe begrenzen. */
  function filtern(eintraege, anfrage, jeGruppe = 6) {
    const mit = eintraege.map(e => ({e, p: punkte(e, anfrage)})).filter(x => x.p > 0);
    mit.sort((a, b) => b.p - a.p);
    const zaehler = {}, aus = [];
    for (const {e} of mit) {
      zaehler[e.gruppe] = (zaehler[e.gruppe] || 0) + 1;
      if (zaehler[e.gruppe] <= jeGruppe) aus.push(e);
    }
    return aus;
  }

  /** Begrüßung nach Uhrzeit. */
  function gruss(stunde) { return stunde < 11 ? "Guten Morgen" : stunde < 17 ? "Hallo" : "Guten Abend"; }

  const H = {esc, norm, punkte, filtern, gruss};
  if (typeof module !== "undefined" && module.exports) module.exports = H; else wurzel.H = H;
})(typeof window !== "undefined" ? window : globalThis);
