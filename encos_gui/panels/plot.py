"""실시간 그래프 (pyqtgraph). Motor.history 링버퍼를 주기적으로 읽어 그린다.

그래프마다 위쪽 콤보박스로 표시할 데이터 종류를 고르고, 그래프 수(1~4)도 바꿀 수 있다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from encos.motor import History
from encos.protocol import RPM_PER_RAD_S

from ..controller import MotorController
from ..widgets import MUTED
from .record import fmt_elapsed, rec_button_style

pg.setConfigOptions(antialias=False, background="w", foreground="k")

_C = {c: i for i, c in enumerate(History.COLS)}


def _col(name: str, scale: float = 1.0) -> Callable[[np.ndarray], np.ndarray]:
    i = _C[name]
    if scale == 1.0:
        return lambda d: d[:, i]
    return lambda d: d[:, i] * scale


def _diff(a: str, b: str) -> Callable[[np.ndarray], np.ndarray]:
    ia, ib = _C[a], _C[b]
    return lambda d: d[:, ia] - d[:, ib]


@dataclass(frozen=True)
class PlotType:
    key: str
    label: str  # 콤보박스 이름
    axis: str  # 세로축 이름 (그래프 높이가 낮아도 잘리지 않게 짧게)
    unit: str
    color: str
    meas: Callable[[np.ndarray], np.ndarray]
    sp: Callable[[np.ndarray], np.ndarray] | None = None
    note: str = ""

    @property
    def title(self) -> str:
        return f"{self.label} ({self.unit})" + (f"  {self.note}" if self.note else "")


DEG2RAD = math.pi / 180.0
RPM2RADS = 1.0 / RPM_PER_RAD_S

PLOT_TYPES: tuple[PlotType, ...] = (
    PlotType("pos_deg", "위치", "위치", "°", "#1565c0", _col("position_deg"), _col("sp_position_deg")),
    PlotType(
        "pos_rad", "위치", "위치", "rad", "#1565c0", _col("position_deg", DEG2RAD), _col("sp_position_deg", DEG2RAD)
    ),
    PlotType("spd_rpm", "속도", "속도", "rpm", "#2e7d32", _col("speed_rpm"), _col("sp_speed_rpm")),
    PlotType(
        "spd_rads", "속도", "속도", "rad/s", "#2e7d32", _col("speed_rpm", RPM2RADS), _col("sp_speed_rpm", RPM2RADS)
    ),
    PlotType("cur", "상전류", "전류", "A", "#c62828", _col("current_a"), _col("sp_current_a")),
    PlotType(
        "tq", "추정 토크", "토크", "Nm", "#6a1b9a", _col("torque_est_nm"), _col("sp_torque_nm"), note="= 전류 × Kt"
    ),
    PlotType(
        "pos_err", "위치 오차", "위치 오차", "°", "#00838f", _diff("sp_position_deg", "position_deg"), note="= 목표 − 측정"
    ),
    PlotType(
        "spd_err", "속도 오차", "속도 오차", "rpm", "#00838f", _diff("sp_speed_rpm", "speed_rpm"), note="= 목표 − 측정"
    ),
    PlotType("temp_motor", "모터 온도", "모터 온도", "°C", "#5d4037", _col("motor_temp_c")),
    PlotType("temp_mos", "MOS 온도", "MOS 온도", "°C", "#ad1457", _col("mos_temp_c")),
)
PLOT_TYPE_BY_KEY = {p.key: p for p in PLOT_TYPES}

MAX_PLOTS = 4
DEFAULT_TYPES = ("pos_deg", "spd_rpm", "cur", "tq")
DEFAULT_COUNT = 3
# 그래프마다 왼쪽 축 폭이 다르면 위아래 그래프의 시간축이 어긋나므로 고정 폭 사용
LEFT_AXIS_WIDTH = 78


class _PlotSlot(QWidget):
    """콤보박스(종류 선택) + 그래프 하나."""

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        head = QHBoxLayout()
        head.setContentsMargins(4, 0, 0, 0)
        self.combo = QComboBox()
        for p in PLOT_TYPES:
            self.combo.addItem(p.title, p.key)
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.combo.setToolTip(f"그래프 {index + 1} 에 표시할 데이터")
        head.addWidget(self.combo)
        head.addStretch(1)
        lay.addLayout(head)

        self.pw = pg.PlotWidget()
        self.pw.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.pw.setMinimumHeight(90)
        p = self.pw.getPlotItem()
        p.showGrid(x=True, y=True, alpha=0.25)
        # 값이 작을 때 'm°', 'mrpm' 처럼 SI 접두어가 붙는 것 방지
        p.getAxis("left").enableAutoSIPrefix(False)
        p.getAxis("bottom").enableAutoSIPrefix(False)
        p.getAxis("left").setWidth(LEFT_AXIS_WIDTH)
        p.setClipToView(True)
        p.setDownsampling(auto=True, mode="peak")
        self.legend = p.addLegend(offset=(5, 5))
        self.curve = p.plot(pen=pg.mkPen("#1565c0", width=1.5), name="측정")
        self.sp_curve = p.plot(pen=pg.mkPen("#ff9800", width=1.5, style=Qt.DashLine), name="목표")
        self.plot = p
        lay.addWidget(self.pw, 1)
        self.ptype: PlotType = PLOT_TYPES[0]

    def set_type(self, key: str) -> None:
        pt = PLOT_TYPE_BY_KEY.get(key, PLOT_TYPES[0])
        self.ptype = pt
        i = self.combo.findData(pt.key)
        if i >= 0 and i != self.combo.currentIndex():
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(i)
            self.combo.blockSignals(False)
        self.plot.setLabel("left", pt.axis, units=pt.unit)
        self.curve.setPen(pg.mkPen(pt.color, width=1.5))
        self.clear()
        # 목표값이 없는 종류(온도, 오차)는 범례를 숨김
        self.legend.setVisible(pt.sp is not None)
        self.plot.enableAutoRange(axis="y")

    def clear(self) -> None:
        self.curve.setData([], [])
        self.sp_curve.setData([], [])


class PlotPanel(QWidget):
    recordToggleRequested = Signal()  # '데이터 기록' 탭의 설정으로 CSV 기록 시작/정지

    def __init__(self, ctl: MotorController, parent=None):
        super().__init__(parent)
        self.ctl = ctl
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("표시 구간"))
        self.window = QComboBox()
        for s in (5, 10, 30, 60, 120):
            self.window.addItem(f"{s} s", s)
        self.window.setCurrentIndex(1)
        bar.addWidget(self.window)
        bar.addWidget(QLabel("그래프 수"))
        self.count = QComboBox()
        for n in range(1, MAX_PLOTS + 1):
            self.count.addItem(str(n), n)
        bar.addWidget(self.count)
        self.pause = QCheckBox("일시정지")
        bar.addWidget(self.pause)
        self.show_sp = QCheckBox("목표값 표시")
        self.show_sp.setChecked(True)
        bar.addWidget(self.show_sp)
        self.btn_clear = QPushButton("지우기")
        self.btn_clear.clicked.connect(self._clear)
        bar.addWidget(self.btn_clear)
        bar.addStretch(1)
        self.info = QLabel("")
        self.info.setStyleSheet(f"color:{MUTED}")
        bar.addWidget(self.info)
        self.btn_rec = QPushButton("● CSV 기록")
        self.btn_rec.setToolTip("'데이터 기록' 탭에서 고른 데이터·순서·샘플링 주파수로 CSV 기록 시작/정지")
        self.btn_rec.clicked.connect(self.recordToggleRequested)
        bar.addWidget(self.btn_rec)
        lay.addLayout(bar)

        self._data: np.ndarray | None = None  # 마지막으로 그린 데이터 (일시정지 중 다시 그리기용)
        self.slots: list[_PlotSlot] = []
        for i in range(MAX_PLOTS):
            sl = _PlotSlot(i)
            sl.set_type(DEFAULT_TYPES[i])
            sl.combo.currentIndexChanged.connect(lambda _i, sl=sl: self._type_changed(sl))
            if i > 0:
                sl.plot.setXLink(self.slots[0].plot)
            self.slots.append(sl)
            lay.addWidget(sl, 1)
        self.count.currentIndexChanged.connect(lambda _i: self._apply_count())
        self.count.setCurrentIndex(DEFAULT_COUNT - 1)
        self._apply_count()

    def update_record_button(self) -> None:
        c = self.ctl.csv
        if c is None:
            txt, style = "● CSV 기록", rec_button_style(False)
        else:
            txt, style = f"■ 기록 정지  {fmt_elapsed(c.elapsed_s)}", rec_button_style(True)
        if txt != self.btn_rec.text():
            self.btn_rec.setText(txt)
        if style != self.btn_rec.styleSheet():
            self.btn_rec.setStyleSheet(style)
        self.btn_rec.setEnabled(self.ctl.connected)

    # ------------------------------------------------------------ 설정
    @property
    def visible_slots(self) -> list[_PlotSlot]:
        return self.slots[: int(self.count.currentData())]

    def _apply_count(self) -> None:
        n = int(self.count.currentData())
        for i, sl in enumerate(self.slots):
            sl.setVisible(i < n)
            # 시간축 이름은 맨 아래 그래프에만
            if i == n - 1:
                sl.plot.setLabel("bottom", "시간", units="s")
            else:
                sl.plot.setLabel("bottom", None)
        self.refresh(force=True)

    def _type_changed(self, sl: _PlotSlot) -> None:
        sl.set_type(sl.combo.currentData())
        self.refresh(force=True)

    def plot_types(self) -> list[str]:
        return [sl.ptype.key for sl in self.slots]

    def set_plot_types(self, keys) -> None:
        for sl, k in zip(self.slots, keys):
            if k in PLOT_TYPE_BY_KEY:
                sl.set_type(k)

    def plot_count(self) -> int:
        return int(self.count.currentData())

    def set_plot_count(self, n: int) -> None:
        self.count.setCurrentIndex(max(1, min(MAX_PLOTS, int(n))) - 1)

    # ------------------------------------------------------------ 그리기
    def _clear(self) -> None:
        m = self.ctl.motor
        if m is not None:
            m.history.clear()
        self._data = None
        for sl in self.slots:
            sl.clear()

    def refresh(self, force: bool = False) -> None:
        """메인 윈도우 타이머에서 호출 (보이는 탭일 때만).

        force: 일시정지 중에도 다시 그림 (종류/개수 변경 시). 이때는 멈춘 시점의 데이터를 쓴다.
        """
        if not self.isVisible():
            return
        self.update_record_button()
        paused = self.pause.isChecked()
        if paused and not force:
            return
        if paused and self._data is not None:
            data = self._data
        else:
            m = self.ctl.motor
            if m is None:
                return
            data = m.history.get(float(self.window.currentData()))
            self._data = data
        if len(data) == 0:
            return
        t = data[:, 0]
        show_sp = self.show_sp.isChecked()
        for sl in self.visible_slots:
            pt = sl.ptype
            y = pt.meas(data)
            ok = ~np.isnan(y)
            sl.curve.setData(t[ok], y[ok])
            if show_sp and pt.sp is not None:
                ys = pt.sp(data)
                # NaN(정지 등 목표 없음 구간)을 걸러내지 않고 그대로 넘겨야 선이 끊겨 보인다.
                # 걸러내면 정지 전/후 점이 직선으로 이어져 정지 구간이 목표값으로 덮여 그려짐.
                if np.isfinite(ys).any():
                    sl.sp_curve.setData(t, ys, connect="finite")
                else:
                    sl.sp_curve.setData([], [])
            else:
                sl.sp_curve.setData([], [])
        if len(t) > 1:
            span = t[-1] - t[0]
            rate = (len(t) - 1) / span if span > 0 else 0
            self.info.setText(f"{len(t)} 점, 피드백 {rate:.0f} Hz")
