"""공용 위젯/헬퍼."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QDoubleSpinBox, QLabel, QSizePolicy, QSpinBox, QWidget

MONO = QFont("Consolas")
MONO.setStyleHint(QFont.Monospace)

# 밝은/어두운(Windows 다크 모드) 테마 모두에서 읽히는 보조 글자색
MUTED = "#8a8a8a"


class Led(QWidget):
    COLORS = {
        "off": QColor("#9e9e9e"),
        "green": QColor("#2e7d32"),
        "yellow": QColor("#f9a825"),
        "red": QColor("#c62828"),
        "blue": QColor("#1565c0"),
    }

    def __init__(self, size: int = 14, parent=None):
        super().__init__(parent)
        self._color = self.COLORS["off"]
        self.setFixedSize(size, size)

    def set_state(self, name: str) -> None:
        c = self.COLORS.get(name, self.COLORS["off"])
        if c != self._color:
            self._color = c
            self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(self._color)
        p.setPen(self._color.darker(140))
        r = min(self.width(), self.height()) - 2
        p.drawEllipse(1, 1, r, r)


class ValueLabel(QLabel):
    """고정폭 값 표시 라벨 (텍스트가 바뀔 때만 갱신)."""

    def __init__(self, text: str = "-", min_chars: int = 10, big: bool = False, parent=None):
        super().__init__(text, parent)
        f = QFont(MONO)
        if big:
            f.setPointSize(f.pointSize() + 5)
            f.setBold(True)
        self.setFont(f)
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setMinimumWidth(self.fontMetrics().horizontalAdvance("0") * min_chars)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def set(self, text: str) -> None:
        # 오른쪽 정렬이므로 서식용 앞 공백은 불필요 (공백까지 폭을 넘기면 글자가 잘림)
        text = text.strip()
        if text != self.text():
            self.setText(text)


class ElidedLabel(QLabel):
    """한 줄 고정 라벨. 폭을 넘는 글은 '…' 로 줄이고 전체 글은 툴팁으로 (높이가 변하지 않음)."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setMinimumWidth(20)
        self.set_full_text(text)

    def set_full_text(self, text: str) -> None:
        if text == self._full and self.text():
            return
        self._full = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._elide()

    def _elide(self) -> None:
        w = max(10, self.contentsRect().width())
        t = self.fontMetrics().elidedText(self._full, Qt.ElideRight, w)
        if t != self.text():
            self.setText(t)


def fmt(v, spec: str = ".2f", unit: str = "") -> str:
    if v is None or v != v:
        return "-"
    return f"{v:{spec}}{unit}"


def dspin(lo: float, hi: float, val: float = 0.0, dec: int = 2, step: float = 1.0, suffix: str = "") -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSingleStep(step)
    s.setValue(val)
    if suffix:
        s.setSuffix(" " + suffix)
    s.setKeyboardTracking(False)  # 타이핑 중 매 글자마다 valueChanged 방지
    s.setAccelerated(True)
    s.setMinimumWidth(110)
    return s


def ispin(lo: int, hi: int, val: int = 0, suffix: str = "") -> QSpinBox:
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setValue(val)
    if suffix:
        s.setSuffix(" " + suffix)
    s.setKeyboardTracking(False)
    s.setMinimumWidth(90)
    return s
