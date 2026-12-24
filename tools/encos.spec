# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec: 한 폴더(ENCoSMotor\)에 GUI + CLI (+ 분리판은 CSV 뷰어) 를 빌드
#   set ENCOS_VARIANT=integrated   ENCoSMotor.exe (CSV 뷰어 탭 포함), encos-cli.exe
#   set ENCOS_VARIANT=separate     ENCoSMotor.exe (뷰어 탭 없음), ENCoSViewer.exe, encos-cli.exe
#   .venv\Scripts\python -m PyInstaller --noconfirm --clean --distpath dist\%ENCOS_VARIANT% --workpath build\%ENCOS_VARIANT% tools\encos.spec
# tools\build_exe.bat 이 두 가지를 차례로 빌드한다.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(ROOT, "assets", "encos.ico")  # tools/make_icon.py 로 생성
VARIANT = os.environ.get("ENCOS_VARIANT", "integrated")
if VARIANT not in ("integrated", "separate"):
    raise SystemExit(f"ENCOS_VARIANT must be integrated or separate, not {VARIANT!r}")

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
# Qt 플러그인이 끌고 들어오는 라이브러리 중 쓰지 않는 것은 뺀다.
#  - 가상 키보드 입력기(qtvirtualkeyboardplugin → Qt6VirtualKeyboard): Qt 에서 GPL 전용이라 배포에 넣지 않음.
#    이것만 쓰는 Qt6Quick / Qt6Qml* 도 함께 뺌
#  - PDF 그림 플러그인(qpdf → Qt6Pdf): 위 EXCLUDES 의 QtPdf 와 같은 뜻
DROP_BINARIES = ("qtvirtualkeyboardplugin", "qt6virtualkeyboard", "qt6quick", "qt6qml", "qpdf", "qt6pdf")


def qt_analysis(script, hiddenimports):
    a = Analysis([os.path.join(ROOT, script)], pathex=[ROOT], hiddenimports=hiddenimports, excludes=EXCLUDES)
    a.binaries = [b for b in a.binaries if not os.path.basename(b[0]).lower().startswith(DROP_BINARIES)]
    return a


gui_entry = "run_gui.py" if VARIANT == "integrated" else os.path.join("tools", "entry_gui_separate.py")
gui_a = qt_analysis(
    gui_entry,
    ["encos_gui.panels.connection", "encos_gui.panels.control", "encos_gui.panels.plot",
     "encos_gui.panels.settings", "encos_gui.panels.diagnostics", "encos_gui.panels.log",
     "encos_gui.panels.viewer", "serial.tools.list_ports"],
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
parts = [gui_exe, gui_a.binaries, gui_a.datas, cli_exe, cli_a.binaries, cli_a.datas]

if VARIANT == "separate":
    viewer_a = qt_analysis("run_viewer.py", ["encos_gui.panels.viewer"])
    viewer_pyz = PYZ(viewer_a.pure)
    viewer_exe = EXE(viewer_pyz, viewer_a.scripts, [], exclude_binaries=True, name="ENCoSViewer",
                     console=False, upx=False, icon=ICON)
    parts += [viewer_exe, viewer_a.binaries, viewer_a.datas]

coll = COLLECT(*parts, upx=False, name="ENCoSMotor")

# 라이선스 고지(이 프로그램 MIT + 함께 넣은 제3자 라이브러리)를 exe 옆에 둔다
import shutil

_out = os.path.join(DISTPATH, "ENCoSMotor")
shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(_out, "LICENSE.txt"))
shutil.copytree(os.path.join(ROOT, "licenses"), os.path.join(_out, "licenses"), dirs_exist_ok=True)
