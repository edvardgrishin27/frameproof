#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Распознавание текста для frameproof через tesseract. Linux, macOS, Windows.

frameproof берет этот распознаватель сам, если tesseract есть в PATH, а Apple Vision
и Windows.Media.Ocr недоступны. Поставить tesseract:

    # Debian/Ubuntu:  sudo apt install tesseract-ocr tesseract-ocr-rus
    # Fedora:         sudo dnf install tesseract tesseract-langpack-rus
    # macOS:          brew install tesseract tesseract-lang
    # Windows:        https://github.com/UB-Mannheim/tesseract/wiki

Вручную, как любой внешний распознаватель:

    frameproof index video.mp4 --ocr --ocr-command "python contrib/ocr_tesseract.py"

Языки: переменная FRAMEPROOF_OCR_LANG (например `rus+eng`). Без нее берутся
установленные rus и eng; если нет ни одного, то первый установленный язык.

Договор тот же, что у остальных распознавателей: пути аргументами, ответ
строками `путь<TAB>текст`, строки текста на кадре разделены « ⏎ », как у Apple Vision.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

try:  # сообщения на языке вывода frameproof; без пакета остается английский
    from frameproof.i18n import L
except ImportError:  # pragma: no cover
    def L(ru: str, en: str) -> str:
        return en

#: Режим разметки страницы. 11 («разреженный текст») лучше читает интерфейсы, где
#: надписи разбросаны по экрану: на замере 0.69 совпавших с Apple Vision слов
#: против 0.65 у режима 3 и ниже у режима 6 («один блок текста»).
PSM = os.environ.get("FRAMEPROOF_OCR_PSM", "11")
#: Ниже этой уверенности слово отбрасывается. На тех же 7 кадрах порог 60 убрал
#: лишних слов со 129 до 30, а доля совпавших с Apple Vision слов упала с 0.69 до 0.64:
#: картинки и иконки tesseract читает как «— =e» и «№*», и поиск по ним только шумит.
MIN_CONF = float(os.environ.get("FRAMEPROOF_OCR_MIN_CONF", "60"))
TIMEOUT = 120
ПРЕДПОЧТЕНИЕ = ("rus", "eng")


def installed(binary: str | None = None) -> list[str]:
    """Установленные языки tesseract, без служебного osd."""
    binary = binary or shutil.which("tesseract")
    if not binary:
        return []
    try:
        r = subprocess.run([binary, "--list-langs"], capture_output=True, timeout=30,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return []
    # Первая строка: «List of available languages in "...":», дальше по языку в строке.
    out = (r.stdout or b"").decode("utf-8", "replace").splitlines()
    return [ln.strip() for ln in out[1:] if ln.strip() and ln.strip() != "osd"]


def languages(binary: str | None = None) -> str:
    """Строка языков для `-l`: из FRAMEPROOF_OCR_LANG или из установленных пакетов.

    Языки из переменной, которых нет среди установленных, отбрасываются с
    предупреждением. Если не осталось ни одного, выбор автоматический: иначе каждый
    кадр падал бы с «Failed loading language», и текста не было бы совсем.
    """
    есть = installed(binary)
    want = os.environ.get("FRAMEPROOF_OCR_LANG", "").strip()
    if want:
        просили = [x for x in want.replace(",", "+").split("+") if x.strip()]
        годные = [x.strip() for x in просили if x.strip() in есть] if есть else просили
        if len(годные) < len(просили):
            лишние = [x for x in просили if x not in годные]
            print("⚠ " + L(f"FRAMEPROOF_OCR_LANG: у tesseract нет языка {', '.join(лишние)}; "
                           f"установлены: {', '.join(есть) or 'ни одного'}",
                           f"FRAMEPROOF_OCR_LANG: tesseract has no language {', '.join(лишние)}; "
                           f"installed: {', '.join(есть) or 'none'}"), file=sys.stderr)
        if годные:
            return "+".join(годные)
    нужные = [x for x in ПРЕДПОЧТЕНИЕ if x in есть]
    if нужные:
        return "+".join(нужные)
    return есть[0] if есть else ""


def _одна(binary: str, язык: str, путь: str) -> tuple[str, str, str]:
    """(путь, текст, ошибка) для одной картинки."""
    # Один поток на процесс: параллелим сами, иначе OpenMP внутри tesseract
    # дерется за ядра с соседними процессами и все идет медленнее.
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    try:
        # tsv включаем параметром, а не конфигом «tsv»: конфига может не быть в tessdata
        # (модели скачаны вручную, сборки conda и Windows), и тогда tesseract молча
        # печатает обычный текст вместо таблицы.
        r = subprocess.run([binary, путь, "stdout", "-l", язык, "--psm", PSM,
                            "-c", "tessedit_create_tsv=1"],
                           capture_output=True, timeout=TIMEOUT, env=env,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return путь, "", L(f"tesseract не уложился в {TIMEOUT} с",
                           f"tesseract did not finish in {TIMEOUT} s")
    except OSError as exc:
        return путь, "", str(exc)
    if r.returncode != 0:
        # чаще всего это отсутствующий языковой пакет: говорим прямо
        return путь, "", " ".join(r.stderr.decode("utf-8", "replace").split())[:200]
    вывод = r.stdout.decode("utf-8", "replace")
    if not вывод.startswith("level\t"):
        return путь, "", L("tesseract ответил не таблицей tsv", "tesseract did not reply with a tsv table")
    return путь, _из_tsv(вывод), ""


def _из_tsv(tsv: str) -> str:
    """Текст из вывода tsv: слова с уверенностью от MIN_CONF, по строкам кадра.

    Колонки: level page_num block_num par_num line_num word_num left top width height
    conf text. Слово без единой буквы или цифры тоже отбрасывается.
    """
    строки: dict[tuple[str, str, str, str], list[str]] = {}
    for ln in tsv.splitlines()[1:]:
        c = ln.split("\t")
        if len(c) < 12 or not c[11].strip():
            continue
        try:
            conf = float(c[10])
        except ValueError:
            continue
        слово = c[11].strip()
        if conf < MIN_CONF or not any(ch.isalnum() for ch in слово):
            continue
        строки.setdefault((c[1], c[2], c[3], c[4]), []).append(слово)
    return " ⏎ ".join(" ".join(w) for w in строки.values())


def main(пути: list[str]) -> int:
    бинарь = shutil.which("tesseract")
    if not бинарь:
        print(L("tesseract не найден в PATH. Debian/Ubuntu: apt install tesseract-ocr "
                "tesseract-ocr-rus · macOS: brew install tesseract tesseract-lang",
                "tesseract is not in PATH. Debian/Ubuntu: apt install tesseract-ocr "
                "tesseract-ocr-rus · macOS: brew install tesseract tesseract-lang"),
              file=sys.stderr)
        return 2
    язык = languages(бинарь)
    if not язык:
        print(L("у tesseract не установлено ни одного языка. Debian/Ubuntu: "
                "apt install tesseract-ocr-eng tesseract-ocr-rus",
                "tesseract has no language installed. Debian/Ubuntu: "
                "apt install tesseract-ocr-eng tesseract-ocr-rus"), file=sys.stderr)
        return 2

    потоков = max(1, min(len(пути), os.cpu_count() or 2, 8))
    удач = ошибок = 0
    with ThreadPoolExecutor(max_workers=потоков) as pool:
        # map сохраняет порядок: ответ идет в том же порядке, что и пути.
        for путь, текст, ошибка in pool.map(lambda p: _одна(бинарь, язык, p), пути):
            if ошибка:
                ошибок += 1
                print(f"{путь}: {ошибка}", file=sys.stderr)
                continue
            удач += 1
            if текст:
                print(f"{путь}\t{текст}", flush=True)
    # Не прочиталась ни одна картинка: это поломка (нет языка, битый tesseract),
    # а не «на кадрах нет текста». Код 1, и frameproof покажет причину.
    return 1 if ошибок and not удач else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
