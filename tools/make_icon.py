"""exe 아이콘 파일 생성: assets/encos.ico (16~256 px), assets/encos_256.png

    python -m tools.make_icon

그림은 encos_gui/icon.py 에 있다. 아이콘 모양을 바꾸면 이 명령을 다시 실행하고 결과 파일을 커밋한다.
(.ico 는 256 px 만 PNG, 나머지는 호환성이 좋은 32비트 비트맵으로 넣는다.)
"""

from __future__ import annotations

import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICO_PATH = os.path.join(ROOT, "assets", "encos.ico")
PNG_PATH = os.path.join(ROOT, "assets", "encos_256.png")


def _png_bytes(img) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def _dib_bytes(img) -> bytes:
    """ICO 안의 32비트 BGRA 비트맵 (BITMAPINFOHEADER + 아래→위 픽셀 + AND 마스크)."""
    from PySide6.QtGui import QImage

    img = img.convertToFormat(QImage.Format_ARGB32)  # 메모리 순서 B,G,R,A (리틀 엔디언)
    w, h = img.width(), img.height()
    bpl = img.bytesPerLine()
    raw = bytes(img.constBits())
    rows = [raw[y * bpl : y * bpl + 4 * w] for y in range(h)]
    xor = b"".join(reversed(rows))
    and_mask = bytes(((w + 31) // 32) * 4 * h)  # 0 = 알파 채널을 따름
    header = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(xor) + len(and_mask), 0, 0, 0, 0)
    return header + xor + and_mask


def write_ico(path: str, images) -> None:
    entries = []
    for img in images:
        data = _png_bytes(img) if img.width() >= 256 else _dib_bytes(img)
        entries.append((img.width(), img.height(), data))
    out = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    body = b""
    for w, h, data in entries:
        out += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(out + body)


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, ROOT)
    from PySide6.QtGui import QGuiApplication

    _app = QGuiApplication.instance() or QGuiApplication([])
    from encos_gui.icon import ICON_SIZES, draw_icon

    write_ico(ICO_PATH, [draw_icon(s) for s in ICON_SIZES])
    draw_icon(256).save(PNG_PATH)
    print(f"{ICO_PATH} ({', '.join(str(s) for s in ICON_SIZES)} px)")
    print(PNG_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
