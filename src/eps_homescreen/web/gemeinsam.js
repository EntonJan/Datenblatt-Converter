// Verbindung zur App (QWebChannel) und gemeinsamer Ordnerbaum
let eps = null;
const bereit = new Promise(ok => {
  new QWebChannel(qt.webChannelTransport, ch => { eps = ch.objects.eps; ok(eps); });
});
const ruf = (name, ...args) => bereit.then(b => new Promise(ok => b[name](...args, ok)));

function toast(t) {
  let e = document.getElementById("toast");
  if (!e) { e = document.createElement("div"); e.id = "toast"; e.className = "toast"; document.body.appendChild(e); }
  e.innerHTML = t; e.classList.add("an"); clearTimeout(e._t); e._t = setTimeout(() => e.classList.remove("an"), 3000);
}

const SYM = {".pdf":"📕",".xlsx":"📗",".xls":"📗",".xlsm":"📗",".csv":"📗",".docx":"📘",".doc":"📘",".pptx":"📙",".exe":"⚙️",".bat":"⚙️",
  ".html":"🌐",".htm":"🌐",".zip":"🗜️",".msg":"✉️",".eml":"✉️",".lnk":"🔗",".url":"🔗",".json":"🧾",".md":"📝",".txt":"📝",".py":"🐍",
  ".js":"📜",".png":"🖼️",".jpg":"🖼️",".jpeg":"🖼️"};

// Lazy-Baum: Unterordner werden erst beim Aufklappen gelesen (immer aktuell)
function knoten(e) {
  const li = document.createElement("li"); li.dataset.name = e.name.toLowerCase();
  const z = document.createElement("div"); z.className = "eintrag";
  z.innerHTML = `<span class="pfeil">${e.ordner ? "▶" : ""}</span><span>${e.ordner ? "📁" : (SYM[e.endung] || "📄")}</span><span class="nm" title="${e.pfad}">${e.name}</span>`;
  const knopf = (txt, fn) => { const b = document.createElement("button"); b.className = "aktion"; b.textContent = txt; b.onclick = ev => { ev.stopPropagation(); fn(); }; z.appendChild(b); };
  if (e.ordner) knopf("Explorer", () => ruf("explorer", e.pfad));
  knopf("Pfad kopieren", () => { ruf("kopieren", e.pfad); toast("Pfad kopiert"); });
  li.appendChild(z);
  if (e.ordner) {
    let geladen = false; const ul = document.createElement("ul"); ul.style.display = "none"; li.appendChild(ul);
    z.onclick = async () => {
      if (!geladen) { geladen = true; JSON.parse(await ruf("liste", e.pfad)).forEach(c => ul.appendChild(knoten(c))); }
      const auf = ul.style.display === "none"; ul.style.display = auf ? "" : "none"; li.classList.toggle("offen", auf);
    };
  } else {
    z.onclick = () => ruf("oeffnePfad", e.pfad);
  }
  return li;
}

async function baum(box, pfad) {
  const s = document.createElement("label"); s.className = "suche";
  s.innerHTML = `<span>🔎</span><input placeholder="In geöffneten Ordnern suchen …">`;
  const b = document.createElement("div"); b.className = "baum"; const ul = document.createElement("ul"); b.appendChild(ul);
  box.append(s, b);
  JSON.parse(await ruf("liste", pfad)).forEach(e => ul.appendChild(knoten(e)));
  const q = s.querySelector("input");
  q.oninput = () => {
    const t = q.value.trim().toLowerCase();
    b.querySelectorAll("li").forEach(li => { li.classList.remove("treffer"); li.style.display = ""; });
    if (!t) return;
    b.querySelectorAll("li").forEach(li => {
      const hit = li.dataset.name.includes(t), sub = [...li.querySelectorAll("li")].some(x => x.dataset.name.includes(t));
      li.style.display = hit || sub ? "" : "none"; if (hit) li.classList.add("treffer");
    });
  };
  return b;
}
