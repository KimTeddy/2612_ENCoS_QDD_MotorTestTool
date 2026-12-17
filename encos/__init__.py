"""ENCoS QDD 모터 (EC-A13715-P1-12.67 등) 파이썬 드라이버.

구성:
    models     모터 모델 / PVT 범위 (매뉴얼 Table 9-1)
    protocol   CAN 페이로드 인코딩·디코딩 (I/O 없음)
    framing    USB-CAN 모듈 0xAA 시리얼 프레이밍
    transport  시리얼 포트 / 시뮬레이터 전송 계층
    bus        송수신 스레드, 요청-응답 매칭, 자동 재연결, 통계
    motor      모터 제어 API + 백그라운드 keepalive 제어 루프
    simulator  가상 모듈+모터 (하드웨어 없이 테스트)
    recorder   CSV 데이터 기록, raw 프레임 로그

사용 예:
    from encos import Bus, Motor, ServoPosition
    with Bus("COM5") as bus:
        m = Motor(bus, motor_id=1)
        m.start()
        ...
"""

from . import models, protocol
from .bus import Bus, EventLog
from .models import DEFAULT_MODEL, EC_A13715_P1_12_67, MODELS, MotorModel, PVTLimits
from .motor import (
    ControlMode,
    Current,
    ForcePosition,
    Link,
    Motor,
    MotorNotReady,
    MotorSnapshot,
    SafetyLimits,
    ServoPosition,
    ServoSpeed,
    Torque,
    Waveform,
)
from .transport import SerialTransport, list_ports

__version__ = "0.1.0"

__all__ = [
    "models",
    "protocol",
    "Bus",
    "EventLog",
    "Motor",
    "MotorNotReady",
    "MotorSnapshot",
    "ControlMode",
    "Link",
    "ForcePosition",
    "ServoPosition",
    "ServoSpeed",
    "Current",
    "Torque",
    "Waveform",
    "SafetyLimits",
    "MotorModel",
    "PVTLimits",
    "MODELS",
    "DEFAULT_MODEL",
    "EC_A13715_P1_12_67",
    "SerialTransport",
    "list_ports",
]
