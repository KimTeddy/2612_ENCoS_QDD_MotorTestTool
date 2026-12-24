"""메인 윈도우: 패널 조립, 단축키, 설정 저장/복원."""

from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QEvent, QObject, QSettings, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from encos.i18n import LANGUAGES, get_language, set_language, tr
from encos.motor import ACTIVE_MODES, ControlMode, MotorNotReady, MotorSnapshot, SafetyLimits

from . import i18n_en  # noqa: F401  (GUI 영어 사전 등록)
from .controller import MotorController
from .panels.connection import ConnectionBar
from .panels.control import ControlPanel, SafetyPanel
from .panels.diagnostics import DiagnosticsPanel
from .panels.log import LogPanel
from .panels.plot import PlotPanel
from .panels.record import RecordPanel
from .panels.settings import SettingsPanel
from .panels.status import StatusPanel
from .widgets import copy_widget_state


def _is_text_input(w) -> bool:
    """공백(Space)이 글자로 쓰이는 입력칸인지. 숫자 입력칸(스핀박스)은 아니다."""
    if isinstance(w, (QTextEdit, QPlainTextEdit)):
        return not w.isReadOnly()
    if isinstance(w, QLineEdit):
        return not w.isReadOnly() and not isinstance(w.parentWidget(), QAbstractSpinBox)
    return False


class EstopKeyFilter(QObject):
    """Esc / Space 비상정지를 앱 전체 키 이벤트에서 직접 받는다.

    QShortcut 으로 두면 (1) 숫자 입력칸에 커서가 있을 때 입력칸이 Space 를 가져가고,
    (2) 확인 창(모달)이 떠 있으면 단축키가 아예 동작하지 않는다. 둘 다 비상정지가 가장 필요한 순간이다.
    """

    def __init__(self, win: MainWindow):
        super().__init__(win)
        self.win = win
        # 같은 키 이벤트가 부모 위젯으로 전달될 때마다 필터가 다시 불린다 → 한 번만 처리.
        # 이벤트 처리가 끝나면(이벤트 루프로 돌아가면) 표시를 지운다.
        self._handling = False

    def _done(self) -> None:
        self._handling = False

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() != QEvent.KeyPress:
            return False
        key = ev.key()
        if key not in (Qt.Key_Escape, Qt.Key_Space) or ev.modifiers() & ~Qt.KeypadModifier:
            return False
        if MainWindow.current is not self.win:
            return False
        app = QApplication.instance()
        if key == Qt.Key_Space and _is_text_input(app.focusWidget()):
            return False  # 경로 입력칸 등에서는 공백 입력
        modal = app.activeModalWidget()
        m = self.win.ctl.motor
        moving = m is not None and m.mode in ACTIVE_MODES
        if modal is not None and not moving:
            return False  # 정지 상태에서 확인 창을 Esc 로 닫는 것까지 HOLD(모터 잡기)로 만들지 않는다
        if not self._handling and not ev.isAutoRepeat():
            self._handling = True
            QTimer.singleShot(0, self._done)
            self.win.control.estop()
        if modal is not None or app.activePopupWidget() is not None:
            # Esc 는 확인 창/목록도 닫히게 넘기고, Space 는 확인 창의 버튼('예')이 눌리지 않게 막는다
            return key == Qt.Key_Space
        return True


class MainWindow(QMainWindow):
    # 지금 살아 있는 메인 창. 언어를 바꾸면 창을 새로 만들어 바꿔 끼우므로 app.py 는 이것을 참조한다.
    current: MainWindow | None = None

    def __init__(self, ctl: MotorController, restore: bool = True, viewer: str = "tab"):
        """restore=False: 설정을 읽지 않음 (언어 변경 시 이전 창에서 상태를 넘겨받음).

        viewer: 'tab' = CSV 뷰어를 탭으로 넣음 (통합판), 'external' = 따로 실행하는 ENCoSViewer 를 씀 (분리판).
        """
        super().__init__()
        self.ctl = ctl
        self.viewer_mode = viewer
        # 설정 저장 위치(레지스트리 HKCU\Software\ENCoS_motor_py). 폴더 이름이 바뀌어도 기존 설정을 쓰도록 그대로 둔다.
        self.settings = QSettings("ENCoS_motor_py", "MotorGUI")
        self.persist_settings = True  # 동작 확인용 실행(--quit-after)에서는 False
        self._replaced = False  # 언어 변경으로 새 창에 자리를 넘겼음
        self.setWindowTitle("ENCoS QDD Motor Test Tool — EC-A13715-P1-12.67")

        # 상단 바: 연결 | (빈칸) | 언어 | 비상정지
        # QToolBar 는 폭이 모자라면 뒤쪽 항목을 » 메뉴로 숨기므로 쓰지 않는다 (비상정지는 항상 보여야 함)
        self.conn = ConnectionBar()
        # 언어 선택 (언어 이름은 각 언어로 표시)
        self.lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(get_language())))
        self.lang.setToolTip(tr("화면 언어"))
        self.lang.currentIndexChanged.connect(self._language_selected)
        lang_icon = QLabel("🌐")
        lang_icon.setToolTip(self.lang.toolTip())
        self._lang_icon = lang_icon
        self._lang_locked = False  # 모터 제어 중에는 언어 선택 칸을 비활성화
        self.btn_estop_top = QPushButton(tr("⛔ 비상정지 (Esc)"))
        self.btn_estop_top.setToolTip(tr("서보 속도 0 rpm 유지 (HOLD). 단축키 Esc / Space"))
        self.btn_estop_top.setStyleSheet(
            "QPushButton{background:#c62828;color:white;font-weight:bold;font-size:12pt;padding:6px 14px;border-radius:4px}"
            "QPushButton:pressed{background:#8e0000}"
        )
        top = QWidget()
        top.setObjectName("topBar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(4, 3, 6, 3)
        tl.addWidget(self.conn, 1)
        tl.addSpacing(8)
        tl.addWidget(self.btn_estop_top)
        # 언어 선택은 오른쪽 탭 줄의 빈 오른쪽 끝에 둔다 (상단 바 폭을 늘리지 않도록)
        lang_box = QWidget()
        lb = QHBoxLayout(lang_box)
        lb.setContentsMargins(0, 0, 4, 2)
        lb.setSpacing(3)
        lb.addWidget(lang_icon)
        lb.addWidget(self.lang)
        self._lang_box = lang_box
        self.setMenuWidget(top)
        self.toolbar = top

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
        self.tabs.addTab(self.plot, tr("실시간 그래프"))
        self.tabs.addTab(self.record, tr("데이터 기록"))
        self.tabs.addTab(self.settings_panel, tr("조회 / 설정"))
        self.tabs.addTab(self.diag, tr("통신 진단"))
        self.viewer = None
        if viewer == "tab":
            from .panels.viewer import ViewerPanel

            self.viewer = ViewerPanel(start_dir=lambda: ctl.record_dir)
            self.tabs.addTab(self.viewer, tr("데이터 보기"))
        self.tabs.setCornerWidget(self._lang_box, Qt.TopRightCorner)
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
        ctl.connectedChanged.connect(self._on_connected_changed)
        ctl.snapshot.connect(self._on_snapshot)
        ctl.eventsArrived.connect(self.log.add_events)
        ctl.jobDone.connect(self._job_done)
        self.safety.safetyApplied.connect(lambda s: self.control.apply_limits(s, None))
        self.btn_estop_top.clicked.connect(self.control.estop)
        self.plot.recordToggleRequested.connect(self.record.toggle)
        self.record.viewRequested.connect(self.open_in_viewer)
        ctl.recordingChanged.connect(self.plot.update_record_button)
        ctl.connectedChanged.connect(self.plot.on_connected_changed)

        # 단축키: 비상정지(Esc/Space)는 어디서든 → 앱 전체 키 필터 (입력칸·확인 창 포함)
        self._key_filter = EstopKeyFilter(self)
        QApplication.instance().installEventFilter(self._key_filter)
        for key in ("Ctrl+Return", "Ctrl+Enter"):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ApplicationShortcut)
            sc.activated.connect(self.control.start)

        # 그래프 갱신 타이머 (GUI 전용, 통신과 무관)
        self._plot_timer = QTimer(self)
        self._plot_timer.setInterval(40)
        self._plot_timer.timeout.connect(self.plot.refresh)
        self._plot_timer.start()

        MainWindow.current = self
        if restore:
            self._restore()
            ctl.events.info(tr("프로그램 시작. 포트를 선택하고 [연결] 하세요. 하드웨어 없이 연습하려면 SIM 을 선택."))

    # ------------------------------------------------------------ 언어
    def _language_selected(self, _i: int) -> None:
        lang = self.lang.currentData()
        if lang == get_language():
            return
        m = self.ctl.motor
        if m is not None and m.mode != ControlMode.IDLE:
            # 제어 중에는 선택 칸이 비활성화되지만, 목록을 연 채로 제어가 시작된 경우를 위한 마지막 방어.
            # (창을 다시 만들며 입력값을 옮길 때 '값 변경 즉시 적용' 으로 중간 값이 모터에 나갈 수 있음)
            QMessageBox.information(
                self,
                tr("언어 변경"),
                tr("모터를 제어하는 중에는 언어를 바꿀 수 없습니다. 정지(0 A) 후 다시 선택하세요."),
            )
            self.lang.blockSignals(True)
            self.lang.setCurrentIndex(max(0, self.lang.findData(get_language())))
            self.lang.blockSignals(False)
            return
        set_language(lang)
        if self.persist_settings:
            self.settings.setValue("language", lang)
        # 콤보박스 시그널 처리가 끝난 뒤에 창을 바꿔 끼운다
        QTimer.singleShot(0, self._rebuild)

    def _set_lang_locked(self, locked: bool) -> None:
        """모터 제어 중(비상정지 HOLD 포함)에는 언어 선택 칸을 비활성화해 클릭할 수 없게 한다."""
        if locked == self._lang_locked:
            return
        self._lang_locked = locked
        tip = tr("모터 제어 중에는 언어를 바꿀 수 없습니다. 정지 후 바꾸세요.") if locked else tr("화면 언어")
        for w in (self.lang, self._lang_icon):
            w.setEnabled(not locked)
            w.setToolTip(tip)

    def _on_connected_changed(self, on: bool) -> None:
        if not on:  # 연결을 끊으면 스냅샷이 더 오지 않으므로 여기서 풀어 준다
            self._set_lang_locked(False)

    def _rebuild(self) -> None:
        """현재 언어로 창을 새로 만들고 상태(연결, 창 크기, 입력값, 그래프 보기, 로그)를 넘긴다.

        모터 연결과 제어 루프는 MotorController 에 있으므로 끊기지 않는다.
        """
        new = MainWindow(self.ctl, restore=False, viewer=self.viewer_mode)
        new.persist_settings = self.persist_settings
        new._take_state_from(self)
        new.show()
        self._replaced = True
        self.close()
        self.deleteLater()
        self.ctl.events.info(tr("화면 언어: {name}", name=LANGUAGES[get_language()]))

    def _take_state_from(self, old: MainWindow) -> None:
        # restoreGeometry 는 화면에 맞춰 위치/크기를 고칠 수 있으므로 그대로 복사
        if old.isMaximized():
            self.setGeometry(old.normalGeometry())
            self.setWindowState(self.windowState() | Qt.WindowMaximized)
        else:
            self.setGeometry(old.geometry())
        self.restoreState(old.saveState())
        self.splitter.restoreState(old.splitter.saveState())
        self.right_splitter.restoreState(old.right_splitter.saveState())
        # 연결 바
        c, o = self.conn, old.conn
        c.select_port(o.port.currentData())
        c.baud.setCurrentIndex(o.baud.currentIndex())
        c.model.setCurrentIndex(o.model.currentIndex())
        c.set_motor_id(o.motor_id.value())
        c.set_connected(self.ctl.connected)
        # 제어/안전/설정/진단 입력값 (범위를 먼저 맞춘 뒤 값 복사)
        m = self.ctl.motor
        self.control.apply_limits(self.ctl.safety, m.limits if m is not None and m.limits_synced else None)
        for a, b in (
            (old.control, self.control),
            (old.safety, self.safety),
            (old.settings_panel, self.settings_panel),
            (old.diag, self.diag),
        ):
            copy_widget_state(a, b)
        self.plot.take_state_from(old.plot)
        if self.viewer is not None and old.viewer is not None:
            self.viewer.take_state_from(old.viewer)
        self.tabs.setCurrentIndex(old.tabs.currentIndex())
        self.log.add_events(self.ctl.events.since(0))
        self.plot.update_record_button()

    # ------------------------------------------------------------ CSV 뷰어
    def open_in_viewer(self, path: str) -> None:
        """기록한 CSV 를 뷰어로 연다: 통합판은 '데이터 보기' 탭, 분리판은 옆의 ENCoSViewer.exe."""
        if self.viewer is not None:
            self.tabs.setCurrentWidget(self.viewer)
            self.viewer.load(path)
            return
        if getattr(sys, "frozen", False):
            here = os.path.dirname(sys.executable)
            exe = os.path.join(here, "ENCoSViewer.exe")
            if not os.path.exists(exe):
                QMessageBox.warning(self, tr("뷰어 실행"), tr("뷰어 프로그램이 없습니다:\n{path}", path=exe))
                return
            cmd, cwd = [exe, path], here
        else:  # 파이썬으로 실행 중: 같은 파이썬으로 뷰어 모듈을 띄움
            cmd = [sys.executable, "-m", "encos_gui.viewer_app", path]
            cwd = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        try:
            subprocess.Popen(cmd, cwd=cwd)
        except OSError as e:
            QMessageBox.warning(self, tr("뷰어 실행"), tr("뷰어를 실행하지 못했습니다: {e}", e=e))

    # ------------------------------------------------------------ 연결
    def _connect(self, port: str, baud: int, motor_id: int, model: str) -> None:
        self.ctl.apply_safety(self.safety.current())
        if self.ctl.connect_motor(port, baud, motor_id, model):
            self.control.apply_limits(self.ctl.safety, None)
            self.safety.load(self.ctl.safety)
            self.statusBar().showMessage(tr("{port} 연결됨", port=port), 3000)
        else:
            QMessageBox.warning(self, tr("연결 실패"), tr("{port} 를 열 수 없습니다. 이벤트 로그를 확인하세요.", port=port))

    def _disconnect(self) -> None:
        m = self.ctl.motor
        if m is not None and m.mode != ControlMode.IDLE:
            r = QMessageBox.question(
                self, tr("연결 해제"), tr("모터가 제어 중입니다. 정지(0 A) 후 연결을 해제할까요?")
            )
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
            QMessageBox.warning(self, tr("ID 변경 불가"), str(e))
            self.conn.set_motor_id(m.motor_id)

    def _job_done(self, tag: str, res, err) -> None:
        if tag == "sync" and not err and res is not None:
            self.control.apply_limits(self.ctl.safety, res.limits)
        if tag.startswith("write:") and not err:
            # 고급 설정에서 PVT 범위를 쓰면 Motor 가 범위를 다시 읽는다 → 입력칸 범위도 맞춘다
            # (예전: KP 최대 500 → 100 으로 바꿔도 입력칸은 500 까지 받고, 실제로는 100 으로 잘려 전송)
            m = self.ctl.motor
            if m is not None and m.limits_synced:
                self.control.apply_limits(self.ctl.safety, m.limits)
        if tag == "query_id" and not err:
            if res is None:
                self.statusBar().showMessage(tr("ID 조회: 응답 없음"), 5000)
            else:
                self.statusBar().showMessage(tr("ID 조회: 모터 ID = {id}", id=res), 5000)
                m = self.ctl.motor
                if m is not None and res != m.motor_id:
                    r = QMessageBox.question(
                        self, tr("모터 ID"), tr("버스의 모터 ID 는 {id} 입니다. 대상 ID 를 {id} 로 바꿀까요?", id=res)
                    )
                    if r == QMessageBox.Yes:
                        self.conn.set_motor_id(res)
                        self._motor_id_edited(res)

    # ------------------------------------------------------------ 갱신
    def _on_snapshot(self, s: MotorSnapshot) -> None:
        self._set_lang_locked(s.mode != ControlMode.IDLE)
        self.conn.update_snapshot(s)
        self.status.update_snapshot(s)
        self.control.update_snapshot(s)
        self.diag.update_snapshot(s)
        c = s.comm
        self.sb.setText(
            tr(
                "송신 {tx:4.0f} Hz | RTT {rtt:4.2f} ms | 응답 {resp:5.1f}% | 최대간격 {gap:5.1f} ms | LOST {lost}",
                tx=c.send_rate_hz,
                rtt=c.rtt_avg_ms,
                resp=c.response_rate_recent * 100,
                gap=c.max_gap_ms,
                lost=c.lost_count,
            )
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
        # 상단 바(연결 + 비상정지)가 눌려 겹치지 않는 폭 이상
        w = min(max(1400, left_w + 920, self.toolbar.sizeHint().width() + 4), scr.width() - 20)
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
        try:  # 저장값이 깨져 있어도(손으로 고친 레지스트리 등) 창은 떠야 한다
            baud = st.value("baud")
            if baud:
                i = self.conn.baud.findData(int(baud))
                if i >= 0:
                    self.conn.baud.setCurrentIndex(i)
        except (TypeError, ValueError):
            pass
        model = st.value("model")
        if model:
            self.conn.model.setCurrentText(str(model))
        try:
            mid = st.value("motor_id")
            if mid:
                self.conn.set_motor_id(int(mid))
        except (TypeError, ValueError):
            pass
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
        if self._replaced:  # 언어 변경으로 새 창에 자리를 넘김: 저장/종료 처리 없이 닫기만
            self._plot_timer.stop()
            QApplication.instance().removeEventFilter(self._key_filter)
            ev.accept()
            return
        m = self.ctl.motor
        if m is not None and m.mode != ControlMode.IDLE:
            r = QMessageBox.question(self, tr("종료"), tr("모터가 제어 중입니다. 정지(0 A) 후 종료할까요?"))
            if r != QMessageBox.Yes:
                ev.ignore()
                return
        if self.persist_settings:
            try:
                self._save()
            except Exception:
                pass
        self._plot_timer.stop()
        QApplication.instance().removeEventFilter(self._key_filter)
        self.ctl.shutdown()
        ev.accept()
