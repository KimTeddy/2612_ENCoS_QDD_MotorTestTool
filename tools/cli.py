"""ENCoS 모터 명령줄 도구.

예)
  python -m tools.cli ports
  python -m tools.cli --port COM5 id
  python -m tools.cli --port COM5 --id 1 ping --count 500
  python -m tools.cli --port COM5 --id 1 query
  python -m tools.cli --port COM5 --id 1 monitor
  python -m tools.cli --port COM5 --id 1 run --mode speed --value 10 --current-limit 5 --duration 5
  python -m tools.cli --port COM5 --id 1 run --mode speed --value 0 --duration 1800 --report 10 --raw-log
  python -m tools.cli --sim run --mode position --value 90 --speed 30
"""

from __future__ import annotations

import argparse
import logging
import math
import sys
import time

from encos import protocol as P
from encos.bus import Bus
from encos.models import DEFAULT_MODEL, MODELS
from encos.motor import (
    Current,
    ForcePosition,
    Link,
    LINK_TEXT_KO,
    MODE_TEXT_KO,
    Motor,
    MotorNotReady,
    SafetyLimits,
    ServoPosition,
    ServoSpeed,
    Torque,
    Waveform,
)
from encos.recorder import DEFAULT_RECORD_FIELDS, RECORD_FIELDS, CsvRecorder, RawFrameLogger
from encos.transport import list_ports


def _fmt(v, fmt=".2f", unit=""):
    return "-" if v is None else f"{v:{fmt}}{unit}"


def status_line(m: Motor) -> str:
    s = m.snapshot()
    c = s.comm
    return (
        f"[{LINK_TEXT_KO[s.link]}|{MODE_TEXT_KO[s.mode]}] "
        f"pos={_fmt(s.position_deg, '8.2f', '°')} spd={_fmt(s.speed_rpm, '7.2f', 'rpm')} "
        f"I={_fmt(s.current_a, '6.2f', 'A')} T={_fmt(s.motor_temp_c, '.1f', '°C')}/{_fmt(s.mos_temp_c, '.1f', '°C')} "
        f"err={s.error}({s.error_text}) | tx={c.requests} resp={c.response_rate_recent * 100:5.1f}% "
        f"rtt={c.rtt_avg_ms:.2f}/{c.rtt_max_ms:.1f}ms gap_max={c.max_gap_ms:.1f}ms rate={c.send_rate_hz:.0f}Hz lost={c.lost_count}"
    )


def make_bus(args) -> Bus:
    if args.sim:
        from encos.simulator import SimMotor, SimTransport

        return Bus(transport=SimTransport(SimMotor(motor_id=args.id, model=MODELS[args.model])))
    if not args.port:
        sys.exit("--port 를 지정하세요 (python -m tools.cli ports 로 확인)")
    return Bus(port=args.port, baudrate=args.baud)


def make_motor(args, bus: Bus) -> Motor:
    safety = SafetyLimits(
        max_current_a=args.max_current, max_torque_nm=args.max_torque, max_speed_rpm=args.max_speed
    )
    return Motor(bus, motor_id=args.id, model=MODELS[args.model], rate_hz=args.rate, safety=safety)


def wait_online(m: Motor, timeout: float = 3.0) -> bool:
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if m.link == Link.ONLINE:
            return True
        time.sleep(0.02)
    return False


# ---------------------------------------------------------------------------


def cmd_ports(args) -> int:
    ports = list_ports()
    if not ports:
        print("시리얼 포트 없음")
    for p in ports:
        print(f"{p.device:8s} {p.description}  [{p.hwid}]")
    return 0


def cmd_id(args) -> int:
    with make_bus(args) as bus:
        m = make_motor(args, bus)
        mid = m.query_id()
        print(f"모터 ID: {mid}" if mid is not None else "응답 없음")
        m.close(release=False)
        return 0 if mid is not None else 1


def cmd_ping(args) -> int:
    with make_bus(args) as bus:
        m = make_motor(args, bus)
        mid = m.motor_id
        rtts = []
        miss = 0
        period = 1.0 / args.ping_rate
        prefix = P.QUERY_BYTE0_DEFAULT
        for i in range(args.count):
            t0 = time.perf_counter()
            r = bus.request(
                mid,
                P.encode_query(1, prefix),
                lambda f: f.can_id == mid and len(f.data) >= 2 and f.data[0] >> 5 == 5,
                timeout=0.05,
            )
            if r is None:
                miss += 1
                if i == 2 and not rtts:
                    prefix = 0xE0 if prefix == 0xE1 else 0xE1
            else:
                rtts.append((r.t - t0) * 1000)
            dt = period - (time.perf_counter() - t0)
            if dt > 0:
                time.sleep(dt)
        n = args.count
        print(f"요청 {n}, 응답 {n - miss} ({(n - miss) / n * 100:.1f}%), 조회 접두 0x{prefix:02X}")
        if rtts:
            rtts.sort()
            print(
                f"RTT ms: 평균 {sum(rtts) / len(rtts):.2f}, 중앙 {rtts[len(rtts) // 2]:.2f}, "
                f"99% {rtts[int(len(rtts) * 0.99) - 1]:.2f}, 최대 {rtts[-1]:.2f}"
            )
        print(f"버스 통계: {bus.stats()}")
        m.close(release=False)
        return 0 if miss < n else 1


def cmd_query(args) -> int:
    with make_bus(args) as bus:
        m = make_motor(args, bus)
        m.start()
        if not wait_online(m):
            print(f"모터 응답 없음 ({LINK_TEXT_KO[m.link]}). ID/전원/배선 확인. 'id' 명령으로 ID 조회 가능.")
            m.close(release=False)
            return 1
        sync = m.sync_limits()
        print(f"PVT 범위 (모터 값): {sync.limits}")
        print(f"Kt = {sync.kt}")
        if sync.diffs:
            print("모델 기본값과 다름:", ", ".join(sync.diffs))
        for code, r in m.query_all().items():
            name = P.QUERY_NAMES_KO.get(code, str(code))
            print(f"  [{code:2d}] {name:24s}: {r.value if r is not None else '응답 없음'}")
        m.close(release=False)
        return 0


def cmd_monitor(args) -> int:
    with make_bus(args) as bus:
        m = make_motor(args, bus)
        m.start()
        print("Ctrl+C 로 종료")
        try:
            end = time.perf_counter() + args.duration if args.duration else math.inf
            while time.perf_counter() < end:
                print(status_line(m))
                time.sleep(args.interval)
        except KeyboardInterrupt:
            pass
        m.close(release=False)
        return 0


def build_setpoint(args, m: Motor):
    v = args.value
    if args.mode == "position":
        return ServoPosition(pos_deg=v, speed_rpm=args.speed, current_limit_a=args.current_limit)
    if args.mode == "speed":
        return ServoSpeed(speed_rpm=v, current_limit_a=args.current_limit)
    if args.mode == "current":
        return Current(current_a=v)
    if args.mode == "torque":
        return Torque(torque_nm=v)
    if args.mode == "fph":
        return ForcePosition(kp=args.kp, kd=args.kd, pos_rad=math.radians(v), vel_rad_s=0.0, torque_nm=args.tff)
    raise ValueError(args.mode)


def cmd_run(args) -> int:
    # CSV 설정은 포트를 열기 전에 검사 (잘못된 열 이름/주파수는 안내만 하고 끝냄)
    if args.csv:
        try:
            CsvRecorder(None, args.csv_fields.split(","), args.csv_rate, args.csv_dir)
        except ValueError as e:
            print(f"CSV 설정 오류: {e}")
            return 2
    with make_bus(args) as bus:
        m = make_motor(args, bus)
        raw = RawFrameLogger(bus) if args.raw_log else None
        rec = CsvRecorder(m, args.csv_fields.split(","), args.csv_rate, args.csv_dir) if args.csv else None
        rec_started = False
        rec_failed_shown = False
        if raw:
            raw.start()
            print(f"raw 로그: {raw.path}")
        m.start()
        try:
            if not wait_online(m):
                print(f"모터 응답 없음 ({LINK_TEXT_KO[m.link]})")
                return 1
            m.sync_limits()
            sp = build_setpoint(args, m)
            if args.mode == "fph":
                cur = m.snapshot().position_deg or 0.0
                if not abs(cur - args.value) <= 15 and not args.yes:  # NaN 도 여기서 걸림
                    print(f"현재 위치 {cur:.1f}° 와 목표 {args.value:.1f}° 차이가 큽니다. --yes 로 강행")
                    return 1
            if rec:  # 시작 확인을 통과한 뒤에 파일을 만든다 (거부되면 빈 CSV 가 남지 않게)
                try:
                    rec.start()
                except OSError as e:
                    print(f"CSV 파일을 만들 수 없습니다: {e}")
                    return 1
                rec_started = True
                print(f"CSV 기록: {rec.path}")
            m.enable(sp)
            if args.wave_amp:
                amp = math.radians(args.wave_amp) if args.mode == "fph" else args.wave_amp
                m.set_waveform(Waveform(args.wave, amp, args.wave_freq))
            print(f"[{MODE_TEXT_KO[m.mode]}] 시작 - Ctrl+C 로 정지")
            t_end = time.perf_counter() + args.duration
            next_rep = 0.0
            while time.perf_counter() < t_end:
                now = time.perf_counter()
                if now >= next_rep:
                    print(status_line(m))
                    next_rep = now + args.report
                if m.mode.value == "idle":
                    print("제어가 해제되었습니다 (통신 끊김 또는 오류). 로그를 확인하세요.")
                    break
                if rec and rec.error and not rec_failed_shown:
                    rec_failed_shown = True
                    print(f"CSV 파일 쓰기 실패로 기록이 멈췄습니다: {rec.error}")
                time.sleep(0.02)
        except KeyboardInterrupt:
            print("중단")
        except (MotorNotReady, ValueError) as e:  # ValueError: NaN 등 잘못된 목표값
            print(f"시작 불가: {e}")
            return 1
        finally:
            m.disable("CLI 종료")
            time.sleep(0.1)
            print(status_line(m))
            m.close()  # 제어 루프를 멈춘 뒤 0 A 로 끝냄 (낮은 --rate 에서도)
            if rec and rec_started:
                rec.stop()
                note = f", 쓰기 실패: {rec.error}" if rec.error else ""
                print(f"CSV 저장: {rec.path} ({rec.written} 행{note})")
            if raw:
                raw.stop()
        return 0


def main(argv=None) -> int:
    # 출력을 파일·파이프로 돌리면 stdout 은 시스템 코드 페이지(한국어 Windows: cp949)를 쓴다.
    # 거기 없는 문자 하나 때문에 예외가 나서 모터 동작이 중단되지 않게 '?' 로 바꿔 쓴다.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(prog="encos-cli", description="ENCoS 모터 CLI")
    ap.add_argument("--port", help="시리얼 포트 (예: COM5)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--id", type=int, default=1, help="모터 ID (기본 1)")
    ap.add_argument("--model", default=DEFAULT_MODEL.name, choices=sorted(MODELS))
    ap.add_argument("--sim", action="store_true", help="가상 모터 사용")
    ap.add_argument("--rate", type=float, default=200.0, help="제어 주기 Hz (20~1000, GUI 와 같은 범위)")
    ap.add_argument("--max-current", type=float, default=10.0, help="소프트 전류 제한 A")
    ap.add_argument("--max-torque", type=float, default=20.0, help="소프트 토크 제한 Nm")
    ap.add_argument("--max-speed", type=float, default=30.0, help="소프트 속도 제한 rpm")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("ports", help="시리얼 포트 목록")
    sub.add_parser("id", help="모터 ID 조회 (0x7FF)")
    p = sub.add_parser("ping", help="위치 조회 반복으로 응답률/RTT 측정")
    p.add_argument("--count", type=int, default=200)
    p.add_argument("--ping-rate", type=float, default=100.0)
    sub.add_parser("query", help="PVT 범위 및 전체 파라미터 조회")
    p = sub.add_parser("monitor", help="상태 모니터링 (모터 상태를 바꾸지 않음)")
    p.add_argument("--interval", type=float, default=0.2)
    p.add_argument("--duration", type=float, default=0.0)
    p = sub.add_parser("run", help="모드 실행 (종료 시 자동 해제)")
    p.add_argument("--mode", choices=["position", "speed", "current", "torque", "fph"], required=True)
    p.add_argument("--value", type=float, required=True, help="position/fph: deg, speed: rpm, current: A, torque: Nm")
    p.add_argument("--speed", type=float, default=10.0, help="서보 위치 모드 이동 속도 rpm")
    p.add_argument("--current-limit", type=float, default=5.0, help="서보 모드 전류 제한 A")
    p.add_argument("--kp", type=float, default=15.0)
    p.add_argument("--kd", type=float, default=0.5)
    p.add_argument("--tff", type=float, default=0.0, help="fph 전향 토크 Nm")
    p.add_argument("--wave", choices=["sine", "square", "triangle"], default="sine")
    p.add_argument("--wave-amp", type=float, default=0.0, help="파형 진폭 (value 와 같은 단위)")
    p.add_argument("--wave-freq", type=float, default=0.5)
    p.add_argument("--duration", type=float, default=5.0)
    p.add_argument("--report", type=float, default=0.5, help="상태 출력 간격 s")
    p.add_argument("--csv", action="store_true", help="CSV 데이터 기록 (고정 샘플링 주파수)")
    p.add_argument("--csv-rate", type=float, default=100.0, help="CSV 샘플링 주파수 Hz (기본 100)")
    p.add_argument(
        "--csv-fields",
        default=",".join(DEFAULT_RECORD_FIELDS),
        help="저장할 열과 순서, 쉼표로 구분. 가능: " + ",".join(f.name for f in RECORD_FIELDS),
    )
    p.add_argument("--csv-dir", default="data", help="CSV 저장 폴더 (기본 data)")
    p.add_argument("--raw-log", action="store_true", help="logs/ 에 raw CAN 프레임 기록")
    p.add_argument("--yes", action="store_true")

    args = ap.parse_args(argv)
    if not 20.0 <= args.rate <= 1000.0:  # 너무 느리면 모터 CAN 타임아웃(500 ms)에 가까워진다
        ap.error("--rate 는 20~1000 Hz 사이여야 합니다.")
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    handlers = {
        "ports": cmd_ports,
        "id": cmd_id,
        "ping": cmd_ping,
        "query": cmd_query,
        "monitor": cmd_monitor,
        "run": cmd_run,
    }
    try:
        return handlers[args.cmd](args)
    except Exception as e:
        from encos.transport import TransportError

        if isinstance(e, TransportError):
            print(f"포트 열기 실패: {e}")
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
