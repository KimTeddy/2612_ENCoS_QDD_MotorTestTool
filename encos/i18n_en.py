"""라이브러리(encos) 메시지의 영어 번역. 키 = 한국어 원문, 값 = 영어."""

EN: dict[str, str] = {
    # ------------------------------------------------------------------ protocol.py
    # QUERY_NAMES_KO
    "현재 위치 (deg)": "Position (deg)",
    "현재 속도 (rpm)": "Speed (rpm)",
    "현재 상전류 (A)": "Phase current (A)",
    "현재 입력 전력 (W)": "Input power (W)",
    "가속도 (rad/s²)": "Acceleration (rad/s²)",
    "토크 상수 Kt (Nm/A)": "Torque constant Kt (Nm/A)",
    "PVT KP 범위": "PVT KP range",
    "PVT KD 범위": "PVT KD range",
    "PVT 위치 범위 (rad)": "PVT position range (rad)",
    "PVT 속도 범위 (rad/s)": "PVT speed range (rad/s)",
    "PVT 토크 범위 (Nm)": "PVT torque range (Nm)",
    "PVT 전류 범위 (A)": "PVT current range (A)",
    "SW/HW 버전": "SW/HW version",
    "CAN 타임아웃 (ms)": "CAN timeout (ms)",
    "전류 루프 KP/KI": "Current loop KP/KI",
    "속도 루프 KP/KI": "Speed loop KP/KI",
    "위치 루프 KP/KD": "Position loop KP/KD",
    "Kt 보정 모드": "Kt calibration mode",
    "Kt 분할 계수표": "Kt segment coefficients",
    "브레이크 상태": "Brake status",
    "영점 오프셋 (deg)": "Zero offset (deg)",
    "엔코더 각도": "Encoder angle",
    # ERROR_TEXT_KO / error_text()
    "정상": "OK",
    "모터 과열": "Motor over-temperature",
    "모터 과전류": "Motor over-current",
    "전압 과다": "Over-voltage",
    "전압 부족": "Under-voltage",
    "엔코더 오류": "Encoder error",
    "브레이크 전압 과다": "Brake over-voltage",
    "DRV 드라이버 오류": "DRV driver fault",
    "알 수 없는 오류": "Unknown error",
    # ------------------------------------------------------------------ motor.py
    # LINK_TEXT_KO
    "연결 안 됨": "Not connected",
    "시리얼 포트 오류 (재연결 중)": "Serial port error (reconnecting)",
    "모터 응답 대기": "Waiting for motor",
    "정상 통신": "Online",
    "모터 응답 끊김": "Motor not responding (LOST)",
    # MODE_TEXT_KO
    "비활성": "Idle",
    "힘-위치 혼합": "Force-position",
    "서보 위치": "Servo position",
    "서보 속도": "Servo speed",
    "전류": "Current",
    "토크": "Torque",
    "정지 유지(HOLD)": "Hold (HOLD)",
    # describe_setpoint()
    "KP={kp:g} KD={kd:g} 위치={pos:.2f}° 속도={vel:g}rad/s 토크={tq:g}Nm": (
        "KP={kp:g} KD={kd:g} pos={pos:.2f}° speed={vel:g}rad/s torque={tq:g}Nm"
    ),
    "위치={pos:g}° 속도={spd:g}rpm 전류제한={cur:g}A": "pos={pos:g}° speed={spd:g}rpm I-limit={cur:g}A",
    "속도={spd:g}rpm 전류제한={cur:g}A": "speed={spd:g}rpm I-limit={cur:g}A",
    "전류={cur:g}A": "current={cur:g}A",
    "토크={tq:g}Nm": "torque={tq:g}Nm",
    # Motor: 상태·제어
    "대상 모터 ID = {id}": "Target motor ID = {id}",
    "시리얼 포트가 열려 있지 않습니다.": "Serial port is not open.",
    "모터와 통신이 정상이 아닙니다 ({link}).": "Motor is not communicating normally ({link}).",
    "제어 루프가 실행 중이 아닙니다 (start() 필요).": "Control loop is not running (start() required).",
    "모터가 제어 중입니다. 먼저 정지(비활성)하세요.": "Motor is under control. Stop it (idle) first.",
    "모터 오류 상태입니다 ({text}). 오류가 해제된 뒤 시작하세요.": (
        "Motor is in an error state ({text}). Start again after the error clears."
    ),
    "연결이 종료되어 작업이 취소되었습니다.": "The operation was cancelled because the connection closed.",
    "목표값 {name} 이(가) 올바른 숫자가 아닙니다: {value}": "Setpoint {name} is not a valid number: {value}",
    "제어 시작 [{mode}] {sp}": "Control started [{mode}] {sp}",
    "제어 해제 (0 A, 자유 상태)": "Control released (0 A, free coasting)",
    "비상 정지 → 속도 0 유지(HOLD)": "E-STOP → holding speed 0 (HOLD)",
    "모터 오류 코드 {code}: {text}": "Motor error code {code}: {text}",
    "모터 오류 해제": "Motor error cleared",
    "제어 루프 예외: {err}": "Control loop exception: {err}",
    "모터 오류: {text}": "Motor error: {text}",
    # Motor: 통신 감시
    "모터 응답 복구 ({dur:.2f}s 끊김). 제어는 자동 재개되지 않습니다.": (
        "Motor responding again (lost for {dur:.2f}s). Control does not resume automatically."
    ),
    "모터 응답 끊김: {ms:.0f} ms 동안 응답 없음 (연속 미응답 {n}회). "
    "PC 송신은 계속 중 → 모듈↔모터 CAN 구간(배선/종단저항/전원)을 의심": (
        "Motor not responding: no response for {ms:.0f} ms ({n} missed in a row). "
        "PC is still sending → suspect the adapter↔motor CAN link (wiring/termination resistor/power)"
    ),
    "모터 응답 확인 (ID {id})": "Motor response confirmed (ID {id})",
    "통신 끊김으로 제어 해제. 복구 후 다시 시작하세요": (
        "Control released due to lost communication. Restart after recovery"
    ),
    "버스에서 모터 ID {found} 가 응답했습니다 (현재 설정 ID {current}). 모터 ID 를 맞추세요.": (
        "Motor ID {found} responded on the bus (configured ID {current}). Set the motor ID to match."
    ),
    "소프트 위치 제한 초과 ({pos:.1f}°)": "Soft position limit exceeded ({pos:.1f}°)",
    # Motor: PVT 범위 동기화
    "PVT 범위 일부 조회 실패 (코드 {missing}) → 해당 항목은 모델 기본값 사용": (
        "Some PVT range queries failed (codes {missing}) → using model defaults for those"
    ),
    "모터 설정 범위가 모델 기본값과 다릅니다 (모터 값 사용): {diffs}": (
        "Motor ranges differ from model defaults (using motor values): {diffs}"
    ),
    "PVT 범위·Kt 확인: {model} 기본값과 일치": "PVT ranges/Kt checked: match {model} defaults",
    # Motor: 설정 (모드 0x06)
    "설정 {name} 응답 없음 (실패 가능)": "Setting {name}: no response (may have failed)",
    "설정 {name} 성공 {values}": "Setting {name} OK {values}",
    "설정 {name} 실패": "Setting {name} failed",
    "CAN 타임아웃 0(보호 해제)은 위험하여 허용하지 않습니다.": (
        "CAN timeout 0 (protection off) is dangerous and not allowed."
    ),
    "max 는 min 보다 커야 합니다.": "max must be greater than min.",
    # Motor: 0x7FF 명령 (영점/ID)
    "ID 조회: 모터 ID = {id}": "ID query: motor ID = {id}",
    "ID 조회 실패 (응답 없음)": "ID query failed (no response)",
    "ID 조회 실패 ({kind})": "ID query failed ({kind})",
    "모터가 회전 중입니다 ({spd:.1f} rpm). 정지 후 영점을 설정하세요.": (
        "Motor is rotating ({spd:.1f} rpm). Stop it before setting zero."
    ),
    "영점 설정 성공 (오프셋 {offset}°)": "Zero set successfully (offset {offset}°)",
    "영점 설정 성공": "Zero set successfully",
    "영점 설정 실패 — 정지 상태/알람 여부 확인": "Set zero failed — check that the motor is stopped / no alarm",
    "영점 설정 실패 ({kind}) — 정지 상태/알람 여부 확인": (
        "Set zero failed ({kind}) — check that the motor is stopped / no alarm"
    ),
    "ID 범위는 1~0x7FE": "ID range is 1~0x7FE",
    "모터 ID 변경 성공: {old} → {new}": "Motor ID changed: {old} → {new}",
    "모터 ID 변경 실패 (응답 없음)": "Motor ID change failed (no response)",
    "모터 ID 변경 실패 ({kind})": "Motor ID change failed ({kind})",
    "모터 ID 리셋 성공 → ID 1": "Motor ID reset → ID 1",
    "모터 ID 리셋 실패 (응답 없음)": "Motor ID reset failed (no response)",
    # ------------------------------------------------------------------ bus.py
    "포트 열림: {desc}": "Port opened: {desc}",
    "포트 닫힘": "Port closed",
    "프레임 디코드 예외: {err}": "Frame decode exception: {err}",
    "수신 리스너 예외: {err}": "RX listener exception: {err}",
    "포트 닫기 전 정리 중 예외: {err}": "Exception while cleaning up before closing the port: {err}",
    "시리얼 포트 오류: {err}. 자동 재연결 시도": "Serial port error: {err}. Reconnecting automatically",
    "시리얼 포트 오류: {err}. 재연결 필요": "Serial port error: {err}. Reconnect required",
    "시리얼 포트 재연결 성공 ({down:.1f}s 끊김)": "Serial port reconnected (down for {down:.1f}s)",
    # ------------------------------------------------------------------ recorder.py
    # RECORD_FIELDS 이름 (label)
    "시간 (기록 시작 = 0)": "Time (recording start = 0)",
    "위치": "Position",
    "속도": "Speed",
    "상전류": "Phase current",
    "추정 토크 (전류 × Kt)": "Est. torque (current × Kt)",
    "목표 위치": "Position setpoint",
    "목표 속도": "Speed setpoint",
    "목표 전류": "Current setpoint",
    "목표 토크": "Torque setpoint",
    "모터 온도": "Motor temp",
    "MOS 온도": "MOS temp",
    "제어 모드 번호": "Control mode number",
    "모터 오류 코드": "Motor error code",
    "피드백 경과 시간": "Feedback age",
    # RECORD_FIELDS 도움말 (help)
    "실제 샘플링 시각": "Actual sampling time",
    "해당 모드가 아니면 빈 칸": "Blank when not in that mode",
    "전류 모드: 목표 전류, 토크 모드: 목표 토크 ÷ Kt. 그 밖의 모드는 빈 칸": (
        "Current mode: target current; torque mode: target torque ÷ Kt. Blank in other modes"
    ),
    "토크 모드: 목표 토크, 전류 모드: 목표 전류 × Kt. 그 밖의 모드는 빈 칸": (
        "Torque mode: target torque; current mode: target current × Kt. Blank in other modes"
    ),
    "0 비활성, 1 힘-위치, 2 서보 위치, 3 서보 속도, 4 전류, 5 토크, 6 정지 유지(HOLD)": (
        "0 idle, 1 force-position, 2 servo position, 3 servo speed, 4 current, 5 torque, 6 hold (HOLD)"
    ),
    "0 정상, 1~7 매뉴얼 오류 코드": "0 OK, 1~7 error codes per manual",
    "그 행의 값이 몇 ms 전에 받은 피드백인지": "How many ms ago the feedback in that row was received",
    # CsvRecorder 오류
    "알 수 없는 기록 항목: {names}": "Unknown record fields: {names}",
    "기록할 데이터를 하나 이상 고르세요.": "Select at least one data field to record.",
    "같은 항목이 두 번 들어 있습니다.": "The same field is included twice.",
    "샘플링 주파수는 0 초과 {max_hz:g} Hz 이하여야 합니다.": (
        "Sampling rate must be above 0 and at most {max_hz:g} Hz."
    ),
    # load_record_csv 오류
    "첫 줄에 열 이름이 없습니다 (빈 파일이거나 CSV 가 아님).": "The first line has no column names (empty file or not a CSV).",
    "데이터 행이 없습니다.": "The file has no data rows.",
    "숫자 데이터가 없습니다. 이 프로그램이 기록한 CSV 인지 확인하세요.": (
        "No numeric data. Check that this is a CSV recorded by this program."
    ),
    # ------------------------------------------------------------------ simulator.py
    "SIM (가상 모듈/모터)": "SIM (virtual adapter/motor)",
}
