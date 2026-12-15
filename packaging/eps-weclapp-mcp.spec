# PyInstaller-Bauplan: EPS-Weclapp-Server (MCP, stdio, eine EXE, Konsolenprogramm – Claude startet sie selbst)
# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules
ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "src" / "weclapp_mcp_main.py")],
    pathex=[str(ROOT / "src")],
    hiddenimports=["keyring.backends.Windows", "win32ctypes.pywin32.win32cred", "eps_produktsuche.weclapp_attrappe"]
                  + collect_submodules("mcp", filter=lambda n: not n.startswith("mcp.cli")),
    excludes=["tkinter", "customtkinter", "PySide6", "pytest", "matplotlib", "numpy"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="EPS-Weclapp-Server",
          icon=str(ROOT / "assets" / "icon.ico"), console=True, upx=False)
