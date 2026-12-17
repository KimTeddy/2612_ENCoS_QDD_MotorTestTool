"""번역 누락 검사.

    python -m tools.i18n_check                 # encos/, encos_gui/ 전체
    python -m tools.i18n_check encos/motor.py  # 지정한 파일만

검사 항목
1. tr()/N_() 로 감싸지 않은 한글 문자열 (독스트링, 로그 파일 전용 log.*() 호출, argparse 도움말은 제외)
2. tr("...") / N_("...") 의 첫 인자가 문자열 상수가 아님 (f-string 등 → 번역 사전에서 찾을 수 없음)
3. 영어 사전에 없는 키
4. 원문과 번역문의 자리표시자({name}) 불일치, 번역문에 남은 한글
"""

from __future__ import annotations

import ast
import os
import re
import string
import sys

HANGUL = re.compile(r"[가-힣]")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_FILES = {
    os.path.join("encos", "i18n.py"),
    os.path.join("encos", "i18n_en.py"),
}
SKIP_DIRS = {os.path.join("encos_gui", "i18n_en")}
LOG_OBJECTS = {"log", "logger", "logging", "_log", "LOG"}
LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception", "critical"}
ARGPARSE_CALLS = {"add_argument", "ArgumentParser", "add_parser", "add_subparsers", "add_argument_group"}


def default_files() -> list[str]:
    out = []
    for top in ("encos", "encos_gui"):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, top)):
            rel_dir = os.path.relpath(dirpath, ROOT)
            if any(rel_dir == d or rel_dir.startswith(d + os.sep) for d in SKIP_DIRS) or "__pycache__" in rel_dir:
                continue
            for f in sorted(files):
                if f.endswith(".py"):
                    rel = os.path.join(rel_dir, f)
                    if rel not in SKIP_FILES:
                        out.append(rel)
    return out


def _call_name(call: ast.Call) -> str | None:
    f = call.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return None


def _is_exempt_call(call: ast.Call) -> bool:
    f = call.func
    name = _call_name(call)
    if name in ARGPARSE_CALLS:
        return True
    if isinstance(f, ast.Attribute) and f.attr in LOG_METHODS:
        v = f.value
        if isinstance(v, ast.Name) and v.id in LOG_OBJECTS:
            return True
        if isinstance(v, ast.Call) and _call_name(v) == "getLogger":
            return True
    return False


def scan_file(rel: str) -> tuple[list[str], dict[str, str]]:
    """(문제 목록, {키: 위치})"""
    path = os.path.join(ROOT, rel)
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src, rel)
    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for ch in ast.iter_child_nodes(node):
            parents[id(ch)] = node
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                docstrings.add(id(node.body[0].value))
    problems: list[str] = []
    keys: dict[str, str] = {}
    key_nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _call_name(node) in ("tr", "N_") and isinstance(node.func, ast.Name):
            if not node.args:
                continue
            a0 = node.args[0]
            if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                keys[a0.value] = f"{rel}:{node.lineno}"
                key_nodes.add(id(a0))
            elif isinstance(a0, ast.JoinedStr):
                problems.append(f"{rel}:{node.lineno}: {node.func.id}() 에 f-string 사용 → tr(\"...{{x}}...\", x=값) 형태로")

    def exempt(node) -> bool:
        p = parents.get(id(node))
        while p is not None:
            if isinstance(p, ast.Call) and _is_exempt_call(p):
                return True
            p = parents.get(id(p))
        return False

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and HANGUL.search(node.value):
            if id(node) in docstrings or id(node) in key_nodes:
                continue
            par = parents.get(id(node))
            if isinstance(par, ast.JoinedStr):
                continue  # f-string 은 아래에서 한 번만 보고
            if exempt(node):
                continue
            problems.append(f"{rel}:{node.lineno}: 번역 안 된 문자열 {node.value[:50]!r}")
        elif isinstance(node, ast.JoinedStr):
            if any(isinstance(v, ast.Constant) and HANGUL.search(v.value) for v in node.values):
                if exempt(node):
                    continue
                par = parents.get(id(node))
                if isinstance(par, ast.Call) and _call_name(par) in ("tr", "N_"):
                    continue  # 위에서 보고함
                snippet = ast.get_source_segment(src, node) or ""
                problems.append(f"{rel}:{node.lineno}: 번역 안 된 f-string {snippet[:60]}")
    return problems, keys


def fields(s: str) -> set[str]:
    out = set()
    try:
        for _lit, name, _spec, _conv in string.Formatter().parse(s):
            if name is not None:
                out.add(name)
    except ValueError:
        out.add("<형식 오류>")
    return out


def load_catalog() -> dict[str, str]:
    sys.path.insert(0, ROOT)
    from encos.i18n import catalog

    import encos_gui.i18n_en  # noqa: F401  (GUI 사전 등록)

    return dict(catalog("en"))


def check(files: list[str]) -> list[str]:
    en = load_catalog()
    problems: list[str] = []
    for rel in files:
        p, keys = scan_file(rel)
        problems += p
        for k, where in keys.items():
            if k not in en:
                problems.append(f"{where}: 영어 사전에 없음 {k[:60]!r}")
            else:
                v = en[k]
                if fields(k) != fields(v):
                    problems.append(f"{where}: 자리표시자 불일치 {sorted(fields(k))} vs {sorted(fields(v))} ({k[:40]!r})")
                if HANGUL.search(v):
                    problems.append(f"{where}: 번역문에 한글이 남음 {v[:60]!r}")
    return problems


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    files = [os.path.relpath(os.path.abspath(a), ROOT) for a in args] if args else default_files()
    problems = check(files)
    for p in problems:
        print(p)
    print(f"{len(files)} 파일, 문제 {len(problems)} 건")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
