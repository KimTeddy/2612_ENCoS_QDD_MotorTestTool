# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec: GUI(ENCoSMotor.exe) + CLI(encos-cli.exe) 를 한 폴더로 빌드
#   .venv\Scripts\python -m PyInstaller --noconfirm --clean tools\encos.spec
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(ROOT, "assets", "encos.ico")  # tools/make_icon.py 로 생성

EXCLUDES = [
    "tkinter", "matplotlib", "scipy", "pandas", "PyQt5", "PyQt6", "IPython",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.Qt3DCore",
    "PySide6.QtMultimedia", "PySide6.QtBluetooth", "PySide6.QtNetwork", "PySide6.QtSql",
    # 주의: pyqtgraph 0.14 는 import 시 QtOpenGL/QtOpenGLWidgets/QtSvg 를 사용하므로 제외하면 안 됨
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtDesigner", "PySide6.QtHelp",
    "pyqtgraph.opengl", "pyqtgraph.examples", "pyqtgraph.jupyter",
]

gui_a = Analysis(
    [os.path.join(ROOT, "run_gui.py")],
    pathex=[ROOT],
    hiddenimports=["encos_gui.panels.connection", "encos_gui.panels.control", "encos_gui.panels.plot",
                   "encos_gui.panels.settings", "encos_gui.panels.diagnostics", "encos_gui.panels.log",
                   "serial.tools.list_ports"],
    excludes=EXCLUDES,
)
cli_a = Analysis(
    [os.path.join(ROOT, "run_cli.py")],
    pathex=[ROOT],
    hiddenimports=["serial.tools.list_ports"],
    excludes=EXCLUDES + ["PySide6", "pyqtgraph"],
)

gui_pyz = PYZ(gui_a.pure)
gui_exe = EXE(gui_pyz, gui_a.scripts, [], exclude_binaries=True, name="ENCoSMotor",
              console=False, upx=False, icon=ICON)
cli_pyz = PYZ(cli_a.pure)
cli_exe = EXE(cli_pyz, cli_a.scripts, [], exclude_binaries=True, name="encos-cli",
              console=True, upx=False, icon=ICON)

coll = COLLECT(
    gui_exe, gui_a.binaries, gui_a.datas,
    cli_exe, cli_a.binaries, cli_a.datas,
    upx=False, name="ENCoSMotor",
)
