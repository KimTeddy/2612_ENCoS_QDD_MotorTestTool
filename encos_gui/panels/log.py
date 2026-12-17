"""이벤트 로그 패널."""

from __future__ import annotations

import html
import time

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from encos.i18n import tr

from ..widgets import MUTED

# INFO 는 테마 기본 글자색(밝은/어두운 테마 모두 대응), 경고/오류만 색 지정
COLORS = {"INFO": None, "WARN": "#fb8c00", "ERROR": "#e53935"}


class LogPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(2)
        row = QHBoxLayout()
        title = QLabel(tr("이벤트 로그"))
        title.setStyleSheet("font-weight:bold")
        row.addWidget(title)
        row.addStretch(1)
        self.autoscroll = QCheckBox(tr("자동 스크롤"))
        self.autoscroll.setChecked(True)
        row.addWidget(self.autoscroll)
        btn = QPushButton(tr("지우기"))
        row.addWidget(btn)
        lay.addLayout(row)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(5000)
        btn.clicked.connect(self.text.clear)
        lay.addWidget(self.text, 1)

    def add_events(self, events) -> None:
        sb = self.text.verticalScrollBar()
        for e in events:
            ts = time.strftime("%H:%M:%S", time.localtime(e.wall_time)) + f".{int(e.wall_time * 1000) % 1000:03d}"
            color = COLORS.get(e.level)
            style = f' style="color:{color}"' if color else ""
            self.text.appendHtml(
                f'<span style="color:{MUTED}">{ts}</span> '
                f"<span{style}>[{e.level}] {html.escape(e.message)}</span>"
            )
        if self.autoscroll.isChecked():
            sb.setValue(sb.maximum())
