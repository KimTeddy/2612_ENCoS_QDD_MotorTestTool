"""앱 아이콘: exe 용 .ico 파일 구조와 창 아이콘."""

import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICO = os.path.join(ROOT, "assets", "encos.ico")


def _app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if sys.platform == "win32":
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_ico_file_has_all_sizes():
    from encos_gui.icon import ICON_SIZES

    data = open(ICO, "rb").read()
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind) == (0, 1) and count == len(ICON_SIZES)
    sizes = []
    for i in range(count):
        w, h, _c, _r, planes, bpp, size, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        assert planes == 1 and bpp == 32 and offset + size <= len(data)
        sizes.append(w or 256)
    assert sorted(sizes) == sorted(ICON_SIZES)


def test_ico_readable_and_window_icon():
    _app()
    from PySide6.QtGui import QImageReader

    from encos_gui.icon import ICON_SIZES, app_icon

    r = QImageReader(ICO)
    assert r.imageCount() == len(ICON_SIZES)
    img = r.read()
    assert not img.isNull()
    avail = {s.width() for s in app_icon().availableSizes()}
    assert {16, 32, 48, 256} <= avail
