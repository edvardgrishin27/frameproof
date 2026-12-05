"""Старые тесты проверяют русский вывод. Язык фиксируется явно, чтобы результат
не зависел от локали машины, на которой идут тесты. Английский вывод
проверяется отдельно, в test_i18n.py."""

import os

import pytest

os.environ["FRAMEPROOF_LANG"] = "ru"


@pytest.fixture(autouse=True)
def _ru_by_default(monkeypatch):
    from frameproof import i18n

    monkeypatch.setenv("FRAMEPROOF_LANG", "ru")
    i18n.set_lang(None)
    yield
    i18n.set_lang(None)
