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
    # 세로축 최소 범위. 값이 거의 일정할 때 6e-30 같은 미세 눈금으로 확대되는 것 방지
    min_span: float = 0.1

    @property
    def title(self) -> str:
        return f"{self.label} ({self.unit})" + (f"  {self.note}" if self.note else "")


DEG2RAD = math.pi / 180.0
RPM2RADS = 1.0 / RPM_PER_RAD_S

PLOT_TYPES: tuple[PlotType, ...] = (
    PlotType("pos_deg", "위치", "위치", "°", "#1565c0", _col("position_deg"), _col("sp_position_deg"), min_span=0.2),
    PlotType(
        "pos_rad",
        "위치",
        "위치",
        "rad",
        "#1565c0",
        _col("position_deg", DEG2RAD),
        _col("sp_position_deg", DEG2RAD),
        min_span=0.004,
    ),
    PlotType("spd_rpm", "속도", "속도", "rpm", "#2e7d32", _col("speed_rpm"), _col("sp_speed_rpm"), min_span=0.5),
    PlotType(
        "spd_rads",
        "속도",
        "속도",
        "rad/s",
        "#2e7d32",
        _col("speed_rpm", RPM2RADS),
        _col("sp_speed_rpm", RPM2RADS),
        min_span=0.05,
    ),
    PlotType("cur", "상전류", "전류", "A", "#c62828", _col("current_a"), _col("sp_current_a"), min_span=0.1),
    PlotType(
        "tq",
        "추정 토크",
        "토크",
        "Nm",
        "#6a1b9a",
        _col("torque_est_nm"),
        _col("sp_torque_nm"),
        note="= 전류 × Kt",
        min_span=0.25,
    ),
    PlotType(
        "pos_err",
        "위치 오차",
        "위치 오차",
        "°",
        "#00838f",
        _diff("sp_position_deg", "position_deg"),
        note="= 목표 − 측정",
        min_span=0.2,
    ),
    PlotType(
        "spd_err",
        "속도 오차",
        "속도 오차",
        "rpm",
        "#00838f",
        _diff("sp_speed_rpm", "speed_rpm"),
        note="= 목표 − 측정",
        min_span=0.5,
    ),
    PlotType("temp_motor", "모터 온도", "모터 온도", "°C", "#5d4037", _col("motor_temp_c"), min_span=2.0),
    PlotType("temp_mos", "MOS 온도", "MOS 온도", "°C", "#ad1457", _col("mos_temp_c"), min_span=2.0),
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
        # 마우스 휠/끌기는 시간축만 확대·이동. 세로축은 항상 '보이는 구간의 데이터' 에 자동으로 맞춤
        vb = p.getViewBox()
        vb.setMouseEnabled(x=True, y=False)
        vb.setAutoVisible(y=True)
        p.hideButtons()  # 'A'(자동 범위) 버튼 대신 [실시간] 버튼 사용
        self.vb = vb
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
        self.vb.setLimits(minYRange=pt.min_span)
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
        self.btn_live = QPushButton("▶ 실시간")
        self.btn_live.setToolTip(
            "확대·이동해서 멈춘 보기를 풀고 최신 데이터를 따라갑니다.\n"
            "그래프 위에서 마우스 휠 = 시간축 확대/축소, 끌기 = 시간축 이동.\n"
            "축소하거나 오른쪽 끝(최신)이 보이게 두면 계속 실시간으로 따라갑니다."
        )
        self.btn_live.clicked.connect(self._go_live)
        bar.addWidget(self.btn_live)
        bar.addStretch(1)
        self.info = QLabel("")
        self.info.setStyleSheet(f"color:{MUTED}")
        bar.addWidget(self.info)
        self.btn_rec = QPushButton("● CSV 기록")
        self.btn_rec.setToolTip("'데이터 기록' 탭에서 고른 데이터·순서·샘플링 주파수로 CSV 기록 시작/정지")
        self.btn_rec.clicked.connect(self.recordToggleRequested)
        bar.addWidget(self.btn_rec)
        lay.addLayout(bar)

        # 시간축 보기 상태
        #  follow=True : 오른쪽 끝을 최신 데이터에 고정하고 span 초 만큼 보여 줌 (실시간)
        #  follow=False: 사용자가 확대/이동한 구간을 그대로 둠 (그 구간의 데이터를 버퍼에서 가져옴)
        self._follow = True
        self._span = float(self.window.currentData())
        self._t_pause: float | None = None  # 일시정지한 순간의 최신 시각
        self._dirty = True  # 보기 구간/설정이 바뀌어 다시 그려야 함
        self._last_x: tuple[float, float] | None = None
        self.window.currentIndexChanged.connect(lambda _i: self._window_changed())
        self.pause.toggled.connect(lambda _on: self._mark_dirty())
        self.show_sp.toggled.connect(lambda _on: self._mark_dirty())
        self.slots: list[_PlotSlot] = []
        for i in range(MAX_PLOTS):
            sl = _PlotSlot(i)
            sl.set_type(DEFAULT_TYPES[i])
            sl.combo.currentIndexChanged.connect(lambda _i, sl=sl: self._type_changed(sl))
            if i > 0:
                sl.plot.setXLink(self.slots[0].plot)
            sl.vb.sigRangeChangedManually.connect(lambda _mask, sl=sl: self._on_user_range(sl))
            self.slots.append(sl)
            lay.addWidget(sl, 1)
        self.count.currentIndexChanged.connect(lambda _i: self._apply_count())
        self.count.setCurrentIndex(DEFAULT_COUNT - 1)
        self._apply_count()
        self._update_live_button()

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
        self._dirty = True
        self.refresh(force=True)

    def _type_changed(self, sl: _PlotSlot) -> None:
        sl.set_type(sl.combo.currentData())
        self._dirty = True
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

    # ------------------------------------------------------------ 시간축 보기
    def _mark_dirty(self) -> None:
        self._dirty = True

    def _t_ref(self) -> float | None:
        """보기의 기준이 되는 최신 시각 (일시정지 중이면 멈춘 순간)."""
        m = self.ctl.motor
        if m is None:
            return None
        if self.pause.isChecked():
            if self._t_pause is None:
                self._t_pause = m.history.last_t()
            return self._t_pause
        self._t_pause = None
        return m.history.last_t()

    def _window_changed(self) -> None:
        self._span = float(self.window.currentData())
        self._follow = True
        self._dirty = True
        self._update_live_button()
        self.refresh(force=True)

    def _go_live(self) -> None:
        self._follow = True
        if self.pause.isChecked():
            self.pause.setChecked(False)
        self._dirty = True
        self._update_live_button()
        self.refresh(force=True)

    def _on_user_range(self, sl: _PlotSlot) -> None:
        """마우스 휠/끌기로 시간축이 바뀜.

        오른쪽 끝이 최신 데이터까지 보이면(축소, 오른쪽으로 이동) 그 폭으로 계속 실시간,
        최신 데이터가 화면 밖이면(확대, 왼쪽으로 이동) 그 구간에 멈춰 둔다.
        """
        x0, x1 = sl.vb.viewRange()[0]
        t_ref = self._t_ref()
        span = max(0.05, x1 - x0)
        if t_ref is not None and x1 >= t_ref - (0.02 * span + 0.05):
            self._follow = True
            self._span = span
        else:
            self._follow = False
        self._dirty = True
        self._update_live_button()
        self.refresh(force=True)

    def _update_live_button(self) -> None:
        live = self._follow and not self.pause.isChecked()
        self.btn_live.setEnabled(not live)

    # ------------------------------------------------------------ 그리기
    def _clear(self) -> None:
        m = self.ctl.motor
        if m is not None:
            m.history.clear()
        self._t_pause = None
        self._follow = True
        self._span = float(self.window.currentData())
        self._dirty = True
        self._update_live_button()
        for sl in self.slots:
            sl.clear()

    def refresh(self, force: bool = False) -> None:
        """메인 윈도우 타이머에서 호출 (보이는 탭일 때만).

        실시간이면 매번 최신 구간을 그리고, 멈춘 보기(확대/이동, 일시정지)이면 보기가 바뀔 때만 다시 그린다.
        """
        if not self.isVisible():
            return
        self.update_record_button()
        self._update_live_button()
        t_ref = self._t_ref()
        if t_ref is None:
            return
        paused = self.pause.isChecked()
        if self._follow:
            if paused and not (self._dirty or force):
                return
            x0, x1 = t_ref - self._span, t_ref
            if self._last_x != (x0, x1):
                self._last_x = (x0, x1)
                self.slots[0].plot.setXRange(x0, x1, padding=0)
            lo, hi = x0 - 0.02 * self._span, x1
        else:
            if not (self._dirty or force):
                return
            x0, x1 = self.slots[0].vb.viewRange()[0]
            self._last_x = None
            w = x1 - x0
            lo, hi = x0 - 0.05 * w, min(x1 + 0.05 * w, t_ref)
        self._dirty = False
        m = self.ctl.motor
        data = m.history.get_range(lo, hi) if m is not None else np.empty((0, len(History.COLS)))
        t = data[:, 0]
        show_sp = self.show_sp.isChecked()
        for sl in self.visible_slots:
            pt = sl.ptype
            if len(data) == 0:
                sl.clear()
                continue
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
        mode = "실시간" if self._follow and not paused else ("일시정지" if paused else "멈춘 구간")
        if len(t) > 1:
            span = t[-1] - t[0]
            rate = (len(t) - 1) / span if span > 0 else 0
            self.info.setText(f"{mode} · 보기 {x1 - x0:.3g} s · {len(t)} 점 · 피드백 {rate:.0f} Hz")
        else:
            self.info.setText(f"{mode} · 보기 {x1 - x0:.3g} s · 데이터 없음")
