"""README 화면 캡처 생성: docs/images/en/*.png (영어 화면), docs/images/ko/*.png (한국어 화면)

    python -m tools.make_screenshots

가상 모터(SIM)에 연결해 사인파 서보 위치 동작을 돌리면서 실제 GUI 를 찍고, 설명할 곳에 번호를 그린다.
그림의 번호와 README 본문의 ①②… 설명이 짝이다. 화면 배치를 바꾸면 이 명령을 다시 실행하고 결과 파일을 커밋한다.
language.png 는 다른 언어로 바꾼 화면이다 (en/ 에는 한국어 화면, ko/ 에는 영어 화면).

- 창은 화면에 띄우지 않고 그린다 (모니터 크기와 무관한 고정 크기, 작업 중인 화면을 가리지 않음).
- 모니터 배율(125% 등)을 상쇄해 100% 크기로, 밝은 테마로 저장한다.
- 사용자 설정(레지스트리)은 읽지도 쓰지도 않는다.
- PNG 압축은 GUI 스레드를 오래 붙잡아 제어 루프 통계(최대 명령 간격)를 흐리므로, 다 찍은 뒤 연결을 끊고 저장한다.
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGES_DIR = os.path.join(ROOT, "docs", "images")  # 아래에 언어별 폴더
LANGS = ("en", "ko")

WIN_W = 1440  # 캡처용 창 폭 (px)
LOG_H = 170  # 오른쪽 아래 이벤트 로그 높이 (MainWindow.LOG_HEIGHT 와 같게)
PLOT_FILL_MS = 11_000  # 그래프 표시 구간(10 s)이 새 데이터로 다 찰 때까지
ACCENT = "#7048e8"  # 번호 색: 화면에 쓰는 빨강·파랑·초록·주황과 겹치지 않는 보라
R = 11  # 번호 원 반지름
GROUP = 3  # 그룹 상자는 테두리를 바깥으로 띄워 제목 글자를 가리지 않게
# 기록 폴더 칸에 이 PC 의 사용자 경로 대신 보여 줄 예시 경로 (exe 를 C:\ENCoSMotor 에 풀었을 때)
EXAMPLE_DATA_DIR = r"C:\ENCoSMotor\data"


@dataclass
class Mark:
    n: int
    rect: object  # QRectF (찍은 위젯 기준 좌표)
    anchor: str = "r"  # 번호 위치. t/b/l/r = 그 변 바깥, tl/tr/bl/br = 그 모서리에 걸침
    grow: float = 2  # 테두리를 대상보다 이만큼 크게 (음수면 안쪽)
    dx: float = 0
    dy: float = 0


# ---------------------------------------------------------------------------
# 도우미


def wait(ms: int) -> None:
    """이벤트 루프를 돌리며 기다린다 (그동안 타이머·시그널·그래프 갱신이 동작)."""
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_until(pred, timeout_ms: int = 5000) -> bool:
    end = time.perf_counter() + timeout_ms / 1000
    while time.perf_counter() < end:
        if pred():
            return True
        wait(20)
    return pred()


def rect_of(w, root):
    from PySide6.QtCore import QPoint, QRectF

    p = w.mapTo(root, QPoint(0, 0))
    return QRectF(p.x(), p.y(), w.width(), w.height())


def text_rect(label, root):
    """라벨에서 글자가 있는 부분만 (최소 폭 때문에 남는 빈칸 제외)."""
    r = rect_of(label, root)
    r.setWidth(label.fontMetrics().horizontalAdvance(label.text()) + 2)
    return r


def union(root, *widgets):
    r = rect_of(widgets[0], root)
    for w in widgets[1:]:
        r = r.united(rect_of(w, root))
    return r


def grid_rows(layout, rows, root):
    """그리드 레이아웃의 행(들)에 있는 위젯 전체를 감싸는 사각형."""
    ws = []
    for r in rows:
        for c in range(layout.columnCount()):
            it = layout.itemAtPosition(r, c)
            if it is not None and it.widget() is not None:
                ws.append(it.widget())
    return union(root, *ws)


def _badge_center(m: Mark):
    from PySide6.QtCore import QPointF

    r = m.rect.adjusted(-m.grow, -m.grow, m.grow, m.grow)
    d = R + 5
    cx, cy = r.center().x(), r.center().y()
    x, y = {
        "tl": (r.left(), r.top()),
        "tr": (r.right(), r.top()),
        "bl": (r.left(), r.bottom()),
        "br": (r.right(), r.bottom()),
        "t": (cx, r.top() - d),
        "b": (cx, r.bottom() + d),
        "l": (r.left() - d, cy),
        "r": (r.right() + d, cy),
    }[m.anchor]
    return QPointF(x + m.dx, y + m.dy)


def annotate(pm, marks: list[Mark], pad: int = 6):
    """대상마다 테두리와 번호를 그린다. 번호가 그림 밖으로 나가면 그만큼 흰 여백을 붙인다."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap

    dpr = pm.devicePixelRatio()
    w, h = pm.width() / dpr, pm.height() / dpr
    centers = [_badge_center(m) for m in marks]
    ml = math.ceil(max([0.0] + [R + pad - c.x() for c in centers]))
    mt = math.ceil(max([0.0] + [R + pad - c.y() for c in centers]))
    mr = math.ceil(max([0.0] + [c.x() + R + pad - w for c in centers]))
    mb = math.ceil(max([0.0] + [c.y() + R + pad - h for c in centers]))
    out = QPixmap(round((w + ml + mr) * dpr), round((h + mt + mb) * dpr))
    out.setDevicePixelRatio(dpr)
    out.fill(Qt.white)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.drawPixmap(QPointF(ml, mt), pm)
    p.translate(ml, mt)
    color = QColor(ACCENT)
    p.setPen(QPen(color, 2))
    p.setBrush(Qt.NoBrush)
    for m in marks:
        p.drawRoundedRect(m.rect.adjusted(-m.grow, -m.grow, m.grow, m.grow), 4, 4)
    font = QFont("Segoe UI")
    font.setPixelSize(13)
    font.setBold(True)
    p.setFont(font)
    for m, c in zip(marks, centers):
        p.setPen(QPen(Qt.white, 2))
        p.setBrush(color)
        p.drawEllipse(c, R, R)
        p.setPen(Qt.white)
        p.drawText(QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R), Qt.AlignCenter, str(m.n))
    p.end()
    return out


def save(pm, path: str) -> None:
    pm.save(path, "PNG", 0)  # 0 = 가장 높은 압축
    dpr = pm.devicePixelRatio()
    print(f"{os.path.relpath(path, ROOT)}  {round(pm.width() / dpr)}x{round(pm.height() / dpr)}  "
          f"{os.path.getsize(path) / 1024:.0f} KB")


def fit_page(win, page) -> None:
    """스크롤 영역 탭의 내용이 스크롤 없이 딱 맞게 보이도록 창 높이를 바꾼다."""
    body = page.widget()
    vw = page.viewport().width()
    need = body.heightForWidth(vw) if body.hasHeightForWidth() else body.sizeHint().height()
    delta = need - page.viewport().height()
    if delta:
        win.resize(win.width(), win.height() + delta)
        wait(200)


def make_window(ctl):
    from PySide6.QtCore import Qt

    from encos_gui.main_window import MainWindow

    win = MainWindow(ctl, restore=False)  # 레지스트리 설정을 읽지 않음
    win.persist_settings = False  # 닫을 때도 쓰지 않음
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    return win


def default_height(win) -> int:
    """왼쪽 칸(상태·제어·안전)이 스크롤 없이 다 보이는 높이 (MainWindow._apply_default_geometry 와 같은 식)."""
    return (
        win.left_widget.sizeHint().height()
        + win.toolbar.sizeHint().height()
        + win.statusBar().sizeHint().height()
        + 20
    )


def layout_window(win, h: int) -> None:
    left_w = win.left_widget.sizeHint().width() + win.left_scroll.verticalScrollBar().sizeHint().width() + 6
    win.resize(WIN_W, h)
    win.splitter.setSizes([left_w, WIN_W - left_w])
    win.right_splitter.setSizes([h - LOG_H, LOG_H])


# ---------------------------------------------------------------------------


def shoot(lang: str) -> list:
    """lang 화면으로 GUI 를 찍어 [(파일명, 그림, 번호 목록)] 을 돌려준다 (저장은 연결을 끊은 뒤)."""
    from PySide6.QtCore import QRectF
    from PySide6.QtWidgets import QLabel, QMessageBox

    from encos.i18n import LANGUAGES, set_language, tr
    from encos.motor import Link
    from encos.recorder import DEFAULT_RECORD_FIELDS, CsvRecorder, load_record_csv
    from encos_gui.controller import SIM_PORT, MotorController

    # 확인 창이 뜨면 스크립트가 멈춘 채 기다리게 되므로, 뜨는 즉시 실패로 끝낸다
    def no_dialog(*a, **_k):
        raise RuntimeError(f"예상하지 못한 확인 창: {a[1:3]}")

    for name in ("information", "warning", "question", "critical"):
        setattr(QMessageBox, name, staticmethod(no_dialog))

    shots = []
    set_language(lang)
    ctl = MotorController()
    win = make_window(ctl)
    win.record.dir_edit.setText(EXAMPLE_DATA_DIR)
    layout_window(win, default_height(win))
    win.show()
    ctl.events.info(tr("프로그램 시작. 포트를 선택하고 [연결] 하세요. 하드웨어 없이 연습하려면 SIM 을 선택."))

    # 가상 모터 연결 → 사인파 서보 위치 (0° ± 60°, 0.3 Hz)
    win.conn.select_port(SIM_PORT)
    win.conn._toggle()
    if not wait_until(lambda: ctl.motor is not None and ctl.motor.link == Link.ONLINE and ctl.motor.limits_synced):
        raise SystemExit("가상 모터에 연결하지 못했습니다.")
    m = ctl.motor
    c = win.control
    c.tabs.setCurrentWidget(c.t_pos)
    c.t_pos.pos.setValue(0.0)
    c.t_pos.spd.setValue(30.0)
    c.t_pos.cur.setValue(5.0)
    c.wave.setChecked(True)
    c.wave_kind.setCurrentIndex(c.wave_kind.findData("sine"))
    c.wave_amp.setValue(60.0)
    c.wave_freq.setValue(0.3)
    c.start()
    # 뷰어 화면용 CSV (기록 버튼은 쓰지 않음: 그래프 탭의 버튼이 '기록 중' 으로 찍히지 않게)
    csv_dir = tempfile.mkdtemp(prefix="encos_shots_")
    rec = CsvRecorder(m, DEFAULT_RECORD_FIELDS, 100, csv_dir)
    rec.start()
    wait(PLOT_FILL_MS)

    # ---- 전체 화면
    full = win.grab()
    shots.append(("main.png", full, None))
    cb = win.conn
    conn_area = rect_of(cb, win)
    conn_area.setRight(text_rect(cb.link_text, win).right() + 6)
    shots.append(
        (
            "overview.png",
            full,
            [
                Mark(1, conn_area, "r"),
                Mark(2, rect_of(win.btn_estop_top, win), "l"),
                Mark(3, rect_of(win.status, win), "l", grow=GROUP),
                Mark(4, rect_of(win.control, win), "l", grow=GROUP),
                Mark(5, rect_of(win.safety, win), "l", grow=GROUP),
                Mark(6, rect_of(win.tabs, win), "r"),
                Mark(7, rect_of(win._lang_box, win), "r"),
                Mark(8, rect_of(win.log, win), "r"),
                Mark(9, rect_of(win.sb, win), "r", grow=1),
            ],
        )
    )

    # ---- 연결 바 (오른쪽 빈 공간은 잘라냄)
    t = win.toolbar
    bar = t.grab()
    dpr = bar.devicePixelRatio()
    right = text_rect(cb.link_text, t).right() + 12
    bar = bar.copy(0, 0, round(right * dpr), bar.height())
    bar.setDevicePixelRatio(dpr)
    shots.append(
        (
            "connection.png",
            bar,
            [
                Mark(1, union(t, cb.port, cb.refresh), "t"),
                Mark(2, rect_of(cb.baud, t), "t"),
                Mark(3, rect_of(cb.model, t), "t"),
                Mark(4, rect_of(cb.motor_id, t), "t"),
                Mark(5, rect_of(cb.btn_connect, t), "t"),
                Mark(6, rect_of(cb.btn_query_id, t), "t"),
                Mark(7, union(t, cb.led).united(text_rect(cb.link_text, t)), "t"),
            ],
        )
    )

    # ---- 왼쪽 칸: 모터 상태 / 제어 / 안전 제한
    st = win.status
    g = st.layout()
    shots.append(
        (
            "status.png",
            st.grab(),
            [
                Mark(1, grid_rows(g, [0, 1], st), "r", grow=1),
                Mark(2, grid_rows(g, [2, 3], st), "r", grow=1),
                Mark(3, grid_rows(g, [4, 5], st), "r", grow=1),
                Mark(4, grid_rows(g, [6], st), "r", grow=1),
            ],
        )
    )
    shots.append(
        (
            "control.png",
            c.grab(),
            [
                Mark(1, rect_of(c.tabs.tabBar(), c), "r"),
                Mark(2, rect_of(c.t_pos, c), "r"),
                Mark(3, rect_of(c.wave, c), "r", grow=GROUP),
                Mark(4, rect_of(c.live, c), "r"),
                Mark(5, rect_of(c.btn_start, c), "l"),
                Mark(6, rect_of(c.btn_stop, c), "r"),
                Mark(7, rect_of(c.btn_estop, c), "r"),
            ],
        )
    )
    sf = win.safety
    g = sf.layout()
    shots.append(
        (
            "safety.png",
            sf.grab(),
            [
                Mark(1, grid_rows(g, [0, 1], sf), "r"),
                Mark(2, grid_rows(g, [2], sf), "r"),
                Mark(3, rect_of(sf.btn, sf), "r"),
            ],
        )
    )

    # ---- 실시간 그래프 탭
    pl = win.plot
    s0 = pl.slots[0]
    # 범례는 그래프 장면(scene) 안의 항목이라 위젯 좌표로 바꿔서 쓴다
    legend = s0.pw.mapFromScene(s0.legend.sceneBoundingRect()).boundingRect()
    vp = rect_of(s0.pw.viewport(), pl)
    legend_rect = QRectF(vp.left() + legend.left(), vp.top() + legend.top(), legend.width(), legend.height())
    shots.append(
        (
            "plot.png",
            pl.grab(),
            [
                Mark(1, rect_of(pl.window, pl), "t"),
                Mark(2, rect_of(pl.count, pl), "t"),
                Mark(3, union(pl, pl.pause, pl.show_sp, pl.btn_clear), "t"),
                Mark(4, rect_of(pl.btn_live, pl), "t"),
                Mark(5, rect_of(pl.info, pl), "t"),
                Mark(6, rect_of(pl.btn_rec, pl), "t"),
                Mark(7, rect_of(s0.combo, pl), "r"),
                Mark(8, legend_rect, "r"),
            ],
        )
    )

    rec.stop()
    ctl.last_csv_path = rec.path  # 데이터 기록 탭의 [뷰어로 열기] 가 켜진 모습

    # ---- 다른 언어 화면 (언어를 바꾸면 창을 새로 만드는 MainWindow._rebuild 와 같은 순서)
    other = "en" if lang == "ko" else "ko"
    set_language(other)
    ow = make_window(ctl)
    ow._take_state_from(win)
    ow.show()
    ctl.events.info(tr("화면 언어: {name}", name=LANGUAGES[other]))
    m.reset_stats()  # 창을 만드는 동안의 통계는 빼고
    wait(PLOT_FILL_MS)
    shots.append(("language.png", ow.grab(), None))
    ow._replaced = True  # 닫아도 컨트롤러(모터 연결)는 그대로 두도록
    ow.close()
    set_language(lang)

    # ---- 통신 진단 탭 (제어 중 통계)
    dg = win.diag
    win.tabs.setCurrentWidget(dg)
    fit_page(win, dg)
    m.reset_stats()
    wait(6000)
    help_box = next(w for w in dg.widget().findChildren(QLabel) if "fffde7" in w.styleSheet())
    shots.append(
        (
            "diagnostics.png",
            dg.grab(),
            [
                Mark(1, rect_of(dg.v["req"].parentWidget(), dg), "r", grow=GROUP),
                Mark(2, rect_of(dg.v["frames"].parentWidget(), dg), "r", grow=GROUP),
                Mark(3, rect_of(dg.btn_reset, dg), "r"),
                Mark(4, rect_of(dg.rate.parentWidget(), dg), "r", grow=GROUP),
                Mark(5, rect_of(dg.btn_raw.parentWidget(), dg), "r", grow=GROUP),
                Mark(6, rect_of(help_box, dg), "r"),
            ],
        )
    )

    # ---- 정지 후: 조회 / 설정 탭
    c.stop()
    wait(300)
    sp = win.settings_panel
    win.tabs.setCurrentWidget(sp)
    sp._query_all()
    sp._run("query_id", lambda mm: mm.query_id())
    if not wait_until(lambda: sp.table.rowCount() > 0 and sp.lbl_qid.text() != "-"):
        raise SystemExit("파라미터 조회 결과가 오지 않았습니다.")
    sp.adv.setChecked(True)
    fit_page(win, sp)
    shots.append(
        (
            "settings.png",
            sp.grab(),
            [
                Mark(1, rect_of(sp.btn_all, sp), "l"),
                Mark(2, rect_of(sp.btn_sync, sp), "r"),
                Mark(3, rect_of(sp.table, sp), "l"),
                Mark(4, rect_of(sp.btn_qid.parentWidget(), sp), "l", grow=GROUP),
                Mark(5, rect_of(sp.adv, sp), "l", grow=GROUP),
            ],
        )
    )

    # ---- 데이터 기록 탭
    rc = win.record
    win.tabs.setCurrentWidget(rc)
    rc.list.setCurrentRow(1)  # ▲▼ 버튼이 켜진 모습
    rc._update_buttons()
    fit_page(win, rc)
    shots.append(
        (
            "record.png",
            rc.grab(),
            [
                Mark(1, rect_of(rc.list, rc), "l"),
                Mark(2, union(rc, rc.btn_up, rc.btn_down), "r"),
                Mark(3, union(rc, rc.btn_all, rc.btn_none, rc.btn_default), "r"),
                Mark(4, rect_of(rc.rate, rc), "r"),
                Mark(5, union(rc, rc.dir_edit, rc.btn_open), "r"),
                Mark(6, union(rc, rc.preview, rc.cols), "r"),
                Mark(7, rect_of(rc.btn_rec, rc), "b"),
                Mark(8, rect_of(rc.btn_view, rc), "b"),
            ],
        )
    )

    # ---- 데이터 보기 탭 (위에서 기록한 CSV)
    vw = win.viewer
    layout_window(win, default_height(win))
    win.tabs.setCurrentWidget(vw)
    vw.set_data(load_record_csv(rec.path))
    wait(300)
    xs = vw.data.x
    vw.show_cursor(float(xs[len(xs) * 2 // 3]))
    wait(400)  # 보이는 구간 통계가 계산될 때까지
    v0 = vw.slots[0]
    shots.append(
        (
            "viewer.png",
            vw.grab(),
            [
                Mark(1, rect_of(vw.btn_open, vw), "t"),
                Mark(2, rect_of(vw.file_label, vw), "t"),
                Mark(3, rect_of(vw.info, vw), "t"),
                Mark(4, union(vw, vw.count, vw.show_ref, vw.btn_fit), "t"),
                Mark(5, rect_of(v0.combo, vw), "r"),
                Mark(6, rect_of(v0.cursor_label, vw), "b"),
                Mark(7, rect_of(v0.stats, vw), "b"),
            ],
        )
    )

    win._replaced = True
    win.close()
    ctl.shutdown()
    shutil.rmtree(csv_dir, ignore_errors=True)
    return shots


def main() -> int:
    os.chdir(ROOT)
    sys.path.insert(0, ROOT)
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])
    dpr = app.primaryScreen().devicePixelRatio()
    if abs(dpr - 1.0) > 1e-3 and "QT_SCALE_FACTOR" not in os.environ:
        # 모니터 배율을 상쇄하는 값을 주고 다시 실행 (배율은 QApplication 을 만들 때 정해짐)
        env = dict(os.environ, QT_SCALE_FACTOR=f"{1.0 / dpr:.6f}")
        return subprocess.call([sys.executable, "-m", "tools.make_screenshots"], env=env, cwd=ROOT)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)  # Windows 다크 모드여도 밝은 화면으로
    if sys.platform == "win32":
        app.setFont(QFont("Malgun Gothic", 9))  # encos_gui/app.py 와 같은 글꼴
    for lang in LANGS:
        out = os.path.join(IMAGES_DIR, lang)
        os.makedirs(out, exist_ok=True)
        for name, pm, marks in shoot(lang):
            save(annotate(pm, marks) if marks else pm, os.path.join(out, name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
