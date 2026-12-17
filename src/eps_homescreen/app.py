"""EPS-Homescreen – Hauptfenster (Qt WebEngine, eigenständig, ohne installierten Browser).

Aufbau: oben die App-Leiste (HTML), darunter Reiter (Start, Ordner, Dateien, Web-Apps), rechts die Claude-Leiste.
Die eigenen HTML-Seiten sprechen über QWebChannel mit der Klasse Bruecke. Sicherheit (siehe sicherheit.py):
- Programme startet nur Python, und nur aus der festen Liste konfig.APPS (die Seite schickt eine ID, nie einen Pfad).
- Seiten mit Brücke laden nur Dateien aus dem eigenen web-Ordner; alles andere öffnet sich als normaler Reiter ohne Brücke.
- Fremde/lokal geöffnete Dateien dürfen keine anderen lokalen Dateien lesen.
- Ausführbare Dateien werden nur nach Rückfrage gestartet oder heruntergeladen.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys
import threading
from pathlib import Path
from urllib.parse import urlencode

from PySide6.QtCore import QObject, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QCursor, QDesktopServices, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QMainWindow, QMenu, QMessageBox, QSplitter, QTabWidget,
                               QToolButton, QVBoxLayout, QWidget)

from . import __version__, aktualisierung as U, konfig as K, sicherheit as S

BASIS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
WEB = BASIS / "eps_homescreen" / "web"
ICON = BASIS / "assets" / "icon.ico" if (BASIS / "assets" / "icon.ico").exists() else \
    Path(__file__).resolve().parents[2] / "assets" / "icon.ico"
VERTRAUT = S.VERTRAUT                       # für ältere Importe
EPS_HOSTS = ("eps-germany.de",)

QSS = """
QMainWindow,QWidget#mitte{background:#F3F5F9}
QTabWidget::pane{border:none;background:#F3F5F9}
QTabBar{background:#F3F5F9;qproperty-drawBase:0}
QTabBar::tab{background:transparent;color:#5A6676;padding:7px 14px;margin:6px 4px 6px 0;border-radius:11px;font-size:13px;max-width:240px}
QTabBar::tab:hover{background:rgba(255,255,255,.75)}
QTabBar::tab:selected{background:#FFFFFF;color:#24303F;font-weight:600;border:1px solid rgba(36,48,63,.08)}
QTabBar::tab:focus{border:2px solid #4A6FA5}
QTabBar::close-button{subcontrol-position:right;margin-left:6px}
QSplitter::handle{background:#F3F5F9;width:6px}
QWidget#claudebox{background:#FFFFFF}
QToolButton{color:#3D5F91;font-size:12px;padding:4px 8px;border-radius:8px}
QToolButton:hover,QToolButton:focus{background:#E8EFF8}
QMenu{background:#FFFFFF;border:1px solid #E1E6EE;border-radius:12px;padding:6px}
QMenu::item{padding:8px 26px 8px 12px;border-radius:8px;color:#24303F;font-size:13px}
QMenu::item:selected{background:#E8EFF8;color:#3D5F91}
"""


def version_tupel(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def oeffne_mit_windows(ziel: str) -> bool:
    try:
        if sys.platform == "win32":
            os.startfile(ziel)  # noqa: S606 – nur Ziele aus der festen App-Liste bzw. unter dem Desktop
        else:
            QDesktopServices.openUrl(QUrl(ziel) if ":" in ziel[:8] and not ziel.startswith("/") else QUrl.fromLocalFile(ziel))
        return True
    except OSError:
        return False


def _recht_name(recht) -> str:
    """Qt-Enum → Name („MediaAudioCapture“ …), unabhängig von der Qt-Version."""
    return getattr(recht, "name", str(recht).rsplit(".", 1)[-1])


class Seite(QWebEnginePage):
    """Normale Seite (ohne Brücke): neue Fenster als Reiter, Rechte nur für bekannte Dienste und nur die nötigen."""

    def __init__(self, profil, fenster: "Fenster", parent=None):
        super().__init__(profil, parent)
        self.fenster = fenster
        try:                                                     # Qt ≥ 6.8
            self.permissionRequested.connect(self._erlaubnis)
        except AttributeError:
            self.featurePermissionRequested.connect(self._erlaubnis_alt)

    def createWindow(self, typ):
        # Anmelde-Popups (Google, Microsoft) als kleines eigenes Fenster – sonst klappt die Rückmeldung an die Seite nicht
        if typ == QWebEnginePage.WebWindowType.WebDialog:
            return self.fenster.popup().page()
        return self.fenster.web_reiter("", "Neuer Reiter", None).page()

    def _erlaubnis(self, p):
        erlaubt = S.recht_erlaubt(p.origin().host(), _recht_name(p.permissionType()))
        (p.grant if erlaubt else p.deny)()

    def _erlaubnis_alt(self, url, feature):
        pol = QWebEnginePage.PermissionPolicy
        erlaubt = S.recht_erlaubt(url.host(), _recht_name(feature))
        self.setFeaturePermission(url, feature, pol.PermissionGrantedByUser if erlaubt else pol.PermissionDeniedByUser)


class BrueckenSeite(Seite):
    """Eigene Seite mit Zugriff auf die Brücke: lädt nur Dateien aus dem web-Ordner. Links nach außen gehen in einen
    normalen Reiter (ohne Brücke), alles andere wird nicht geladen."""

    def acceptNavigationRequest(self, url, typ, haupt):
        if not haupt:
            return True
        u = url.toString()
        if S.darf_navigieren(u, WEB):
            return True
        if url.scheme() == "https":
            QTimer.singleShot(0, lambda: self.fenster.web_reiter(u, url.host() or "Seite", "url:" + u))
        return False


def sicher(standard="{}"):
    """Fehler in einem Brücken-Aufruf als JSON {"fehler": …} zurückgeben, statt die Seite hängen zu lassen."""
    def deko(f):
        @functools.wraps(f)
        def umhuellt(*a, **k):
            try:
                return f(*a, **k)
            except Exception as e:  # noqa: BLE001
                return json.dumps({"fehler": str(e) or type(e).__name__}, ensure_ascii=False) if standard == "{}" else standard
        return umhuellt
    return deko


class Bruecke(QObject):
    """Wird den eigenen HTML-Seiten als „eps“ bereitgestellt. Jede Methode prüft ihre Eingaben selbst."""

    neustart = Signal()
    appsGeaendert = Signal()
    updateGeaendert = Signal(str)
    suchErgebnis = Signal(str, str)        # (Auftrag, JSON)
    kartenGeaendert = Signal()

    def __init__(self, fenster: "Fenster"):
        super().__init__()
        self.f = fenster
        self.upd = {"stand": "bereit", "version": "", "prozent": 0, "text": ""}
        self._info = None
        self._sperre = threading.Lock()
        self._such_lock = threading.Lock()
        self._such_laeuft = False
        self._such_naechste = None

    def _upd(self, **werte):
        self.upd.update(werte)
        self.updateGeaendert.emit(json.dumps(self.upd, ensure_ascii=False))

    # ---------------------------------------------------------------- Lesen
    @Slot(result=str)
    @sicher()
    def apps(self):
        return json.dumps(K.dock_apps(self.f.einst.zuletzt), ensure_ascii=False)

    @Slot(result=str)
    @sicher()
    def ordner(self):
        return json.dumps(K.ORDNER, ensure_ascii=False)

    @Slot(result=str)
    @sicher()
    def startDaten(self):
        """Alles für die Startseite in einem Aufruf: Schnellzugriff, zuletzt geöffnet, Ordner, Status."""
        e = self.f.einst
        return json.dumps({"schnell": K.schnellzugriff(e.genutzt), "zuletzt": K.zuletzt_dateien(e.dateien),
                           "ordner": K.ORDNER, "version": __version__, "desktop": str(K.DESKTOP),
                           "update": self.upd}, ensure_ascii=False)

    @Slot(str, result=str)
    @sicher("[]")
    def liste(self, pfad):
        if K.erlaubt(pfad) is None:
            return json.dumps({"fehler": "Kein Zugriff auf diesen Ordner."}, ensure_ascii=False)
        return json.dumps(K.liste(pfad), ensure_ascii=False)

    @Slot(str, str)
    def sucheDateien(self, auftrag, text):
        """Dateisuche im Hintergrund (kann bei großen Ordnern dauern); Ergebnis kommt über suchErgebnis.
        Es läuft höchstens eine Suche; kommen während dessen neue Anfragen, wird danach nur die letzte ausgeführt."""
        with self._such_lock:
            self._such_naechste = (str(auftrag), str(text)[:200])
            if self._such_laeuft:
                return
            self._such_laeuft = True

        def arbeit():
            while True:
                with self._such_lock:
                    if self._such_naechste is None:
                        self._such_laeuft = False
                        return
                    nr, t = self._such_naechste
                    self._such_naechste = None
                try:
                    erg = {"treffer": K.desktop_suche(t)}
                except Exception as e:  # noqa: BLE001
                    erg = {"fehler": str(e)}
                self.suchErgebnis.emit(nr, json.dumps(erg, ensure_ascii=False))
        threading.Thread(target=arbeit, daemon=True).start()

    @Slot(str, bool, bool, result=str)
    @sicher()
    def geraetesuche(self, text, autoranging, knapp):
        from . import geraetesuche as G
        return json.dumps(G.suchen(str(text)[:300], bool(autoranging), bool(knapp)), ensure_ascii=False)

    @Slot(result=str)
    @sicher()
    def kartenDaten(self):
        """EPS-Map sofort aus Zwischenspeicher/mitgelieferter Datei; die aktuelle Fassung von GitHub wird im
        Hintergrund geholt und mit kartenGeaendert gemeldet – die Oberfläche wartet nie aufs Netz."""
        from . import karte
        threading.Thread(target=self._karte_holen, daemon=True).start()
        return json.dumps(karte.laden_lokal(), ensure_ascii=False)

    def _karte_holen(self):
        from . import karte
        vorher = karte.laden_lokal()
        neu = karte.laden()
        if neu.get("quelle") == "aktuell" and {k: v for k, v in neu.items() if k != "quelle"} != \
                {k: v for k, v in vorher.items() if k != "quelle"}:
            self.kartenGeaendert.emit()

    @Slot(result=str)
    @sicher()
    def einstellungen(self):
        e = self.f.einst
        return json.dumps({"autostart": e.autostart, "vollbild": e.vollbild, "claude_leiste": e.claude_leiste,
                           "auto_update": e.auto_update, "version": __version__, "desktop": str(K.DESKTOP)})

    @Slot(result=str)
    def updateStatus(self):
        return json.dumps(self.upd, ensure_ascii=False)

    # ---------------------------------------------------------------- Aktionen (nur feste Ziele)
    @Slot(str)
    def oeffneApp(self, app_id):
        self.f.app_oeffnen(str(app_id))

    @Slot(str)
    def oeffnePfad(self, pfad):
        self.f.pfad_oeffnen(str(pfad))

    @Slot(str, str)
    def oeffneOrdner(self, pfad, titel):
        self.f.ordner_reiter(str(pfad), str(titel)[:60])

    @Slot(str)
    def explorer(self, pfad):
        p = K.erlaubt(pfad)
        if p is not None and p.is_dir():
            oeffne_mit_windows(str(p))

    @Slot(str)
    def kopieren(self, text):
        QGuiApplication.clipboard().setText(str(text)[:20000])

    @Slot(str, str)
    def oeffneSeite(self, url, titel):
        """Datenblatt/Shopseite von eps-germany.de als Reiter öffnen (nur https, nur diese Domain)."""
        if S.https_url(url, EPS_HOSTS):
            self.f.web_reiter(url, str(titel)[:28] or "EPS", "url:" + url)

    @Slot(str)
    def oeffneUrl(self, url):
        if S.https_url(url, ("github.com",)) and url.startswith("https://github.com/EntonJan/"):
            self.f.web_reiter(url, "GitHub", None)

    @Slot(str)
    def geraetesucheOeffnen(self, text):
        self.f.app_oeffnen("suche", abfrage=urlencode({"q": str(text)[:300]}) if text else "")

    @Slot(str, bool, result=bool)
    def setzeEinstellung(self, name, wert):
        if name not in ("autostart", "vollbild", "claude_leiste", "auto_update"):
            return False
        if name == "autostart" and getattr(sys, "frozen", False) and not K.autostart_setzen(bool(wert), sys.executable):
            return False
        setattr(self.f.einst, name, bool(wert))
        self.f.einst.speichern()
        return True

    @Slot()
    def verlaufLeeren(self):
        """„Zuletzt geöffnet“ und Schnellzugriff-Reihenfolge löschen (Datenschutz)."""
        self.f.einst.dateien, self.f.einst.genutzt = [], []
        self.f.einst.speichern()
        self.appsGeaendert.emit()

    @Slot()
    def programmeMenue(self):
        self.f.programme_menue()

    @Slot()
    def paletteOeffnen(self):
        self.f.palette_oeffnen()

    @Slot()
    def claudeUmschalten(self):
        self.f.claude_umschalten()

    @Slot()
    def vollbildUmschalten(self):
        self.f.vollbild_umschalten()

    # ---------------------------------------------------------------- Update
    @Slot()
    def updatePruefen(self):
        threading.Thread(target=self.pruefen, daemon=True).start()

    @Slot()
    def updateInstallieren(self):
        threading.Thread(target=self.installieren, daemon=True).start()

    def pruefen(self, automatisch: bool = False):
        if not self._sperre.acquire(blocking=False):
            return
        try:
            self._upd(stand="pruefe", text="Suche nach Updates …")
            info = U.neueste()
            if info is None:
                self._upd(stand="fehler", text="Keine Verbindung zu GitHub – später erneut versuchen.")
            elif U.ist_neuer(info):
                self._info = info
                self._upd(stand="neu", version=info["version"], text=f"Version {info['version']} ist verfügbar.")
            else:
                self._upd(stand="aktuell", text=f"Du hast die neueste Version ({__version__}).")
        finally:
            self._sperre.release()
        if automatisch and self.upd["stand"] == "neu" and self.f.einst.auto_update and getattr(sys, "frozen", False):
            self.installieren()

    def installieren(self):
        if not self._info or not getattr(sys, "frozen", False):
            self._upd(stand="fehler", text="Update geht nur in der installierten App.")
            return
        if not self._sperre.acquire(blocking=False):
            return
        try:
            self._upd(stand="lade", prozent=0, text=f"Lade Version {self._info['version']} …")
            letzte = [-1]

            def fortschritt(g, t):
                p = int(g * 100 / t) if t else 0
                if p != letzte[0]:
                    letzte[0] = p
                    self._upd(prozent=p)
            neue = U.vorbereiten(self._info, fortschritt)
            self._upd(stand="fertig", prozent=100, text="Update geladen – die App startet neu.")
            U.neu_starten(neue)
            self.neustart.emit()
        except Exception as e:  # noqa: BLE001
            self._upd(stand="fehler", text=f"Update fehlgeschlagen: {e}")
        finally:
            self._sperre.release()


class Fenster(QMainWindow):
    def __init__(self, aktualisiert: bool = False):
        super().__init__()
        self.einst = K.Einstellungen.laden()
        self.setWindowTitle("EPS-Homescreen")
        if ICON.exists():
            self.setWindowIcon(QIcon(str(ICON)))
        self.profil = QWebEngineProfile("eps-homescreen", self)
        self.profil.setPersistentStoragePath(str(K.DATEN / "profil"))
        self.profil.setCachePath(str(K.DATEN / "cache"))
        self.profil.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        ua = re.sub(r"\s*QtWebEngine/[\d.]+", "", self.profil.httpUserAgent())   # Teams/Outlook kennen sonst den Browser nicht
        self.profil.setHttpUserAgent(ua)
        self.profil.downloadRequested.connect(self._download)
        s = self.profil.settings()
        A = QWebEngineSettings.WebAttribute
        s.setAttribute(A.PluginsEnabled, True)                    # nötig für den eingebauten PDF-Betrachter
        s.setAttribute(A.PdfViewerEnabled, True)
        s.setAttribute(A.LocalContentCanAccessRemoteUrls, False)   # lokal geöffnete HTML-Dateien: nichts nach außen
        s.setAttribute(A.LocalContentCanAccessFileUrls, False)     # … und keine anderen lokalen Dateien lesen

        self.bruecke = Bruecke(self)
        mitte = QWidget(objectName="mitte")
        lay = QVBoxLayout(mitte)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.dock = self._lokal("dock.html")
        self.dock.setFixedHeight(118)
        lay.addWidget(self.dock)
        self.teiler = QSplitter(Qt.Orientation.Horizontal)
        self.reiter = QTabWidget(documentMode=True, tabsClosable=True, movable=True)
        self.reiter.tabCloseRequested.connect(self._schliessen)
        self.teiler.addWidget(self.reiter)
        self.claude_box = QWidget(objectName="claudebox")
        cl = QVBoxLayout(self.claude_box)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        leiste = QHBoxLayout()
        leiste.setContentsMargins(8, 4, 8, 4)
        self.claude = QWebEngineView()
        self.claude.setPage(Seite(self.profil, self, self.claude))
        self.claude.setUrl(QUrl(K.CLAUDE_URL))
        for text, tipp, fn in (("⌂ Chats", "Zu den Chats", lambda: self.claude.setUrl(QUrl("https://claude.ai/recents"))),
                               ("Sitzungen", "Arbeitssitzungen", lambda: self.claude.setUrl(QUrl("https://claude.ai/code"))),
                               ("＋ Neu", "Neuer Chat", lambda: self.claude.setUrl(QUrl("https://claude.ai/new"))),
                               ("←", "Zurück", lambda: self.claude.back()), ("↻", "Neu laden", lambda: self.claude.reload())):
            b = QToolButton(text=text, toolTip=tipp, autoRaise=True)
            b.setAccessibleName(tipp)
            b.clicked.connect(fn)
            leiste.addWidget(b)
        leiste.addStretch(1)
        cl.addLayout(leiste)
        cl.addWidget(self.claude, 1)
        self.teiler.addWidget(self.claude_box)
        self.teiler.setStretchFactor(0, 1)
        lay.addWidget(self.teiler, 1)
        self.setCentralWidget(mitte)
        self.setStyleSheet(QSS)

        self.start = self._lokal("start.html", "aktualisiert=1" if aktualisiert else "")
        self.reiter.addTab(self.start, "Start")
        self.reiter.tabBar().setTabButton(0, self.reiter.tabBar().ButtonPosition.RightSide, None)
        self.reiter_ids: dict[str, QWidget] = {"start": self.start}
        self.claude_box.setVisible(self.einst.claude_leiste)
        QTimer.singleShot(0, lambda: self.teiler.setSizes([max(600, self.width() - self.einst.claude_breite), self.einst.claude_breite]))

        for taste, fn in (("F11", self.vollbild_umschalten), ("Ctrl+Alt+X", self.claude_umschalten),
                          ("Ctrl+W", lambda: self._schliessen(self.reiter.currentIndex())),
                          ("Ctrl+Tab", lambda: self.reiter.setCurrentIndex((self.reiter.currentIndex() + 1) % self.reiter.count())),
                          ("Ctrl+Shift+Tab", lambda: self.reiter.setCurrentIndex((self.reiter.currentIndex() - 1) % self.reiter.count())),
                          ("F5", self._neu_laden), ("Ctrl+R", self._neu_laden)):
            QShortcut(QKeySequence(taste), self, activated=fn)
        for w in (self.dock, self.start):              # Strg+K nur in eigenen Seiten – Webseiten (Claude, Weclapp) behalten ihr Strg+K
            QShortcut(QKeySequence("Ctrl+K"), w, activated=self.palette_oeffnen,
                      context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.bruecke.neustart.connect(lambda: QTimer.singleShot(1200, QApplication.instance().quit))
        threading.Thread(target=self.bruecke.pruefen, kwargs={"automatisch": True}, daemon=True).start()

    # ------------------------------------------------------------------ Bausteine
    def _lokal(self, datei: str, abfrage: str = "") -> QWebEngineView:
        """Eigene Seite mit Brücke. Nur diese Seiten dürfen Dateien aus dem web-Ordner nachladen."""
        view = QWebEngineView()
        view.setAcceptDrops(False)                            # hineingezogene Dateien würden sonst MIT Brücke geladen
        page = BrueckenSeite(self.profil, self, view)
        page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        kanal = QWebChannel(page)
        kanal.registerObject("eps", self.bruecke)
        page.setWebChannel(kanal)
        view.setPage(page)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        url = QUrl.fromLocalFile(str(WEB / datei))
        if abfrage:
            url.setQuery(abfrage)
        view.setUrl(url)
        return view

    def popup(self) -> QWebEngineView:
        view = QWebEngineView()
        view.setWindowTitle("Anmeldung")
        if ICON.exists():
            view.setWindowIcon(QIcon(str(ICON)))
        view.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        page = Seite(self.profil, self, view)
        view.setPage(page)
        page.windowCloseRequested.connect(view.close)
        view.titleChanged.connect(view.setWindowTitle)
        view.resize(560, 720)
        self._popups = [v for v in getattr(self, "_popups", []) if v.isVisible()] + [view]
        view.show()
        return view

    def web_reiter(self, url: str, titel: str, rid: str | None, datei_zugriff: bool = False) -> QWebEngineView:
        if rid and rid in self.reiter_ids:
            w = self.reiter_ids[rid]
            self.reiter.setCurrentWidget(w)
            return w
        view = QWebEngineView()
        page = Seite(self.profil, self, view)
        if datei_zugriff:                                     # eigene HTML-Dateien mit Bildern/Skripten daneben
            page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        view.setPage(page)
        page.windowCloseRequested.connect(lambda v=view: self._schliessen(self.reiter.indexOf(v)))
        if url:
            view.setUrl(QUrl(url))
        i = self.reiter.addTab(view, titel)
        self.reiter.setCurrentIndex(i)
        if rid:
            self.reiter_ids[rid] = view
        view.titleChanged.connect(lambda t, v=view: self._titel(v, t))
        view.iconChanged.connect(lambda ic, v=view: self.reiter.setTabIcon(self.reiter.indexOf(v), ic))
        return view

    def _titel(self, view, t):
        i = self.reiter.indexOf(view)
        if i > 0 and t:
            self.reiter.setTabText(i, t if len(t) <= 28 else t[:27] + "…")
            self.reiter.setTabToolTip(i, t)

    def _merken_datei(self, p: Path):
        neu = K.merken_datei(self.einst.dateien, p)
        if neu != self.einst.dateien:
            self.einst.dateien = neu
            self.einst.speichern()
            self.bruecke.appsGeaendert.emit()

    def ordner_reiter(self, pfad: str, titel: str):
        p = K.erlaubt(pfad)
        if p is None or not p.is_dir():
            return self._hinweis(f"Ordner nicht gefunden oder nicht freigegeben:\n{pfad}")
        self._merken_datei(p)
        rid = "ordner:" + str(p).lower()
        if rid in self.reiter_ids:
            return self.reiter.setCurrentWidget(self.reiter_ids[rid])
        view = self._lokal("ordner.html", urlencode({"pfad": str(p), "titel": titel}))
        self.reiter.setCurrentIndex(self.reiter.addTab(view, "📁 " + titel))
        self.reiter_ids[rid] = view

    def pfad_oeffnen(self, pfad: str):
        p = K.erlaubt(pfad)
        if p is None or not p.exists():
            return self._hinweis(f"Nicht gefunden oder nicht freigegeben:\n{pfad}")
        if p.is_dir():
            return self.ordner_reiter(str(p), p.name)
        self._merken_datei(p)
        if p.suffix.lower() in (".html", ".htm"):
            if not K.vertraute_html(p):                       # fremde HTML-Dateien: im normalen Browser, nicht im Homescreen
                if not oeffne_mit_windows(str(p)):
                    self._hinweis(f"Konnte nicht geöffnet werden:\n{p}")
                return
            return self.web_reiter(QUrl.fromLocalFile(str(p)).toString(), p.name, "datei:" + str(p).lower(), datei_zugriff=True)
        if p.suffix.lower() in K.IM_REITER:
            return self.web_reiter(QUrl.fromLocalFile(str(p)).toString(), p.name, "datei:" + str(p).lower())
        if S.riskant(p.name) and not self._frage(
                "Programm starten?", f"„{p.name}“ startet ein Programm oder führt Code aus.\n\n{p}\n\nWirklich starten?"):
            return
        if not oeffne_mit_windows(str(p)):
            self._hinweis(f"Konnte nicht geöffnet werden:\n{p}")

    def app_oeffnen(self, app_id: str, abfrage: str = ""):
        a = K.app(app_id)
        if not a:
            return
        art, ziel = a["art"], a.get("ziel", "")
        neu_g = K.merken(self.einst.genutzt, app_id, 16) if a.get("dock", True) is not False else self.einst.genutzt
        neu_z = K.merken(self.einst.zuletzt, app_id) if a["gruppe"] == "Programme" else self.einst.zuletzt
        if (neu_g, neu_z) != (self.einst.genutzt, self.einst.zuletzt):
            self.einst.genutzt, self.einst.zuletzt = neu_g, neu_z
            self.einst.speichern()
            self.bruecke.appsGeaendert.emit()
        if art == "start":
            self.reiter.setCurrentIndex(0)
        elif art == "seite":                         # eigene Seite des Homescreens (EPS-Map, Gerätesuche …)
            rid = "seite:" + app_id
            if rid in self.reiter_ids:
                view = self.reiter_ids[rid]
                self.reiter.setCurrentWidget(view)
                if abfrage:                          # z. B. Gerätesuche mit Suchtext aus der Startseite
                    view.page().runJavaScript(f"window.suchtextSetzen && suchtextSetzen({json.dumps(abfrage)})")
                return
            view = self._lokal(a["seite"], abfrage)
            self.reiter.setCurrentIndex(self.reiter.addTab(view, f"{a.get('mono', '')} {a['titel']}".strip()))
            self.reiter_ids[rid] = view
        elif art == "ordner":
            self.ordner_reiter(ziel, a["titel"])
        elif art == "datei":
            self.pfad_oeffnen(ziel)
        elif art == "web":
            self.web_reiter(ziel, a["titel"], "app:" + app_id)
        elif art == "pc":
            ziele = [ziel] + list(a.get("alternativ", []))
            vorhanden = [z for z in ziele if z.startswith("shell:") or not ("\\" in z or "/" in z) or Path(z).exists()]
            if not vorhanden:
                return self._hinweis(f"{a['titel']} wurde nicht gefunden:\n{ziel}")
            if not any(oeffne_mit_windows(z) for z in vorhanden):
                self._hinweis(f"{a['titel']} ließ sich nicht starten.")

    # ------------------------------------------------------------------ Aktionen
    def _schliessen(self, i: int):
        if i <= 0:
            return
        w = self.reiter.widget(i)
        self.reiter.removeTab(i)
        for k, v in list(self.reiter_ids.items()):
            if v is w:
                del self.reiter_ids[k]
        w.deleteLater()

    def _neu_laden(self):
        w = self.reiter.currentWidget()
        if isinstance(w, QWebEngineView):
            w.reload()

    def palette_oeffnen(self):
        self.reiter.setCurrentIndex(0)
        self.start.setFocus()
        self.start.page().runJavaScript("window.palette && palette.auf()")

    def programme_menue(self):
        m = QMenu(self)
        for a in K.dock_apps(self.einst.zuletzt):
            if a.get("mehr"):
                ico = a.get("ico", "")
                ic = QIcon(str(WEB / "eps.png")) if ico == "eps" else QIcon(str(WEB / ico)) if ico else QIcon()
                m.addAction(ic, a["titel"], lambda i=a["id"]: self.app_oeffnen(i))
        m.exec(QCursor.pos())

    def claude_umschalten(self):
        self.claude_box.setVisible(not self.claude_box.isVisible())

    def vollbild_umschalten(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def _download(self, d):
        name = d.downloadFileName()
        if S.riskant(name) and not self._frage(
                "Download erlauben?", f"Die Seite möchte „{name}“ herunterladen.\nSolche Dateien können Programme starten. "
                                      f"Nur erlauben, wenn du den Download selbst ausgelöst hast."):
            d.cancel()
            return
        ziel = K.HEIM / "Downloads"
        try:
            d.setDownloadDirectory(str(ziel))
        except AttributeError:
            pass
        d.accept()
        self.statusBar().showMessage(f"Download nach {ziel}: {name}", 6000)

    def _hinweis(self, text: str):
        QMessageBox.information(self, "EPS-Homescreen", text)

    def _frage(self, titel: str, text: str) -> bool:
        return QMessageBox.question(self, titel, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def closeEvent(self, e):
        if self.claude_box.isVisible() and self.claude_box.width() > 200:
            self.einst.claude_breite = self.claude_box.width()
            self.einst.speichern()
        super().closeEvent(e)


def selbsttest(ziel: str) -> int:
    noetig = ("dock.html", "start.html", "ordner.html", "karte.html", "connector.html", "stil.css", "gemeinsam.js",
              "hilfen.js", "eps.png", "eps-map.json")
    fehlt = [d for d in noetig if not (WEB / d).exists()]
    fehlt += [a["ico"] for a in K.APPS if str(a.get("ico", "")).startswith("ico/") and not (WEB / a["ico"]).exists()]
    ok = not fehlt and len(K.APPS) > 5
    Path(ziel).mkdir(parents=True, exist_ok=True)
    (Path(ziel) / "selbsttest.txt").write_text(f"EPS-Homescreen {__version__}: {'OK' if ok else 'FEHLER ' + str(fehlt)}\n", encoding="utf-8")
    return 0 if ok else 1


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if "--selbsttest" in argv:
        i = argv.index("--selbsttest")
        return selbsttest(argv[i + 1] if len(argv) > i + 1 else ".")
    if "--uebernehmen" in argv:                     # Aufruf durch alte Version (≤ 0.3.0): in eigenen Versionsordner kopieren
        i = argv.index("--uebernehmen")
        return 0 if U.uebernehmen(Path(argv[i + 1]), int(argv[i + 2])) else 1
    if "--nach-update" in argv:                     # alte Version(en) wegräumen, Verknüpfung + Autostart umbiegen
        i = argv.index("--nach-update")
        alt, pid = Path(argv[i + 1]), int(argv[i + 2])

        def nachher():
            U.nach_update(alt, pid)
            exe = Path(sys.executable)
            U.verknuepfung_setzen(K.DESKTOP / "EPS-Homescreen.lnk", exe)
            if K.Einstellungen.laden().autostart:
                K.autostart_setzen(True, str(exe))
        threading.Thread(target=nachher, daemon=True).start()
    if "--aufraeumen" in argv:
        i = argv.index("--aufraeumen")
        threading.Thread(target=U.aufraeumen, args=(Path(argv[i + 1]),), daemon=True).start()
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(argv)
    app.setApplicationName("EPS-Homescreen")
    if getattr(sys, "frozen", False) and "--nach-update" not in argv:   # Reste alter Updates wegräumen, Autostart-Pfad aktuell
        def beim_start():
            U.nach_update(None, 0, warten=0)
            if K.Einstellungen.laden().autostart:
                K.autostart_setzen(True, sys.executable)
        threading.Thread(target=beim_start, daemon=True).start()
    f = Fenster(aktualisiert="--aufraeumen" in argv or "--nach-update" in argv)
    f.resize(1500, 900)
    f.showFullScreen() if f.einst.vollbild else f.showMaximized()
    return app.exec()
