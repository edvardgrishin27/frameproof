"""`frameproof install`: навык, проверяющий агент и MCP-сервер в среды агентов.

Пути взяты из официальной документации каждой среды (проверено 05.12.2026):

- Claude Code: навыки `~/.claude/skills/`, субагенты `~/.claude/agents/`,
  MCP командой `claude mcp add --scope user`.
- Codex: навыки `~/.agents/skills/` (learn.chatgpt.com/docs/build-skills),
  свои агенты `$CODEX_HOME/agents/*.toml` с полями name, description,
  developer_instructions (learn.chatgpt.com/docs/agent-configuration/subagents),
  MCP командой `codex mcp add`.
- Antigravity: навыки `~/.gemini/config/skills/` (общие для приложения, CLI и IDE),
  свои агенты `~/.gemini/config/agents/<name>.md`, MCP в
  `~/.gemini/config/mcp_config.json` (antigravity.google/docs/skills, /subagents, /mcp).
- DeepSeek Harness: навыки `~/.agents/skills/` (тот же каталог, что у Codex), MCP
  строкой `@deepseek-ai/dsh-mcp-client` в `$DSH_HOME/cordis.patch.yml`: этот слой
  действует на все профили машины (docs/user/guide/mcp-memory.md в их репозитории).
  Своих файлов агентов у DeepSeek Harness нет, поэтому проверяющего навык запускает
  обычным субагентом с инструкцией из `references/adversary.md`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

from .i18n import L, is_ru

HOSTS = ("claude", "codex", "antigravity", "dsh")
HOST_NAMES = {"claude": "Claude Code", "codex": "Codex", "antigravity": "Antigravity",
              "dsh": "DeepSeek Harness"}

AGENT_NAME = "frameproof-adversary"
AGENT_DESC = {
    "ru": ("Слепо проверяет утверждения о содержимом видеокадров. Видит только кадр и текст "
           "утверждения, без вопроса пользователя и без рассуждений автора разбора. Пытается "
           "опровергнуть, а не подтвердить. Его зовет навык frameproof, когда человек просит "
           "проверить разбор."),
    "en": ("Blind reviewer for claims about video frames. It sees only the frame and the claim "
           "text, not the question or the author's reasoning. It tries to refute, not to "
           "confirm. The frameproof skill calls it when the person asks to check an answer."),
}
DSH_ROW_ID = "mcp-frameproof"
MARK = ".frameproof-install"


def home() -> str:
    return os.path.expanduser("~")


def codex_home() -> str:
    return os.environ.get("CODEX_HOME") or os.path.join(home(), ".codex")


def dsh_home() -> str:
    return os.environ.get("DSH_HOME") or os.path.join(home(), ".dsh")


def gemini_config() -> str:
    return os.path.join(home(), ".gemini", "config")


def skill_dir(host: str) -> str:
    return {
        "claude": os.path.join(home(), ".claude", "skills"),
        "codex": os.path.join(home(), ".agents", "skills"),
        "dsh": os.path.join(home(), ".agents", "skills"),
        "antigravity": os.path.join(gemini_config(), "skills"),
    }[host]


def _apps() -> list[str]:
    return ["/Applications", os.path.join(home(), "Applications")]


def detect_hosts() -> list[str]:
    """Среды, которые есть на этой машине: по программе в PATH или по ее папке настроек."""
    found = []
    if shutil.which("claude") or os.path.isdir(os.path.join(home(), ".claude")):
        found.append("claude")
    if shutil.which("codex") or os.path.isdir(codex_home()):
        found.append("codex")
    if (shutil.which("agy") or os.path.isdir(gemini_config())
            or any(os.path.isdir(os.path.join(a, "Antigravity.app")) for a in _apps())):
        found.append("antigravity")
    if (shutil.which("dsh") or os.path.isdir(dsh_home())
            or any(os.path.isdir(os.path.join(a, "DeepSeek Harness.app")) for a in _apps())):
        found.append("dsh")
    return found


def _assets() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _skill_src() -> str:
    return os.path.join(_assets(), "skill" if is_ru() else "skill-en")


def _adversary_body() -> str:
    with open(os.path.join(_skill_src(), "references", "adversary.md"), encoding="utf-8") as fh:
        return fh.read()


def _mcp_command() -> list[str]:
    """Абсолютный путь к Python: приложения с Dock не видят PATH терминала."""
    return [sys.executable, "-m", "frameproof", "mcp"]


def _mcp_available() -> bool:
    try:
        import mcp  # noqa: F401
    except ImportError:
        return False
    return True


class Plan:
    """Список действий: один и тот же для --dry-run и для настоящей установки."""

    def __init__(self, dry: bool):
        self.dry = dry
        self.lines: list[str] = []
        self.failures = 0

    def say(self, line: str) -> None:
        # Строка «✗» значит, что шаг не сделан: install вернет код 1, и
        # `frameproof install && ...` увидит неудачу.
        if line.lstrip().startswith("✗"):
            self.failures += 1
        print(line)


def _remove(path: str) -> None:
    if os.path.islink(path) or os.path.isfile(path):
        os.remove(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)


def _is_our_skill(path: str) -> bool:
    """Ссылка, наша метка или SKILL.md с name: frameproof. Чужую папку не удаляем."""
    if os.path.islink(path) or os.path.exists(os.path.join(path, MARK)):
        return True
    try:
        with open(os.path.join(path, "SKILL.md"), encoding="utf-8") as fh:
            head = fh.read(400)
    except OSError:
        return False
    return "\nname: frameproof\n" in head


def _copy_skill(dst_root: str, *, link: bool, force: bool, plan: Plan) -> bool:
    src = _skill_src()
    dst = os.path.join(dst_root, "frameproof")
    if os.path.lexists(dst):
        if not force:
            plan.say(L(f"  · навык уже есть: {dst} (обновить: --force)",
                       f"  · the skill is already there: {dst} (to update: --force)"))
            return False
        if not _is_our_skill(dst):
            plan.say(L(f"  ✗ {dst} не похож на навык frameproof, не трогаю даже с --force",
                       f"  ✗ {dst} is not a frameproof skill; it is not changed, even with --force"))
            return False
        if not plan.dry:
            _remove(dst)
    if plan.dry:
        plan.say(L(f"  → навык: {dst}", f"  → skill: {dst}"))
        return True
    os.makedirs(dst_root, exist_ok=True)
    if link:
        try:
            os.symlink(src, dst)
        except (OSError, NotImplementedError):
            shutil.copytree(src, dst)
    else:
        # Копия, а не ссылка: не каждая среда идет по символическим ссылкам в каталоге
        # навыков, а копия работает везде. После pip install -U нужен install --force.
        shutil.copytree(src, dst)
        with open(os.path.join(dst, MARK), "w", encoding="utf-8") as fh:
            from . import __version__
            fh.write(__version__ + "\n")
    plan.say(L(f"  ✓ навык: {dst}", f"  ✓ skill: {dst}"))
    return True


def _write_file(path: str, text: str, *, force: bool, plan: Plan, what: str) -> bool:
    if os.path.lexists(path) and not force:
        plan.say(L(f"  · {what} уже есть: {path} (обновить: --force)",
                   f"  · the {what} is already there: {path} (to update: --force)"))
        return False
    if plan.dry:
        plan.say(f"  → {what}: {path}")
        return True
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.lexists(path):
        _remove(path)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    plan.say(f"  ✓ {what}: {path}")
    return True


def _yaml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def claude_agent_text(lang: str) -> str:
    return ("---\n"
            f"name: {AGENT_NAME}\n"
            f"description: {AGENT_DESC[lang]}\n"
            "tools: Read\n"
            "maxTurns: 20\n"
            "---\n\n" + _adversary_body())


def codex_agent_text(lang: str) -> str:
    body = _adversary_body()
    if "'''" in body:
        raise ValueError("adversary.md must not contain '''")
    # Проверяющему не нужны ни терминал, ни приложения, ни плагины: он только смотрит
    # кадры. Поля features.* взяты из документации Codex о своих агентах.
    return (f'name = "{AGENT_NAME}"\n'
            f"description = {json.dumps(AGENT_DESC[lang], ensure_ascii=False)}\n"
            f"developer_instructions = '''\n{body}'''\n\n"
            "[features]\n"
            "shell_tool = false\n"
            "apps = false\n"
            "plugins = false\n"
            "memories = false\n")


def antigravity_agent_text(lang: str) -> str:
    # Только ключи из antigravity.google/docs/subagents. tools: одно чтение файлов.
    # subagent: true, mainAgent: false: проверяющего зовет основной агент, сам по себе
    # он сессией не бывает. mcpServers и skills не задаем: по документации их список
    # по умолчанию пуст, и слепота проверяющего важнее его удобства.
    return ("---\n"
            f"name: {AGENT_NAME}\n"
            f"description: {_yaml_str(AGENT_DESC[lang])}\n"
            "mainAgent: false\n"
            "subagent: true\n"
            "tools:\n  - read_file\n"
            "---\n\n" + _adversary_body())


DSH_BEGIN = "# >>> frameproof mcp (frameproof install --for dsh)"
DSH_END = "# <<< frameproof mcp"


def dsh_patch_row() -> str:
    cmd = _mcp_command()
    args = ", ".join(_yaml_str(a) for a in cmd[1:])
    return (f"{DSH_BEGIN}\n"
            "- insert:\n"
            f"    - id: {DSH_ROW_ID}\n"
            "      name: '@deepseek-ai/dsh-mcp-client'\n"
            "      config:\n"
            "        serverName: frameproof\n"
            "        transport: stdio\n"
            f"        command: {_yaml_str(cmd[0])}\n"
            f"        args: [{args}]\n"
            "        env: {}\n"
            f"{DSH_END}\n")


def _mcp_claude(force: bool, plan: Plan) -> None:
    exe = shutil.which("claude")
    cmd = ["claude", "mcp", "add", "--scope", "user", "frameproof", "--", *_mcp_command()]
    _run_cli(exe, cmd, ["claude", "mcp", "get", "frameproof"], force, plan,
             remove=["claude", "mcp", "remove", "--scope", "user", "frameproof"])


def _mcp_codex(force: bool, plan: Plan) -> None:
    exe = shutil.which("codex")
    cmd = ["codex", "mcp", "add", "frameproof", "--", *_mcp_command()]
    _run_cli(exe, cmd, ["codex", "mcp", "get", "frameproof"], force, plan,
             remove=["codex", "mcp", "remove", "frameproof"])


def _run_cli(exe: str | None, cmd: list[str], check: list[str], force: bool, plan: Plan,
             remove: list[str]) -> None:
    shown = subprocess.list2cmdline(cmd) if sys.platform.startswith("win") else " ".join(cmd)
    if not exe:
        plan.say(L(f"  · MCP: команды {cmd[0]} нет в PATH. Подключите сами:\n      {shown}",
                   f"  · MCP: {cmd[0]} is not in PATH. Connect it yourself:\n      {shown}"))
        return
    if plan.dry:
        plan.say(f"  → MCP: {shown}")
        return

    def call(argv: list[str]):
        # Полный путь из which: на Windows это codex.cmd, и голое имя CreateProcess не найдет.
        return subprocess.run([exe, *argv[1:]], capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL)

    try:
        got = call(check)
        if got.returncode == 0:
            if not force:
                plan.say(L("  · MCP frameproof уже подключен (обновить: --force)",
                           "  · MCP frameproof is already connected (to update: --force)"))
                return
            call(remove)
        res = call(cmd)
    except (OSError, subprocess.SubprocessError) as exc:
        plan.say(L(f"  ✗ MCP: {cmd[0]} не запустился ({exc}). Подключите сами:\n      {shown}",
                   f"  ✗ MCP: {cmd[0]} did not start ({exc}). Connect it yourself:\n      {shown}"))
        return
    if res.returncode == 0:
        plan.say(L(f"  ✓ MCP: {shown}", f"  ✓ MCP: {shown}"))
    else:
        plan.say(L(f"  ✗ MCP не подключился: {(res.stderr or res.stdout).strip()[:300]}",
                   f"  ✗ MCP did not connect: {(res.stderr or res.stdout).strip()[:300]}"))


def _mcp_antigravity(force: bool, plan: Plan) -> None:
    path = os.path.join(gemini_config(), "mcp_config.json")
    data: dict = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                raw = fh.read()
            # Приложение Antigravity создает файл пустым: это то же, что пустой конфиг.
            data = json.loads(raw) if raw.strip() else {}
        except (OSError, ValueError) as exc:
            plan.say(L(f"  ✗ MCP: не прочитал {path} ({exc}), файл не трогаю",
                       f"  ✗ MCP: cannot read {path} ({exc}); the file is not changed"))
            return
    if not isinstance(data, dict) or not isinstance(data.setdefault("mcpServers", {}), dict):
        plan.say(L(f"  ✗ MCP: {path} устроен не как {{\"mcpServers\": {{...}}}}, файл не трогаю",
                   f"  ✗ MCP: {path} is not {{\"mcpServers\": {{...}}}}; the file is not changed"))
        return
    servers = data["mcpServers"]
    if "frameproof" in servers and not force:
        plan.say(L(f"  · MCP frameproof уже есть в {path} (обновить: --force)",
                   f"  · MCP frameproof is already in {path} (to update: --force)"))
        return
    cmd = _mcp_command()
    servers["frameproof"] = {"command": cmd[0], "args": cmd[1:], "timeoutSeconds": 300}
    if plan.dry:
        plan.say(f"  → MCP: {path}")
        return
    _write_config(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    plan.say(f"  ✓ MCP: {path}")


_DSH_OWN_ID = re.compile(rf"^\s*(?:-\s*)?id:\s*['\"]?{re.escape(DSH_ROW_ID)}['\"]?\s*(?:#.*)?$", re.M)
_YAML_EMPTY = re.compile(r"^\[\s*\]\s*(?:#.*)?$")


def _mcp_dsh(force: bool, plan: Plan) -> None:
    path = os.path.join(dsh_home(), "cordis.patch.yml")
    text = ""
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeError) as exc:
            plan.say(L(f"  ✗ MCP: не прочитал {path} ({exc}), файл не трогаю. Добавьте сами:\n",
                       f"  ✗ MCP: cannot read {path} ({exc}); the file is not changed. Add this "
                       "yourself:\n") + dsh_patch_row())
            return
    manual = L(f"  ✗ MCP: {path} изменен вручную, файл не трогаю. Проверьте или добавьте сами:\n",
               f"  ✗ MCP: {path} was changed by hand; the file is not changed. Check it or add "
               "this yourself:\n") + dsh_patch_row()
    if DSH_BEGIN in text or DSH_END in text or _DSH_OWN_ID.search(text):
        if not force:
            plan.say(L(f"  · MCP frameproof уже есть в {path} (обновить: --force)",
                       f"  · MCP frameproof is already in {path} (to update: --force)"))
            return
        # Убираем только свой блок между метками. Метка не одна, стоит не отдельной
        # строкой, конец раньше начала или наша строка лежит вне меток: правка руками,
        # и угадывать границы нельзя.
        text = _drop_dsh_row(text)
        if text is None or _DSH_OWN_ID.search(text):
            plan.say(manual)
            return
    new = _dsh_with_row(text)
    if new is None:
        plan.say(L(f"  ✗ MCP: {path} не похож на YAML-массив, файл не трогаю. Добавьте сами:\n",
                   f"  ✗ MCP: {path} is not a YAML array; the file is not changed. Add this yourself:\n")
                 + dsh_patch_row())
        return
    if plan.dry:
        plan.say(f"  → MCP: {path}")
        return
    _write_config(path, new)
    plan.say(f"  ✓ MCP: {path}")


def _dsh_with_row(text: str) -> str | None:
    """Дописать нашу строку в массив патчей. None, если файл не простой YAML-массив.

    Файл это YAML-массив строк `- ...`. Перед ним может стоять `---`. Пустой массив
    записан как `[]`: его заменяем, иначе дописанная `- insert:` сломала бы документ.
    """
    lines = text.rstrip().splitlines()
    content = [n for n, ln in enumerate(lines) if ln.strip() and not ln.lstrip().startswith("#")]
    if content and lines[content[0]].strip() == "---":
        content = content[1:]
    if len(content) == 1 and _YAML_EMPTY.match(lines[content[0]].strip()):
        del lines[content[0]]
    else:
        # Без PyYAML (обычная установка) проверка своя: массив с нулевого отступа,
        # без табов. Сдвинутый целиком массив тоже валиден, но наша строка с нулевого
        # отступа его сломала бы, поэтому такой файл не трогаем.
        if content and lines[content[0]][:1] in (" ", "\t"):
            return None
        for n in content:
            ln = lines[n]
            if "\t" in ln[:len(ln) - len(ln.lstrip())]:
                return None
            if ln[:1] == " ":
                continue
            if not (ln == "-" or ln.startswith("- ")):
                return None
    body = "\n".join(lines).rstrip()
    new = (body + "\n\n" if body.strip() else "") + dsh_patch_row()
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        return new
    try:
        parsed = yaml.safe_load(new)
    except yaml.YAMLError:
        return None
    return new if isinstance(parsed, list) else None


def _write_config(path: str, text: str) -> None:
    """Чужой файл настроек: копия оригинала один раз и атомарная запись.

    Копия делается только при первой правке: повторный install --force не должен
    затирать исходный файл человека своей же предыдущей версией.
    """
    # Ссылку (stow, chezmoi) не заменяем обычным файлом: пишем туда, куда она ведет.
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    backup = path + ".frameproof-backup"
    existed = os.path.exists(path)
    if existed and not os.path.exists(backup):
        shutil.copy2(path, backup)
    tmp = path + ".frameproof-tmp"
    # Временный файл сразу 0600: в этих файлах бывают ключи других серверов.
    if os.path.lexists(tmp):
        os.remove(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        if existed:
            shutil.copymode(path, tmp)  # права остаются прежними (0600 и т.п.)
        else:
            os.chmod(tmp, 0o666 & ~_umask())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _umask() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return mask


def _drop_dsh_row(text: str) -> str | None:
    """Убрать наш блок из cordis.patch.yml: все между нашими метками.

    None, если метки стоят не так, как их пишет install: ровно по одной, каждая
    отдельной строкой, начало раньше конца. Тогда границы блока неизвестны.
    """
    lines = text.splitlines()
    begins = [n for n, ln in enumerate(lines) if DSH_BEGIN in ln]
    ends = [n for n, ln in enumerate(lines) if DSH_END in ln]
    if len(begins) != 1 or len(ends) != 1:
        return None
    b, e = begins[0], ends[0]
    if lines[b].strip() != DSH_BEGIN or lines[e].strip() != DSH_END or e <= b:
        return None
    # Между метками должна стоять только наша строка. Если человек дописал туда свое,
    # удалять блок нельзя: пропадут его строки.
    def norm(block: list[str]) -> list[str]:
        return [re.sub(r"^(\s*command:).*$", r"\1", ln).rstrip() for ln in block if ln.strip()]

    if norm(lines[b:e + 1]) != norm(dsh_patch_row().splitlines()):
        return None
    return "\n".join(lines[:b] + lines[e + 1:])


def _parse_hosts(value: str | None) -> list[str]:
    if not value:
        return ["claude"]
    raw = [v.strip().lower() for v in value.split(",") if v.strip()]
    if "all" in raw:
        return list(HOSTS)
    if "auto" in raw:
        return detect_hosts() or ["claude"]
    aliases = {"claude-code": "claude", "agy": "antigravity", "gemini": "antigravity",
               "deepseek": "dsh", "deepseek-harness": "dsh"}
    hosts = []
    for v in raw:
        v = aliases.get(v, v)
        if v not in HOSTS:
            raise ValueError(L(f"неизвестная среда {v!r}: {', '.join(HOSTS)}, all, auto",
                               f"unknown host {v!r}: {', '.join(HOSTS)}, all, auto"))
        if v not in hosts:
            hosts.append(v)
    return hosts


def run_install(args: argparse.Namespace) -> int:
    hosts = _parse_hosts(getattr(args, "hosts", None))
    force, dry = bool(args.force), bool(getattr(args, "dry_run", False))
    want_mcp = not getattr(args, "no_mcp", False)
    lang = "ru" if is_ru() else "en"
    plan = Plan(dry)
    if not os.path.exists(os.path.join(_skill_src(), "SKILL.md")):
        print(L(f"не нашел SKILL.md в дистрибутиве ({_skill_src()})",
                f"SKILL.md is not in the package ({_skill_src()})"), file=sys.stderr)
        return 2
    mcp_ok = _mcp_available()
    shared_done = False
    failed: list[str] = []
    for host in hosts:
        plan.say(f"{HOST_NAMES[host]}:")
        before = plan.failures
        try:
            shared_done = _install_host(host, lang=lang, force=force, plan=plan,
                                        want_mcp=want_mcp, mcp_ok=mcp_ok, shared_done=shared_done)
        except Exception as exc:  # noqa: BLE001 одна среда не должна останавливать остальные
            plan.say(L(f"  ✗ ошибка: {exc}", f"  ✗ error: {exc}"))
        if plan.failures > before:
            failed.append(HOST_NAMES[host])

    plan.say("")
    if failed:
        plan.say(L(f"Не до конца: {', '.join(failed)}. Строки «✗» выше говорят, что сделать.",
                   f"Not complete: {', '.join(failed)}. The \"✗\" lines above tell what to do."))
    plan.say(L("Перезапустите среду агента, чтобы она увидела навык и MCP. Потом попросите: "
               "«посмотри это видео <ссылка>».",
               "Restart the agent host so that it sees the skill and MCP. Then ask: "
               "\"watch this video <link>\"."))
    return 1 if failed else 0


def _install_host(host: str, *, lang: str, force: bool, plan: Plan, want_mcp: bool,
                  mcp_ok: bool, shared_done: bool) -> bool:
    """Поставить все в одну среду. Возвращает, поставлен ли общий ~/.agents/skills."""
    if host in ("codex", "dsh"):
        # Один каталог ~/.agents/skills на две среды: ставим навык один раз.
        if not shared_done:
            _copy_skill(skill_dir(host), link=False, force=force, plan=plan)
            shared_done = True
        else:
            other = HOST_NAMES["dsh" if host == "codex" else "codex"]
            plan.say(L(f"  ✓ навык: общий с {other}, ~/.agents/skills/frameproof",
                       f"  ✓ skill: shared with {other}, ~/.agents/skills/frameproof"))
    else:
        _copy_skill(skill_dir(host), link=(host == "claude"), force=force, plan=plan)

    what = L("проверяющий", "reviewer")
    if host == "claude":
        _write_file(os.path.join(home(), ".claude", "agents", AGENT_NAME + ".md"),
                    claude_agent_text(lang), force=force, plan=plan, what=what)
    elif host == "codex":
        _write_file(os.path.join(codex_home(), "agents", AGENT_NAME + ".toml"),
                    codex_agent_text(lang), force=force, plan=plan, what=what)
    elif host == "antigravity":
        _write_file(os.path.join(gemini_config(), "agents", AGENT_NAME + ".md"),
                    antigravity_agent_text(lang), force=force, plan=plan, what=what)
    else:
        plan.say(L("  · проверяющий: своих агентов в DeepSeek Harness нет, навык запустит "
                   "субагента с references/adversary.md",
                   "  · reviewer: DeepSeek Harness has no agent files; the skill starts a "
                   "subagent with references/adversary.md"))

    if not want_mcp:
        return shared_done
    if not mcp_ok:
        plan.say(L("  · MCP: нет пакета mcp. Поставьте pip install \"frameproof[mcp]\" и "
                   "повторите install --force",
                   "  · MCP: the mcp package is missing. Run pip install \"frameproof[mcp]\" "
                   "and repeat install --force"))
        return shared_done
    {"claude": _mcp_claude, "codex": _mcp_codex, "antigravity": _mcp_antigravity,
     "dsh": _mcp_dsh}[host](force, plan)
    return shared_done
