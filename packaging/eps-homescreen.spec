# PyInstaller-Bauplan für den EPS-Homescreen (Ordner-Variante; Qt WebEngine braucht seine Begleitdateien)
# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "src" / "homescreen_main.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(ROOT / "src" / "eps_homescreen" / "web"), "eps_homescreen/web"),
           (str(ROOT / "assets" / "icon.ico"), "assets")],
    hiddenimports=["eps_homescreen.app", "eps_homescreen.konfig", "PySide6.QtWebChannel", "PySide6.QtWebEngineCore",
                   "PySide6.QtWebEngineWidgets"],
    excludes=["pytest", "tkinter", "customtkinter", "PySide6.Qt3DCore", "PySide6.QtQuick3D", "PySide6.QtCharts",
              "PySide6.QtDataVisualization", "PySide6.QtMultimedia", "PySide6.QtBluetooth", "PySide6.QtSensors"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="EPS-Homescreen",
          icon=str(ROOT / "assets" / "icon.ico"), console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="EPS-Homescreen")
