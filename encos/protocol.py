"""ENCoS 모터 CAN 프로토콜 (문답 모드) — 순수 인코딩/디코딩 함수.

근거: ENCoS Motor Debugging Manual V1.19 (7~10장), 제조사 C 데모(can_rv.c).
- CAN 데이터는 "상위 바이트 먼저(big-endian)".
- 데이터 0번 바이트 상위 3비트 = 모드(명령) 또는 메시지 타입(피드백).
- 모든 출력 바이트는 0~255 로 마스킹하며, 부호 있는 값은 2의 보수로 인코딩한다.
  (제조사 Python 데모는 이 부분에 버그가 있었음.)

이 모듈은 I/O 를 하지 않는다. 시리얼 프레이밍은 framing.py, 송수신은 bus.py.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from enum import IntEnum

from .i18n import N_, tr
from .models import PVTLimits

CONFIG_CAN_ID = 0x7FF  # 영점/ID 설정·조회 전용 식별자


class Mode(IntEnum):
    FORCE_POSITION = 0
    SERVO_POSITION = 1
    SERVO_SPEED = 2
    CURRENT_TORQUE = 3
    BRAKE = 4
    CONFIG = 6
    QUERY = 7


class CtrlStatus(IntEnum):
    """전류/토크 모드(0x03)의 제어 상태 필드."""

    CURRENT = 0
    TORQUE = 1
    DAMPING_BRAKE = 2  # 가변 댐핑 제동 (값 무시)
    DYNAMIC_BRAKE = 3  # 에너지 소모 제동 (값 = 제동 전류 임계)
    REGEN_BRAKE = 4  # 회생 제동 (값 = 제동 전류 임계)
    EM_BRAKE = 5  # 전자기 브레이크 (값 = 0 체결 / 1 해제)


class ConfigCode(IntEnum):
    ACCELERATION = 0x01
    COMM_MODE = 0x02
    KT = 0x04
    PVT_KP = 0x05
    PVT_KD = 0x06
    PVT_POS = 0x07
    PVT_SPD = 0x08
    PVT_TOR = 0x09
    PVT_CUR = 0x0A
    CAN_TIMEOUT = 0x0B
    CURRENT_PI = 0x0C
    SPEED_PI = 0x0D
    POSITION_PD = 0x0E
    KT_CALIB_ENABLE = 0x0F
    KT_TABLE = 0x10
    ZERO_OFFSET = 0x11


class QueryCode(IntEnum):
    POSITION = 1
    SPEED = 2
    CURRENT = 3
    POWER = 4
    ACCELERATION = 5
    KT = 22
    PVT_KP = 23
    PVT_KD = 24
    PVT_POS = 25
    PVT_SPD = 26
    PVT_TOR = 27
    PVT_CUR = 28
    MCU_UUID = 29
    VERSION = 30
    CAN_TIMEOUT = 31
    CURRENT_PI = 32
    SPEED_PI = 33
    POSITION_PD = 34
    KT_CALIB_ENABLE = 35
    KT_TABLE = 36
    BRAKE_STATUS = 37
    ZERO_OFFSET = 38
    ENCODER = 39


# 화면 표시용 이름 (N_: 쓰는 곳에서 tr() 로 번역)
QUERY_NAMES_KO: dict[int, str] = {
    QueryCode.POSITION: N_("현재 위치 (deg)"),
    QueryCode.SPEED: N_("현재 속도 (rpm)"),
    QueryCode.CURRENT: N_("현재 상전류 (A)"),
    QueryCode.POWER: N_("현재 입력 전력 (W)"),
    QueryCode.ACCELERATION: N_("가속도 (rad/s²)"),
    QueryCode.KT: N_("토크 상수 Kt (Nm/A)"),
    QueryCode.PVT_KP: N_("PVT KP 범위"),
    QueryCode.PVT_KD: N_("PVT KD 범위"),
    QueryCode.PVT_POS: N_("PVT 위치 범위 (rad)"),
    QueryCode.PVT_SPD: N_("PVT 속도 범위 (rad/s)"),
    QueryCode.PVT_TOR: N_("PVT 토크 범위 (Nm)"),
    QueryCode.PVT_CUR: N_("PVT 전류 범위 (A)"),
    QueryCode.MCU_UUID: "MCU UUID",
    QueryCode.VERSION: N_("SW/HW 버전"),
    QueryCode.CAN_TIMEOUT: N_("CAN 타임아웃 (ms)"),
    QueryCode.CURRENT_PI: N_("전류 루프 KP/KI"),
    QueryCode.SPEED_PI: N_("속도 루프 KP/KI"),
    QueryCode.POSITION_PD: N_("위치 루프 KP/KD"),
    QueryCode.KT_CALIB_ENABLE: N_("Kt 보정 모드"),
    QueryCode.KT_TABLE: N_("Kt 분할 계수표"),
    QueryCode.BRAKE_STATUS: N_("브레이크 상태"),
    QueryCode.ZERO_OFFSET: N_("영점 오프셋 (deg)"),
    QueryCode.ENCODER: N_("엔코더 각도"),
}

ERROR_TEXT_KO = {
    0: N_("정상"),
    1: N_("모터 과열"),
    2: N_("모터 과전류"),
    3: N_("전압 과다"),
    4: N_("전압 부족"),
    5: N_("엔코더 오류"),
    6: N_("브레이크 전압 과다"),
    7: N_("DRV 드라이버 오류"),
}


def error_text(code: int) -> str:
    """오류 코드의 설명 (현재 언어로 번역). 코드 번호는 부르는 쪽에서 붙인다."""
    if code in ERROR_TEXT_KO:
        return tr(ERROR_TEXT_KO[code])
    return tr("알 수 없는 오류")


# ---------------------------------------------------------------------------
# 수치 변환
# ---------------------------------------------------------------------------

RPM_PER_RAD_S = 60.0 / (2.0 * math.pi)


def clamp(x: float, lo: float, hi: float) -> float:
    if x != x:  # NaN → 범위 안에서 0 에 가장 가까운 값
        return lo if lo > 0 else hi if hi < 0 else 0.0
    return lo if x < lo else hi if x > hi else x


def _finite(x: float, name: str) -> float:
    """명령 값 검사: NaN/무한대는 모터로 보내지 않는다 (매뉴얼 9장: 드라이버는 입력을 제한하지 않음)."""
    x = float(x)
    if not math.isfinite(x):
        raise ValueError(f"{name} must be finite, got {x!r}")
    return x


def float_to_uint(x: float, x_min: float, x_max: float, bits: int) -> int:
    """제조사 math_ops.c 와 동일 (범위 clamp 후 절삭). NaN/무한대는 ValueError."""
    x = clamp(_finite(x, "value"), x_min, x_max)
    span = x_max - x_min
    if span <= 0:
        return 0
    v = int((x - x_min) * ((1 << bits) - 1) / span)
    return max(0, min((1 << bits) - 1, v))


def uint_to_float(x_int: int, x_min: float, x_max: float, bits: int) -> float:
    return x_int * (x_max - x_min) / ((1 << bits) - 1) + x_min


def _i16(v: float) -> int:
    """반올림 후 int16 범위로 clamp, 2의 보수 uint16 반환."""
    iv = int(round(v))
    iv = max(-32768, min(32767, iv))
    return iv & 0xFFFF


def _u16(v: float) -> int:
    iv = int(round(v))
    return max(0, min(0xFFFF, iv))


def _be16(v: int) -> bytes:
    return bytes(((v >> 8) & 0xFF, v & 0xFF))


def _s16(hi: int, lo: int) -> int:
    v = (hi << 8) | lo
    return v - 0x10000 if v & 0x8000 else v


def _f32_be(b: bytes) -> float:
    return struct.unpack(">f", bytes(b))[0]


# ---------------------------------------------------------------------------
# 제어 명령 (식별자 = 모터 ID)
# ---------------------------------------------------------------------------


def encode_force_position(
    kp: float, kd: float, pos_rad: float, vel_rad_s: float, torque_nm: float, lim: PVTLimits
) -> bytes:
    """9.1.1 힘-위치 혼합 모드 (8 bytes). 응답은 항상 Type1."""
    kp_i = float_to_uint(kp, lim.kp_min, lim.kp_max, 12)
    kd_i = float_to_uint(kd, lim.kd_min, lim.kd_max, 9)
    p_i = float_to_uint(pos_rad, lim.pos_min, lim.pos_max, 16)
    v_i = float_to_uint(vel_rad_s, lim.spd_min, lim.spd_max, 12)
    t_i = float_to_uint(torque_nm, lim.tor_min, lim.tor_max, 12)
    return bytes(
        (
            (Mode.FORCE_POSITION << 5) | (kp_i >> 7),
            ((kp_i & 0x7F) << 1) | ((kd_i >> 8) & 0x01),
            kd_i & 0xFF,
            (p_i >> 8) & 0xFF,
            p_i & 0xFF,
            (v_i >> 4) & 0xFF,
            ((v_i & 0x0F) << 4) | ((t_i >> 8) & 0x0F),
            t_i & 0xFF,
        )
    )


def encode_servo_position(pos_deg: float, speed_rpm: float, current_limit_a: float, ack: int = 1) -> bytes:
    """9.1.2 서보 위치 모드 (8 bytes).

    pos_deg: 출력축 목표 각도(deg, float32). ±180° 초과 시 다회전.
    speed_rpm: 0~3276.7 rpm (×10, uint15).
    current_limit_a: 0~409.5 A (×10, uint12).
    ack: 응답 타입 0(없음)/1/2/3.
    """
    if not 0 <= ack <= 3:
        raise ValueError("ack must be 0..3")
    pb = struct.pack(">f", _finite(pos_deg, "pos_deg"))
    spd = max(0, min(0x7FFF, int(round(abs(_finite(speed_rpm, "speed_rpm")) * 10))))
    cur = max(0, min(0xFFF, int(round(abs(_finite(current_limit_a, "current_limit_a")) * 10))))
    return bytes(
        (
            (Mode.SERVO_POSITION << 5) | (pb[0] >> 3),
            ((pb[0] << 5) | (pb[1] >> 3)) & 0xFF,
            ((pb[1] << 5) | (pb[2] >> 3)) & 0xFF,
            ((pb[2] << 5) | (pb[3] >> 3)) & 0xFF,
            ((pb[3] << 5) | (spd >> 10)) & 0xFF,
            (spd >> 2) & 0xFF,
            ((spd & 0x03) << 6) | ((cur >> 6) & 0x3F),
            ((cur & 0x3F) << 2) | ack,
        )
    )


def encode_servo_speed(speed_rpm: float, current_limit_a: float, ack: int = 1) -> bytes:
    """9.1.3 서보 속도 모드 (7 bytes). speed_rpm: 출력축 rpm(float32), current_limit: ×10 uint16."""
    if not 0 <= ack <= 3:
        raise ValueError("ack must be 0..3")
    cur = _u16(abs(_finite(current_limit_a, "current_limit_a")) * 10)
    return bytes(((Mode.SERVO_SPEED << 5) | ack,)) + struct.pack(">f", _finite(speed_rpm, "speed_rpm")) + _be16(cur)


def encode_current_torque(value: float, ctrl: int, ack: int = 1) -> bytes:
    """9.1.4 전류/토크/제동 (3 bytes). value: A 또는 Nm (×100 int16)."""
    if not 0 <= ack <= 3:
        raise ValueError("ack must be 0..3")
    if not 0 <= ctrl <= 7:
        raise ValueError("ctrl must be 0..7")
    value = _finite(value, "value")  # NaN 이 브레이크 '해제(1)' 나 임의 값으로 바뀌지 않게
    if ctrl == CtrlStatus.EM_BRAKE:
        raw = 1 if value else 0
    elif ctrl == CtrlStatus.DAMPING_BRAKE:
        raw = 0
    else:
        raw = _i16(value * 100)
    return bytes(((Mode.CURRENT_TORQUE << 5) | (ctrl << 2) | ack,)) + _be16(raw)


def encode_current(current_a: float, ack: int = 1) -> bytes:
    return encode_current_torque(current_a, CtrlStatus.CURRENT, ack)


def encode_torque(torque_nm: float, ack: int = 1) -> bytes:
    return encode_current_torque(torque_nm, CtrlStatus.TORQUE, ack)


def encode_em_brake(release: bool) -> bytes:
    """9.1.5 브레이크 제어 (2 bytes): 1=해제(open), 0=체결."""
    return bytes(((Mode.BRAKE << 5), 1 if release else 0))


# ---------------------------------------------------------------------------
# 파라미터 설정 명령 (식별자 = 모터 ID, 모드 0x06)
# ---------------------------------------------------------------------------

CONFIG_BYTE0 = Mode.CONFIG << 5  # 0xC0


def _cfg(code: int, payload: bytes, byte0: int = CONFIG_BYTE0) -> bytes:
    return bytes((byte0, code)) + payload


def encode_set_acceleration(acc_rad_s2: float, ack: int = 1) -> bytes:
    """0~20 rad/s² (×100, 0~2000). 예: 20 -> C1 01 07 D0 (ack=1), C0 01 07 D0 (ack=0).

    매뉴얼 9.2.1 필드 표: byte0 = 모드(3) | 예약(3) | 응답 상태(2). 응답 상태 1 = 응답 프레임 반환,
    0 = "응답 없음, 설정 실패". 제조사 C 데모도 0xC0|ack_status. 그런데 같은 절의 예제는 C0 이라
    펌웨어마다 다를 수 있어, Motor.set_acceleration 은 ack=1 을 먼저 보내고 응답이 없으면 ack=0 으로 다시 보낸다.
    """
    if ack not in (0, 1):
        raise ValueError("ack must be 0 or 1")
    raw = _be16(max(0, min(2000, int(round(_finite(acc_rad_s2, "acc_rad_s2") * 100)))))
    return _cfg(ConfigCode.ACCELERATION, raw, CONFIG_BYTE0 | ack)


def encode_set_comm_mode(mode: int) -> bytes:
    """0: CAN, 1: CAN FD (재부팅 후 적용). 예: C1 02 01"""
    return bytes((CONFIG_BYTE0 | 0x01, ConfigCode.COMM_MODE, mode & 0xFF))


def encode_set_kt(kt: float) -> bytes:
    return _cfg(ConfigCode.KT, _be16(_u16(kt * 100)))


def encode_set_pvt_range(code: int, vmin: float, vmax: float) -> bytes:
    """PVT 범위 설정 (0x05~0x0A). 바이트 순서: MIN, MAX (매뉴얼 예제 기준)."""
    scale = PVT_RANGE_SCALE[code]
    return _cfg(code, _be16(_i16(vmin * scale)) + _be16(_i16(vmax * scale)))


PVT_RANGE_SCALE = {
    ConfigCode.PVT_KP: 1,
    ConfigCode.PVT_KD: 1,
    ConfigCode.PVT_POS: 100,
    ConfigCode.PVT_SPD: 100,
    ConfigCode.PVT_TOR: 10,
    ConfigCode.PVT_CUR: 10,
}


def encode_set_can_timeout(ms: int) -> bytes:
    """CAN 타임아웃(ms). 0 = 보호 해제 (위험)."""
    return _cfg(ConfigCode.CAN_TIMEOUT, _be16(_u16(ms)))


def encode_set_current_pi(kp: float, ki: float) -> bytes:
    """전류 루프: KP ×10000, KI ×10. 예: 0.01, 50 -> C0 0C 00 64 01 F4"""
    return _cfg(ConfigCode.CURRENT_PI, _be16(_u16(kp * 10000)) + _be16(_u16(ki * 10)))


def encode_set_speed_pi(kp: float, ki: float) -> bytes:
    """속도 루프: KP ×100000, KI ×100000. 예: 0.006, 0.1 -> C0 0D 02 58 27 10"""
    return _cfg(ConfigCode.SPEED_PI, _be16(_u16(kp * 100000)) + _be16(_u16(ki * 100000)))


def encode_set_position_pd(kp: float, kd: float) -> bytes:
    """위치 루프: KP ×100000, KD ×100000. 예: 0.006, 0.00004 -> C0 0E 02 58 00 04"""
    return _cfg(ConfigCode.POSITION_PD, _be16(_u16(kp * 100000)) + _be16(_u16(kd * 100000)))


def encode_set_kt_calib_enable(mode: int) -> bytes:
    return _cfg(ConfigCode.KT_CALIB_ENABLE, bytes((mode & 0xFF,)))


def encode_set_zero_offset(offset_deg: float) -> bytes:
    """영점 오프셋 각도 (int16, ×100 deg). 예: 10° -> C0 11 03 E8"""
    return _cfg(ConfigCode.ZERO_OFFSET, _be16(_i16(offset_deg * 100)))


# ---------------------------------------------------------------------------
# 조회 명령 (식별자 = 모터 ID, 모드 0x07)
# ---------------------------------------------------------------------------

QUERY_BYTE0_DEFAULT = 0xE1  # 매뉴얼 V1.19 예제 (구형 C 데모는 0xE0)


def encode_query(code: int, byte0: int = QUERY_BYTE0_DEFAULT) -> bytes:
    return bytes((byte0 & 0xFF, code & 0xFF))


# ---------------------------------------------------------------------------
# 0x7FF 명령 (영점/ID)
# ---------------------------------------------------------------------------


def encode_set_zero(motor_id: int, offset_deg: float | None = None) -> bytes:
    """7.2 현재 위치를 영점으로 (식별자 0x7FF). offset 지정 시 6 bytes."""
    base = _be16(motor_id & 0xFFFF) + b"\x00\x03"
    if offset_deg is None:
        return base
    return base + _be16(_i16(offset_deg * 100))


def encode_set_id(old_id: int, new_id: int) -> bytes:
    return _be16(old_id & 0xFFFF) + b"\x00\x04" + _be16(new_id & 0xFFFF)


def encode_reset_id() -> bytes:
    return bytes((0x7F, 0x7F, 0x00, 0x05, 0x7F, 0x7F))


def encode_query_id() -> bytes:
    return bytes((0xFF, 0xFF, 0x00, 0x82))


# ---------------------------------------------------------------------------
# 디코딩
# ---------------------------------------------------------------------------


@dataclass
class Feedback:
    """Type1/2/3 피드백. 해당 타입에 없는 값은 None."""

    msg_type: int
    error: int
    position_deg: float | None = None
    speed_rpm: float | None = None
    current_a: float | None = None
    motor_temp_c: float | None = None
    mos_temp_c: float | None = None


@dataclass
class ConfigResult:
    """Type4 (설정 결과) 또는 'FF FE code ...' 설정 응답."""

    code: int
    success: bool
    error: int = 0
    values: tuple = ()
    raw: bytes = b""


@dataclass
class QueryResult:
    """Type5 조회 응답. value 는 코드별로 float, tuple, dict 등."""

    code: int
    error: int
    value: object
    raw: bytes = b""


@dataclass
class BrakeStatus:
    released: bool
    error: int = 0


@dataclass
class SystemResponse:
    """0x7FF 식별자 응답 (영점/ID)."""

    kind: str  # 'id_query' | 'id_query_failed' | 'zero_ok' | 'set_id_ok' | 'reset_id_ok' | 'failed' | 'command_echo'
    motor_id: int | None = None
    raw: bytes = b""


@dataclass
class Unknown:
    raw: bytes = field(default=b"")


def msg_type_of(data: bytes) -> int:
    return data[0] >> 5 if data else -1


def decode_feedback_type1(d: bytes, lim: PVTLimits) -> Feedback:
    p_i = (d[1] << 8) | d[2]
    v_i = (d[3] << 4) | (d[4] >> 4)
    c_i = ((d[4] & 0x0F) << 8) | d[5]
    pos_rad = uint_to_float(p_i, lim.pos_min, lim.pos_max, 16)
    vel = uint_to_float(v_i, lim.spd_min, lim.spd_max, 12)
    cur = uint_to_float(c_i, lim.cur_min, lim.cur_max, 12)
    fb = Feedback(
        msg_type=1,
        error=d[0] & 0x1F,
        position_deg=math.degrees(pos_rad),
        speed_rpm=vel * RPM_PER_RAD_S,
        current_a=cur,
    )
    if len(d) > 6:
        fb.motor_temp_c = (d[6] - 50) / 2.0
    if len(d) > 7:
        fb.mos_temp_c = (d[7] - 50) / 2.0
    return fb


def _decode_query(d: bytes) -> QueryResult | None:
    if len(d) < 2:
        return None
    err = d[0] & 0x1F
    code = d[1]
    n = len(d)
    val: object = None
    try:
        if code in (1, 2, 3, 4) and n >= 6:
            val = _f32_be(d[2:6])
        elif code == QueryCode.ACCELERATION and n >= 4:
            val = ((d[2] << 8) | d[3]) / 100.0
        elif code == QueryCode.KT and n >= 4:
            val = ((d[2] << 8) | d[3]) / 100.0
        elif code == QueryCode.PVT_KP and n >= 6:  # 10.5: KP_MIN, KP_MAX 모두 uint16
            val = (((d[2] << 8) | d[3]) / 1.0, ((d[4] << 8) | d[5]) / 1.0)
        elif code == QueryCode.PVT_KD and n >= 6:  # 10.5: KD_MIN int16, KD_MAX uint16
            val = (_s16(d[2], d[3]) / 1.0, ((d[4] << 8) | d[5]) / 1.0)
        elif code in (QueryCode.PVT_POS, QueryCode.PVT_SPD) and n >= 6:
            val = (_s16(d[2], d[3]) / 100.0, _s16(d[4], d[5]) / 100.0)
        elif code in (QueryCode.PVT_TOR, QueryCode.PVT_CUR) and n >= 6:
            val = (_s16(d[2], d[3]) / 10.0, _s16(d[4], d[5]) / 10.0)
        elif code == QueryCode.MCU_UUID and n >= 7:
            val = {"packet": d[2], "bytes": bytes(d[3:7])}
        elif code == QueryCode.VERSION and n >= 8:
            # 10.5 / 9.3: "software and hardware version numbers" — 소프트웨어 3바이트가 먼저.
            # (표의 두 번째 칸도 "Software" 로 적혀 있으나 오타로 보고 하드웨어로 해석. 실물에서 제조사 툴과 대조 필요)
            val = {"sw": tuple(d[2:5]), "hw": tuple(d[5:8])}
        elif code == QueryCode.CAN_TIMEOUT and n >= 4:
            val = (d[2] << 8) | d[3]
        elif code == QueryCode.CURRENT_PI and n >= 6:
            val = (((d[2] << 8) | d[3]) / 10000.0, ((d[4] << 8) | d[5]) / 10.0)
        elif code in (QueryCode.SPEED_PI, QueryCode.POSITION_PD) and n >= 6:
            val = (((d[2] << 8) | d[3]) / 100000.0, ((d[4] << 8) | d[5]) / 100000.0)
        elif code in (QueryCode.KT_CALIB_ENABLE, QueryCode.BRAKE_STATUS) and n >= 3:
            val = d[2]
        elif code == QueryCode.ZERO_OFFSET and n >= 4:
            val = _s16(d[2], d[3]) / 100.0
        elif code == QueryCode.ENCODER and n >= 7:
            val = {
                "calibrated": d[2],
                "raw_deg": _s16(d[3], d[4]) / 100.0,
                "calibrated_deg": _s16(d[5], d[6]) / 100.0,
            }
        else:
            val = bytes(d[2:])
    except Exception:  # 방어적: 길이 불일치 등
        val = bytes(d[2:])
    return QueryResult(code=code, error=err, value=val, raw=bytes(d))


# 설정 응답(FF FE) 값이 부호 있는 int16 인 코드. 나머지(가속도, Kt, KP 범위, CAN 타임아웃, PI/PD)는 uint16 (9.2절)
_SIGNED_ECHO_CODES = frozenset(
    (
        ConfigCode.PVT_KD,
        ConfigCode.PVT_POS,
        ConfigCode.PVT_SPD,
        ConfigCode.PVT_TOR,
        ConfigCode.PVT_CUR,
        ConfigCode.ZERO_OFFSET,
    )
)


def _decode_config_echo(d: bytes) -> ConfigResult:
    """'FF FE code values...' 형식의 설정 성공 응답."""
    code = d[2] if len(d) > 2 else -1
    rest = bytes(d[3:])
    if code in _SIGNED_ECHO_CODES:
        w = _s16
    else:

        def w(hi: int, lo: int) -> int:
            return (hi << 8) | lo

    values: tuple = ()
    if len(rest) >= 4:
        values = (w(rest[0], rest[1]), w(rest[2], rest[3]))
    elif len(rest) >= 2:
        values = (w(rest[0], rest[1]),)
    elif len(rest) == 1:
        values = (rest[0],)
    return ConfigResult(code=code, success=True, values=values, raw=bytes(d))


def decode_motor_frame(data: bytes, lim: PVTLimits):
    """모터 ID 식별자로 수신된 프레임 해석."""
    d = bytes(data)
    if not d:
        return Unknown(d)
    if len(d) >= 3 and d[0] == 0xFF and d[1] == 0xFE:
        return _decode_config_echo(d)
    if d[0] == 0xB2 and len(d) == 2:  # 9.1.5 브레이크 명령 응답
        return BrakeStatus(released=bool(d[1]))
    t = d[0] >> 5
    err = d[0] & 0x1F
    try:
        if t == 1 and len(d) >= 6:
            return decode_feedback_type1(d, lim)
        if t == 2 and len(d) >= 7:
            fb = Feedback(2, err, position_deg=_f32_be(d[1:5]), current_a=_s16(d[5], d[6]) / 100.0)
            if len(d) >= 8:
                fb.motor_temp_c = (d[7] - 50) / 2.0
            return fb
        if t == 3 and len(d) >= 7:
            fb = Feedback(3, err, speed_rpm=_f32_be(d[1:5]), current_a=_s16(d[5], d[6]) / 100.0)
            if len(d) >= 8:
                fb.motor_temp_c = (d[7] - 50) / 2.0
            return fb
        if t == 4 and len(d) >= 3:
            return ConfigResult(code=d[1], success=d[2] == 1, error=err, raw=d)
        if t == 5:
            q = _decode_query(d)
            if q is not None:
                return q
        if t == 6 and len(d) >= 2:
            return BrakeStatus(released=bool(d[1]), error=err)
    except Exception:
        pass
    return Unknown(d)


def decode_system_frame(data: bytes) -> SystemResponse:
    """식별자 0x7FF 로 수신된 프레임 해석."""
    d = bytes(data)
    if len(d) < 4:
        return SystemResponse("unknown", raw=d)
    if d[2] == 0x00:
        return SystemResponse("command_echo", raw=d)  # 다른 마스터가 보낸 명령
    if d[2] != 0x01:
        return SystemResponse("unknown", raw=d)
    if d[0] == 0xFF and d[1] == 0xFF and len(d) >= 5:
        return SystemResponse("id_query", motor_id=(d[3] << 8) | d[4], raw=d)
    if d[0] == 0x80 and d[1] == 0x80:
        return SystemResponse("id_query_failed", raw=d)
    if d[0] == 0x7F and d[1] == 0x7F and d[3] == 0x05:
        return SystemResponse("reset_id_ok", motor_id=1, raw=d)
    mid = (d[0] << 8) | d[1]
    if d[3] == 0x03:
        return SystemResponse("zero_ok", motor_id=mid, raw=d)
    if d[3] == 0x04:
        return SystemResponse("set_id_ok", motor_id=mid, raw=d)
    if d[3] == 0x00:
        return SystemResponse("failed", motor_id=mid, raw=d)
    return SystemResponse("unknown", motor_id=mid, raw=d)


# ---------------------------------------------------------------------------
# 모터 측 인코더 (시뮬레이터·테스트용)
# ---------------------------------------------------------------------------


def _temp_raw(c: float) -> int:
    return max(0, min(255, int(round(c * 2 + 50))))


def make_feedback_type1(
    error: int, pos_rad: float, vel_rad_s: float, cur_a: float, motor_temp: float, mos_temp: float, lim: PVTLimits
) -> bytes:
    p = float_to_uint(pos_rad, lim.pos_min, lim.pos_max, 16)
    v = float_to_uint(vel_rad_s, lim.spd_min, lim.spd_max, 12)
    c = float_to_uint(cur_a, lim.cur_min, lim.cur_max, 12)
    return bytes(
        (
            (1 << 5) | (error & 0x1F),
            p >> 8,
            p & 0xFF,
            v >> 4,
            ((v & 0x0F) << 4) | (c >> 8),
            c & 0xFF,
            _temp_raw(motor_temp),
            _temp_raw(mos_temp),
        )
    )


def make_feedback_type2(error: int, pos_deg: float, cur_a: float, motor_temp: float) -> bytes:
    return (
        bytes(((2 << 5) | (error & 0x1F),))
        + struct.pack(">f", pos_deg)
        + _be16(_i16(cur_a * 100))
        + bytes((_temp_raw(motor_temp),))
    )


def make_feedback_type3(error: int, speed_rpm: float, cur_a: float, motor_temp: float) -> bytes:
    return (
        bytes(((3 << 5) | (error & 0x1F),))
        + struct.pack(">f", speed_rpm)
        + _be16(_i16(cur_a * 100))
        + bytes((_temp_raw(motor_temp),))
    )


def make_query_float(error: int, code: int, value: float) -> bytes:
    return bytes(((5 << 5) | (error & 0x1F), code)) + struct.pack(">f", value)


def make_query_u16(error: int, code: int, value: int) -> bytes:
    return bytes(((5 << 5) | (error & 0x1F), code)) + _be16(value & 0xFFFF)


def make_query_pair(error: int, code: int, a: int, b: int) -> bytes:
    return bytes(((5 << 5) | (error & 0x1F), code)) + _be16(a & 0xFFFF) + _be16(b & 0xFFFF)


def decode_command(data: bytes, lim: PVTLimits) -> dict:
    """호스트 → 모터 명령을 해석 (시뮬레이터용)."""
    d = bytes(data)
    if not d:
        return {"mode": None}
    mode = d[0] >> 5
    if mode == Mode.FORCE_POSITION and len(d) == 8:
        kp_i = ((d[0] & 0x1F) << 7) | (d[1] >> 1)
        kd_i = ((d[1] & 0x01) << 8) | d[2]
        p_i = (d[3] << 8) | d[4]
        v_i = (d[5] << 4) | (d[6] >> 4)
        t_i = ((d[6] & 0x0F) << 8) | d[7]
        return {
            "mode": Mode.FORCE_POSITION,
            "kp": uint_to_float(kp_i, lim.kp_min, lim.kp_max, 12),
            "kd": uint_to_float(kd_i, lim.kd_min, lim.kd_max, 9),
            "pos_rad": uint_to_float(p_i, lim.pos_min, lim.pos_max, 16),
            "vel_rad_s": uint_to_float(v_i, lim.spd_min, lim.spd_max, 12),
            "torque_nm": uint_to_float(t_i, lim.tor_min, lim.tor_max, 12),
            "ack": 1,
        }
    if mode == Mode.SERVO_POSITION and len(d) == 8:
        fb = bytes(
            (
                ((d[0] & 0x1F) << 3) | (d[1] >> 5),
                ((d[1] & 0x1F) << 3) | (d[2] >> 5),
                ((d[2] & 0x1F) << 3) | (d[3] >> 5),
                ((d[3] & 0x1F) << 3) | (d[4] >> 5),
            )
        )
        spd = ((d[4] & 0x1F) << 10) | (d[5] << 2) | (d[6] >> 6)
        cur = ((d[6] & 0x3F) << 6) | (d[7] >> 2)
        return {
            "mode": Mode.SERVO_POSITION,
            "pos_deg": _f32_be(fb),
            "speed_rpm": spd / 10.0,
            "current_limit_a": cur / 10.0,
            "ack": d[7] & 0x03,
        }
    if mode == Mode.SERVO_SPEED and len(d) >= 7:
        return {
            "mode": Mode.SERVO_SPEED,
            "speed_rpm": _f32_be(d[1:5]),
            "current_limit_a": ((d[5] << 8) | d[6]) / 10.0,
            "ack": d[0] & 0x03,
            "reserved": (d[0] >> 2) & 0x07,
        }
    if mode == Mode.CURRENT_TORQUE and len(d) >= 3:
        return {
            "mode": Mode.CURRENT_TORQUE,
            "ctrl": (d[0] >> 2) & 0x07,
            "value": _s16(d[1], d[2]) / 100.0,
            "raw_value": _s16(d[1], d[2]),
            "ack": d[0] & 0x03,
        }
    if mode == Mode.BRAKE and len(d) >= 2:
        return {"mode": Mode.BRAKE, "release": bool(d[1])}
    if mode == Mode.CONFIG and len(d) >= 2:
        return {"mode": Mode.CONFIG, "code": d[1], "payload": bytes(d[2:]), "ack": d[0] & 0x03}
    if mode == Mode.QUERY and len(d) >= 2:
        return {"mode": Mode.QUERY, "code": d[1], "low_bits": d[0] & 0x1F}
    return {"mode": None, "raw": d}
