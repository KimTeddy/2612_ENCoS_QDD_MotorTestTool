"""시뮬레이터 기반 통합 테스트: 통신 안정성 / 장애 복구 / 제어 동작."""

import math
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
