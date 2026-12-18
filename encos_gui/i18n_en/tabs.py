"""GUI 영어 번역 (tabs). 키 = 한국어 원문, 값 = 영어."""

EN: dict[str, str] = {
    # --- encos_gui/panels/settings.py (조회/설정 탭) ---
    # 고급 설정 행 (ADV_ROWS)
    "가속도 (rad/s²)": "Acceleration (rad/s²)",
    "CAN 타임아웃 (ms)": "CAN timeout (ms)",
    "토크 상수 Kt (Nm/A)": "Torque constant Kt (Nm/A)",
    "PVT KP 범위": "PVT KP range",
    "PVT KD 범위": "PVT KD range",
    "PVT 위치 범위 (rad)": "PVT position range (rad)",
    "PVT 속도 범위 (rad/s)": "PVT speed range (rad/s)",
    "PVT 토크 범위 (Nm)": "PVT torque range (Nm)",
    "PVT 전류 범위 (A)": "PVT current range (A)",
    "전류 루프 KP / KI": "Current loop KP / KI",
    "속도 루프 KP / KI": "Speed loop KP / KI",
    "위치 루프 KP / KD": "Position loop KP / KD",
    "영점 오프셋 (°)": "Zero offset (°)",
    # 조회
    "응답 없음": "No response",
    "조회": "Query",
    "전체 파라미터 조회": "Query all parameters",
    "PVT 범위 동기화 (모터 → 프로그램)": "Sync PVT ranges (motor → app)",
    "코드": "Code",
    "항목": "Parameter",
    "값": "Value",
    # ID / 영점
    "ID / 영점  (모터 정지 상태에서만)": "ID / zero  (motor stopped only)",
    "버스 모터 ID 조회": "Query motor ID on bus",
    "ID 변경": "Change ID",
    "ID 리셋 (→ 1)": "Reset ID (→ 1)",
    "새 ID": "New ID",
    "오프셋 각도": "Offset angle",
    "현재 위치를 영점으로 설정": "Set current position as zero",
    "설정 명령 후 500 ms 대기가 자동 적용됩니다 (매뉴얼 3.5).": (
        "A 500 ms wait is applied automatically after each settings command (manual 3.5)."
    ),
    # 고급 설정
    "고급 설정 — 체크하여 잠금 해제 (잘못된 값은 모터 동작을 위험하게 만들 수 있음)": (
        "Advanced settings — check to unlock (wrong values can make the motor behave dangerously)"
    ),
    "읽기": "Read",
    "쓰기": "Write",
    # 메시지 / 확인 창
    "연결 필요": "Not connected",
    "먼저 모터에 연결하세요.": "Connect to the motor first.",
    "'{tag}' 작업이 이미 진행 중입니다.": "'{tag}' is already in progress.",
    "모터 ID 를 {old} → {new} 로 변경합니다. 계속할까요?": "Change the motor ID from {old} to {new}. Continue?",
    "ID 리셋": "Reset ID",
    "버스의 모터 ID 를 1 로 리셋합니다. 계속할까요?": "Reset the motor ID on the bus to 1. Continue?",
    "영점 설정": "Set zero",
    "현재 위치를 영점으로 설정합니다.\n모터가 정지해 있어야 합니다. 계속할까요?": (
        "Set the current position as zero.\nThe motor must be stopped. Continue?"
    ),
    "현재 위치를 영점으로 설정합니다. (오프셋 {off}°)\n모터가 정지해 있어야 합니다. 계속할까요?": (
        "Set the current position as zero. (offset {off}°)\nThe motor must be stopped. Continue?"
    ),
    "모터 설정 변경": "Change motor settings",
    "{label} = {vals}\n모터 설정을 변경합니다. 계속할까요?": "{label} = {vals}\nThis changes the motor settings. Continue?",
    "작업 실패": "Operation failed",
    "작업 불가": "Not allowed now",
    "실패": "Failed",
    "{tag} 실패 — 로그를 확인하세요.": "{tag} failed — check the log.",
    "{key} 조회 응답 없음": "No response to {key} query",
    "설정 실패": "Settings failed",
    "{key}: 모터가 설정을 거부했거나 응답이 없습니다.": "{key}: the motor rejected the setting or did not respond.",
    # --- encos_gui/panels/diagnostics.py (통신 진단 탭) ---
    "모터 통신 통계 (제어 루프 기준)": "Motor communication statistics (control loop)",
    "요청 / 응답 / 미응답": "Requests / responses / missed",
    "최근 응답률 (1000회)": "Recent response rate (last 1000)",
    "RTT 평균 / 최대": "RTT avg / max",
    "최대 명령 간격 (제어 중)": "Max command gap (while controlling)",
    "송신 주기": "Send rate",
    "연속 미응답": "Consecutive misses",
    "LOST 횟수 / 마지막 지속": "LOST count / last duration",
    "마지막 수신 경과": "Last RX age",
    "조회 명령 접두 바이트": "Query prefix byte",
    "시리얼 (PC ↔ USB-CAN 모듈)": "Serial (PC ↔ USB-CAN adapter)",
    "TX / RX 프레임": "TX / RX frames",
    "TX / RX 바이트": "TX / RX bytes",
    "체크섬 / 길이 오류": "Checksum / length errors",
    "재동기화로 버린 바이트": "Bytes discarded by resync",
    "포트 오류 / 재연결": "Port errors / reconnects",
    "쓰기 타임아웃 / 송신 누락": "Write timeouts / dropped TX",
    "통계 초기화": "Reset statistics",
    "제어 루프 설정": "Control loop settings",
    "HOLD (속도 0 유지) — 권장": "HOLD (keep speed 0) — recommended",
    "제어 해제 (0 A)": "Disable control (0 A)",
    "아무것도 안 함": "Do nothing",
    "제어 주기": "Control rate",
    "응답 대기 타임아웃": "Response timeout",
    "LOST 판정 (무응답 시간)": "LOST threshold (no-response time)",
    "모터 오류 시 동작": "Action on motor error",
    "적용": "Apply",
    "LOST 판정은 모터 CAN 타임아웃(500 ms)보다 짧아야 합니다. 시리얼 대역 때문에 실제 주기는 RTT 에 의해 제한됩니다.": (
        "The LOST threshold must be shorter than the motor CAN timeout (500 ms). "
        "Because of serial bandwidth, the actual rate is limited by the RTT."
    ),
    "raw CAN 로그 (CSV 데이터 기록은 '데이터 기록' 탭)": "Raw CAN log (CSV data recording is in the 'Data recording' tab)",
    "raw CAN 로그 시작": "Start raw CAN log",
    "raw CAN 로그 정지": "Stop raw CAN log",
    "logs 폴더 열기": "Open logs folder",
    "루프 설정: {rate:.0f} Hz, 응답 대기 {resp:.0f} ms, LOST {lost:.0f} ms, 오류 시 {fault}": (
        "Loop settings: {rate:.0f} Hz, response timeout {resp:.0f} ms, LOST {lost:.0f} ms, on error: {fault}"
    ),
    # 도움말 (HELP, HTML)
    """<b>끊김 원인 구분 가이드</b>
<ul>
<li><b>최대 명령 간격</b>이 작고(수 ms~수십 ms) <b>송신 주기</b>가 정상인데 <b>LOST</b> 가 발생하면
 → PC는 계속 보내고 있으므로 <b>USB-CAN 모듈↔모터 CAN 구간</b> 문제:
 120 Ω 종단저항(CANH–CANL 사이 전원 OFF 상태 약 60 Ω), 배선 접촉, 모듈 CAN/CANFD 스위치(CAN 이어야 함), 모터 ID.</li>
<li>LOST 후 복구 시 위치/회전수가 초기화되면 <b>모터 재부팅</b> 가능성 → 전원(전압 강하, 회생 에너지 흡수 커패시터) 점검.</li>
<li>오류 코드 3/4 (전압 과다/부족) 가 함께 보이면 전원 문제.</li>
<li><b>체크섬 오류/재동기화 바이트</b>가 계속 증가하면 PC↔모듈 USB 시리얼 품질 문제 (케이블/허브).</li>
<li><b>포트 오류/재연결</b>이 증가하면 USB 연결 자체가 끊기는 것 (전원 관리, 케이블).</li>
</ul>
문제 재현 시 <b>raw CAN 로그</b>를 켜 두면 모든 송수신 프레임이 시간과 함께 기록됩니다.""": (
        "<b>Dropout troubleshooting guide</b>\n"
        "<ul>\n"
        "<li>If <b>LOST</b> occurs while the <b>max command gap</b> is small (a few ms to tens of ms) "
        "and the <b>send rate</b> is normal\n"
        " → the PC keeps sending, so the problem is in the <b>USB-CAN adapter ↔ motor CAN segment</b>:\n"
        " 120 Ω termination resistor (about 60 Ω across CANH–CANL with power OFF), wiring contacts, "
        "adapter CAN/CANFD switch (must be CAN), motor ID.</li>\n"
        "<li>If position/turn count resets on recovery after LOST, the <b>motor may have rebooted</b> "
        "→ check the power supply (voltage drop, capacitor for absorbing regenerative energy).</li>\n"
        "<li>If error code 3/4 (overvoltage/undervoltage) appears as well, it is a power supply problem.</li>\n"
        "<li>If <b>checksum errors/resync bytes</b> keep increasing, it is a USB serial quality problem "
        "between PC ↔ adapter (cable/hub).</li>\n"
        "<li>If <b>port errors/reconnects</b> increase, the USB connection itself is dropping "
        "(power management, cable).</li>\n"
        "</ul>\n"
        "When reproducing a problem, turn on the <b>raw CAN log</b> to record every sent and received frame "
        "with timestamps."
    ),
}
