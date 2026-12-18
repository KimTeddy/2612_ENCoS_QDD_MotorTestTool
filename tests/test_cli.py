"""명령줄 도구(tools.cli) 테스트."""

import io
import sys

from tools import cli


def test_run_with_cp949_redirected_stdout(monkeypatch):
    # 한국어 Windows 에서 출력을 파일·파이프로 돌리면 stdout 이 cp949 (errors=strict) 가 된다.
    # cp949 로 못 쓰는 문자 때문에 run 이 시작 직후 '시작 불가' 로 끝나면 안 된다.
    buf = io.BytesIO()
    out = io.TextIOWrapper(buf, encoding="cp949")
    monkeypatch.setattr(sys, "stdout", out)
    rc = cli.main(["--sim", "run", "--mode", "speed", "--value", "10", "--duration", "0.3", "--yes"])
    out.flush()
    text = buf.getvalue().decode("cp949")
    assert rc == 0, text
    assert "[서보 속도] 시작" in text
    assert "시작 불가" not in text
