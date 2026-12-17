"""전송 계층: 실제 시리얼 포트(pyserial) 또는 시뮬레이터.

Bus 는 Transport 인터페이스만 사용한다. read() 는 짧은 타임아웃으로 블로킹하며
데이터가 없으면 b"" 를 반환한다. 포트 오류는 예외로 올려 Bus 가 재연결을 처리한다.
"""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass


class TransportError(Exception):
    """복구 불가능한 포트 오류 (분리, 장치 제거 등)."""


class TransportWriteTimeout(Exception):
    """일시적 쓰기 타임아웃 (포트는 유지)."""


class Transport(ABC):
    description: str = ""

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @property
    @abstractmethod
    def is_open(self) -> bool: ...

    @abstractmethod
    def read(self) -> bytes:
        """최대 read_timeout 동안 대기, 수신 바이트(없으면 b"") 반환."""

    @abstractmethod
    def write(self, data: bytes) -> None: ...


@dataclass
class PortInfo:
    device: str
    description: str
    hwid: str

    def label(self) -> str:
        return f"{self.device} — {self.description}"


def list_ports() -> list[PortInfo]:
    try:
        from serial.tools import list_ports as lp
    except ImportError:  # pragma: no cover
        return []
    ports = [PortInfo(p.device, p.description or "", p.hwid or "") for p in lp.comports()]

    def key(p: PortInfo):
        d = p.device
        num = "".join(ch for ch in d if ch.isdigit())
        return (d.rstrip("0123456789"), int(num) if num else 0)

    return sorted(ports, key=key)


class SerialTransport(Transport):
    def __init__(
        self,
        port: str,
        baudrate: int = 115200,
        read_timeout: float = 0.01,
        write_timeout: float = 0.2,
    ):
        self.port = port
        self.baudrate = baudrate
        self.read_timeout = read_timeout
        self.write_timeout = write_timeout
        self._ser = None
        self.description = f"{port} @ {baudrate}"

    def open(self) -> None:
        import serial

        self.close()
        try:
            ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self.read_timeout,
                write_timeout=self.write_timeout,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
            )
        except (serial.SerialException, OSError, ValueError) as e:
            raise TransportError(str(e)) from e
        if sys.platform == "win32":
            try:
                ser.set_buffer_size(rx_size=1 << 16, tx_size=1 << 13)
            except Exception:
                pass
        try:
            ser.reset_input_buffer()
        except Exception:
            pass
        self._ser = ser

    def close(self) -> None:
        ser, self._ser = self._ser, None
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass

    @property
    def is_open(self) -> bool:
        ser = self._ser
        return ser is not None and ser.is_open

    def read(self) -> bytes:
        import serial

        ser = self._ser
        if ser is None:
            raise TransportError("port closed")
        try:
            n = ser.in_waiting
            return ser.read(n if n > 0 else 1)
        except (serial.SerialException, OSError, TypeError, AttributeError) as e:
            raise TransportError(str(e)) from e

    def write(self, data: bytes) -> None:
        import serial

        ser = self._ser
        if ser is None:
            raise TransportError("port closed")
        try:
            ser.write(data)
        except serial.SerialTimeoutException as e:
            raise TransportWriteTimeout(str(e)) from e
        except (serial.SerialException, OSError, TypeError, AttributeError) as e:
            raise TransportError(str(e)) from e
