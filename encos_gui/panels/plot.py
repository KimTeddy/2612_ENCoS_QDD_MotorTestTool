"""실시간 그래프 (pyqtgraph). Motor.history 링버퍼를 주기적으로 읽어 그린다."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..controller import MotorController
from ..widgets import MUTED

pg.setConfigOptions(antialias=False, background="w", foreground="k")


class PlotPanel(QWidget):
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
        lay.addLayout(bar)

        self.glw = pg.GraphicsLayoutWidget()
        lay.addWidget(self.glw, 1)
        specs = [
            ("위치", "°", "#1565c0"),
            ("속도", "rpm", "#2e7d32"),
            ("상전류", "A", "#c62828"),
        ]
        self.plots = []
        self.curves = []
        self.sp_curves = []
        sp_pen = pg.mkPen("#ff9800", width=1.5, style=Qt.DashLine)
        for i, (name, unit, color) in enumerate(specs):
            p = self.glw.addPlot(row=i, col=0)
            p.showGrid(x=True, y=True, alpha=0.25)
            p.setLabel("left", name, units=unit)
            # 값이 작을 때 'm°', 'mrpm' 처럼 SI 접두어가 붙는 것 방지
            p.getAxis("left").enableAutoSIPrefix(False)
            p.getAxis("bottom").enableAutoSIPrefix(False)
            p.setClipToView(True)
            p.setDownsampling(auto=True, mode="peak")
            if i == 0:
                p.addLegend(offset=(5, 5))
            c = p.plot(pen=pg.mkPen(color, width=1.5), name="측정")
            s = p.plot(pen=sp_pen, name="목표")
            if i > 0:
                p.setXLink(self.plots[0])
            self.plots.append(p)
            self.curves.append(c)
            self.sp_curves.append(s)
        self.plots[-1].setLabel("bottom", "시간", units="s")

    def _clear(self) -> None:
        m = self.ctl.motor
        if m is not None:
            m.history.clear()
        for c in self.curves + self.sp_curves:
            c.setData([], [])

    def refresh(self) -> None:
        """메인 윈도우 타이머에서 호출 (보이는 탭일 때만)."""
        if self.pause.isChecked() or not self.isVisible():
            return
        m = self.ctl.motor
        if m is None:
            return
        data = m.history.get(float(self.window.currentData()))
        if len(data) == 0:
            return
        t = data[:, 0]
        # 측정: 1=pos, 2=speed, 3=current / 목표: 5=sp_pos, 6=sp_speed, 7=sp_current
        for i, (col, spcol) in enumerate(((1, 5), (2, 6), (3, 7))):
            y = data[:, col]
            ok = ~np.isnan(y)
            self.curves[i].setData(t[ok], y[ok])
            if self.show_sp.isChecked():
                ys = data[:, spcol]
                # NaN(정지 등 목표 없음 구간)을 걸러내지 않고 그대로 넘겨야 선이 끊겨 보인다.
                # 걸러내면 정지 전/후 점이 직선으로 이어져 정지 구간이 목표값으로 덮여 그려짐.
                if np.isfinite(ys).any():
                    self.sp_curves[i].setData(t, ys, connect="finite")
                else:
                    self.sp_curves[i].setData([], [])
            else:
                self.sp_curves[i].setData([], [])
        if len(t) > 1:
            span = t[-1] - t[0]
            rate = (len(t) - 1) / span if span > 0 else 0
            self.info.setText(f"{len(t)} 점, 피드백 {rate:.0f} Hz")
