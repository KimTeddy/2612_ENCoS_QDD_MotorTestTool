"""ENCoS 모터 제어 API + 백그라운드 제어(keepalive) 루프.

핵심 동작
- 제어 스레드(encos-ctrl)가 고정 주기(기본 200 Hz)로 명령 1개를 보내고 응답을 기다린다.
  응답 대기는 최대 response_timeout이며, 미해결 요청은 항상 1개 이하로 유지한다.
- 제어 중에는 현재 모드 명령을 계속 보낸다.
  모터의 CAN 타임아웃(기본 500 ms)이 걸리지 않으며, 이 동작은 GUI와 무관하다.
- 비활성(IDLE)에서는 조회 명령(위치/속도/전류)으로 폴링한다. 모터 상태를 바꾸지 않는다.
- 응답이 lost_timeout 이상 없으면 LOST로 바꾸고, 제어 중이었다면 제어를 해제한다.
  응답이 돌아오면 ONLINE으로 자동 복귀하지만 모션은 자동으로 재개하지 않는다.
- 조회와 설정 같은 단발 작업은 작업 큐로 제어 스레드에서 실행한다. 버스를 동시에 쓰지 않는다.
  제어 중에는 제어 명령과 번갈아 하나씩만 실행하고, 모터 오류 반응과 해제(0 A) 명령이 작업보다 먼저다.
"""

from __future__ import annotations

import math
import queue
import threading
import time
from collections import deque
from concurrent.futures import CancelledError, Future
from dataclasses import dataclass, field, fields, replace
from enum import Enum
from typing import Callable

import numpy as np

from . import protocol as P
from .bus import Bus, BusStats, boost_current_thread_priority
from .framing import CanFrame
from .i18n import N_, tr
from .models import DEFAULT_MODEL, MotorModel, PVTLimits

NAN = float("nan")


class MotorNotReady(RuntimeError):
    pass


class Link(str, Enum):
    DISCONNECTED = "disconnected"
    PORT_ERROR = "port_error"
    CONNECTING = "connecting"
    ONLINE = "online"
    LOST = "lost"


# 화면 표시용 이름 (N_: 쓰는 곳에서 tr() 로 번역)
LINK_TEXT_KO = {
    Link.DISCONNECTED: N_("연결 안 됨"),
    Link.PORT_ERROR: N_("시리얼 포트 오류 (재연결 중)"),
    Link.CONNECTING: N_("모터 응답 대기"),
    Link.ONLINE: N_("정상 통신"),
    Link.LOST: N_("모터 응답 끊김"),
}


class ControlMode(str, Enum):
    IDLE = "idle"
    FORCE_POSITION = "force_position"
    SERVO_POSITION = "servo_position"
    SERVO_SPEED = "servo_speed"
    CURRENT = "current"
    TORQUE = "torque"
    HOLD = "hold"


MODE_TEXT_KO = {
    ControlMode.IDLE: N_("비활성"),
    ControlMode.FORCE_POSITION: N_("힘-위치 혼합"),
    ControlMode.SERVO_POSITION: N_("서보 위치"),
    ControlMode.SERVO_SPEED: N_("서보 속도"),
    ControlMode.CURRENT: N_("전류"),
    ControlMode.TORQUE: N_("토크"),
    ControlMode.HOLD: N_("정지 유지(HOLD)"),
}

ACTIVE_MODES = {
    ControlMode.FORCE_POSITION,
    ControlMode.SERVO_POSITION,
    ControlMode.SERVO_SPEED,
    ControlMode.CURRENT,
    ControlMode.TORQUE,
}


# ---------------------------------------------------------------------------
# 목표값 (setpoint)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ForcePosition:
    kp: float = 15.0
    kd: float = 0.5
    pos_rad: float = 0.0
    vel_rad_s: float = 0.0
    torque_nm: float = 0.0


@dataclass(frozen=True)
class ServoPosition:
    pos_deg: float = 0.0
    speed_rpm: float = 10.0
    current_limit_a: float = 5.0


@dataclass(frozen=True)
class ServoSpeed:
    speed_rpm: float = 0.0
    current_limit_a: float = 5.0


@dataclass(frozen=True)
class Current:
    current_a: float = 0.0


@dataclass(frozen=True)
class Torque:
    torque_nm: float = 0.0


SETPOINT_MODE = {
    ForcePosition: ControlMode.FORCE_POSITION,
    ServoPosition: ControlMode.SERVO_POSITION,
    ServoSpeed: ControlMode.SERVO_SPEED,
    Current: ControlMode.CURRENT,
    Torque: ControlMode.TORQUE,
}

PRIMARY_FIELD = {
    ForcePosition: "pos_rad",
    ServoPosition: "pos_deg",
    ServoSpeed: "speed_rpm",
    Current: "current_a",
    Torque: "torque_nm",
}


def _check_setpoint(sp) -> None:
    """목표값/파형의 숫자 필드가 모두 유한한지 확인 (NaN 이 소프트 리밋을 그대로 통과하거나 0 으로 바뀌는 것 방지)."""
    for f in fields(sp):
        v = getattr(sp, f.name)
        if isinstance(v, (int, float)) and not math.isfinite(v):
            raise ValueError(tr("목표값 {name} 이(가) 올바른 숫자가 아닙니다: {value}", name=f.name, value=v))


def describe_setpoint(sp) -> str:
    if sp is None:
        return "-"
    if isinstance(sp, ForcePosition):
        return tr(
            "KP={kp:g} KD={kd:g} 위치={pos:.2f}° 속도={vel:g}rad/s 토크={tq:g}Nm",
            kp=sp.kp,
            kd=sp.kd,
            pos=math.degrees(sp.pos_rad),
            vel=sp.vel_rad_s,
            tq=sp.torque_nm,
        )
    if isinstance(sp, ServoPosition):
        return tr(
            "위치={pos:g}° 속도={spd:g}rpm 전류제한={cur:g}A",
            pos=sp.pos_deg,
            spd=sp.speed_rpm,
            cur=sp.current_limit_a,
        )
    if isinstance(sp, ServoSpeed):
        return tr("속도={spd:g}rpm 전류제한={cur:g}A", spd=sp.speed_rpm, cur=sp.current_limit_a)
    if isinstance(sp, Current):
        return tr("전류={cur:g}A", cur=sp.current_a)
    if isinstance(sp, Torque):
        return tr("토크={tq:g}Nm", tq=sp.torque_nm)
    return repr(sp)


@dataclass(frozen=True)
class Waveform:
    """목표값의 주 필드에 더해지는 주기 신호 (제어 스레드에서 매 주기 계산)."""

    kind: str = "sine"  # sine | square | triangle
    amplitude: float = 0.0  # 주 필드 단위 (ForcePosition 은 rad)
    frequency_hz: float = 0.5

    def offset_at(self, t: float) -> float:
        ph = 2.0 * math.pi * self.frequency_hz * t
        s = math.sin(ph)
        if self.kind == "square":
            return self.amplitude if s >= 0 else -self.amplitude
        if self.kind == "triangle":
            return self.amplitude * (2.0 / math.pi) * math.asin(max(-1.0, min(1.0, s)))
        return self.amplitude * s


@dataclass(frozen=True)
class SafetyLimits:
    """사용자 소프트 리밋 (모델 절대 한계 이내로 자동 제한)."""

    max_current_a: float = 10.0
    max_torque_nm: float = 20.0
    max_speed_rpm: float = 30.0
    pos_min_deg: float | None = None
    pos_max_deg: float | None = None
    hold_current_a: float = 20.0  # HOLD(속도 0 유지) 시 전류 제한


# ---------------------------------------------------------------------------
# 상태 / 통계
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CommStats:
    requests: int = 0
    responses: int = 0
    misses: int = 0
    response_rate_recent: float = 0.0  # 최근 1000회 응답률 (0~1)
    rtt_avg_ms: float = 0.0
    rtt_max_ms: float = 0.0
    max_gap_ms: float = 0.0  # 제어 중 연속 명령 사이 최대 간격
    send_rate_hz: float = 0.0
    consecutive_misses: int = 0
    lost_count: int = 0
    last_lost_s: float = 0.0
    last_rx_age_s: float | None = None


@dataclass(frozen=True)
class MotorSnapshot:
    t: float
    motor_id: int
    link: Link
    mode: ControlMode
    position_deg: float | None
    speed_rpm: float | None
    current_a: float | None
    torque_est_nm: float | None
    power_w: float | None
    motor_temp_c: float | None
    mos_temp_c: float | None
    error: int
    error_text: str
    feedback_age_s: float | None
    setpoint: object
    waveform: Waveform | None
    limits: PVTLimits
    kt: float
    limits_synced: bool
    safety: SafetyLimits
    comm: CommStats
    bus: BusStats | None
    query_byte0: int
    detected_id: int | None


@dataclass
class SyncResult:
    limits: PVTLimits
    kt: float
    diffs: list[str]
    missing: list[int]


# 피드백 한 줄(행)의 열. 수신할 때마다 이 순서의 튜플이 만들어져 History 와 리스너로 간다.
FEEDBACK_COLUMNS = (
    "t_s",
    "mode",
    "position_deg",
    "speed_rpm",
    "current_a",
    "torque_est_nm",
    "motor_temp_c",
    "mos_temp_c",
    "error",
    "sp_position_deg",
    "sp_speed_rpm",
    "sp_current_a",
    "sp_torque_nm",
)

# CSV 등 숫자만 다루는 곳에서 쓰는 제어 모드 번호
MODE_CODE = {
    ControlMode.IDLE: 0,
    ControlMode.FORCE_POSITION: 1,
    ControlMode.SERVO_POSITION: 2,
    ControlMode.SERVO_SPEED: 3,
    ControlMode.CURRENT: 4,
    ControlMode.TORQUE: 5,
    ControlMode.HOLD: 6,
}


class History:
    """그래프용 링버퍼 (numpy). 수신 스레드가 append, GUI 가 get.

    열은 FEEDBACK_COLUMNS 에서 문자열인 mode 만 뺀 것 (모두 숫자).
    """

    COLS = tuple(c for c in FEEDBACK_COLUMNS if c != "mode")

    # 200 Hz 피드백 기준 약 10분 (12.5 MB). 그래프를 축소하면 이 범위까지 과거를 볼 수 있다.
    def __init__(self, capacity: int = 120_000):
        self._cap = capacity
        self._buf = np.full((capacity, len(self.COLS)), np.nan)
        self._n = 0
        self._lock = threading.Lock()

    def append(self, row) -> None:
        with self._lock:
            self._buf[self._n % self._cap] = row
            self._n += 1

    def clear(self) -> None:
        with self._lock:
            self._n = 0

    def __len__(self) -> int:
        return min(self._n, self._cap)

    def last_t(self) -> float | None:
        """가장 최근 행의 시각 (없으면 None)."""
        with self._lock:
            if self._n == 0:
                return None
            return float(self._buf[(self._n - 1) % self._cap, 0])

    def first_t(self) -> float | None:
        """버퍼에 남아 있는 가장 오래된 행의 시각 (없으면 None)."""
        with self._lock:
            if self._n == 0:
                return None
            return float(self._buf[self._n % self._cap if self._n > self._cap else 0, 0])

    def get_range(self, t0: float | None = None, t1: float | None = None) -> np.ndarray:
        """t0 <= t <= t1 인 행만 시간 순서로 복사해 돌려준다 (필요한 부분만 복사)."""
        with self._lock:
            n = min(self._n, self._cap)
            if n == 0:
                return np.empty((0, len(self.COLS)))
            start = self._n % self._cap if self._n > self._cap else 0  # 가장 오래된 행의 위치
            if start == 0:
                tcol = self._buf[:n, 0]
            else:
                tcol = np.concatenate((self._buf[start:, 0], self._buf[:start, 0]))
            i0 = 0 if t0 is None else int(np.searchsorted(tcol, t0, "left"))
            i1 = n if t1 is None else int(np.searchsorted(tcol, t1, "right"))
            if i1 <= i0:
                return np.empty((0, len(self.COLS)))
            a, b = start + i0, start + i1  # 링버퍼 위 위치 (cap 을 넘으면 앞쪽으로 돌아감)
            if b <= self._cap:
                return self._buf[a:b].copy()
            if a >= self._cap:
                return self._buf[a - self._cap : b - self._cap].copy()
            return np.concatenate((self._buf[a:], self._buf[: b - self._cap]))

    def get(self, seconds: float | None = None) -> np.ndarray:
        """최근 seconds 초 (None 이면 전체)."""
        if seconds is None:
            return self.get_range()
        last = self.last_t()
        if last is None:
            return self.get_range()
        return self.get_range(last - seconds, None)


# ---------------------------------------------------------------------------
# Motor
# ---------------------------------------------------------------------------


class Motor:
    ACK_ROTATION = (2, 3, 2, 3, 1)  # Type2: 위치(deg)·전류, Type3: 속도(rpm), Type1: MOS 온도
    POLL_CODES = (P.QueryCode.POSITION, P.QueryCode.SPEED, P.QueryCode.CURRENT)

    def __init__(
        self,
        bus: Bus,
        motor_id: int = 1,
        model: MotorModel = DEFAULT_MODEL,
        *,
        rate_hz: float = 200.0,
        response_timeout: float = 0.02,
        lost_timeout: float = 0.3,
        idle_poll_hz: float = 30.0,
        lost_poll_hz: float = 5.0,
        safety: SafetyLimits | None = None,
        fault_action: str = "hold",  # 'hold' | 'disable' | 'none'
    ):
        self.bus = bus
        self.events = bus.events
        self.model = model
        self._motor_id = int(motor_id)
        self.limits: PVTLimits = model.limits
        self.kt: float = model.kt
        self.limits_synced = False
        self.rate_hz = rate_hz
        self.response_timeout = response_timeout
        self.lost_timeout = lost_timeout
        self.idle_poll_hz = idle_poll_hz
        self.lost_poll_hz = lost_poll_hz
        self.fault_action = fault_action
        self.safety = self._clamp_safety(safety or SafetyLimits())
        self.query_byte0 = P.QUERY_BYTE0_DEFAULT
        self._query_byte0_confirmed = False
        self._accel_ack = 1  # 가속도 설정 byte0 응답 비트 (1 = C1, 0 = C0). set_acceleration 참고
        self.detected_id: int | None = None

        self._lock = threading.RLock()
        self._t0 = time.perf_counter()
        # 측정값
        self._pos_deg: float | None = None
        self._speed_rpm: float | None = None
        self._current_a: float | None = None
        self._power_w: float | None = None
        self._motor_temp: float | None = None
        self._mos_temp: float | None = None
        self._error = 0
        self._last_fb_t: float | None = None
        self._last_rx_t: float | None = None
        self._rx_epoch = bus.port_epoch  # 마지막 응답을 받은 포트 세대 (Bus.port_epoch)
        # 링크
        self._link = Link.DISCONNECTED
        self._ever_online = False
        self._lost = False
        self._lost_since = 0.0
        # 제어
        self._mode = ControlMode.IDLE
        self._sp = None
        self._wave: Waveform | None = None
        self._wave_t0 = 0.0
        self._free_sends = 0
        self._job_turn = True  # 제어 중: 직전 주기에 제어 명령을 보냈으면 이번 주기에 단발 작업 하나 허용
        self._ack_idx = 0
        self._poll_idx = 0
        self._next_poll_t = 0.0
        self._next_idq_t = 0.0
        self._cmd_cols = (NAN, NAN, NAN)
        # 통계
        self._requests = 0
        self._responses = 0
        self._misses = 0
        self._consec_miss = 0
        self._recent: deque[int] = deque(maxlen=1000)
        self._rtt_sum = 0.0
        self._rtt_n = 0
        self._rtt_max = 0.0
        self._max_gap = 0.0
        self._last_ctrl_send_t: float | None = None
        self._send_times: deque[float] = deque(maxlen=200)
        self._lost_count = 0
        self._last_lost_dur = 0.0
        self._loop_errors = 0

        self._jobs: queue.Queue = queue.Queue()
        self._job_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.history = History()
        self._fb_listeners: list[Callable[[tuple], None]] = []
        bus.add_listener(self._on_frame)
        bus.add_close_hook(self.close)  # 버스가 먼저 닫혀도 0 A 로 끝나게

    # ------------------------------------------------------------------ props
    @property
    def motor_id(self) -> int:
        return self._motor_id

    @motor_id.setter
    def motor_id(self, new_id: int) -> None:
        self._require_idle()
        with self._lock:
            self._motor_id = int(new_id)
            self._reset_link_state()
        self.events.info(tr("대상 모터 ID = {id}", id=new_id))

    @property
    def mode(self) -> ControlMode:
        return self._mode

    @property
    def link(self) -> Link:
        return self._link

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _reset_link_state(self) -> None:
        self._last_rx_t = None
        self._last_fb_t = None
        self._ever_online = False
        self._lost = False
        self._consec_miss = 0
        self.limits_synced = False
        self._query_byte0_confirmed = False

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._next_poll_t = 0.0
        self._next_idq_t = time.perf_counter() + 1.0
        self._thread = threading.Thread(target=self._loop, name="encos-ctrl", daemon=True)
        self._thread.start()

    def close(self, release: bool = True) -> None:
        """제어 루프 정지. release=True 면 제어 중(또는 해제 직후)이었을 때 0 A 명령으로 끝낸다.

        0 A 는 루프가 멈춘 뒤에 보낸다. 먼저 보내면 루프가 그 뒤에 제어 명령을 한 번 더 보낼 수 있고,
        disable() 직후라면 아직 안 나간 0 A 명령이 루프와 함께 사라진다.
        """
        with self._lock:
            need_release = self._mode != ControlMode.IDLE or self._free_sends > 0
            self._mode = ControlMode.IDLE
            self._sp = None
            self._wave = None
            self._free_sends = 0
        self._stop.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=2.0)
        self._thread = None
        if release and need_release and self.bus.port_open:
            for _ in range(2):
                self.bus.send(self._motor_id, P.encode_current(0.0, ack=0))
        while True:
            try:
                fn, fut = self._jobs.get_nowait()
            except queue.Empty:
                break
            fut.cancel()
        self.bus.remove_listener(self._on_frame)
        self.bus.remove_close_hook(self.close)

    # --------------------------------------------------------------- control
    def _require_ready(self) -> None:
        if not self.bus.port_open:
            raise MotorNotReady(tr("시리얼 포트가 열려 있지 않습니다."))
        if self._link != Link.ONLINE:
            raise MotorNotReady(tr("모터와 통신이 정상이 아닙니다 ({link}).", link=tr(LINK_TEXT_KO[self._link])))
        if not self.running:
            raise MotorNotReady(tr("제어 루프가 실행 중이 아닙니다 (start() 필요)."))

    def _require_idle(self) -> None:
        if self._mode != ControlMode.IDLE:
            raise MotorNotReady(tr("모터가 제어 중입니다. 먼저 정지(비활성)하세요."))

    def enable(self, sp) -> None:
        """해당 목표값의 모드로 제어 시작 (또는 모드 전환)."""
        mode = SETPOINT_MODE.get(type(sp))
        if mode is None:
            raise TypeError(f"unknown setpoint {sp!r}")
        _check_setpoint(sp)
        self._require_ready()
        if self._error and self.fault_action != "none":
            raise MotorNotReady(
                tr("모터 오류 상태입니다 ({text}). 오류가 해제된 뒤 시작하세요.", text=P.error_text(self._error))
            )
        with self._lock:
            changed = mode != self._mode
            self._sp = sp
            self._mode = mode
            self._free_sends = 0
            if changed:
                self._last_ctrl_send_t = None
                self._wave = None  # 이전 모드 단위의 파형이 새 모드 값에 더해지지 않게
                self._wave_t0 = time.perf_counter()
                self._cmd_cols = (NAN, NAN, NAN)  # 이전 모드의 목표값이 기록에 섞이지 않게
        if changed:
            self.events.info(tr("제어 시작 [{mode}] {sp}", mode=tr(MODE_TEXT_KO[mode]), sp=describe_setpoint(sp)))

    def update(self, sp) -> None:
        """목표값 변경. 모드가 다르면 enable 과 동일."""
        if SETPOINT_MODE.get(type(sp)) != self._mode:
            self.enable(sp)
            return
        _check_setpoint(sp)
        with self._lock:
            self._sp = sp

    def set_waveform(self, wf: Waveform | None) -> None:
        if wf is not None:
            _check_setpoint(wf)
        with self._lock:
            self._wave = wf if (wf is not None and wf.amplitude != 0.0) else None
            self._wave_t0 = time.perf_counter()

    def disable(self, reason: str = "") -> None:
        """제어 해제: 0 A 명령을 몇 번 보내 모터를 자유 상태로 두고 조회 폴링으로 전환."""
        with self._lock:
            was = self._mode
            self._mode = ControlMode.IDLE
            self._sp = None
            self._wave = None
            self._free_sends = 3
            self._last_ctrl_send_t = None
            self._cmd_cols = (NAN, NAN, NAN)
        if was != ControlMode.IDLE:
            self.events.info(tr("제어 해제 (0 A, 자유 상태)") + (f" — {reason}" if reason else ""))

    def estop(self, reason: str = "") -> None:
        """비상 정지: 서보 속도 0 rpm 유지 (매뉴얼 권장 제동 방식)."""
        with self._lock:
            self._mode = ControlMode.HOLD
            self._sp = None
            self._wave = None
            self._free_sends = 0
            self._last_ctrl_send_t = None
            self._cmd_cols = (NAN, 0.0, NAN)  # HOLD = 속도 목표 0
        self.events.warn(tr("비상 정지 → 속도 0 유지(HOLD)") + (f" — {reason}" if reason else ""))

    def set_safety(self, s: SafetyLimits) -> SafetyLimits:
        self.safety = self._clamp_safety(s)
        return self.safety

    def _clamp_safety(self, s: SafetyLimits) -> SafetyLimits:
        lim = self.model.limits
        cur_abs = max(abs(lim.cur_min), abs(lim.cur_max))
        tor_abs = max(abs(lim.tor_min), abs(lim.tor_max))
        spd_abs = self.model.max_speed_rpm or abs(lim.spd_max) * P.RPM_PER_RAD_S
        return replace(
            s,
            max_current_a=min(abs(s.max_current_a), cur_abs),
            max_torque_nm=min(abs(s.max_torque_nm), tor_abs),
            max_speed_rpm=min(abs(s.max_speed_rpm), spd_abs),
            hold_current_a=min(abs(s.hold_current_a), cur_abs),
        )

    # ------------------------------------------------------------ feedback
    def add_feedback_listener(self, fn: Callable[[tuple], None]) -> None:
        self._fb_listeners = self._fb_listeners + [fn]

    def remove_feedback_listener(self, fn: Callable[[tuple], None]) -> None:
        self._fb_listeners = [f for f in self._fb_listeners if f is not fn]

    FEEDBACK_COLUMNS = FEEDBACK_COLUMNS

    def _on_frame(self, f: CanFrame) -> None:
        """수신 스레드에서 호출. 모터 ID 프레임을 해석해 상태를 갱신한다."""
        if f.can_id != self._motor_id:
            return
        r = P.decode_motor_frame(f.data, self.limits)
        if isinstance(r, P.Unknown):
            return
        row = None
        with self._lock:
            self._last_rx_t = f.t
            self._rx_epoch = self.bus.port_epoch
            if isinstance(r, P.Feedback):
                if r.msg_type == 1 and self._mode != ControlMode.FORCE_POSITION:
                    # Type1 은 POS 범위(±12.5 rad)로 포화되므로 비-PVT 모드에서는 온도만 사용
                    pass
                else:
                    if r.position_deg is not None:
                        self._pos_deg = r.position_deg
                    if r.speed_rpm is not None:
                        self._speed_rpm = r.speed_rpm
                    if r.current_a is not None:
                        self._current_a = r.current_a
                if r.motor_temp_c is not None:
                    self._motor_temp = r.motor_temp_c
                if r.mos_temp_c is not None:
                    self._mos_temp = r.mos_temp_c
                self._set_error(r.error)
                self._last_fb_t = f.t
                row = self._history_row(f.t)
            elif isinstance(r, P.QueryResult):
                self._query_byte0_confirmed = True
                self._set_error(r.error)
                if isinstance(r.value, float):
                    if r.code == P.QueryCode.POSITION:
                        self._pos_deg = r.value
                    elif r.code == P.QueryCode.SPEED:
                        self._speed_rpm = r.value
                    elif r.code == P.QueryCode.CURRENT:
                        self._current_a = r.value
                    elif r.code == P.QueryCode.POWER:
                        self._power_w = r.value
                if r.code in (1, 2, 3):
                    self._last_fb_t = f.t
                    row = self._history_row(f.t)
            elif isinstance(r, P.ConfigResult):
                if r.error:
                    self._set_error(r.error)
        if row is not None:
            self.history.append(row[:1] + row[2:])  # mode(문자열) 제외
            for fn in self._fb_listeners:
                try:
                    fn(row)
                except Exception:
                    pass

    def _history_row(self, t: float) -> tuple:
        cur = self._current_a
        tq = cur * self.kt if cur is not None else None
        sp_pos, sp_spd, sp_cur = self._cmd_cols if self._mode != ControlMode.IDLE else (NAN, NAN, NAN)
        sp_tq = sp_cur * self.kt  # 토크 모드: 목표 토크 그대로, 전류 모드: 목표 전류 × Kt

        def f(v):
            return NAN if v is None else v

        return (
            t - self._t0,
            self._mode.value,
            f(self._pos_deg),
            f(self._speed_rpm),
            f(cur),
            f(tq),
            f(self._motor_temp),
            f(self._mos_temp),
            self._error,
            sp_pos,
            sp_spd,
            sp_cur,
            sp_tq,
        )

    def sample(self) -> tuple[tuple, float]:
        """지금 순간의 최신 상태 한 줄(FEEDBACK_COLUMNS 순서)과 마지막 피드백 이후 경과 시간(s).

        고정 주기 기록(CsvRecorder)이 호출한다. 피드백이 없었으면 경과 시간은 NaN.
        """
        now = time.perf_counter()
        with self._lock:
            row = self._history_row(now)
            age = (now - self._last_fb_t) if self._last_fb_t is not None else NAN
        return row, age

    def _set_error(self, code: int) -> None:
        if code == self._error:
            return
        prev, self._error = self._error, code
        if code:
            # 제어 중이면 _cycle 이 오류가 남아 있는 동안 매 주기 fault_action 을 적용한다 (level 방식)
            self.events.error(tr("모터 오류 코드 {code}: {text}", code=code, text=P.error_text(code)))
        elif prev:
            self.events.info(tr("모터 오류 해제"))

    # --------------------------------------------------------------- loop
    def _loop(self) -> None:
        boost_current_thread_priority()
        next_t = time.perf_counter()
        while not self._stop.is_set():
            try:
                self._cycle()
            except Exception as e:  # 루프는 절대 죽지 않는다
                self._loop_errors += 1
                if self._loop_errors <= 10 or self._loop_errors % 1000 == 0:
                    self.events.error(tr("제어 루프 예외: {err}", err=repr(e)))
            period = 1.0 / max(1.0, float(self.rate_hz))
            next_t += period
            now = time.perf_counter()
            if next_t < now - period:
                next_t = now  # 밀린 주기는 몰아서 보내지 않음
            delay = next_t - now
            if delay > 0:
                time.sleep(delay)

    def _cycle(self) -> None:
        now = time.perf_counter()
        self._supervise(now)
        port_ok = self.bus.port_open

        # 1) 모터 오류 반응: 작업보다 먼저, 오류가 남아 있는 동안 제어 모드면 매 주기 (level 방식)
        if port_ok and self._error and self._mode in ACTIVE_MODES:
            text = P.error_text(self._error)
            if self.fault_action == "hold":
                self.estop(tr("모터 오류: {text}", text=text))
            elif self.fault_action == "disable":
                self.disable(tr("모터 오류: {text}", text=text))

        # 2) 단발 작업(조회/설정/영점). 제어 중에는 제어 명령과 번갈아 하나씩만 실행해서
        #    연속 조회(query_all, sync_limits)가 keepalive·비상정지·해제 명령을 막지 않게 한다.
        if self._job_allowed(port_ok):
            try:
                job = self._jobs.get_nowait()
            except queue.Empty:
                job = None
            if job is not None:
                self._job_turn = False
                fn, fut = job
                if fut.set_running_or_notify_cancel():
                    try:
                        fut.set_result(fn())
                    except BaseException as e:
                        fut.set_exception(e)
                return

        if not port_ok:
            return

        if self._free_sends > 0:
            self._free_sends -= 1
            self._transact(P.encode_current(0.0, ack=2), self._match_control, ctrl=False)
            return

        mode = self._mode
        if mode == ControlMode.IDLE:
            if now >= self._next_poll_t:
                hz = self.lost_poll_hz if self._lost else self.idle_poll_hz
                self._next_poll_t = now + 1.0 / max(0.5, hz)
                self._poll(now)
            return

        self._guard_soft_limits()
        payload, match = self._build_command(now)
        if payload is not None:
            self._transact(payload, match, ctrl=True)
            self._job_turn = True

    def _job_allowed(self, port_ok: bool) -> bool:
        if not port_ok:
            return True  # 어차피 송신 불가: 작업은 바로 실패하고 끝난다
        if self._free_sends > 0:
            return False  # 해제(0 A) 명령이 먼저
        return self._mode == ControlMode.IDLE or self._job_turn

    def _supervise(self, now: float) -> None:
        last_rx = self._last_rx_t  # 한 번만 읽는다 (다른 스레드가 None 으로 바꿀 수 있음)
        if self._rx_epoch != self.bus.port_epoch:
            # 포트가 끊겼다 다시 열린 뒤에는 모터가 실제로 응답하기 전까지 '응답 대기'로 본다
            # (끊김이 한 주기보다 짧아 PORT_ERROR 를 못 본 경우 포함)
            last_rx = None
        if not self.bus.running:
            link = Link.DISCONNECTED
        elif not self.bus.port_open:
            link = Link.PORT_ERROR
        elif last_rx is None:
            link = Link.CONNECTING
        else:
            silent = now - last_rx
            if self._lost:
                if last_rx > self._lost_since:
                    self._lost = False
                    self._last_lost_dur = now - self._lost_since
                    self.events.warn(
                        tr(
                            "모터 응답 복구 ({dur:.2f}s 끊김). 제어는 자동 재개되지 않습니다.",
                            dur=self._last_lost_dur,
                        )
                    )
            elif silent > self.lost_timeout and self._consec_miss >= 3:
                self._lost = True
                self._lost_since = now
                self._lost_count += 1
                self.events.error(
                    tr(
                        "모터 응답 끊김: {ms:.0f} ms 동안 응답 없음 (연속 미응답 {n}회). "
                        "PC 송신은 계속 중 → 모듈↔모터 CAN 구간(배선/종단저항/전원)을 의심",
                        ms=silent * 1000,
                        n=self._consec_miss,
                    )
                )
            link = Link.LOST if self._lost else Link.ONLINE

        prev = self._link
        self._link = link
        if link != prev and link == Link.ONLINE and not self._ever_online:
            self._ever_online = True
            self.events.info(tr("모터 응답 확인 (ID {id})", id=self._motor_id))
        # 바뀌는 순간만이 아니라 매 주기 확인: enable() 이 끊김 직전에 통과한 경우도 해제된다
        if link != Link.ONLINE and self._mode != ControlMode.IDLE:
            self.disable(tr("통신 끊김으로 제어 해제. 복구 후 다시 시작하세요"))

    def _poll(self, now: float) -> None:
        # 한 번도 응답이 없으면 주기적으로 0x7FF ID 조회 → 다른 ID 의 모터가 있는지 알려줌
        if not self._ever_online and now >= self._next_idq_t:
            self._next_idq_t = now + 2.0
            r = self.bus.request(P.CONFIG_CAN_ID, P.encode_query_id(), _match_system, timeout=0.05)
            if r is not None:
                sr = P.decode_system_frame(r.data)
                if sr.kind == "id_query" and sr.motor_id is not None:
                    self.detected_id = sr.motor_id
                    if sr.motor_id != self._motor_id:
                        self.events.warn(
                            tr(
                                "버스에서 모터 ID {found} 가 응답했습니다 (현재 설정 ID {current}). "
                                "모터 ID 를 맞추세요.",
                                found=sr.motor_id,
                                current=self._motor_id,
                            )
                        )
            return
        code = self.POLL_CODES[self._poll_idx % len(self.POLL_CODES)]
        self._poll_idx += 1
        ok = self._transact(P.encode_query(code, self.query_byte0), _match_query(self._motor_id, code), ctrl=False)
        if not ok and not self._query_byte0_confirmed and self._consec_miss >= 3 and self._consec_miss % 3 == 0:
            self.query_byte0 = 0xE0 if self.query_byte0 == 0xE1 else 0xE1

    def _match_control(self, f: CanFrame) -> bool:
        return f.can_id == self._motor_id and len(f.data) >= 3 and (f.data[0] >> 5) in (1, 2, 3)

    def _transact(self, payload: bytes, match, ctrl: bool) -> bool:
        t0 = time.perf_counter()
        if ctrl:
            if self._last_ctrl_send_t is not None:
                gap = t0 - self._last_ctrl_send_t
                if gap > self._max_gap:
                    self._max_gap = gap
            self._last_ctrl_send_t = t0
        self._send_times.append(t0)
        self._requests += 1
        resp = self.bus.request(self._motor_id, payload, match, timeout=self.response_timeout)
        if resp is None:
            self._misses += 1
            self._consec_miss += 1
            self._recent.append(0)
            return False
        rtt = max(0.0, resp.t - t0)
        self._rtt_sum += rtt
        self._rtt_n += 1
        if rtt > self._rtt_max:
            self._rtt_max = rtt
        self._responses += 1
        self._consec_miss = 0
        self._recent.append(1)
        return True

    def _guard_soft_limits(self) -> None:
        s = self.safety
        mode = self._mode
        if mode not in (ControlMode.SERVO_SPEED, ControlMode.CURRENT, ControlMode.TORQUE):
            return
        pos = self._pos_deg
        if pos is None:
            return
        if (s.pos_min_deg is not None and pos < s.pos_min_deg) or (s.pos_max_deg is not None and pos > s.pos_max_deg):
            self.estop(tr("소프트 위치 제한 초과 ({pos:.1f}°)", pos=pos))

    def _build_command(self, now: float):
        with self._lock:
            sp = self._sp
            wave = self._wave
            mode = self._mode
            wave_t0 = self._wave_t0
        s = self.safety
        lim = self.limits
        if wave is not None and sp is not None:
            fld = PRIMARY_FIELD[type(sp)]
            sp = replace(sp, **{fld: getattr(sp, fld) + wave.offset_at(now - wave_t0)})
        ack = self.ACK_ROTATION[self._ack_idx % len(self.ACK_ROTATION)]
        self._ack_idx += 1
        sp_pos = sp_spd = sp_cur = NAN
        mid = self._motor_id

        def clamp_pos_deg(d):
            if s.pos_min_deg is not None:
                d = max(d, s.pos_min_deg)
            if s.pos_max_deg is not None:
                d = min(d, s.pos_max_deg)
            return d

        if mode == ControlMode.FORCE_POSITION and isinstance(sp, ForcePosition):
            vmax = s.max_speed_rpm / P.RPM_PER_RAD_S
            pos_rad = math.radians(clamp_pos_deg(math.degrees(sp.pos_rad)))
            payload = P.encode_force_position(
                sp.kp,
                sp.kd,
                pos_rad,
                P.clamp(sp.vel_rad_s, -vmax, vmax),
                P.clamp(sp.torque_nm, -s.max_torque_nm, s.max_torque_nm),
                lim,
            )
            sp_pos = math.degrees(P.clamp(pos_rad, lim.pos_min, lim.pos_max))

            def match(f, mid=mid):
                return f.can_id == mid and len(f.data) >= 6 and (f.data[0] >> 5) == 1

        else:
            match = self._match_control
            if mode == ControlMode.SERVO_POSITION and isinstance(sp, ServoPosition):
                pos = clamp_pos_deg(sp.pos_deg)
                payload = P.encode_servo_position(
                    pos, min(abs(sp.speed_rpm), s.max_speed_rpm), min(abs(sp.current_limit_a), s.max_current_a), ack
                )
                sp_pos = pos
            elif mode == ControlMode.SERVO_SPEED and isinstance(sp, ServoSpeed):
                spd = P.clamp(sp.speed_rpm, -s.max_speed_rpm, s.max_speed_rpm)
                payload = P.encode_servo_speed(spd, min(abs(sp.current_limit_a), s.max_current_a), ack)
                sp_spd = spd
            elif mode == ControlMode.CURRENT and isinstance(sp, Current):
                c = P.clamp(sp.current_a, -s.max_current_a, s.max_current_a)
                payload = P.encode_current(c, ack)
                sp_cur = c
            elif mode == ControlMode.TORQUE and isinstance(sp, Torque):
                tq = P.clamp(sp.torque_nm, -s.max_torque_nm, s.max_torque_nm)
                payload = P.encode_torque(tq, ack)
                sp_cur = tq / self.kt if self.kt else NAN
            elif mode == ControlMode.HOLD:
                payload = P.encode_servo_speed(0.0, s.hold_current_a, ack)
                sp_spd = 0.0
            else:
                return None, None
        self._cmd_cols = (sp_pos, sp_spd, sp_cur)
        return payload, match

    # ----------------------------------------------------------------- jobs
    def submit(self, fn: Callable[[], object]) -> Future:
        """fn 을 제어 스레드에서 실행 (GUI 용 비동기). 루프가 없으면 즉시 실행."""
        fut: Future = Future()
        if not self.running:
            if fut.set_running_or_notify_cancel():
                try:
                    with self._job_lock:
                        fut.set_result(fn())
                except BaseException as e:
                    fut.set_exception(e)
            return fut
        self._jobs.put((fn, fut))
        return fut

    def _run_job(self, fn: Callable[[], object], timeout: float = 10.0):
        if not self.running or threading.current_thread() is self._thread:
            with self._job_lock:
                return fn()
        try:
            return self.submit(fn).result(timeout)
        except CancelledError:  # close() 가 대기 중인 작업을 취소함
            raise MotorNotReady(tr("연결이 종료되어 작업이 취소되었습니다.")) from None

    # -- 조회
    def query(self, code: int, timeout: float = 0.1):
        return self._run_job(lambda: self._query_now(code, timeout))

    # 제어 중에는 단발 작업이 제어 주기를 오래 막지 않도록 응답 대기를 짧게
    ACTIVE_JOB_TIMEOUT = 0.03

    def _job_timeout(self, timeout: float) -> float:
        return min(timeout, self.ACTIVE_JOB_TIMEOUT) if self._mode != ControlMode.IDLE else timeout

    def _query_now(self, code: int, timeout: float = 0.1):
        mid = self._motor_id
        timeout = self._job_timeout(timeout)
        count = 3 if code == P.QueryCode.MCU_UUID else 1
        tries = 1 if self._query_byte0_confirmed else 2
        for _ in range(tries):
            r = self.bus.request(mid, P.encode_query(code, self.query_byte0), _match_query(mid, code), timeout, count)
            frames = [r] if isinstance(r, CanFrame) else (r or [])
            if frames:
                self._query_byte0_confirmed = True
                results = [P.decode_motor_frame(fr.data, self.limits) for fr in frames]
                if count > 1:
                    parts = sorted(
                        (x.value for x in results if isinstance(x, P.QueryResult) and isinstance(x.value, dict)),
                        key=lambda v: v.get("packet", 0),
                    )
                    uuid = b"".join(p["bytes"] for p in parts)
                    return P.QueryResult(code, results[0].error if results else 0, uuid.hex().upper())
                return results[0]
            if not self._query_byte0_confirmed:
                self.query_byte0 = 0xE0 if self.query_byte0 == 0xE1 else 0xE1
        return None

    QUERY_ALL_CODES = (1, 2, 3, 4, 5, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 38, 39)

    def query_all(self, codes=None) -> dict:
        """여러 항목 조회. 항목마다 별도 작업으로 실행되어 사이사이 제어 명령이 계속 나간다."""
        codes = codes or self.QUERY_ALL_CODES
        return {c: self.query(c) for c in codes}

    def sync_limits(self) -> SyncResult:
        """모터에 설정된 PVT 범위·Kt 를 읽어 인코딩/디코딩에 반영."""
        codes = (22, 23, 24, 25, 26, 27, 28)
        res = {c: self.query(c) for c in codes}
        base = self.model.limits
        kw = {}
        names = {23: "kp", 24: "kd", 25: "pos", 26: "spd", 27: "tor", 28: "cur"}
        for c, nm in names.items():
            r = res.get(c)
            if isinstance(r, P.QueryResult) and isinstance(r.value, tuple) and len(r.value) == 2:
                lo, hi = r.value
                if hi > lo:
                    kw[f"{nm}_min"] = float(lo)
                    kw[f"{nm}_max"] = float(hi)
        new = replace(base, **kw)
        kt = self.model.kt
        r = res.get(22)
        if isinstance(r, P.QueryResult) and isinstance(r.value, float) and r.value > 0:
            kt = r.value
        missing = [c for c, r in res.items() if not isinstance(r, P.QueryResult)]
        diffs = base.diff(new)
        if abs(kt - self.model.kt) > 1e-6:
            diffs.append(f"kt: {self.model.kt:g} -> {kt:g}")
        with self._lock:
            self.limits = new
            self.kt = kt
            self.limits_synced = len(missing) < len(codes)
        if missing:
            self.events.warn(
                tr("PVT 범위 일부 조회 실패 (코드 {missing}) → 해당 항목은 모델 기본값 사용", missing=missing)
            )
        if diffs:
            self.events.warn(
                tr("모터 설정 범위가 모델 기본값과 다릅니다 (모터 값 사용): {diffs}", diffs=", ".join(diffs))
            )
        elif not missing:
            self.events.info(tr("PVT 범위·Kt 확인: {model} 기본값과 일치", model=self.model.name))
        return SyncResult(new, kt, diffs, missing)

    # -- 설정 (모드 0x06)
    def configure(self, code: int, payload: bytes, timeout: float = 0.3):
        self._require_idle()
        res = self._run_job(lambda: self._config_now(code, payload, timeout))
        return self._log_config_result(code, res)

    def _log_config_result(self, code: int, res):
        name = f"0x{code:02X}"
        if res is None:
            self.events.error(tr("설정 {name} 응답 없음 (실패 가능)", name=name))
        elif isinstance(res, P.ConfigResult) and res.success:
            self.events.info(tr("설정 {name} 성공 {values}", name=name, values=res.values if res.values else ""))
        else:
            self.events.error(tr("설정 {name} 실패", name=name))
        return res

    def _config_now(self, code: int, payload: bytes, timeout: float):
        mid = self._motor_id

        def match(f: CanFrame) -> bool:
            d = f.data
            return (
                f.can_id == mid
                and len(d) >= 3
                and ((d[0] == 0xFF and d[1] == 0xFE and d[2] == code) or ((d[0] >> 5) == 4 and d[1] == code))
            )

        r = self.bus.request(mid, payload, match, timeout)
        return None if r is None else P.decode_motor_frame(r.data, self.limits)

    def set_acceleration(self, acc_rad_s2: float, timeout: float = 0.3):
        """가속도 설정 (매뉴얼 9.2.1). 응답 상태 비트를 1(C1)로 먼저 보내고, 응답이 없으면 0(C0, 매뉴얼 예제)으로
        한 번 더 보낸다. 응답이 온 형식은 기억해 다음부터 먼저 쓴다. 같은 값을 두 번 보내는 것이라 부작용은 없다."""
        self._require_idle()
        code = P.ConfigCode.ACCELERATION
        order = (self._accel_ack, 1 - self._accel_ack)
        res = None
        for ack in order:
            payload = P.encode_set_acceleration(acc_rad_s2, ack)
            res = self._run_job(lambda p=payload: self._config_now(code, p, timeout))
            if res is not None:
                self._accel_ack = ack
                break
        return self._log_config_result(code, res)

    def set_can_timeout(self, ms: int, allow_zero: bool = False):
        ms = int(round(ms))  # 정수로 바꾼 값으로 검사 (0.4 → 0 이 검사를 빠져나가지 않게)
        if ms <= 0 and not allow_zero:
            raise ValueError(tr("CAN 타임아웃 0(보호 해제)은 위험하여 허용하지 않습니다."))
        return self.configure(P.ConfigCode.CAN_TIMEOUT, P.encode_set_can_timeout(ms))

    def set_kt(self, kt: float):
        res = self.configure(P.ConfigCode.KT, P.encode_set_kt(kt))
        if isinstance(res, P.ConfigResult) and res.success:
            self.kt = kt
        return res

    def set_pvt_range(self, code: int, vmin: float, vmax: float):
        if vmax <= vmin:
            raise ValueError(tr("max 는 min 보다 커야 합니다."))
        res = self.configure(code, P.encode_set_pvt_range(code, vmin, vmax))
        if isinstance(res, P.ConfigResult) and res.success:
            self.sync_limits()
        return res

    def set_current_pi(self, kp: float, ki: float):
        return self.configure(P.ConfigCode.CURRENT_PI, P.encode_set_current_pi(kp, ki))

    def set_speed_pi(self, kp: float, ki: float):
        return self.configure(P.ConfigCode.SPEED_PI, P.encode_set_speed_pi(kp, ki))

    def set_position_pd(self, kp: float, kd: float):
        return self.configure(P.ConfigCode.POSITION_PD, P.encode_set_position_pd(kp, kd))

    def set_zero_offset(self, deg: float):
        return self.configure(P.ConfigCode.ZERO_OFFSET, P.encode_set_zero_offset(deg))

    # -- 0x7FF 명령 (영점/ID)
    def _system_now(self, payload: bytes, timeout: float = 0.3, post_delay: float = 0.55):
        timeout = self._job_timeout(timeout)
        r = self.bus.request(P.CONFIG_CAN_ID, payload, _match_system, timeout)
        if post_delay > 0:
            time.sleep(post_delay)  # 매뉴얼: 설정 명령 후 500 ms 이상 대기
        return None if r is None else P.decode_system_frame(r.data)

    def _system_idle_now(self, payload: bytes):
        """영점/ID 설정: 대기열에 있는 동안 제어가 시작됐을 수 있으므로 실행 시점에 다시 확인."""
        self._require_idle()
        return self._system_now(payload)

    def query_id(self) -> int | None:
        """버스의 모터 ID 조회 (모터 1대 연결 시)."""
        sr = self._run_job(lambda: self._system_now(P.encode_query_id(), timeout=0.2, post_delay=0.0))
        if sr is not None and sr.kind == "id_query":
            self.detected_id = sr.motor_id
            self.events.info(tr("ID 조회: 모터 ID = {id}", id=sr.motor_id))
            return sr.motor_id
        self.events.warn(tr("ID 조회 실패 (응답 없음)") if sr is None else tr("ID 조회 실패 ({kind})", kind=sr.kind))
        return None

    def set_zero(self, offset_deg: float | None = None) -> bool:
        self._require_idle()
        spd = self._speed_rpm
        if spd is not None and abs(spd) > 2.0:
            raise MotorNotReady(tr("모터가 회전 중입니다 ({spd:.1f} rpm). 정지 후 영점을 설정하세요.", spd=spd))
        mid = self._motor_id
        sr = self._run_job(lambda: self._system_idle_now(P.encode_set_zero(mid, offset_deg)))
        ok = sr is not None and sr.kind == "zero_ok"
        if ok:
            self.history.clear()
            if offset_deg:
                self.events.info(tr("영점 설정 성공 (오프셋 {offset}°)", offset=offset_deg))
            else:
                self.events.info(tr("영점 설정 성공"))
        elif sr is None:
            self.events.error(tr("영점 설정 실패 — 정지 상태/알람 여부 확인"))
        else:
            self.events.error(tr("영점 설정 실패 ({kind}) — 정지 상태/알람 여부 확인", kind=sr.kind))
        return ok

    def set_id(self, new_id: int) -> bool:
        self._require_idle()
        if not 1 <= new_id <= 0x7FE:
            raise ValueError(tr("ID 범위는 1~0x7FE"))
        old = self._motor_id
        sr = self._run_job(lambda: self._system_idle_now(P.encode_set_id(old, new_id)))
        ok = sr is not None and sr.kind == "set_id_ok" and sr.motor_id == new_id
        if ok:
            with self._lock:
                self._motor_id = new_id
                self._reset_link_state()
            self.events.info(tr("모터 ID 변경 성공: {old} → {new}", old=old, new=new_id))
        elif sr is None:
            self.events.error(tr("모터 ID 변경 실패 (응답 없음)"))
        else:
            self.events.error(tr("모터 ID 변경 실패 ({kind})", kind=sr.kind))
        return ok

    def reset_id(self) -> bool:
        self._require_idle()
        sr = self._run_job(lambda: self._system_idle_now(P.encode_reset_id()))
        ok = sr is not None and sr.kind == "reset_id_ok"
        if ok:
            with self._lock:
                self._motor_id = 1
                self._reset_link_state()
            self.events.info(tr("모터 ID 리셋 성공 → ID 1"))
        else:
            self.events.error(tr("모터 ID 리셋 실패 (응답 없음)"))
        return ok

    # -------------------------------------------------------------- snapshot
    def comm_stats(self) -> CommStats:
        now = time.perf_counter()
        st = self._send_times
        rate = 0.0
        if len(st) >= 2:
            span = st[-1] - st[0]
            if span > 0 and now - st[-1] < 1.0:
                rate = (len(st) - 1) / span
        recent = self._recent
        return CommStats(
            requests=self._requests,
            responses=self._responses,
            misses=self._misses,
            response_rate_recent=(sum(recent) / len(recent)) if recent else 0.0,
            rtt_avg_ms=(self._rtt_sum / self._rtt_n * 1000) if self._rtt_n else 0.0,
            rtt_max_ms=self._rtt_max * 1000,
            max_gap_ms=self._max_gap * 1000,
            send_rate_hz=rate,
            consecutive_misses=self._consec_miss,
            lost_count=self._lost_count,
            last_lost_s=self._last_lost_dur,
            last_rx_age_s=(now - self._last_rx_t) if self._last_rx_t is not None else None,
        )

    def reset_stats(self) -> None:
        self._requests = self._responses = self._misses = 0
        self._recent.clear()
        self._rtt_sum = 0.0
        self._rtt_n = 0
        self._rtt_max = 0.0
        self._max_gap = 0.0
        self._lost_count = 0
        self._last_lost_dur = 0.0
        self.bus.reset_stats()

    def snapshot(self) -> MotorSnapshot:
        now = time.perf_counter()
        with self._lock:
            cur = self._current_a
            return MotorSnapshot(
                t=now - self._t0,
                motor_id=self._motor_id,
                link=self._link,
                mode=self._mode,
                position_deg=self._pos_deg,
                speed_rpm=self._speed_rpm,
                current_a=cur,
                torque_est_nm=cur * self.kt if cur is not None else None,
                power_w=self._power_w,
                motor_temp_c=self._motor_temp,
                mos_temp_c=self._mos_temp,
                error=self._error,
                error_text=P.error_text(self._error),
                feedback_age_s=(now - self._last_fb_t) if self._last_fb_t is not None else None,
                setpoint=self._sp,
                waveform=self._wave,
                limits=self.limits,
                kt=self.kt,
                limits_synced=self.limits_synced,
                safety=self.safety,
                comm=self.comm_stats(),
                bus=self.bus.stats(),
                query_byte0=self.query_byte0,
                detected_id=self.detected_id,
            )


def _match_system(f: CanFrame) -> bool:
    return f.can_id == P.CONFIG_CAN_ID and len(f.data) >= 4 and f.data[2] == 0x01


def _match_query(mid: int, code: int):
    def match(f: CanFrame) -> bool:
        return f.can_id == mid and len(f.data) >= 2 and (f.data[0] >> 5) == 5 and f.data[1] == code

    return match
