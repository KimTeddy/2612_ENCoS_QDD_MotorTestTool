"""통신 진단 패널: 통계, 루프 설정, CSV/raw 기록."""

from __future__ import annotations

import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from encos.motor import MotorSnapshot

from ..controller import MotorController
from ..widgets import MUTED, ValueLabel, dspin

HELP = """<b>끊김 원인 구분 가이드</b>
<ul>
<li><b>최대 명령 간격</b>이 작고(수 ms~수십 ms) <b>송신 주기</b>가 정상인데 <b>LOST</b> 가 발생하면
 → PC는 계속 보내고 있으므로 <b>USB-CAN 모듈↔모터 CAN 구간</b> 문제:
 120 Ω 종단저항(CANH–CANL 사이 전원 OFF 상태 약 60 Ω), 배선 접촉, 모듈 CAN/CANFD 스위치(CAN 이어야 함), 모터 ID.</li>
<li>LOST 후 복구 시 위치/회전수가 초기화되면 <b>모터 재부팅</b> 가능성 → 전원(전압 강하, 회생 에너지 흡수 커패시터) 점검.</li>
<li>오류 코드 3/4 (전압 과다/부족) 가 함께 보이면 전원 문제.</li>
<li><b>체크섬 오류/재동기화 바이트</b>가 계속 증가하면 PC↔모듈 USB 시리얼 품질 문제 (케이블/허브).</li>
<li><b>포트 오류/재연결</b>이 증가하면 USB 연결 자체가 끊기는 것 (전원 관리, 케이블).</li>
</ul>
문제 재현 시 <b>raw CAN 로그</b>를 켜 두면 모든 송수신 프레임이 시간과 함께 기록됩니다."""


class DiagnosticsPanel(QScrollArea):
    def __init__(self, ctl: MotorController, parent=None):
        super().__init__(parent)
        self.ctl = ctl
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)

        gs = QGroupBox("모터 통신 통계 (제어 루프 기준)")
        g = QGridLayout(gs)
        self.v = {}
        items = [
            ("req", "요청 / 응답 / 미응답"),
            ("rate", "최근 응답률 (1000회)"),
            ("rtt", "RTT 평균 / 최대"),
            ("gap", "최대 명령 간격 (제어 중)"),
            ("send", "송신 주기"),
            ("consec", "연속 미응답"),
            ("lost", "LOST 횟수 / 마지막 지속"),
            ("age", "마지막 수신 경과"),
            ("qb", "조회 명령 접두 바이트"),
        ]
        for i, (k, label) in enumerate(items):
            g.addWidget(QLabel(label), i, 0)
            self.v[k] = ValueLabel(min_chars=26)
            g.addWidget(self.v[k], i, 1)
        lay.addWidget(gs)

        gb = QGroupBox("시리얼 (PC ↔ USB-CAN 모듈)")
        gb_l = QGridLayout(gb)
        bitems = [
            ("frames", "TX / RX 프레임"),
            ("bytes", "TX / RX 바이트"),
            ("cks", "체크섬 / 길이 오류"),
            ("resync", "재동기화로 버린 바이트"),
            ("port", "포트 오류 / 재연결"),
            ("wto", "쓰기 타임아웃 / 송신 누락"),
        ]
        for i, (k, label) in enumerate(bitems):
            gb_l.addWidget(QLabel(label), i, 0)
            self.v[k] = ValueLabel(min_chars=26)
            gb_l.addWidget(self.v[k], i, 1)
        lay.addWidget(gb)

        row = QHBoxLayout()
        self.btn_reset = QPushButton("통계 초기화")
        self.btn_reset.clicked.connect(self._reset)
        row.addWidget(self.btn_reset)
        row.addStretch(1)
        lay.addLayout(row)

        gl = QGroupBox("제어 루프 설정")
        fl = QFormLayout(gl)
        self.rate = dspin(20, 1000, ctl.rate_hz, 0, 10, "Hz")
        self.resp_to = dspin(2, 200, ctl.response_timeout * 1000, 0, 1, "ms")
        self.lost_to = dspin(50, 450, ctl.lost_timeout * 1000, 0, 10, "ms")
        self.fault = QComboBox()
        self.fault.addItem("HOLD (속도 0 유지) — 권장", "hold")
        self.fault.addItem("제어 해제 (0 A)", "disable")
        self.fault.addItem("아무것도 안 함", "none")
        fl.addRow("제어 주기", self.rate)
        fl.addRow("응답 대기 타임아웃", self.resp_to)
        fl.addRow("LOST 판정 (무응답 시간)", self.lost_to)
        fl.addRow("모터 오류 시 동작", self.fault)
        self.btn_apply = QPushButton("적용")
        self.btn_apply.clicked.connect(self._apply)
        fl.addRow("", self.btn_apply)
        note = QLabel("LOST 판정은 모터 CAN 타임아웃(500 ms)보다 짧아야 합니다. 시리얼 대역 때문에 실제 주기는 RTT 에 의해 제한됩니다.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{MUTED}")
        fl.addRow(note)
        lay.addWidget(gl)

        gr = QGroupBox("기록")
        rl = QGridLayout(gr)
        self.btn_csv = QPushButton("CSV 데이터 기록 시작")
        self.btn_csv.clicked.connect(self._toggle_csv)
        self.lbl_csv = QLabel("-")
        self.btn_raw = QPushButton("raw CAN 로그 시작")
        self.btn_raw.clicked.connect(self._toggle_raw)
        self.lbl_raw = QLabel("-")
        self.btn_folder = QPushButton("logs 폴더 열기")
        self.btn_folder.clicked.connect(self._open_folder)
        rl.addWidget(self.btn_csv, 0, 0)
        rl.addWidget(self.lbl_csv, 0, 1)
        rl.addWidget(self.btn_raw, 1, 0)
        rl.addWidget(self.lbl_raw, 1, 1)
        rl.addWidget(self.btn_folder, 2, 0)
        rl.setColumnStretch(1, 1)
        lay.addWidget(gr)

        help_ = QLabel(HELP)
        help_.setWordWrap(True)
        help_.setStyleSheet("QLabel{background:#fffde7;color:#212121;border:1px solid #fbc02d;padding:8px}")
        lay.addWidget(help_)
        lay.addStretch(1)

        ctl.recordingChanged.connect(self._rec_changed)
        ctl.connectedChanged.connect(lambda _c: self._rec_changed())
        self._rec_changed()

    # ----------------------------------------------------------------
    def _reset(self) -> None:
        if self.ctl.motor is not None:
            self.ctl.motor.reset_stats()

    def _apply(self) -> None:
        self.ctl.apply_loop_settings(
            self.rate.value(), self.resp_to.value() / 1000.0, self.lost_to.value() / 1000.0, self.fault.currentData()
        )
        self.ctl.events.info(
            f"루프 설정: {self.rate.value():.0f} Hz, 응답 대기 {self.resp_to.value():.0f} ms, "
            f"LOST {self.lost_to.value():.0f} ms, 오류 시 {self.fault.currentText()}"
        )

    def _toggle_csv(self) -> None:
        if self.ctl.csv is None:
            self.ctl.start_csv()
        else:
            self.ctl.stop_csv()

    def _toggle_raw(self) -> None:
        if self.ctl.raw is None:
            self.ctl.start_raw()
        else:
            self.ctl.stop_raw()

    def _open_folder(self) -> None:
        os.makedirs("logs", exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath("logs")))

    def _rec_changed(self) -> None:
        on = self.ctl.connected
        self.btn_csv.setEnabled(on)
        self.btn_raw.setEnabled(on)
        c, r = self.ctl.csv, self.ctl.raw
        self.btn_csv.setText("CSV 기록 정지" if c else "CSV 데이터 기록 시작")
        self.btn_raw.setText("raw CAN 로그 정지" if r else "raw CAN 로그 시작")
        self.lbl_csv.setText(c.path if c else "-")
        self.lbl_raw.setText(r.path if r else "-")

    def update_snapshot(self, s: MotorSnapshot) -> None:
        if not self.isVisible():
            return
        c = s.comm
        v = self.v
        v["req"].set(f"{c.requests} / {c.responses} / {c.misses}")
        v["rate"].set(f"{c.response_rate_recent * 100:.2f} %")
        v["rtt"].set(f"{c.rtt_avg_ms:.2f} / {c.rtt_max_ms:.1f} ms")
        v["gap"].set(f"{c.max_gap_ms:.1f} ms")
        v["send"].set(f"{c.send_rate_hz:.0f} Hz")
        v["consec"].set(str(c.consecutive_misses))
        v["lost"].set(f"{c.lost_count} / {c.last_lost_s:.2f} s")
        v["age"].set("-" if c.last_rx_age_s is None else f"{c.last_rx_age_s * 1000:.0f} ms")
        v["qb"].set(f"0x{s.query_byte0:02X}")
        b = s.bus
        if b is not None:
            v["frames"].set(f"{b.tx_frames} / {b.rx_frames}")
            v["bytes"].set(f"{b.tx_bytes} / {b.rx_bytes}")
            v["cks"].set(f"{b.checksum_errors} / {b.length_errors}")
            v["resync"].set(str(b.resync_bytes))
            v["port"].set(f"{b.port_errors} / {b.reconnects}")
            v["wto"].set(f"{b.write_timeouts} / {b.tx_dropped}")
