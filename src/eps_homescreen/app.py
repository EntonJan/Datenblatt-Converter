"""EPS-Homescreen – Hauptfenster (Qt WebEngine, eigenständig, ohne installierten Browser).

Aufbau: oben die App-Leiste (HTML), darunter Reiter (Start, Ordner, Dateien, Web-Apps), rechts die Claude-Leiste.
Die HTML-Seiten sprechen über QWebChannel mit der Klasse Bruecke; Programme startet nur Python, und nur aus der
festen Liste konfig.APPS (die Seite schickt eine ID, nie einen Pfad).
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QMainWindow, QMessageBox, QSplitter, QTabWidget, QToolButton,
                               QVBoxLayout, QWidget)

from . import __version__, aktualisierung as U, konfig as K

BASIS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
WEB = BASIS / "eps_homescreen" / "web"
ICON = BASIS / "assets" / "icon.ico" if (BASIS / "assets" / "icon.ico").exists() else \
    Path(__file__).resolve().parents[2] / "assets" / "icon.ico"
VERTRAUT = ("microsoft.com", "office.com", "office365.com", "live.com", "microsoftonline.com", "sharepoint.com",
            "teams.cloud.microsoft", "cloud.microsoft", "claude.ai", "anthropic.com", "weclapp.com")

QSS = """
QMainWindow,QWidget#mitte{background:#F3F5F9}
QTabWidget::pane{border:none;background:#F3F5F9}
QTabBar{background:#F3F5F9;qproperty-drawBase:0}
QTabBar::tab{background:transparent;color:#6B7787;padding:7px 14px;margin:6px 4px 6px 0;border-radius:11px;font-size:13px;max-width:240px}
QTabBar::tab:hover{background:rgba(255,255,255,.75)}
QTabBar::tab:selected{background:#FFFFFF;color:#24303F;font-weight:600;border:1px solid rgba(36,48,63,.08)}
QTabBar::close-button{subcontrol-position:right;margin-left:6px}
QSplitter::handle{background:#F3F5F9;width:6px}
QWidget#claudebox{background:#FFFFFF}
QToolButton{color:#4A6FA5;font-size:12px;padding:4px 8px;border-radius:8px}
QToolButton:hover{background:#E8EFF8}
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


class Seite(QWebEnginePage):
    """Neue Fenster (target=_blank, window.open) als Reiter öffnen; Berechtigungen nur für bekannte Dienste."""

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
        view = self.fenster.web_reiter("", "Neuer Reiter", None)
        return view.page()

    @staticmethod
    def _vertraut(url: QUrl) -> bool:
        host = url.host().lower()
        return any(host == d or host.endswith("." + d) for d in VERTRAUT)

    def _erlaubnis(self, p):
        (p.grant if self._vertraut(p.origin()) else p.deny)()

    def _erlaubnis_alt(self, url, feature):
        pol = QWebEnginePage.PermissionPolicy
        self.setFeaturePermission(url, feature, pol.PermissionGrantedByUser if self._vertraut(url) else pol.PermissionDeniedByUser)


class Bruecke(QObject):
    """Wird den HTML-Seiten als „eps“ bereitgestellt."""

    neustart = Signal()
    appsGeaendert = Signal()

    def __init__(self, fenster: "Fenster"):
        super().__init__()
        self.f = fenster
        self.upd = {"stand": "bereit", "version": "", "prozent": 0, "text": ""}
        self._info = None
        self._sperre = threading.Lock()

    @Slot(result=str)
    def apps(self):
        return json.dumps(K.dock_apps(self.f.einst.zuletzt), ensure_ascii=False)

    @Slot(result=str)
    def ordner(self):
        return json.dumps(K.ORDNER, ensure_ascii=False)

    @Slot(str)
    def oeffneApp(self, app_id):
        self.f.app_oeffnen(app_id)

    @Slot(str, bool, bool, result=str)
    def geraetesuche(self, text, autoranging, knapp):
        try:
            from . import geraetesuche as G
            return json.dumps(G.suchen(text, autoranging, knapp), ensure_ascii=False)
        except Exception as e:  # noqa: BLE001
            return json.dumps({"fehler": str(e)}, ensure_ascii=False)

    @Slot(result=str)
    def kartenDaten(self):
        """Aktuelle EPS-Map: GitHub (gepflegte Fassung) → Zwischenspeicher → mitgelieferte Datei."""
        from . import karte
        return json.dumps(karte.laden(), ensure_ascii=False)

    @Slot()
    def programmeMenue(self):
        self.f.programme_menue()

    @Slot(str, result=str)
    def liste(self, pfad):
        return json.dumps(K.liste(pfad), ensure_ascii=False)

    @Slot(str)
    def oeffnePfad(self, pfad):
        self.f.pfad_oeffnen(pfad)

    @Slot(str, str)
    def oeffneOrdner(self, pfad, titel):
        self.f.ordner_reiter(pfad, titel)

    @Slot(str)
    def explorer(self, pfad):
        p = K.erlaubt(pfad)
        if p is not None:
            oeffne_mit_windows(str(p))

    @Slot(str)
    def kopieren(self, text):
        QGuiApplication.clipboard().setText(text)

    @Slot(str, str)
    def oeffneSeite(self, url, titel):
        """Datenblatt/Shopseite von eps-germany.de als Reiter öffnen."""
        if url.startswith(("https://www.eps-germany.de/", "https://eps-germany.de/")):
            self.f.web_reiter(url, titel[:28] or "EPS", "url:" + url)

    @Slot(str)
    def oeffneUrl(self, url):
        if url.startswith("https://github.com/EntonJan/"):
            self.f.web_reiter(url, "Download", None)

    @Slot(result=str)
    def einstellungen(self):
        d = vars(self.f.einst).copy()
        d.update(version=__version__, desktop=str(K.DESKTOP))
        return json.dumps(d)

    @Slot(str, bool, result=bool)
    def setzeEinstellung(self, name, wert):
        if name not in ("autostart", "vollbild", "claude_leiste", "auto_update"):
            return False
        if name == "autostart" and getattr(sys, "frozen", False) and not K.autostart_setzen(wert, sys.executable):
            return False
        setattr(self.f.einst, name, bool(wert))
        self.f.einst.speichern()
        return True

    @Slot()
    def claudeUmschalten(self):
        self.f.claude_umschalten()

    @Slot()
    def vollbildUmschalten(self):
        self.f.vollbild_umschalten()

    # ---------------------------------------------------------------- Update
    @Slot(result=str)
    def updateStatus(self):
        return json.dumps(self.upd)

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
            self.upd.update(stand="pruefe", text="Suche nach Updates …")
            info = U.neueste()
            if info is None:
                self.upd.update(stand="fehler", text="Keine Verbindung zu GitHub – später erneut versuchen.")
            elif U.ist_neuer(info):
                self._info = info
                self.upd.update(stand="neu", version=info["version"], text=f"Version {info['version']} ist verfügbar.")
            else:
                self.upd.update(stand="aktuell", text=f"Du hast die neueste Version ({__version__}).")
        finally:
            self._sperre.release()
        if automatisch and self.upd["stand"] == "neu" and self.f.einst.auto_update and getattr(sys, "frozen", False):
            self.installieren()

    def installieren(self):
        if not self._info or not getattr(sys, "frozen", False):
            self.upd.update(stand="fehler", text="Update geht nur in der installierten App.")
            return
        if not self._sperre.acquire(blocking=False):
            return
        try:
            self.upd.update(stand="lade", prozent=0, text=f"Lade Version {self._info['version']} …")
            neue = U.vorbereiten(self._info, lambda g, t: self.upd.update(prozent=int(g * 100 / t) if t else 0))
            self.upd.update(stand="fertig", prozent=100, text="Update geladen – die App startet neu.")
            U.neu_starten(neue)
            self.neustart.emit()
        except Exception as e:  # noqa: BLE001
            self.upd.update(stand="fehler", text=f"Update fehlgeschlagen: {e}")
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
        for a in (QWebEngineSettings.WebAttribute.PluginsEnabled, QWebEngineSettings.WebAttribute.PdfViewerEnabled,
                  QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,
                  QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls):
            s.setAttribute(a, True)

        self.bruecke = Bruecke(self)
        mitte = QWidget(objectName="mitte")
        lay = QVBoxLayout(mitte)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.dock = self._lokal("dock.html")
        self.dock.setFixedHeight(124)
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

        start = self._lokal("start.html", "aktualisiert=1" if aktualisiert else "")
        self.reiter.addTab(start, "Start")
        self.reiter.tabBar().setTabButton(0, self.reiter.tabBar().ButtonPosition.RightSide, None)
        self.reiter_ids: dict[str, QWidget] = {"start": start}
        self.claude_box.setVisible(self.einst.claude_leiste)
        QTimer.singleShot(0, lambda: self.teiler.setSizes([max(600, self.width() - self.einst.claude_breite), self.einst.claude_breite]))

        for taste, fn in (("F11", self.vollbild_umschalten), ("Ctrl+Alt+X", self.claude_umschalten),
                          ("Ctrl+W", lambda: self._schliessen(self.reiter.currentIndex())),
                          ("Ctrl+Tab", lambda: self.reiter.setCurrentIndex((self.reiter.currentIndex() + 1) % self.reiter.count())),
                          ("Ctrl+Shift+Tab", lambda: self.reiter.setCurrentIndex((self.reiter.currentIndex() - 1) % self.reiter.count())),
                          ("F5", self._neu_laden), ("Ctrl+R", self._neu_laden)):
            QShortcut(QKeySequence(taste), self, activated=fn)
        self.bruecke.neustart.connect(lambda: QTimer.singleShot(1200, QApplication.instance().quit))
        threading.Thread(target=self.bruecke.pruefen, kwargs={"automatisch": True}, daemon=True).start()

    # ------------------------------------------------------------------ Bausteine
    def _lokal(self, datei: str, abfrage: str = "") -> QWebEngineView:
        view = QWebEngineView()
        page = Seite(self.profil, self, view)
        kanal = QWebChannel(page)
        kanal.registerObject("eps", self.bruecke)
        page.setWebChannel(kanal)
        view.setPage(page)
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

    def web_reiter(self, url: str, titel: str, rid: str | None) -> QWebEngineView:
        if rid and rid in self.reiter_ids:
            w = self.reiter_ids[rid]
            self.reiter.setCurrentWidget(w)
            return w
        view = QWebEngineView()
        page = Seite(self.profil, self, view)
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

    def ordner_reiter(self, pfad: str, titel: str):
        p = K.erlaubt(pfad)
        if p is None or not p.is_dir():
            return self._hinweis(f"Ordner nicht gefunden:\n{pfad}")
        rid = "ordner:" + str(p).lower()
        if rid in self.reiter_ids:
            return self.reiter.setCurrentWidget(self.reiter_ids[rid])
        from urllib.parse import urlencode
        view = self._lokal("ordner.html", urlencode({"pfad": str(p), "titel": titel}))
        self.reiter.setCurrentIndex(self.reiter.addTab(view, "📁 " + titel))
        self.reiter_ids[rid] = view

    def pfad_oeffnen(self, pfad: str):
        p = K.erlaubt(pfad)
        if p is None or not p.exists():
            return self._hinweis(f"Nicht gefunden:\n{pfad}")
        if p.is_dir():
            return self.ordner_reiter(str(p), p.name)
        if p.suffix.lower() in K.IM_REITER:
            return self.web_reiter(QUrl.fromLocalFile(str(p)).toString(), p.name, "datei:" + str(p).lower())
        if not oeffne_mit_windows(str(p)):
            self._hinweis(f"Konnte nicht geöffnet werden:\n{p}")

    def app_oeffnen(self, app_id: str):
        a = K.app(app_id)
        if not a:
            return
        art, ziel = a["art"], a.get("ziel", "")
        if a["gruppe"] == "Programme":
            neu = K.merken(self.einst.zuletzt, app_id)
            if neu != self.einst.zuletzt:
                self.einst.zuletzt = neu
                self.einst.speichern()
                self.bruecke.appsGeaendert.emit()
        if art == "start":
            self.reiter.setCurrentIndex(0)
        elif art == "seite":                         # eigene Seite des Homescreens (EPS-Map, Gerätesuche …)
            rid = "seite:" + app_id
            if rid in self.reiter_ids:
                return self.reiter.setCurrentWidget(self.reiter_ids[rid])
            view = self._lokal(a["seite"])
            self.reiter.setCurrentIndex(self.reiter.addTab(view, f"{a.get('mono', '')} {a['titel']}".strip()))
            self.reiter_ids[rid] = view
        elif art == "ordner":
            self.ordner_reiter(ziel, a["titel"])
        elif art == "datei":
            self.pfad_oeffnen(ziel)
        elif art == "web":
            self.web_reiter(ziel, a["titel"], "app:" + app_id)
        elif art == "pc":
            if ("\\" in ziel or "/" in ziel) and not Path(ziel).exists():
                return self._hinweis(f"{a['titel']} wurde nicht gefunden:\n{ziel}")
            if not oeffne_mit_windows(ziel):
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

    def programme_menue(self):
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        m.setStyleSheet("QMenu{background:#FFFFFF;border:1px solid #E1E6EE;border-radius:12px;padding:6px}"
                        "QMenu::item{padding:8px 26px 8px 12px;border-radius:8px;color:#24303F;font-size:13px}"
                        "QMenu::item:selected{background:#E8EFF8;color:#4A6FA5}")
        for a in K.dock_apps(self.einst.zuletzt):
            if a.get("mehr"):
                ic = QIcon(str(WEB / "eps.png")) if a.get("ico") == "eps" else QIcon()
                m.addAction(ic, a["titel"], lambda i=a["id"]: self.app_oeffnen(i))
        m.exec(QCursor.pos())

    def claude_umschalten(self):
        self.claude_box.setVisible(not self.claude_box.isVisible())

    def vollbild_umschalten(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def _download(self, d):
        ziel = K.HEIM / "Downloads"
        try:
            d.setDownloadDirectory(str(ziel))
        except AttributeError:
            pass
        d.accept()
        self.statusBar().showMessage(f"Download nach {ziel}: {d.downloadFileName()}", 6000)

    def _hinweis(self, text: str):
        QMessageBox.information(self, "EPS-Homescreen", text)

    def closeEvent(self, e):
        if self.claude_box.isVisible() and self.claude_box.width() > 200:
            self.einst.claude_breite = self.claude_box.width()
            self.einst.speichern()
        super().closeEvent(e)


def selbsttest(ziel: str) -> int:
    fehlt = [d for d in ("dock.html", "start.html", "ordner.html", "stil.css", "gemeinsam.js", "eps.png") if not (WEB / d).exists()]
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
