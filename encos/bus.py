"""CAN 버스 (USB-CAN 모듈) 송수신.

- 포트는 Bus 가 단독 소유한다.
- 수신은 전용 RX 스레드가 처리한다. 블로킹 read → 프레임 디코드 → 대기 중인 요청 매칭 → 리스너 호출.
- 송신은 어느 스레드에서든 가능하다 (lock 으로 직렬화).
- 포트 오류가 나면 자동으로 닫고, reconnect_interval 마다 같은 포트로 재오픈을 시도한다.
- GUI(Qt)에 전혀 의존하지 않으므로 창 조작이나 그래프 렌더링이 통신을 멈추지 않는다.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field, asdict
from typing import Callable

from .framing import CanFrame, FrameDecoder, encode_frame
from .i18n import tr
from .transport import SerialTransport, Transport, TransportError, TransportWriteTimeout

log = logging.getLogger("encos")


# ---------------------------------------------------------------------------
# 이벤트 로그 (스레드 안전, GUI 가 seq 기반으로 가져감)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Event:
    seq: int
    wall_time: float
    level: str  # "INFO" | "WARN" | "ERROR"
    message: str


class EventLog:
    def __init__(self, maxlen: int = 5000):
        self._lock = threading.Lock()
        self._events: deque[Event] = deque(maxlen=maxlen)
        self._seq = 0

    def add(self, level: str, message: str) -> None:
        with self._lock:
            self._seq += 1
            ev = Event(self._seq, time.time(), level, message)
            self._events.append(ev)
        pylevel = {"INFO": logging.INFO, "WARN": logging.WARNING, "ERROR": logging.ERROR}.get(level, logging.INFO)
        log.log(pylevel, message)

    def info(self, msg: str) -> None:
        self.add("INFO", msg)

    def warn(self, msg: str) -> None:
        self.add("WARN", msg)

    def error(self, msg: str) -> None:
        self.add("ERROR", msg)

    def since(self, seq: int) -> list[Event]:
        with self._lock:
            if not self._events or self._events[-1].seq <= seq:
                return []
            return [e for e in self._events if e.seq > seq]


# ---------------------------------------------------------------------------
# 플랫폼 유틸
# ---------------------------------------------------------------------------

_timer_res_enabled = False


def enable_high_res_timer() -> None:
    """Windows 타이머 해상도를 1 ms 로 (기본 15.6 ms).

    Python 3.11+ 의 time.sleep 은 자체 고해상도 타이머를 쓰지만, Event.wait 등
    lock 타임아웃은 시스템 타이머 해상도를 따르므로 항상 설정한다.
    """
    global _timer_res_enabled
    if _timer_res_enabled or sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.WinDLL("winmm").timeBeginPeriod(1)
        _timer_res_enabled = True
    except Exception:
        pass


def tune_gil_switch_interval(interval: float = 0.001) -> None:
    """GIL 전환 간격 단축 (기본 5 ms → 1 ms).

    GUI 스레드가 파이썬 코드(그래프 렌더링 등)로 바쁠 때 통신/제어 스레드가
    GIL 을 기다리는 시간을 줄여 제어 주기 지터를 낮춘다.
    """
    if sys.getswitchinterval() > interval:
        sys.setswitchinterval(interval)


def boost_current_thread_priority() -> None:
    """통신/제어 스레드의 OS 우선순위를 높인다 (실패해도 무시)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        k32 = ctypes.WinDLL("kernel32")
        k32.SetThreadPriority(k32.GetCurrentThread(), 2)  # THREAD_PRIORITY_HIGHEST
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Bus
# ---------------------------------------------------------------------------


@dataclass
class BusStats:
    tx_frames: int = 0
    rx_frames: int = 0
    tx_bytes: int = 0
    rx_bytes: int = 0
    tx_dropped: int = 0  # 포트 닫힘 상태에서 송신 시도
    write_timeouts: int = 0
    port_errors: int = 0
    reconnects: int = 0
    checksum_errors: int = 0
    length_errors: int = 0
    resync_bytes: int = 0
    listener_errors: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


class _Waiter:
    __slots__ = ("match", "count", "frames", "event")

    def __init__(self, match: Callable[[CanFrame], bool], count: int):
        self.match = match
        self.count = count
        self.frames: list[CanFrame] = []
        self.event = threading.Event()


class Bus:
    def __init__(
        self,
        port: str | None = None,
        baudrate: int = 115200,
        transport: Transport | None = None,
        auto_reconnect: bool = True,
        reconnect_interval: float = 1.0,
        events: EventLog | None = None,
    ):
        if transport is None:
            if port is None:
                raise ValueError("port or transport required")
            transport = SerialTransport(port, baudrate)
        self.transport = transport
        self.auto_reconnect = auto_reconnect
        self.reconnect_interval = reconnect_interval
        self.events = events or EventLog()

        self._decoder = FrameDecoder()
        self._stats = BusStats()
        self._tx_lock = threading.RLock()
        self._wlock = threading.Lock()
        self._waiters: list[_Waiter] = []
        self._listeners: list[Callable[[CanFrame], None]] = []
        self._tx_listeners: list[Callable[[CanFrame], None]] = []
        self._close_hooks: list[Callable[[], None]] = []  # close() 가 포트를 닫기 전에 호출 (Motor 정리)
        self._stop = threading.Event()
        self._rx_thread: threading.Thread | None = None
        self._running = False
        self._last_reopen_try = 0.0
        self._port_down_since: float | None = None
        # 포트 세대 번호: 포트 오류로 닫힐 때마다 1 증가 (통계 초기화와 무관).
        # Motor 는 '이번 세대에 받은 응답'이 있어야 정상 통신으로 본다 (아주 짧은 끊김도 놓치지 않게).
        self.port_epoch = 0
        self.last_rx_time: float = 0.0
        self.last_tx_time: float = 0.0

    # -- lifecycle ---------------------------------------------------------
    def open(self) -> None:
        if self._running:
            return
        enable_high_res_timer()
        tune_gil_switch_interval()
        self.transport.open()  # 최초 오픈 실패는 호출자에게 예외로 전달
        self._decoder.reset()
        self._stop.clear()
        self._running = True
        self._rx_thread = threading.Thread(target=self._rx_loop, name="encos-rx", daemon=True)
        self._rx_thread.start()
        self.events.info(tr("포트 열림: {desc}", desc=self.transport.description))

    def close(self) -> None:
        if not self._running:
            return
        # 이 버스를 쓰는 Motor 를 먼저 정리한다 (제어 루프 정지 후 0 A).
        # Motor.close() 없이 'with Bus(...)' 를 빠져나가도 해제 명령이 나가게 하기 위함.
        for fn in list(self._close_hooks):
            try:
                fn()
            except Exception as e:
                self.events.error(tr("포트 닫기 전 정리 중 예외: {err}", err=repr(e)))
        self._running = False
        self._stop.set()
        with self._tx_lock:
            self.transport.close()
        t = self._rx_thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=1.0)
        self._rx_thread = None
        with self._wlock:
            for w in self._waiters:
                w.event.set()
            self._waiters.clear()
        self.events.info(tr("포트 닫힘"))

    def __enter__(self) -> "Bus":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @property
    def running(self) -> bool:
        return self._running

    @property
    def port_open(self) -> bool:
        return self._running and self.transport.is_open

    # -- listeners -----------------------------------------------------------
    def add_listener(self, fn: Callable[[CanFrame], None]) -> None:
        self._listeners = self._listeners + [fn]

    # 제거는 == 로 비교한다. 바운드 메서드(obj.method)는 꺼낼 때마다 새 객체라 'is' 로는 영영 안 지워진다.
    def remove_listener(self, fn: Callable[[CanFrame], None]) -> None:
        self._listeners = [f for f in self._listeners if f != fn]

    def add_tx_listener(self, fn: Callable[[CanFrame], None]) -> None:
        self._tx_listeners = self._tx_listeners + [fn]

    def remove_tx_listener(self, fn: Callable[[CanFrame], None]) -> None:
        self._tx_listeners = [f for f in self._tx_listeners if f != fn]

    def add_close_hook(self, fn: Callable[[], None]) -> None:
        self._close_hooks = self._close_hooks + [fn]

    def remove_close_hook(self, fn: Callable[[], None]) -> None:
        self._close_hooks = [f for f in self._close_hooks if f != fn]

    # -- TX ----------------------------------------------------------------
    def send(self, can_id: int, data: bytes) -> bool:
        frame = encode_frame(can_id, data)
        with self._tx_lock:
            if not self.port_open:
                self._stats.tx_dropped += 1
                return False
            try:
                self.transport.write(frame)
            except TransportWriteTimeout:
                self._stats.write_timeouts += 1
                return False
            except Exception as e:  # TransportError 등
                self._on_port_error(e)
                return False
            now = time.perf_counter()
            self.last_tx_time = now
            self._stats.tx_frames += 1
            self._stats.tx_bytes += len(frame)
        if self._tx_listeners:
            cf = CanFrame(can_id, bytes(data), now)
            for fn in self._tx_listeners:
                try:
                    fn(cf)
                except Exception:
                    self._stats.listener_errors += 1
        return True

    def request(
        self,
        can_id: int,
        data: bytes,
        match: Callable[[CanFrame], bool],
        timeout: float = 0.02,
        count: int = 1,
    ):
        """송신 후 match 를 만족하는 응답을 기다린다.

        count == 1: CanFrame 또는 None 반환. count > 1: 받은 프레임 리스트(부분일 수 있음).
        """
        w = _Waiter(match, count)
        with self._wlock:
            self._waiters.append(w)
        try:
            if not self.send(can_id, data):
                return None if count == 1 else []
            w.event.wait(timeout)
        finally:
            with self._wlock:
                try:
                    self._waiters.remove(w)
                except ValueError:
                    pass
        if count == 1:
            return w.frames[0] if w.frames else None
        return list(w.frames)

    # -- RX ----------------------------------------------------------------
    def _rx_loop(self) -> None:
        boost_current_thread_priority()
        while not self._stop.is_set():
            if not self.transport.is_open:
                self._try_reopen()
                self._stop.wait(0.05)
                continue
            try:
                chunk = self.transport.read()
            except Exception as e:
                if self._stop.is_set():
                    break
                self._on_port_error(e)
                continue
            if not chunk:
                continue
            t = time.perf_counter()
            self._stats.rx_bytes += len(chunk)
            try:
                frames = self._decoder.feed(chunk, t)
            except Exception as e:  # 방어용
                self.events.error(tr("프레임 디코드 예외: {err}", err=repr(e)))
                self._decoder.reset()
                continue
            ds = self._decoder.stats
            self._stats.checksum_errors = ds.checksum_errors
            self._stats.length_errors = ds.length_errors + ds.id_errors
            self._stats.resync_bytes = ds.resync_bytes
            for f in frames:
                self._dispatch(f)

    def _dispatch(self, f: CanFrame) -> None:
        self._stats.rx_frames += 1
        self.last_rx_time = f.t
        if self._waiters:
            with self._wlock:
                for w in self._waiters:
                    try:
                        ok = w.match(f)
                    except Exception:
                        ok = False
                    if ok:
                        w.frames.append(f)
                        if len(w.frames) >= w.count:
                            w.event.set()
                        break
        for fn in self._listeners:
            try:
                fn(f)
            except Exception as e:
                self._stats.listener_errors += 1
                if self._stats.listener_errors <= 5:
                    self.events.error(tr("수신 리스너 예외: {err}", err=repr(e)))

    def _on_port_error(self, e: Exception) -> None:
        if not self._running:
            return
        with self._tx_lock:
            if not self.transport.is_open and self._port_down_since is not None:
                return
            self._stats.port_errors += 1
            self.port_epoch += 1
            self._port_down_since = time.perf_counter()
            try:
                self.transport.close()
            except Exception:
                pass
        self._decoder.reset()
        if self.auto_reconnect:
            self.events.error(tr("시리얼 포트 오류: {err}. 자동 재연결 시도", err=e))
        else:
            self.events.error(tr("시리얼 포트 오류: {err}. 재연결 필요", err=e))

    def _try_reopen(self) -> None:
        if not self.auto_reconnect or not self._running:
            return
        now = time.perf_counter()
        if now - self._last_reopen_try < self.reconnect_interval:
            return
        self._last_reopen_try = now
        with self._tx_lock:
            if not self._running:  # 그사이 close() 됨: 다시 열면 포트 핸들이 남는다
                return
            try:
                self.transport.open()
            except Exception:
                return
        self._decoder.reset()
        self._stats.reconnects += 1
        down = now - self._port_down_since if self._port_down_since else 0.0
        self._port_down_since = None
        self.events.warn(tr("시리얼 포트 재연결 성공 ({down:.1f}s 끊김)", down=down))

    # -- stats ---------------------------------------------------------------
    def stats(self) -> BusStats:
        return BusStats(**self._stats.as_dict())

    def reset_stats(self) -> None:
        self._stats = BusStats()
        self._decoder.stats = type(self._decoder.stats)()
