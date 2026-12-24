"""데이터 기록 (CSV) 과 raw CAN 프레임 로그.

수신/샘플링 스레드에서는 큐에 넣기만 하고, 파일 쓰기는 별도 스레드가 한다
(디스크 I/O 지연이 통신 스레드를 막지 않도록).
"""

from __future__ import annotations

import csv
import math
import os
import queue
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Iterable

import numpy as np

from .bus import Bus
from .framing import CanFrame
from .i18n import N_, tr
from .motor import FEEDBACK_COLUMNS, MODE_CODE, ControlMode
from .protocol import RPM_PER_RAD_S


class _QueueWriter:
    def __init__(self, path: str):
        self.path = path
        self._q: queue.Queue = queue.Queue(maxsize=200_000)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.dropped = 0
        self.written = 0
        self.error: str | None = None  # 파일 쓰기 실패 메시지 (있으면 쓰기 스레드는 멈춘 것)

    def _put(self, item) -> None:
        if self.error is not None:  # 쓰기가 멈춘 뒤에는 쌓지 않는다
            self.dropped += 1
            return
        try:
            self._q.put_nowait(item)
        except queue.Full:
            self.dropped += 1

    def start(self) -> None:
        """파일을 연다 (실패하면 OSError 를 호출한 쪽에 그대로 던짐) → 쓰기 스레드 시작."""
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        fh = self._open()
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, args=(fh,), name=f"writer-{os.path.basename(self.path)}", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    def _open(self):
        raise NotImplementedError

    def _write(self, fh, item) -> None:
        raise NotImplementedError

    def _run(self, fh) -> None:
        try:
            with fh:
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
        except Exception as e:  # 디스크 가득 참, USB 메모리 분리 등: 조용히 죽지 않고 알린다
            self.error = f"{type(e).__name__}: {e}"
            while True:  # 못 쓴 샘플은 버린 것으로 센다
                try:
                    self._q.get_nowait()
                except queue.Empty:
                    break
                self.dropped += 1


# ---------------------------------------------------------------------------
# CSV 데이터 기록 (고정 샘플링 주파수)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RecordField:
    """CSV 에 저장할 수 있는 데이터 한 종류."""

    name: str  # CSV 머리글이자 파일명에 들어가는 이름
    label: str  # 화면 표시용 한국어 이름 (N_ 원문, title 에서 번역)
    unit: str
    src: str  # FEEDBACK_COLUMNS 의 열 이름, 또는 't' / 'fb_age_s'
    scale: float = 1.0
    kind: str = "float"  # float | int | time
    help: str = ""  # N_ 원문 (쓰는 곳에서 tr() 로 번역)

    @property
    def title(self) -> str:
        """화면 표시용 이름 (현재 언어로 번역, 단위 포함)."""
        u = f" [{self.unit}]" if self.unit else ""
        return f"{tr(self.label)}{u}"


RECORD_FIELDS: tuple[RecordField, ...] = (
    RecordField("t", N_("시간 (기록 시작 = 0)"), "s", "t", kind="time", help=N_("실제 샘플링 시각")),
    RecordField("pos_deg", N_("위치"), "°", "position_deg"),
    RecordField("pos_rad", N_("위치"), "rad", "position_deg", math.pi / 180.0),
    RecordField("spd_rpm", N_("속도"), "rpm", "speed_rpm"),
    RecordField("spd_rads", N_("속도"), "rad/s", "speed_rpm", 1.0 / RPM_PER_RAD_S),
    RecordField("cur_A", N_("상전류"), "A", "current_a"),
    RecordField("tq_Nm", N_("추정 토크 (전류 × Kt)"), "Nm", "torque_est_nm"),
    RecordField("pos_ref_deg", N_("목표 위치"), "°", "sp_position_deg", help=N_("해당 모드가 아니면 빈 칸")),
    RecordField("spd_ref_rpm", N_("목표 속도"), "rpm", "sp_speed_rpm", help=N_("해당 모드가 아니면 빈 칸")),
    RecordField("cur_ref_A", N_("목표 전류"), "A", "sp_current_a", help=N_("전류 모드: 목표 전류, 토크 모드: 목표 토크 ÷ Kt. 그 밖의 모드는 빈 칸")),
    RecordField("tq_ref_Nm", N_("목표 토크"), "Nm", "sp_torque_nm", help=N_("토크 모드: 목표 토크, 전류 모드: 목표 전류 × Kt. 그 밖의 모드는 빈 칸")),
    RecordField("temp_motor_C", N_("모터 온도"), "°C", "motor_temp_c"),
    RecordField("temp_mos_C", N_("MOS 온도"), "°C", "mos_temp_c"),
    RecordField(
        "mode",
        N_("제어 모드 번호"),
        "",
        "mode",
        kind="int",
        help=N_("0 비활성, 1 힘-위치, 2 서보 위치, 3 서보 속도, 4 전류, 5 토크, 6 정지 유지(HOLD)"),
    ),
    RecordField("err", N_("모터 오류 코드"), "", "error", kind="int", help=N_("0 정상, 1~7 매뉴얼 오류 코드")),
    RecordField(
        "fb_age_ms",
        N_("피드백 경과 시간"),
        "ms",
        "fb_age_s",
        1000.0,
        help=N_("그 행의 값이 몇 ms 전에 받은 피드백인지"),
    ),
)
RECORD_FIELD_BY_NAME = {f.name: f for f in RECORD_FIELDS}
DEFAULT_RECORD_FIELDS = ("t", "pos_deg", "spd_rpm", "cur_A", "pos_ref_deg", "spd_ref_rpm", "cur_ref_A")
# 예전 이름 (목표값 = setpoint 를 sp_ 로 표기하던 것) → 지금 이름. 저장된 설정/CLI 명령도 그대로 동작하도록.
RECORD_FIELD_ALIASES = {
    "sp_pos_deg": "pos_ref_deg",
    "sp_spd_rpm": "spd_ref_rpm",
    "sp_cur_A": "cur_ref_A",
    "sp_tq_Nm": "tq_ref_Nm",
}


def normalize_field_names(names: Iterable[str]) -> list[str]:
    """예전 이름을 지금 이름으로 바꾼다 (모르는 이름은 그대로 둠)."""
    return [RECORD_FIELD_ALIASES.get(n.strip(), n.strip()) for n in names]
MAX_RECORD_RATE_HZ = 1000.0
# Windows 기본 경로 길이 제한(260자) 안쪽으로
MAX_PATH_LEN = 240


def format_rate(rate_hz: float) -> str:
    return f"{float(rate_hz):g}"


def record_filename(rate_hz: float, names: Iterable[str], when: datetime | None = None) -> str:
    """YYMMDD_HHMM_<샘플링주파수>Hz_<이름1>+<이름2>+....csv"""
    when = when or datetime.now()
    return f"{when:%y%m%d_%H%M}_{format_rate(rate_hz)}Hz_{'+'.join(names)}.csv"


def make_record_path(folder: str, rate_hz: float, names: Iterable[str], when: datetime | None = None) -> str:
    """저장 경로. 같은 이름의 파일이 있으면 덮어쓰지 않고 _2, _3 ... 을 붙인다.

    경로가 너무 길면(Windows 260자 제한) 뒤쪽 이름을 줄이고 '+Nmore' 를 붙인다 (파일명은 언어와 무관하게 ASCII) (CSV 머리글에는 전부 있음).
    """
    names = list(names)
    when = when or datetime.now()
    folder = os.path.abspath(folder)
    shown = list(names)
    fname = record_filename(rate_hz, shown, when)
    while len(os.path.join(folder, fname)) > MAX_PATH_LEN - 4 and len(shown) > 1:
        shown.pop()
        rest = len(names) - len(shown)
        fname = record_filename(rate_hz, shown + [f"{rest}more"], when)
    path = os.path.join(folder, fname)
    stem, ext = os.path.splitext(path)
    k = 2
    while os.path.exists(path):
        path = f"{stem}_{k}{ext}"
        k += 1
    return path


class CsvRecorder(_QueueWriter):
    """고정 샘플링 주파수로 모터의 최신 상태를 CSV 에 기록.

    - 샘플링 스레드가 1/rate_hz 마다 motor.sample() 로 그 순간의 최신값을 읽어 큐에 넣는다.
      값은 마지막으로 받은 피드백 값이다 (피드백은 제어 주기마다 들어옴).
    - 쓰기 스레드가 고른 열만 고른 순서대로 파일에 쓴다.
    - 시간 열 t 는 실제 샘플링 시각 (기록 시작 = 0 s). 지연으로 건너뛴 샘플 수는 skipped.
    - 값이 없으면(NaN) 빈 칸으로 쓴다.
    """

    def __init__(
        self,
        motor,
        fields: Iterable[str] = DEFAULT_RECORD_FIELDS,
        rate_hz: float = 100.0,
        folder: str = "data",
        path: str | None = None,
    ):
        names = normalize_field_names(fields)
        unknown = [n for n in names if n not in RECORD_FIELD_BY_NAME]
        if unknown:
            raise ValueError(tr("알 수 없는 기록 항목: {names}", names=", ".join(unknown)))
        if not names:
            raise ValueError(tr("기록할 데이터를 하나 이상 고르세요."))
        if len(set(names)) != len(names):
            raise ValueError(tr("같은 항목이 두 번 들어 있습니다."))
        rate_hz = float(rate_hz)
        if not (0.0 < rate_hz <= MAX_RECORD_RATE_HZ):
            raise ValueError(
                tr("샘플링 주파수는 0 초과 {max_hz:g} Hz 이하여야 합니다.", max_hz=MAX_RECORD_RATE_HZ)
            )
        self.started_at = datetime.now()
        if path is None:
            path = make_record_path(folder, rate_hz, names, self.started_at)
        super().__init__(path)
        self.motor = motor
        self.fields = [RECORD_FIELD_BY_NAME[n] for n in names]
        self.rate_hz = rate_hz
        self.samples = 0
        self.skipped = 0
        self._t0: float | None = None
        self._t_end: float | None = None
        self._sampling_stop = threading.Event()
        self._sampler: threading.Thread | None = None
        self._getters = [self._make_getter(f) for f in self.fields]

    # ---------------------------------------------------------------- 열
    @staticmethod
    def _make_getter(f: RecordField):
        if f.kind == "time":
            return lambda t, row, age: f"{t:.5f}"
        if f.src == "mode":

            def get_mode(t, row, age):
                try:
                    return str(MODE_CODE[ControlMode(row[1])])
                except (ValueError, KeyError):
                    return ""

            return get_mode
        if f.src == "fb_age_s":
            scale = f.scale
            return lambda t, row, age: "" if age != age else f"{age * scale:.1f}"
        i = FEEDBACK_COLUMNS.index(f.src)
        if f.kind == "int":
            return lambda t, row, age: str(int(row[i]))
        scale = f.scale

        def get(t, row, age):
            v = row[i]
            if v is None or v != v:
                return ""
            return f"{v * scale:.7g}"

        return get

    @property
    def header(self) -> list[str]:
        return [f.name for f in self.fields]

    @property
    def elapsed_s(self) -> float:
        if self._t0 is None:
            return 0.0
        end = self._t_end if self._t_end is not None else time.perf_counter()
        return end - self._t0

    @property
    def running(self) -> bool:
        return self._sampler is not None

    # ---------------------------------------------------------------- 파일
    def _open(self):
        fh = open(self.path, "w", newline="", encoding="utf-8")
        self._csv = csv.writer(fh)
        self._csv.writerow(self.header)
        return fh

    def _write(self, fh, item) -> None:
        t, row, age = item
        self._csv.writerow([g(t, row, age) for g in self._getters])

    # ---------------------------------------------------------------- 샘플링
    def start(self) -> None:
        super().start()
        self._sampling_stop.clear()
        self._t0 = time.perf_counter()
        self._t_end = None
        self._sampler = threading.Thread(target=self._sample_loop, name="csv-sampler", daemon=True)
        self._sampler.start()

    def stop(self) -> None:
        self._sampling_stop.set()
        if self._sampler is not None:
            self._sampler.join(timeout=3.0)
            self._sampler = None
        if self._t0 is not None and self._t_end is None:
            self._t_end = time.perf_counter()
        super().stop()

    def _sample_loop(self) -> None:
        period = 1.0 / self.rate_hz
        t0 = self._t0
        k = 0
        while not self._sampling_stop.is_set():
            target = t0 + k * period
            now = time.perf_counter()
            if now < target:
                # 정지 요청에 빨리 반응하도록 최대 50 ms 씩 나눠 잔다
                time.sleep(min(target - now, 0.05))
                continue
            # 반 주기 이상 늦었으면 그 칸까지 건너뛴다 (밀린 샘플을 몰아서 쓰지 않음).
            # 거의 한 주기 늦게 깨어난 뒤 다음 샘플을 곧바로 또 찍으면 두 행의 t 가 같아질 수 있어서,
            # 샘플 간격이 항상 반 주기 이상이 되게 한다.
            behind = int((now - target) / period + 0.5)
            if behind:
                self.skipped += behind
                k += behind
            try:
                row, age = self.motor.sample()
            except Exception:
                row, age = None, math.nan
            if row is not None:
                self._put((now - t0, row, age))
                self.samples += 1
            k += 1


# ---------------------------------------------------------------------------
# CSV 읽기 (뷰어)
# ---------------------------------------------------------------------------


@dataclass
class RecordData:
    """CSV 파일 하나의 내용. data 는 (행, 열) float 배열, 빈 칸과 숫자가 아닌 칸은 NaN."""

    path: str
    names: list[str]
    data: np.ndarray
    bad_rows: int = 0  # 열 수가 맞지 않아 건너뛴 행 (기록 중 끊긴 마지막 줄 등)

    @property
    def rows(self) -> int:
        return len(self.data)

    def column(self, name: str) -> np.ndarray:
        return self.data[:, self.names.index(name)]

    @property
    def has_time(self) -> bool:
        return "t" in self.names

    @property
    def x(self) -> np.ndarray:
        """가로축: 't' 열(s)이 있으면 그 값, 없으면 행 번호."""
        return self.column("t") if self.has_time else np.arange(self.rows, dtype=float)

    @property
    def duration_s(self) -> float | None:
        if not self.has_time or self.rows < 2:
            return None
        t = self.column("t")
        return float(np.nanmax(t) - np.nanmin(t))

    @property
    def rate_hz(self) -> float | None:
        """샘플 간격의 중앙값으로 본 샘플링 주파수."""
        if not self.has_time or self.rows < 2:
            return None
        dt = np.diff(self.column("t"))
        dt = dt[np.isfinite(dt) & (dt > 0)]
        return float(1.0 / np.median(dt)) if len(dt) else None


def _num(s: str) -> float:
    if not s:
        return math.nan
    try:
        return float(s)
    except ValueError:
        return math.nan


def load_record_csv(
    path: str, progress: Callable[[float], None] | None = None, chunk_rows: int = 20_000
) -> RecordData:
    """CsvRecorder 가 쓴 CSV (또는 첫 줄이 열 이름인 숫자 CSV) 를 읽는다.

    progress 를 주면 읽는 동안 진행률(0~1)을 알린다. 행을 chunk_rows 씩 배열로 바꿔,
    큰 파일도 한 번에 오래 걸리는 계산이 없게 한다 (통합판에서 제어 스레드가 밀리지 않도록).
    """
    size = max(1, os.path.getsize(path))
    done = 0

    with open(path, newline="", encoding="utf-8-sig") as fh:

        def lines():
            nonlocal done
            for line in fh:
                done += len(line)
                yield line

        reader = csv.reader(lines())
        header = next(reader, None)
        names = [h.strip() for h in header] if header else []
        if not any(names):
            raise ValueError(tr("첫 줄에 열 이름이 없습니다 (빈 파일이거나 CSV 가 아님)."))
        n = len(names)
        chunks: list[np.ndarray] = []
        rows: list[list[float]] = []
        bad = 0
        for row in reader:
            if len(row) != n:
                if any(c.strip() for c in row):  # 빈 줄은 세지 않음
                    bad += 1
                continue
            rows.append([_num(c.strip()) for c in row])
            if len(rows) >= chunk_rows:
                chunks.append(np.array(rows, dtype=float))
                rows = []
                if progress is not None:
                    progress(min(1.0, done / size))
        if rows:
            chunks.append(np.array(rows, dtype=float))
    data = np.concatenate(chunks) if chunks else np.empty((0, n))
    if not len(data):
        raise ValueError(tr("데이터 행이 없습니다."))
    if np.isnan(data).all():
        raise ValueError(tr("숫자 데이터가 없습니다. 이 프로그램이 기록한 CSV 인지 확인하세요."))
    if progress is not None:
        progress(1.0)
    return RecordData(os.path.abspath(path), names, data, bad)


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
