"""OCR кадров через Apple Vision — офлайн, без установки, с русским языком.

Роль OCR здесь узкая и осознанная: он решает, КАКИЕ кадры показать модели, и делает
экран грепаемым. ЧТО именно написано — читает глазами сама модель.

Почему так, а не «OCR точнее для команд». На проверке Apple Vision прочитал три строки
терминала из четырёх байт-в-байт, включая смешанную русско-английскую, но `[main 7f3a9c1]`
превратил в `Imain 7f3a9c1]` — спутал квадратную скобку с заглавной I. В коде пунктуация
несёт смысл, поэтому дословно снимать команды с OCR нельзя.

Зато два других выигрыша реальные: вопрос «в какой момент появилась команда npm install»
решается грепом без единой картинки, и кадры без текста можно вообще не предлагать модели.

Движок выбирается сам (`engine()`): на macOS это Apple Vision через swiftc (идет с Xcode
Command Line Tools), на Windows встроенный в систему Windows.Media.Ocr через пакеты
pywinrt (ставятся вместе с frameproof только на Windows), на Linux и везде, где первых двух
нет, tesseract, если он установлен. Нет ни одного: инструмент работает и без OCR.

Чужой распознаватель подключается через `--ocr-command`: программа получает пути к
картинкам аргументами и отвечает строками `путь<TAB>текст`. Это тот же договор, по
которому работает свифтовый бинарник внутри, — не новый интерфейс, а вынесенный наружу
существующий. Так закрывается Windows с её встроенным офлайновым Windows.Media.Ocr,
которому не нужны ни ключи, ни установка, и любой другой движок под рукой.
"""

from __future__ import annotations

from .i18n import L, lang
import importlib.util
import locale
import re
import os
import shlex
import shutil
import hashlib
import subprocess
import sys
import tempfile

_SWIFT_SRC = r"""
import Foundation
import Vision
import AppKit

let env = ProcessInfo.processInfo.environment
let ru = (env["FRAMEPROOF_LANG"] ?? "") == "ru"
func warn(_ s: String) { FileHandle.standardError.write((s + "\n").data(using: .utf8)!) }

let args = CommandLine.arguments.dropFirst()
// Языки: FRAMEPROOF_OCR_LANG в виде BCP-47 через запятую (например zh-Hans,en-US),
// иначе русский и английский.
var langs = ["ru-RU", "en-US"]
var userSet = false
if let v = env["FRAMEPROOF_OCR_LANG"], !v.isEmpty {
    let parts = v.split(whereSeparator: { $0 == "," || $0 == "+" })
        .map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    if !parts.isEmpty { langs = parts; userSet = true }
}
// Язык, которого Vision не знает, отбрасываем: иначе каждый кадр молча вернет пустоту.
if #available(macOS 12.0, *) {
    let probe = VNRecognizeTextRequest()
    probe.recognitionLevel = .accurate
    if let supported = try? probe.supportedRecognitionLanguages() {
        let ok = langs.filter { supported.contains($0) }
        if userSet && ok.count < langs.count {
            let bad = langs.filter { !supported.contains($0) }.joined(separator: ", ")
            warn(ru ? "⚠ FRAMEPROOF_OCR_LANG: Apple Vision не знает язык \(bad)"
                    : "⚠ FRAMEPROOF_OCR_LANG: Apple Vision does not support \(bad)")
        }
        langs = ok.isEmpty ? supported.filter { $0 == "ru-RU" || $0 == "en-US" } : ok
    }
}
var good = 0
var failed = 0
for path in args {
    guard let img = NSImage(contentsOfFile: path),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        failed += 1
        warn(ru ? "\(path): картинка не открылась" : "\(path): cannot open the image")
        continue
    }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    // Критично для кода: иначе языковая модель «исправит» команды и
    // идентификаторы в обычные слова.
    req.usesLanguageCorrection = false
    if !langs.isEmpty { req.recognitionLanguages = langs }
    let handler = VNImageRequestHandler(cgImage: cg, options: [:])
    do {
        try handler.perform([req])
    } catch {
        failed += 1
        warn("\(path): \(error.localizedDescription)")
        continue
    }
    good += 1
    let lines = (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    let text = lines.joined(separator: " ⏎ ").replacingOccurrences(of: "\t", with: " ")
    print("\(path)\t\(text)")
}
// Не прочитался ни один кадр: это поломка, а не «на кадрах нет текста».
exit(failed > 0 && good == 0 ? 1 : 0)
"""

_BIN_NAME = "frameproof_ocr"

#: Сколько ждать одну партию распознавания, секунды. Без потолка зависший
#: распознаватель вешал весь index навсегда.
OCR_TIMEOUT = 600


def binary_cache_dir() -> str:
    """Общая папка для собранного распознавателя — одна на все индексы.

    Раньше бинарь собирался заново в каждой папке индекса: лишние 10–20 секунд
    swiftc на каждом новом ролике.
    """
    base = os.environ.get("FRAMEPROOF_HOME") or os.path.join(os.path.expanduser("~"), ".frameproof")
    return os.path.join(base, ".cache")


#: Встроенные распознаватели из contrib/: запускаются тем же Python, что и frameproof.
_CONTRIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "contrib")

ENGINE_NAMES = {
    "vision": "Apple Vision",
    "windows": "Windows.Media.Ocr",
    "tesseract": "tesseract",
    "command": "--ocr-command",
}


def _winrt_ok() -> bool:
    """Есть ли проекция Windows.Media.Ocr (pywinrt; старый winsdk тоже подходит)."""
    if not sys.platform.startswith("win"):
        return False
    for mod in ("winrt.windows.media.ocr", "winsdk.windows.media.ocr"):
        try:
            if importlib.util.find_spec(mod) is not None:
                return True
        except (ImportError, ValueError):
            continue
    return False


def engine(command: str | None = None) -> str | None:
    """Какой распознаватель сработает: vision, windows, tesseract, command или None."""
    if command:
        parts = split_command(command)
        return "command" if parts and shutil.which(parts[0]) else None
    # swiftc бывает и на Linux, но Vision есть только в macOS.
    if sys.platform == "darwin" and shutil.which("swiftc"):
        return "vision"
    if _winrt_ok():
        return "windows"
    if shutil.which("tesseract"):
        return "tesseract"
    return None


def available(command: str | None = None) -> bool:
    return engine(command) is not None


def ocr_width(name: str | None, source_width: int) -> int:
    """Ширина копии кадра для распознавания.

    Vision и Windows.Media.Ocr читают мелкий текст с исходного разрешения. Tesseract
    нет: на замере по 7 кадрам скринкаста увеличение 1280 до 2560 подняло долю слов,
    совпавших с Apple Vision, с 0.55 до 0.69. Поэтому для него кадр не уже 2560.
    """
    if name == "tesseract":
        return max(source_width, 2560)
    return source_width


#: Один язык в трех записях: Apple Vision и Windows берут BCP-47, tesseract свои коды.
#: Так FRAMEPROOF_OCR_LANG можно писать в любой из них, и он подойдет любому движку.
_LANGS = [
    ("ru-RU", "rus", ("ru",)),
    ("en-US", "eng", ("en",)),
    ("zh-Hans", "chi_sim", ("zh", "zh-hans", "zh-cn", "zh-sg")),
    ("zh-Hant", "chi_tra", ("zh-hant", "zh-tw", "zh-hk")),
    ("es-ES", "spa", ("es",)),
    ("de-DE", "deu", ("de",)),
    ("fr-FR", "fra", ("fr",)),
    ("it-IT", "ita", ("it",)),
    ("pt-BR", "por", ("pt",)),
    ("uk-UA", "ukr", ("uk",)),
    ("ja-JP", "jpn", ("ja",)),
    ("ko-KR", "kor", ("ko",)),
]


def lang_for(name: str | None, value: str) -> str:
    """FRAMEPROOF_OCR_LANG в формате движка: `ru,en` -> `rus+eng` для tesseract,
    `rus+eng` -> `ru-RU,en-US` для Vision и Windows.

    Сначала точное совпадение (полный тег, код tesseract, известный синоним), и только
    потом основной подтег: иначе `zh-Hant` попадал бы в строку `zh-Hans`. Тег с регионом
    для Vision и Windows остается как написан (`en-GB` не становится `en-US`). Незнакомый
    код идет как есть: движок сам проверит, установлен ли он, и скажет об этом.
    """
    out: list[str] = []
    for tok in [t for t in re.split(r"[,+\s]+", value.strip()) if t]:
        low = tok.lower().replace("_", "-")
        row = next((r for r in _LANGS
                    if low in (r[0].lower(), r[1].replace("_", "-"), *r[2])), None)
        if row is None and "-" in low:
            if name != "tesseract":
                item = tok
                if item not in out:
                    out.append(item)
                continue
            parts = low.split("-")
            # zh-Hant-TW, zh-MO: традиционное письмо по подтегу письма или региону.
            if parts[0] == "zh" and ("hant" in parts or {"tw", "hk", "mo"} & set(parts[1:])):
                row = next(r for r in _LANGS if r[1] == "chi_tra")
            else:
                row = next((r for r in _LANGS if parts[0] in r[2]), None)
        item = (row[1] if name == "tesseract" else row[0]) if row else tok
        if item not in out:
            out.append(item)
    return ("+" if name == "tesseract" else ",").join(out)


def contrib_module(name: str):
    """Загрузить распознаватель из contrib/ как модуль: он лежит в пакете файлом."""
    spec = importlib.util.spec_from_file_location(f"frameproof_contrib_{name}",
                                                  os.path.join(_CONTRIB, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _argv(name: str, command: str | None, cache_dir: str,
          errors: list[str] | None) -> list[str] | None:
    if name == "command":
        return split_command(command or "")
    if name == "vision":
        return [binary] if (binary := _build(cache_dir, errors)) else None
    script = {"windows": "ocr_windows.py", "tesseract": "ocr_tesseract.py"}[name]
    return [sys.executable, os.path.join(_CONTRIB, script)]


def _chain(command: str | None) -> list[str]:
    """Движки по очереди: основной, потом tesseract, если основной не сработал.

    Swiftc сломан или в Windows нет ни одного языка распознавания: тогда текст все равно
    прочитается, если стоит tesseract. Свой `--ocr-command` не подменяем ничем.
    """
    first = engine(command)
    if first is None:
        return []
    chain = [first]
    if first in ("vision", "windows") and shutil.which("tesseract"):
        chain.append("tesseract")
    return chain


def split_command(command: str) -> list[str]:
    """Разбор командной строки, не съедающий пути Windows.

    `shlex.split` по умолчанию работает в posix-режиме, где обратная косая — это
    экранирование. Поэтому `-File D:\\tools\\ocr.ps1` молча превращается в
    `D:toolsocr.ps1`: ошибки нет, просто файл не находится. На Windows берём
    posix=False, который косые сохраняет, и снимаем кавычки сами — в этом режиме
    shlex оставляет их приклеенными к токену.
    """
    if os.name != "nt":
        return shlex.split(command)
    out = []
    for tok in shlex.split(command, posix=False):
        if len(tok) > 1 and tok[0] == tok[-1] and tok[0] in "\"'":
            tok = tok[1:-1]
        out.append(tok)
    return out


def _decode(raw: bytes) -> str:
    """UTF-8, а при неудаче — системная кодировка.

    `subprocess` с `text=True` на Windows декодирует системной ANSI, поэтому
    распознаватель, отвечающий в UTF-8, молча превращался в кашу. Договор теперь
    UTF-8, но ANSI-ответ тоже принимается: ломать тех, кто уже подстроился, незачем.
    """
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode(locale.getpreferredencoding(False), errors="replace")


def _build(cache_dir: str, errors: list[str] | None = None) -> str | None:
    if sys.platform != "darwin" or not shutil.which("swiftc"):
        return None
    os.makedirs(cache_dir, exist_ok=True)
    # Имя с отпечатком исходника: новая версия распознавателя не возьмёт старый бинарь.
    tag = hashlib.sha256(_SWIFT_SRC.encode("utf-8")).hexdigest()[:8]
    binary = os.path.join(cache_dir, f"{_BIN_NAME}-{tag}")
    if os.path.exists(binary):
        return binary
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "ocr.swift")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(_SWIFT_SRC)
        # Собираем во временный файл и переносим целиком: бинарь общий на все
        # индексы, и параллельный index не должен запустить недособранный файл.
        tmp_bin = os.path.join(tmp, _BIN_NAME)
        proc = subprocess.run(
            ["swiftc", "-O", "-o", tmp_bin, src],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )
        if proc.returncode == 0 and os.path.exists(tmp_bin):
            shutil.copy2(tmp_bin, binary + ".part")
            os.replace(binary + ".part", binary)
        if proc.returncode != 0 or not os.path.exists(binary):
            if errors is not None:
                errors.append(L("swiftc не собрал распознаватель: ", "swiftc did not build the recognizer: ")
                              + (proc.stderr or "").strip()[-300:])
            return None
    return binary


def recognize(paths: list[str], *, cache_dir: str, command: str | None = None,
              errors: list[str] | None = None) -> dict[str, str]:
    """Путь к кадру -> распознанный текст. Пустой словарь, если OCR недоступен."""
    if not paths:
        return {}
    chain = _chain(command)
    for n, name in enumerate(chain):
        mine: list[str] = []
        warns: list[str] = []
        got = _recognize_with(name, paths, cache_dir=cache_dir, command=command, errors=mine,
                              warnings=warns)
        # Пустой ответ без ошибок значит «текста на кадрах нет»: второй движок не нужен.
        # Предупреждение (язык не найден) тоже не повод: движок работал.
        if got or not mine or n == len(chain) - 1:
            if errors is not None:
                errors.extend(warns + mine)
            return got
        # Следующий движок в цепочке: ошибки этого показываем, только если и он не смог.
        if errors is not None and mine:
            errors.extend(f"{ENGINE_NAMES[name]}: {e}" for e in mine[:1])
    return {}


def _recognize_with(name: str, paths: list[str], *, cache_dir: str, command: str | None,
                    errors: list[str], warnings: list[str]) -> dict[str, str]:
    argv = _argv(name, command, cache_dir, errors)
    if not argv:
        return {}
    # Встроенные распознаватели пишут сообщения на языке frameproof и в UTF-8.
    env = dict(os.environ, FRAMEPROOF_LANG=lang(), PYTHONIOENCODING="utf-8")
    if name != "command" and os.environ.get("FRAMEPROOF_OCR_LANG"):
        env["FRAMEPROOF_OCR_LANG"] = lang_for(name, os.environ["FRAMEPROOF_OCR_LANG"])

    out: dict[str, str] = {}
    # Партиями, чтобы не упереться в лимит длины командной строки.
    for i in range(0, len(paths), 60):
        chunk = paths[i : i + 60]
        # Без text=True: декодируем сами, иначе на Windows ответ читается системной
        # ANSI и UTF-8 молча превращается в кашу.
        try:
            proc = subprocess.run([*argv, *chunk], capture_output=True, timeout=OCR_TIMEOUT,
                                  stdin=subprocess.DEVNULL, env=env)
        except subprocess.TimeoutExpired:
            errors.append(L(f"партия из {len(chunk)} кадров не уложилась в {OCR_TIMEOUT} с",
                            f"a batch of {len(chunk)} frames took more than {OCR_TIMEOUT} s"))
            continue
        except OSError as exc:
            errors.append(L(f"не запустился: {exc}", f"did not start: {exc}"))
            continue
        if proc.returncode != 0:
            # Раньше партия молча пропускалась, и 60 кадров оставались без текста.
            tail = _decode(proc.stderr or b"").strip()[-300:]
            errors.append(L(f"партия из {len(chunk)} кадров: код {proc.returncode}",
                            f"a batch of {len(chunk)} frames: exit code {proc.returncode}")
                          + (f", {tail}" if tail else ""))
            continue
        for line in _decode(proc.stdout).splitlines():
            path, _, text = line.partition("\t")
            if path:
                out[path] = text.strip()
        # Код 0, но часть кадров не прочиталась: распознаватель пишет их в stderr.
        # Свой распознаватель вправе писать в stderr что угодно (загрузка модели,
        # прогресс): при коде 0 его stderr не читаем.
        if name == "command":
            continue
        # Встроенные пишут «⚠ ...» для предупреждений и «<путь>: <причина>» для кадра,
        # который не прочитался. Остальные строки не считаем.
        lines = [ln.strip() for ln in _decode(proc.stderr or b"").splitlines() if ln.strip()]
        for w in dict.fromkeys(ln.lstrip("⚠ ") for ln in lines if ln.startswith("⚠")):
            if w not in warnings:
                warnings.append(w)
        bad = [ln for ln in lines if any(ln.startswith(p + ":") for p in chunk)]
        if bad:
            errors.append(L(f"не прочиталось кадров: {len(bad)}, например: ",
                            f"frames not read: {len(bad)}, for example: ") + bad[-1][-200:])
    return out


def annotate_index(
    out_dir: str, *, images: list[str] | None = None, command: str | None = None
) -> int:
    """Дописывает OCR-слой в frames.jsonl и пересобирает поиск. Возвращает число кадров с текстом.

    `images` — на чём распознавать, по одному пути на строку индекса. По умолчанию это
    сами кадры индекса, но кадры индекса ужаты до ширины показа (1280 — это про цену
    токенов), и мелкий интерфейс на них не читается. Замер по отзыву с Windows: один и
    тот же кадр со страницей GitHub при 1280 дал одно слово, при 2560 — имена файлов и
    строки коммитов. Поэтому распознавать правильно по отдельной, более крупной копии,
    а показывать по-прежнему лёгкую.
    """
    import json

    from .index import build_search

    frames_file = os.path.join(out_dir, "frames.jsonl")
    if not os.path.exists(frames_file):
        return 0

    rows = [json.loads(line) for line in open(frames_file, encoding="utf-8")]
    targets = images or [os.path.join(out_dir, r["path"]) for r in rows]
    if len(targets) != len(rows):
        targets = [os.path.join(out_dir, r["path"]) for r in rows]
    errors: list[str] = []
    texts = recognize(targets, cache_dir=binary_cache_dir(), command=command, errors=errors)
    if errors:
        print(L("⚠ распознавание текста: ", "⚠ text recognition: ") + "; ".join(errors[:3])
              + (L(f" и еще {len(errors) - 3}", f" and {len(errors) - 3} more") if len(errors) > 3 else ""),
              file=sys.stderr)
    if not texts:
        return 0

    hits = 0
    for r, p in zip(rows, targets):
        text = texts.get(p, "")
        r["ocr"] = text or None
        if text:
            hits += 1
    with open(frames_file, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    build_search(out_dir)
    return hits
