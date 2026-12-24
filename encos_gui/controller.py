"""GUI ↔ encos 라이브러리 연결 계층.

- 통신과 제어는 전부 encos 의 백그라운드 스레드에서 돈다. 이 클래스는 30 Hz 타이머로 스냅샷만 읽어 시그널로 뿌린다.
- 영점이나 설정처럼 수백 ms 걸릴 수 있는 작업은 워커 스레드에서 실행하고, 결과는 시그널로 돌려준다.
  GUI 스레드가 블로킹되는 일이 없다.
"""

from __future__ import annotations

import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from encos.bus import Bus, EventLog
from encos.i18n import tr
from encos.models import MODELS
from encos.motor import Link, Motor, MotorSnapshot, SafetyLimits
from encos.recorder import DEFAULT_RECORD_FIELDS, CsvRecorder, RawFrameLogger
from encos.transport import TransportError

SIM_PORT = "SIM"
DEFAULT_RECORD_DIR = "data"  # 실행 폴더 기준


class MotorController(QObject):
    snapshot = Signal(object)  # MotorSnapshot
    connectedChanged = Signal(bool)
    jobDone = Signal(str, object, object)  # tag, result, error(str|None)
    eventsArrived = Signal(list)  # list[Event]
    recordingChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.events = EventLog()
        self.bus: Bus | None = None
        self.motor: Motor | None = None
        self.sim_transport = None
        self._event_seq = 0
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gui-job")
        self._busy_tags: set[str] = set()
        self._prev_link: Link | None = None
        self._synced_once = False
        self.csv: CsvRecorder | None = None
        self.last_csv_path: str | None = None  # 마지막으로 기록을 끝낸 CSV ([뷰어로 열기])
        self.raw: RawFrameLogger | None = None
        # 연결 전에 설정해 둘 수 있는 값
        self.safety = SafetyLimits()
        self.rate_hz = 200.0
        self.response_timeout = 0.02
        self.lost_timeout = 0.3
        self.fault_action = "hold"
        # CSV 데이터 기록 설정 (데이터 기록 탭에서 바꿈)
        self.record_fields: list[str] = list(DEFAULT_RECORD_FIELDS)
        self.record_rate_hz = 100.0
        self.record_dir = DEFAULT_RECORD_DIR

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # ------------------------------------------------------------ 연결
    @property
    def connected(self) -> bool:
        return self.bus is not None and self.bus.running

    def connect_motor(self, port: str, baud: int, motor_id: int, model_name: str) -> bool:
        self.disconnect_motor()
        model = MODELS[model_name]
        try:
            if port == SIM_PORT:
                from encos.simulator import SimMotor, SimTransport

                self.sim_transport = SimTransport(SimMotor(motor_id=motor_id, model=model))
                bus = Bus(transport=self.sim_transport, events=self.events)
            else:
                self.sim_transport = None
                bus = Bus(port=port, baudrate=baud, events=self.events)
            bus.open()
        except TransportError as e:
            self.events.error(tr("포트 열기 실패 ({port}): {e}", port=port, e=e))
            return False
        except Exception as e:
            self.events.error(tr("연결 실패: {e!r}", e=e))
            return False
        self.bus = bus
        self.motor = Motor(
            bus,
            motor_id=motor_id,
            model=model,
            rate_hz=self.rate_hz,
            response_timeout=self.response_timeout,
            lost_timeout=self.lost_timeout,
            safety=self.safety,
            fault_action=self.fault_action,
        )
        self.safety = self.motor.safety
        self.motor.start()
        self._prev_link = None
        self._synced_once = False
        self.connectedChanged.emit(True)
        return True

    def disconnect_motor(self) -> None:
        self.stop_csv()
        self.stop_raw()
        m, b = self.motor, self.bus
        self.motor = None
        self.bus = None
        if m is not None:
            try:
                m.close(release=True)
            except Exception as e:
                self.events.error(tr("모터 종료 중 예외: {e!r}", e=e))
        if b is not None:
            try:
                b.close()
            except Exception as e:
                self.events.error(tr("포트 닫기 중 예외: {e!r}", e=e))
            self.connectedChanged.emit(False)
        self.sim_transport = None

    def shutdown(self) -> None:
        self._timer.stop()
        self.disconnect_motor()
        self._executor.shutdown(wait=False, cancel_futures=True)

    # ------------------------------------------------------------ 작업
    def run_async(self, tag: str, fn: Callable[[], object]) -> bool:
        """fn 을 워커 스레드에서 실행하고 jobDone(tag, result, error) 시그널로 결과를 전달."""
        if tag in self._busy_tags:
            return False
        self._busy_tags.add(tag)

        def wrapper():
            try:
                return fn(), None
            except Exception as e:  # MotorNotReady 등
                msg = str(e) or repr(e)
                if not isinstance(e, (RuntimeError, ValueError, TimeoutError)):
                    msg = f"{e!r}\n{traceback.format_exc()}"
                return None, msg

        fut = self._executor.submit(wrapper)

        def done(f):
            try:
                res, err = f.result()
            except Exception as e:
                res, err = None, repr(e)
            self._busy_tags.discard(tag)
            self.jobDone.emit(tag, res, err)

        fut.add_done_callback(done)
        return True

    def is_busy(self, tag: str) -> bool:
        return tag in self._busy_tags

    # ------------------------------------------------------------ 설정
    def apply_safety(self, s: SafetyLimits) -> SafetyLimits:
        if self.motor is not None:
            self.safety = self.motor.set_safety(s)
        else:
            self.safety = s
        return self.safety

    def apply_loop_settings(self, rate_hz: float, response_timeout: float, lost_timeout: float, fault_action: str):
        self.rate_hz = rate_hz
        self.response_timeout = response_timeout
        self.lost_timeout = lost_timeout
        self.fault_action = fault_action
        m = self.motor
        if m is not None:
            m.rate_hz = rate_hz
            m.response_timeout = response_timeout
            m.lost_timeout = lost_timeout
            m.fault_action = fault_action

    # ------------------------------------------------------------ 기록
    def start_csv(self) -> str:
        """현재 기록 설정으로 CSV 기록 시작. 실패하면 ValueError/OSError (메시지는 이벤트 로그에도 남김)."""
        if self.csv is not None:
            return self.csv.path
        if self.motor is None:
            raise ValueError(tr("모터에 연결한 뒤 기록할 수 있습니다."))
        try:
            rec = CsvRecorder(self.motor, self.record_fields, self.record_rate_hz, self.record_dir or DEFAULT_RECORD_DIR)
            rec.start()
        except (OSError, ValueError) as e:
            self.events.error(tr("CSV 기록 시작 실패: {e}", e=e))
            raise
        self.csv = rec
        self.events.info(
            tr(
                "CSV 기록 시작 ({rate:g} Hz, {n}개 열: {cols}): {path}",
                rate=rec.rate_hz,
                n=len(rec.fields),
                cols=", ".join(rec.header),
                path=rec.path,
            )
        )
        self.recordingChanged.emit()
        return rec.path

    def stop_csv(self) -> None:
        if self.csv is not None:
            rec, self.csv = self.csv, None
            rec.stop()
            self.last_csv_path = rec.path
            extra = []
            if rec.skipped:
                extra.append(tr("지연으로 건너뛴 샘플 {n}", n=rec.skipped))
            if rec.dropped:
                extra.append(tr("버퍼 초과로 버린 샘플 {n}", n=rec.dropped))
            note = f" — {', '.join(extra)}" if extra else ""
            self.events.info(
                tr(
                    "CSV 기록 종료: {path} ({n} 행, {sec:.1f} s){note}",
                    path=rec.path,
                    n=rec.written,
                    sec=rec.elapsed_s,
                    note=note,
                )
            )
            self.recordingChanged.emit()

    def start_raw(self) -> str | None:
        if self.bus is None or self.raw is not None:
            return None
        self.raw = RawFrameLogger(self.bus)
        self.raw.start()
        self.events.info(tr("raw CAN 로그 시작: {path}", path=self.raw.path))
        self.recordingChanged.emit()
        return self.raw.path

    def stop_raw(self) -> None:
        if self.raw is not None:
            r, self.raw = self.raw, None
            r.stop()
            self.events.info(tr("raw CAN 로그 종료: {path} ({n} 프레임)", path=r.path, n=r.written))
            self.recordingChanged.emit()

    # ------------------------------------------------------------ 주기 갱신
    def _tick(self) -> None:
        if self.csv is not None and self.csv.error is not None:
            self.events.error(tr("CSV 파일 쓰기 실패로 기록을 멈춥니다: {err}", err=self.csv.error))
            self.stop_csv()
        if self.raw is not None and self.raw.error is not None:
            self.events.error(tr("raw 로그 파일 쓰기 실패로 기록을 멈춥니다: {err}", err=self.raw.error))
            self.stop_raw()
        evs = self.events.since(self._event_seq)
        if evs:
            self._event_seq = evs[-1].seq
            self.eventsArrived.emit(evs)
        m = self.motor
        if m is None:
            return
        snap: MotorSnapshot = m.snapshot()
        # 처음 ONLINE 이 되면 PVT 범위 자동 동기화 (스케일 불일치 방지)
        if snap.link == Link.ONLINE and not self._synced_once and not self.is_busy("sync"):
            self._synced_once = True
            self.run_async("sync", m.sync_limits)
        if snap.link != Link.ONLINE and snap.link != self._prev_link and snap.link == Link.CONNECTING:
            self._synced_once = False
        self._prev_link = snap.link
        self.snapshot.emit(snap)
