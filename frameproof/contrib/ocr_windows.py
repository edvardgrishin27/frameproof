#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Распознавание текста для frameproof на Windows, без ключей и без отдельной программы.

Использует Windows.Media.Ocr, движок, встроенный в Windows 10 и 11. Работает офлайн и
ничего не отправляет наружу. Из Python он доступен через пакеты pywinrt (`winrt-*`):
на Windows они ставятся вместе с frameproof, и frameproof берет этот распознаватель сам.
Старый пакет winsdk тоже подходит.

Вручную, как любой внешний распознаватель:

    frameproof index video.mp4 --ocr --ocr-command "python contrib/ocr_windows.py"

Язык: переменная FRAMEPROOF_OCR_LANG (например `ru` или `en-US`). Без нее берется
русский, если его пакет распознавания установлен (он читает и латиницу), иначе языки
профиля, иначе первый установленный. Пакет добавляется в Параметры, Время и язык,
Язык и регион.

Договор общий для всех внешних распознавателей: пути аргументами, ответ строками
`путь<TAB>текст`, строки текста на кадре разделены « ⏎ », как у Apple Vision.
"""

from __future__ import annotations

import asyncio
import os
import sys

try:  # сообщения на языке вывода frameproof; без пакета остается английский
    from frameproof.i18n import L
except ImportError:  # pragma: no cover
    def L(ru: str, en: str) -> str:
        return en


def _api():
    """Модули WinRT: сначала pywinrt, потом старый winsdk."""
    for root in ("winrt", "winsdk"):
        try:
            ocr = __import__(f"{root}.windows.media.ocr", fromlist=["OcrEngine"])
            glob = __import__(f"{root}.windows.globalization", fromlist=["Language"])
            img = __import__(f"{root}.windows.graphics.imaging", fromlist=["BitmapDecoder"])
            sto = __import__(f"{root}.windows.storage", fromlist=["StorageFile"])
            return ocr, glob, img, sto
        except ImportError:
            continue
    return None


def _движок(ocr, glob):
    OcrEngine, Language = ocr.OcrEngine, glob.Language
    есть = [x.language_tag for x in OcrEngine.available_recognizer_languages]
    # Движок Windows читает один язык. Берем первый из списка («ru-RU,en-US» -> ru-RU).
    want = os.environ.get("FRAMEPROOF_OCR_LANG", "").replace("+", ",").split(",")[0].strip()
    if want:
        try:
            движок = OcrEngine.try_create_from_language(Language(want))
        except Exception:  # noqa: BLE001 неправильный тег: Language() бросает исключение
            движок = None
        if движок is not None:
            return движок
        print("⚠ " + L(f"FRAMEPROOF_OCR_LANG: языка распознавания {want} в Windows нет; "
                       f"установлены: {', '.join(есть) or 'ни одного'}",
                       f"FRAMEPROOF_OCR_LANG: Windows has no recognition language {want}; "
                       f"installed: {', '.join(есть) or 'none'}"), file=sys.stderr)
    ru = next((t for t in есть if t.lower().startswith("ru")), None)
    if ru:
        return OcrEngine.try_create_from_language(Language(ru))
    движок = OcrEngine.try_create_from_user_profile_languages()
    if движок is None and есть:
        движок = OcrEngine.try_create_from_language(Language(есть[0]))
    return движок


async def _картинка(img, sto, путь: str, предел: int):
    файл = await sto.StorageFile.get_file_from_path_async(os.path.abspath(путь))
    поток = await файл.open_async(sto.FileAccessMode.READ)
    try:
        декодер = await img.BitmapDecoder.create_async(поток)
        w, h = декодер.pixel_width, декодер.pixel_height
        if max(w, h) <= предел:
            return await декодер.get_software_bitmap_async()
        # Движок не берет картинки больше MaxImageDimension: уменьшаем с сохранением сторон.
        k = предел / max(w, h)
        t = img.BitmapTransform()
        t.scaled_width, t.scaled_height = max(1, int(w * k)), max(1, int(h * k))
        t.interpolation_mode = img.BitmapInterpolationMode.FANT
        аргументы = (img.BitmapPixelFormat.BGRA8, img.BitmapAlphaMode.PREMULTIPLIED, t,
                     img.ExifOrientationMode.IGNORE_EXIF_ORIENTATION,
                     img.ColorManagementMode.DO_NOT_COLOR_MANAGE)
        # pywinrt 4.x: перегрузка с пятью аргументами у get_software_bitmap_async.
        # pywinrt 3.x (Python 3.10): только get_software_bitmap_transformed_async; в 4.x
        # это имя устарело и печатает предупреждение, поэтому оно второе.
        try:
            операция = декодер.get_software_bitmap_async(*аргументы)
        except TypeError:
            операция = декодер.get_software_bitmap_transformed_async(*аргументы)
        return await операция
    finally:
        поток.close()


async def _все(пути: list[str]) -> int:
    api = _api()
    if api is None:
        print(L("нет пакетов pywinrt: pip install -U frameproof (на Windows они ставятся "
                "вместе с ним)",
                "the pywinrt packages are missing: pip install -U frameproof (on Windows they "
                "are installed with it)"), file=sys.stderr)
        return 2
    ocr, glob, img, sto = api
    движок = _движок(ocr, glob)
    if движок is None:
        print(L("Windows.Media.Ocr недоступен: не установлено ни одного языка "
                "распознавания. Параметры, Время и язык, Язык и регион",
                "Windows.Media.Ocr is not available: no recognition language is installed. "
                "Settings, Time & language, Language & region"), file=sys.stderr)
        return 3
    предел = ocr.OcrEngine.max_image_dimension
    удач = ошибок = 0
    for путь in пути:
        try:
            картинка = await _картинка(img, sto, путь, предел)
            результат = await движок.recognize_async(картинка)
        except Exception as e:  # noqa: BLE001 один битый кадр не должен ронять прогон
            ошибок += 1
            print(f"{путь}: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        удач += 1
        строки = [" ".join(line.text.split()) for line in результат.lines]
        текст = " ⏎ ".join(x for x in строки if x)
        if текст:
            print(f"{путь}\t{текст}", flush=True)
    return 1 if ошибок and not удач else 0


def main(пути: list[str]) -> int:
    if not пути:
        return 0
    return asyncio.run(_все(пути))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
