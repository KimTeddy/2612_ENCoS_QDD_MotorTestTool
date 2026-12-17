"""메인 윈도우: 패널 조립, 단축키, 설정 저장/복원."""

from __future__ import annotations

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from encos.motor import ControlMode, MotorNotReady, MotorSnapshot, SafetyLimits

from .controller import MotorController
from .panels.connection import ConnectionBar
from .panels.control import ControlPanel, SafetyPanel
from .panels.diagnostics import DiagnosticsPanel
from .panels.log import LogPanel
from .panels.plot import PlotPanel
from .panels.record import RecordPanel
from .panels.settings import SettingsPanel
from .panels.status import StatusPanel


class MainWindow(QMainWindow):
    def __init__(self, ctl: MotorController):
        super().__init__()
        self.ctl = ctl
        self.settings = QSettings("ENCoS_motor_py", "MotorGUI")
        self.persist_settings = True  # 동작 확인용 실행(--quit-after)에서는 False
        self.setWindowTitle("ENCoS Motor (Python) — EC-A13715-P1-12.67")

        # 상단 연결 바
        self.conn = ConnectionBar()
        tb = QToolBar("연결")
        tb.setObjectName("connToolbar")
        tb.setMovable(False)
        tb.addWidget(self.conn)
        # 비상정지는 화면 어디서든 항상 보이도록 툴바에 고정
        self.btn_estop_top = QPushButton("⛔ 비상정지 (Esc)")
        self.btn_estop_top.setToolTip("서보 속도 0 rpm 유지 (HOLD). 단축키 Esc / Space")
        self.btn_estop_top.setStyleSheet(
            "QPushButton{background:#c62828;color:white;font-weight:bold;font-size:12pt;padding:6px 14px;border-radius:4px}"
            "QPushButton:pressed{background:#8e0000}"
        )
        tb.addWidget(self.btn_estop_top)
        self.addToolBar(Qt.TopToolBarArea, tb)
        self.toolbar = tb

        # 좌측: 상태 + 제어 + 안전
        left = QWidget()
        ll = QVBoxLayout(left)
        self.status = StatusPanel()
        self.control = ControlPanel(ctl)
        self.safety = SafetyPanel(ctl)
        ll.addWidget(self.status)
        ll.addWidget(self.control)
        ll.addWidget(self.safety)
        ll.addStretch(1)
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setWidget(left)
        left_scroll.setMinimumWidth(480)
        self.left_widget = left
        self.left_scroll = left_scroll

        # 우측: (그래프 / 조회·설정 / 진단) + 아래 이벤트 로그
        #  → 로그를 오른쪽에 두어 왼쪽 칸이 창 높이 전체를 쓰도록 함
        self.tabs = QTabWidget()
        self.plot = PlotPanel(ctl)
        self.record = RecordPanel(ctl)
        self.settings_panel = SettingsPanel(ctl)
        self.diag = DiagnosticsPanel(ctl)
        self.tabs.addTab(self.plot, "실시간 그래프")
        self.tabs.addTab(self.record, "데이터 기록")
        self.tabs.addTab(self.settings_panel, "조회 / 설정")
        self.tabs.addTab(self.diag, "통신 진단")
        self.log = LogPanel()
        right = QSplitter(Qt.Vertical)
        right.addWidget(self.tabs)
        right.addWidget(self.log)
        right.setStretchFactor(0, 1)
        right.setStretchFactor(1, 0)
        right.setChildrenCollapsible(False)
        self.right_splitter = right

        split = QSplitter(Qt.Horizontal)
        split.addWidget(left_scroll)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        self.setCentralWidget(split)
        self.splitter = split

        self.sb = QLabel("")
        self.statusBar().addPermanentWidget(self.sb)

        # 시그널
        self.conn.connectRequested.connect(self._connect)
        self.conn.disconnectRequested.connect(self._disconnect)
        self.conn.queryIdRequested.connect(self._query_id)
        self.conn.motorIdEdited.connect(self._motor_id_edited)
        ctl.connectedChanged.connect(self.conn.set_connected)
        ctl.snapshot.connect(self._on_snapshot)
        ctl.eventsArrived.connect(self.log.add_events)
        ctl.jobDone.connect(self._job_done)
        self.safety.safetyApplied.connect(lambda s: self.control.apply_limits(s, None))
        self.btn_estop_top.clicked.connect(self.control.estop)
        self.plot.recordToggleRequested.connect(self.record.toggle)
        ctl.recordingChanged.connect(self.plot.update_record_button)
        ctl.connectedChanged.connect(lambda _c: self.plot.update_record_button())

        # 단축키: 비상정지는 어디서든
        for key in (Qt.Key_Escape, Qt.Key_Space):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ApplicationShortcut)
            sc.activated.connect(self.control.estop)
        for key in ("Ctrl+Return", "Ctrl+Enter"):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ApplicationShortcut)
            sc.activated.connect(self.control.start)

        # 그래프 갱신 타이머 (GUI 전용, 통신과 무관)
        self._plot_timer = QTimer(self)
        self._plot_timer.setInterval(40)
        self._plot_timer.timeout.connect(self.plot.refresh)
        self._plot_timer.start()

        self._restore()
        ctl.events.info("프로그램 시작. 포트를 선택하고 [연결] 하세요. 하드웨어 없이 연습하려면 SIM 을 선택.")

    # ------------------------------------------------------------ 연결
    def _connect(self, port: str, baud: int, motor_id: int, model: str) -> None:
        self.ctl.apply_safety(self.safety.current())
        if self.ctl.connect_motor(port, baud, motor_id, model):
            self.control.apply_limits(self.ctl.safety, None)
            self.safety.load(self.ctl.safety)
            self.statusBar().showMessage(f"{port} 연결됨", 3000)
        else:
            QMessageBox.warning(self, "연결 실패", f"{port} 를 열 수 없습니다. 이벤트 로그를 확인하세요.")

    def _disconnect(self) -> None:
        m = self.ctl.motor
        if m is not None and m.mode != ControlMode.IDLE:
            r = QMessageBox.question(self, "연결 해제", "모터가 제어 중입니다. 정지(0 A) 후 연결을 해제할까요?")
            if r != QMessageBox.Yes:
                return
        self.ctl.disconnect_motor()

    def _query_id(self) -> None:
        m = self.ctl.motor
        if m is not None:
            self.ctl.run_async("query_id", m.query_id)

    def _motor_id_edited(self, v: int) -> None:
        m = self.ctl.motor
        if m is None:
            return
        try:
            m.motor_id = v
        except MotorNotReady as e:
            QMessageBox.warning(self, "ID 변경 불가", str(e))
            self.conn.set_motor_id(m.motor_id)

    def _job_done(self, tag: str, res, err) -> None:
        if tag == "sync" and not err and res is not None:
            self.control.apply_limits(self.ctl.safety, res.limits)
        if tag == "query_id" and not err:
            if res is None:
                self.statusBar().showMessage("ID 조회: 응답 없음", 5000)
            else:
                self.statusBar().showMessage(f"ID 조회: 모터 ID = {res}", 5000)
                m = self.ctl.motor
                if m is not None and res != m.motor_id:
                    r = QMessageBox.question(self, "모터 ID", f"버스의 모터 ID 는 {res} 입니다. 대상 ID 를 {res} 로 바꿀까요?")
                    if r == QMessageBox.Yes:
                        self.conn.set_motor_id(res)
                        self._motor_id_edited(res)

    # ------------------------------------------------------------ 갱신
    def _on_snapshot(self, s: MotorSnapshot) -> None:
        self.conn.update_snapshot(s)
        self.status.update_snapshot(s)
        self.control.update_snapshot(s)
        self.diag.update_snapshot(s)
        c = s.comm
        self.sb.setText(
            f"송신 {c.send_rate_hz:4.0f} Hz | RTT {c.rtt_avg_ms:4.2f} ms | 응답 {c.response_rate_recent * 100:5.1f}% | "
            f"최대간격 {c.max_gap_ms:5.1f} ms | LOST {c.lost_count}"
        )

    # ------------------------------------------------------------ 창 크기
    # 레이아웃이 바뀌면 올려서, 이전 버전에서 저장된 창 크기/분할 비율을 무시하게 함
    LAYOUT_VERSION = 2
    LOG_HEIGHT = 170  # 오른쪽 아래 이벤트 로그 기본 높이
    TITLE_BAR = 40  # 창 제목줄 여유 (resize() 는 제목줄 제외 크기)

    def _apply_default_geometry(self) -> None:
        """왼쪽 칸(상태·제어·안전)이 스크롤 없이 다 보이는 크기로 창을 연다 (모니터 크기 이내)."""
        scr = QGuiApplication.primaryScreen().availableGeometry()
        left_hint = self.left_widget.sizeHint()
        left_w = left_hint.width() + self.left_scroll.verticalScrollBar().sizeHint().width() + 6
        need_h = (
            left_hint.height()
            + self.toolbar.sizeHint().height()
            + self.statusBar().sizeHint().height()
            + 20  # 중앙 위젯/스크롤 영역 테두리 여백
        )
        w = min(max(1400, left_w + 920), scr.width() - 20)
        h = min(need_h, scr.height() - self.TITLE_BAR)
        self.resize(w, h)
        x = scr.left() + (scr.width() - w) // 2
        y = scr.top() + max(0, (scr.height() - h - self.TITLE_BAR) // 2)
        self.move(x, y)
        self.splitter.setSizes([left_w, max(400, w - left_w)])
        self.right_splitter.setSizes([max(300, h - self.LOG_HEIGHT), self.LOG_HEIGHT])

    # ------------------------------------------------------------ 설정 저장
    def _restore(self) -> None:
        st = self.settings
        same_layout = str(st.value("layout_version", "")) == str(self.LAYOUT_VERSION)
        g = st.value("geometry") if same_layout else None
        if g is not None and self.restoreGeometry(g):
            ws = st.value("windowState")
            if ws is not None:
                self.restoreState(ws)
            for key, sp in (("splitter", self.splitter), ("rightSplitter", self.right_splitter)):
                v = st.value(key)
                if v is not None:
                    sp.restoreState(v)
        else:
            self._apply_default_geometry()
        port = st.value("port")
        if port:
            self.conn.select_port(str(port))
        baud = st.value("baud")
        if baud:
            i = self.conn.baud.findData(int(baud))
            if i >= 0:
                self.conn.baud.setCurrentIndex(i)
        model = st.value("model")
        if model:
            self.conn.model.setCurrentText(str(model))
        mid = st.value("motor_id")
        if mid:
            self.conn.set_motor_id(int(mid))
        try:
            types = st.value("plot/types")
            if types:
                self.plot.set_plot_types(str(types).split(","))
            n = st.value("plot/count")
            if n:
                self.plot.set_plot_count(int(n))
        except (TypeError, ValueError):
            pass
        try:
            rate = st.value("record/rate")
            if rate:
                self.record.rate.setValue(int(float(rate)))
            fields = st.value("record/fields")
            if fields is not None:
                self.record.set_fields([f for f in str(fields).split(",") if f])
            d = st.value("record/dir")
            if d:
                self.record.set_dir(str(d))
        except (TypeError, ValueError):
            pass
        try:
            s = SafetyLimits(
                max_current_a=float(st.value("safety/max_current", 10.0)),
                max_torque_nm=float(st.value("safety/max_torque", 20.0)),
                max_speed_rpm=float(st.value("safety/max_speed", 30.0)),
                hold_current_a=float(st.value("safety/hold_current", 20.0)),
            )
            self.safety.load(s)
            self.ctl.apply_safety(s)
            self.control.apply_limits(self.ctl.safety, None)
        except (TypeError, ValueError):
            pass

    def _save(self) -> None:
        st = self.settings
        st.setValue("layout_version", self.LAYOUT_VERSION)
        st.setValue("geometry", self.saveGeometry())
        st.setValue("windowState", self.saveState())
        st.setValue("splitter", self.splitter.saveState())
        st.setValue("rightSplitter", self.right_splitter.saveState())
        st.setValue("port", self.conn.port.currentData())
        st.setValue("baud", self.conn.baud.currentData())
        st.setValue("model", self.conn.model.currentText())
        st.setValue("motor_id", self.conn.motor_id.value())
        st.setValue("plot/types", ",".join(self.plot.plot_types()))
        st.setValue("plot/count", self.plot.plot_count())
        st.setValue("record/rate", self.record.rate.value())
        st.setValue("record/fields", ",".join(self.record.fields()))
        # 기본 폴더는 실행 폴더 기준 상대경로 그대로 저장 (프로그램 폴더를 옮겨도 따라감)
        st.setValue("record/dir", self.ctl.record_dir)
        s = self.safety.current()
        st.setValue("safety/max_current", s.max_current_a)
        st.setValue("safety/max_torque", s.max_torque_nm)
        st.setValue("safety/max_speed", s.max_speed_rpm)
        st.setValue("safety/hold_current", s.hold_current_a)

    def closeEvent(self, ev) -> None:
        m = self.ctl.motor
        if m is not None and m.mode != ControlMode.IDLE:
            r = QMessageBox.question(self, "종료", "모터가 제어 중입니다. 정지(0 A) 후 종료할까요?")
            if r != QMessageBox.Yes:
                ev.ignore()
                return
        if self.persist_settings:
            try:
                self._save()
            except Exception:
                pass
        self._plot_timer.stop()
        self.ctl.shutdown()
        ev.accept()
