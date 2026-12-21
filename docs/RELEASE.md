# GitHub Releases 배포 절차 (다른 PC에서 LLM 세션이 실행)

이 문서는 **다른 Windows PC의 LLM 세션(예: Claude Code)** 이 읽고 순서대로 실행하도록 쓴 절차서입니다. 사람이 그대로 따라 해도 됩니다.

- 작성: 2026-12-18 (개발 PC)
- 대상 버전: **v0.1.0**. 첫 배포이고 실제 모터로 검증하기 전이므로 **사전 배포(pre-release)** 로 올립니다.
- 사용 방법: 다른 PC에서 저장소를 받은 뒤 LLM 에게 "`docs/RELEASE.md` 를 읽고 순서대로 실행해 줘" 라고 지시합니다.
  - 이 문서와 최신 코드는 개발 PC 에서 **`git push` 를 먼저 해야** 다른 PC 에 보입니다 (2.3 참고).

---

## 0. 이 문서를 읽는 LLM 에게

**목표**
저장소 `KimTeddy/2612_ENCoS_QDD_MotorTestTool` 의 `main` 최신 커밋으로 Windows 용 exe 폴더를 빌드합니다.
그것을 zip 하나로 묶어 GitHub Releases 에 `v0.1.0` 사전 배포로 올립니다.

**결과물**
- 태그 `v0.1.0`: annotated 태그, `main` 최신 커밋에 붙임
- 릴리스 `v0.1.0`: pre-release, 첨부 파일은 `ENCoSMotor-v0.1.0-win64.zip` 1개
- 사용자에게 보내는 한국어 결과 보고 (12장)

**작업 규칙**
- 사용자에게는 **한국어로** 보고합니다.
- **셸:** 명령은 Windows PowerShell 5.1 기준입니다. `&&`, `||` 를 쓰지 않습니다.
- **명령 블록:** 각 코드 블록은 한 번에 실행하도록 썼습니다.
  - 셸 도구가 호출 사이에 변수를 유지하지 않을 수 있으므로, 블록끼리 변수를 공유하지 않습니다.
  - 그래서 버전·경로를 값으로 직접 적었습니다.
- **🛑 단계:** 🛑 표시가 있는 곳에서는 반드시 멈추고 사용자 답을 받은 뒤 진행합니다.
- **기대 결과와 다를 때:** 추측으로 우회하지 않습니다. 13장(문제 해결)을 보고, 그래도 안 되면 사용자에게 보고합니다.
- **긴 명령:** 빌드처럼 오래 걸리는 명령은 도구 타임아웃을 10분 정도로 늘립니다.

**하지 말 것**
- **원격 이력 변경:** `git push --force`, rebase/amend/reset 으로 원격 이력을 바꾸지 않습니다.
- **기존 태그·릴리스:** 이미 있는 태그나 릴리스를 사용자 승인 없이 덮어쓰거나 지우지 않습니다.
- **`자료/` 폴더:** 제조사 매뉴얼·MotorTool·데모 코드가 들어 있습니다. 재배포 문제로 저장소에서도 뺀 파일이므로 릴리스나 저장소 어디에도 올리지 않습니다.
- **빌드 산출물 커밋:** `dist/`, `build/`, `.venv/`, `logs/`, `data/` 는 커밋하지 않습니다 (`.gitignore` 대상).
- **코드 수정:** 이 절차를 진행하려고 소스 코드를 고치지 않습니다. 테스트나 빌드가 실패하면 고치지 말고 보고합니다.
- **GitHub 로그인:** 사용자 대신 GitHub 에 로그인하지 않습니다. `gh auth login` 은 사용자가 직접 합니다.

**🛑 멈춤 지점 요약**
1. 프로그램 설치가 필요할 때 (git, uv/Python, gh)
2. GitHub 로그인 (`gh auth login`)
3. 빌드가 지울 폴더에 사용자 파일이 있을 때 (4장)
4. 태그 push 와 릴리스 게시 직전 (8장)
5. 테스트·빌드·업로드 실패나 충돌이 생겼을 때

---

## 1. 배경

| 항목 | 값 |
|---|---|
| 저장소 | https://github.com/KimTeddy/2612_ENCoS_QDD_MotorTestTool (브랜치 `main`) |
| 프로그램 | ENCoS QDD 모터(EC-A13715-P1-12.67) 테스트 툴. PySide6 GUI + CLI. 사용법은 `README.md`, 설계는 `docs/PLAN.md` |
| 버전 표기 | `pyproject.toml` 의 `version = "0.1.0"`, `encos/__init__.py` 의 `__version__ = "0.1.0"` (두 곳이 같아야 함) |
| 빌드 방법 | `tools\build_exe.bat` → `tools\encos.spec` (PyInstaller) → `dist\ENCoSMotor\` |
| 빌드 결과 | `dist\ENCoSMotor\` 안에 `ENCoSMotor.exe` (GUI, 창 모드), `encos-cli.exe` (콘솔), `_internal\` (라이브러리), `LICENSE.txt`, `licenses\` (제3자 라이선스 고지). 약 140 MB |
| 첨부 파일 | `ENCoSMotor-v0.1.0-win64.zip`. zip 안의 최상위 폴더는 `ENCoSMotor\` |
| 개발 PC 빌드 환경 (참고) | Python 3.12.13, PySide6 6.12.1, pyqtgraph 0.14.0, numpy 2.5.5, pyserial 3.5, PyInstaller 6.22.3 (uv 로 설치) |
| 검증 범위 | 시뮬레이터(가상 모터)로만 검증. 실제 모터 확인 전이라 pre-release |

`requirements.txt` 에는 하한만 적혀 있습니다 (`PySide6>=6.5` 등).
그래서 이 PC 에서 설치되는 버전은 위와 다를 수 있습니다. 문제는 아니지만, 다르면 보고(12장)에 적습니다.

---

## 2. 사전 확인

명령은 모두 **저장소 루트**에서 실행합니다 (2.3 의 clone 제외).

### 2.1 도구

```powershell
git --version
where.exe uv
where.exe py
where.exe python
where.exe gh
```

| 도구 | 필요 여부 | 없을 때 |
|---|---|---|
| git | 필수 | 🛑 사용자 승인 후 `winget install --id Git.Git -e` |
| uv 또는 Python 3.10\~3.13 | 둘 중 하나는 필수. uv 권장 (Python 3.12 도 받아 줌) | 🛑 사용자 승인 후 `winget install --id astral-sh.uv -e` (또는 `winget install --id Python.Python.3.12 -e`) |
| gh (GitHub CLI) | 릴리스 게시에 필요 | 🛑 사용자 승인 후 `winget install --id GitHub.cli -e`. 쓸 수 없으면 부록 B (웹 업로드) |

- **설치 직후 PATH:** 설치 직후에는 PATH 가 반영되지 않을 수 있습니다. 그러면 새 터미널(또는 LLM 세션 재시작)이 필요합니다.
- **WindowsApps python:** `where.exe python` 이 `...\WindowsApps\python.exe` 하나만 가리키면 Python 이 설치된 것이 아닙니다. Microsoft Store 바로가기일 뿐입니다.

### 2.2 GitHub 로그인 (🛑 사용자가 직접)

```powershell
gh auth status
```

**통과 조건:** "Logged in to github.com account ..." 가 나오면 통과입니다.

**로그인이 안 되어 있으면:** 브라우저 인증이 필요해 LLM 이 대신할 수 없습니다. 사용자에게 다음을 요청합니다.
1. Claude Code 라면 입력창에 `! gh auth login` 을 입력합니다.
2. GitHub.com → HTTPS → "Login with a web browser" 를 고릅니다.
3. 화면의 코드를 브라우저에 입력합니다.
4. 끝나면 `gh auth status` 로 다시 확인합니다.

**쓰기 권한 확인:** 로그인한 계정이 저장소에 쓰기 권한이 있어야 합니다.
```powershell
gh repo view KimTeddy/2612_ENCoS_QDD_MotorTestTool --json viewerPermission,visibility
```
- `viewerPermission` 이 `ADMIN`, `MAINTAIN`, `WRITE` 중 하나면 통과입니다.
- `visibility` 가 `PUBLIC` 이면 릴리스 파일은 누구나 받을 수 있습니다. 8장 확인 때 사용자에게 알립니다.

**git push 인증:** git push 도 같은 로그인을 쓰게 합니다.
```powershell
gh auth setup-git
```

### 2.3 저장소 받기 / 최신화

저장소가 없으면 받습니다.
```powershell
git clone https://github.com/KimTeddy/2612_ENCoS_QDD_MotorTestTool.git
```
이후 명령은 `2612_ENCoS_QDD_MotorTestTool` 폴더에서 실행합니다.

이미 있으면 최신으로 맞춥니다.
```powershell
git status --short
git switch main
git pull --ff-only
```
- **수정된 파일:** `git status --short` 출력이 비어 있어야 합니다. 수정된 파일이 있으면 🛑 사용자에게 보고합니다. 지우거나 stash 하지 않습니다.
- **pull 실패:** `git pull --ff-only` 가 실패하면 로컬과 원격이 갈라진 것입니다. 🛑 보고합니다.

**기준 커밋 확인:** 매뉴얼 대조 수정 커밋 `0a45535` 와 이 문서가 들어 있어야 합니다.
```powershell
git merge-base --is-ancestor 0a45535 HEAD; "ancestor-exit=$LASTEXITCODE"
git rev-parse HEAD origin/main
git log --oneline -5
```
- **`ancestor-exit`:** `ancestor-exit=0` 이어야 합니다.
  - 1 이 나오거나 "Not a valid commit name" 이면 개발 PC 의 커밋이 아직 push 되지 않은 것입니다.
  - 🛑 사용자에게 "개발 PC 에서 `git push` 가 먼저 필요합니다" 라고 보고하고 멈춥니다.
- **로컬 = 원격:** `git rev-parse` 가 출력한 두 줄이 같아야 합니다 (로컬 main = 원격 main).

### 2.4 버전과 기존 태그·릴리스 확인

```powershell
Select-String -Path pyproject.toml -Pattern '^version'
Select-String -Path encos\__init__.py -Pattern '__version__'
git fetch --tags
git tag -l "v*"
gh release list --repo KimTeddy/2612_ENCoS_QDD_MotorTestTool
```
- **버전:** 두 파일의 버전이 모두 `0.1.0` 이어야 합니다.
- **충돌:** `v0.1.0` 태그나 릴리스가 이미 있으면 🛑 멈추고 사용자에게 물어봅니다. 새 버전으로 올릴지 정해야 합니다 (15장).

---

## 3. 테스트

**① 가상환경 준비**
```powershell
& .\tools\setup_env.bat; "setup-exit=$LASTEXITCODE"
```
- `.venv` 를 만들고 실행용 패키지를 설치합니다. 처음에는 몇 분 걸리고 인터넷이 필요합니다.
- 기대 결과: `setup-exit=0`.

**② pytest 설치**
setup_env 는 실행용 패키지만 설치하므로 pytest 를 따로 설치합니다.
uv 로 만든 `.venv` 에는 pip 가 없어서, uv 가 있으면 uv 로 설치합니다.
```powershell
if (Get-Command uv -ErrorAction SilentlyContinue) { uv pip install --python .venv pytest } else { .venv\Scripts\python.exe -m pip install pytest }
```

**③ 테스트 실행**
GUI 테스트도 화면 없이(offscreen) 돌도록 같은 블록 안에서 환경 변수를 설정합니다.
```powershell
$env:QT_QPA_PLATFORM = "offscreen"; .venv\Scripts\python.exe -m pytest -q; "pytest-exit=$LASTEXITCODE"
.venv\Scripts\python.exe -m tools.i18n_check
```

기대 결과:
- **pytest:** 마지막 줄이 `NN passed` 이고 failed 와 error 가 0 입니다 (2026-12-18 기준 99개, 약 30초). `pytest-exit=0`.
- **i18n_check:** 마지막 줄이 `... 문제 0 건` 입니다.
- **실패하면:** 🛑 실패한 테스트 이름과 메시지를 사용자에게 보고하고 멈춥니다. 코드를 고치지 않습니다.

---

## 4. exe 빌드

**① 사용자 파일 확인 (🛑 필요 시)**
빌드는 `dist\ENCoSMotor` 폴더를 **통째로 지우고 새로 만듭니다** (PyInstaller `--noconfirm`).
이 PC 에서 그 폴더의 exe 를 직접 써 왔다면 사용자 기록이 들어 있을 수 있으니 먼저 확인합니다.
```powershell
foreach ($d in "dist\ENCoSMotor\data", "dist\ENCoSMotor\logs") { if (Test-Path $d) { Get-ChildItem $d -Recurse -File | Select-Object FullName, Length, LastWriteTime } }
```
- 출력이 없으면 다음으로 넘어갑니다.
- 파일이 나오면 🛑 목록을 사용자에게 보여 주고, 백업할지(어디로) 물어본 뒤 진행합니다.

**② 빌드**
```powershell
& .\tools\build_exe.bat; "build-exit=$LASTEXITCODE"
```
- 3\~10분 걸릴 수 있습니다. 출력 끝에 `[build] Done: dist\ENCoSMotor\ENCoSMotor.exe` 와 `build-exit=0` 이 나와야 합니다.
- 이 스크립트는 `.venv` 에 PyInstaller 를 설치한 뒤 빌드합니다.

**③ 결과 확인**
```powershell
Get-ChildItem dist\ENCoSMotor | Select-Object Name
"{0:N0} MB" -f ((Get-ChildItem dist\ENCoSMotor -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
```
- `_internal`, `encos-cli.exe`, `ENCoSMotor.exe`, `LICENSE.txt`, `licenses` 다섯 개가 있어야 합니다.
  - `LICENSE.txt` 와 `licenses\` (제3자 라이선스 고지)는 `tools\encos.spec` 이 빌드 끝에 복사합니다. 없으면 배포하면 안 됩니다.
- 크기는 약 130\~160 MB 입니다 (v0.1.1 참고치: 142 MB).

---

## 5. exe 동작 확인 (가상 모터)

**GUI**
창 모드 exe 이므로 `Start-Process` 로 종료 코드를 받습니다.
```powershell
$p = Start-Process -FilePath dist\ENCoSMotor\ENCoSMotor.exe -ArgumentList "--sim","--quit-after","5" -PassThru -Wait; "gui-exit=$($p.ExitCode)"
```
- 창이 5초 떴다가 닫히고 `gui-exit=0` 이 나와야 합니다.

**CLI**
```powershell
cmd /c "dist\ENCoSMotor\encos-cli.exe --sim query 2>&1"; "cli-exit=$LASTEXITCODE"
cmd /c "dist\ENCoSMotor\encos-cli.exe --sim run --mode speed --value 10 --duration 2 --yes 2>&1"; "cli-exit=$LASTEXITCODE"
```
기대 결과:
- **query:** `[ 1] 현재 위치 (deg)` 부터 `[39] 엔코더 각도` 까지 21줄이 나옵니다.
  - 그중 `[30] SW/HW 버전 : {'sw': (2, 5, 1), 'hw': (1, 2, 0)}` 가 있어야 합니다.
  - `cli-exit=0`.
- **run:** `[정상 통신|서보 속도] ... spd=  10.00rpm` 같은 줄이 나오고 `cli-exit=0` 입니다.
- **cmd 로 감싼 이유:** CLI 는 로그를 stderr 로 씁니다. PowerShell 5.1 은 이것을 빨간 NativeCommandError 로 표시해 실패처럼 보이게 하므로 `cmd /c ... 2>&1` 로 감쌌습니다.
- **한글 깨짐:** 콘솔 인코딩에 따라 한글이 깨져 보일 수 있습니다. 종료 코드가 0 이면 정상입니다.

GUI 를 실행하면 `dist\ENCoSMotor\logs\` 가 생깁니다. 이 폴더는 다음 단계에서 zip 에서 뺍니다.

---

## 6. 배포 zip 만들기

**① 임시 폴더에 복사하고 zip 만들기**
임시 폴더에 복사한 뒤 `logs`, `data` 를 빼고 압축합니다.
```powershell
$stage = Join-Path $env:TEMP "encos_release_v0.1.0"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage -Confirm:$false }
New-Item -ItemType Directory -Path $stage | Out-Null
Copy-Item -Recurse dist\ENCoSMotor "$stage\ENCoSMotor"
foreach ($d in "logs", "data") { if (Test-Path "$stage\ENCoSMotor\$d") { Remove-Item -Recurse -Force "$stage\ENCoSMotor\$d" -Confirm:$false } }
if (Test-Path dist\ENCoSMotor-v0.1.0-win64.zip) { Remove-Item dist\ENCoSMotor-v0.1.0-win64.zip -Confirm:$false }
tar.exe -a -c -f dist\ENCoSMotor-v0.1.0-win64.zip -C $stage ENCoSMotor; "tar-exit=$LASTEXITCODE"
```
- **tar.exe:** `tar.exe` 는 Windows 10/11 에 기본으로 들어 있습니다 (bsdtar). `-a` 는 확장자 `.zip` 을 보고 zip 형식으로 만듭니다.
- **Compress-Archive:** 쓰지 않습니다. PowerShell 5.1 판은 zip 안 경로를 `\` 로 저장해 다른 도구에서 문제가 생길 수 있습니다.
- **zip 위치:** `dist\` 안에 만들므로 git 에는 잡히지 않습니다 (`.gitignore`).

**② zip 내용 검증**
```powershell
$list = tar.exe -t -f dist\ENCoSMotor-v0.1.0-win64.zip
"entries=$($list.Count)"
$list | Select-String -Pattern '^ENCoSMotor/(ENCoSMotor|encos-cli)\.exe$'
"logs/data entries: $(@($list | Select-String -Pattern '^ENCoSMotor/(logs|data)/').Count)"
"license files: $(@($list | Select-String -Pattern '^ENCoSMotor/(LICENSE\.txt|licenses/THIRD_PARTY_NOTICES\.md|licenses/LGPL-3\.0\.txt)$').Count)"
"virtual keyboard entries: $(@($list | Select-String -Pattern 'VirtualKeyboard' -SimpleMatch).Count)"
```
- `ENCoSMotor/ENCoSMotor.exe`, `ENCoSMotor/encos-cli.exe` 두 줄이 나와야 합니다.
- `logs/data entries: 0`, `license files: 3`, `virtual keyboard entries: 0` 이어야 합니다.
  - Qt Virtual Keyboard 는 GPL 전용이라 배포에 넣지 않습니다 (`tools\encos.spec` 의 `DROP_BINARIES`). 0 이 아니면 🛑 보고합니다.

**③ 압축을 풀어 실행 확인**
zip 이 온전한지 풀어서 한 번 실행해 봅니다.
```powershell
$chk = Join-Path $env:TEMP "encos_release_check"
if (Test-Path $chk) { Remove-Item -Recurse -Force $chk -Confirm:$false }
New-Item -ItemType Directory -Path $chk | Out-Null
tar.exe -x -f dist\ENCoSMotor-v0.1.0-win64.zip -C $chk
$p = Start-Process -FilePath "$chk\ENCoSMotor\ENCoSMotor.exe" -ArgumentList "--sim","--quit-after","3" -PassThru -Wait; "unzipped-gui-exit=$($p.ExitCode)"
```
- `unzipped-gui-exit=0` 이 나와야 합니다.

**④ 크기와 SHA256**
```powershell
"{0:N1} MB" -f ((Get-Item dist\ENCoSMotor-v0.1.0-win64.zip).Length / 1MB)
(Get-FileHash dist\ENCoSMotor-v0.1.0-win64.zip -Algorithm SHA256).Hash
```
- 크기는 약 50\~65 MB 입니다 (v0.1.1 참고치: 57.2 MB, zip 안 항목 405개). GitHub 첨부 한도가 2 GB 라 문제 없습니다.
- 크기와 해시는 7장과 12장에 씁니다.

---

## 7. 릴리스 노트 작성

부록 A 의 내용을 `%TEMP%\encos_release_notes_v0.1.0.md` 에 저장합니다 (PowerShell 에서는 `$env:TEMP\encos_release_notes_v0.1.0.md`).
저장하기 전에 다음 자리표시자를 채웁니다.

| 자리표시자 | 넣을 값 |
|---|---|
| `{SIZE}` | 6장 ④의 zip 크기 (예: `65.3 MB`) |
| `{SHA256}` | 6장 ④의 해시 |
| `{TESTS}` | 3장 pytest 결과 (예: `99 passed`) |
| `{COMMIT}` | `git rev-parse --short HEAD` 의 출력 |
| `{BUILD_ENV}` | 아래 명령의 출력 |

`{BUILD_ENV}` 는 다음 명령으로 얻습니다.
```powershell
.venv\Scripts\python.exe -c "import sys, PySide6, PyInstaller; print('Python', sys.version.split()[0], '/ PySide6', PySide6.__version__, '/ PyInstaller', PyInstaller.__version__)"
```

파일은 **UTF-8 (BOM 없음)** 으로 저장합니다.
- LLM 의 파일 쓰기 도구(Write)를 쓰면 됩니다.
- PowerShell 5.1 의 `Set-Content -Encoding utf8` / `Out-File` 은 BOM 을 붙이므로 쓰지 않습니다.

---

## 8. 🛑 게시 전 사용자 확인

아래 내용을 사용자에게 보여 주고 **"이대로 올려도 될까요?"** 라고 묻습니다. 답이 "예" 일 때만 9장으로 갑니다.
- **태그 / 제목:** `v0.1.0` / `ENCoS QDD Motor Test Tool v0.1.0 (사전 배포)`
- **대상 커밋:** `git log --oneline -1` 의 출력
- **첨부 파일:** `ENCoSMotor-v0.1.0-win64.zip` (크기, SHA256)
- **확인 결과:** 3, 5, 6장 테스트·동작 확인 결과
- **공개 범위:** 사전 배포(pre-release)로 올립니다. 저장소가 공개(PUBLIC)이면 누구나 받을 수 있다는 점도 알립니다.
- **릴리스 노트:** 7장에서 만든 파일 전문

사용자가 "정식 배포로" 라고 하면 10장 명령에서 `--prerelease` 를 뺍니다.
다만 README 「처음 하드웨어 연결 시 점검 순서」를 실제 모터로 마친 경우에만 정식 배포를 권합니다.

---

## 9. 태그 만들고 push

```powershell
git tag -a v0.1.0 -m "v0.1.0 — 첫 사전 배포 (하드웨어 검증 전)"
git push origin v0.1.0
git ls-remote --tags origin v0.1.0
```
- 마지막 명령에 `refs/tags/v0.1.0` 줄이 나와야 합니다.
- push 가 인증 오류로 실패하면 2.2 의 `gh auth setup-git` 을 했는지 확인합니다.

---

## 10. 릴리스 게시

```powershell
gh release create v0.1.0 dist\ENCoSMotor-v0.1.0-win64.zip --repo KimTeddy/2612_ENCoS_QDD_MotorTestTool --verify-tag --prerelease --title "ENCoS QDD Motor Test Tool v0.1.0 (사전 배포)" --notes-file "$env:TEMP\encos_release_notes_v0.1.0.md"
```
- 성공하면 릴리스 URL 을 출력합니다: `https://github.com/KimTeddy/2612_ENCoS_QDD_MotorTestTool/releases/tag/v0.1.0`
- 업로드에 몇 분 걸릴 수 있습니다.
- `--verify-tag`: 9장에서 push 한 태그가 원격에 없으면 새 태그를 만들지 않고 실패합니다. 엉뚱한 커밋에 태그가 생기는 것을 막습니다.

---

## 11. 게시 결과 확인

```powershell
gh release view v0.1.0 --repo KimTeddy/2612_ENCoS_QDD_MotorTestTool --json tagName,name,isPrerelease,isDraft,url,assets
$dl = Join-Path $env:TEMP "encos_release_download"
if (Test-Path $dl) { Remove-Item -Recurse -Force $dl -Confirm:$false }
gh release download v0.1.0 --repo KimTeddy/2612_ENCoS_QDD_MotorTestTool --pattern "*.zip" --dir $dl
(Get-FileHash "$dl\ENCoSMotor-v0.1.0-win64.zip" -Algorithm SHA256).Hash
```
- **릴리스 상태:** `isPrerelease: true`, `isDraft: false` 이고 assets 에 zip 이 1개 있어야 합니다.
- **해시:** 내려받은 파일의 SHA256 이 6장 ④의 값과 같아야 합니다.

---

## 12. 사용자에게 보고 (한국어)

다음을 담아 보고합니다.
- 릴리스 URL
- 태그와 대상 커밋
- 첨부 파일 이름, 크기, SHA256, 내려받아 해시가 일치했는지
- 테스트 결과(3장)와 exe 동작 확인 결과(5, 6장)
- 빌드 환경 버전. 1장의 개발 PC 환경과 다르면 그 차이
- 남은 일: 실제 모터 점검 후 정식 배포로 바꿀지 결정
  - 바꿀 때는 `gh release edit v0.1.0 --repo KimTeddy/2612_ENCoS_QDD_MotorTestTool --prerelease=false`

끝나면 이 절차가 만든 임시 폴더를 지웁니다: `$env:TEMP\encos_release_v0.1.0`, `encos_release_check`, `encos_release_download`, 릴리스 노트 파일.

---

## 13. 문제 해결

| 증상 | 원인과 조치 |
|---|---|
| `setup_env.bat` 이 "Python 3.10+ not found" | 2.1 의 uv 또는 Python 설치 (🛑 승인 후) |
| `uv venv --python 3.12` 실패 | 네트워크/프록시 문제일 수 있음. 🛑 보고 |
| `No module named pip` | uv 로 만든 `.venv` 임. `uv pip install --python .venv <패키지>` 사용 |
| pytest 의 `test_gui_safety` 가 멈추거나 디스플레이 오류 | `$env:QT_QPA_PLATFORM = "offscreen"` 을 **같은 명령 줄**에서 설정했는지 확인 |
| PyInstaller 가 `PermissionError` / 파일 사용 중 | `dist\ENCoSMotor\ENCoSMotor.exe` 가 실행 중이거나 탐색기·백신이 잡고 있음. 실행 중인 ENCoSMotor 를 끄고 다시 빌드 |
| Defender 가 exe 를 격리·삭제 | PyInstaller exe 에서 흔한 오탐. 🛑 보고 (예외 등록은 사용자 판단) |
| GUI exe 종료 코드가 0 이 아님 | `dist\ENCoSMotor\logs\encos_gui.log` 끝부분을 읽어 보고 |
| 설치 직후 `gh` 를 찾을 수 없음 | PATH 미반영. 새 터미널/세션에서 다시 하거나 `& "C:\Program Files\GitHub CLI\gh.exe"` 로 직접 실행 |
| `gh release create` 가 `HTTP 403` / `Resource not accessible` | 계정 권한이나 토큰 범위 부족. `gh auth status` 확인 후 🛑 보고 |
| `--verify-tag` 때문에 실패 | 9장 태그 push 확인 (`git ls-remote --tags origin v0.1.0`) |
| 업로드 도중 끊김 | `gh release view v0.1.0 --repo ...` 로 상태 확인. 릴리스는 있고 첨부만 없으면 `gh release upload v0.1.0 dist\ENCoSMotor-v0.1.0-win64.zip --repo KimTeddy/2612_ENCoS_QDD_MotorTestTool --clobber` |

---

## 14. 되돌리기 (🛑 사용자 승인이 있을 때만)

잘못 올렸을 때 릴리스와 태그를 지웁니다.
```powershell
gh release delete v0.1.0 --repo KimTeddy/2612_ENCoS_QDD_MotorTestTool --yes --cleanup-tag
git tag -d v0.1.0
```
- `--cleanup-tag` 는 원격 태그도 지웁니다.
- 이미 누군가 받았을 수 있으므로, 지우기보다 노트만 고치는(`gh release edit`) 편이 나은 경우가 많습니다.

---

## 15. 다음 버전 릴리스 (참고)

1. **버전 결정:** 버그 수정이면 `0.1.1`, 기능 추가면 `0.2.0` 처럼 정합니다.
2. **버전 올리기 (🛑 사용자 승인):** `pyproject.toml` 의 `version` 과 `encos/__init__.py` 의 `__version__` 을 같은 값으로 바꿉니다.
   - 커밋 메시지는 한국어로 씁니다 (예: `버전 0.1.1`).
   - 그다음 push 합니다.
3. **반복:** 이 문서의 `v0.1.0` 을 새 버전으로 바꿔 2.4 장부터 반복합니다.
   - 릴리스 노트에는 이전 태그 이후 변경점을 요약합니다 (`git log --oneline v0.1.0..HEAD`).

---

## 부록 A. v0.1.0 릴리스 노트 (템플릿)

````markdown
ENCoS QDD 모터 **EC-A13715-P1-12.67** 을 ENCoS USB-CAN 모듈로 구동·시험하는 Windows 프로그램의 첫 배포입니다.
제조사 툴(MotorTool V1.25)에서 생기던 통신 끊김(창 크기 조절·이동 중 모터 정지 등)을 피하도록, 통신과 제어를 화면과 분리해 만들었습니다.

> ⚠️ **사전 배포**: 가상 모터(시뮬레이터)로만 검증했습니다. 실제 모터에서는 아래 「처음 연결 시 점검 순서」대로 작은 값부터 시험하세요.

## 받기 / 실행
1. 아래 `ENCoSMotor-v0.1.0-win64.zip` 을 받아 압축을 풉니다. Windows 10/11 64비트에서 실행되며 Python 은 필요 없습니다.
2. `ENCoSMotor\ENCoSMotor.exe` 를 실행합니다 (GUI). 명령줄 도구는 `encos-cli.exe` 입니다.
3. "Windows의 PC 보호" 창이 뜨면 **추가 정보 → 실행** 을 누릅니다. 코드 서명이 없는 exe 라서 나오는 경고입니다.
4. USB-CAN 모듈 스위치는 **CAN** 에 둡니다 (CAN FD 아님). 포트가 안 보이면 모듈에 동봉된 시리얼 드라이버를 설치합니다.
5. 하드웨어 없이 연습하려면 `ENCoSMotor.exe --sim` 으로 실행합니다.

## 주요 기능
- **제어:** 서보 위치 / 서보 속도 / 전류 / 토크 / 힘-위치 모드, 파형 발생기(사인·사각·삼각)
- **정지와 안전:** 비상정지(Esc / Space, 속도 0 유지), 정지(0 A), 소프트 안전 제한(전류·토크·속도·위치)
- **연결 감시:** 통신 끊김 감지와 자동 복구(모션은 자동 재개하지 않음), USB 포트 오류 시 자동 재연결
- **기록:** 실시간 그래프(1\~4개), CSV 데이터 기록(1\~1000 Hz, 항목·순서 선택), raw CAN 로그
- **조회/설정:** 파라미터 조회와 설정(PVT 범위, CAN 타임아웃, PID, 영점, ID)
- **진단:** 응답률, RTT, 최대 명령 간격, LOST 횟수
- **기타:** 한국어 / English 화면, 명령줄 도구(`encos-cli.exe`)

## 처음 연결 시 점검 순서
1. 모터 전원(20\~57 V, 정격 48 V)을 켜고 5초 이상 기다린 뒤 연결합니다.
2. 조회/설정 탭에서 [전체 파라미터 조회] 를 누르고 PVT 범위를 확인합니다.
   - 기대값: KP 0\~500, KD 0\~50, 토크 ±320 Nm, 전류 ±220 A, Kt 2.5
3. 전류 1 A → 서보 속도 10 rpm → 서보 위치 ±30° → 힘-위치(KP 15, KD 0.5) 순서로 조금씩 시험합니다.
4. 동작 중에 창 크기 조절·이동·최소화를 해 보고, 진단 탭의 최대 명령 간격이 작게 유지되는지 확인합니다.
5. 30분 연속 운전 후 응답률이 99.9% 이상이고 LOST 가 0회인지 확인합니다.

자세한 내용은 저장소 README 의 「처음 하드웨어 연결 시 점검 순서」를 보세요.

## 알아 둘 점
- **힘-위치 모드의 전류:** 모터가 `전류 = KP·Δ위치 + KD·Δ속도 + 토크/Kt` 를 직접 계산합니다.
  - 안전 제한의 최대 전류는 KP·KD 항에 걸리지 않습니다 (최대 ±220 A).
  - 목표 위치를 현재 위치 가까이 두고 KP 를 작게 시작하세요.
- **실물 확인이 필요한 항목:** 매뉴얼(V1.19)이 애매해 실제 모터로 확인해야 합니다.
  - 가속도 설정의 응답 형식(C1/C0): 프로그램이 둘 다 시도합니다.
  - 버전 조회의 SW/HW 순서: 제조사 MotorTool 에 보이는 버전과 비교해 주세요.
- **모터 오류:** 모터 오류(과열 등)가 남아 있으면 제어 시작이 거부됩니다.
- **저장 위치:** 설정은 Windows 사용자 레지스트리에, 로그는 exe 폴더의 `logs\` 에, CSV 는 기본으로 exe 폴더의 `data\` 에 저장됩니다.

## 라이선스
- 이 프로그램: MIT (zip 안 `LICENSE.txt`)
- 함께 들어 있는 Qt / Qt for Python(PySide6, LGPL-3.0), Python, NumPy, pyqtgraph, pySerial, colorama 의 라이선스와 소스 위치는 zip 안 `licenses\THIRD_PARTY_NOTICES.md` 에 있습니다.

## 파일
| 파일 | 크기 | SHA256 |
|---|---|---|
| `ENCoSMotor-v0.1.0-win64.zip` | {SIZE} | `{SHA256}` |

빌드: 커밋 `{COMMIT}`, {BUILD_ENV}. 테스트: {TESTS} (가상 모터 통합 테스트 포함).
````

---

## 부록 B. gh 없이 웹에서 올리기

gh 를 설치할 수 없거나 쓸 수 없을 때의 방법입니다.

1. **준비:** 3\~7장은 그대로 진행합니다. 9장의 태그 push 는 git 만으로 됩니다.
   - git push 인증은 Git for Windows 의 Credential Manager 가 브라우저 로그인 창을 띄웁니다. 로그인은 사용자가 직접 합니다.
2. **웹 업로드 안내:** 사용자에게 아래 순서를 안내합니다. LLM 은 웹 화면을 조작하지 않습니다.
   1. https://github.com/KimTeddy/2612_ENCoS_QDD_MotorTestTool/releases/new 를 엽니다.
   2. **Choose a tag** 에서 `v0.1.0` 을 고릅니다.
   3. **Release title** 에 `ENCoS QDD Motor Test Tool v0.1.0 (사전 배포)` 를 넣습니다.
   4. 설명 칸에 7장 릴리스 노트 파일 내용을 붙여 넣습니다.
   5. 첨부 칸에 `dist\ENCoSMotor-v0.1.0-win64.zip` 을 끌어다 놓습니다.
   6. **Set as a pre-release** 를 체크하고 **Publish release** 를 누릅니다.
3. **확인:** 사용자에게 릴리스 URL 을 받습니다.
   - 브라우저로 zip 을 내려받아 `Get-FileHash` 로 6장 ④의 해시와 같은지 확인합니다.
