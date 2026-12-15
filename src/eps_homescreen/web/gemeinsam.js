// Verbindung zur App (QWebChannel), Meldungen und gemeinsamer Ordnerbaum. Braucht hilfen.js (H.esc).
let eps = null;
const bereit = new Promise((ok, fehler) => {
  if (!window.qt || !window.QWebChannel) { fehler(new Error("Nur im EPS-Homescreen verfügbar")); return; }
  new QWebChannel(qt.webChannelTransport, ch => { eps = ch.objects.eps; ok(eps); });
});
bereit.catch(() => {});

/** Aufruf in die App, mit Zeitlimit – die Seite hängt nie dauerhaft. */
function ruf(name, ...args) {
  return bereit.then(b => new Promise((ok, fehler) => {
    const t = setTimeout(() => fehler(new Error("Keine Antwort von der App (" + name + ")")), 15000);
    b[name](...args, wert => { clearTimeout(t); ok(wert); });
  }));
}

/** Wie ruf, aber JSON lesen und Fehler der App ({fehler}) als Ausnahme werfen. */
async function rufJson(name, ...args) {
  const d = JSON.parse(await ruf(name, ...args));
  if (d && !Array.isArray(d) && d.fehler) throw new Error(d.fehler);
  return d;
}

function toast(text) {
  let e = document.getElementById("toast");
  if (!e) {
    e = document.createElement("div"); e.id = "toast"; e.className = "toast";
    e.setAttribute("role", "status"); e.setAttribute("aria-live", "polite"); document.body.appendChild(e);
  }
  e.textContent = text; e.classList.add("an"); clearTimeout(e._t); e._t = setTimeout(() => e.classList.remove("an"), 3000);
}

/** Zustandsanzeige in einem Bereich: laden | leer | fehler. */
function zustand(box, art, text, nochmal) {
  box.innerHTML = "";
  const d = document.createElement(box.tagName === "UL" ? "li" : "div"); d.className = "zustand " + art;
  if (art === "laden") d.innerHTML = `<span class="spinner" aria-hidden="true"></span>`;
  const t = document.createElement("span"); t.textContent = text; d.appendChild(t);
  if (nochmal) { const b = document.createElement("button"); b.className = "link"; b.textContent = "Erneut versuchen"; b.onclick = nochmal; d.appendChild(b); }
  box.appendChild(d);
}

const SYM = {".pdf":"📕",".xlsx":"📗",".xls":"📗",".xlsm":"📗",".csv":"📗",".docx":"📘",".doc":"📘",".pptx":"📙",".exe":"⚙️",".bat":"⚙️",
  ".html":"🌐",".htm":"🌐",".zip":"🗜️",".msg":"✉️",".eml":"✉️",".lnk":"🔗",".url":"🔗",".json":"🧾",".md":"📝",".txt":"📝",".py":"🐍",
  ".js":"📜",".png":"🖼️",".jpg":"🖼️",".jpeg":"🖼️"};
const symbol = e => e.ordner ? "📁" : (SYM[e.endung] || "📄");

// Lazy-Baum: Unterordner werden erst beim Aufklappen gelesen (immer aktuell). Tastatur: Tab + Enter/Leertaste.
function knoten(e) {
  const li = document.createElement("li"); li.dataset.name = (e.name || "").toLowerCase(); li.setAttribute("role", "treeitem");
  const z = document.createElement("div"); z.className = "eintrag"; z.tabIndex = 0;
  z.innerHTML = `<span class="pfeil" aria-hidden="true">${e.ordner ? "▶" : ""}</span><span aria-hidden="true">${symbol(e)}</span>` +
                `<span class="nm" title="${H.esc(e.pfad)}">${H.esc(e.name)}</span>`;
  z.setAttribute("aria-label", (e.ordner ? "Ordner " : "Datei ") + e.name);
  const knopf = (txt, fn) => { const b = document.createElement("button"); b.className = "aktion"; b.textContent = txt; b.onclick = ev => { ev.stopPropagation(); fn(); }; z.appendChild(b); };
  if (e.ordner) knopf("Explorer", () => ruf("explorer", e.pfad));
  knopf("Pfad kopieren", () => { ruf("kopieren", e.pfad); toast("Pfad kopiert"); });
  li.appendChild(z);
  if (e.ordner) {
    li.setAttribute("aria-expanded", "false");
    let geladen = false; const ul = document.createElement("ul"); ul.setAttribute("role", "group"); ul.hidden = true; li.appendChild(ul);
    z.onclick = async () => {
      if (!geladen) {
        geladen = true; zustand(ul, "laden", "Lade …"); ul.hidden = false;
        try {
          const kinder = await rufJson("liste", e.pfad); ul.innerHTML = "";
          if (!kinder.length) zustand(ul, "leer", "Leerer Ordner");
          kinder.forEach(c => ul.appendChild(knoten(c)));
        } catch (f) { geladen = false; zustand(ul, "fehler", f.message); }
        li.classList.add("offen"); li.setAttribute("aria-expanded", "true"); return;
      }
      ul.hidden = !ul.hidden; li.classList.toggle("offen", !ul.hidden); li.setAttribute("aria-expanded", String(!ul.hidden));
    };
  } else {
    z.onclick = () => ruf("oeffnePfad", e.pfad);
  }
  z.onkeydown = ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); z.click(); } };
  return li;
}

async function baum(box, pfad) {
  const s = document.createElement("label"); s.className = "suche";
  s.innerHTML = `<span aria-hidden="true">🔎</span><input placeholder="In geöffneten Ordnern filtern …" aria-label="In geöffneten Ordnern filtern">`;
  const b = document.createElement("div"); b.className = "baum"; const ul = document.createElement("ul"); ul.setAttribute("role", "tree"); b.appendChild(ul);
  box.append(s, b);
  const laden = async () => {
    zustand(ul, "laden", "Lade Ordner …");
    try {
      const liste = await rufJson("liste", pfad); ul.innerHTML = "";
      if (!liste.length) zustand(ul, "leer", "Dieser Ordner ist leer.");
      liste.forEach(e => ul.appendChild(knoten(e)));
    } catch (f) { zustand(ul, "fehler", "Ordner konnte nicht gelesen werden: " + f.message, laden); }
  };
  await laden();
  const q = s.querySelector("input");
  q.oninput = () => {
    const t = q.value.trim().toLowerCase();
    b.querySelectorAll("li").forEach(li => { li.classList.remove("treffer"); li.style.display = ""; });
    if (!t) return;
    b.querySelectorAll("li").forEach(li => {
      const hit = (li.dataset.name || "").includes(t), sub = [...li.querySelectorAll("li")].some(x => (x.dataset.name || "").includes(t));
      li.style.display = hit || sub ? "" : "none"; if (hit) li.classList.add("treffer");
    });
  };
  return b;
}
