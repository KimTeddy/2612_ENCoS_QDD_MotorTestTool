"""시뮬레이터 기반 통합 테스트: 통신 안정성 / 장애 복구 / 제어 동작."""

import math
import threading
import time

import pytest

from encos import protocol as P
from encos.bus import Bus
from encos.motor import (
    ControlMode,
    Current,
    ForcePosition,
    Link,
    Motor,
    MotorNotReady,
    SafetyLimits,
    ServoPosition,
    ServoSpeed,
    Torque,
    Waveform,
)
from encos.simulator import SimMotor, SimTransport


def wait_until(pred, timeout=3.0, step=0.01):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if pred():
            return True
        time.sleep(step)
    return pred()


@pytest.fixture
def rig():
    sim = SimTransport(SimMotor(motor_id=1))
    bus = Bus(transport=sim, reconnect_interval=0.2)
    bus.open()
    m = Motor(bus, motor_id=1, safety=SafetyLimits(max_current_a=30, max_torque_nm=60, max_speed_rpm=60))
    m.start()
    assert wait_until(lambda: m.link == Link.ONLINE, 2.0), m.link
    yield sim, bus, m
    m.close()
    bus.close()


def test_online_sync_and_query(rig):
    sim, bus, m = rig
    res = m.sync_limits()
    assert res.missing == []
    assert m.limits.kd_max == 50 and m.limits.tor_max == 320 and m.limits.cur_max == 220
    assert m.kt == pytest.approx(2.5)
    allq = m.query_all()
    assert allq[P.QueryCode.CAN_TIMEOUT].value == 500
    assert allq[P.QueryCode.VERSION].value == {"hw": (1, 2, 0), "sw": (2, 5, 1)}
    assert allq[P.QueryCode.MCU_UUID].value == bytes(range(0x10, 0x1C)).hex().upper()


def test_servo_position_moves_and_disable(rig):
    sim, bus, m = rig
    m.enable(ServoPosition(pos_deg=90.0, speed_rpm=40.0, current_limit_a=20.0))
    assert wait_until(lambda: abs((m.snapshot().position_deg or 0) - 90.0) < 1.0, 5.0), m.snapshot().position_deg
    assert m.mode == ControlMode.SERVO_POSITION
    m.disable()
    assert wait_until(lambda: sim.motor.cmd is not None and sim.motor.cmd.get("ctrl") == 0 and sim.motor.cmd["value"] == 0, 1.0)
    assert m.mode == ControlMode.IDLE


def test_force_position_tracks(rig):
    sim, bus, m = rig
    m.sync_limits()
    m.enable(ForcePosition(kp=50.0, kd=5.0, pos_rad=math.radians(30)))
    assert wait_until(lambda: abs((m.snapshot().position_deg or 0) - 30.0) < 2.0, 5.0), m.snapshot().position_deg
    m.disable()


def test_keepalive_unaffected_by_busy_main_thread(rig):
    """GUI 스레드가 바쁘거나 멈춰도 제어 명령 간격이 유지되는지 (MotorTool 끊김 원인 대응)."""
    sim, bus, m = rig
    m.enable(ServoSpeed(speed_rpm=10.0, current_limit_a=10.0))
    time.sleep(0.2)
    t_start = time.perf_counter()
    x = 0
    while time.perf_counter() - t_start < 1.5:  # 순수 파이썬 CPU 점유 (GIL 경쟁)
        x += 1
    t_end = time.perf_counter()
    times = [t for (t, cid, mode) in list(sim.command_log) if t_start <= t <= t_end and mode == P.Mode.SERVO_SPEED]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert len(times) > 100, len(times)
    assert max(gaps) < 0.05, max(gaps)
    assert m.link == Link.ONLINE and m.mode == ControlMode.SERVO_SPEED
    m.disable()


def test_lost_then_recover_without_auto_resume(rig):
    sim, bus, m = rig
    m.enable(ServoSpeed(speed_rpm=20.0, current_limit_a=10.0))
    time.sleep(0.2)
    sim.drop_responses(1.0)
    assert wait_until(lambda: m.link == Link.LOST, 1.0)
    assert wait_until(lambda: m.mode == ControlMode.IDLE, 0.5)
    assert wait_until(lambda: m.link == Link.ONLINE, 2.0)
    assert m.mode == ControlMode.IDLE  # 자동 재개 금지
    st = m.snapshot().comm
    assert st.lost_count == 1 and st.last_lost_s > 0.5


def test_port_error_auto_reconnect(rig):
    sim, bus, m = rig
    sim.unplug()
    assert wait_until(lambda: bus.stats().port_errors >= 1, 1.0)
    assert wait_until(lambda: bus.stats().reconnects >= 1, 2.0)
    assert wait_until(lambda: m.link == Link.ONLINE, 2.0), m.link


def test_noise_tolerance(rig):
    sim, bus, m = rig
    sim.noise_probability = 0.3
    m.reset_stats()
    m.enable(ServoSpeed(speed_rpm=10.0, current_limit_a=10.0))
    time.sleep(1.0)
    snap = m.snapshot()
    assert snap.comm.response_rate_recent > 0.95, snap.comm
    assert snap.bus.resync_bytes > 0
    assert m.link == Link.ONLINE
    m.disable()


def test_fault_triggers_hold(rig):
    sim, bus, m = rig
    m.enable(Current(current_a=2.0))
    time.sleep(0.1)
    sim.motor.error = 1
    assert wait_until(lambda: m.mode == ControlMode.HOLD, 0.5), m.mode
    assert m.snapshot().error == 1
    sim.motor.error = 0
    m.disable()


def test_set_zero_and_set_id(rig):
    sim, bus, m = rig
    sim.motor.pos_rad = math.radians(45)
    assert wait_until(lambda: abs((m.snapshot().position_deg or 0) - 45) < 0.5, 1.0)
    assert m.set_zero()
    assert wait_until(lambda: m.snapshot().position_deg is not None and abs(m.snapshot().position_deg) < 0.5, 1.0)
    assert m.set_id(3)
    assert m.motor_id == 3 and sim.motor.motor_id == 3
    assert wait_until(lambda: m.link == Link.ONLINE, 2.0)
    assert m.reset_id()
    assert m.motor_id == 1
    assert wait_until(lambda: m.link == Link.ONLINE, 2.0)


def test_guards(rig):
    sim, bus, m = rig
    with pytest.raises(ValueError):
        m.set_can_timeout(0)
    m.enable(ServoSpeed(speed_rpm=5.0))
    with pytest.raises(MotorNotReady):
        m.set_zero()
    m.disable()
    # 소프트 리밋 clamp: 전류 30 A 제한
    m.enable(Current(current_a=500.0))
    assert wait_until(lambda: sim.motor.cmd is not None and sim.motor.cmd.get("ctrl") == 0 and sim.motor.cmd["value"] == 30.0, 0.5)
    m.disable()


def test_query_prefix_autodetect():
    sim = SimTransport(SimMotor(motor_id=1, accept_query_byte0=(0xE0,)))
    bus = Bus(transport=sim)
    bus.open()
    m = Motor(bus, motor_id=1)
    m.start()
    try:
        assert wait_until(lambda: m.link == Link.ONLINE, 3.0)
        assert m.query_byte0 == 0xE0
    finally:
        m.close()
        bus.close()


@pytest.mark.parametrize("reply_byte0", [0xC1, 0xC0])
def test_set_acceleration_finds_reply_format(reply_byte0):
    """매뉴얼 9.2.1: 필드 표는 C1(응답 상태 1), 예제는 C0. 어느 펌웨어든 설정되고, 응답한 형식을 기억한다."""
    sim = SimTransport(SimMotor(motor_id=1, accel_reply_byte0=(reply_byte0,)))
    sent = []
    handle = sim.motor.handle

    def spy(can_id, data, now):
        if can_id == 1 and len(data) >= 2 and data[0] >> 5 == P.Mode.CONFIG and data[1] == P.ConfigCode.ACCELERATION:
            sent.append(data[0])
        return handle(can_id, data, now)

    sim.motor.handle = spy
    bus = Bus(transport=sim)
    bus.open()
    m = Motor(bus, motor_id=1)
    m.start()
    try:
        assert wait_until(lambda: m.link == Link.ONLINE, 2.0)
        res = m.set_acceleration(12.5)
        assert isinstance(res, P.ConfigResult) and res.success and res.values == (1250,)
        assert sim.motor.accel == pytest.approx(12.5)
        assert sent == ([0xC1] if reply_byte0 == 0xC1 else [0xC1, 0xC0])
        sent.clear()
        assert m.set_acceleration(15.0).success
        assert sent == [reply_byte0]  # 두 번째부터는 응답한 형식으로 바로
        assert sim.motor.accel == pytest.approx(15.0)
    finally:
        m.close()
        bus.close()


def test_set_acceleration_no_reply_is_reported():
    sim = SimTransport(SimMotor(motor_id=1, accel_reply_byte0=()))
    bus = Bus(transport=sim)
    bus.open()
    m = Motor(bus, motor_id=1)
    m.start()
    try:
        assert wait_until(lambda: m.link == Link.ONLINE, 2.0)
        assert m.set_acceleration(10.0) is None
        assert any("응답 없음" in e.message for e in m.events.since(0))
        assert sim.motor.accel == pytest.approx(20.0)  # 변경되지 않음
    finally:
        m.close()
        bus.close()


def test_wrong_id_is_detected():
    sim = SimTransport(SimMotor(motor_id=5))
    bus = Bus(transport=sim)
    bus.open()
    m = Motor(bus, motor_id=1)
    m.start()
    try:
        assert wait_until(lambda: m.detected_id == 5, 4.0)
        assert m.link == Link.CONNECTING
        m.motor_id = 5
        assert wait_until(lambda: m.link == Link.ONLINE, 2.0)
    finally:
        m.close()
        bus.close()


def test_queries_during_control_do_not_starve_keepalive(rig):
    """제어 중 조회(미지원 코드 포함)가 제어 명령을 오래 막지 않는지 (500 ms 타임아웃 방지)."""
    sim, bus, m = rig
    m.enable(ServoSpeed(speed_rpm=5.0))
    time.sleep(0.2)
    t0 = time.perf_counter()
    res = m.query_all(codes=(1, 2, 36, 99, 98, 97, 96, 95, 3, 31))  # 99~95 는 시뮬레이터가 응답하지 않음
    t1 = time.perf_counter()
    assert res[31].value == 500 and res[99] is None
    times = [t for (t, cid, mode) in list(sim.command_log) if t0 <= t <= t1 and mode == P.Mode.SERVO_SPEED]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert max(gaps) < 0.06, max(gaps)
    assert m.link == Link.ONLINE and m.mode == ControlMode.SERVO_SPEED
    m.disable()


def test_send_rate(rig):
    sim, bus, m = rig
    m.rate_hz = 200
    m.enable(ServoSpeed(speed_rpm=0.0))
    time.sleep(1.0)
    c = m.snapshot().comm
    assert c.send_rate_hz > 150, c
    assert c.max_gap_ms < 30, c
    m.disable()


# --- 리뷰(2026-12-17)에서 찾은 문제의 회귀 테스트 ------------------------------------


def _cmd(sim) -> dict:
    return sim.motor.cmd or {}


def _ctrl_times(sim, t0, t1, mode):
    return [t for (t, cid, md) in list(sim.command_log) if t0 <= t <= t1 and md == mode]


def test_query_all_interleaves_with_control_at_low_rate(rig):
    """연속 조회 중에도 제어 명령이 작업과 번갈아 나간다 (예전: 50 Hz 에서 400 ms 넘게 공백)."""
    sim, bus, m = rig
    m.rate_hz = 50
    m.enable(ServoSpeed(speed_rpm=5.0))
    time.sleep(0.2)
    t0 = time.perf_counter()
    m.query_all()
    t1 = time.perf_counter()
    times = _ctrl_times(sim, t0, t1, P.Mode.SERVO_SPEED)
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert len(times) >= 10, times
    assert max(gaps) < 0.15, max(gaps)
    m.disable()


def test_estop_not_delayed_by_queued_jobs(rig):
    sim, bus, m = rig
    m.rate_hz = 50
    m.enable(ServoSpeed(speed_rpm=20.0))
    time.sleep(0.2)
    th = threading.Thread(target=m.query_all, daemon=True)
    th.start()
    time.sleep(0.1)
    t0 = time.perf_counter()
    m.estop("test")
    assert wait_until(lambda: _cmd(sim).get("speed_rpm") == 0.0, 0.15), sim.motor.cmd
    assert time.perf_counter() - t0 < 0.15
    th.join(5.0)
    m.disable()


def test_close_right_after_disable_ends_with_zero_current(rig):
    """disable() 직후 close(): 아직 안 나간 0 A 명령이 사라지지 않는다."""
    sim, bus, m = rig
    m.enable(ServoSpeed(speed_rpm=30.0))
    assert wait_until(lambda: _cmd(sim).get("speed_rpm") == 30.0, 0.5)
    m.disable()
    m.close()
    assert _cmd(sim).get("ctrl") == 0 and _cmd(sim).get("value") == 0.0, sim.motor.cmd


def test_bus_close_releases_motor_without_motor_close():
    """PLAN 3.2 예제처럼 Motor.close() 없이 'with Bus(...)' 를 빠져나가도 0 A 로 끝난다."""
    sim = SimTransport(SimMotor(motor_id=1))
    with Bus(transport=sim) as bus:
        m = Motor(bus, motor_id=1)
        m.start()
        assert wait_until(lambda: m.link == Link.ONLINE, 2.0)
        m.enable(ServoSpeed(speed_rpm=30.0))
        assert wait_until(lambda: _cmd(sim).get("speed_rpm") == 30.0, 0.5)
        m.disable()
    assert _cmd(sim).get("ctrl") == 0 and _cmd(sim).get("value") == 0.0, sim.motor.cmd
    assert not m.running


def test_enable_refused_while_motor_error(rig):
    """오류가 남아 있을 때 시작하면 fault_action 이 걸리지 않고 오류 해제 후 그대로 돌던 문제."""
    sim, bus, m = rig
    sim.motor.error = 1
    assert wait_until(lambda: m.snapshot().error == 1, 1.0)
    with pytest.raises(MotorNotReady):
        m.enable(Current(current_a=8.0))
    sim.motor.error = 0
    assert wait_until(lambda: m.snapshot().error == 0, 1.0)
    time.sleep(0.1)
    assert m.mode == ControlMode.IDLE


def test_waveform_cleared_on_mode_switch(rig):
    """서보 위치용 ±30° 파형이 전류 모드로 바꾼 뒤 ±30 A 로 더해지던 문제."""
    sim, bus, m = rig
    m.enable(ServoPosition(pos_deg=0.0, speed_rpm=10.0, current_limit_a=5.0))
    m.set_waveform(Waveform("square", 30.0, 1.0))
    time.sleep(0.1)
    m.enable(Current(current_a=0.0))
    assert m.snapshot().waveform is None
    time.sleep(0.1)
    assert _cmd(sim).get("ctrl") == 0 and _cmd(sim).get("value") == 0.0, sim.motor.cmd
    m.disable()


@pytest.mark.parametrize(
    "sp",
    [
        ServoPosition(pos_deg=math.nan),
        ForcePosition(pos_rad=math.nan),
        ServoSpeed(speed_rpm=math.inf),
        Current(current_a=math.nan),
        Torque(torque_nm=-math.inf),
    ],
)
def test_non_finite_setpoint_rejected(rig, sp):
    sim, bus, m = rig
    with pytest.raises(ValueError):
        m.enable(sp)
    assert m.mode == ControlMode.IDLE
    with pytest.raises(ValueError):
        m.set_waveform(Waveform("sine", math.nan, 1.0))


def test_can_timeout_fraction_rejected(rig):
    sim, bus, m = rig
    with pytest.raises(ValueError):
        m.set_can_timeout(0.4)  # int() 로 0 이 되어 보호가 꺼지던 문제
    assert sim.motor.can_timeout_ms == 500


def test_listeners_removed_on_close(rig):
    sim, bus, m = rig
    assert m._on_frame in bus._listeners
    m.close()
    assert m._on_frame not in bus._listeners  # 바운드 메서드는 'is' 비교로는 안 지워졌음


def test_reopen_shows_connecting_until_motor_answers(rig):
    """시리얼 재연결 직후, 모터가 아직 응답하지 않았는데 '정상 통신'으로 보이던 문제."""
    sim, bus, m = rig
    sim.drop_responses(1.5)
    sim.unplug(1)
    assert wait_until(lambda: bus.stats().reconnects >= 1, 1.5)
    time.sleep(0.05)
    assert m.link != Link.ONLINE, m.link
    assert wait_until(lambda: m.link == Link.ONLINE, 3.0), m.link
