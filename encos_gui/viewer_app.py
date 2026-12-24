"""CSV 뷰어 단독 실행 (분리판의 ENCoSViewer.exe).

    python -m encos_gui.viewer_app                 # 빈 창
    python -m encos_gui.viewer_app 파일.csv        # 파일을 열어서 시작
    python -m encos_gui.viewer_app --lang en

모터와 연결하지 않는다. 화면 언어 설정은 제어 프로그램과 같이 쓴다.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import traceback

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QMainWindow

from encos.i18n import LANGUAGES, get_language, set_language, tr

from . import i18n_en  # noqa: F401  (GUI 영어 사전 등록)
from .app import _base_dir, _setup_logging
from .icon import app_icon
from .panels.viewer import ViewerPanel


class ViewerWindow(QMainWindow):
    # 지금 살아 있는 창. 언어를 바꾸면 창을 새로 만들어 바꿔 끼운다.
    current: ViewerWindow | None = None

    def __init__(self, restore: bool = True):
        super().__init__()
        self.settings = QSettings("ENCoS_motor_py", "MotorGUI")  # 제어 프로그램과 같은 곳 (언어 설정 공유)
        self.persist_settings = True  # 동작 확인용 실행(--quit-after)에서는 False
        self._replaced = False
        self.setWindowTitle(tr("ENCoS CSV 뷰어"))
        self.panel = ViewerPanel(start_dir=self._start_dir)
        self.lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(get_language())))
        self.lang.setToolTip(tr("화면 언어"))
        self.lang.currentIndexChanged.connect(self._language_selected)
        icon = QLabel("🌐")
        icon.setToolTip(self.lang.toolTip())
        self.panel.bar.addSpacing(8)
        self.panel.bar.addWidget(icon)
        self.panel.bar.addWidget(self.lang)
        self.setCentralWidget(self.panel)
        self.panel.fileLoaded.connect(self._file_loaded)
        ViewerWindow.current = self
        if restore:
            g = self.settings.value("viewer/geometry")
            if g is None or not self.restoreGeometry(g):
                self.resize(1280, 820)

    def _start_dir(self) -> str:
        d = self.settings.value("viewer/dir")
        if d and os.path.isdir(str(d)):
            return str(d)
        return os.path.abspath("data")  # 실행 폴더의 data\ (제어 프로그램의 기본 기록 폴더)

    def _file_loaded(self, path: str) -> None:
        self.setWindowTitle(f"{os.path.basename(path)} - {tr('ENCoS CSV 뷰어')}")
        if self.persist_settings:
            self.settings.setValue("viewer/dir", os.path.dirname(path))

    def _language_selected(self, _i: int) -> None:
        lang = self.lang.currentData()
        if lang == get_language():
            return
        set_language(lang)
        if self.persist_settings:
            self.settings.setValue("language", lang)
        QTimer.singleShot(0, self._rebuild)

    def _rebuild(self) -> None:
        new = ViewerWindow(restore=False)
        new.persist_settings = self.persist_settings
        if self.isMaximized():
            new.setGeometry(self.normalGeometry())
            new.setWindowState(new.windowState() | Qt.WindowMaximized)
        else:
            new.setGeometry(self.geometry())
        new.panel.take_state_from(self.panel)
        new.show()
        self._replaced = True
        self.close()
        self.deleteLater()

    def closeEvent(self, ev) -> None:
        if not self._replaced and self.persist_settings:
            self.settings.setValue("viewer/geometry", self.saveGeometry())
        ev.accept()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ENCoS CSV 뷰어")
    ap.add_argument("path", nargs="?", help="열 CSV 파일")
    ap.add_argument("--lang", choices=["ko", "en"], help="화면 언어 (지정하지 않으면 마지막으로 고른 언어)")
    ap.add_argument("--quit-after", type=float, default=0.0, help="N 초 후 자동 종료 (동작 확인용)")
    args = ap.parse_args(argv)
    path = os.path.abspath(args.path) if args.path else None  # 실행 폴더로 옮기기 전에

    os.chdir(_base_dir())
    _setup_logging("encos_viewer.log")
    log = logging.getLogger("encos.viewer")
    if sys.platform == "win32":
        try:  # 작업 표시줄에서 제어 프로그램과 따로 묶이도록
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ENCoS.CsvViewer")
        except Exception:
            pass

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    if sys.platform == "win32":
        app.setFont(QFont("Malgun Gothic", 9))
    set_language(args.lang or str(QSettings("ENCoS_motor_py", "MotorGUI").value("language", "ko")))

    def excepthook(exc_type, exc, tb):
        log.error("처리되지 않은 예외:\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))

    sys.excepthook = excepthook

    loaded = []
    win = ViewerWindow()
    win.panel.fileLoaded.connect(loaded.append)
    if args.quit_after > 0:
        win.persist_settings = False
        win.panel.show_errors = False  # 확인 창이 떠 있으면 자동 종료가 안 되므로
    win.show()
    if path:
        win.panel.load(path)
    if args.quit_after > 0:
        QTimer.singleShot(int(args.quit_after * 1000), lambda: ViewerWindow.current and ViewerWindow.current.close())
    rc = app.exec()
    if args.quit_after > 0 and path and not loaded:
        return 2  # 동작 확인용 실행에서 파일을 못 열었음
    return rc


if __name__ == "__main__":
    sys.exit(main())
