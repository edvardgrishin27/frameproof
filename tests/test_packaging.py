"""Раздача: копии скилла не должны разъезжаться, манифесты должны быть валидны."""

from __future__ import annotations

import pytest
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_копии_скилла_совпадают():
    """SKILL.md лежит в двух местах: в пакете (для pip) и в skills/ (для npx skills add).

    Разъехавшись, они дадут разное поведение в разных хостах — и никто этого не заметит,
    пока пользователь не пожалуется, что «в Cursor работает иначе».
    """
    # skills/ для npx раздает английский навык; русский лежит в assets/skill
    # (туда смотрят симлинки, поставленные прежними версиями).
    for rel in ("SKILL.md", os.path.join("references", "adversary.md")):
        packaged = os.path.join(ROOT, "frameproof", "assets", "skill-en", rel)
        shipped = os.path.join(ROOT, "skills", "frameproof", rel)
        with open(packaged, encoding="utf-8") as a, open(shipped, encoding="utf-8") as b:
            assert a.read() == b.read(), (
                f"копии {rel} разошлись: обновите skills/frameproof из frameproof/assets/skill-en"
            )


def test_версия_в_манифесте_совпадает_с_пакетом():
    from frameproof import __version__

    with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
        assert json.load(fh)["version"] == __version__


def test_манифесты_валидный_json():
    for name in ("plugin.json", "marketplace.json"):
        with open(os.path.join(ROOT, ".claude-plugin", name), encoding="utf-8") as fh:
            data = json.load(fh)
        assert data.get("name") == "frameproof"


def test_скилл_несёт_обязательный_frontmatter():
    path = os.path.join(ROOT, "frameproof", "assets", "skill", "SKILL.md")
    with open(path, encoding="utf-8") as fh:
        head = fh.read(1200)
    assert head.startswith("---"), "нет frontmatter"
    for field in ("name:", "description:"):
        assert field in head, f"в frontmatter нет {field} — хост не подхватит скилл"


def test_значок_версии_в_readme_совпадает_с_пакетом():
    """Значок версии — четвёртое место, где живёт номер, и оно тоже разъезжалось.

    Случай 0.7.2: пакет поднят, а оба README показывали 0.7.1. Человек на GitHub
    видел одну версию, `pip` ставил другую.
    """
    import re

    from frameproof import __version__

    for name in ("README.md", "README.en.md"):
        with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
            text = fh.read()
        # С 0.8.1 значок берет версию с PyPI сам и разъехаться не может.
        if "img.shields.io/pypi/v/frameproof" in text:
            continue
        m = re.search(r"badge/version-([\d.]+)-", text)
        assert m, f"в {name} нет значка версии"
        assert m.group(1) == __version__, f"{name}: значок {m.group(1)}, пакет {__version__}"


def test_старая_ссылка_на_проверяющего_жива():
    """0.8.x ставили симлинк ~/.claude/agents/frameproof-adversary.md на этот файл.

    Убрать его значит сломать проверяющего у всех, кто обновился через git pull.
    Он должен совпадать с тем, что пишет install для Claude Code по-русски.
    """
    from frameproof import i18n
    from frameproof.install import claude_agent_text

    i18n.set_lang("ru")
    path = os.path.join(ROOT, "frameproof", "assets", "agents", "frameproof-adversary.md")
    with open(path, encoding="utf-8") as fh:
        assert fh.read() == claude_agent_text("ru")


def test_в_документах_нет_заглушек():
    """Заглушки CODEX_* ставились до живого прогона и не должны уйти в релиз."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    for p in [*root.glob("*.md"), *(root / "docs").glob("*.md")]:
        found = [w for w in re.findall(r"\bCODEX_[A-Z_]+\b", p.read_text(encoding="utf-8"))
                 if w != "CODEX_HOME"]
        assert not found, f"{p.name}: {found}"


def test_ссылки_readme_en_на_версию_релиза():
    """README.en.md уходит на PyPI: ссылки закреплены на тег текущей версии и ведут
    на существующие файлы."""
    import re
    from pathlib import Path

    from frameproof import __version__

    root = Path(__file__).resolve().parent.parent
    text = (root / "README.en.md").read_text(encoding="utf-8")
    refs = re.findall(r"(?:github\.com/edvardgrishin27/frameproof/blob|"
                      r"raw\.githubusercontent\.com/edvardgrishin27/frameproof)/([^/\s)]+)/([^\s)#]+)",
                      text)
    assert refs
    for ref, path in refs:
        assert ref == f"v{__version__}", (ref, path)
        assert (root / path).exists(), path


@pytest.mark.parametrize("name", ["README.md", "README.en.md", "README.zh.md", "README.es.md"])
def test_readme_относительные_ссылки_живые(name):
    """Все относительные ссылки и картинки в README ведут на существующие файлы,
    и в каждом README есть переключатель на остальные три языка."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    text = (root / name).read_text(encoding="utf-8")
    for target in re.findall(r"\]\(([^)\s#]+)(?:#[^)]*)?\)", text):
        if "://" in target:
            continue
        assert (root / target).exists(), f"{name}: {target}"
    head = text.splitlines()[0]
    for other in ("README.md", "README.en.md", "README.zh.md", "README.es.md"):
        if other != name:
            assert other in head, f"{name}: нет ссылки на {other}"
