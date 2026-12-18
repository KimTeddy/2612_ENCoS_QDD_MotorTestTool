"""GUI 영어 번역 (left). 키 = 한국어 원문, 값 = 영어."""

EN: dict[str, str] = {
    # ---------------------------------------------------------------- panels/status.py
    "모터 상태": "Motor status",
    "위치": "Position",
    "속도": "Speed",
    "상전류": "Phase current",
    "추정 토크": "Est. torque",
    "모터 온도": "Motor temp",
    "MOS 온도": "MOS temp",
    "제어 모드": "Mode",
    "피드백 경과": "FB age",
    "오류": "Error",
    "목표값": "Setpoint",
    "상전류 × Kt 로 계산한 추정값": "Estimated from phase current × Kt",
    "{kind} 진폭 {amp:g}{unit} @ {freq:g} Hz": "{kind} amplitude {amp:g}{unit} @ {freq:g} Hz",
    # ---------------------------------------------------------------- panels/control.py (mode tabs)
    "현재 위치로": "To current position",
    "목표 위치": "Position setpoint",
    "이동 속도": "Move speed",
    "전류 제한": "Current limit",
    "±180° 초과 목표는 다회전 이동 (전원 재투입 시 회전수 초기화)": (
        "Setpoints beyond ±180° move multi-turn (turn count resets on power cycle)"
    ),
    "목표 속도": "Speed setpoint",
    "출력축 속도 (+/− 방향)": "Output shaft speed (+/− direction)",
    "목표 전류": "Current setpoint",
    "⚠ 무부하에서는 최고 속도까지 가속합니다": "⚠ With no load, the motor accelerates to full speed",
    "목표 토크": "Torque setpoint",
    "전향 토크": "Feedforward torque",
    "모터 전류 = KP·Δ위치 + KD·Δ속도 + 전향토크 ÷ Kt  (매뉴얼 4.1, 무부하 참고: KP 15, KD 0.5)": (
        "Motor current = KP·Δpos + KD·Δspeed + feedforward ÷ Kt  (manual 4.1, no-load guide: KP 15, KD 0.5)"
    ),
    "안전 제한의 최대 전류는 KP·KD 항에 걸리지 않습니다 (모터 PVT 전류 범위까지 나갈 수 있음).": (
        "The safety max current does not limit the KP·KD terms (they can reach the motor's PVT current range)."
    ),
    # ---------------------------------------------------------------- panels/control.py (control panel)
    "제어": "Control",
    "서보 위치": "Servo position",
    "서보 속도": "Servo speed",
    "전류": "Current",
    "토크": "Torque",
    "힘-위치": "Force-position",
    "파형 발생기 (주 목표값에 더함)": "Waveform generator (added to main setpoint)",
    "사인": "Sine",
    "사각": "Square",
    "삼각": "Triangle",
    "형태": "Type",
    "진폭": "Ampl.",
    "주파수": "Freq.",
    "값 변경 즉시 적용 (같은 모드로 제어 중일 때)": "Apply changes immediately (while running in the same mode)",
    "▶ 시작 / 적용  (Ctrl+Enter)": "▶ Start / Apply  (Ctrl+Enter)",
    "■ 정지 (자유, 0 A)": "■ Stop (free, 0 A)",
    "⛔ 비상정지 — 속도 0 유지  (Esc / Space)": "⛔ E-STOP — hold speed 0  (Esc / Space)",
    "연결 필요": "Not connected",
    "먼저 모터에 연결하세요.": "Connect to the motor first.",
    "힘-위치 모드 확인": "Confirm force-position mode",
    "현재 위치({cur:.1f}°)와 목표({target:.1f}°) 차이가 {diff:.1f}° 입니다.\n"
    "KP={kp:g} 로 급격히 움직일 수 있습니다. 계속할까요?": (
        "The current position ({cur:.1f}°) differs from the setpoint ({target:.1f}°) by {diff:.1f}°.\n"
        "With KP={kp:g} the motor may move abruptly. Continue?"
    ),
    "시작 불가": "Cannot start",
    "사용자 정지": "stopped by user",
    "사용자 비상정지": "triggered by user",
    # ---------------------------------------------------------------- panels/control.py (safety panel)
    "안전 제한 (소프트 리밋)": "Safety limits (soft limits)",
    "위치 제한 사용": "Position limit",
    "최대 전류": "Max current",
    "최대 토크": "Max torque",
    "최대 속도": "Max speed",
    "HOLD 전류 제한": "HOLD cur. limit",
    "적용": "Apply",
    "모델 한계 초과 값은 자동으로 잘림": "Values beyond model limits are clamped",
    "PC가 보내는 명령 값에 적용되는 소프트 리밋입니다.\n"
    "모델 절대 한계를 넘는 값은 자동으로 잘립니다.\n"
    "위치 제한 초과 시 속도·전류·토크 모드는 HOLD(속도 0 유지)로 전환됩니다.\n"
    "힘-위치 모드에서는 목표 위치·목표 속도·전향 토크에만 적용됩니다. KP·KD 항의 전류는 "
    "모터가 계산하므로 모터 PVT 전류 범위까지 나갈 수 있습니다.": (
        "Soft limits applied to the command values the PC sends.\n"
        "Values beyond the model's absolute limits are clamped automatically.\n"
        "If the position limit is exceeded, speed/current/torque modes switch to HOLD (hold speed 0).\n"
        "In force-position mode they apply only to the target position, target speed and feedforward torque. "
        "The current from the KP·KD terms is computed by the motor and can reach the motor's PVT current range."
    ),
    "안전 제한 적용: 전류 {cur:g} A, 토크 {tq:g} Nm, 속도 {spd:g} rpm": (
        "Safety limits applied: current {cur:g} A, torque {tq:g} Nm, speed {spd:g} rpm"
    ),
    "안전 제한 적용: 전류 {cur:g} A, 토크 {tq:g} Nm, 속도 {spd:g} rpm, 위치 {lo:g}~{hi:g}°": (
        "Safety limits applied: current {cur:g} A, torque {tq:g} Nm, speed {spd:g} rpm, position {lo:g}~{hi:g}°"
    ),
    # ---------------------------------------------------------------- panels/connection.py
    "포트": "Port",
    "포트 목록 새로고침": "Refresh port list",
    "보드레이트": "Baud",
    "모델": "Model",
    "모터 ID": "Motor ID",
    "연결": "Connect",
    "연결 해제": "Disconnect",
    "ID 조회": "Query ID",
    "0x7FF 로 버스의 모터 ID 를 조회 (모터 1대 연결 시)": "Query the motor ID on the bus via 0x7FF (one motor connected only)",
    "SIM — 가상 모터 (하드웨어 없이 연습)": "SIM — virtual motor (practice without hardware)",
    "{link} (버스에 ID {id} 있음)": "{link} (ID {id} found on bus)",
    # ---------------------------------------------------------------- panels/log.py
    "이벤트 로그": "Event log",
    "자동 스크롤": "Auto-scroll",
    "지우기": "Clear",
}
