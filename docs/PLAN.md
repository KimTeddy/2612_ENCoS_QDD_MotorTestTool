# ENCoS EC-A13715-P1-12.67 파이썬 구동 프로그램 — 구현 계획

## 1. 배경 (Context)

- **문제**: 제조사 툴 `ENCoS_MotorToolV1.25`(Qt5/C++)가 불안정함. 모터 통신이 끊기거나, 프로그램이 꺼지거나, 창 크기를 조절하면 모터 연결이 끊김. PC↔USB-CAN 모듈 시리얼은 유지되고, **모듈↔모터 구간이 끊기는 것처럼 보임**.
- **원인 분석 (자료 기반 추정)**
  1. 모터에는 **CAN 하트비트 타임아웃(기본 500 ms)** 이 있음 (매뉴얼 3.5, 9.2.10). 500 ms 동안 제어 명령이 없으면 모터가 멈춤. 문답(Q&A) 모드라서 명령이 없으면 피드백도 오지 않음. 그래서 PC 쪽에서는 "모터 연결이 끊긴 것"처럼 보임.
  2. `MotorTool.exe`를 문자열 분석한 결과, 제어 프레임 송신(`timer_motorCtrlSendData_Slot`)과 시리얼 수신(`serialPortReadyRead_Slot`)이 모두 **GUI 스레드의 QTimer/시그널**에서 돌아감. Windows에서 창 크기 조절이나 이동은 모달 루프로 GUI 스레드를 붙잡아 둠. 그동안 송신이 멈추면 500 ms 타임아웃이 걸리고, 이것이 증상과 정확히 맞음.
  3. 제조사 Python Demo에도 버그가 있음: `& 0xFF` 마스킹 누락으로 서보 위치 명령에서 `bytearray` 예외 발생, 음수 전류/토크 인코딩 오류, 피드백 전류를 signed가 아닌 unsigned로 해석. 그대로 쓸 수 없음.
- **목표**: 통신과 제어 루프를 GUI와 완전히 분리하고, 끊김을 진단·자동 복구하는 **파이썬 라이브러리 + GUI**를 만든다. 대상은 모터 1개(EC-A13715-P1-12.67), 실행은 **다른 PC**에서 함 (휴대 가능한 패키징 필요).

## 2. 참고 자료에서 확정한 사양

**PC↔USB-CAN 모듈 시리얼 프레임** (Demo `serial_comm_module.py`)
`0xAA | ID_H | ID_L | LEN(=data+5) | DATA(0~8B) | CHECKSUM(앞 바이트 합 & 0xFF)`, 115200-8N1. CAN은 1 Mbps, 표준 프레임.

**EC-A13715-P1-12.67 힘-위치 프로토콜 범위** (매뉴얼 Table 9-1)
KP 0~500, **KD 0~50**, SPD ±18 rad/s, POS ±12.5 rad, **TOR ±320 Nm**, **CUR ±220 A**, Kt 2.5 Nm/A.
판매처 사양: 정격 48 V, 정격 110 Nm, 피크 320 Nm, 최대 약 135 rpm, 듀얼 엔코더. **브레이크 없음** (판매 버전은 "CAN & Dual Encoder" 하나뿐).

**CAN 명령** (데이터 0번 바이트의 상위 3비트가 모드)
| 모드 | 바이트0 | 길이 | 내용 |
|---|---|---|---|
| 힘-위치 혼합 | `0x00` | 8 | KP u12, KD u9, POS u16, SPD u12, TOR u12 → 응답은 항상 Type1 |
| 서보 위치 | `0x20` | 8 | float32 각도(deg), 속도 u15(×10 rpm), 전류제한 u12(×10 A), ack u2 |
| 서보 속도 | `0x40\|ack` | 7 | float32 rpm, 전류제한 u16(×10 A) |
| 전류/토크/제동 | `0x60\|ctrl<<2\|ack` | 3 | int16 (×100 A 또는 Nm). ctrl: 0 전류, 1 토크, 2 가변댐핑, 3 에너지소모, 4 회생 |
| 파라미터 설정 | `0xC0` | 3~8 | 코드 0x01 가속도, 0x04 Kt, 0x05~0x0A PVT 범위, 0x0B CAN타임아웃, 0x0C~0x0E PID, 0x11 영점오프셋 |
| 파라미터 조회 | `0xE1` | 2 | 조회 코드 1~5, 22~39 |
| ID/영점 (ID `0x7FF`) | — | 4~6 | 영점 `id 00 03`, ID설정 `old 00 04 new`, ID리셋 `7F7F 00 05 7F7F`, ID조회 `FFFF 00 82` |

**피드백 프레임**: 바이트0 = `type<<5 | error`.
- Type1: pos u16(rad), spd u12(rad/s), cur u12(A, CUR 범위), 모터온도, MOS온도. 온도는 `(raw-50)/2`.
- Type2: float32 위치(deg), int16 전류/100, 온도.
- Type3: float32 속도(rpm), int16 전류/100, 온도.
- Type4: 설정 결과. Type5: 조회 결과.
- 설정 응답 `FF FE code value...`는 별도로 파싱.
- 에러 코드: 1 과열, 2 과전류, 3 과전압, 4 저전압, 5 엔코더, 6 브레이크전압, 7 DRV.

**운용 규칙**
- 영점, ID, 통신모드 설정 후에는 500 ms 이상 기다린 뒤 다음 명령을 보냄.
- 영점 설정은 모터가 정지 상태이고 알람이 없을 때만 됨.
- 전원 투입 후 5초 이상 기다린 뒤 제어 시작.

## 3. 아키텍처

```
2612_ENCoS_QDD_MotorTestTool/   (2026-12 폴더 이름 변경, 이전: ENCoS_motor_py)
├─ pyproject.toml / requirements.txt / README.md / run_gui.bat / run_cli.bat
├─ docs/PLAN.md                 ← 이 계획서 사본 (구현 1단계에서 저장)
├─ encos/                       ← Qt 비의존 코어 라이브러리
│  ├─ models.py      MotorModel(dataclass) + EC_A13715_P1_12_67 프리셋 (Table 9-1 전 모델 포함)
│  ├─ protocol.py    순수 encode/decode 함수 (I/O 없음, 모든 바이트 & 0xFF, signed 처리)
│  ├─ framing.py     0xAA 프레임 인코더 + 스트리밍 디코더 (재동기화, 체크섬/길이 검증, 오류 카운트)
│  ├─ transport.py   SerialTransport(pyserial) — open/close/재연결, 예외를 상태로 변환
│  ├─ bus.py         BusWorker: RX 스레드 + 제어 스레드, 요청/응답 매칭, 통계, raw 로그
│  ├─ motor.py       Motor API: 모드 명령, 조회/설정, 상태 머신, keepalive 루프
│  ├─ simulator.py   가상 모듈+모터 (하드웨어 없이 테스트/데모, 장애 주입 가능)
│  └─ recorder.py    CSV 데이터 기록, raw 프레임 로그(회전 파일)
├─ encos_gui/                   ← PySide6 + pyqtgraph GUI
│  ├─ app.py (진입점, --sim 옵션), main_window.py
│  └─ panels/ connection, status, control(모드 탭), plot, query_settings, log
├─ tools/cli.py                 ← 포트 스캔, ID 조회, ping, 전체 조회, 모니터, 간단 조그
├─ tools/build_exe.bat          ← (선택) PyInstaller로 단일 폴더 exe 생성
└─ tests/  test_protocol.py, test_framing.py, test_bus_sim.py
```

### 3.1 안정성 설계 (핵심)
1. **통신과 제어는 GUI와 완전히 분리**
   - 시리얼 포트는 `BusWorker`가 단독으로 소유함. RX 전용 스레드(블로킹 read, timeout 10 ms)와 제어 스레드(고정 주기, 기본 200 Hz, 최대 500 Hz)로 나눔.
   - 순수 `threading`으로 만들어서 Qt 이벤트 루프와 무관함. 창 크기 조절, 이동, 그래프 렌더링이 송신 주기에 영향을 주지 않음.
   - GUI는 30 Hz QTimer로 lock 보호된 **상태 스냅샷만 읽음** (시그널 폭주 없음).
2. **문답 흐름 제어**: 한 주기에 명령 1개를 보내고 응답을 기다림 (타임아웃 기본 20 ms). 모듈과 버스에 프레임을 쌓아 넘치게 하지 않음. 미응답, 연속 미응답, RTT, 응답률을 측정함.
   - 조회/설정 같은 단발 작업도 제어 스레드에서 실행함. 제어 중에는 제어 명령과 번갈아 하나씩만 실행하고, 모터 오류 반응과 해제(0 A) 명령이 작업보다 먼저임 (2026-12 리뷰 반영).
3. **Keepalive**
   - 모드가 활성일 때는 현재 모드 명령을 계속 송신함.
   - 비활성(연결만 됨)일 때는 조회 명령(위치/속도/전류를 번갈아)으로 30 Hz 폴링해서 온라인 여부를 확인함.
4. **상태 머신**: `DISCONNECTED → PORT_OPEN → MOTOR_ONLINE → ACTIVE`, 그리고 `FAULT`(에러 코드), `LOST`(연속 N회 미응답).
   - LOST가 되면 저속(5 Hz) 폴링을 계속하고, 응답이 돌아오면 자동으로 ONLINE으로 복귀함.
   - **복귀해도 모션은 자동으로 재개하지 않고 사용자가 다시 Enable해야 함** (안전).
   - 시리얼 예외가 나면 1초 간격으로 같은 포트를 자동 재오픈함.
5. **정지 동작**
   - `Disable` = 0 A 전류 명령 후 폴링으로 전환.
   - `E-STOP` = 서보 속도 0 rpm 홀드 (매뉴얼에서 권장하는 제동 방식). 스페이스바 단축키 제공. 방식은 설정에서 바꿀 수 있음.
   - 프로그램이 종료되거나 크래시하면 송신이 멈추고, 모터 자체의 500 ms 타임아웃으로 정지함 (최종 안전장치). **CAN 타임아웃을 0으로 끄는 설정은 GUI에서 막음.**
6. **스케일 불일치 방지**: 연결 시 조회 코드 22~28(Kt, KP/KD/POS/SPD/TOR/CUR 범위)로 **모터에 실제 설정된 범위를 읽어서** 인코딩과 디코딩에 씀. 프리셋 값과 다르면 경고함.
7. **크래시 방지**
   - PySide6를 씀 (PyQt5는 슬롯 예외 시 앱이 abort됨).
   - `sys.excepthook`과 스레드 excepthook으로 예외를 로그에 남기고 계속 실행함.
   - 워커 스레드의 모든 루프는 try/except로 감싸고 상태와 이벤트로 보고함.
8. **Windows 타이밍**: `time.perf_counter` 기반 절대시각 스케줄링(드리프트 보정). Python 3.11 미만이면 `timeBeginPeriod(1)`을 적용함.
9. **진단 패널 / 로그**
   - TX/RX 수, 응답률, RTT 평균/최대, 최대 송신 간격(gap), 체크섬 오류, 재동기화 바이트, 최근 에러 코드, LOST 발생 시각과 지속시간.
   - raw 프레임 로그를 파일로 저장할 수 있음.
   - 이 정보로 "모듈↔모터 끊김"이 PC 송신 공백 때문인지, CAN 버스 문제(종단저항, 배선) 때문인지, 모터 리셋(전원) 때문인지 구분함.

### 3.2 라이브러리 API (예시)
```python
from encos import Bus, Motor, models
with Bus("COM5") as bus:
    m = Motor(bus, motor_id=1, model=models.EC_A13715_P1_12_67)
    m.sync_limits()                       # 모터에서 PVT 범위·Kt 읽기
    m.start(rate_hz=200)                  # 백그라운드 keepalive 제어 루프
    m.servo_position(deg=90, rpm=20, current_limit=10)
    print(m.state.position_deg, m.state.current_a, m.state.error)
    m.disable()
```
- 저수준: `bus.request(can_id, payload, match=..., timeout=0.02)`
- 설정/조회: `m.query(code)`, `m.set_zero()`, `m.set_can_timeout(ms)` 등

### 3.3 피드백 수신 전략
- 힘-위치 모드: 항상 Type1을 받음.
- 그 외 모드: ack 타입을 [2,3,1] 순서로 번갈아 요청함.
  - Type2: 고해상도 위치(deg)와 0.01 A 전류.
  - Type3: rpm 속도.
  - Type1: MOS 온도.
- 표시 단위: deg/rad, rpm/rad·s⁻¹, A, 추정 토크 Nm(= I×Kt), °C.

### 3.4 GUI 구성 (한국어 UI)
- **연결 바**: 포트 목록과 새로고침, 보드레이트(115200), 연결/해제, 모터 ID, ID 조회, 상태 LED(포트/모터/에러).
- **상태 패널**: 위치, 속도, 전류, 추정 토크, 모터/MOS 온도, 에러 문구, 통신 통계.
- **제어 탭**: 힘-위치 / 서보 위치 / 서보 속도 / 전류 / 토크.
  - 입력값은 모델 범위로 clamp하고, 사용자 소프트 리밋을 둠. 기본값은 보수적으로: 전류 10 A, 토크 20 Nm, 속도 30 rpm.
  - Enable 토글, Apply 버튼, 선택형 실시간 반영, Disable, E-STOP을 둠.
  - (선택) 사인/스텝 함수 발생기.
- **실시간 그래프**: pyqtgraph, 최근 10초, numpy 링버퍼.
- **조회/설정 탭**
  - 전체 원클릭 조회 (코드 1~5, 22~34, 38, 39).
  - 영점 설정은 확인 창을 띄우고, 비활성·정지 상태에서만 허용함.
  - ID 설정과 리셋.
  - 고급 항목은 "고급 설정 잠금 해제" 체크 후에만 쓸 수 있음: 가속도, CAN 타임아웃, PVT 범위, 전류/속도/위치 PID.
- **로그 콘솔**: 이벤트 로그, raw 프레임 보기 토글(스로틀링), CSV 기록 시작/정지.

## 4. 구현 단계

1. **스캐폴드**
   - 이 계획서를 `docs/PLAN.md`로 저장함.
   - `pyproject.toml`과 `requirements.txt`를 만듦 (Python 3.10~3.13, `pyserial`, `PySide6`, `pyqtgraph`, `numpy`, dev: `pytest`, 선택: `pyinstaller`).
   - 이 PC에서는 개발과 테스트용으로 `uv`로 `.venv`를 만듦.
2. **프로토콜 코어**: `models.py`, `protocol.py`, `framing.py`와 단위 테스트 (매뉴얼 예제 프레임을 테스트 벡터로 사용, 5장 참고).
3. **통신 코어**
   - `transport.py`, `bus.py`, `motor.py`, `simulator.py`를 만듦.
   - 시뮬레이터 기반 테스트: 장애 주입(응답 누락, 쓰레기 바이트, 포트 예외)과 복구, keepalive 간격.
4. **CLI** (`tools/cli.py`): `ports`, `id`, `ping`, `query-all`, `monitor`, `jog`. 다른 PC에서 하드웨어를 처음 확인할 때 씀.
5. **GUI**: 패널 구현, `--sim` 모드.
6. **배포**
   - `run_gui.bat`과 `run_cli.bat`: venv가 없으면 만들고 의존성을 설치함.
   - README(한국어): 설치, 사용법, 안전 수칙, 끊김 진단 가이드(120 Ω 종단, 전원, 로그 해석).
   - (선택) `build_exe.bat`: Python 없는 PC를 위한 exe 생성.

## 5. 검증

**단위 테스트** (`pytest`): 매뉴얼 예제와 바이트 단위로 일치해야 함.

| 항목 | 입력 | 기대 프레임 |
|---|---|---|
| 힘-위치 | KP20, KD5 (KD 범위 0~5, TOR ±30) | `01 47 FF 7F FF 7F F7 FF` |
| 서보 위치 | 0°, 50 rpm, 10 A, ack1 | `20 00 00 00 00 7D 01 91` |
| 서보 위치 | 90°, 20 rpm, 5 A, ack2 | `28 56 80 00 00 32 00 CA` |
| 서보 위치 | -90° | `38 56 80 00 00 32 00 CA` |
| 서보 속도 | 50 rpm, 10 A, ack1 | `41 42 48 00 00 00 64` |
| 서보 속도 | -60 rpm, 5 A, ack3 | `43 C2 70 00 00 00 32` |
| 전류 | 3 A / -5 A, ack2 | `62 01 2C` / `62 FE 0C` |
| 토크 | 5 Nm | `65 01 F4` |
| 제동 | 가변댐핑 / 에너지소모 / 회생 | `69 00 00` / `6D 01 F4` / `71 01 F4` |

- 설정 명령: `C0 01 07 D0`, `C0 04 00 FA`, `C0 05 00 00 01 F4`, `C0 06 00 00 00 32`, `C0 07 FB 1E 04 E2` (매뉴얼 예제의 `FA 1E` 는 오타: −1250 = `FB 1E`), `C0 08 F8 F8 07 08`, `C0 09 FC 7C 03 84`, `C0 0A FC 7C 03 84`, `C0 0B 01 F4`, `C0 0C 00 64 01 F4`, `C0 0D 02 58 27 10`, `C0 0E 02 58 00 04`, `C0 11 03 E8`.
- 0x7FF 명령: `00 01 00 03`, `00 01 00 04 00 02`, `7F 7F 00 05 7F 7F`, `FF FF 00 82`.
- 피드백 디코드: Type1~5, `FF FE` 설정 응답, 음수 전류.
- 프레이밍: 잡음 바이트, 분할 수신, 체크섬 오류 후 재동기화.

**시뮬레이터 통합 테스트**
- 메인 스레드를 2초간 블로킹해도 시뮬레이터가 받은 명령 간격이 50 ms 미만이어야 함 (GUI 정지 내성).
- 응답 누락을 주입하면 LOST가 되고, 응답이 돌아오면 자동 복귀해야 함 (모션은 재개하지 않음).
- 포트 예외를 주입하면 자동 재연결되어야 함.

**GUI 스모크 테스트** (이 PC, `--sim`): 모드별로 동작시키면서 창 크기 조절과 이동을 반복함. 진단 패널의 최대 송신 간격이 20 ms 미만으로 유지되는지 확인함.

**하드웨어 체크리스트** (다른 PC, 사용자가 수행)
1. 연결 후 ID 조회와 전체 조회를 실행하고, PVT 범위가 Table 9-1과 같은지 확인함.
2. 전류 모드 1 A, 서보 속도 10 rpm, 서보 위치 ±30°, 힘-위치(KP 15, KD 0.5) 순서로 점진 테스트함.
3. 동작 중에 창 크기 조절, 이동, 최소화를 해봄.
4. 30분 연속 운전(soak)에서 응답률 99.9% 이상이고 LOST가 0회인지 확인함. LOST가 나면 진단 로그로 원인을 분류함.

## 6. 범위 밖 / 가정
- CAN FD 모드, 자동보고 모드, 다중 모터 동시 제어는 이번 범위에서 제외함 (구조는 확장 가능하게 둠).
- 브레이크(전자기) 명령은 `protocol.py`에 인코더만 두고 GUI에는 노출하지 않음.
- 실행 PC는 Windows로 가정함 (pyserial 기반이라 Linux에서도 동작은 가능).
