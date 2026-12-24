"""GUI 영어 번역 (CSV 뷰어). 키 = 한국어 원문, 값 = 영어."""

EN: dict[str, str] = {
    # --- encos_gui/panels/viewer.py ---
    "그래프 {n} 에 표시할 열": "Column shown in plot {n}",
    "열기…": "Open…",
    "CSV 파일 열기 (이 창에 끌어다 놓아도 됩니다)": "Open a CSV file (you can also drop it onto this window)",
    "열린 파일 없음": "No file open",
    "전체 보기": "Show all",
    "가로축을 파일 전체로 되돌립니다. 그래프 위에서 마우스 휠 = 시간축 확대/축소, 끌기 = 시간축 이동.": (
        "Resets the horizontal axis to the whole file. Over a plot: mouse wheel = zoom the time axis, drag = pan it."
    ),
    "CSV 파일을 열거나 이 창에 끌어다 놓으세요.\n'데이터 기록' 탭에서 저장한 파일을 그래프로 봅니다.": (
        "Open a CSV file or drop it onto this window.\nPlots files saved from the 'Data recording' tab."
    ),
    "CSV 파일 열기": "Open CSV file",
    "CSV 파일 (*.csv);;모든 파일 (*)": "CSV files (*.csv);;All files (*)",
    "불러오는 중… {pct:.0f}%": "Loading… {pct:.0f}%",
    "CSV 열기 실패": "Could not open CSV",
    "{n:,} 행": "{n:,} rows",
    "약 {hz} Hz": "about {hz} Hz",
    "건너뛴 행 {n}": "{n} rows skipped",
    "행 번호": "Row",
    "보이는 구간: 최소 {lo} · 최대 {hi} · 평균 {mean} {unit}": "Visible range: min {lo} · max {hi} · mean {mean} {unit}",
    "보이는 구간: 값 없음": "Visible range: no values",
    "{n}행": "row {n}",
    " (목표 {v})": " (setpoint {v})",
    # --- encos_gui/viewer_app.py ---
    "ENCoS CSV 뷰어": "ENCoS CSV Viewer",
    # --- encos_gui/main_window.py ---
    "데이터 보기": "Data viewer",
    "뷰어 실행": "Open viewer",
    "뷰어 프로그램이 없습니다:\n{path}": "The viewer program was not found:\n{path}",
    "뷰어를 실행하지 못했습니다: {e}": "Could not start the viewer: {e}",
    # --- encos_gui/panels/record.py ---
    "뷰어로 열기": "Open in viewer",
    "마지막으로 기록한 파일을 뷰어로 엽니다: {name}": "Opens the last recorded file in the viewer: {name}",
    "기록을 마치면 그 파일을 뷰어로 열 수 있습니다.": "After a recording finishes, you can open the file in the viewer.",
}
