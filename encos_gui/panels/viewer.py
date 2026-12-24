"""CSV 뷰어: 데이터 기록 탭이나 CLI 가 저장한 CSV 를 열어 그래프로 본다.

통합판은 메인 창의 '데이터 보기' 탭, 분리판은 따로 실행하는 ENCoSViewer(encos_gui/viewer_app.py)가 이 패널을 쓴다.
모터 연결과는 관계없다 (파일만 읽음).
"""

from __future__ import annotations

import csv
import logging
import math
import os
import threading

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from encos.i18n import N_, tr
from encos.protocol import RPM_PER_RAD_S
from encos.recorder import RECORD_FIELD_BY_NAME, RecordData, load_record_csv

from ..widgets import MUTED, ElidedLabel

pg.setConfigOptions(antialias=False, background="w", foreground="k")
log = logging.getLogger("encos.viewer")

MAX_PLOTS = 4
LEFT_AXIS_WIDTH = 78  # 실시간 그래프와 같게 (위아래 그래프의 시간축이 맞도록)
REF_COLOR = "#ff9800"
OTHER_COLOR = "#00838f"

# 측정값 열 → (목표값 열, 목표값에 곱할 배율). 목표값은 같은 그래프에 점선으로 겹쳐 그린다.
REF_OF = {
    "pos_deg": ("pos_ref_deg", 1.0),
    "pos_rad": ("pos_ref_deg", math.pi / 180.0),
    "spd_rpm": ("spd_ref_rpm", 1.0),
    "spd_rads": ("spd_ref_rpm", 1.0 / RPM_PER_RAD_S),
    "cur_A": ("cur_ref_A", 1.0),
    "tq_Nm": ("tq_ref_Nm", 1.0),
}
REF_COLUMNS = {ref for ref, _ in REF_OF.values()}
COLORS = {
    "pos_deg": "#1565c0",
    "pos_rad": "#1565c0",
    "pos_ref_deg": "#1565c0",
    "spd_rpm": "#2e7d32",
    "spd_rads": "#2e7d32",
    "spd_ref_rpm": "#2e7d32",
    "cur_A": "#c62828",
    "cur_ref_A": "#c62828",
    "tq_Nm": "#6a1b9a",
    "tq_ref_Nm": "#6a1b9a",
    "temp_motor_C": "#5d4037",
    "temp_mos_C": "#ad1457",
}
# 세로축 최소 범위 (값이 거의 일정할 때 미세 눈금으로 확대되지 않게, 실시간 그래프와 같은 값)
MIN_SPAN = {
    "pos_deg": 0.2,
    "pos_ref_deg": 0.2,
    "pos_rad": 0.004,
    "spd_rpm": 0.5,
    "spd_ref_rpm": 0.5,
    "spd_rads": 0.05,
    "cur_A": 0.1,
    "cur_ref_A": 0.1,
    "tq_Nm": 0.25,
    "tq_ref_Nm": 0.25,
    "temp_motor_C": 2.0,
    "temp_mos_C": 2.0,
    "mode": 1.0,
    "err": 1.0,
    "fb_age_ms": 1.0,
}
# 세로축 이름: 기록 항목 이름이 길면 짧게
AXIS_NAMES = {"t": N_("시간"), "cur_A": N_("전류"), "tq_Nm": N_("토크")}


def column_title(name: str) -> str:
    """목록에 보일 열 이름 ('위치 [°]  (pos_deg)'). 이 프로그램이 모르는 열은 이름 그대로."""
    f = RECORD_FIELD_BY_NAME.get(name)
    return f"{f.title}  ({name})" if f else name


def axis_name(name: str) -> tuple[str, str]:
    """(세로축 이름, 단위)"""
    f = RECORD_FIELD_BY_NAME.get(name)
    if f is None:
        return name, ""
    return tr(AXIS_NAMES.get(name, f.label)), f.unit


def _fmt(v: float) -> str:
    return f"{v:.5g}"


class _ViewSlot(QWidget):
    """열 선택 + 구간 통계 + 그래프 하나."""

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        head = QHBoxLayout()
        head.setContentsMargins(4, 0, 4, 0)
        self.combo = QComboBox()
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.combo.setToolTip(tr("그래프 {n} 에 표시할 열", n=index + 1))
        head.addWidget(self.combo)
        head.addStretch(1)
        self.cursor_label = QLabel("")
        self.stats = QLabel("")
        for w in (self.cursor_label, self.stats):
            w.setStyleSheet(f"color:{MUTED}")
        head.addWidget(self.cursor_label)
        head.addSpacing(16)
        head.addWidget(self.stats)
        lay.addLayout(head)

        self.pw = pg.PlotWidget()
        self.pw.setAcceptDrops(False)  # 파일 끌어다 놓기는 패널이 받는다
        self.pw.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.pw.setMinimumHeight(90)
        p = self.pw.getPlotItem()
        p.showGrid(x=True, y=True, alpha=0.25)
        p.getAxis("left").enableAutoSIPrefix(False)
        p.getAxis("bottom").enableAutoSIPrefix(False)
        p.getAxis("left").setWidth(LEFT_AXIS_WIDTH)
        p.setClipToView(True)
        p.setDownsampling(auto=True, mode="peak")
        vb = p.getViewBox()
        vb.setMouseEnabled(x=True, y=False)  # 휠/끌기는 시간축만, 세로축은 보이는 구간에 자동으로 맞춤
        vb.setAutoVisible(y=True)
        p.hideButtons()
        self.legend = p.addLegend(offset=(5, 5))
        self.curve = p.plot(pen=pg.mkPen(OTHER_COLOR, width=1.5), name=tr("측정"))
        self.ref_curve = p.plot(pen=pg.mkPen(REF_COLOR, width=1.5, style=Qt.DashLine), name=tr("목표"))
        self.cursor = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#757575", width=1, style=Qt.DotLine))
        self.cursor.setVisible(False)
        p.addItem(self.cursor, ignoreBounds=True)
        self.plot = p
        self.vb = vb
        lay.addWidget(self.pw, 1)
        self.name: str | None = None


class ViewerPanel(QWidget):
    fileLoaded = Signal(str)  # 경로
    _loaded = Signal(str, object, object)  # 경로, RecordData | None, 오류 메시지 | None (읽기 스레드 → 화면)
    _progress = Signal(float)

    def __init__(self, start_dir=None, parent=None):
        """start_dir: 파일 열기 창이 처음 보여 줄 폴더 (문자열, 또는 문자열을 돌려주는 함수)."""
        super().__init__(parent)
        self._start_dir = start_dir
        self.show_errors = True  # False: 열기 실패를 확인 창 없이 로그와 안내 칸에만 (동작 확인용 실행)
        self.data: RecordData | None = None
        self._x = np.empty(0)
        self._sorted = True
        self._loading = False
        self.setAcceptDrops(True)
        lay = QVBoxLayout(self)

        bar = QHBoxLayout()
        self.btn_open = QPushButton(tr("열기…"))
        self.btn_open.setToolTip(tr("CSV 파일 열기 (이 창에 끌어다 놓아도 됩니다)"))
        self.btn_open.clicked.connect(self.open_dialog)
        bar.addWidget(self.btn_open)
        self.file_label = ElidedLabel(tr("열린 파일 없음"))
        bar.addWidget(self.file_label, 1)
        self.info = QLabel("")
        self.info.setStyleSheet(f"color:{MUTED}")
        bar.addWidget(self.info)
        bar.addSpacing(12)
        bar.addWidget(QLabel(tr("그래프 수")))
        self.count = QComboBox()
        for n in range(1, MAX_PLOTS + 1):
            self.count.addItem(str(n), n)
        self.count.setCurrentIndex(2)
        bar.addWidget(self.count)
        self.show_ref = QCheckBox(tr("목표값 표시"))
        self.show_ref.setChecked(True)
        bar.addWidget(self.show_ref)
        self.btn_fit = QPushButton(tr("전체 보기"))
        self.btn_fit.setToolTip(
            tr("가로축을 파일 전체로 되돌립니다. 그래프 위에서 마우스 휠 = 시간축 확대/축소, 끌기 = 시간축 이동.")
        )
        self.btn_fit.clicked.connect(self.fit)
        bar.addWidget(self.btn_fit)
        self.bar = bar  # 단독 실행 창이 오른쪽 끝에 언어 선택을 붙인다
        lay.addLayout(bar)

        self.placeholder = QLabel(
            tr("CSV 파일을 열거나 이 창에 끌어다 놓으세요.\n'데이터 기록' 탭에서 저장한 파일을 그래프로 봅니다.")
        )
        self.placeholder.setAlignment(Qt.AlignCenter)
        self.placeholder.setWordWrap(True)
        self.placeholder.setStyleSheet(f"color:{MUTED};font-size:11pt")
        lay.addWidget(self.placeholder, 1)

        self.plots = QWidget()
        pl = QVBoxLayout(self.plots)
        pl.setContentsMargins(0, 0, 0, 0)
        self.slots: list[_ViewSlot] = []
        self._proxies = []
        for i in range(MAX_PLOTS):
            sl = _ViewSlot(i)
            sl.combo.currentIndexChanged.connect(lambda _i, sl=sl: self._slot_changed(sl))
            if i > 0:
                sl.plot.setXLink(self.slots[0].plot)
            self._proxies.append(
                pg.SignalProxy(sl.pw.scene().sigMouseMoved, rateLimit=30, slot=lambda ev, sl=sl: self._mouse_moved(sl, ev[0]))
            )
            self.slots.append(sl)
            pl.addWidget(sl, 1)
        lay.addWidget(self.plots, 1)
        self.plots.setVisible(False)

        # 보이는 구간 통계는 확대/이동이 멈춘 뒤에 한 번 계산
        self._stats_timer = QTimer(self)
        self._stats_timer.setSingleShot(True)
        self._stats_timer.setInterval(120)
        self._stats_timer.timeout.connect(self._update_stats)
        self.slots[0].vb.sigXRangeChanged.connect(lambda *_: self._stats_timer.start())
        self.count.currentIndexChanged.connect(lambda _i: self._apply_count())
        self.show_ref.toggled.connect(lambda _on: self._redraw())
        self._loaded.connect(self._on_loaded)
        self._progress.connect(self._on_progress)
        self._set_controls_enabled(False)

    # ------------------------------------------------------------ 파일
    def _dialog_dir(self) -> str:
        if self.data is not None:
            return os.path.dirname(self.data.path)
        d = self._start_dir() if callable(self._start_dir) else self._start_dir
        d = os.path.abspath(d) if d else os.getcwd()
        return d if os.path.isdir(d) else os.getcwd()

    def open_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("CSV 파일 열기"), self._dialog_dir(), tr("CSV 파일 (*.csv);;모든 파일 (*)")
        )
        if path:
            self.load(path)

    def load(self, path: str) -> bool:
        """파일을 백그라운드에서 읽고, 다 읽으면 그래프를 그린다. 이미 읽는 중이면 False."""
        if self._loading:
            return False
        self._loading = True
        self.btn_open.setEnabled(False)
        self.info.setText(tr("불러오는 중… {pct:.0f}%", pct=0))

        def work():
            try:
                res, err = load_record_csv(path, progress=self._progress.emit), None
            except (OSError, ValueError, UnicodeDecodeError, csv.Error, MemoryError) as e:
                res, err = None, str(e) or type(e).__name__
            self._loaded.emit(path, res, err)

        threading.Thread(target=work, name="csv-load", daemon=True).start()
        return True

    @property
    def loading(self) -> bool:
        return self._loading

    def _on_progress(self, p: float) -> None:
        if self._loading:
            self.info.setText(tr("불러오는 중… {pct:.0f}%", pct=p * 100))

    def _on_loaded(self, path: str, res, err) -> None:
        self._loading = False
        self.btn_open.setEnabled(True)
        if err is not None:
            log.warning("CSV 열기 실패 %s: %s", path, err)
            self._show_info()
            if self.show_errors:
                QMessageBox.warning(self, tr("CSV 열기 실패"), f"{os.path.basename(path)}\n\n{err}")
            return
        self.set_data(res)

    def set_data(self, data: RecordData) -> None:
        """읽은 데이터를 그래프에 띄운다 (열 선택은 측정값 열부터 차례로)."""
        self.data = data
        x = data.x
        self._x = x
        self._sorted = bool(len(x) < 2 or np.all(np.diff(x) >= 0))
        names = [n for n in data.names if n != "t"] or list(data.names)
        measured = [n for n in names if n not in REF_COLUMNS] or names
        for i, sl in enumerate(self.slots):
            sl.combo.blockSignals(True)
            sl.combo.clear()
            for n in names:
                sl.combo.addItem(column_title(n), n)
            pick = measured[i] if i < len(measured) else names[min(i, len(names) - 1)]
            sl.combo.setCurrentIndex(max(0, sl.combo.findData(pick)))
            sl.combo.blockSignals(False)
            sl.cursor.setVisible(False)
            sl.cursor_label.setText("")
        self.count.blockSignals(True)
        self.count.setCurrentIndex(min(len(measured), MAX_PLOTS) - 1)
        self.count.blockSignals(False)
        fin = x[np.isfinite(x)]
        if len(fin):
            x0, x1 = float(fin.min()), float(fin.max())
            pad = (x1 - x0) * 0.02 or 1.0
            for sl in self.slots:
                sl.vb.setLimits(xMin=x0 - pad, xMax=x1 + pad)
        self.file_label.set_full_text(os.path.basename(data.path))
        self.file_label.setToolTip(data.path)
        self._show_info()
        self.placeholder.setVisible(False)
        self.plots.setVisible(True)
        self._set_controls_enabled(True)
        self._apply_count()
        self.fit()
        self.fileLoaded.emit(data.path)

    def take_state_from(self, old: ViewerPanel) -> None:
        """언어를 바꿔 창을 다시 만들 때 이전 패널의 파일과 보기 상태를 넘겨받는다 (다시 읽지 않음)."""
        if old.data is None:
            return
        self.set_data(old.data)
        for a, b in zip(old.slots, self.slots):
            b.combo.setCurrentIndex(a.combo.currentIndex())
        self.count.setCurrentIndex(old.count.currentIndex())
        self.show_ref.setChecked(old.show_ref.isChecked())
        x0, x1 = old.slots[0].vb.viewRange()[0]
        self.slots[0].plot.setXRange(x0, x1, padding=0)

    def _show_info(self) -> None:
        d = self.data
        if d is None:
            self.info.setText("")
            return
        parts = [tr("{n:,} 행", n=d.rows)]
        if d.duration_s is not None:
            parts.append(f"{d.duration_s:.1f} s")
        if d.rate_hz:
            parts.append(tr("약 {hz} Hz", hz=f"{d.rate_hz:.4g}"))
        if d.bad_rows:
            parts.append(tr("건너뛴 행 {n}", n=d.bad_rows))
        self.info.setText(" · ".join(parts))

    def _set_controls_enabled(self, on: bool) -> None:
        for w in (self.count, self.show_ref, self.btn_fit):
            w.setEnabled(on)

    # ------------------------------------------------------------ 끌어다 놓기
    @staticmethod
    def _drop_path(mime) -> str | None:
        for u in mime.urls():
            if u.isLocalFile() and u.toLocalFile().lower().endswith(".csv"):
                return u.toLocalFile()
        return None

    def dragEnterEvent(self, ev) -> None:
        if self._drop_path(ev.mimeData()):
            ev.acceptProposedAction()

    def dropEvent(self, ev) -> None:
        p = self._drop_path(ev.mimeData())
        if p:
            ev.acceptProposedAction()
            self.load(p)

    # ------------------------------------------------------------ 그래프
    @property
    def visible_slots(self) -> list[_ViewSlot]:
        return self.slots[: int(self.count.currentData())]

    def _apply_count(self) -> None:
        n = int(self.count.currentData())
        has_t = self.data is not None and self.data.has_time
        for i, sl in enumerate(self.slots):
            sl.setVisible(i < n)
            if i == n - 1:  # 가로축 이름은 맨 아래 그래프에만
                if has_t:
                    sl.plot.setLabel("bottom", tr("시간"), units="s")
                else:
                    sl.plot.setLabel("bottom", tr("행 번호"))
            else:
                sl.plot.setLabel("bottom", None)
        self._redraw()

    def _slot_changed(self, sl: _ViewSlot) -> None:
        self._draw(sl)
        sl.cursor_label.setText("")
        self._stats_timer.start()

    def _redraw(self) -> None:
        for sl in self.visible_slots:
            self._draw(sl)
        self._stats_timer.start()

    def _ref(self, name: str) -> np.ndarray | None:
        """그 열에 겹쳐 그릴 목표값 (없거나 '목표값 표시' 가 꺼져 있으면 None)."""
        r = REF_OF.get(name)
        d = self.data
        if r is None or d is None or r[0] not in d.names or not self.show_ref.isChecked():
            return None
        y = d.column(r[0]) * r[1]
        return y if np.isfinite(y).any() else None

    def _draw(self, sl: _ViewSlot) -> None:
        d = self.data
        name = sl.combo.currentData()
        if d is None or name is None:
            return
        sl.name = name
        x, y = self._x, d.column(name)
        sl.curve.setPen(pg.mkPen(COLORS.get(name, OTHER_COLOR), width=1.5))
        if name in REF_COLUMNS:  # 목표값은 빈 칸(다른 모드) 구간을 끊어서 그린다
            sl.curve.setData(x, y, connect="finite")
        else:
            ok = np.isfinite(x) & np.isfinite(y)
            sl.curve.setData(x[ok], y[ok])
        ref = self._ref(name)
        if ref is not None:
            sl.ref_curve.setData(x, ref, connect="finite")
        else:
            sl.ref_curve.setData([], [])
        sl.legend.setVisible(ref is not None)
        label, unit = axis_name(name)
        sl.plot.setLabel("left", label, units=unit or None)
        fin = y[np.isfinite(y)]
        if name in MIN_SPAN:
            span = MIN_SPAN[name]
        elif len(fin):
            span = max(float(np.ptp(fin)) * 0.01, abs(float(np.mean(fin))) * 1e-3, 1e-6)
        else:
            span = 1e-6
        sl.vb.setLimits(minYRange=span)
        sl.plot.enableAutoRange(axis="y")

    def fit(self) -> None:
        """가로축을 파일 전체로."""
        x = self._x[np.isfinite(self._x)]
        if not len(x):
            return
        x0, x1 = float(x.min()), float(x.max())
        if x1 <= x0:
            x0, x1 = x0 - 0.5, x1 + 0.5
        self.slots[0].plot.setXRange(x0, x1, padding=0.01)
        for sl in self.visible_slots:
            sl.plot.enableAutoRange(axis="y")

    # ------------------------------------------------------------ 통계 / 커서
    def _visible(self):
        """지금 보이는 가로축 구간에 해당하는 행 (slice 또는 bool 배열)."""
        x0, x1 = self.slots[0].vb.viewRange()[0]
        x = self._x
        if self._sorted:
            return slice(int(np.searchsorted(x, x0, "left")), int(np.searchsorted(x, x1, "right")))
        return (x >= x0) & (x <= x1)

    def _update_stats(self) -> None:
        if self.data is None:
            return
        sel = self._visible()
        for sl in self.visible_slots:
            if sl.name is None:
                continue
            y = self.data.column(sl.name)[sel]
            y = y[np.isfinite(y)]
            unit = axis_name(sl.name)[1]
            if len(y):
                sl.stats.setText(
                    tr(
                        "보이는 구간: 최소 {lo} · 최대 {hi} · 평균 {mean} {unit}",
                        lo=_fmt(float(y.min())),
                        hi=_fmt(float(y.max())),
                        mean=_fmt(float(y.mean())),
                        unit=unit,
                    ).rstrip()
                )
            else:
                sl.stats.setText(tr("보이는 구간: 값 없음"))

    def stats_text(self, index: int) -> str:
        return self.slots[index].stats.text()

    def _nearest(self, xv: float) -> int | None:
        x = self._x
        if not len(x):
            return None
        if self._sorted:
            i = int(np.searchsorted(x, xv))
            if i <= 0:
                return 0
            if i >= len(x):
                return len(x) - 1
            return i if abs(x[i] - xv) < abs(xv - x[i - 1]) else i - 1
        return int(np.nanargmin(np.abs(x - xv)))

    def show_cursor(self, xv: float) -> None:
        """가로축 xv 에 가장 가까운 행의 값을 그래프마다 보여 준다."""
        i = self._nearest(xv)
        if i is None or self.data is None:
            return
        xi = float(self._x[i])
        where = f"{xi:.3f} s" if self.data.has_time else tr("{n}행", n=i + 1)
        for sl in self.visible_slots:
            if sl.name is None:
                continue
            sl.cursor.setPos(xi)
            sl.cursor.setVisible(True)
            v = self.data.column(sl.name)[i]
            unit = axis_name(sl.name)[1]
            txt = f"{_fmt(float(v))} {unit}".strip() if np.isfinite(v) else "-"
            ref = self._ref(sl.name)
            if ref is not None and np.isfinite(ref[i]):
                txt += tr(" (목표 {v})", v=_fmt(float(ref[i])))
            sl.cursor_label.setText(f"{where}: {txt}")

    def _mouse_moved(self, sl: _ViewSlot, pos) -> None:
        if self.data is None or not sl.isVisible() or not sl.vb.sceneBoundingRect().contains(pos):
            return
        self.show_cursor(sl.vb.mapSceneToView(pos).x())
