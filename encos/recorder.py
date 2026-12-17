"""데이터 기록 (CSV) 과 raw CAN 프레임 로그.

수신 스레드에서는 큐에 넣기만 하고, 파일 쓰기는 별도 스레드가 한다
(디스크 I/O 지연이 통신 스레드를 막지 않도록).
"""

from __future__ import annotations

import csv
import os
import queue
import threading
import time
from datetime import datetime

from .bus import Bus
from .framing import CanFrame


class _QueueWriter:
    def __init__(self, path: str):
        self.path = path
        self._q: queue.Queue = queue.Queue(maxsize=200_000)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.dropped = 0
        self.written = 0

    def _put(self, item) -> None:
        try:
            self._q.put_nowait(item)
        except queue.Full:
            self.dropped += 1

    def start(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=f"writer-{os.path.basename(self.path)}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    def _open(self):
        raise NotImplementedError

    def _write(self, fh, item) -> None:
        raise NotImplementedError

    def _run(self) -> None:
        with self._open() as fh:
            last_flush = time.monotonic()
            while not (self._stop.is_set() and self._q.empty()):
                try:
                    item = self._q.get(timeout=0.2)
                except queue.Empty:
                    item = None
                if item is not None:
                    self._write(fh, item)
                    self.written += 1
                if time.monotonic() - last_flush > 1.0:
                    fh.flush()
                    last_flush = time.monotonic()


class CsvRecorder(_QueueWriter):
    """Motor 피드백을 CSV 로 기록. motor.add_feedback_listener 로 연결."""

    def __init__(self, motor, path: str | None = None):
        if path is None:
            path = os.path.join("logs", f"record_{datetime.now():%Y%m%d_%H%M%S}.csv")
        super().__init__(path)
        self.motor = motor
        self._cb = self._put

    def _open(self):
        fh = open(self.path, "w", newline="", encoding="utf-8")
        csv.writer(fh).writerow(self.motor.FEEDBACK_COLUMNS)
        self._csv = csv.writer(fh)
        return fh

    def _write(self, fh, row) -> None:
        self._csv.writerow([f"{v:.6g}" if isinstance(v, float) else v for v in row])

    def start(self) -> None:
        super().start()
        self.motor.add_feedback_listener(self._cb)

    def stop(self) -> None:
        self.motor.remove_feedback_listener(self._cb)
        super().stop()


class RawFrameLogger(_QueueWriter):
    """모든 TX/RX CAN 프레임을 텍스트로 기록 (통신 문제 진단용)."""

    def __init__(self, bus: Bus, path: str | None = None):
        if path is None:
            path = os.path.join("logs", f"raw_{datetime.now():%Y%m%d_%H%M%S}.log")
        super().__init__(path)
        self.bus = bus
        self._t0 = time.perf_counter()
        self._wall0 = time.time()

    def _on_rx(self, f: CanFrame) -> None:
        self._put(("RX", f))

    def _on_tx(self, f: CanFrame) -> None:
        self._put(("TX", f))

    def _open(self):
        fh = open(self.path, "w", encoding="utf-8")
        fh.write(f"# ENCoS raw CAN log, start {datetime.fromtimestamp(self._wall0).isoformat()}\n")
        fh.write("# t_s\tdir\tid\tdlc\tdata\n")
        return fh

    def _write(self, fh, item) -> None:
        d, f = item
        fh.write(f"{f.t - self._t0:.6f}\t{d}\t{f.can_id:03X}\t{len(f.data)}\t{f.data.hex(' ').upper()}\n")

    def start(self) -> None:
        super().start()
        self.bus.add_listener(self._on_rx)
        self.bus.add_tx_listener(self._on_tx)

    def stop(self) -> None:
        self.bus.remove_listener(self._on_rx)
        self.bus.remove_tx_listener(self._on_tx)
        super().stop()
