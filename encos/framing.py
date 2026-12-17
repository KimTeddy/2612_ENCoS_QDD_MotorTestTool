"""ENCoS USB-CAN 모듈 시리얼 프레이밍 (0xAA 프로토콜).

프레임: 0xAA | ID_H | ID_L | LEN | DATA[0..8] | CHECKSUM
  LEN      = 전체 프레임 길이 = DATA 길이 + 5
  CHECKSUM = (0xAA + ID_H + ID_L + LEN + sum(DATA)) & 0xFF

디코더는 바이트 스트림이 임의로 쪼개지거나 잡음/손상 바이트가 섞여도
다음 정상 프레임에서 재동기화한다 (헤더 후보 1바이트씩 전진).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

HEADER = 0xAA
MAX_DATA = 8
MIN_FRAME = 5
MAX_FRAME = MAX_DATA + 5
MAX_STD_ID = 0x7FF


@dataclass(frozen=True)
class CanFrame:
    can_id: int
    data: bytes
    t: float = field(default=0.0, compare=False)  # time.perf_counter() 수신 시각

    def hex(self) -> str:
        return f"{self.can_id:03X} [{len(self.data)}] {self.data.hex(' ').upper()}"


def encode_frame(can_id: int, data: bytes) -> bytes:
    data = bytes(data)
    if len(data) > MAX_DATA:
        raise ValueError(f"CAN data too long: {len(data)} > {MAX_DATA}")
    if not 0 <= can_id <= MAX_STD_ID:
        raise ValueError(f"standard CAN id out of range: {can_id:#x}")
    frame = bytearray((HEADER, (can_id >> 8) & 0xFF, can_id & 0xFF, len(data) + 5))
    frame += data
    frame.append(sum(frame) & 0xFF)
    return bytes(frame)


@dataclass
class DecoderStats:
    frames: int = 0
    checksum_errors: int = 0
    length_errors: int = 0
    id_errors: int = 0
    resync_bytes: int = 0  # 버린 바이트 수


class FrameDecoder:
    def __init__(self, max_buffer: int = 8192):
        self._buf = bytearray()
        self._max_buffer = max_buffer
        self.stats = DecoderStats()

    def reset(self) -> None:
        self._buf.clear()

    def feed(self, chunk: bytes, t: float | None = None) -> list[CanFrame]:
        if t is None:
            t = time.perf_counter()
        buf = self._buf
        buf += chunk
        out: list[CanFrame] = []
        st = self.stats
        while True:
            n = len(buf)
            if n == 0:
                break
            if buf[0] != HEADER:
                idx = buf.find(HEADER)
                drop = n if idx < 0 else idx
                del buf[:drop]
                st.resync_bytes += drop
                continue
            if n < 4:
                break
            total = buf[3]
            if not MIN_FRAME <= total <= MAX_FRAME:
                st.length_errors += 1
                del buf[:1]
                st.resync_bytes += 1
                continue
            can_id = (buf[1] << 8) | buf[2]
            if can_id > MAX_STD_ID:
                st.id_errors += 1
                del buf[:1]
                st.resync_bytes += 1
                continue
            if n < total:
                break
            if (sum(buf[: total - 1]) & 0xFF) != buf[total - 1]:
                st.checksum_errors += 1
                del buf[:1]
                st.resync_bytes += 1
                continue
            out.append(CanFrame(can_id, bytes(buf[4 : total - 1]), t))
            del buf[:total]
            st.frames += 1
        if len(buf) > self._max_buffer:  # 이론상 도달 불가, 방어용
            st.resync_bytes += len(buf)
            buf.clear()
        return out
