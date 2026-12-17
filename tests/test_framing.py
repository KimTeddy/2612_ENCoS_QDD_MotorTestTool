import random

import pytest

from encos.framing import CanFrame, FrameDecoder, encode_frame


def test_encode_frame_layout():
    f = encode_frame(0x001, bytes.fromhex("41 42 48 00 00 00 64"))
    assert f[:4] == bytes((0xAA, 0x00, 0x01, 12))
    assert f[-1] == sum(f[:-1]) & 0xFF
    assert len(f) == 12


def test_encode_frame_limits():
    with pytest.raises(ValueError):
        encode_frame(0x800, b"\x00")
    with pytest.raises(ValueError):
        encode_frame(1, bytes(9))
    assert encode_frame(0x7FF, b"") == bytes((0xAA, 0x07, 0xFF, 5, (0xAA + 0x07 + 0xFF + 5) & 0xFF))


def test_decode_simple_and_split():
    frames = [encode_frame(1, bytes([i] * (i % 9))) for i in range(30)]
    stream = b"".join(frames)
    dec = FrameDecoder()
    out = []
    i = 0
    rnd = random.Random(1)
    while i < len(stream):
        n = rnd.randint(1, 7)
        out += dec.feed(stream[i : i + n])
        i += n
    assert [f.data for f in out] == [bytes([i] * (i % 9)) for i in range(30)]
    assert dec.stats.checksum_errors == 0 and dec.stats.resync_bytes == 0


def test_decode_with_noise_and_corruption():
    good1 = encode_frame(0x001, bytes.fromhex("20 00 00 00 00 7D 01 91"))
    good2 = encode_frame(0x001, bytes.fromhex("62 01 2C"))
    bad = bytearray(encode_frame(0x001, bytes.fromhex("61 01 F4")))
    bad[-1] ^= 0xFF  # 체크섬 손상
    noise = bytes((0x00, 0xAA, 0x13, 0xAA, 0xAA, 0x55, 0xAA, 0x00))
    dec = FrameDecoder()
    out = dec.feed(noise + good1 + bytes(bad) + noise + good2)
    assert [f.data.hex() for f in out] == ["20000000007d0191", "62012c"]
    assert dec.stats.checksum_errors >= 1
    assert dec.stats.resync_bytes > 0


def test_decode_random_fuzz_recovers():
    rnd = random.Random(7)
    dec = FrameDecoder()
    payloads = []
    stream = bytearray()
    for k in range(500):
        if rnd.random() < 0.2:
            stream += bytes(rnd.randrange(256) for _ in range(rnd.randint(1, 20)))
        p = bytes(rnd.randrange(256) for _ in range(rnd.randint(0, 8)))
        payloads.append(p)
        stream += encode_frame(rnd.randint(1, 0x7FF), p)
    out = []
    for i in range(0, len(stream), 11):
        out += dec.feed(bytes(stream[i : i + 11]))
    got = [f.data for f in out]
    # 잡음 속 우연한 가짜 프레임은 있을 수 있으나, 정상 프레임은 대부분 복원돼야 한다
    recovered = sum(1 for p in payloads if p in got)
    assert recovered >= 0.97 * len(payloads)


def test_canframe_hex():
    assert CanFrame(1, b"\x62\x01\x2c").hex() == "001 [3] 62 01 2C"
