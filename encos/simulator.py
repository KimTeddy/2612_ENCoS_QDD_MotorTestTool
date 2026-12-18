"""가상 USB-CAN 모듈 + ENCoS 모터 (하드웨어 없이 테스트/데모).

- SimTransport 는 Transport 인터페이스를 구현한다. 0xAA 프레임을 받아 SimMotor 에 전달하고 응답을 돌려준다.
- SimMotor 는 매뉴얼의 문답 모드 프로토콜과 간단한 1축 동역학을 흉내 낸다.
  CAN 타임아웃(기본 500 ms)도 재현하며, 제어 명령이 끊기면 정지한다.
- 장애 주입: 응답 누락(모듈↔모터 끊김), 잡음 바이트, 포트 오류(장치 분리), 모터 오류 코드.
"""

from __future__ import annotations

import math
import random
import struct
import threading
import time
from collections import deque

from . import protocol as P
from .framing import FrameDecoder, encode_frame
from .i18n import tr
from .models import DEFAULT_MODEL, MotorModel, PVTLimits
from .transport import Transport, TransportError

RPM = P.RPM_PER_RAD_S


class SimMotor:
    def __init__(
        self,
        motor_id: int = 1,
        model: MotorModel = DEFAULT_MODEL,
        accept_query_byte0=(0xE0, 0xE1),
        accel_reply_byte0=(0xC1,),
    ):
        self.motor_id = motor_id
        self.limits: PVTLimits = model.limits
        self.kt = model.kt
        self.max_speed_rpm = model.max_speed_rpm or 135.0
        self.accept_query_byte0 = set(accept_query_byte0)
        # 가속도 설정(9.2.1)을 받아들이고 응답하는 byte0. 기본은 필드 표 해석(C1 만 응답, C0 은 무시).
        # (0xC0,) 으로 두면 매뉴얼 예제처럼 C0 에 응답하는 펌웨어를 흉내 낸다.
        self.accel_reply_byte0 = set(accel_reply_byte0)
        self.pos_rad = 0.0  # 출력축 (다회전)
        self.w = 0.0  # rad/s
        self.cur = 0.0
        self.temp = 32.0
        self.mos = 35.0
        self.error = 0
        self.can_timeout_ms = 500
        self.accel = 20.0
        self.current_pi = (0.03, 200.0)
        self.speed_pi = (0.006, 0.1)
        self.position_pd = (0.006, 0.00004)
        self.kt_calib = 0
        self.zero_offset = 0.0
        self.hw = (1, 2, 0)
        self.sw = (2, 5, 1)
        self.uuid = bytes(range(0x10, 0x1C))
        self.J = 0.25  # kg·m² (출력축 환산)
        self.b = 0.8  # Nm/(rad/s)
        self.cmd: dict | None = None
        self.last_cmd_t: float | None = None
        self.t = time.perf_counter()

    # -- 동역학 ---------------------------------------------------------------
    @property
    def pos_deg(self) -> float:
        return math.degrees(self.pos_rad)

    @property
    def vel_rpm(self) -> float:
        return self.w * RPM

    def timed_out(self, now: float) -> bool:
        if self.cmd is None or self.last_cmd_t is None:
            return True
        return self.can_timeout_ms > 0 and (now - self.last_cmd_t) * 1000 > self.can_timeout_ms

    def step(self, now: float) -> None:
        dt_total = now - self.t
        if dt_total <= 0:
            return
        if dt_total > 1.0:
            dt_total = 1.0
        self.t = now
        n = max(1, int(dt_total / 0.001))
        dt = dt_total / n
        for _ in range(n):
            self._substep(dt, now)

    def _substep(self, dt: float, now: float) -> None:
        w = self.w
        cur_max = max(abs(self.limits.cur_min), abs(self.limits.cur_max))
        c = self.cmd
        if self.error or self.timed_out(now):
            torque = -3.0 * w  # 정지 (자유 감속 + 약한 제동)
            cur = 0.0
        else:
            m = c["mode"]
            torque = 0.0
            if m == P.Mode.CURRENT_TORQUE:
                ctrl = c["ctrl"]
                if ctrl == P.CtrlStatus.CURRENT:
                    torque = self.kt * c["value"]
                elif ctrl == P.CtrlStatus.TORQUE:
                    torque = c["value"]
                else:
                    torque = -10.0 * w
            elif m == P.Mode.SERVO_SPEED:
                w_t = c["speed_rpm"] / RPM
                torque = self._track_speed(w_t, w, c["current_limit_a"])
            elif m == P.Mode.SERVO_POSITION:
                err = math.radians(c["pos_deg"]) - self.pos_rad
                vmax = c["speed_rpm"] / RPM
                v_des = math.copysign(min(vmax, math.sqrt(2 * max(self.accel, 0.1) * abs(err)), 10.0 * abs(err)), err)
                torque = self._track_speed(v_des, w, c["current_limit_a"])
            elif m == P.Mode.FORCE_POSITION:
                torque = c["kp"] * (c["pos_rad"] - self.pos_rad) + c["kd"] * (c["vel_rad_s"] - w) + c["torque_nm"]
            cur = max(-cur_max, min(cur_max, torque / self.kt))
            torque = cur * self.kt
        self.cur = cur
        alpha = (torque - self.b * w) / self.J
        w += alpha * dt
        wmax = self.max_speed_rpm / RPM
        w = max(-wmax, min(wmax, w))
        self.w = w
        self.pos_rad += w * dt
        self.temp += (cur * cur * 2e-4 - (self.temp - 32.0) * 0.01) * dt
        self.mos += (abs(cur) * 5e-3 - (self.mos - 35.0) * 0.01) * dt

    def _track_speed(self, w_t: float, w: float, cur_limit: float) -> float:
        tau = self.J * (w_t - w) / 0.03 + self.b * w
        lim = abs(cur_limit) * self.kt
        return max(-lim, min(lim, tau))

    # -- 프로토콜 -------------------------------------------------------------
    def feedback(self, ack: int) -> bytes | None:
        e = self.error
        if ack == 1:
            return P.make_feedback_type1(e, self.pos_rad, self.w, self.cur, self.temp, self.mos, self.limits)
        if ack == 2:
            return P.make_feedback_type2(e, self.pos_deg, self.cur, self.temp)
        if ack == 3:
            return P.make_feedback_type3(e, self.vel_rpm, self.cur, self.temp)
        return None

    def handle(self, can_id: int, data: bytes, now: float) -> list[tuple[int, bytes]]:
        if can_id == P.CONFIG_CAN_ID:
            return self._handle_system(bytes(data))
        if can_id != self.motor_id or not data:
            return []
        c = P.decode_command(data, self.limits)
        m = c.get("mode")
        mid = self.motor_id
        if m in (P.Mode.FORCE_POSITION, P.Mode.SERVO_POSITION, P.Mode.SERVO_SPEED, P.Mode.CURRENT_TORQUE):
            self.cmd = c
            self.last_cmd_t = now
            fb = self.feedback(c.get("ack", 0))
            return [(mid, fb)] if fb else []
        if m == P.Mode.CONFIG:
            if c["code"] == P.ConfigCode.ACCELERATION and data[0] not in self.accel_reply_byte0:
                return []  # 9.2.1: 응답 상태가 맞지 않으면 응답 없음, 설정 실패
            return self._handle_config(c["code"], c["payload"])
        if m == P.Mode.QUERY:
            if data[0] not in self.accept_query_byte0:
                return []
            return [(mid, r) for r in self._handle_query(c["code"])]
        return []

    def _handle_system(self, d: bytes) -> list[tuple[int, bytes]]:
        if len(d) < 4 or d[2] != 0x00:
            return []
        cmd = d[3]
        mid = self.motor_id
        idb = bytes((mid >> 8, mid & 0xFF))
        if d[0] == 0xFF and d[1] == 0xFF and cmd == 0x82:
            return [(P.CONFIG_CAN_ID, bytes((0xFF, 0xFF, 0x01)) + idb)]
        if d[0] == 0x7F and d[1] == 0x7F and cmd == 0x05:
            self.motor_id = 1
            return [(P.CONFIG_CAN_ID, bytes((0x7F, 0x7F, 0x01, 0x05, 0x7F, 0x7F)))]
        if ((d[0] << 8) | d[1]) != mid:
            return []
        if cmd == 0x03:
            if abs(self.vel_rpm) > 1.0 or self.error:
                return [(P.CONFIG_CAN_ID, idb + b"\x01\x00")]
            off = 0.0
            if len(d) >= 6:
                v = (d[4] << 8) | d[5]
                off = (v - 0x10000 if v & 0x8000 else v) / 100.0
            self.pos_rad = math.radians(off)
            return [(P.CONFIG_CAN_ID, idb + b"\x01\x03")]
        if cmd == 0x04 and len(d) >= 6:
            new = (d[4] << 8) | d[5]
            self.motor_id = new
            return [(P.CONFIG_CAN_ID, bytes((new >> 8, new & 0xFF, 0x01, 0x04)))]
        return []

    def _handle_config(self, code: int, p: bytes) -> list[tuple[int, bytes]]:
        C = P.ConfigCode

        def u16(i):
            return (p[i] << 8) | p[i + 1]

        def s16(i):
            v = u16(i)
            return v - 0x10000 if v & 0x8000 else v

        try:
            if code == C.ACCELERATION:
                self.accel = u16(0) / 100.0
            elif code == C.KT:
                self.kt = u16(0) / 100.0
            elif code in P.PVT_RANGE_SCALE:
                sc = P.PVT_RANGE_SCALE[code]
                nm = {C.PVT_KP: "kp", C.PVT_KD: "kd", C.PVT_POS: "pos", C.PVT_SPD: "spd", C.PVT_TOR: "tor", C.PVT_CUR: "cur"}[code]
                self.limits = self.limits.with_(**{f"{nm}_min": s16(0) / sc, f"{nm}_max": s16(2) / sc})
            elif code == C.CAN_TIMEOUT:
                self.can_timeout_ms = u16(0)
            elif code == C.CURRENT_PI:
                self.current_pi = (u16(0) / 10000.0, u16(2) / 10.0)
            elif code == C.SPEED_PI:
                self.speed_pi = (u16(0) / 1e5, u16(2) / 1e5)
            elif code == C.POSITION_PD:
                self.position_pd = (u16(0) / 1e5, u16(2) / 1e5)
            elif code == C.KT_CALIB_ENABLE:
                self.kt_calib = p[0]
            elif code == C.ZERO_OFFSET:
                self.zero_offset = s16(0) / 100.0
            elif code == C.COMM_MODE:
                pass
            else:
                return [(self.motor_id, bytes(((4 << 5) | self.error, code, 0)))]
        except IndexError:
            return [(self.motor_id, bytes(((4 << 5) | self.error, code, 0)))]
        return [(self.motor_id, bytes((0xFF, 0xFE, code)) + bytes(p))]

    def _handle_query(self, code: int) -> list[bytes]:
        Q = P.QueryCode
        e = self.error
        lim = self.limits
        if code == Q.POSITION:
            return [P.make_query_float(e, code, self.pos_deg)]
        if code == Q.SPEED:
            return [P.make_query_float(e, code, self.vel_rpm)]
        if code == Q.CURRENT:
            return [P.make_query_float(e, code, self.cur)]
        if code == Q.POWER:
            return [P.make_query_float(e, code, abs(self.cur * self.kt * self.w) + self.cur**2 * 0.05 + 2.0)]
        if code == Q.ACCELERATION:
            return [P.make_query_u16(e, code, int(round(self.accel * 100)))]
        if code == Q.KT:
            return [P.make_query_u16(e, code, int(round(self.kt * 100)))]
        pairs = {
            Q.PVT_KP: (lim.kp_min, lim.kp_max, 1),
            Q.PVT_KD: (lim.kd_min, lim.kd_max, 1),
            Q.PVT_POS: (lim.pos_min, lim.pos_max, 100),
            Q.PVT_SPD: (lim.spd_min, lim.spd_max, 100),
            Q.PVT_TOR: (lim.tor_min, lim.tor_max, 10),
            Q.PVT_CUR: (lim.cur_min, lim.cur_max, 10),
        }
        if code in pairs:
            lo, hi, sc = pairs[code]
            return [P.make_query_pair(e, code, int(round(lo * sc)), int(round(hi * sc)))]
        if code == Q.MCU_UUID:
            return [bytes((0xA0 | e, code, i + 1)) + self.uuid[4 * i : 4 * i + 4] for i in range(3)]
        if code == Q.VERSION:
            return [bytes((0xA0 | e, code)) + bytes(self.sw) + bytes(self.hw)]  # 10.5: 소프트웨어 먼저
        if code == Q.CAN_TIMEOUT:
            return [P.make_query_u16(e, code, self.can_timeout_ms)]
        if code == Q.CURRENT_PI:
            return [P.make_query_pair(e, code, int(round(self.current_pi[0] * 1e4)), int(round(self.current_pi[1] * 10)))]
        if code == Q.SPEED_PI:
            return [P.make_query_pair(e, code, int(round(self.speed_pi[0] * 1e5)), int(round(self.speed_pi[1] * 1e5)))]
        if code == Q.POSITION_PD:
            return [P.make_query_pair(e, code, int(round(self.position_pd[0] * 1e5)), int(round(self.position_pd[1] * 1e5)))]
        if code == Q.KT_CALIB_ENABLE:
            return [bytes((0xA0 | e, code, self.kt_calib))]
        if code == Q.BRAKE_STATUS:
            return [bytes((0xA0 | e, code, 0))]
        if code == Q.ZERO_OFFSET:
            return [P.make_query_u16(e, code, int(round(self.zero_offset * 100)))]
        if code == Q.ENCODER:
            raw = int(round(((self.pos_deg + 180) % 360 - 180) * 100)) & 0xFFFF
            return [bytes((0xA0 | e, code, 1)) + struct.pack(">HH", raw, raw)]
        return []


class SimTransport(Transport):
    def __init__(self, motor: SimMotor | None = None, latency_s: float = 0.0006, read_timeout: float = 0.01, seed: int = 0):
        self.motor = motor or SimMotor()
        self.latency_s = latency_s
        self.read_timeout = read_timeout
        self.description = tr("SIM (가상 모듈/모터)")
        self._open = False
        self._cond = threading.Condition()
        self._rx = bytearray()
        self._pending: deque[tuple[float, bytes]] = deque()
        self._dec = FrameDecoder()
        self._rng = random.Random(seed)
        # --- 장애 주입 ---
        self.drop_responses_until = 0.0  # perf_counter 시각까지 응답 없음 (모듈↔모터 끊김 재현)
        self.noise_probability = 0.0  # read 마다 잡음 바이트 삽입 확률
        self.fail_reads = 0  # 다음 N 번 read 에서 포트 오류 (장치 분리 재현)
        self.fail_opens = 0  # 다음 N 번 open 실패
        # --- 관측 ---
        self.command_log: deque[tuple[float, int, int]] = deque(maxlen=200_000)  # (t, can_id, mode)

    # -- 장애 주입 helpers
    def drop_responses(self, seconds: float) -> None:
        self.drop_responses_until = time.perf_counter() + seconds

    def unplug(self, reads: int = 1) -> None:
        self.fail_reads = reads

    # -- Transport
    def open(self) -> None:
        if self.fail_opens > 0:
            self.fail_opens -= 1
            raise TransportError("sim: open failed")
        with self._cond:
            self._open = True
            self._rx.clear()
            self._pending.clear()
            self._dec.reset()

    def close(self) -> None:
        with self._cond:
            self._open = False
            self._cond.notify_all()

    @property
    def is_open(self) -> bool:
        return self._open

    def write(self, data: bytes) -> None:
        if not self._open:
            raise TransportError("sim: closed")
        now = time.perf_counter()
        with self._cond:
            self.motor.step(now)
            for f in self._dec.feed(data, now):
                self.command_log.append((now, f.can_id, (f.data[0] >> 5) if f.data else -1))
                resps = self.motor.handle(f.can_id, f.data, now)
                if now < self.drop_responses_until:
                    continue
                for cid, payload in resps:
                    self._pending.append((now + self.latency_s, encode_frame(cid, payload)))
            self._cond.notify_all()

    def read(self) -> bytes:
        if self.fail_reads > 0:
            self.fail_reads -= 1
            with self._cond:
                self._open = False
            raise TransportError("sim: device removed")
        deadline = time.perf_counter() + self.read_timeout
        with self._cond:
            while True:
                if not self._open:
                    raise TransportError("sim: closed")
                now = time.perf_counter()
                self.motor.step(now)
                while self._pending and self._pending[0][0] <= now:
                    self._rx += self._pending.popleft()[1]
                if self._rx:
                    out = bytes(self._rx)
                    self._rx.clear()
                    if self.noise_probability and self._rng.random() < self.noise_probability:
                        noise = bytes(self._rng.randrange(256) for _ in range(self._rng.randint(1, 6)))
                        out = noise + out if self._rng.random() < 0.5 else out + noise
                    return out
                if now >= deadline:
                    return b""
                nxt = self._pending[0][0] if self._pending else deadline
                self._cond.wait(max(0.0002, min(deadline, nxt) - now))
