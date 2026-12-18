"""CSV 데이터 기록: 파일명 규칙, 열 선택/순서, 고정 샘플링 주파수."""

import csv
import os
import re
import time
from datetime import datetime

import pytest

from encos.bus import Bus
from encos.motor import Link, Motor, SafetyLimits, ServoSpeed
from encos.recorder import (
    MAX_PATH_LEN,
    RECORD_FIELDS,
    CsvRecorder,
    make_record_path,
    record_filename,
)
from encos.simulator import SimMotor, SimTransport

WHEN = datetime(2026, 12, 17, 15, 30, 45)


def test_filename_format():
    assert record_filename(100, ["t", "pos_deg", "cur_A"], WHEN) == "261217_1530_100Hz_t+pos_deg+cur_A.csv"
    assert record_filename(12.5, ["spd_rpm"], WHEN) == "261217_1530_12.5Hz_spd_rpm.csv"
    assert record_filename(1000.0, ["t"], WHEN) == "261217_1530_1000Hz_t.csv"


def test_path_does_not_overwrite(tmp_path):
    p1 = make_record_path(str(tmp_path), 100, ["t", "pos_deg"], WHEN)
    assert os.path.basename(p1) == "261217_1530_100Hz_t+pos_deg.csv"
    open(p1, "w").close()
    p2 = make_record_path(str(tmp_path), 100, ["t", "pos_deg"], WHEN)
    assert os.path.basename(p2) == "261217_1530_100Hz_t+pos_deg_2.csv"
    open(p2, "w").close()
    p3 = make_record_path(str(tmp_path), 100, ["t", "pos_deg"], WHEN)
    assert os.path.basename(p3) == "261217_1530_100Hz_t+pos_deg_3.csv"


def test_long_path_is_shortened(tmp_path):
    deep = tmp_path / ("d" * 40)
    names = [f.name for f in RECORD_FIELDS]
    p = make_record_path(str(deep), 100, names, WHEN)
    assert len(p) <= MAX_PATH_LEN
    base = os.path.basename(p)
    assert base.startswith("261217_1530_100Hz_t+pos_deg+")
    assert re.search(r"\+\d+more\.csv$", base), base


@pytest.fixture
def rig():
    sim = SimTransport(SimMotor(motor_id=1))
    bus = Bus(transport=sim, reconnect_interval=0.2)
    bus.open()
    m = Motor(bus, motor_id=1, safety=SafetyLimits(max_current_a=30, max_torque_nm=60, max_speed_rpm=60))
    m.start()
    end = time.perf_counter() + 2.0
    while m.link != Link.ONLINE and time.perf_counter() < end:
        time.sleep(0.01)
    assert m.link == Link.ONLINE
    yield m
    m.close()
    bus.close()


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    return rows[0], rows[1:]


def test_record_selected_columns_in_order(rig, tmp_path):
    m = rig
    fields = ["spd_rpm", "t", "mode", "pos_ref_deg", "spd_ref_rpm", "fb_age_ms"]
    m.enable(ServoSpeed(speed_rpm=20.0, current_limit_a=10.0))
    time.sleep(0.3)
    rec = CsvRecorder(m, fields, rate_hz=100, folder=str(tmp_path))
    assert re.fullmatch(r"\d{6}_\d{4}_100Hz_spd_rpm\+t\+mode\+pos_ref_deg\+spd_ref_rpm\+fb_age_ms\.csv",
                        os.path.basename(rec.path))
    rec.start()
    time.sleep(1.0)
    rec.stop()
    m.disable()

    header, rows = read_csv(rec.path)
    assert header == fields
    assert 85 <= len(rows) <= 105, len(rows)
    assert rec.written == len(rows) == rec.samples
    col = {n: i for i, n in enumerate(header)}
    ts = [float(r[col["t"]]) for r in rows]
    dts = sorted(b - a for a, b in zip(ts, ts[1:]))
    assert dts[len(dts) // 2] == pytest.approx(0.01, abs=0.002)  # 중앙값 = 1/100 s
    assert all(r[col["mode"]] == "3" for r in rows)  # 서보 속도
    assert all(r[col["pos_ref_deg"]] == "" for r in rows)  # 해당 없는 목표값은 빈 칸
    assert all(float(r[col["spd_ref_rpm"]]) == pytest.approx(20.0) for r in rows)
    assert float(rows[-1][col["spd_rpm"]]) == pytest.approx(20.0, abs=2.0)
    assert max(float(r[col["fb_age_ms"]]) for r in rows) < 100


def test_rate_sets_row_count(rig, tmp_path):
    rec = CsvRecorder(rig, ["t", "pos_deg"], rate_hz=20, folder=str(tmp_path))
    assert "_20Hz_t+pos_deg" in rec.path
    rec.start()
    time.sleep(1.0)
    rec.stop()
    _, rows = read_csv(rec.path)
    assert 18 <= len(rows) <= 22, len(rows)


def test_invalid_settings(rig, tmp_path):
    with pytest.raises(ValueError):
        CsvRecorder(rig, [], folder=str(tmp_path))
    with pytest.raises(ValueError):
        CsvRecorder(rig, ["t", "nope"], folder=str(tmp_path))
    with pytest.raises(ValueError):
        CsvRecorder(rig, ["t", "t"], folder=str(tmp_path))
    with pytest.raises(ValueError):
        CsvRecorder(rig, ["t"], rate_hz=0, folder=str(tmp_path))
    with pytest.raises(ValueError):
        CsvRecorder(rig, ["t"], rate_hz=5000, folder=str(tmp_path))


def test_old_sp_names_still_accepted(rig, tmp_path):
    """예전 이름(sp_pos_deg 등)으로 지정해도 새 이름(pos_ref_deg 등)으로 기록된다."""
    rec = CsvRecorder(rig, ["t", "sp_pos_deg", "sp_cur_A"], rate_hz=50, folder=str(tmp_path))
    assert rec.header == ["t", "pos_ref_deg", "cur_ref_A"]
    assert "_50Hz_t+pos_ref_deg+cur_ref_A" in rec.path


def test_sampler_keeps_half_period_spacing(monkeypatch, tmp_path):
    """거의 한 주기 늦게 깨어난 직후 다음 샘플을 바로 찍어 t 가 같은 행이 생기던 문제 (1000 Hz).

    가짜 시계로 '한 번은 0.95 주기 늦게, 다음은 제때' 깨어나는 상황을 만든다.
    """
    import numpy as np

    from encos import recorder as R

    class FakeTime:
        def __init__(self):
            self.t = 0.0
            self.n = 0

        def perf_counter(self):
            return self.t

        def monotonic(self):
            return self.t

        def sleep(self, d):
            self.t += d + (0.95e-3 if self.n % 2 == 0 else 0.0)
            self.n += 1

    class FakeMotor:
        def sample(self):
            return (0.0,), 0.0

    rec = R.CsvRecorder(FakeMotor(), ["t"], 1000.0, str(tmp_path))
    monkeypatch.setattr(R, "time", FakeTime())
    rec._t0 = 0.0
    times = []

    def put(item):
        times.append(item[0])
        if len(times) >= 200:
            rec._sampling_stop.set()

    monkeypatch.setattr(rec, "_put", put)
    rec._sample_loop()
    gaps = np.diff(times)
    assert gaps.min() >= 0.5e-3 - 1e-9, gaps.min()
    assert rec.skipped > 0  # 건너뛴 만큼은 기록
