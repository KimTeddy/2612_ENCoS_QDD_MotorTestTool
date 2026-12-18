"""조회/설정 패널: 전체 조회, ID/영점, 고급 파라미터 (잠금 해제 후)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from encos import protocol as P
from encos.i18n import N_, tr
from encos.motor import ControlMode

from ..controller import MotorController
from ..widgets import MUTED, dspin, ispin

C = P.ConfigCode
Q = P.QueryCode

# key, 라벨, 조회 코드, [(필드명, lo, hi, 소수, step, 기본)], setter(motor, *values)
ADV_ROWS = [
    ("acc", N_("가속도 (rad/s²)"), Q.ACCELERATION, [("", 0, 20, 2, 0.5, 20)], lambda m, a: m.set_acceleration(a)),
    ("timeout", N_("CAN 타임아웃 (ms)"), Q.CAN_TIMEOUT, [("", 50, 5000, 0, 50, 500)], lambda m, v: m.set_can_timeout(int(v))),
    ("kt", N_("토크 상수 Kt (Nm/A)"), Q.KT, [("", 0.01, 60, 2, 0.1, 2.5)], lambda m, v: m.set_kt(v)),
    ("pvt_kp", N_("PVT KP 범위"), Q.PVT_KP, [("min", 0, 5000, 0, 1, 0), ("max", 0, 5000, 0, 1, 500)],
     lambda m, a, b: m.set_pvt_range(C.PVT_KP, a, b)),
    ("pvt_kd", N_("PVT KD 범위"), Q.PVT_KD, [("min", 0, 500, 0, 1, 0), ("max", 0, 500, 0, 1, 50)],
     lambda m, a, b: m.set_pvt_range(C.PVT_KD, a, b)),
    ("pvt_pos", N_("PVT 위치 범위 (rad)"), Q.PVT_POS, [("min", -327, 327, 2, 0.5, -12.5), ("max", -327, 327, 2, 0.5, 12.5)],
     lambda m, a, b: m.set_pvt_range(C.PVT_POS, a, b)),
    ("pvt_spd", N_("PVT 속도 범위 (rad/s)"), Q.PVT_SPD, [("min", -327, 327, 2, 0.5, -18), ("max", -327, 327, 2, 0.5, 18)],
     lambda m, a, b: m.set_pvt_range(C.PVT_SPD, a, b)),
    ("pvt_tor", N_("PVT 토크 범위 (Nm)"), Q.PVT_TOR, [("min", -3276, 3276, 1, 1, -320), ("max", -3276, 3276, 1, 1, 320)],
     lambda m, a, b: m.set_pvt_range(C.PVT_TOR, a, b)),
    ("pvt_cur", N_("PVT 전류 범위 (A)"), Q.PVT_CUR, [("min", -3276, 3276, 1, 1, -220), ("max", -3276, 3276, 1, 1, 220)],
     lambda m, a, b: m.set_pvt_range(C.PVT_CUR, a, b)),
    ("cur_pi", N_("전류 루프 KP / KI"), Q.CURRENT_PI, [("KP", 0, 6.5535, 4, 0.001, 0.03), ("KI", 0, 6553.5, 1, 1, 200)],
     lambda m, a, b: m.set_current_pi(a, b)),
    ("spd_pi", N_("속도 루프 KP / KI"), Q.SPEED_PI, [("KP", 0, 0.65535, 5, 0.0001, 0.006), ("KI", 0, 0.65535, 5, 0.001, 0.1)],
     lambda m, a, b: m.set_speed_pi(a, b)),
    ("pos_pd", N_("위치 루프 KP / KD"), Q.POSITION_PD, [("KP", 0, 0.65535, 5, 0.0001, 0.006), ("KD", 0, 0.65535, 5, 0.00001, 0.00004)],
     lambda m, a, b: m.set_position_pd(a, b)),
    ("zero_off", N_("영점 오프셋 (°)"), Q.ZERO_OFFSET, [("", -327, 327, 2, 1, 0)], lambda m, v: m.set_zero_offset(v)),
]


def _fmt_value(v) -> str:
    if v is None:
        return tr("응답 없음")
    if isinstance(v, float):
        return f"{v:.6g}"
    if isinstance(v, tuple):
        return " ~ ".join(f"{x:.6g}" if isinstance(x, float) else str(x) for x in v)
    if isinstance(v, dict):
        if "hw" in v:
            return f"HW {'.'.join(map(str, v['hw']))} / SW {'.'.join(map(str, v['sw']))}"
        return ", ".join(f"{k}={x}" for k, x in v.items())
    if isinstance(v, (bytes, bytearray)):
        return v.hex(" ").upper()
    return str(v)


class SettingsPanel(QScrollArea):
    def __init__(self, ctl: MotorController, parent=None):
        super().__init__(parent)
        self.ctl = ctl
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)

        # --- 조회 ---
        gq = QGroupBox(tr("조회"))
        ql = QVBoxLayout(gq)
        row = QHBoxLayout()
        self.btn_all = QPushButton(tr("전체 파라미터 조회"))
        self.btn_all.clicked.connect(self._query_all)
        self.btn_sync = QPushButton(tr("PVT 범위 동기화 (모터 → 프로그램)"))
        self.btn_sync.clicked.connect(lambda: self._run("sync", lambda m: m.sync_limits()))
        row.addWidget(self.btn_all)
        row.addWidget(self.btn_sync)
        row.addStretch(1)
        ql.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("코드"), tr("항목"), tr("값")])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setMinimumHeight(260)
        ql.addWidget(self.table)
        lay.addWidget(gq)

        # --- ID / 영점 ---
        gi = QGroupBox(tr("ID / 영점  (모터 정지 상태에서만)"))
        il = QGridLayout(gi)
        self.btn_qid = QPushButton(tr("버스 모터 ID 조회"))
        self.btn_qid.clicked.connect(lambda: self._run("query_id", lambda m: m.query_id()))
        self.lbl_qid = QLabel("-")
        il.addWidget(self.btn_qid, 0, 0)
        il.addWidget(self.lbl_qid, 0, 1)
        self.new_id = ispin(1, 0x7FE, 2)
        self.btn_setid = QPushButton(tr("ID 변경"))
        self.btn_setid.clicked.connect(self._set_id)
        self.btn_resetid = QPushButton(tr("ID 리셋 (→ 1)"))
        self.btn_resetid.clicked.connect(self._reset_id)
        il.addWidget(QLabel(tr("새 ID")), 1, 0)
        il.addWidget(self.new_id, 1, 1)
        il.addWidget(self.btn_setid, 1, 2)
        il.addWidget(self.btn_resetid, 1, 3)
        self.zero_off_en = QCheckBox(tr("오프셋 각도"))
        self.zero_off = dspin(-327, 327, 0.0, 2, 1.0, "°")
        self.btn_zero = QPushButton(tr("현재 위치를 영점으로 설정"))
        self.btn_zero.clicked.connect(self._set_zero)
        il.addWidget(self.zero_off_en, 2, 0)
        il.addWidget(self.zero_off, 2, 1)
        il.addWidget(self.btn_zero, 2, 2, 1, 2)
        note = QLabel(tr("설정 명령 후 500 ms 대기가 자동 적용됩니다 (매뉴얼 3.5)."))
        note.setStyleSheet(f"color:{MUTED}")
        il.addWidget(note, 3, 0, 1, 4)
        lay.addWidget(gi)

        # --- 고급 ---
        self.adv = QGroupBox(tr("고급 설정 — 체크하여 잠금 해제 (잘못된 값은 모터 동작을 위험하게 만들 수 있음)"))
        self.adv.setCheckable(True)
        self.adv.setChecked(False)
        al = QGridLayout(self.adv)
        self.adv_spins: dict[str, list] = {}
        for r, (key, label, code, fields, setter) in enumerate(ADV_ROWS):
            al.addWidget(QLabel(tr(label)), r, 0)
            spins = []
            for j, (fname, lo, hi, dec, step, dv) in enumerate(fields):
                s = dspin(lo, hi, dv, dec, step, fname if fname in ("min", "max") else "")
                if fname and fname not in ("min", "max"):
                    s.setPrefix(f"{fname} ")
                al.addWidget(s, r, 1 + j)
                spins.append(s)
            self.adv_spins[key] = spins
            b_read = QPushButton(tr("읽기"))
            b_write = QPushButton(tr("쓰기"))
            b_read.clicked.connect(lambda _=False, k=key, c=code: self._adv_read(k, c))
            b_write.clicked.connect(lambda _=False, k=key, lb=label, st=setter: self._adv_write(k, lb, st))
            al.addWidget(b_read, r, 3)
            al.addWidget(b_write, r, 4)
        al.setColumnStretch(5, 1)
        lay.addWidget(self.adv)
        lay.addStretch(1)

        ctl.jobDone.connect(self._job_done)

    # ----------------------------------------------------------------
    def _motor(self):
        m = self.ctl.motor
        if m is None:
            QMessageBox.information(self, tr("연결 필요"), tr("먼저 모터에 연결하세요."))
        return m

    def _run(self, tag: str, fn) -> None:
        m = self._motor()
        if m is None:
            return
        if not self.ctl.run_async(tag, lambda: fn(m)):
            self.ctl.events.warn(tr("'{tag}' 작업이 이미 진행 중입니다.", tag=tag))

    def _idle_motor(self):
        """모터 상태를 바꾸는 작업용: 연결되어 있고 제어 중이 아닐 때만 모터를 돌려준다.

        확인 창보다 먼저 검사한다. 제어 중에 확인 창(모달)이 뜨면 그동안 비상정지 버튼을 누를 수 없다.
        """
        m = self._motor()
        if m is not None and m.mode != ControlMode.IDLE:
            QMessageBox.warning(self, tr("작업 불가"), tr("모터가 제어 중입니다. 먼저 정지(비활성)하세요."))
            return None
        return m

    def _confirm(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def _query_all(self) -> None:
        self.table.setRowCount(0)
        self._run("query_all", lambda m: m.query_all())

    def _set_id(self) -> None:
        m = self._idle_motor()
        if m is None:
            return
        new = self.new_id.value()
        if self._confirm(tr("ID 변경"), tr("모터 ID 를 {old} → {new} 로 변경합니다. 계속할까요?", old=m.motor_id, new=new)):
            self._run("set_id", lambda m: m.set_id(new))

    def _reset_id(self) -> None:
        if self._idle_motor() is None:
            return
        if self._confirm(tr("ID 리셋"), tr("버스의 모터 ID 를 1 로 리셋합니다. 계속할까요?")):
            self._run("reset_id", lambda m: m.reset_id())

    def _set_zero(self) -> None:
        if self._idle_motor() is None:
            return
        off = self.zero_off.value() if self.zero_off_en.isChecked() else None
        if off is None:
            txt = tr("현재 위치를 영점으로 설정합니다.\n모터가 정지해 있어야 합니다. 계속할까요?")
        else:
            txt = tr("현재 위치를 영점으로 설정합니다. (오프셋 {off}°)\n모터가 정지해 있어야 합니다. 계속할까요?", off=off)
        if self._confirm(tr("영점 설정"), txt):
            self._run("set_zero", lambda m: m.set_zero(off))

    def _adv_read(self, key: str, code: int) -> None:
        self._run(f"read:{key}", lambda m: m.query(code))

    def _adv_write(self, key: str, label: str, setter) -> None:
        if self._idle_motor() is None:
            return
        vals = [s.value() for s in self.adv_spins[key]]
        if not self._confirm(
            tr("모터 설정 변경"), tr("{label} = {vals}\n모터 설정을 변경합니다. 계속할까요?", label=tr(label), vals=vals)
        ):
            return
        self._run(f"write:{key}", lambda m: setter(m, *vals))

    # ----------------------------------------------------------------
    def _job_done(self, tag: str, res, err) -> None:
        mine = tag in ("query_all", "query_id", "set_id", "reset_id", "set_zero") or tag.startswith(("read:", "write:"))
        if err:
            if mine or tag == "sync":
                if self.ctl.connected:
                    QMessageBox.warning(self, tr("작업 실패"), f"{tag}: {err}")
                else:  # 연결을 끊어 취소된 작업: 경고 창 없이 로그에만
                    self.ctl.events.warn(f"{tag}: {err}")
            return
        if tag == "query_all" and isinstance(res, dict):
            self.table.setRowCount(len(res))
            for i, (code, r) in enumerate(res.items()):
                self.table.setItem(i, 0, QTableWidgetItem(str(code)))
                self.table.setItem(i, 1, QTableWidgetItem(tr(P.QUERY_NAMES_KO.get(code, str(code)))))
                it = QTableWidgetItem(_fmt_value(None if r is None else r.value))
                if r is not None and r.error:
                    it.setForeground(Qt.red)
                self.table.setItem(i, 2, it)
            self.table.resizeColumnsToContents()
            self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        elif tag == "query_id":
            self.lbl_qid.setText(tr("응답 없음") if res is None else f"ID = {res}")
        elif tag in ("set_id", "reset_id", "set_zero"):
            if not res:
                QMessageBox.warning(self, tr("실패"), tr("{tag} 실패 — 로그를 확인하세요.", tag=tag))
        elif tag.startswith("read:"):
            key = tag[5:]
            spins = self.adv_spins.get(key, [])
            v = getattr(res, "value", None)
            if res is None:
                self.ctl.events.warn(tr("{key} 조회 응답 없음", key=key))
            elif isinstance(v, tuple):
                for s, x in zip(spins, v):
                    s.setValue(float(x))
            elif isinstance(v, (int, float)) and spins:
                spins[0].setValue(float(v))
        elif tag.startswith("write:"):
            key = tag[6:]
            ok = isinstance(res, P.ConfigResult) and res.success
            if not ok:
                QMessageBox.warning(self, tr("설정 실패"), tr("{key}: 모터가 설정을 거부했거나 응답이 없습니다.", key=key))
            code = next((c for k, _l, c, _f, _s in ADV_ROWS if k == key), None)
            if code is not None:
                self._adv_read(key, code)
