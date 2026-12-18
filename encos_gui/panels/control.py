"""제어 패널: 모드 탭, 파형 발생기, 시작/정지/비상정지, 안전 제한."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from encos.i18n import tr
from encos.motor import (
    ControlMode,
    Current,
    ForcePosition,
    Link,
    MotorNotReady,
    MotorSnapshot,
    SafetyLimits,
    ServoPosition,
    ServoSpeed,
    Torque,
    Waveform,
)
from encos.protocol import RPM_PER_RAD_S

from ..controller import MotorController
from ..widgets import MUTED, dspin

FPH_CONFIRM_DEG = 15.0


class _Tab(QWidget):
    changed = Signal()
    mode: ControlMode
    wave_unit = ""

    def __init__(self):
        super().__init__()
        self.form = QFormLayout(self)
        self.form.setLabelAlignment(Qt.AlignRight)

    def _add(self, label: str, spin, button: QPushButton | None = None):
        if button is None:
            self.form.addRow(label, spin)
        else:  # 입력칸 옆에 버튼을 붙여 세로 공간 절약
            row = QWidget()
            hl = QHBoxLayout(row)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.addWidget(spin, 1)
            hl.addWidget(button)
            self.form.addRow(label, row)
        spin.valueChanged.connect(self.changed)
        return spin

    def _note(self, text: str) -> None:
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setStyleSheet(f"color:{MUTED}")
        self.form.addRow(lab)

    def setpoint(self):
        raise NotImplementedError

    def set_limits(self, s: SafetyLimits, lim) -> None:
        pass


class ServoPosTab(_Tab):
    mode = ControlMode.SERVO_POSITION
    wave_unit = "°"

    def __init__(self):
        super().__init__()
        self.btn_here = QPushButton(tr("현재 위치로"))
        self.pos = self._add(tr("목표 위치"), dspin(-36000, 36000, 0.0, 2, 5.0, "°"), self.btn_here)
        self.spd = self._add(tr("이동 속도"), dspin(0, 30, 10.0, 1, 1.0, "rpm"))
        self.cur = self._add(tr("전류 제한"), dspin(0, 10, 5.0, 1, 0.5, "A"))
        self._note(tr("±180° 초과 목표는 다회전 이동 (전원 재투입 시 회전수 초기화)"))

    def setpoint(self):
        return ServoPosition(self.pos.value(), self.spd.value(), self.cur.value())

    def set_limits(self, s, lim):
        self.spd.setMaximum(s.max_speed_rpm)
        self.cur.setMaximum(s.max_current_a)


class ServoSpdTab(_Tab):
    mode = ControlMode.SERVO_SPEED
    wave_unit = "rpm"

    def __init__(self):
        super().__init__()
        self.spd = self._add(tr("목표 속도"), dspin(-30, 30, 0.0, 1, 1.0, "rpm"))
        self.cur = self._add(tr("전류 제한"), dspin(0, 10, 5.0, 1, 0.5, "A"))
        self._note(tr("출력축 속도 (+/− 방향)"))

    def setpoint(self):
        return ServoSpeed(self.spd.value(), self.cur.value())

    def set_limits(self, s, lim):
        self.spd.setRange(-s.max_speed_rpm, s.max_speed_rpm)
        self.cur.setMaximum(s.max_current_a)


class CurrentTab(_Tab):
    mode = ControlMode.CURRENT
    wave_unit = "A"

    def __init__(self):
        super().__init__()
        self.cur = self._add(tr("목표 전류"), dspin(-10, 10, 0.0, 2, 0.1, "A"))
        self._note(tr("⚠ 무부하에서는 최고 속도까지 가속합니다"))

    def setpoint(self):
        return Current(self.cur.value())

    def set_limits(self, s, lim):
        self.cur.setRange(-s.max_current_a, s.max_current_a)


class TorqueTab(_Tab):
    mode = ControlMode.TORQUE
    wave_unit = "Nm"

    def __init__(self):
        super().__init__()
        self.tq = self._add(tr("목표 토크"), dspin(-20, 20, 0.0, 2, 0.5, "Nm"))
        self._note(tr("⚠ 무부하에서는 최고 속도까지 가속합니다"))

    def setpoint(self):
        return Torque(self.tq.value())

    def set_limits(self, s, lim):
        self.tq.setRange(-s.max_torque_nm, s.max_torque_nm)


class FphTab(_Tab):
    mode = ControlMode.FORCE_POSITION
    wave_unit = "°"

    def __init__(self):
        super().__init__()
        self.kp = self._add("KP", dspin(0, 500, 15.0, 2, 1.0))
        self.kd = self._add("KD", dspin(0, 50, 0.5, 3, 0.1))
        self.btn_here = QPushButton(tr("현재 위치로"))
        self.pos = self._add(tr("목표 위치"), dspin(-716, 716, 0.0, 2, 5.0, "°"), self.btn_here)
        self.vel = self._add(tr("목표 속도"), dspin(-3, 3, 0.0, 3, 0.1, "rad/s"))
        self.tff = self._add(tr("전향 토크"), dspin(-20, 20, 0.0, 2, 0.5, "Nm"))
        self._note(tr("모터 전류 = KP·Δ위치 + KD·Δ속도 + 전향토크 ÷ Kt  (매뉴얼 4.1, 무부하 참고: KP 15, KD 0.5)"))
        self._note(tr("안전 제한의 최대 전류는 KP·KD 항에 걸리지 않습니다 (모터 PVT 전류 범위까지 나갈 수 있음)."))

    def setpoint(self):
        return ForcePosition(
            self.kp.value(), self.kd.value(), math.radians(self.pos.value()), self.vel.value(), self.tff.value()
        )

    def set_limits(self, s, lim):
        self.kp.setRange(lim.kp_min, lim.kp_max)
        self.kd.setRange(lim.kd_min, lim.kd_max)
        self.pos.setRange(math.degrees(lim.pos_min), math.degrees(lim.pos_max))
        v = min(s.max_speed_rpm / RPM_PER_RAD_S, lim.spd_max)
        self.vel.setRange(-v, v)
        self.tff.setRange(-s.max_torque_nm, s.max_torque_nm)


class ControlPanel(QGroupBox):
    def __init__(self, ctl: MotorController, parent=None):
        super().__init__(tr("제어"), parent)
        self.ctl = ctl
        self._last_pos: float | None = None
        lay = QVBoxLayout(self)

        self.tabs = QTabWidget()
        self.t_pos = ServoPosTab()
        self.t_spd = ServoSpdTab()
        self.t_cur = CurrentTab()
        self.t_tq = TorqueTab()
        self.t_fph = FphTab()
        for t, name in (
            (self.t_pos, tr("서보 위치")),
            (self.t_spd, tr("서보 속도")),
            (self.t_cur, tr("전류")),
            (self.t_tq, tr("토크")),
            (self.t_fph, tr("힘-위치")),
        ):
            self.tabs.addTab(t, name)
            t.changed.connect(self._on_value_changed)
        self.t_pos.btn_here.clicked.connect(lambda: self._here(self.t_pos.pos))
        self.t_fph.btn_here.clicked.connect(lambda: self._here(self.t_fph.pos))
        self.tabs.currentChanged.connect(self._tab_changed)
        lay.addWidget(self.tabs)

        # 파형 발생기
        self.wave = QGroupBox(tr("파형 발생기 (주 목표값에 더함)"))
        self.wave.setCheckable(True)
        self.wave.setChecked(False)
        wl = QHBoxLayout(self.wave)
        self.wave_kind = QComboBox()
        self.wave_kind.addItem(tr("사인"), "sine")
        self.wave_kind.addItem(tr("사각"), "square")
        self.wave_kind.addItem(tr("삼각"), "triangle")
        self.wave_amp = dspin(0, 10000, 10.0, 2, 1.0)
        self.wave_freq = dspin(0.01, 20, 0.5, 2, 0.1, "Hz")
        wl.addWidget(QLabel(tr("형태")))
        wl.addWidget(self.wave_kind)
        wl.addWidget(QLabel(tr("진폭")))
        wl.addWidget(self.wave_amp)
        wl.addWidget(QLabel(tr("주파수")))
        wl.addWidget(self.wave_freq)
        for w in (self.wave_amp, self.wave_freq):
            w.valueChanged.connect(self._on_value_changed)
        self.wave_kind.currentIndexChanged.connect(self._on_value_changed)
        self.wave.toggled.connect(self._on_value_changed)
        lay.addWidget(self.wave)

        self.live = QCheckBox(tr("값 변경 즉시 적용 (같은 모드로 제어 중일 때)"))
        lay.addWidget(self.live)

        bl = QGridLayout()
        self.btn_start = QPushButton(tr("▶ 시작 / 적용  (Ctrl+Enter)"))
        self.btn_start.setStyleSheet("QPushButton{background:#2e7d32;color:white;font-weight:bold;padding:8px}"
                                     "QPushButton:disabled{background:#a5d6a7}")
        self.btn_stop = QPushButton(tr("■ 정지 (자유, 0 A)"))
        self.btn_stop.setStyleSheet("QPushButton{padding:8px;font-weight:bold}")
        self.btn_estop = QPushButton(tr("⛔ 비상정지 — 속도 0 유지  (Esc / Space)"))
        self.btn_estop.setStyleSheet("QPushButton{background:#c62828;color:white;font-weight:bold;font-size:12pt;padding:7px}")
        self.btn_start.clicked.connect(self.start)
        self.btn_stop.clicked.connect(self.stop)
        self.btn_estop.clicked.connect(self.estop)
        bl.addWidget(self.btn_start, 0, 0)
        bl.addWidget(self.btn_stop, 0, 1)
        bl.addWidget(self.btn_estop, 1, 0, 1, 2)
        lay.addLayout(bl)
        self._tab_changed(0)
        self.apply_limits(ctl.safety, None)

    # ----------------------------------------------------------------
    def current_tab(self) -> _Tab:
        return self.tabs.currentWidget()

    def _tab_changed(self, _i) -> None:
        unit = self.current_tab().wave_unit
        self.wave_amp.setSuffix(f" {unit}" if unit else "")

    def _here(self, spin) -> None:
        if self._last_pos is None:
            return
        spin.setValue(self._last_pos)

    def _waveform(self, tab: _Tab) -> Waveform | None:
        if not self.wave.isChecked() or self.wave_amp.value() == 0:
            return None
        amp = self.wave_amp.value()
        if tab.mode == ControlMode.FORCE_POSITION:
            amp = math.radians(amp)
        return Waveform(self.wave_kind.currentData(), amp, self.wave_freq.value())

    def start(self) -> None:
        m = self.ctl.motor
        if m is None:
            QMessageBox.information(self, tr("연결 필요"), tr("먼저 모터에 연결하세요."))
            return
        _commit_focused_spinbox()
        tab = self.current_tab()
        sp = tab.setpoint()
        if isinstance(sp, ForcePosition) and m.mode != ControlMode.FORCE_POSITION and self._last_pos is not None:
            diff = abs(math.degrees(sp.pos_rad) - self._last_pos)
            if diff > FPH_CONFIRM_DEG:
                r = QMessageBox.question(
                    self,
                    tr("힘-위치 모드 확인"),
                    tr(
                        "현재 위치({cur:.1f}°)와 목표({target:.1f}°) 차이가 {diff:.1f}° 입니다.\n"
                        "KP={kp:g} 로 급격히 움직일 수 있습니다. 계속할까요?",
                        cur=self._last_pos,
                        target=math.degrees(sp.pos_rad),
                        diff=diff,
                        kp=sp.kp,
                    ),
                )
                if r != QMessageBox.Yes:
                    return
        try:
            m.enable(sp)
            m.set_waveform(self._waveform(tab))
        except MotorNotReady as e:
            QMessageBox.warning(self, tr("시작 불가"), str(e))

    def stop(self) -> None:
        if self.ctl.motor is not None:
            self.ctl.motor.disable(tr("사용자 정지"))

    def estop(self) -> None:
        m = self.ctl.motor
        if m is not None and m.bus.port_open:
            m.estop(tr("사용자 비상정지"))

    def _on_value_changed(self, *_):
        if not self.live.isChecked():
            return
        m = self.ctl.motor
        tab = self.current_tab()
        if m is None or m.mode != tab.mode:
            return
        try:
            m.update(tab.setpoint())
            m.set_waveform(self._waveform(tab))
        except MotorNotReady:
            pass

    def apply_limits(self, s: SafetyLimits, lim) -> None:
        if lim is None:
            m = self.ctl.motor
            lim = m.limits if m is not None else None
        if lim is None:
            from encos.models import DEFAULT_MODEL

            lim = DEFAULT_MODEL.limits
        for t in (self.t_pos, self.t_spd, self.t_cur, self.t_tq, self.t_fph):
            t.set_limits(s, lim)

    def update_snapshot(self, s: MotorSnapshot) -> None:
        self._last_pos = s.position_deg
        online = s.link == Link.ONLINE
        if self.btn_start.isEnabled() != online:
            self.btn_start.setEnabled(online)


def _commit_focused_spinbox() -> None:
    """입력 중인 숫자칸의 글자를 값으로 확정 (화면에 보이는 값 = 보내는 값).

    숫자칸은 입력 도중 값이 바뀌지 않게 해 두었으므로(keyboardTracking off), Ctrl+Enter 로 바로 시작하면
    확정 전의 예전 값이 나가던 문제가 있었다. 마우스로 [시작]을 누르면 포커스가 옮겨지며 확정된다.
    """
    w = QApplication.focusWidget()
    while w is not None and not isinstance(w, QAbstractSpinBox):
        w = w.parentWidget()
    if w is not None:
        w.interpretText()


class SafetyPanel(QGroupBox):
    safetyApplied = Signal(object)  # SafetyLimits

    def __init__(self, ctl: MotorController, parent=None):
        super().__init__(tr("안전 제한 (소프트 리밋)"), parent)
        self.ctl = ctl
        f = QGridLayout(self)
        self.max_cur = dspin(0, 220, 10.0, 1, 1.0, "A")
        self.max_tq = dspin(0, 320, 20.0, 1, 1.0, "Nm")
        self.max_spd = dspin(0, 135, 30.0, 1, 1.0, "rpm")
        self.hold_cur = dspin(0, 220, 20.0, 1, 1.0, "A")
        self.pos_en = QCheckBox(tr("위치 제한 사용"))
        self.pos_min = dspin(-36000, 36000, -180.0, 1, 5.0, "°")
        self.pos_max = dspin(-36000, 36000, 180.0, 1, 5.0, "°")
        f.addWidget(QLabel(tr("최대 전류")), 0, 0)
        f.addWidget(self.max_cur, 0, 1)
        f.addWidget(QLabel(tr("최대 토크")), 0, 2)
        f.addWidget(self.max_tq, 0, 3)
        f.addWidget(QLabel(tr("최대 속도")), 1, 0)
        f.addWidget(self.max_spd, 1, 1)
        f.addWidget(QLabel(tr("HOLD 전류 제한")), 1, 2)
        f.addWidget(self.hold_cur, 1, 3)
        f.addWidget(self.pos_en, 2, 0)
        f.addWidget(self.pos_min, 2, 1)
        f.addWidget(QLabel("~"), 2, 2, alignment=Qt.AlignCenter)
        f.addWidget(self.pos_max, 2, 3)
        self.btn = QPushButton(tr("적용"))
        self.btn.clicked.connect(self.apply)
        f.addWidget(self.btn, 3, 3)
        note = QLabel(tr("모델 한계 초과 값은 자동으로 잘림"))
        note.setStyleSheet(f"color:{MUTED}")
        f.addWidget(note, 3, 0, 1, 3)
        self.setToolTip(
            tr(
                "PC가 보내는 명령 값에 적용되는 소프트 리밋입니다.\n"
                "모델 절대 한계를 넘는 값은 자동으로 잘립니다.\n"
                "위치 제한 초과 시 속도·전류·토크 모드는 HOLD(속도 0 유지)로 전환됩니다.\n"
                "힘-위치 모드에서는 목표 위치·목표 속도·전향 토크에만 적용됩니다. KP·KD 항의 전류는 "
                "모터가 계산하므로 모터 PVT 전류 범위까지 나갈 수 있습니다."
            )
        )
        self.load(ctl.safety)

    def load(self, s: SafetyLimits) -> None:
        self.max_cur.setValue(s.max_current_a)
        self.max_tq.setValue(s.max_torque_nm)
        self.max_spd.setValue(s.max_speed_rpm)
        self.hold_cur.setValue(s.hold_current_a)
        en = s.pos_min_deg is not None and s.pos_max_deg is not None
        self.pos_en.setChecked(en)
        if en:
            self.pos_min.setValue(s.pos_min_deg)
            self.pos_max.setValue(s.pos_max_deg)

    def current(self) -> SafetyLimits:
        en = self.pos_en.isChecked()
        lo, hi = sorted((self.pos_min.value(), self.pos_max.value()))
        return SafetyLimits(
            max_current_a=self.max_cur.value(),
            max_torque_nm=self.max_tq.value(),
            max_speed_rpm=self.max_spd.value(),
            pos_min_deg=lo if en else None,
            pos_max_deg=hi if en else None,
            hold_current_a=self.hold_cur.value(),
        )

    def apply(self) -> None:
        s = self.ctl.apply_safety(self.current())
        self.load(s)
        kw = dict(cur=s.max_current_a, tq=s.max_torque_nm, spd=s.max_speed_rpm)
        if s.pos_min_deg is not None:
            msg = tr(
                "안전 제한 적용: 전류 {cur:g} A, 토크 {tq:g} Nm, 속도 {spd:g} rpm, 위치 {lo:g}~{hi:g}°",
                lo=s.pos_min_deg,
                hi=s.pos_max_deg,
                **kw,
            )
        else:
            msg = tr("안전 제한 적용: 전류 {cur:g} A, 토크 {tq:g} Nm, 속도 {spd:g} rpm", **kw)
        self.ctl.events.info(msg)
        self.safetyApplied.emit(s)
