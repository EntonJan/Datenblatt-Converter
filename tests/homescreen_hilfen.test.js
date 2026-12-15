// node --test tests/homescreen_hilfen.test.js
const test = require("node:test");
const assert = require("node:assert");
const H = require("../src/eps_homescreen/web/hilfen.js");

test("esc entschärft HTML und Attribute", () => {
  assert.strictEqual(H.esc(`<img src=x onerror="a('b')">&`), "&lt;img src=x onerror=&quot;a(&#39;b&#39;)&quot;&gt;&amp;");
  assert.strictEqual(H.esc(null), "");
  assert.strictEqual(H.esc(42), "42");
});

test("Suche: alle Wörter müssen passen, Titelanfang zuerst, je Gruppe begrenzt", () => {
  const e = [
    {gruppe: "Apps", titel: "Weclapp", stichworte: "Web ERP"},
    {gruppe: "Apps", titel: "Webmail", stichworte: "Web E-Mail Hetzner"},
    {gruppe: "Ordner", titel: "Weclapp-Vorbereitung", stichworte: "Importe"},
    {gruppe: "Apps", titel: "SelectLine", stichworte: "Programm"},
  ];
  assert.deepStrictEqual(H.filtern(e, "wec").map(x => x.titel), ["Weclapp", "Weclapp-Vorbereitung"]);
  assert.deepStrictEqual(H.filtern(e, "web mail").map(x => x.titel), ["Webmail"]);
  assert.strictEqual(H.filtern(e, "xyz").length, 0);
  assert.strictEqual(H.filtern(e, "", 1).length, 2);   // ohne Text: je Gruppe begrenzt
  assert.deepStrictEqual(H.filtern([{gruppe: "A", titel: "Übersicht"}], "uber").map(x => x.titel), ["Übersicht"]);
});

test("Gruß nach Uhrzeit", () => {
  assert.strictEqual(H.gruss(8), "Guten Morgen");
  assert.strictEqual(H.gruss(13), "Hallo");
  assert.strictEqual(H.gruss(20), "Guten Abend");
});
