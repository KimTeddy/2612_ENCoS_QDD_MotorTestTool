"""GUI 진입점.

    python -m encos_gui            # 일반 실행
    python -m encos_gui --sim      # 가상 모터로 바로 연결 (하드웨어 없이)
    python -m encos_gui --port COM5 --id 1 --connect
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys
import threading
import traceback


def _base_dir() -> str:
    if getattr(sys, "frozen", False):  # PyInstaller
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _setup_logging(filename: str = "encos_gui.log") -> str:
    os.makedirs("logs", exist_ok=True)
    path = os.path.join("logs", filename)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fh = logging.handlers.RotatingFileHandler(path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(threadName)s] %(message)s"))
    root.addHandler(fh)
    if sys.stderr is not None:
        ch = logging.StreamHandler()
        ch.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
        root.addHandler(ch)
    return path


def main(argv=None, viewer: str = "tab") -> int:
    """viewer: 'tab' = CSV 뷰어를 탭으로 넣음 (통합판), 'external' = 따로 실행하는 ENCoSViewer 를 씀 (분리판)."""
    ap = argparse.ArgumentParser(description="ENCoS 모터 GUI")
    ap.add_argument("--sim", action="store_true", help="가상 모터로 바로 연결")
    ap.add_argument("--port", help="시작 시 선택할 포트 (예: COM5)")
    ap.add_argument("--id", type=int, help="모터 ID")
    ap.add_argument("--connect", action="store_true", help="시작 시 자동 연결")
    ap.add_argument("--quit-after", type=float, default=0.0, help="N 초 후 자동 종료 (동작 확인용)")
    ap.add_argument("--lang", choices=["ko", "en"], help="화면 언어 (지정하지 않으면 마지막으로 고른 언어, 처음에는 한국어)")
    args = ap.parse_args(argv)

    os.chdir(_base_dir())
    log_path = _setup_logging()
    log = logging.getLogger("encos.gui")

    from PySide6.QtCore import QSettings
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from encos.i18n import set_language, tr

    from .controller import SIM_PORT, MotorController
    from .icon import app_icon
    from .main_window import MainWindow

    if sys.platform == "win32":
        # run_gui.bat(python.exe)로 실행해도 작업 표시줄에 파이썬 대신 이 프로그램 아이콘이 나오도록
        # 별도 앱 ID 지정 (창을 만들기 전에 호출해야 함)
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ENCoS.MotorGUI")
        except Exception:
            pass

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    if sys.platform == "win32":
        app.setFont(QFont("Malgun Gothic", 9))

    saved_lang = QSettings("ENCoS_motor_py", "MotorGUI").value("language", "ko")
    set_language(args.lang or str(saved_lang))
    ctl = MotorController()

    # 처리되지 않은 예외는 로그로 남기고 프로그램은 계속 실행 (통신 스레드는 영향 없음)
    def excepthook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        log.error("처리되지 않은 예외:\n%s", text)
        try:
            ctl.events.error(tr("GUI 예외 (프로그램은 계속 동작): {exc!r} — 자세한 내용 {path}", exc=exc, path=log_path))
        except Exception:
            pass

    def thread_excepthook(a):
        excepthook(a.exc_type, a.exc_value, a.exc_traceback)

    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook

    win = MainWindow(ctl, viewer=viewer)
    if args.id:
        win.conn.set_motor_id(args.id)
    if args.sim:
        win.conn.select_port(SIM_PORT)
        win.conn._toggle()
    elif args.port:
        if win.conn.select_port(args.port):
            if args.connect:
                win.conn._toggle()
        else:
            # 없는 포트로 자동 연결하면 목록의 다른 포트(또는 SIM)에 붙어 '정상 통신'으로 보일 수 있다
            ctl.events.error(tr("포트 {port} 가 없습니다. 자동 연결하지 않습니다.", port=args.port))
    win.show()
    if args.quit_after > 0:
        from PySide6.QtCore import QTimer

        win.persist_settings = False  # 시험 실행이 사용자 창 크기 설정을 덮어쓰지 않도록
        # 언어를 바꾸면 창이 바뀌므로 그때의 창을 닫는다
        QTimer.singleShot(int(args.quit_after * 1000), lambda: MainWindow.current and MainWindow.current.close())
    rc = app.exec()
    log.info("프로그램 종료 (rc=%s)", rc)
    ctl.shutdown()
    return rc


if __name__ == "__main__":
    sys.exit(main())
