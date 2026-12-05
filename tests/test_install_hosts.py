"""`frameproof install --for ...`: что и куда ставится в каждую среду.

Все в подменном HOME: настоящие настройки машины тест не трогает. Внешние CLI
(claude, codex) убраны из PATH, чтобы проверка шла по файлам, а не по их выводу.
"""

from __future__ import annotations

import json
import os
import pytest

from frameproof import i18n
from frameproof.__main__ import main


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("DSH_HOME", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "nobin"))
    return tmp_path


def _frontmatter(path):
    text = open(path, encoding="utf-8").read()
    assert text.startswith("---\n")
    head = text.split("---\n")[1]
    return dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)


def test_codex_навык_агент_mcp(fake_home, capsys):
    tomllib = pytest.importorskip("tomllib")
    assert main(["install", "--for", "codex", "--no-mcp"]) == 0
    skill = fake_home / ".agents" / "skills" / "frameproof" / "SKILL.md"
    assert skill.exists()
    assert (skill.parent / "references" / "adversary.md").exists()
    agent = fake_home / ".codex" / "agents" / "frameproof-adversary.toml"
    data = tomllib.loads(agent.read_text(encoding="utf-8"))
    assert data["name"] == "frameproof-adversary"
    assert data["description"] and "CONFIRMED" in data["developer_instructions"]
    assert data["features"] == {"shell_tool": False, "apps": False, "plugins": False,
                                "memories": False}


def test_antigravity_агент_и_mcp_json(fake_home, capsys):
    cfg = fake_home / ".gemini" / "config"
    cfg.mkdir(parents=True)
    (cfg / "mcp_config.json").write_text(json.dumps(
        {"mcpServers": {"other": {"command": "x"}}}), encoding="utf-8")
    assert main(["install", "--for", "antigravity"]) == 0
    assert (cfg / "skills" / "frameproof" / "SKILL.md").exists()
    fm = _frontmatter(cfg / "agents" / "frameproof-adversary.md")
    assert fm["name"] == "frameproof-adversary"
    assert fm["mainAgent"] == "false" and fm["subagent"] == "true"
    data = json.loads((cfg / "mcp_config.json").read_text(encoding="utf-8"))
    assert data["mcpServers"]["other"] == {"command": "x"}, "чужой сервер потерян"
    fp = data["mcpServers"]["frameproof"]
    assert fp["args"][-2:] == ["frameproof", "mcp"] and os.path.isabs(fp["command"])
    assert (cfg / "mcp_config.json.frameproof-backup").exists()


def test_dsh_строка_mcp_в_пустом_слое(fake_home, capsys):
    dsh = fake_home / ".dsh"
    dsh.mkdir()
    (dsh / "cordis.patch.yml").write_text("# comment\n[]\n", encoding="utf-8")
    assert main(["install", "--for", "dsh"]) == 0
    text = (dsh / "cordis.patch.yml").read_text(encoding="utf-8")
    assert "[]" not in text.splitlines()
    assert "'@deepseek-ai/dsh-mcp-client'" in text and "serverName: frameproof" in text
    # Повтор без --force ничего не дублирует, с --force заменяет блок.
    main(["install", "--for", "dsh"])
    main(["install", "--for", "dsh", "--force"])
    text = (dsh / "cordis.patch.yml").read_text(encoding="utf-8")
    assert text.count("id: mcp-frameproof") == 1
    yaml = pytest.importorskip("yaml")
    data = yaml.safe_load(text)
    assert isinstance(data, list) and data[0]["insert"][0]["id"] == "mcp-frameproof"


def test_dsh_не_портит_чужой_слой(fake_home, capsys):
    dsh = fake_home / ".dsh"
    dsh.mkdir()
    own = "- id: agent-default-model\n  config:\n    model: deepseek-v4-pro\n"
    (dsh / "cordis.patch.yml").write_text(own, encoding="utf-8")
    main(["install", "--for", "dsh"])
    text = (dsh / "cordis.patch.yml").read_text(encoding="utf-8")
    assert text.startswith(own.rstrip())
    yaml = pytest.importorskip("yaml")
    data = yaml.safe_load(text)
    assert len(data) == 2


def test_codex_и_dsh_делят_один_навык(fake_home, capsys):
    main(["install", "--for", "codex,dsh", "--no-mcp"])
    out = capsys.readouterr().out
    assert out.count("frameproof/SKILL.md") == 0
    assert (fake_home / ".agents" / "skills" / "frameproof").is_dir()


def test_язык_навыка_следует_языку_вывода(fake_home, capsys):
    i18n.set_lang("en")
    main(["install", "--for", "antigravity", "--no-mcp"])
    text = (fake_home / ".gemini" / "config" / "skills" / "frameproof" / "SKILL.md").read_text(
        encoding="utf-8")
    assert "Watches a video" in text
    i18n.set_lang("ru")
    main(["install", "--for", "antigravity", "--no-mcp", "--force"])
    text = (fake_home / ".gemini" / "config" / "skills" / "frameproof" / "SKILL.md").read_text(
        encoding="utf-8")
    assert "Смотрит видео" in text


def test_dry_run_ничего_не_пишет(fake_home, capsys):
    main(["install", "--for", "all", "--dry-run"])
    assert not (fake_home / ".agents").exists()
    assert not (fake_home / ".gemini").exists()


def test_неизвестная_среда(fake_home, capsys):
    assert main(["install", "--for", "cursor"]) == 1
    assert "cursor" in capsys.readouterr().err


def test_описание_навыка_влезает_в_лимиты():
    """DeepSeek Harness режет описание навыка длиннее 500 знаков."""
    import re

    root = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frameproof", "assets")
    for name in ("skill", "skill-en"):
        text = open(os.path.join(root, name, "SKILL.md"), encoding="utf-8").read()
        desc = re.search(r"^description: (.+)$", text, re.M).group(1)
        assert len(desc) <= 500, (name, len(desc))


def test_antigravity_пустой_конфиг(fake_home, capsys):
    cfg = fake_home / ".gemini" / "config"
    cfg.mkdir(parents=True)
    (cfg / "mcp_config.json").write_text("", encoding="utf-8")
    main(["install", "--for", "antigravity"])
    data = json.loads((cfg / "mcp_config.json").read_text(encoding="utf-8"))
    assert "frameproof" in data["mcpServers"]


def _dsh(fake_home, text):
    d = fake_home / ".dsh"
    d.mkdir(exist_ok=True)
    (d / "cordis.patch.yml").write_text(text, encoding="utf-8")
    return d / "cordis.patch.yml"


def test_dsh_без_второй_метки_ничего_не_удаляет(fake_home, capsys):
    from frameproof.install import DSH_BEGIN

    user_row = "- id: my-row\n  config: {}\n"
    path = _dsh(fake_home, f"{DSH_BEGIN}\n- insert: []\n{user_row}")
    before = path.read_text(encoding="utf-8")
    main(["install", "--for", "dsh", "--force"])
    assert path.read_text(encoding="utf-8") == before
    assert "изменен вручную" in capsys.readouterr().out


def test_dsh_строка_вне_меток_не_дублируется(fake_home, capsys):
    path = _dsh(fake_home, "- insert:\n    - id: mcp-frameproof\n      name: x\n")
    before = path.read_text(encoding="utf-8")
    main(["install", "--for", "dsh", "--force"])
    assert path.read_text(encoding="utf-8") == before


def test_dsh_сдвинутый_массив_не_трогаем(fake_home, capsys):
    path = _dsh(fake_home, "  - id: a\n    config: {}\n")
    before = path.read_text(encoding="utf-8")
    main(["install", "--for", "dsh"])
    assert path.read_text(encoding="utf-8") == before


def test_dsh_первая_копия_не_затирается(fake_home, capsys):
    path = _dsh(fake_home, "- id: original\n")
    main(["install", "--for", "dsh"])
    main(["install", "--for", "dsh", "--force"])
    backup = path.with_name(path.name + ".frameproof-backup")
    assert backup.read_text(encoding="utf-8") == "- id: original\n"


@pytest.mark.parametrize("raw", ["[]", '{"mcpServers": null}', '{"mcpServers": []}'])
def test_antigravity_странный_конфиг_не_роняет_установку(fake_home, capsys, raw):
    cfg = fake_home / ".gemini" / "config"
    cfg.mkdir(parents=True)
    (cfg / "mcp_config.json").write_text(raw, encoding="utf-8")
    # Отказ по одной среде виден по коду выхода, остальные среды поставлены.
    assert main(["install", "--for", "antigravity,dsh"]) == 1
    assert (cfg / "mcp_config.json").read_text(encoding="utf-8") == raw
    assert (fake_home / ".dsh" / "cordis.patch.yml").exists(), "остальные среды поставились"


def test_чужую_папку_навыка_не_удаляем(fake_home, capsys):
    own = fake_home / ".gemini" / "config" / "skills" / "frameproof"
    own.mkdir(parents=True)
    (own / "notes.txt").write_text("мое", encoding="utf-8")
    main(["install", "--for", "antigravity", "--no-mcp", "--force"])
    assert (own / "notes.txt").exists()


@pytest.mark.skipif(os.name == "nt", reason="скрипт-заглушка на sh")
def test_codex_mcp_через_cli(fake_home, capsys, monkeypatch):
    """`codex mcp add` зовется полным путем из which и с теми же аргументами."""
    bindir = fake_home / "bin"
    bindir.mkdir()
    log = fake_home / "calls.txt"
    stub = bindir / "codex"
    stub.write_text(f"#!/bin/sh\necho \"$@\" >> {log}\n"
                    "[ \"$2\" = get ] && exit 1\nexit 0\n", encoding="utf-8")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    main(["install", "--for", "codex"])
    calls = log.read_text(encoding="utf-8").splitlines()
    assert calls[0] == "mcp get frameproof"
    assert calls[1].startswith("mcp add frameproof -- ") and calls[1].endswith("-m frameproof mcp")
    assert "✓ MCP" in capsys.readouterr().out


def test_dsh_метка_с_хвостом_не_удаляет_строки(fake_home, capsys):
    from frameproof.install import DSH_END, dsh_patch_row

    row = dsh_patch_row().replace(DSH_END, DSH_END + " old")
    path = _dsh(fake_home, row + "\n- id: user-after\n  config: {}\n")
    before = path.read_text(encoding="utf-8")
    assert main(["install", "--for", "dsh", "--force"]) == 1
    assert path.read_text(encoding="utf-8") == before


def test_dsh_конец_раньше_начала(fake_home, capsys):
    from frameproof.install import DSH_BEGIN, DSH_END

    path = _dsh(fake_home, f"{DSH_END}\n- id: a\n{DSH_BEGIN}\n- id: b\n")
    before = path.read_text(encoding="utf-8")
    main(["install", "--for", "dsh", "--force"])
    assert path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("raw", ["---\n[]\n", "[ ]  # пусто\n", "---\n- id: a\n  config: {}\n"])
def test_dsh_документ_остается_валидным(fake_home, capsys, raw):
    yaml = pytest.importorskip("yaml")
    path = _dsh(fake_home, raw)
    main(["install", "--for", "dsh"])
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, list) and any("insert" in r for r in data if isinstance(r, dict))


def test_dsh_мэппинг_с_заголовком_не_трогаем(fake_home, capsys):
    path = _dsh(fake_home, "---\nfoo: bar\n")
    main(["install", "--for", "dsh"])
    assert path.read_text(encoding="utf-8") == "---\nfoo: bar\n"


def test_dsh_не_utf8_не_роняет_остальные(fake_home, capsys):
    d = fake_home / ".dsh"
    d.mkdir()
    (d / "cordis.patch.yml").write_bytes(b"\xff\xfe- id: a\n")
    main(["install", "--for", "dsh,antigravity"])
    assert (d / "cordis.patch.yml").read_bytes() == b"\xff\xfe- id: a\n"
    assert (fake_home / ".gemini" / "config" / "mcp_config.json").exists()


@pytest.mark.skipif(os.name == "nt", reason="права и ссылки POSIX")
def test_конфиг_сохраняет_права_и_ссылку(fake_home, capsys):
    import stat

    real = fake_home / "dotfiles" / "mcp_config.json"
    real.parent.mkdir()
    real.write_text("{}", encoding="utf-8")
    real.chmod(0o600)
    cfg = fake_home / ".gemini" / "config"
    cfg.mkdir(parents=True)
    (cfg / "mcp_config.json").symlink_to(real)
    main(["install", "--for", "antigravity"])
    assert (cfg / "mcp_config.json").is_symlink()
    assert "frameproof" in real.read_text(encoding="utf-8")
    assert stat.S_IMODE(real.stat().st_mode) == 0o600


def test_antigravity_агент_только_документированные_ключи(fake_home, capsys):
    main(["install", "--for", "antigravity", "--no-mcp"])
    text = (fake_home / ".gemini" / "config" / "agents" / "frameproof-adversary.md").read_text(
        encoding="utf-8")
    head = text.split("---")[1]
    keys = {ln.split(":")[0] for ln in head.splitlines() if ln and not ln.startswith(" ")}
    assert keys <= {"name", "description", "tools", "mainAgent", "subagent", "model",
                    "commandExecutionPolicy", "mcpServers", "skills", "plugins"}, keys


def test_dsh_строки_человека_внутри_меток_не_удаляем(fake_home, capsys):
    from frameproof.install import DSH_END, dsh_patch_row

    row = dsh_patch_row().replace(DSH_END, "- id: user-inside\n  config: {}\n" + DSH_END)
    path = _dsh(fake_home, row)
    before = path.read_text(encoding="utf-8")
    assert main(["install", "--for", "dsh", "--force"]) == 1
    assert path.read_text(encoding="utf-8") == before


def test_dsh_повторная_установка_заменяет_свой_блок(fake_home, capsys):
    path = _dsh(fake_home, "- id: user\n  config: {}\n")
    assert main(["install", "--for", "dsh"]) == 0
    first = path.read_text(encoding="utf-8")
    assert main(["install", "--for", "dsh", "--force"]) == 0
    assert path.read_text(encoding="utf-8") == first


@pytest.mark.parametrize("raw", ["  - a: 1\n  - b: 2\n", "  - a\n- b\n", "- a:\n\t- x\n"])
def test_dsh_без_pyyaml_странный_массив_не_трогаем(fake_home, capsys, monkeypatch, raw):
    """Обычная установка без PyYAML: своя проверка не дает испортить файл."""
    import builtins

    real_import = builtins.__import__

    def no_yaml(name, *args, **kwargs):
        if name == "yaml":
            raise ImportError("no yaml")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_yaml)
    path = _dsh(fake_home, raw)
    main(["install", "--for", "dsh"])
    assert path.read_text(encoding="utf-8") == raw


@pytest.mark.skipif(os.name == "nt", reason="права POSIX")
def test_новый_конфиг_с_обычными_правами(fake_home, capsys):
    import stat

    main(["install", "--for", "antigravity"])
    mode = stat.S_IMODE((fake_home / ".gemini" / "config" / "mcp_config.json").stat().st_mode)
    assert mode == 0o666 & ~_umask_now()
    assert not list((fake_home / ".gemini" / "config").glob("*.frameproof-tmp"))


def _umask_now() -> int:
    m = os.umask(0)
    os.umask(m)
    return m
