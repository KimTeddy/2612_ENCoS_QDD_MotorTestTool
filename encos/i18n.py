"""간단한 다국어 지원 (기본 한국어, 영어 선택 가능).

사용법
- 화면에 보이는 글은 한국어 원문을 그대로 키로 써서 `tr("원문")` 으로 감싼다.
  영어가 선택되어 있으면 등록된 사전에서 찾아 바꾸고, 없으면 원문을 그대로 쓴다.
- 값이 들어가는 문장은 str.format 자리표시자를 쓴다:
      tr("모터 응답 확인 (ID {id})", id=mid)
  원문과 번역문의 자리표시자 이름이 같아야 한다 (tools/i18n_check.py 로 검사).
- 모듈을 불러올 때 한 번만 만들어지는 상수(표의 이름, 도움말 등)는 정의할 때 `N_("원문")` 으로 표시만 해 두고,
  화면에 쓰는 곳에서 `tr(상수)` 로 바꾼다. 언어를 바꾸면 창을 다시 만들기 때문에 쓰는 곳에서 번역해야 한다.
- 사전은 register("en", {...}) 로 등록한다 (라이브러리: encos/i18n_en.py, GUI: encos_gui/i18n_en/).
"""

from __future__ import annotations

LANGUAGES = {"ko": "한국어", "en": "English"}  # 언어 이름은 각 언어로 표시 (번역하지 않음)
DEFAULT_LANGUAGE = "ko"

_lang = DEFAULT_LANGUAGE
_catalogs: dict[str, dict[str, str]] = {}
_core_loaded = False


def register(lang: str, mapping: dict[str, str]) -> None:
    """번역 사전 추가 (같은 키는 나중 것이 우선)."""
    _catalogs.setdefault(lang, {}).update(mapping)


def _ensure_core() -> None:
    global _core_loaded
    if not _core_loaded:
        _core_loaded = True
        from . import i18n_en

        register("en", i18n_en.EN)


def catalog(lang: str) -> dict[str, str]:
    _ensure_core()
    return _catalogs.get(lang, {})


def set_language(lang: str | None) -> str:
    """언어 설정 ('ko' / 'en'). 모르는 값이면 기본(한국어). 설정된 언어를 돌려준다."""
    global _lang
    _lang = lang if lang in LANGUAGES else DEFAULT_LANGUAGE
    return _lang


def get_language() -> str:
    return _lang


def tr(text: str, /, **kw) -> str:
    """현재 언어로 번역. kw 가 있으면 자리표시자를 채운다."""
    if _lang != DEFAULT_LANGUAGE:
        text = catalog(_lang).get(text, text)
    if kw:
        try:
            return text.format(**kw)
        except (KeyError, IndexError, ValueError):
            return text  # 번역문 실수로 화면 갱신이 멈추지 않도록
    return text


def N_(text: str) -> str:
    """번역 대상 표시만 하고 그대로 돌려준다 (모듈 상수용, 쓰는 곳에서 tr() 로 번역)."""
    return text
