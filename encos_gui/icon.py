"""앱 아이콘: 파란 둥근 사각형 + 흰 기어(액추에이터) + 주황 축.

코드로 그리므로 실행 중에는 파일 없이 창/작업 표시줄 아이콘을 만들고,
tools/make_icon.py 가 같은 그림으로 exe 용 assets/encos.ico 를 만든다.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap, QPolygonF

# Windows 가 배율(100~250%)과 위치(작업 표시줄, 탐색기, Alt+Tab)에 따라 골라 쓰는 크기
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

BG_TOP = "#1e88e5"
BG_BOTTOM = "#0d47a1"
GEAR = "#ffffff"
HUB = "#ff9800"


def _gear_path(cx: float, cy: float, teeth: int, r_out: float, r_root: float, r_hole: float) -> QPainterPath:
    w = 2 * math.pi / teeth
    pts = []
    for i in range(teeth):
        base = i * w - math.pi / 2 - 0.25 * w  # 톱니 하나가 위쪽 가운데에 오도록
        for frac, r in ((0.0, r_root), (0.12, r_out), (0.38, r_out), (0.5, r_root), (0.75, r_root)):
            a = base + frac * w
            pts.append(QPointF(cx + r * math.cos(a), cy + r * math.sin(a)))
    gear = QPainterPath()
    gear.addPolygon(QPolygonF(pts))
    gear.closeSubpath()
    hole = QPainterPath()
    hole.addEllipse(QPointF(cx, cy), r_hole, r_hole)
    return gear.subtracted(hole)


def draw_icon(size: int) -> QImage:
    """size×size 아이콘 (투명 배경, 256 기준 좌표로 그림)."""
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 256.0, size / 256.0)
    g = QLinearGradient(0, 0, 0, 256)
    g.setColorAt(0.0, QColor(BG_TOP))
    g.setColorAt(1.0, QColor(BG_BOTTOM))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 56, 56)
    p.setBrush(QColor(GEAR))
    p.drawPath(_gear_path(128, 128, teeth=8, r_out=98, r_root=76, r_hole=40))
    p.setBrush(QColor(HUB))
    p.drawEllipse(QPointF(128, 128), 26, 26)
    p.end()
    return img


def app_icon() -> QIcon:
    icon = QIcon()
    for s in ICON_SIZES:
        icon.addPixmap(QPixmap.fromImage(draw_icon(s)))
    return icon
