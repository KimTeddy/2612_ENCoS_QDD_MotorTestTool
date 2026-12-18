"""GUI 안전 동작: 비상정지 키(Esc/Space), Ctrl+Enter 값 확정 (리뷰 2026-12-17 회귀 테스트).

화면 없이(offscreen) SIM 모터에 연결해 실제 창으로 확인한다. 사용자 설정(레지스트리)은 읽지도 쓰지도 않는다.
"""

import os
import sys

import pytest


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if sys.platform == "win32":
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _wait_until(pred, ms=3000):
    from PySide6.QtTest import QTest

    for _ in range(ms // 10):
        if pred():
            return True
        QTest.qWait(10)
    return pred()


@pytest.fixture
def gui(app):
    from encos.motor import Link
    from encos_gui.controller import SIM_PORT, MotorController
    from encos_gui.main_window import MainWindow

    ctl = MotorController()
    win = MainWindow(ctl, restore=False)  # restore=False: 저장된 설정을 읽지 않음
    win.persist_settings = False  # 닫을 때 저장하지 않음
    win.show()
    assert win.conn.select_port(SIM_PORT)
    win.conn._toggle()
    assert _wait_until(lambda: ctl.motor is not None and ctl.motor.link == Link.ONLINE)
    assert _wait_until(lambda: not ctl.is_busy("sync") and ctl.motor.limits_synced)
    yield ctl, win
    ctl.disconnect_motor()  # 제어 중 종료 확인 창이 뜨지 않게 먼저 해제
    win.close()
    win.deleteLater()
    _wait_until(lambda: False, 30)


def _run_speed(ctl, win, rpm=5.0):
    from encos.motor import ControlMode

    cp = win.control
    cp.tabs.setCurrentWidget(cp.t_spd)
    cp.t_spd.spd.setValue(rpm)
    cp.start()
    assert _wait_until(lambda: ctl.motor.mode == ControlMode.SERVO_SPEED, 500)


def _estop_events(ctl) -> int:
    return sum(1 for e in ctl.events.since(0) if "HOLD" in e.message)


def test_space_in_spinbox_triggers_estop_once(gui):
    """숫자 입력칸에 커서가 있으면 Space 를 입력칸이 가져가 비상정지가 안 되던 문제."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from encos.motor import ControlMode

    ctl, win = gui
    _run_speed(ctl, win)
    spin = win.control.t_spd.spd
    spin.setFocus(Qt.OtherFocusReason)
    before = _estop_events(ctl)
    QTest.keyClick(spin.lineEdit(), Qt.Key_Space)
    assert _wait_until(lambda: ctl.motor.mode == ControlMode.HOLD, 500), ctl.motor.mode
    assert _estop_events(ctl) == before + 1  # 부모 위젯으로 전달돼도 한 번만


def test_esc_in_modal_dialog_while_running_triggers_estop(gui):
    """확인 창(모달)이 떠 있으면 단축키가 막혀 비상정지가 안 되던 문제."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox

    from encos.motor import ControlMode

    ctl, win = gui
    _run_speed(ctl, win)
    QTimer.singleShot(150, lambda: QTest.keyClick(QApplication.activeModalWidget(), Qt.Key_Escape))
    QMessageBox.question(win, "t", "t")  # Esc 로 닫힐 때까지 대기
    assert _wait_until(lambda: ctl.motor.mode == ControlMode.HOLD, 500), ctl.motor.mode


def test_esc_in_modal_dialog_while_idle_does_not_hold(gui):
    """정지 상태에서 확인 창을 Esc 로 닫는 것은 비상정지(HOLD)가 아니다."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox

    from encos.motor import ControlMode

    ctl, win = gui
    QTimer.singleShot(150, lambda: QTest.keyClick(QApplication.activeModalWidget(), Qt.Key_Escape))
    QMessageBox.question(win, "t", "t")
    _wait_until(lambda: False, 100)
    assert ctl.motor.mode == ControlMode.IDLE


def test_space_in_text_field_is_typed_not_estop(gui):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLineEdit

    from encos.motor import ControlMode

    ctl, win = gui
    _run_speed(ctl, win)
    le = QLineEdit(win.control)
    le.show()
    le.setFocus(Qt.OtherFocusReason)
    QTest.keyClick(le, Qt.Key_Space)
    assert le.text() == " "
    _wait_until(lambda: False, 50)
    assert ctl.motor.mode == ControlMode.SERVO_SPEED


def test_start_uses_value_shown_in_field(gui):
    """입력 중인 값(확정 전)으로 Ctrl+Enter 시작 시 예전 값이 나가던 문제."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from encos.motor import ServoSpeed

    ctl, win = gui
    cp = win.control
    cp.tabs.setCurrentWidget(cp.t_spd)
    spin = cp.t_spd.spd
    spin.setValue(5.0)
    spin.setFocus(Qt.OtherFocusReason)
    spin.lineEdit().selectAll()
    QTest.keyClicks(spin.lineEdit(), "12")
    assert spin.value() == 5.0  # 아직 확정 전
    QTest.keyClick(spin.lineEdit(), Qt.Key_Return, Qt.ControlModifier)  # Ctrl+Enter = 시작
    assert _wait_until(lambda: isinstance(ctl.motor.snapshot().setpoint, ServoSpeed), 500)
    assert ctl.motor.snapshot().setpoint.speed_rpm == 12.0


def test_select_missing_port_returns_false(gui):
    ctl, win = gui
    cur = win.conn.port.currentData()
    assert not win.conn.select_port("COM_DOES_NOT_EXIST")
    assert win.conn.port.currentData() == cur
