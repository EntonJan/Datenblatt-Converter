# PyInstaller-Bauplan für den EPS-Homescreen (Ordner-Variante; Qt WebEngine braucht seine Begleitdateien)
# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "src" / "homescreen_main.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(ROOT / "src" / "eps_homescreen" / "web"), "eps_homescreen/web"),
           (str(ROOT / "assets" / "icon.ico"), "assets")],
    hiddenimports=["eps_homescreen.app", "eps_homescreen.konfig", "eps_homescreen.geraetesuche", "eps_produktsuche.suche",
                   "eps_produktsuche.shop", "PySide6.QtWebChannel", "PySide6.QtWebEngineCore",
                   "PySide6.QtWebEngineWidgets"],
    excludes=["pytest", "tkinter", "customtkinter", "PySide6.Qt3DCore", "PySide6.QtQuick3D", "PySide6.QtCharts",
              "PySide6.QtDataVisualization", "PySide6.QtMultimedia", "PySide6.QtBluetooth", "PySide6.QtSensors"],
)
# QML/QtQuick wird nicht gebraucht (nur Widgets + WebEngine) – spart Platz und vermeidet zu lange Windows-Pfade
_qml = lambda ziel: ziel.replace("\\", "/").startswith("PySide6/qml")
a.datas = [d for d in a.datas if not _qml(d[0])]
a.binaries = [b for b in a.binaries if not _qml(b[0])]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="EPS-Homescreen",
          icon=str(ROOT / "assets" / "icon.ico"), console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="EPS-Homescreen")
