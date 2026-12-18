"""상단 연결 바: 포트/보드레이트/모델/ID, 연결 버튼, 링크 상태 표시."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QToolButton, QWidget

from encos.i18n import tr
from encos.models import DEFAULT_MODEL, MODELS
from encos.motor import LINK_TEXT_KO, Link, MotorSnapshot
from encos.transport import list_ports

from ..controller import SIM_PORT
from ..widgets import Led, ispin

LINK_LED = {
    Link.DISCONNECTED: "off",
    Link.PORT_ERROR: "red",
    Link.CONNECTING: "yellow",
    Link.ONLINE: "green",
    Link.LOST: "red",
}


class ConnectionBar(QWidget):
    connectRequested = Signal(str, int, int, str)  # port, baud, motor_id, model
    disconnectRequested = Signal()
    queryIdRequested = Signal()
    motorIdEdited = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)

        lay.addWidget(QLabel(tr("포트")))
        self.port = QComboBox()
        self.port.setMinimumWidth(260)
        lay.addWidget(self.port)
        self.refresh = QToolButton()
        self.refresh.setText("↻")
        self.refresh.setToolTip(tr("포트 목록 새로고침"))
        self.refresh.clicked.connect(self.refresh_ports)
        lay.addWidget(self.refresh)

        lay.addWidget(QLabel(tr("보드레이트")))
        self.baud = QComboBox()
        for b in (115200, 230400, 460800, 921600, 1000000, 2000000):
            self.baud.addItem(str(b), b)
        lay.addWidget(self.baud)

        lay.addWidget(QLabel(tr("모델")))
        self.model = QComboBox()
        for name in MODELS:
            self.model.addItem(name)
        self.model.setCurrentText(DEFAULT_MODEL.name)
        lay.addWidget(self.model)

        lay.addWidget(QLabel(tr("모터 ID")))
        self.motor_id = ispin(1, 0x7FE, 1)
        self.motor_id.setMinimumWidth(70)
        self.motor_id.valueChanged.connect(self._id_edited)
        lay.addWidget(self.motor_id)

        self.btn_connect = QPushButton(tr("연결"))
        self.btn_connect.setMinimumWidth(90)
        self.btn_connect.clicked.connect(self._toggle)
        lay.addWidget(self.btn_connect)

        self.btn_query_id = QPushButton(tr("ID 조회"))
        self.btn_query_id.setToolTip(tr("0x7FF 로 버스의 모터 ID 를 조회 (모터 1대 연결 시)"))
        self.btn_query_id.clicked.connect(self.queryIdRequested)
        self.btn_query_id.setEnabled(False)
        lay.addWidget(self.btn_query_id)

        lay.addSpacing(12)
        self.led = Led(16)
        lay.addWidget(self.led)
        self.link_text = QLabel(tr(LINK_TEXT_KO[Link.DISCONNECTED]))
        self.link_text.setMinimumWidth(180)
        lay.addWidget(self.link_text)
        lay.addStretch(1)

        self._connected = False
        self._suppress_id = False
        self.refresh_ports()

    # ----------------------------------------------------------------
    def refresh_ports(self) -> None:
        cur = self.port.currentData()
        self.port.clear()
        for p in list_ports():
            self.port.addItem(p.label(), p.device)
        self.port.addItem(tr("SIM — 가상 모터 (하드웨어 없이 연습)"), SIM_PORT)
        if cur is not None:
            i = self.port.findData(cur)
            if i >= 0:
                self.port.setCurrentIndex(i)

    def select_port(self, device: str) -> bool:
        """포트 선택. 목록에 없으면 선택을 바꾸지 않고 False (대소문자 무시: com5 = COM5)."""
        i = self.port.findData(device)
        if i < 0:
            want = str(device).upper()
            i = next((k for k in range(self.port.count()) if str(self.port.itemData(k)).upper() == want), -1)
        if i >= 0:
            self.port.setCurrentIndex(i)
        return i >= 0

    def _toggle(self) -> None:
        if self._connected:
            self.disconnectRequested.emit()
        else:
            port = self.port.currentData()
            if port is None:
                return
            self.connectRequested.emit(port, int(self.baud.currentData()), self.motor_id.value(), self.model.currentText())

    def _id_edited(self, v: int) -> None:
        if self._connected and not self._suppress_id:
            self.motorIdEdited.emit(v)

    def set_motor_id(self, v: int) -> None:
        self._suppress_id = True
        self.motor_id.setValue(v)
        self._suppress_id = False

    def set_connected(self, on: bool) -> None:
        self._connected = on
        self.btn_connect.setText(tr("연결 해제") if on else tr("연결"))
        for w in (self.port, self.refresh, self.baud, self.model):
            w.setEnabled(not on)
        self.btn_query_id.setEnabled(on)
        if not on:
            self.led.set_state("off")
            self.link_text.setText(tr(LINK_TEXT_KO[Link.DISCONNECTED]))

    def update_snapshot(self, s: MotorSnapshot) -> None:
        self.led.set_state(LINK_LED.get(s.link, "off"))
        text = tr(LINK_TEXT_KO[s.link])
        if s.link == Link.CONNECTING and s.detected_id is not None and s.detected_id != s.motor_id:
            text = tr("{link} (버스에 ID {id} 있음)", link=text, id=s.detected_id)
        if self.link_text.text() != text:
            self.link_text.setText(text)
        if s.motor_id != self.motor_id.value():
            self.set_motor_id(s.motor_id)
