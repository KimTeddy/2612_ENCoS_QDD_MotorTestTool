"""CSV 뷰어: 파일 읽기(load_record_csv), 뷰어 패널, 메인 창의 통합/분리 모드, 단독 실행."""

import math
import os
import subprocess
import sys
import time

import numpy as np
import pytest

from encos.bus import Bus
from encos.motor import Link, Motor, SafetyLimits, ServoSpeed
from encos.recorder import CsvRecorder, load_record_csv
from encos.simulator import SimMotor, SimTransport

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write(path, text, encoding="utf-8"):
    with open(path, "w", newline="", encoding=encoding) as fh:
        fh.write(text)
    return str(path)


def sample_csv(tmp_path, rows=200, rate=100.0):
    """t, pos_deg, spd_rpm, cur_A, pos_ref_deg, spd_ref_rpm (서보 속도 모드처럼 목표 위치는 빈 칸)."""
    lines = ["t,pos_deg,spd_rpm,cur_A,pos_ref_deg,spd_ref_rpm"]
    for i in range(rows):
        t = i / rate
        lines.append(f"{t:.5f},{30 * t:.4f},{5 + 0.1 * math.sin(i):.4f},{1.3:.3f},,5")
    return write(tmp_path / "261224_1200_100Hz_t+pos_deg+spd_rpm+cur_A+pos_ref_deg+spd_ref_rpm.csv", "\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
# 파일 읽기


def test_load_basic(tmp_path):
    d = load_record_csv(sample_csv(tmp_path))
    assert d.names == ["t", "pos_deg", "spd_rpm", "cur_A", "pos_ref_deg", "spd_ref_rpm"]
    assert d.rows == 200 and d.bad_rows == 0
    assert np.isnan(d.column("pos_ref_deg")).all()  # 빈 칸 = NaN
    assert d.column("spd_ref_rpm")[0] == 5.0
    assert d.rate_hz == pytest.approx(100.0, rel=1e-3)
    assert d.duration_s == pytest.approx(1.99, abs=1e-6)
    assert np.array_equal(d.x, d.column("t"))


def test_load_skips_truncated_last_row_and_bom(tmp_path):
    # Excel 로 저장한 파일의 BOM, 기록 중 끊겨 잘린 마지막 줄, 빈 줄
    p = write(tmp_path / "a.csv", "t,cur_A\n0.0,1\n0.01,2\n\n0.02\n", encoding="utf-8-sig")
    d = load_record_csv(p)
    assert d.names == ["t", "cur_A"]
    assert d.rows == 2 and d.bad_rows == 1


def test_load_without_time_column_uses_row_index(tmp_path):
    d = load_record_csv(write(tmp_path / "b.csv", "a,b\n1,2\n3,4\n5,6\n"))
    assert not d.has_time and d.rate_hz is None and d.duration_s is None
    assert list(d.x) == [0.0, 1.0, 2.0]


@pytest.mark.parametrize("text", ["", "t,pos_deg\n", "name,comment\nabc,def\n"])
def test_load_rejects_files_without_numbers(tmp_path, text):
    with pytest.raises(ValueError):
        load_record_csv(write(tmp_path / "bad.csv", text))


def test_load_reports_progress_in_chunks(tmp_path):
    seen = []
    d = load_record_csv(sample_csv(tmp_path, rows=1000), progress=seen.append, chunk_rows=100)
    assert d.rows == 1000
    assert len(seen) >= 10 and seen[-1] == 1.0
    assert seen == sorted(seen)


def test_load_file_written_by_recorder(tmp_path):
    sim = SimTransport(SimMotor(motor_id=1))
    bus = Bus(transport=sim, reconnect_interval=0.2)
    bus.open()
    m = Motor(bus, motor_id=1, safety=SafetyLimits(max_current_a=30, max_torque_nm=60, max_speed_rpm=60))
    m.start()
    try:
        end = time.perf_counter() + 2.0
        while m.link != Link.ONLINE and time.perf_counter() < end:
            time.sleep(0.01)
        m.enable(ServoSpeed(10.0, 5.0))
        rec = CsvRecorder(m, ["t", "pos_deg", "spd_rpm", "spd_ref_rpm", "mode"], rate_hz=100, folder=str(tmp_path))
        rec.start()
        time.sleep(0.6)
        rec.stop()
    finally:
        m.close()
        bus.close()
    d = load_record_csv(rec.path)
    assert d.names == ["t", "pos_deg", "spd_rpm", "spd_ref_rpm", "mode"]
    assert d.rows == rec.written > 30
    assert np.nanmax(d.column("spd_ref_rpm")) == pytest.approx(10.0)
    assert set(np.unique(d.column("mode"))) <= {0.0, 3.0}


# ---------------------------------------------------------------------------
# 뷰어 화면


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if sys.platform == "win32":
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _wait_until(pred, ms=3000):
    from PySide6.QtTest import QTest

    for _ in range(ms // 10):
        if pred():
            return True
        QTest.qWait(10)
    return pred()


def test_panel_shows_measured_columns_with_setpoints(qapp, tmp_path):
    from encos_gui.panels.viewer import ViewerPanel

    p = ViewerPanel()
    p.resize(1000, 700)
    p.show()
    p.set_data(load_record_csv(sample_csv(tmp_path)))
    # 목표값 열(pos_ref_deg, spd_ref_rpm)은 따로 그래프를 만들지 않고 측정값 그래프에 겹친다
    assert [sl.name for sl in p.visible_slots] == ["pos_deg", "spd_rpm", "cur_A"]
    pos, spd, cur = p.visible_slots
    assert len(spd.ref_curve.getData()[0]) == 200 and spd.legend.isVisible()
    assert pos.ref_curve.getData()[0] is None or len(pos.ref_curve.getData()[0]) == 0  # 목표 위치가 전부 빈 칸
    assert not cur.legend.isVisible()  # cur_ref_A 열이 없음
    _wait_until(lambda: p.stats_text(1) != "", 1000)
    assert "4.9" in p.stats_text(1) and "5.1" in p.stats_text(1) and "rpm" in p.stats_text(1)
    p.show_cursor(1.0)
    assert spd.cursor.isVisible() and spd.cursor.value() == pytest.approx(1.0)
    assert spd.cursor_label.text().startswith("1.000 s:")
    p.show_ref.setChecked(False)
    assert len(spd.ref_curve.getData()[0] if spd.ref_curve.getData()[0] is not None else []) == 0
    p.count.setCurrentIndex(3)  # 그래프 4개 → 남은 열(목표 위치)도 고를 수 있음
    assert len(p.visible_slots) == 4 and p.visible_slots[3].name == "pos_ref_deg"
    p.close()


def test_panel_loads_in_background_and_keeps_state(qapp, tmp_path):
    from encos_gui.panels.viewer import ViewerPanel

    path = sample_csv(tmp_path, rows=5000)
    p = ViewerPanel()
    p.show()
    got = []
    p.fileLoaded.connect(got.append)
    assert p.load(path)
    assert not p.load(path)  # 읽는 중에는 다시 못 연다
    assert _wait_until(lambda: p.data is not None)
    assert got == [os.path.abspath(path)] and not p.loading
    p.slots[0].plot.setXRange(10, 20, padding=0)
    q = ViewerPanel()  # 언어를 바꿀 때처럼 상태를 넘겨받기
    q.show()
    q.take_state_from(p)
    assert q.data is p.data
    x0, x1 = q.slots[0].vb.viewRange()[0]
    assert x0 == pytest.approx(10, abs=0.01) and x1 == pytest.approx(20, abs=0.01)
    p.close()
    q.close()


@pytest.fixture
def window(qapp):
    from encos_gui.controller import MotorController
    from encos_gui.main_window import MainWindow

    made = []

    def make(viewer):
        ctl = MotorController()
        win = MainWindow(ctl, restore=False, viewer=viewer)  # 저장된 설정을 읽지 않음
        win.persist_settings = False
        made.append((ctl, win))
        return ctl, win

    yield make
    for ctl, win in made:
        ctl.disconnect_motor()
        win.close()
        ctl.shutdown()
    _wait_until(lambda: False, 30)


def test_viewer_tab_only_in_integrated_mode(window):
    _, integrated = window("tab")
    _, separate = window("external")
    tabs = lambda w: [w.tabs.tabText(i) for i in range(w.tabs.count())]  # noqa: E731
    assert integrated.viewer is not None and tabs(integrated)[-1] == "데이터 보기"
    assert separate.viewer is None and "데이터 보기" not in tabs(separate)


def test_record_then_open_in_viewer_tab(window, tmp_path):
    from encos_gui.controller import SIM_PORT

    ctl, win = window("tab")
    win.record.set_dir(str(tmp_path))
    win.show()
    assert not win.record.btn_view.isEnabled()  # 아직 기록한 파일이 없음
    win.conn.select_port(SIM_PORT)
    win.conn._toggle()
    assert _wait_until(lambda: ctl.motor is not None and ctl.motor.link == Link.ONLINE)
    win.record.toggle()  # 기록 시작
    _wait_until(lambda: False, 500)
    win.record.toggle()  # 기록 정지
    assert ctl.last_csv_path and os.path.exists(ctl.last_csv_path)
    assert win.record.btn_view.isEnabled()
    win.record.btn_view.click()
    assert win.tabs.currentWidget() is win.viewer
    assert _wait_until(lambda: win.viewer.data is not None)
    assert win.viewer.data.path == os.path.abspath(ctl.last_csv_path)
    assert win.viewer.data.names == list(ctl.record_fields)


def test_standalone_viewer_opens_file_and_quits(tmp_path):
    path = sample_csv(tmp_path)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    if sys.platform == "win32":
        env.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    cmd = [sys.executable, "-m", "encos_gui.viewer_app", path, "--quit-after", "1.5", "--lang", "en"]
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr.decode(errors="replace")[-2000:]
    bad = write(tmp_path / "bad.csv", "x\nabc\n")
    r = subprocess.run(cmd[:3] + [bad] + cmd[4:], cwd=ROOT, env=env, capture_output=True, timeout=60)
    assert r.returncode == 2  # 열지 못하면 확인 창 없이 2 로 끝남
