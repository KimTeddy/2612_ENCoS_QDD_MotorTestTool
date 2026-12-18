# ENCoS QDD 모터 테스트 툴 (EC-A13715-P1-12.67)

ENCoS QDD 모터를 ENCoS USB-CAN 모듈(시리얼 `0xAA` 프로토콜)로 구동하는 **파이썬 라이브러리 + GUI + CLI** 입니다.
제조사 툴(MotorTool V1.25)에서 생기던 통신 끊김, 프로그램 종료, 창 크기 조절 시 끊김 문제를 구조적으로 해결하는 것이 목적입니다.

- 설계 문서: [docs/PLAN.md](docs/PLAN.md)
- 배포(GitHub Releases) 절차: [docs/RELEASE.md](docs/RELEASE.md)
- 근거 자료: `자료/` 폴더 (매뉴얼 V1.19EAP, 제조사 C/Python 데모)

---

## 1. 왜 끊겼나, 그리고 이 프로그램은 무엇이 다른가

모터는 **500 ms 동안 제어 명령이 없으면 스스로 멈춥니다** (매뉴얼 3.5, CAN 타임아웃 보호).
문답(Q&A) 방식이라 명령을 안 보내면 피드백도 오지 않습니다. 그래서 PC 쪽에서는 "모듈↔모터 연결이 끊긴 것"처럼 보입니다.

MotorTool.exe 는 제어 명령 송신과 시리얼 수신을 **GUI 스레드의 타이머**에서 처리합니다.
Windows 에서 창 크기를 조절하거나 창을 끄는 동안 GUI 스레드가 붙잡히면 송신이 멈추고, 그 결과 500 ms 타임아웃이 걸립니다.

이 프로그램의 대응:

| 항목 | 내용 |
|---|---|
| 통신/제어 분리 | 시리얼 수신 전용 스레드 + 제어 전용 스레드 (Qt 와 무관). GUI 는 30 Hz 로 상태만 읽음 |
| 고정 주기 송신 | 기본 200 Hz, 명령 1개 보내고 응답 대기 (모듈/버스 과부하 방지) |
| 측정 결과 (가상 모터) | 창 크기 연속 변경 중 200 Hz, GUI 2초 정지 중 200 Hz (최대 간격 5.8 ms), GUI CPU 100% 중 168 Hz (최대 간격 8 ms) |
| 끊김 감지/복구 | 응답이 300 ms 없으면 LOST, 제어 해제. 응답이 돌아오면 자동으로 ONLINE (모션 자동 재개는 안 함) |
| 포트 오류 | USB 시리얼 오류 시 1초 간격 자동 재연결 |
| 오류 처리 | 모터 오류 코드 발생 시 HOLD(속도 0 유지). GUI 예외가 나도 프로그램/통신은 계속 동작 |
| 진단 | 응답률, RTT, 최대 명령 간격, LOST 횟수, 체크섬 오류, raw CAN 로그 |

---

## 2. 설치 / 실행 (다른 PC)

### 방법 A — exe 폴더 복사 (Python 불필요, 권장)
1. 이 PC에서 `tools\build_exe.bat` 실행 → `dist\ENCoSMotor\` 폴더 생성 (약 160 MB)
2. `dist\ENCoSMotor` 폴더 전체를 다른 PC로 복사
3. `ENCoSMotor.exe` (GUI) 또는 `encos-cli.exe` (명령줄) 실행

### 방법 B — Python 으로 실행
1. Python 3.10~3.13 설치 (또는 [uv](https://docs.astral.sh/uv/))
2. 이 폴더를 복사 (`.venv`, `dist`, `build` 폴더는 제외)
3. `run_gui.bat` 더블클릭. 처음 한 번만 가상환경을 만들고 패키지를 설치합니다 (인터넷 필요).

```
run_gui.bat            일반 실행
run_gui.bat --sim      가상 모터로 바로 연결 (하드웨어 없이 연습)
run_cli.bat ports      시리얼 포트 목록
```

**USB-CAN 모듈 준비**
- 모듈 오른쪽 스위치를 **CAN** 으로 둡니다 (CAN FD 아님).
- 포트가 안 보이면 모듈에 동봉된 시리얼 드라이버를 설치합니다.

---

## 3. GUI 사용법

1. **포트** 를 선택하고 **[연결]** 을 누릅니다. 상단 LED 가 초록 "정상 통신" 이 되면 준비 완료입니다.
   - 노랑 "모터 응답 대기" 에서 멈춰 있으면 [ID 조회] 로 실제 ID 를 확인하세요. 다른 ID 가 감지되면 로그에 표시됩니다.
   - 연결되면 모터에 설정된 PVT 범위(Table 9-1)를 자동으로 읽어 스케일에 반영합니다.
2. 왼쪽 **제어** 에서 탭(서보 위치 / 서보 속도 / 전류 / 토크 / 힘-위치)을 고르고 값을 입력한 뒤 **[▶ 시작/적용]** (Ctrl+Enter) 을 누릅니다.
   - "값 변경 즉시 적용" 을 켜면 같은 모드로 제어 중일 때 값이 바로 반영됩니다.
   - 파형 발생기: 주 목표값에 사인, 사각, 삼각파를 더합니다 (제어 스레드에서 계산하므로 GUI 와 무관하게 매끄럽게 동작).
3. 정지 방법:
   - **[■ 정지]**: 0 A, 자유 상태
   - **⛔ 비상정지** (우측 상단, **Esc / Space**): 속도 0 rpm 유지 (매뉴얼 권장 제동)
     - 숫자 입력칸에 커서가 있어도, 모터가 도는 중 확인 창이 떠 있어도 키로 동작합니다 (확인 창이 떠 있으면 마우스로는 버튼을 누를 수 없으니 **Esc**).
     - 경로 같은 글자 입력칸에서는 Space 가 공백으로 입력되므로 **Esc** 를 쓰세요.
     - 모터 오류(과열 등)가 남아 있는 동안에는 시작이 거부됩니다. 오류가 해제된 뒤 다시 시작하세요.
4. **안전 제한**: 최대 전류, 토크, 속도와 위치 범위입니다.
   - 기본값은 보수적으로 잡았습니다 (10 A / 20 Nm / 30 rpm).
   - 필요하면 올리고 [적용] 을 누르세요.
   - **힘-위치 모드 주의**: 모터 전류 = KP·Δ위치 + KD·Δ속도 + 전향토크 ÷ Kt (매뉴얼 4.1) 를 모터가 직접 계산합니다.
     안전 제한은 PC 가 보내는 목표 위치·목표 속도·전향 토크에만 걸리고, **KP·KD 항의 전류는 최대 전류 제한을 따르지 않습니다**
     (모터 PVT 전류 범위 ±220 A 까지). 목표 위치를 현재 위치 가까이 두고 KP 를 작게 시작하세요.
5. 오른쪽 탭
   - **실시간 그래프**: 그래프마다 위쪽 목록에서 표시할 데이터를 고릅니다.
     - 위치(°/rad), 속도(rpm/rad/s), 상전류, 추정 토크, 위치/속도 오차(목표−측정), 모터/MOS 온도
     - 그래프 수는 1~4개. 고른 종류와 개수는 다음 실행 때도 유지됩니다.
     - 그래프 위에서 **마우스 휠 = 시간축 확대/축소**, **끌기 = 시간축 이동**. 세로축은 보이는 구간의 데이터에 자동으로 맞춰집니다.
       - 축소하면 과거 데이터(200 Hz 기준 약 10분 보관)까지 보이면서 계속 실시간으로 따라갑니다.
       - 확대하거나 왼쪽(과거)으로 옮기면 그 구간에 멈춰 자세히 볼 수 있습니다. **[▶ 실시간]** 으로 돌아옵니다.
     - 오른쪽 위 **[● CSV 기록]** 버튼으로 데이터 기록 탭의 설정 그대로 기록을 시작/정지합니다.
   - **데이터 기록**: CSV 로 저장할 데이터, 열 순서, 샘플링 주파수, 저장 폴더를 고르고 기록합니다 (아래 참고).
   - **조회 / 설정**
     - 전체 파라미터 조회, ID 변경/리셋, 영점 설정 (정지 상태에서만)
     - 고급 설정 (체크해서 잠금 해제): 가속도, CAN 타임아웃, PVT 범위, PID
   - **통신 진단**: 통계, 루프 설정, raw CAN 로그
6. **화면 언어 / Language**: 오른쪽 탭 줄(실시간 그래프 | 데이터 기록 | …)의 오른쪽 끝 🌐 에서 **한국어 / English** 를 고릅니다 (기본 한국어, 고른 언어는 다음 실행 때도 유지).
   - 바꾸면 모터 연결을 유지한 채 창이 바로 그 언어로 바뀝니다 (창 크기, 입력값, 그래프 설정, 기록 중인 CSV 유지).
   - 모터를 제어하는 중(비상정지 HOLD 포함)에는 언어 선택 칸이 비활성화됩니다. [■ 정지] 후 바꾸세요.
   - 이미 이벤트 로그에 찍힌 줄은 그때 언어로 남습니다. CLI 출력과 CSV 머리글은 언어와 관계없이 같습니다.
   - 시작할 때 지정: `ENCoSMotor.exe --lang en` (또는 `run_gui.bat --lang en`)

프로그램 로그는 `logs/` 폴더에 저장됩니다 (`encos_gui.log`, `raw_*.log`).

### CSV 데이터 기록 (데이터 기록 탭)
1. **저장할 데이터와 순서**: 저장할 항목을 체크합니다. 체크한 항목이 위에서부터 번호 순서대로 CSV 의 열이 됩니다.
   - 순서는 항목을 끌어서 놓거나 **▲ 위로 / ▼ 아래로** 로 바꿉니다.
   - 체크하면 체크된 묶음의 맨 끝(마지막 열)으로 갑니다.
2. **샘플링 주파수** (1~1000 Hz): 이 주기마다 그 순간의 최신값을 한 행으로 저장합니다.
3. **저장 폴더**: 기본은 실행 폴더 안의 `data\` 입니다. [변경…] 으로 바꿀 수 있습니다.
4. **[● 기록 시작]** → **[■ 기록 정지]**. 그래프 탭의 버튼으로도 같은 설정으로 시작/정지할 수 있습니다.

파일명은 `YYMMDD_HHMM_<샘플링주파수>Hz_<이름1>+<이름2>+....csv` 입니다.
- 예: `261217_1530_100Hz_t+pos_deg+spd_rpm+cur_A.csv`
- 시각은 기록을 시작한 때입니다. 같은 이름의 파일이 있으면 덮어쓰지 않고 `_2`, `_3` 을 붙입니다.
- 첫 줄은 머리글(아래 이름), 값이 없으면 빈 칸입니다 (예: 서보 속도 모드에서 목표 위치).

| 이름 | 내용 | 단위 |
|---|---|---|
| `t` | 시간 (기록 시작 = 0, 실제 샘플링 시각) | s |
| `pos_deg` / `pos_rad` | 위치 | ° / rad |
| `spd_rpm` / `spd_rads` | 속도 | rpm / rad/s |
| `cur_A` | 상전류 | A |
| `tq_Nm` | 추정 토크 (전류 × Kt) | Nm |
| `pos_ref_deg`, `spd_ref_rpm`, `cur_ref_A`, `tq_ref_Nm` | 목표(ref) 위치/속도/전류/토크 (해당 모드일 때만. 단, 전류·토크 모드에서는 `cur_ref_A`와 `tq_ref_Nm`를 Kt 로 환산해 둘 다 채움) | °, rpm, A, Nm |
| `temp_motor_C`, `temp_mos_C` | 모터 / MOS 온도 | °C |
| `mode` | 제어 모드 번호: 0 비활성, 1 힘-위치, 2 서보 위치, 3 서보 속도, 4 전류, 5 토크, 6 정지 유지(HOLD) | |
| `err` | 모터 오류 코드 (0 정상) | |
| `fb_age_ms` | 그 행의 값이 몇 ms 전에 받은 피드백인지 | ms |

샘플링 주파수를 고를 때 참고할 피드백 갱신 속도 (제어 주기 200 Hz 기준):
- 힘-위치 모드: 위치/속도/전류 모두 약 200 Hz
- 서보 위치/서보 속도/전류/토크 모드: 위치, 속도 각각 약 80 Hz (응답 종류를 번갈아 받기 때문)
- 비활성(정지): 약 10 Hz

샘플링 주파수가 이보다 높으면 같은 값이 반복해서 저장됩니다.
PC 가 잠깐 멈춰 한 주기 이상 늦어지면 밀린 샘플은 몰아서 쓰지 않고 건너뜁니다 (`t` 열에 간격으로 보이고, 이벤트 로그에 개수가 남음).

### 처음 하드웨어 연결 시 점검 순서
0. 모터 전원(20~57 V, 정격 48 V)을 켜고 **5초 이상** 기다린 뒤 연결합니다 (매뉴얼 3.5: 드라이버 기동 시간).
1. 연결 → 정상 통신 확인 → 조회/설정 탭 **[전체 파라미터 조회]**. PVT 범위가 아래 값과 같은지 확인합니다.
   - KP 0~500, KD 0~50, 위치 ±12.5 rad, 속도 ±18 rad/s, 토크 ±320, 전류 ±220, Kt 2.5 (매뉴얼 Table 9-1, EC-A13715-P1-12.67)
   - **SW/HW 버전**: 제조사 MotorTool 에 보이는 버전과 순서가 같은지 확인합니다 (매뉴얼 표기가 애매함).
2. 전류 1 A → 서보 속도 10 rpm → 서보 위치 ±30° → 힘-위치(KP 15, KD 0.5) 순서로 조금씩 시험합니다.
3. 동작 중에 창 크기 조절, 이동, 최소화를 해보고, 진단 탭의 **최대 명령 간격** 이 작게 유지되는지 확인합니다.
4. 고급 설정에서 **가속도** 를 현재 값 그대로 한 번 써 봅니다. "설정 0x01 성공" 이 나오면 정상입니다.
   - 매뉴얼 9.2.1 은 필드 표(C1, 응답 있음)와 예제(C0)가 달라, 프로그램이 C1 → C0 순서로 시도하고 응답한 형식을 씁니다.
5. 30분 연속 운전 후 응답률(≥ 99.9%)과 LOST 횟수(0)를 확인합니다.

---

## 4. 끊김(LOST)이 생기면 — 원인 구분

진단 탭 수치로 원인을 구분합니다:

- **최대 명령 간격이 작고, 송신 주기도 정상인데 LOST 발생**
  - PC는 계속 보내고 있다는 뜻입니다. **모듈↔모터 CAN 구간** 문제입니다.
  - **120 Ω 종단저항**: 전원 OFF 상태에서 CANH–CANL 사이 약 60 Ω 이어야 합니다.
  - 배선과 커넥터 접촉
  - 모듈 CAN/CANFD 스위치
- **LOST 후 복구됐는데 위치나 회전수가 초기화됨**: 모터가 재부팅된 것입니다. 전원을 점검하세요.
  - 전압 강하, 회생 에너지 (실험용 전원이면 대용량 커패시터 권장, 매뉴얼 3.4)
- **오류 코드 3/4 (전압 과다/부족)**: 전원 문제입니다.
- **체크섬 오류 / 재동기화 바이트 증가**: PC↔모듈 USB 품질 문제입니다 (케이블, 허브).
- **포트 오류 / 재연결 증가**: USB 연결 자체가 끊기는 것입니다. Windows USB 절전 설정과 케이블을 확인하세요.

문제가 재현될 때 **raw CAN 로그** 를 켜 두면 모든 송수신 프레임이 시간과 함께 기록됩니다.

---

## 5. CLI

```
run_cli.bat ports                                       포트 목록
run_cli.bat --port COM5 id                              모터 ID 조회
run_cli.bat --port COM5 --id 1 ping --count 500         응답률/RTT 측정
run_cli.bat --port COM5 --id 1 query                    PVT 범위 + 전체 파라미터
run_cli.bat --port COM5 --id 1 monitor                  상태 모니터 (모터 상태 변경 없음)
run_cli.bat --port COM5 --id 1 run --mode speed --value 10 --current-limit 5 --duration 5
run_cli.bat --port COM5 --id 1 run --mode speed --value 0 --duration 1800 --report 10 --raw-log   (30분 안정성 시험)
run_cli.bat --port COM5 --id 1 run --mode position --value 30 --duration 5 --csv --csv-rate 200 --csv-fields t,pos_deg,pos_ref_deg,cur_A
```
- `--csv`: 데이터 기록 탭과 같은 CSV 기록. `--csv-rate` 샘플링 주파수(기본 100), `--csv-fields` 열과 순서, `--csv-dir` 저장 폴더(기본 `data`)
- `run` 의 모드: `position`(deg) / `speed`(rpm) / `current`(A) / `torque`(Nm) / `fph`(deg, `--kp --kd --tff`)
- 종료하거나 Ctrl+C 를 누르면 자동으로 해제(0 A)됩니다.
- exe 버전은 `run_cli.bat` 대신 `encos-cli.exe` 를 씁니다.

---

## 6. 라이브러리로 사용 (로봇 코드에서 import)

```python
from encos import Bus, Motor, ServoPosition, ServoSpeed, ForcePosition, SafetyLimits
import math, time

with Bus("COM5") as bus:
    m = Motor(bus, motor_id=1, rate_hz=200,
              safety=SafetyLimits(max_current_a=20, max_torque_nm=50, max_speed_rpm=60))
    m.start()                       # 백그라운드 제어 루프 (keepalive)
    while m.link.value != "online":
        time.sleep(0.05)
    m.sync_limits()                 # 모터에 설정된 PVT 범위/Kt 반영

    m.enable(ServoPosition(pos_deg=90, speed_rpm=20, current_limit_a=10))
    time.sleep(3)
    s = m.snapshot()
    print(s.position_deg, s.speed_rpm, s.current_a, s.error_text, s.comm.response_rate_recent)

    m.update(ServoPosition(pos_deg=0, speed_rpm=20, current_limit_a=10))   # 목표 변경
    m.enable(ForcePosition(kp=15, kd=0.5, pos_rad=0.0))                     # 모드 전환
    m.disable()                     # 0 A 자유 상태
    m.close()
```

- 단발 명령: `m.query(code)`, `m.query_all()`, `m.set_zero()`, `m.set_id(n)`, `m.set_can_timeout(ms)`, `m.set_acceleration()`, `m.set_speed_pi()` 등
- 저수준: `encos.protocol` (페이로드 인코딩/디코딩, I/O 없음), `bus.request(can_id, data, match, timeout)`
- 하드웨어 없이 개발: `from encos.simulator import SimTransport; Bus(transport=SimTransport())`
- CSV 기록: `rec = CsvRecorder(m, ["t", "pos_deg", "cur_A"], rate_hz=100, folder="data"); rec.start(); ...; rec.stop()` (`from encos.recorder import CsvRecorder`)

---

## 7. 프로토콜 메모 (매뉴얼과 다르거나 주의할 점)

- 시리얼 프레임: `AA | ID_H | ID_L | LEN(=데이터+5) | DATA | SUM&0xFF`, 115200-8N1. CAN 1 Mbps 표준 프레임.
- **매뉴얼 오타**: 위치 범위 설정 예제 `C0 07 FA 1E 04 E2` 의 −12.5 rad(−1250)는 `FB 1E` 가 맞습니다.
- 조회 명령 첫 바이트: 매뉴얼 V1.19 예제는 `0xE1`, 구형 데모는 `0xE0` 입니다. 응답이 없으면 프로그램이 자동으로 바꿔 시도합니다.
- Type1 피드백 위치는 PVT 범위(±12.5 rad ≈ ±716°)로 포화됩니다. 서보 모드에서는 Type2(float, deg)를 씁니다.
- 영점, ID 설정 후 500 ms 대기를 자동으로 적용합니다.
- 제조사 Python 데모의 버그를 수정했습니다:
  - 바이트 마스킹 누락 (서보 위치 명령 예외)
  - 음수 전류 인코딩 오류
  - 피드백 전류를 unsigned 로 해석하던 문제

---

## 8. 구조

```
encos/            Qt 비의존 코어 라이브러리
  models.py       모델별 PVT 범위 (Table 9-1 전 모델)
  protocol.py     CAN 명령/피드백 인코딩·디코딩 (순수 함수)
  framing.py      0xAA 시리얼 프레이밍 + 재동기화 디코더
  transport.py    pyserial 포트
  bus.py          RX 스레드, 요청/응답 매칭, 자동 재연결, 이벤트 로그
  motor.py        제어 루프, 상태 머신, 조회/설정 API
  simulator.py    가상 모듈+모터 (장애 주입 가능)
  recorder.py     CSV 데이터 기록(고정 샘플링 주파수) / raw CAN 로그
  i18n.py         다국어: tr("한국어 원문") → 선택한 언어 (i18n_en.py = 라이브러리 메시지 영어)
encos_gui/        PySide6 + pyqtgraph GUI (i18n_en/ = 화면 영어 번역)
tools/cli.py      명령줄 도구
tools/i18n_check.py   번역 누락 검사
assets/encos.ico  앱 아이콘 (그림: encos_gui/icon.py, 다시 만들기: python -m tools.make_icon)
tools/build_exe.bat, tools/encos.spec   exe 빌드
tests/            pytest (매뉴얼 예제 프레임 검증 + 시뮬레이터 통합 테스트 + 영어 화면 검사)
```

테스트: `.venv\Scripts\python -m pytest`

화면 글을 새로 추가할 때는 `tr("한국어 원문")` 으로 감싸고 영어를 `encos_gui/i18n_en/*.py` (라이브러리 메시지는 `encos/i18n_en.py`) 에 넣습니다.
모듈을 불러올 때 한 번 만들어지는 상수는 `N_("...")` 로 표시하고 화면에 쓰는 곳에서 `tr()` 합니다.
`.venv\Scripts\python -m tools.i18n_check` 가 빠진 번역을 찾아 줍니다.
