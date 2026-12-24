"""CSV 데이터 기록 탭: 저장할 데이터와 순서, 샘플링 주파수, 저장 폴더를 고르고 기록한다.

파일명: YYMMDD_HHMM_<샘플링주파수>Hz_<이름1>+<이름2>+....csv
"""

from __future__ import annotations

import os

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from encos.i18n import tr
from encos.recorder import (
    DEFAULT_RECORD_FIELDS,
    MAX_RECORD_RATE_HZ,
    RECORD_FIELD_BY_NAME,
    RECORD_FIELDS,
    normalize_field_names,
    record_filename,
)

from ..controller import DEFAULT_RECORD_DIR, MotorController
from ..widgets import MONO, MUTED, ispin

NAME_ROLE = Qt.UserRole


def rec_button_style(recording: bool) -> str:
    if recording:
        return "QPushButton{background:#c62828;color:white;font-weight:bold;padding:5px 12px;border-radius:4px}"
    return "QPushButton{font-weight:bold;padding:5px 12px}"


def fmt_elapsed(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class RecordPanel(QScrollArea):
    viewRequested = Signal(str)  # [뷰어로 열기]: 마지막으로 기록한 CSV 경로

    def __init__(self, ctl: MotorController, parent=None):
        super().__init__(parent)
        self.ctl = ctl
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)

        # ---- 기록할 데이터와 순서
        g1 = QGroupBox(tr("저장할 데이터와 순서"))
        h = QHBoxLayout(g1)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setAlternatingRowColors(True)
        for f in RECORD_FIELDS:
            it = QListWidgetItem()
            it.setData(NAME_ROLE, f.name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
            it.setFlags(it.flags() & ~Qt.ItemIsDropEnabled)  # 항목 위에 떨어뜨려 덮어쓰지 않게
            it.setCheckState(Qt.Unchecked)
            it.setToolTip(f"{f.name}: {f.title}" + (f"\n{tr(f.help)}" if f.help else ""))
            self.list.addItem(it)
        # 항목 전체가 스크롤 없이 보이도록
        self.list.setMinimumHeight(self.list.sizeHintForRow(0) * self.list.count() + 2 * self.list.frameWidth() + 4)
        h.addWidget(self.list, 1)

        btns = QVBoxLayout()
        self.btn_up = QPushButton(tr("▲ 위로"))
        self.btn_down = QPushButton(tr("▼ 아래로"))
        self.btn_all = QPushButton(tr("전체 선택"))
        self.btn_none = QPushButton(tr("전체 해제"))
        self.btn_default = QPushButton(tr("기본값"))
        self.btn_up.clicked.connect(lambda: self._move(-1))
        self.btn_down.clicked.connect(lambda: self._move(+1))
        self.btn_all.clicked.connect(lambda: self._check_all(True))
        self.btn_none.clicked.connect(lambda: self._check_all(False))
        self.btn_default.clicked.connect(lambda: self.set_fields(DEFAULT_RECORD_FIELDS))
        for b in (self.btn_up, self.btn_down):
            btns.addWidget(b)
        btns.addSpacing(10)
        for b in (self.btn_all, self.btn_none, self.btn_default):
            btns.addWidget(b)
        btns.addStretch(1)
        h.addLayout(btns)
        lay.addWidget(g1)
        note = QLabel(
            tr(
                "체크한 항목이 위에서부터 번호 순서대로 CSV 의 열이 됩니다. "
                "항목을 끌어서 놓거나 ▲▼ 로 순서를 바꾸세요. 괄호 안 이름이 CSV 머리글과 파일명에 쓰입니다."
            )
        )
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{MUTED}")
        lay.addWidget(note)

        # ---- 샘플링 / 저장 위치
        g2 = QGroupBox(tr("샘플링 / 저장 위치"))
        fl = QFormLayout(g2)
        self.rate = ispin(1, int(MAX_RECORD_RATE_HZ), int(ctl.record_rate_hz), "Hz")
        self.rate.setToolTip(tr("이 주기마다 그 순간의 최신값을 한 행으로 저장합니다."))
        rrow = QHBoxLayout()
        rrow.addWidget(self.rate)
        rate_range = QLabel(
            tr("최대 {hi} Hz  (설정 범위 {lo} ~ {hi} Hz)", lo=self.rate.minimum(), hi=self.rate.maximum())
        )
        rate_range.setStyleSheet(f"color:{MUTED}")
        rrow.addWidget(rate_range)
        rrow.addStretch(1)
        fl.addRow(tr("샘플링 주파수"), rrow)
        self.rate_note = QLabel("")
        self.rate_note.setWordWrap(True)
        self.rate_note.setStyleSheet(f"color:{MUTED}")
        fl.addRow(self.rate_note)
        drow = QHBoxLayout()
        self.dir_edit = QLineEdit()
        self.dir_edit.setReadOnly(True)
        self.btn_dir = QPushButton(tr("변경…"))
        self.btn_dir.clicked.connect(self._choose_dir)
        self.btn_dir_default = QPushButton(tr("기본 폴더"))
        self.btn_dir_default.setToolTip(tr("실행 폴더 안의 {name}\\ 폴더", name=DEFAULT_RECORD_DIR))
        self.btn_dir_default.clicked.connect(lambda: self.set_dir(DEFAULT_RECORD_DIR))
        self.btn_open = QPushButton(tr("열기"))
        self.btn_open.clicked.connect(self._open_dir)
        drow.addWidget(self.dir_edit, 1)
        drow.addWidget(self.btn_dir)
        drow.addWidget(self.btn_dir_default)
        drow.addWidget(self.btn_open)
        fl.addRow(tr("저장 폴더"), drow)
        lay.addWidget(g2)

        # ---- 미리보기 + 기록
        g3 = QGroupBox(tr("기록"))
        gl = QGridLayout(g3)
        gl.addWidget(QLabel(tr("파일명")), 0, 0, Qt.AlignTop)
        self.preview = QLabel("")
        self.preview.setFont(MONO)
        self.preview.setWordWrap(True)
        self.preview.setTextInteractionFlags(Qt.TextSelectableByMouse)
        gl.addWidget(self.preview, 0, 1)
        gl.addWidget(QLabel(tr("열 순서")), 1, 0, Qt.AlignTop)
        self.cols = QLabel("")
        self.cols.setFont(MONO)
        self.cols.setWordWrap(True)
        self.cols.setTextInteractionFlags(Qt.TextSelectableByMouse)
        gl.addWidget(self.cols, 1, 1)
        row = QHBoxLayout()
        self.btn_rec = QPushButton(tr("● 기록 시작"))
        self.btn_rec.clicked.connect(self.toggle)
        row.addWidget(self.btn_rec)
        self.btn_view = QPushButton(tr("뷰어로 열기"))
        self.btn_view.clicked.connect(lambda: self.viewRequested.emit(self.ctl.last_csv_path or ""))
        row.addWidget(self.btn_view)
        self.status = QLabel("")
        row.addWidget(self.status, 1)
        gl.addLayout(row, 2, 0, 1, 2)
        gl.setColumnStretch(1, 1)
        lay.addWidget(g3)
        lay.addStretch(1)

        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._tick)

        self.list.itemChanged.connect(self._item_changed)
        self.list.model().rowsMoved.connect(lambda *_: self._changed())
        self.list.currentRowChanged.connect(lambda _r: self._update_buttons())
        self.rate.valueChanged.connect(lambda _v: self._changed())
        ctl.recordingChanged.connect(self._rec_changed)
        ctl.connectedChanged.connect(self._on_connected_changed)

        self.set_dir(ctl.record_dir)
        self.set_fields(ctl.record_fields)
        self._rec_changed()

    # ------------------------------------------------------------ 항목
    def _items(self) -> list[QListWidgetItem]:
        return [self.list.item(i) for i in range(self.list.count())]

    def fields(self) -> list[str]:
        """체크된 항목 이름 (위에서부터 = 저장 순서)."""
        return [it.data(NAME_ROLE) for it in self._items() if it.checkState() == Qt.Checked]

    def set_fields(self, names) -> None:
        """names 를 이 순서대로 체크해 맨 위에 놓고, 나머지는 기본 순서로 아래에 둔다."""
        names = [n for n in normalize_field_names(names) if n in RECORD_FIELD_BY_NAME]
        order = names + [f.name for f in RECORD_FIELDS if f.name not in names]
        with QSignalBlocker(self.list):
            taken = {}
            while self.list.count():
                it = self.list.takeItem(0)
                taken[it.data(NAME_ROLE)] = it
            for n in order:
                it = taken[n]
                it.setCheckState(Qt.Checked if n in names else Qt.Unchecked)
                self.list.addItem(it)
        self._changed()

    def _check_all(self, on: bool) -> None:
        if on:
            self.set_fields(self.fields() + [n for n in (f.name for f in RECORD_FIELDS) if n not in self.fields()])
        else:
            self.set_fields([])

    def _item_changed(self, it: QListWidgetItem) -> None:
        """체크하면 체크된 묶음의 맨 끝(=마지막 열)으로, 해제하면 체크 안 된 묶음의 맨 앞으로 옮긴다."""
        name = it.data(NAME_ROLE)
        names = [n for n in self.fields() if n != name]
        if it.checkState() == Qt.Checked:
            names.append(name)
            self.set_fields(names)
        else:
            self._reorder_unchecked_first(name, names)
        self.list.setCurrentRow(self._row_of(name))

    def _reorder_unchecked_first(self, name: str, checked: list[str]) -> None:
        rest = [n for n in (it.data(NAME_ROLE) for it in self._items()) if n not in checked and n != name]
        order = checked + [name] + rest
        with QSignalBlocker(self.list):
            taken = {}
            while self.list.count():
                it = self.list.takeItem(0)
                taken[it.data(NAME_ROLE)] = it
            for n in order:
                taken[n].setCheckState(Qt.Checked if n in checked else Qt.Unchecked)
                self.list.addItem(taken[n])
        self._changed()

    def _row_of(self, name: str) -> int:
        for i, it in enumerate(self._items()):
            if it.data(NAME_ROLE) == name:
                return i
        return -1

    def _move(self, d: int) -> None:
        r = self.list.currentRow()
        if r < 0:
            return
        r2 = r + d
        if not (0 <= r2 < self.list.count()):
            return
        with QSignalBlocker(self.list):
            it = self.list.takeItem(r)
            self.list.insertItem(r2, it)
            self.list.setCurrentRow(r2)
        self._changed()

    def _changed(self) -> None:
        """목록/주파수가 바뀌면 번호, 미리보기, 컨트롤러 설정을 갱신."""
        n = 0
        with QSignalBlocker(self.list):
            for it in self._items():
                f = RECORD_FIELD_BY_NAME[it.data(NAME_ROLE)]
                if it.checkState() == Qt.Checked:
                    n += 1
                    it.setText(f"{n:2d}.  {f.title}   ({f.name})")
                else:
                    it.setText(f"      {f.title}   ({f.name})")
        if self.ctl.csv is None:
            self.ctl.record_fields = self.fields()
            self.ctl.record_rate_hz = float(self.rate.value())
        self._update_preview()
        self._update_buttons()

    def _update_buttons(self) -> None:
        rec = self.ctl.csv is not None
        r = self.list.currentRow()
        self.btn_up.setEnabled(not rec and r > 0)
        self.btn_down.setEnabled(not rec and 0 <= r < self.list.count() - 1)
        self.btn_rec.setEnabled(rec or (self.ctl.connected and bool(self.fields())))
        last = self.ctl.last_csv_path
        can_view = not rec and bool(last) and os.path.exists(last)
        self.btn_view.setEnabled(can_view)
        self.btn_view.setToolTip(
            tr("마지막으로 기록한 파일을 뷰어로 엽니다: {name}", name=os.path.basename(last))
            if can_view
            else tr("기록을 마치면 그 파일을 뷰어로 열 수 있습니다.")
        )

    def _update_preview(self) -> None:
        c = self.ctl.csv
        if c is not None:
            self.preview.setText(os.path.basename(c.path))
            self.cols.setText(", ".join(c.header))
            return
        names = self.fields()
        if not names:
            self.preview.setText(tr("(저장할 데이터를 하나 이상 체크하세요)"))
            self.cols.setText("-")
        else:
            self.preview.setText(record_filename(self.rate.value(), names))
            self.cols.setText(", ".join(names))
        self._update_rate_note()

    def _update_rate_note(self) -> None:
        hz = self.ctl.rate_hz
        self.rate_note.setText(
            tr(
                "각 행은 그 순간의 최신값입니다. 피드백 갱신 속도 (제어 주기 {hz:.0f} Hz 기준): "
                "힘-위치 모드 약 {hz:.0f} Hz, 서보/전류/토크 모드 위치·속도 각각 약 {hz_servo:.0f} Hz, "
                "비활성(정지) 상태 약 10 Hz. 샘플링 주파수가 이보다 높으면 같은 값이 반복됩니다 "
                "(fb_age_ms 열로 값이 몇 ms 전 피드백인지 확인 가능).",
                hz=hz,
                hz_servo=hz * 0.4,
            )
        )

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self._update_preview()  # 파일명의 시각, 제어 주기 안내 갱신

    # ------------------------------------------------------------ 폴더
    def set_dir(self, d: str) -> None:
        d = d or DEFAULT_RECORD_DIR
        self.ctl.record_dir = d
        self.dir_edit.setText(os.path.abspath(d))
        self.dir_edit.setToolTip(os.path.abspath(d))

    def _choose_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("CSV 저장 폴더"), os.path.abspath(self.ctl.record_dir))
        if d:
            self.set_dir(d)

    def _open_dir(self) -> None:
        d = os.path.abspath(self.ctl.record_dir)
        try:
            os.makedirs(d, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, tr("폴더 열기"), tr("폴더를 만들 수 없습니다:\n{d}\n{e}", d=d, e=e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    # ------------------------------------------------------------ 기록
    def toggle(self) -> None:
        if self.ctl.csv is not None:
            self.ctl.stop_csv()
            return
        if not self.ctl.connected:
            QMessageBox.information(self, tr("CSV 기록"), tr("모터에 연결한 뒤 기록할 수 있습니다."))
            return
        self._changed()
        if not self.ctl.record_fields:
            QMessageBox.information(
                self, tr("CSV 기록"), tr("데이터 기록 탭에서 저장할 데이터를 하나 이상 체크하세요.")
            )
            return
        try:
            self.ctl.start_csv()
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, tr("CSV 기록 시작 실패"), str(e))

    def _on_connected_changed(self, _on: bool) -> None:
        self._rec_changed()

    def _rec_changed(self) -> None:
        rec = self.ctl.csv is not None
        for w in (self.list, self.btn_all, self.btn_none, self.btn_default, self.rate, self.btn_dir, self.btn_dir_default):
            w.setEnabled(not rec)
        self.btn_rec.setText(tr("■ 기록 정지") if rec else tr("● 기록 시작"))
        self.btn_rec.setStyleSheet(rec_button_style(rec))
        if rec:
            self._timer.start()
        else:
            self._timer.stop()
        self._update_preview()
        self._update_buttons()
        self._tick()

    def _tick(self) -> None:
        c = self.ctl.csv
        if c is None:
            self.status.setText("" if self.ctl.connected else tr("모터에 연결하면 기록할 수 있습니다."))
            self.status.setStyleSheet(f"color:{MUTED}")
            return
        if c.skipped:
            txt = tr(
                "기록 중  {t}  ·  {n:,} 행  ·  지연으로 건너뜀 {skipped:,}",
                t=fmt_elapsed(c.elapsed_s),
                n=c.samples,
                skipped=c.skipped,
            )
        else:
            txt = tr("기록 중  {t}  ·  {n:,} 행", t=fmt_elapsed(c.elapsed_s), n=c.samples)
        self.status.setText(txt)
        self.status.setStyleSheet("color:#c62828;font-weight:bold")
