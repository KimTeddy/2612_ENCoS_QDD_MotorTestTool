"""다국어: 번역 누락 검사 + 영어 화면에 한글이 남아 있지 않은지 (오프스크린 GUI)."""

import os
import re
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HANGUL = re.compile(r"[\uac00-\ud7a3]")


def test_all_strings_translated():
    from tools.i18n_check import check, default_files

    problems = check(default_files())
    assert problems == [], "\n".join(problems[:40])


def test_korean_is_default_and_unchanged():
    from encos import i18n

    assert i18n.DEFAULT_LANGUAGE == "ko"
    prev = i18n.get_language()
    try:
        i18n.set_language("ko")
        assert i18n.tr("모터 응답 확인 (ID {id})", id=3) == "모터 응답 확인 (ID 3)"
        i18n.set_language("xx")  # 모르는 언어 → 기본(한국어)
        assert i18n.get_language() == "ko"
    finally:
        i18n.set_language(prev)


def _texts(win):
    """창 안의 사용자에게 보이는 글 전부 (위젯 + 그래프)."""
    from PySide6.QtWidgets import (
        QAbstractButton,
        QAbstractSpinBox,
        QComboBox,
        QGroupBox,
        QLabel,
        QLineEdit,
        QListWidget,
        QPlainTextEdit,
        QTableWidget,
        QTabWidget,
        QWidget,
    )

    out = []
    for w in [win] + win.findChildren(QWidget):
        name = type(w).__name__
        if w.toolTip():
            out.append((name + ".toolTip", w.toolTip()))
        if isinstance(w, (QLabel, QAbstractButton)):
            out.append((name, w.text()))
        if isinstance(w, QGroupBox):
            out.append((name, w.title()))
        if isinstance(w, QLineEdit):
            out.append((name + ".placeholder", w.placeholderText()))
        if isinstance(w, QAbstractSpinBox):
            out.append((name + ".suffix", getattr(w, "suffix", lambda: "")()))
            out.append((name + ".special", w.specialValueText()))
        if isinstance(w, QComboBox):
            if w is win.lang or w is win.conn.port:  # 언어 이름 / OS 가 주는 포트 이름은 제외
                continue
            out += [(name + ".item", w.itemText(i)) for i in range(w.count())]
        if isinstance(w, QTabWidget):
            out += [(name + ".tab", w.tabText(i)) for i in range(w.count())]
        if isinstance(w, QListWidget):
            for i in range(w.count()):
                out += [(name + ".item", w.item(i).text()), (name + ".itemTip", w.item(i).toolTip())]
        if isinstance(w, QTableWidget):
            for c in range(w.columnCount()):
                h = w.horizontalHeaderItem(c)
                out.append((name + ".header", h.text() if h else ""))
            for r in range(w.rowCount()):
                for c in range(w.columnCount()):
                    it = w.item(r, c)
                    if it is not None:
                        out += [(name + ".cell", it.text()), (name + ".cellTip", it.toolTip())]
        if isinstance(w, QPlainTextEdit):
            out.append((name, w.toPlainText()))
    for sl in win.plot.slots:
        for ax in ("left", "bottom"):
            out.append(("axis", sl.plot.getAxis(ax).labelText))
        for _sample, label in sl.legend.items:
            out.append(("legend", label.text))
    return out


@pytest.fixture
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if sys.platform == "win32":
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def _pump(app, sec):
    from PySide6.QtCore import QEventLoop

    end = time.perf_counter() + sec
    while time.perf_counter() < end:
        app.processEvents(QEventLoop.AllEvents, 10)
        time.sleep(0.005)


def test_english_gui_has_no_korean(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    import encos_gui.main_window as mw
    from encos import i18n
    from encos_gui.controller import SIM_PORT, MotorController

    monkeypatch.setattr(mw, "QSettings", lambda *a: QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    prev = i18n.get_language()
    i18n.set_language("en")
    ctl = MotorController()
    win = None
    try:
        win = mw.MainWindow(ctl)
        win.persist_settings = False
        win.record.set_dir(str(tmp_path / "data"))
        win.show()
        win.conn.select_port(SIM_PORT)
        win.conn._toggle()
        _pump(qapp, 1.0)
        # 화면 글이 바뀌는 상태들을 거쳐 본다: 제어, 파형, 기록, 각 탭, 그래프 종류
        c = win.control
        c.tabs.setCurrentWidget(c.t_spd)
        c.wave.setChecked(True)
        c.start()
        win.plot.btn_rec.click()
        for i in range(win.tabs.count()):
            win.tabs.setCurrentIndex(i)
            _pump(qapp, 0.3)
        win.tabs.setCurrentIndex(0)
        found = []
        for sl in win.plot.slots:
            for k in range(sl.combo.count()):
                sl.combo.setCurrentIndex(k)
                _pump(qapp, 0.05)
                found += [t for t in _texts(win) if HANGUL.search(t[1])]
        c.estop()
        _pump(qapp, 0.3)
        found += [t for t in _texts(win) if HANGUL.search(t[1])]
        win.plot.btn_rec.click()
        c.stop()
        _pump(qapp, 0.3)
        found += [t for t in _texts(win) if HANGUL.search(t[1])]
        uniq = sorted(set(found))
        assert uniq == [], "\n".join(f"{k}: {v[:80]!r}" for k, v in uniq[:40])
    finally:
        i18n.set_language(prev)
        if win is not None:
            win.persist_settings = False
            win.close()
        ctl.shutdown()
        _pump(qapp, 0.2)
