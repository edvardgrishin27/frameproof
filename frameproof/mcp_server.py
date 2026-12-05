"""MCP-сервер FrameProof (stdio): те же команды, что и в терминале, плюс картинки кадров.

Зачем отдельный сервер, если есть CLI. Не во всех средах агент умеет открыть
картинку с диска: у одних нет такого инструмента, у других он есть только у
части моделей. MCP отдает кадр прямо в ответе инструмента, как картинку.

Команды зовутся теми же функциями, что и CLI, а их вывод перехватывается:
так текст ответа совпадает с терминалом слово в слово, и `verify` видит тот же
журнал выдачи кадров (served.jsonl).

`index` идет минутами, а среды режут вызов инструмента по таймауту (в Codex по
умолчанию это минута). Поэтому индекс строится отдельным процессом: инструмент
ждет до `wait_seconds` и, если не успел, отвечает «еще строится» и называет
папку, а `frameproof_status` потом сообщает, готово ли.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import threading

try:  # SDK 2.x
    from mcp.server.mcpserver import Image, MCPServer as _Server
except ImportError:  # SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server  # type: ignore[no-redef]
    from mcp.server.fastmcp import Image  # type: ignore[no-redef]

from . import __version__
from .i18n import L
from .i18n import lang as _ui_lang

INSTRUCTIONS = (
    "FrameProof lets you watch a video. Order: frameproof_index (link or file) -> "
    "frameproof_search (speech and screen text, no images) -> frameproof_frames (images, "
    "only for the moments you need, 4-8 at a time) -> answer with a tag [MM:SS / fNNNN] "
    "for each screen claim and the build tag 'Index: idx_...' on the first line -> "
    "frameproof_verify. Never say what was on the screen if you did not see the frame. "
    "If the report names a stretch with no frame, say so."
)

server = _Server("frameproof", instructions=INSTRUCTIONS)

#: Процессы индексации, запущенные этим сервером: папка индекса -> процесс.
_jobs: dict[str, subprocess.Popen] = {}

#: Путь к картинке в строке вывода `frames`: «[0:11 / f0002] <путь>  (1196 токенов)»
#: или «обзор 0:00–1:00: <путь>  (598 токенов)». Путь может содержать пробелы
#: (C:\Users\John Smith\...), поэтому он ограничен форматом строки, а не пробелом.
_IMG = re.compile(r"(?:^\[[^\]]+\]\s+|:\s)(.+?\.(?:jpe?g|png))\s{2}\(", re.M)

#: Команды печатают через sys.stdout, а SDK 2.x зовет синхронные инструменты в
#: потоках. Подмена sys.stdout общая на процесс: без замка параллельные вызовы
#: перемешивали вывод, а текст мог уйти в настоящий stdout, то есть в канал протокола.
_LOCK = threading.Lock()

#: Подсказки CLI («frameproof frames --at 4:12 --out ...») агенту в MCP не нужны:
#: у него есть инструменты с теми же именами. Переписываем их на инструменты.
_HINTS = [
    (re.compile(r"frameproof frames --at (\S+) --out .+$", re.M), r'frameproof_frames (at="\1")'),
    (re.compile(r"frameproof frames --ids (\S+) --out .+$", re.M), r'frameproof_frames (ids="\1")'),
    (re.compile(r"frameproof report --out .+$", re.M), "frameproof_report"),
]


def _mcp_hints(text: str) -> str:
    # Строки результата («[0:05 / f0001] screen: ...») это улики: речь и текст с экрана
    # могут сами содержать команду frameproof, их не трогаем. Переписываем только
    # подсказки, то есть строки, которые не начинаются с метки.
    out = []
    for ln in text.split("\n"):
        if not ln.lstrip().startswith("["):
            for pattern, repl in _HINTS:
                ln = pattern.sub(repl, ln)
        out.append(ln)
    return "\n".join(out)


def _gui_path() -> None:
    """Приложение из Dock получает урезанный PATH, и ffmpeg из Homebrew не находится.

    Дописываем привычные каталоги в конец PATH: то, что уже нашлось, остается первым.
    """
    if os.name == "nt":
        return
    have = os.environ.get("PATH", "").split(os.pathsep)
    extra = [d for d in (os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin",
                         "/usr/local/bin", "/usr/bin", "/bin")
             if d not in have and os.path.isdir(d)]
    if extra:
        os.environ["PATH"] = os.pathsep.join([p for p in have if p] + extra)


def _run(func, **kwargs) -> tuple[int, str]:
    """Вызвать команду CLI и вернуть код и весь ее вывод (stdout + stderr)."""
    buf = io.StringIO()
    with _LOCK, contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            code = func(argparse.Namespace(**kwargs))
        except SystemExit as exc:  # argparse и ранние выходы
            code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        except Exception as exc:  # noqa: BLE001 ошибка должна дойти до агента текстом
            print(L("ошибка: ", "error: ") + str(exc))
            code = 1
    return code, buf.getvalue().rstrip()


def _index_dir(target: str, out: str | None) -> str:
    from .pipeline import _work_dir

    return os.path.abspath(os.path.expanduser(_work_dir(target, out)))


def _log_path(out_dir: str) -> str:
    return os.path.join(out_dir, "mcp-index.log")


def _tail(path: str, lines: int = 40) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-lines:]).rstrip()
    except OSError:
        return ""


def _status_text(out_dir: str) -> str:
    job = _jobs.get(out_dir)
    log = _tail(_log_path(out_dir))
    if job is not None and job.poll() is None:
        return L(f"индекс еще строится: {out_dir}\nпоследние строки:\n{log}\n\n"
                 "Подождите и вызовите frameproof_status снова.",
                 f"the index is still being built: {out_dir}\nlast lines:\n{log}\n\n"
                 "Wait, then call frameproof_status again.")
    if job is not None and job.returncode != 0:
        return L(f"индексация завершилась с ошибкой (код {job.returncode}):\n{log}",
                 f"indexing failed (exit code {job.returncode}):\n{log}")
    if os.path.exists(os.path.join(out_dir, "index.json")):
        return L(f"индекс готов: {out_dir}\n\n{log}", f"the index is ready: {out_dir}\n\n{log}")
    return L(f"индекса в {out_dir} нет. Вызовите frameproof_index.",
             f"there is no index in {out_dir}. Call frameproof_index.")


@server.tool()
async def frameproof_index(target: str, ocr: bool = True, max_gap: float = 15.0,
                     lang: str | None = None, subs: str | None = None,
                     t_from: str | None = None, t_to: str | None = None,
                     out: str | None = None, wait_seconds: int = 45) -> str:
    """Build the index of a video: frames, speech, screen text. Gives no images.

    target: a link (YouTube, Loom, Kinescope...) or a path to a local video file.
    ocr: read the text on the frames (macOS built in). lang: speech language if there are
    no subtitles, for example "en". subs: path to subtitles (.vtt/.srt/.json3).
    t_from/t_to: index only a part, for example "10:00" and "25:00".
    A long video takes minutes: if the index is not ready after wait_seconds, the tool
    returns the index folder; then call frameproof_status with it.
    """
    from .pipeline import _похоже_на_ссылку

    target = target.strip()
    if target.startswith("-"):
        return L(f"это не ссылка и не файл: {target!r}", f"this is not a link or a file: {target!r}")
    if not _похоже_на_ссылку(target):
        target = os.path.expanduser(target)
        if not os.path.exists(target):
            return L(f"файл не найден: {target}", f"file not found: {target}")
    out_dir = _index_dir(target, out)
    job = _jobs.get(out_dir)
    if job is not None and job.poll() is None:
        return _status_text(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    cmd = [sys.executable, "-m", "frameproof", "index", "--out", out_dir,
           "--max-gap", str(max_gap)]
    if ocr:
        cmd.append("--ocr")
    for flag, value in (("--lang", lang), ("--subs", subs), ("--from", t_from), ("--to", t_to)):
        if value:
            cmd += [flag, value]
    cmd += ["--", target]
    # Язык вывода сервера переходит к процессу индексации, иначе `--ui-lang` терялся.
    env = dict(os.environ, PYTHONIOENCODING="utf-8", FRAMEPROOF_LANG=_ui_lang())
    with open(_log_path(out_dir), "w", encoding="utf-8") as log:
        _jobs[out_dir] = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT,
                                          stdin=subprocess.DEVNULL, env=env)
    # Ожидание асинхронное: сервер тем временем отвечает на другие вызовы.
    waited = 0.0
    limit = max(0, min(wait_seconds, 240))
    while waited < limit and _jobs[out_dir].poll() is None:
        await asyncio.sleep(0.5)
        waited += 0.5
    return _status_text(out_dir)


@server.tool()
def frameproof_status(index_folder: str) -> str:
    """Show whether the index build started by frameproof_index is finished."""
    return _status_text(os.path.abspath(os.path.expanduser(index_folder)))


@server.tool()
def frameproof_report(index_folder: str) -> str:
    """Show the coverage of an index: frames, the longest stretch with no frame, transcript."""
    from .__main__ import cmd_report

    return _mcp_hints(_run(cmd_report, out=os.path.expanduser(index_folder))[1])


@server.tool()
def frameproof_search(index_folder: str, query: str, limit: int = 20) -> str:
    """Search the speech and the screen text. Returns lines with timestamps, no images."""
    from .__main__ import cmd_search

    return _mcp_hints(_run(cmd_search, out=os.path.expanduser(index_folder), query=query,
                           limit=limit)[1])


@server.tool()
def frameproof_frames(index_folder: str, at: str | None = None, ids: str | None = None,
                      count: int = 1, exact: bool = False, sheet: bool = False,
                      t_from: str | None = None, t_to: str | None = None) -> list:
    """Give frames as images. The only tool that returns images.

    at: a moment such as "4:12"; ids: frame IDs such as "f0043,f0044";
    exact: take a frame exactly at `at`; sheet: 16 thumbnails of a part from t_from to t_to.
    Cite each frame in the answer with its tag [MM:SS / fNNNN].
    """
    from .__main__ import cmd_frames

    out_dir = os.path.expanduser(index_folder)
    code, text = _run(cmd_frames, out=out_dir, at=at, ids=ids, count=count, exact=exact,
                      sheet=sheet, t_from=t_from, t_to=t_to)
    result: list = [text]
    if code != 0:
        return result
    # Отдаем только картинки из папки индекса: путь в выводе мог прийти и из
    # заметки агента, а через MCP нельзя вынести наружу произвольный файл.
    root = os.path.realpath(out_dir) + os.sep
    seen: set[str] = set()
    for m in _IMG.finditer(text):
        path = os.path.realpath(os.path.expanduser(m.group(1).strip()))
        if path in seen or not path.startswith(root) or not os.path.isfile(path):
            continue
        seen.add(path)
        result.append(Image(path=path))
    result[0] = _mcp_hints(text)
    return result


@server.tool()
def frameproof_caption(index_folder: str, frame_id: str, text: str) -> str:
    """Save a note for a frame after you saw it. Search finds the note; it is not evidence."""
    from .__main__ import cmd_caption

    return _run(cmd_caption, out=os.path.expanduser(index_folder), frame_id=frame_id, text=text)[1]


@server.tool()
def frameproof_verify(index_folder: str, answer: str, plan: bool = False, limit: int = 8) -> str:
    """Check each [MM:SS / fNNNN] tag in an answer against the index, with no model.

    answer: the answer text itself, or a path to a file with it.
    plan: give JSON tasks for a blind reviewer instead of the report.
    """
    from .__main__ import cmd_verify

    out_dir = os.path.expanduser(index_folder)
    path = os.path.expanduser(answer)
    tmp = None
    if not (len(answer) < 1024 and "\n" not in answer and os.path.isfile(path)):
        fd, tmp = tempfile.mkstemp(suffix=".md", prefix="frameproof-answer-")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(answer)
        path = tmp
    try:
        text = _run(cmd_verify, out=out_dir, answer=path, json=False, plan=plan, limit=limit)[1]
    finally:
        if tmp:
            os.unlink(tmp)
    # Отчет CLI советует команду терминала; агенту в MCP нужен этот же инструмент.
    hint = L("Слепой второй взгляд:  ", "Blind second look:  ")
    return "\n".join(
        hint + L("frameproof_verify с plan=true и тем же ответом",
                 "frameproof_verify with plan=true and the same answer")
        if ln.startswith(hint) else ln
        for ln in text.splitlines())


def main() -> int:
    _gui_path()
    server.run()
    return 0


__all__ = ["server", "main", "__version__"]
