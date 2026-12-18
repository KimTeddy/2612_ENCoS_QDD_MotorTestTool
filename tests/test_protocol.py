"""매뉴얼 V1.19 의 예제 명령표와 바이트 단위로 일치하는지 검증."""

import math

import pytest

from encos import protocol as P
from encos.models import EC_A13715_P1_12_67, MODELS, PVTLimits


def h(s: str) -> bytes:
    return bytes.fromhex(s)


# --- 9.1.1 힘-위치 (EC-A4310-P2-36 기준 예제: KD 0~5, TOR ±30) ---------------
def test_force_position_manual_example():
    lim = MODELS["EC-A4310-P2-36"].limits
    assert P.encode_force_position(20.0, 5.0, 0.0, 0.0, 0.0, lim) == h("01 47 FF 7F FF 7F F7 FF")


def test_force_position_roundtrip_a13715():
    lim = EC_A13715_P1_12_67.limits
    d = P.encode_force_position(15.0, 0.5, 1.0, -2.0, 10.0, lim)
    c = P.decode_command(d, lim)
    assert c["mode"] == P.Mode.FORCE_POSITION
    assert c["kp"] == pytest.approx(15.0, abs=500 / 4095)
    assert c["kd"] == pytest.approx(0.5, abs=50 / 511)
    assert c["pos_rad"] == pytest.approx(1.0, abs=25 / 65535 * 1.01)
    assert c["vel_rad_s"] == pytest.approx(-2.0, abs=36 / 4095 * 1.01)
    assert c["torque_nm"] == pytest.approx(10.0, abs=640 / 4095 * 1.01)


def test_force_position_clamps():
    lim = EC_A13715_P1_12_67.limits
    d = P.encode_force_position(9999, 9999, 99, 99, 9999, lim)
    assert all(0 <= b <= 255 for b in d)
    c = P.decode_command(d, lim)
    assert c["kp"] == pytest.approx(500)
    assert c["kd"] == pytest.approx(50)


# --- 9.1.2 서보 위치 ---------------------------------------------------------
@pytest.mark.parametrize(
    "deg,rpm,cur,ack,expected",
    [
        (0.0, 50, 10, 1, "20 00 00 00 00 7D 01 91"),
        (0.0, 20, 5, 2, "20 00 00 00 00 32 00 CA"),
        (90.0, 20, 5, 2, "28 56 80 00 00 32 00 CA"),
        (-90.0, 20, 5, 2, "38 56 80 00 00 32 00 CA"),
    ],
)
def test_servo_position(deg, rpm, cur, ack, expected):
    assert P.encode_servo_position(deg, rpm, cur, ack) == h(expected)


def test_servo_position_roundtrip_large_values():
    d = P.encode_servo_position(-1234.5, 3000.0, 400.0, 3)
    assert all(0 <= b <= 255 for b in d)  # 제조사 Python 데모는 여기서 예외 발생
    c = P.decode_command(d, PVTLimits())
    assert c["pos_deg"] == pytest.approx(-1234.5)
    assert c["speed_rpm"] == pytest.approx(3000.0)
    assert c["current_limit_a"] == pytest.approx(400.0)
    assert c["ack"] == 3


# --- 9.1.3 서보 속도 ---------------------------------------------------------
@pytest.mark.parametrize(
    "rpm,cur,ack,expected",
    [
        (50, 10, 1, "41 42 48 00 00 00 64"),
        (20, 5, 3, "43 41 A0 00 00 00 32"),
        (60, 5, 3, "43 42 70 00 00 00 32"),
        (-60, 5, 3, "43 C2 70 00 00 00 32"),
    ],
)
def test_servo_speed(rpm, cur, ack, expected):
    assert P.encode_servo_speed(rpm, cur, ack) == h(expected)


# --- 9.1.4 전류/토크/제동 ----------------------------------------------------
@pytest.mark.parametrize(
    "fn,args,expected",
    [
        (P.encode_current, (5.0, 1), "61 01 F4"),
        (P.encode_current, (3.0, 2), "62 01 2C"),
        (P.encode_current, (5.0, 2), "62 01 F4"),
        (P.encode_current, (-5.0, 2), "62 FE 0C"),
        (P.encode_torque, (5.0, 1), "65 01 F4"),
        (P.encode_torque, (3.0, 2), "66 01 2C"),
        (P.encode_torque, (-5.0, 2), "66 FE 0C"),
    ],
)
def test_current_torque(fn, args, expected):
    assert fn(*args) == h(expected)


def test_brake_modes():
    assert P.encode_current_torque(0, P.CtrlStatus.DAMPING_BRAKE, 1) == h("69 00 00")
    assert P.encode_current_torque(5.0, P.CtrlStatus.DYNAMIC_BRAKE, 1) == h("6D 01 F4")
    assert P.encode_current_torque(5.0, P.CtrlStatus.REGEN_BRAKE, 1) == h("71 01 F4")
    assert P.encode_current_torque(1, P.CtrlStatus.EM_BRAKE, 1) == h("75 00 01")
    assert P.encode_em_brake(True) == h("80 01")


# --- 9.2 설정 명령 -----------------------------------------------------------
def test_config_commands():
    C = P.ConfigCode
    assert P.encode_set_acceleration(20.0) == h("C1 01 07 D0")  # 9.2.1 필드 표: 응답 상태 1
    assert P.encode_set_acceleration(20.0, ack=0) == h("C0 01 07 D0")  # 9.2.1 예제
    assert P.encode_set_comm_mode(1) == h("C1 02 01")
    assert P.encode_set_kt(2.5) == h("C0 04 00 FA")
    assert P.encode_set_pvt_range(C.PVT_KP, 0, 500) == h("C0 05 00 00 01 F4")
    assert P.encode_set_pvt_range(C.PVT_KD, 0, 50) == h("C0 06 00 00 00 32")
    # 매뉴얼 예제는 "C0 07 FA 1E 04 E2" 로 표기돼 있으나 -1250 의 int16 은 0xFB1E (매뉴얼 오타)
    assert P.encode_set_pvt_range(C.PVT_POS, -12.5, 12.5) == h("C0 07 FB 1E 04 E2")
    assert P.encode_set_pvt_range(C.PVT_SPD, -18, 18) == h("C0 08 F8 F8 07 08")
    assert P.encode_set_pvt_range(C.PVT_TOR, -90, 90) == h("C0 09 FC 7C 03 84")
    assert P.encode_set_pvt_range(C.PVT_CUR, -90, 90) == h("C0 0A FC 7C 03 84")
    assert P.encode_set_can_timeout(500) == h("C0 0B 01 F4")
    assert P.encode_set_current_pi(0.01, 50) == h("C0 0C 00 64 01 F4")
    assert P.encode_set_speed_pi(0.006, 0.1) == h("C0 0D 02 58 27 10")
    assert P.encode_set_position_pd(0.006, 0.00004) == h("C0 0E 02 58 00 04")
    assert P.encode_set_kt_calib_enable(2) == h("C0 0F 02")
    assert P.encode_set_zero_offset(10.0) == h("C0 11 03 E8")


def test_query_command():
    assert P.encode_query(1) == h("E1 01")
    assert P.encode_query(P.QueryCode.CAN_TIMEOUT, byte0=0xE0) == h("E0 1F")


# --- 7, 8장 0x7FF 명령 -------------------------------------------------------
def test_system_commands():
    assert P.encode_set_zero(1) == h("00 01 00 03")
    assert P.encode_set_zero(1, offset_deg=10.0) == h("00 01 00 03 03 E8")
    assert P.encode_set_id(1, 2) == h("00 01 00 04 00 02")
    assert P.encode_reset_id() == h("7F 7F 00 05 7F 7F")
    assert P.encode_query_id() == h("FF FF 00 82")


def test_decode_system_frames():
    assert P.decode_system_frame(h("FF FF 01 00 05")).kind == "id_query"
    assert P.decode_system_frame(h("FF FF 01 00 05")).motor_id == 5
    assert P.decode_system_frame(h("80 80 01 80")).kind == "id_query_failed"
    assert P.decode_system_frame(h("7F 7F 01 05 7F 7F")).kind == "reset_id_ok"
    r = P.decode_system_frame(h("00 01 01 03"))
    assert (r.kind, r.motor_id) == ("zero_ok", 1)
    r = P.decode_system_frame(h("00 02 01 04"))
    assert (r.kind, r.motor_id) == ("set_id_ok", 2)
    assert P.decode_system_frame(h("00 01 01 00")).kind == "failed"
    assert P.decode_system_frame(h("00 01 00 03")).kind == "command_echo"


# --- 10장 피드백 -------------------------------------------------------------
def test_feedback_type1_roundtrip():
    lim = EC_A13715_P1_12_67.limits
    d = P.make_feedback_type1(0, 1.5, -3.0, -42.0, 40.0, 45.5, lim)
    fb = P.decode_motor_frame(d, lim)
    assert isinstance(fb, P.Feedback) and fb.msg_type == 1 and fb.error == 0
    assert fb.position_deg == pytest.approx(math.degrees(1.5), abs=0.03)
    assert fb.speed_rpm == pytest.approx(-3.0 * P.RPM_PER_RAD_S, abs=0.1)
    assert fb.current_a == pytest.approx(-42.0, abs=0.2)
    assert fb.motor_temp_c == pytest.approx(40.0)
    assert fb.mos_temp_c == pytest.approx(45.5)


def test_feedback_type2_negative_current():
    d = P.make_feedback_type2(4, -123.25, -5.5, 30.0)
    fb = P.decode_motor_frame(d, PVTLimits())
    assert fb.msg_type == 2 and fb.error == 4
    assert fb.position_deg == pytest.approx(-123.25)
    assert fb.current_a == pytest.approx(-5.5)  # 제조사 Python 데모는 unsigned 로 잘못 해석
    assert fb.motor_temp_c == pytest.approx(30.0)


def test_feedback_type3():
    fb = P.decode_motor_frame(P.make_feedback_type3(0, 100.6, 2.25, 25.0), PVTLimits())
    assert fb.msg_type == 3
    assert fb.speed_rpm == pytest.approx(100.6, abs=1e-4)
    assert fb.current_a == pytest.approx(2.25)


def test_feedback_type4_and_config_echo():
    r = P.decode_motor_frame(h("80 0B 01"), PVTLimits())
    assert isinstance(r, P.ConfigResult) and r.code == 0x0B and r.success
    r = P.decode_motor_frame(h("FF FE 0B 01 F4"), PVTLimits())
    assert isinstance(r, P.ConfigResult) and r.code == 0x0B and r.values == (500,)
    r = P.decode_motor_frame(h("FF FE 11 03 E8"), PVTLimits())
    assert r.code == 0x11 and r.values == (1000,)


def test_query_responses():
    lim = PVTLimits()
    r = P.decode_motor_frame(P.make_query_float(0, 1, 12.5), lim)
    assert isinstance(r, P.QueryResult) and r.code == 1 and r.value == pytest.approx(12.5)
    r = P.decode_motor_frame(P.make_query_u16(0, P.QueryCode.KT, 250), lim)
    assert r.value == pytest.approx(2.5)
    r = P.decode_motor_frame(P.make_query_pair(0, P.QueryCode.PVT_POS, -1250, 1250), lim)
    assert r.value == (pytest.approx(-12.5), pytest.approx(12.5))
    r = P.decode_motor_frame(P.make_query_pair(0, P.QueryCode.PVT_TOR, -3200, 3200), lim)
    assert r.value == (pytest.approx(-320), pytest.approx(320))
    r = P.decode_motor_frame(P.make_query_u16(0, P.QueryCode.CAN_TIMEOUT, 500), lim)
    assert r.value == 500
    r = P.decode_motor_frame(h("A0 1E 01 02 03 04 05 06"), lim)
    assert r.value == {"sw": (1, 2, 3), "hw": (4, 5, 6)}  # 10.5: 소프트웨어 버전이 먼저


def test_all_encoders_produce_bytes():
    # 모든 바이트가 0..255 (bytes() 생성 자체가 보장) 이고 길이가 맞는지
    assert len(P.encode_servo_speed(-1e6, 1e6, 0)) == 7
    assert len(P.encode_current(-1e6, 0)) == 3
    assert P.encode_current(-1e6, 0) == h("60 80 00")  # int16 최소값으로 clamp


# --- 잘못된 입력 (리뷰 2026-12-17) ------------------------------------------------
@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_commands_rejected(bad):
    """NaN/무한대는 모터로 보내지 않는다 (서보 위치는 float32 그대로 나가고, 힘-위치는 0 rad 로 바뀌던 문제)."""
    lim = EC_A13715_P1_12_67.limits
    with pytest.raises(ValueError):
        P.encode_servo_position(bad, 10, 5, 1)
    with pytest.raises(ValueError):
        P.encode_servo_position(0, bad, 5, 1)
    with pytest.raises(ValueError):
        P.encode_servo_speed(bad, 5, 1)
    with pytest.raises(ValueError):
        P.encode_force_position(100, 1, bad, 0, 0, lim)
    with pytest.raises(ValueError):
        P.encode_current(bad, 1)
    with pytest.raises(ValueError):
        P.encode_current_torque(bad, P.CtrlStatus.EM_BRAKE, 1)  # NaN 이 '해제(1)' 로 바뀌지 않게


def test_clamp_nan_picks_value_closest_to_zero():
    assert P.clamp(math.nan, -1, 1) == 0.0
    assert P.clamp(math.nan, 5, 10) == 5
    assert P.clamp(math.nan, -10, -5) == -5


def test_query_kp_range_is_unsigned():
    """10.5: KP_MIN/KP_MAX 는 uint16, KD_MIN 은 int16."""
    lim = PVTLimits()
    r = P.decode_motor_frame(h("A0 17 9C 40 01 F4"), lim)  # code 23, 40000, 500
    assert r.value == (40000.0, 500.0)
    r = P.decode_motor_frame(h("A0 18 FF FF 00 32"), lim)  # code 24, -1, 50
    assert r.value == (-1.0, 50.0)


def test_config_echo_signedness():
    lim = PVTLimits()
    assert P.decode_motor_frame(h("FF FE 0B 9C 40"), lim).values == (40000,)  # CAN 타임아웃 uint16
    assert P.decode_motor_frame(h("FF FE 07 FB 1E 04 E2"), lim).values == (-1250, 1250)  # POS 범위 int16
