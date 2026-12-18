"""GUI 영어 번역 (main). 키 = 한국어 원문, 값 = 영어."""

EN: dict[str, str] = {
    # 언어 선택
    "화면 언어": "Display language",
    "언어 변경": "Change language",
    "모터를 제어하는 중에는 언어를 바꿀 수 없습니다. 정지(0 A) 후 다시 선택하세요.": (
        "The language cannot be changed while the motor is being controlled. Stop it (0 A) and try again."
    ),
    "화면 언어: {name}": "Display language: {name}",
    "모터 제어 중에는 언어를 바꿀 수 없습니다. 정지 후 바꾸세요.": (
        "The language can't be changed while the motor is under control. Stop it first."
    ),
    # main_window.py
    "연결": "Connect",
    "⛔ 비상정지 (Esc)": "⛔ E-STOP (Esc)",
    "서보 속도 0 rpm 유지 (HOLD). 단축키 Esc / Space": "Hold servo speed at 0 rpm (HOLD). Shortcut: Esc / Space",
    "실시간 그래프": "Live plot",
    "데이터 기록": "Data recording",
    "조회 / 설정": "Query / Settings",
    "통신 진단": "Diagnostics",
    "프로그램 시작. 포트를 선택하고 [연결] 하세요. 하드웨어 없이 연습하려면 SIM 을 선택.": (
        "Program started. Select a port and click [Connect]. To practice without hardware, select SIM."
    ),
    "{port} 연결됨": "{port} connected",
    "연결 실패": "Connection failed",
    "{port} 를 열 수 없습니다. 이벤트 로그를 확인하세요.": "Cannot open {port}. Check the event log.",
    "연결 해제": "Disconnect",
    "모터가 제어 중입니다. 정지(0 A) 후 연결을 해제할까요?": "The motor is under control. Stop it (0 A) and disconnect?",
    "ID 변경 불가": "Cannot change ID",
    "ID 조회: 응답 없음": "ID query: no response",
    "ID 조회: 모터 ID = {id}": "ID query: motor ID = {id}",
    "모터 ID": "Motor ID",
    "버스의 모터 ID 는 {id} 입니다. 대상 ID 를 {id} 로 바꿀까요?": (
        "The motor ID on the bus is {id}. Change the target ID to {id}?"
    ),
    "송신 {tx:4.0f} Hz | RTT {rtt:4.2f} ms | 응답 {resp:5.1f}% | 최대간격 {gap:5.1f} ms | LOST {lost}": (
        "TX {tx:4.0f} Hz | RTT {rtt:4.2f} ms | resp. {resp:5.1f}% | max gap {gap:5.1f} ms | LOST {lost}"
    ),
    "종료": "Quit",
    "모터가 제어 중입니다. 정지(0 A) 후 종료할까요?": "The motor is under control. Stop it (0 A) and quit?",
    # panels/plot.py (그래프 종류: 콤보박스 이름 / 세로축 이름 / 설명)
    "위치": "Position",
    "속도": "Speed",
    "상전류": "Phase current",
    "전류": "Current",
    "추정 토크": "Est. torque",
    "토크": "Torque",
    "= 전류 × Kt": "= current × Kt",
    "위치 오차": "Position error",
    "속도 오차": "Speed error",
    "= 목표 − 측정": "= setpoint − measured",
    "모터 온도": "Motor temp",
    "MOS 온도": "MOS temp",
    "그래프 {n} 에 표시할 데이터": "Data shown in plot {n}",
    "측정": "Measured",
    "목표": "Setpoint",
    "시간": "Time",
    # panels/plot.py (위쪽 막대)
    "표시 구간": "Window",
    "그래프 수": "Plots",
    "일시정지": "Pause",
    "목표값 표시": "Show setpoint",
    "지우기": "Clear",
    "▶ 실시간": "▶ Live",
    (
        "확대·이동해서 멈춘 보기를 풀고 최신 데이터를 따라갑니다.\n"
        "그래프 위에서 마우스 휠 = 시간축 확대/축소, 끌기 = 시간축 이동.\n"
        "축소하거나 오른쪽 끝(최신)이 보이게 두면 계속 실시간으로 따라갑니다."
    ): (
        "Leave the zoomed/panned (frozen) view and follow the latest data.\n"
        "On a plot: mouse wheel = zoom the time axis, drag = pan the time axis.\n"
        "Zooming out or keeping the right edge (latest data) in view keeps following live."
    ),
    "● CSV 기록": "● Record CSV",
    "'데이터 기록' 탭에서 고른 데이터·순서·샘플링 주파수로 CSV 기록 시작/정지": (
        "Start/stop CSV recording with the data, order and sampling rate chosen in the 'Data recording' tab"
    ),
    # 막대 폭이 한국어보다 넓어지지 않도록 짧게 (Stop rec., pts, Frozen)
    "■ 기록 정지  {t}": "■ Stop rec.  {t}",
    "보기 {w:.3g} s · {n} 점 · 피드백 {rate:.0f} Hz": "view {w:.3g} s · {n} pts · feedback {rate:.0f} Hz",
    "보기 {w:.3g} s · 데이터 없음": "view {w:.3g} s · no data",
    "실시간 · {detail}": "Live · {detail}",
    "일시정지 · {detail}": "Paused · {detail}",
    "멈춘 구간 · {detail}": "Frozen · {detail}",
    # panels/record.py
    "저장할 데이터와 순서": "Data to save and column order",
    "▲ 위로": "▲ Up",
    "▼ 아래로": "▼ Down",
    "전체 선택": "Select all",
    "전체 해제": "Select none",
    "기본값": "Defaults",
    (
        "체크한 항목이 위에서부터 번호 순서대로 CSV 의 열이 됩니다. "
        "항목을 끌어서 놓거나 ▲▼ 로 순서를 바꾸세요. 괄호 안 이름이 CSV 머리글과 파일명에 쓰입니다."
    ): (
        "Checked items become the CSV columns in numbered order from the top. "
        "Drag and drop items or use ▲▼ to reorder them. The names in parentheses are used in the CSV header "
        "and file name."
    ),
    "샘플링 / 저장 위치": "Sampling / Save location",
    "이 주기마다 그 순간의 최신값을 한 행으로 저장합니다.": "At this rate, the latest values at that moment are saved as one row.",
    "샘플링 주파수": "Sampling rate",
    "최대 {hi} Hz  (설정 범위 {lo} ~ {hi} Hz)": "max {hi} Hz  (range {lo} – {hi} Hz)",
    "변경…": "Change…",
    "기본 폴더": "Default folder",
    "실행 폴더 안의 {name}\\ 폴더": "The {name}\\ folder inside the program folder",
    "열기": "Open",
    "저장 폴더": "Save folder",
    "기록": "Recording",
    "파일명": "File name",
    "열 순서": "Column order",
    "● 기록 시작": "● Start recording",
    "■ 기록 정지": "■ Stop recording",
    "(저장할 데이터를 하나 이상 체크하세요)": "(Check at least one item to save)",
    (
        "각 행은 그 순간의 최신값입니다. 피드백 갱신 속도 (제어 주기 {hz:.0f} Hz 기준): "
        "힘-위치 모드 약 {hz:.0f} Hz, 서보/전류/토크 모드 위치·속도 각각 약 {hz_servo:.0f} Hz, "
        "비활성(정지) 상태 약 10 Hz. 샘플링 주파수가 이보다 높으면 같은 값이 반복됩니다 "
        "(fb_age_ms 열로 값이 몇 ms 전 피드백인지 확인 가능)."
    ): (
        "Each row holds the latest values at that moment. Feedback update rate (at a {hz:.0f} Hz control rate): "
        "force-position mode approx. {hz:.0f} Hz; servo/current/torque modes approx. {hz_servo:.0f} Hz each "
        "for position and speed; inactive (stopped) approx. 10 Hz. A higher sampling rate just repeats the same "
        "values (the fb_age_ms column shows how many ms old the feedback is)."
    ),
    "CSV 저장 폴더": "CSV save folder",
    "폴더 열기": "Open folder",
    "폴더를 만들 수 없습니다:\n{d}\n{e}": "Cannot create the folder:\n{d}\n{e}",
    "CSV 기록": "CSV recording",
    "모터에 연결한 뒤 기록할 수 있습니다.": "Connect to the motor before recording.",
    "데이터 기록 탭에서 저장할 데이터를 하나 이상 체크하세요.": (
        "Check at least one item to save in the Data recording tab."
    ),
    "CSV 기록 시작 실패": "Failed to start CSV recording",
    "모터에 연결하면 기록할 수 있습니다.": "Connect to the motor to start recording.",
    "기록 중  {t}  ·  {n:,} 행": "Recording  {t}  ·  {n:,} rows",
    "기록 중  {t}  ·  {n:,} 행  ·  지연으로 건너뜀 {skipped:,}": (
        "Recording  {t}  ·  {n:,} rows  ·  {skipped:,} skipped (lag)"
    ),
    # controller.py (이벤트 로그)
    "포트 열기 실패 ({port}): {e}": "Failed to open port ({port}): {e}",
    "연결 실패: {e!r}": "Connection failed: {e!r}",
    "모터 종료 중 예외: {e!r}": "Exception while closing the motor: {e!r}",
    "포트 닫기 중 예외: {e!r}": "Exception while closing the port: {e!r}",
    "CSV 기록 시작 실패: {e}": "Failed to start CSV recording: {e}",
    "CSV 파일 쓰기 실패로 기록을 멈춥니다: {err}": "CSV recording stopped because writing the file failed: {err}",
    "raw 로그 파일 쓰기 실패로 기록을 멈춥니다: {err}": "Raw log stopped because writing the file failed: {err}",
    "CSV 기록 시작 ({rate:g} Hz, {n}개 열: {cols}): {path}": (
        "CSV recording started ({rate:g} Hz, {n} columns: {cols}): {path}"
    ),
    "지연으로 건너뛴 샘플 {n}": "{n} samples skipped due to lag",
    "버퍼 초과로 버린 샘플 {n}": "{n} samples dropped (buffer overflow)",
    "CSV 기록 종료: {path} ({n} 행, {sec:.1f} s){note}": "CSV recording stopped: {path} ({n} rows, {sec:.1f} s){note}",
    "raw CAN 로그 시작: {path}": "Raw CAN log started: {path}",
    "raw CAN 로그 종료: {path} ({n} 프레임)": "Raw CAN log stopped: {path} ({n} frames)",
    # app.py
    "포트 {port} 가 없습니다. 자동 연결하지 않습니다.": "Port {port} not found. Not connecting automatically.",
    "GUI 예외 (프로그램은 계속 동작): {exc!r} — 자세한 내용 {path}": (
        "GUI exception (the program keeps running): {exc!r} — details in {path}"
    ),
}
