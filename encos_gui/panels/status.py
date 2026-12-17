"""모터 상태 표시 패널 (2열 압축 배치)."""

from __future__ import annotations

import math

from PySide6.QtWidgets import QGridLayout, QGroupBox, QLabel

from encos.motor import MODE_TEXT_KO, ControlMode, MotorSnapshot, describe_setpoint
from encos.protocol import RPM_PER_RAD_S

from ..widgets import MUTED, ElidedLabel, ValueLabel, fmt

# 상태가 바뀌어도 라벨 높이가 같도록 모든 스타일에 같은 여백/굵기를 준다
_BADGE = "padding:1px 6px;border-radius:3px;font-weight:bold;"


class StatusPanel(QGroupBox):
    def __init__(self, parent=None):
        super().__init__("모터 상태", parent)
        g = QGridLayout(self)
        g.setVerticalSpacing(1)
        g.setHorizontalSpacing(8)
        # 큰 값: 최악의 경우 '-36000.00 °', '-135.00 rpm' (11자)
        self.pos = ValueLabel(big=True, min_chars=11)
        self.pos_rad = ValueLabel(min_chars=11)
        self.spd = ValueLabel(big=True, min_chars=11)
        self.spd_rad = ValueLabel(min_chars=11)
        self.cur = ValueLabel(min_chars=10)
        self.tq = ValueLabel(min_chars=10)
        self.tmotor = ValueLabel(min_chars=10)
        self.tmos = ValueLabel(min_chars=10)
        self.mode = QLabel("-")
        self.err = QLabel("-")
        self.age = ValueLabel(min_chars=10)
        self.sp = ElidedLabel("-")  # 한 줄 고정 (파형 설명이 붙어도 높이 불변)
        for w in (self.pos_rad, self.spd_rad):
            w.setStyleSheet(f"color:{MUTED}")

        def lab(text):
            return QLabel(text)

        # (행, 왼쪽 라벨, 왼쪽 값, 오른쪽 라벨, 오른쪽 값)
        rows = [
            ("위치", self.pos, "속도", self.spd),
            ("", self.pos_rad, "", self.spd_rad),
            ("상전류", self.cur, "추정 토크", self.tq),
            ("모터 온도", self.tmotor, "MOS 온도", self.tmos),
            ("제어 모드", self.mode, "피드백 경과", self.age),
        ]
        for r, (la, va, lb, vb) in enumerate(rows):
            g.addWidget(lab(la), r, 0)
            g.addWidget(va, r, 1)
            g.addWidget(lab(lb), r, 2)
            g.addWidget(vb, r, 3)
        r = len(rows)
        g.addWidget(lab("오류"), r, 0)
        g.addWidget(self.err, r, 1, 1, 3)
        g.addWidget(lab("목표값"), r + 1, 0)
        g.addWidget(self.sp, r + 1, 1, 1, 3)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        self.tq.setToolTip("상전류 × Kt 로 계산한 추정값")
        self._err_state = None
        self._mode_state = None

    def update_snapshot(self, s: MotorSnapshot) -> None:
        self.pos.set(fmt(s.position_deg, "9.2f", " °"))
        self.pos_rad.set(fmt(None if s.position_deg is None else math.radians(s.position_deg), "9.4f", " rad"))
        self.spd.set(fmt(s.speed_rpm, "8.2f", " rpm"))
        self.spd_rad.set(fmt(None if s.speed_rpm is None else s.speed_rpm / RPM_PER_RAD_S, "9.3f", " rad/s"))
        self.cur.set(fmt(s.current_a, "8.2f", " A"))
        self.tq.set(fmt(s.torque_est_nm, "8.1f", " Nm"))
        self.tmotor.set(fmt(s.motor_temp_c, "6.1f", " °C"))
        self.tmos.set(fmt(s.mos_temp_c, "6.1f", " °C"))
        age = s.feedback_age_s
        self.age.set("-" if age is None else (f"{age * 1000:6.0f} ms" if age < 10 else f"{age:6.0f} s"))
        if s.error != self._err_state:
            self._err_state = s.error
            self.err.setText(f"{s.error_text} ({s.error})")
            self.err.setStyleSheet(
                "QLabel{" + _BADGE + ("background:#c62828;color:white}" if s.error else "color:#43a047}")
            )
        key = (s.mode, id(s.setpoint), s.waveform)
        if key != self._mode_state:
            self._mode_state = key
            self.mode.setText(MODE_TEXT_KO[s.mode])
            style = {
                ControlMode.IDLE: f"color:{MUTED}",
                ControlMode.HOLD: "color:white;background:#e65100",
            }.get(s.mode, "color:white;background:#1565c0")
            self.mode.setStyleSheet("QLabel{" + _BADGE + style + "}")
            txt = describe_setpoint(s.setpoint)
            if s.waveform is not None:
                w = s.waveform
                txt += f"  + {w.kind} 진폭 {w.amplitude:g} @ {w.frequency_hz:g} Hz"
            self.sp.set_full_text(txt)
