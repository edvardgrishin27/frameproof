"""Язык вывода программы: русский или английский.

Порядок выбора:
  1. флаг `--ui-lang ru|en` (ставится через `set_lang` до разбора остальных аргументов);
  2. переменная окружения `FRAMEPROOF_LANG`;
  3. локаль системы: `LC_ALL`, `LC_MESSAGES`, `LANG`. Русская локаль дает русский,
     любая другая дает английский.

`--lang` у команды `index` занят: это язык расшифровки речи, а не интерфейса.

Строки пишутся парой прямо на месте, `L("ru", "en")`: так перевод не отрывается
от кода и f-строки сохраняют свои переменные.
"""

from __future__ import annotations

import os

SUPPORTED = ("ru", "en")
_forced: str | None = None


def _normalize(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().lower().replace("-", "_")
    if v.startswith("ru"):
        return "ru"
    if v.startswith("en"):
        return "en"
    return None


def lang() -> str:
    """Текущий язык вывода: 'ru' или 'en'."""
    if _forced:
        return _forced
    env = _normalize(os.environ.get("FRAMEPROOF_LANG"))
    if env:
        return env
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var)
        if value and value not in ("C", "POSIX") and not value.startswith("C."):
            return "ru" if value.lower().startswith("ru") else "en"
    # Приложения macOS, запущенные из Dock (Codex, Antigravity, DeepSeek Harness),
    # не получают LANG от терминала. Тогда язык берется из настроек системы.
    mac = _mac_locale()
    if mac:
        return "ru" if mac.lower().startswith("ru") else "en"
    if _windows_ui_is_russian():
        return "ru"
    return "en"


def _windows_ui_is_russian() -> bool:
    """Язык интерфейса Windows: в консоли Windows переменной LANG обычно нет."""
    import sys

    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes

        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return False
    return (int(langid) & 0x3FF) == 0x19  # LANG_RUSSIAN


_mac_cache: list[str | None] = []


def _mac_locale() -> str | None:
    import sys

    if sys.platform != "darwin":
        return None
    if not _mac_cache:
        import subprocess

        try:
            got = subprocess.run(["defaults", "read", "-g", "AppleLocale"],
                                 capture_output=True, text=True, timeout=2,
                                 stdin=subprocess.DEVNULL)
            _mac_cache.append(got.stdout.strip() or None)
        except (OSError, subprocess.SubprocessError):
            _mac_cache.append(None)
    return _mac_cache[0]


def set_lang(value: str | None) -> None:
    """Зафиксировать язык на весь процесс. None снимает фиксацию."""
    global _forced
    if value is None:
        _forced = None
        return
    norm = _normalize(value)
    if norm is None:
        raise ValueError(f"unknown UI language {value!r}: use ru or en")
    _forced = norm


def L(ru: str, en: str) -> str:
    """Строка на текущем языке."""
    return ru if lang() == "ru" else en


def is_ru() -> bool:
    return lang() == "ru"


def plural_en(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def count(n: int, ru_forms: tuple[str, str, str], en_forms: tuple[str, str]) -> str:
    """«3 кадра» / «3 frames»: число и слово в нужной форме."""
    if is_ru():
        from .util import plural
        return f"{n} {plural(n, *ru_forms)}"
    return f"{n} {plural_en(n, *en_forms)}"
