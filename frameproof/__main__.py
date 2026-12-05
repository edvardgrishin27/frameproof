"""CLI.

Три команды разделены НАМЕРЕННО, и это не вкусовщина:

  index   строит индекс, печатает покрытие — ни одной картинки
  search  ищет по речи и по тексту с экрана — ни одной картинки
  frames  отдаёт изображения — единственная команда, которая это делает

Если бы поиск мог вернуть картинки, вся экономия исчезала бы на первом же запросе:
агент звал бы «поиск» и получал бы гигабайты пикселей вместо строчек текста.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .i18n import L, count
from .util import display_path, parse_tc, plural, tc_short


def _чинить_вывод() -> None:
    """Разрешить консоли печатать то, что мы пишем.

    Отзыв с Windows: `doctor` падал первой же строкой, потому что консоль там
    по умолчанию cp1251, а в таблице стоит «✓». Падала не одна команда, а все:
    кириллица в справке ложится туда же. Лечилось это снаружи, переменной
    PYTHONIOENCODING, но знать о ней человек не обязан.

    `errors="replace"` оставлен намеренно: если кодировку сменить не дали
    (перенаправление в файл, чужая обёртка), лучше показать таблицу с потерянным
    символом, чем не показать ничего.
    """
    for поток in (sys.stdout, sys.stderr):
        try:
            поток.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass  # не текстовый поток или перенаправление: печатаем как есть


_чинить_вывод()


from .pipeline import (  # noqa: F401 — команда index и то, что тесты зовут по старому адресу
    DECODE_SLACK,
    _extract_audio,
    _local_transcript,
    _nonempty,
    _source_stamp,
    _window,
    _work_dir,
    _похоже_на_ссылку,
    cmd_index,
)


def cmd_search(args: argparse.Namespace) -> int:
    from .index import gaps_near_hits, load_index, search_with_total

    out_dir = args.out
    if not os.path.exists(os.path.join(out_dir, "index.json")):
        print(L(f"нет индекса в {display_path(out_dir)}. Сначала: frameproof index <url|файл>",
                f"no index in {display_path(out_dir)}. First run: frameproof index <url|file>"), file=sys.stderr)
        return 2
    hits, total = search_with_total(out_dir, args.query, limit=args.limit)
    if not hits:
        print(L(f"не найдено: {args.query!r}", f"not found: {args.query!r}"))
        idx = load_index(out_dir)
        if not idx["transcript"]["segment_count"]:
            print(L("(транскрипта в индексе нет, искать пока не по чему)",
                    "(the index has no transcript, so there is nothing to search yet)"))
        return 1
    for h in hits:
        line = h.line()
        print(line if len(line) <= 200 else line[:197] + "...")
    print()
    if total > len(hits):
        # Выдача идёт по времени: обрезанный хвост — это поздние моменты ролика.
        # Без этой строки агент решал, что тема звучит только в начале.
        print(L(f"показано {len(hits)} из {total} "
                f"{plural(total, 'совпадения', 'совпадений', 'совпадений')}, первые по времени. "
                f"Остальные: --limit {total}. Ни одной картинки не загружено.",
                f"showing {len(hits)} of {total} matches, earliest first. "
                f"For all: --limit {total}. No images were loaded."))
    else:
        print(L(f"{len(hits)} {plural(len(hits), 'совпадение', 'совпадения', 'совпадений')}. "
                "Ни одной картинки не загружено.",
                f"{count(len(hits), ('', '', ''), ('match', 'matches'))}. No images were loaded."))

    # Оговорка к ответу, а не общая статистика: где искать было НЕ ПО ЧЕМУ.
    # Без неё человек отвечает уверенно, не зная, что рядом с найденным
    # лежит участок без кадров, и там тот же разговор мог продолжиться.
    дыры = gaps_near_hits(load_index(out_dir), hits)
    if дыры["near"]:
        сколько = len(дыры["near"])
        слово = plural(сколько, "участок", "участка", "участков")
        print(L(f"\n⚠ рядом с найденным {сколько} {слово} без кадров: ",
                f"\n⚠ near the matches: {count(сколько, ('', '', ''), ('stretch', 'stretches'))} with no frame: ")
              + ", ".join(g["tc"] for g in дыры["near"][:4])
              + (L(f" и еще {сколько - 4}", f" and {сколько - 4} more") if сколько > 4 else ""))
        print(L("  Ответ мог быть и там. Проверьте: frameproof report --out ",
                "  The answer can also be there. Check: frameproof report --out ") + display_path(out_dir))
    elif дыры["all"]:
        всего = len(дыры["all"])
        print(L(f"\nВсего в записи {всего} "
                f"{plural(всего, 'участок', 'участка', 'участков')} без кадров, "
                "но ближе трех минут к находкам их нет.",
                f"\nThe recording has {count(всего, ('', '', ''), ('stretch', 'stretches'))} with no frame, "
                "but none is within three minutes of the matches."))

    print(L("Посмотреть момент: ", "To see a moment: ")
          + f"frameproof frames --at {tc_short(hits[0].t)} --out {display_path(out_dir)}")
    return 0


def cmd_frames(args: argparse.Namespace) -> int:
    from .index import frames_by_ids, frames_near, load_index

    out_dir = args.out
    if not out_dir or not os.path.exists(os.path.join(out_dir, "index.json")):
        print(L("нужен --out с готовым индексом", "--out must point to an existing index"), file=sys.stderr)
        return 2
    idx = load_index(out_dir)

    if args.sheet:
        return _frames_sheet(args, out_dir, idx)
    if args.exact:
        if not args.at:
            print(L("--exact работает вместе с --at: frames --at 4:12 --exact",
                    "--exact needs --at: frames --at 4:12 --exact"), file=sys.stderr)
            return 2
        from .serve import exact_frame

        row, fresh = exact_frame(out_dir, parse_tc(args.at))
        if fresh:
            print(L(f"снят новый кадр {row['id']} ровно в {tc_short(row['t'])}: "
                    "текста OCR у него нет, в поиск он не попал",
                    f"took a new frame {row['id']} exactly at {tc_short(row['t'])}: "
                    "it has no OCR text and is not in the search index"), file=sys.stderr)
        rows = [row]
    elif args.ids:
        rows = frames_by_ids(out_dir, [s.strip() for s in args.ids.split(",")])
    elif args.at:
        t = parse_tc(args.at)
        window = idx.get("window")
        if window and not window["from"] <= t <= window["to"]:
            print(L(f"⚠ {tc_short(t)} вне окна индекса {tc_short(window['from'])}–"
                    f"{tc_short(window['to'])}: ближайший кадр стоит на краю окна. "
                    "Кадр ровно в момент: --exact",
                    f"⚠ {tc_short(t)} is outside the index window {tc_short(window['from'])}–"
                    f"{tc_short(window['to'])}: the nearest frame is at the edge of the window. "
                    "For a frame at that exact moment: --exact"), file=sys.stderr)
        rows = frames_near(out_dir, t, count=args.count)
    else:
        print(L("укажите --at 4:12, --ids f0043 или --sheet", "give --at 4:12, --ids f0043 or --sheet"),
              file=sys.stderr)
        return 2

    if not rows:
        print(L("кадров не нашлось", "no frames found"))
        return 1

    _log_served(out_dir, rows)
    cov = idx["coverage"]
    for r in rows:
        inside = [g for g in cov["gaps"] if g["from"] <= r["t"] <= g["to"]]
        mark = L("  ⚠ участок без кадра рядом", "  ⚠ a stretch with no frame is near") if inside else ""
        print(f"[{tc_short(r['t'])} / {r['id']}] {display_path(os.path.join(out_dir, r['path']))}"
              f"  ({r['est_tokens']} {L('токенов', 'tokens')}){mark}")
        if r.get("caption"):
            print(L("    заметка агента: ", "    agent note: ") + r["caption"])
    total = sum(r["est_tokens"] for r in rows)
    print()
    print(L(f"{len(rows)} {plural(len(rows), 'кадр', 'кадра', 'кадров')}, "
            f"примерно {total} {plural(total, 'визуальный токен', 'визуальных токена', 'визуальных токенов')}.",
            f"{count(len(rows), ('', '', ''), ('frame', 'frames'))}, approximately {total} visual tokens."))
    print(L("Показывай их модели и цитируй меткой [MM:SS / fNNNN].",
            "Show them to the model and cite them with the tag [MM:SS / fNNNN]."))
    return 0


def _frames_sheet(args: argparse.Namespace, out_dir: str, idx: dict) -> int:
    """Обзорный лист отрезка: 16 миниатюр по цене одного кадра."""
    from .serve import sheet

    duration = float(idx["video"]["duration_sec"])
    t_from = parse_tc(args.t_from) if args.t_from else 0.0
    t_to = parse_tc(args.t_to) if args.t_to else duration
    path, rows, tokens = sheet(out_dir, t_from, t_to)
    _log_served(out_dir, rows, via="sheet")
    print(L(f"обзор {tc_short(t_from)}–{tc_short(t_to)}: {display_path(path)}  ({tokens} токенов)",
            f"overview {tc_short(t_from)}–{tc_short(t_to)}: {display_path(path)}  ({tokens} tokens)"))
    print(L("ячейки слева направо, сверху вниз:", "cells from left to right, top to bottom:"))
    for n, r in enumerate(rows, 1):
        print(f"  {n:>2}. [{tc_short(r['t'])} / {r['id']}]")
    print()
    print(L("Миниатюра нужна, чтобы выбрать момент, а не чтобы читать текст. "
            "Мелкий текст смотри на полном кадре: frameproof frames --ids <id> --out ",
            "Use the thumbnails to select a moment, not to read text. "
            "For small text, open the full frame: frameproof frames --ids <id> --out ") + display_path(out_dir))
    return 0


def cmd_caption(args: argparse.Namespace) -> int:
    """Заметка агента к кадру: что на нём, после того как кадр посмотрели."""
    from .index import build_search, set_caption

    if not os.path.exists(os.path.join(args.out, "index.json")):
        print(L(f"нет индекса в {display_path(args.out)}", f"no index in {display_path(args.out)}"), file=sys.stderr)
        return 2
    if not set_caption(args.out, args.frame_id, args.text.strip()):
        print(L(f"кадра {args.frame_id} в индексе нет", f"there is no frame {args.frame_id} in the index"),
              file=sys.stderr)
        return 1
    build_search(args.out)
    print(L(f"заметка к {args.frame_id} записана, теперь она находится поиском "
            "(с пометкой «заметка агента», это не доказательство)",
            f"the note for {args.frame_id} is saved and search now finds it "
            "(marked \"agent note\": it is not evidence)"))
    return 0


def _log_served(out_dir: str, rows: list[dict], *, via: str = "frames") -> None:
    """Журнал выданных кадров.

    Нужен ровно для одной проверки: утверждение о кадре, который агенту ни разу не
    выдавали, — это утверждение, сделанное не глядя. Поймать это можно только зная,
    что именно инструмент отдал.
    """
    import time

    try:
        with open(os.path.join(out_dir, "served.jsonl"), "a", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(
                    {"id": r["id"], "t": r["t"], "at": round(time.time(), 3), "via": via},
                    ensure_ascii=False,
                ) + "\n")
    except OSError:
        pass          # журнал — вспомогательный; его отсутствие не должно ломать выдачу


def cmd_verify(args: argparse.Namespace) -> int:
    from .verify import audit, plan_second_look, render

    out_dir = args.out
    if not os.path.exists(os.path.join(out_dir, "index.json")):
        print(L(f"нет индекса в {out_dir}", f"no index in {out_dir}"), file=sys.stderr)
        return 2
    if not os.path.exists(args.answer):
        print(L(f"нет файла с разбором: {args.answer}", f"no answer file: {args.answer}"), file=sys.stderr)
        return 2
    with open(args.answer, encoding="utf-8") as fh:
        answer = fh.read()

    claims = audit(answer, out_dir)

    if args.plan:
        tasks = plan_second_look(claims, out_dir, limit=args.limit)
        print(json.dumps(tasks, ensure_ascii=False, indent=2))
        eligible = sum(1 for c in claims if c.needs_second_look)
        if eligible > len(tasks):
            print(L(f"в план вошло {len(tasks)} из {eligible}, пропущено {eligible - len(tasks)}: "
                    f"сначала взяты сомнительные. Поднять потолок: --limit {eligible}",
                    f"the plan has {len(tasks)} of {eligible}, {eligible - len(tasks)} left out: "
                    f"doubtful claims come first. To raise the limit: --limit {eligible}"),
                  file=sys.stderr)
        return 0

    if args.json:
        print(json.dumps(
            [
                {
                    "n": c.n, "text": c.text,
                    "t": c.t if c.has_time else None, "untagged": c.untagged,
                    "tc_raw": c.tc_raw, "frame_id": c.frame_id,
                    "severity": c.severity, "needs_second_look": c.needs_second_look,
                    "findings": [
                        {"code": f.code, "severity": f.severity, "detail": f.detail}
                        for f in c.findings
                    ],
                }
                for c in claims
            ],
            ensure_ascii=False, indent=2,
        ))
        return 0

    print(render(claims, index_dir=out_dir))
    if any(c.severity == "FAIL" for c in claims):
        return 1
    # Разбор про экран без единой метки непроверяем целиком — это не «чисто».
    return 1 if claims and all(c.untagged for c in claims) else 0


def cmd_report(args: argparse.Namespace) -> int:
    from .index import load_index

    out_dir = args.out
    if not os.path.exists(os.path.join(out_dir, "index.json")):
        print(L(f"нет индекса в {display_path(out_dir)}. Сначала: frameproof index <url|файл>",
                f"no index in {display_path(out_dir)}. First run: frameproof index <url|file>"),
              file=sys.stderr)
        return 2
    idx = load_index(out_dir)
    cov = idx["coverage"]
    v, f = idx["video"], idx["frames"]
    print(L("ВИДЕО: ", "VIDEO: ") + v["title"][:70])
    print(f"  {tc_short(v['duration_sec'])}, {v['width']}x{v['height']}, {v['fps']} {L('к/с', 'fps')}")
    print(L(f"КАДРЫ: {f['count']}  (переходы {f['caught_changes']}, страховка {f['safety_fills']})",
            f"FRAMES: {f['count']}  (changes {f['caught_changes']}, safety fills {f['safety_fills']})"))
    print(f"  {f['est_tokens_per_frame']} {L('токенов на кадр', 'tokens per frame')}")
    if cov["complete"]:
        print(L(f"ПОКРЫТИЕ: полное, самый длинный участок без кадра {cov['actual_max_gap_sec']:.1f} с "
                f"(правило: не длиннее {cov['max_gap_target_sec']:.0f} с)",
                f"COVERAGE: full, longest stretch with no frame {cov['actual_max_gap_sec']:.1f} s "
                f"(rule: at most {cov['max_gap_target_sec']:.0f} s)"))
    else:
        print(L(f"ПОКРЫТИЕ: {cov['ratio'] * 100:.0f} % времени, участки без кадра:",
                f"COVERAGE: {cov['ratio'] * 100:.0f} % of the time, stretches with no frame:"))
        for g in cov["gaps"]:
            print(f"    {g['tc']}   " + L("НЕ утверждай, что было на экране здесь",
                                         "do NOT claim what was on the screen here"))
    t = idx["transcript"]
    print(L(f"ТРАНСКРИПТ: {t['segment_count']} "
            f"{plural(t['segment_count'], 'реплика', 'реплики', 'реплик')}, "
            f"источник {t['source']}, язык {t['language']}",
            f"TRANSCRIPT: {count(t['segment_count'], ('', '', ''), ('segment', 'segments'))}, "
            f"source {t['source']}, language {t['language']}"))
    return 0


def _tess_langs() -> str:
    from .ocr import contrib_module, lang_for

    # Как при распознавании: FRAMEPROOF_OCR_LANG сначала переводится в коды tesseract.
    want = os.environ.get("FRAMEPROOF_OCR_LANG")
    if want:
        os.environ["FRAMEPROOF_OCR_LANG"] = lang_for("tesseract", want)
    try:
        return contrib_module("ocr_tesseract").languages() or "?"
    finally:
        if want:
            os.environ["FRAMEPROOF_OCR_LANG"] = want


def cmd_doctor(_: argparse.Namespace) -> int:
    import shutil

    print(f"frameproof {__version__}")
    ok = True
    # yt-dlp здесь НЕТ намеренно: код дергает его как библиотеку (`import yt_dlp`),
    # бинарь в PATH не вызывается ни разу. Модуль проверяется ниже, в своем блоке.
    missing = L("НЕ НАЙДЕН", "NOT FOUND")
    for tool, why in (("ffmpeg", L("разбор видео", "video decoding")),
                      ("ffprobe", L("метаданные", "metadata"))):
        path = shutil.which(tool)
        print(f"  {'✓' if path else '✗'} {tool:<8} {path or missing}   ({why})")
        if not path:
            ok = False
    # JS-runtime. yt-dlp по умолчанию включает только deno, а без рабочего
    # рантайма YouTube отдает не все форматы и падает на «n challenge solving failed».
    рантайм = next((b for b in ("deno", "node", "bun", "quickjs") if shutil.which(b)), None)
    print(f"  {'✓' if рантайм else '✗'} JS       {рантайм or missing}   ("
          + (L("YouTube отдает все форматы", "YouTube gives all formats") if рантайм
             else L("YouTube отдаст НЕ ВСЕ форматы: поставьте deno или node",
                    "YouTube gives NOT ALL formats: install deno or node")) + ")")
    try:
        import numpy
        print(f"  ✓ numpy    {numpy.__version__}")
    except ImportError:
        print(f"  ✗ numpy    {missing}: pip install numpy")
        ok = False
    for mod, why in (("mlx_whisper", L("быстрая расшифровка на Apple Silicon",
                                       "fast transcription on Apple Silicon")),
                     ("yt_dlp", L("загрузка по ссылке (нужен только для ссылок)",
                                  "download by link (only for links)")),
                     ("mcp", L("MCP-сервер (frameproof[mcp])", "MCP server (frameproof[mcp])"))):
        try:
            __import__(mod)
            print(f"  ✓ {mod:<12} {why}")
        except ImportError:
            print(f"  · {mod:<12} " + L(f"нет: {why} недоступна", f"not installed: {why} is not available"))
    # openai-whisper вызывается бинарем из PATH, а не модулем: проверяем то, что зовем.
    whisper_bin = shutil.which("whisper")
    print(f"  {'✓' if whisper_bin else '·'} whisper      "
          + (L(f"{whisper_bin}: расшифровка на любой системе", f"{whisper_bin}: transcription on any system")
             if whisper_bin else
             L("нет бинаря: расшифровка вне Apple Silicon недоступна (pip install -U openai-whisper)",
               "no binary: transcription outside Apple Silicon is not available (pip install -U openai-whisper)")))
    from . import ocr as ocr_mod
    name = ocr_mod.engine()
    if name:
        print(f"  ✓ OCR          {ocr_mod.ENGINE_NAMES[name]}"
              + (L(" (языки: " + _tess_langs() + ")", " (languages: " + _tess_langs() + ")")
                 if name == "tesseract" else ""))
    else:
        print("  · OCR          " + L(
            "распознавателя нет, --ocr пропустится. macOS: xcode-select --install; "
            "Windows: pip install -U frameproof; Linux: apt install tesseract-ocr tesseract-ocr-rus",
            "no text recognizer, --ocr is skipped. macOS: xcode-select --install; "
            "Windows: pip install -U frameproof; Linux: apt install tesseract-ocr"))
    from .install import detect_hosts
    hosts = detect_hosts()
    print("  " + L("среды агентов: ", "agent hosts: ")
          + (", ".join(hosts) if hosts else L("не найдены", "none found")))
    print()
    print(L("готов к работе", "ready") if ok else L("не хватает обязательного, см. выше",
                                                   "something required is missing, see above"))
    return 0 if ok else 1


def cmd_install(args: argparse.Namespace) -> int:
    from .install import run_install

    return run_install(args)


def cmd_mcp(args: argparse.Namespace) -> int:
    try:
        from .mcp_server import main as mcp_main
    except ImportError as exc:
        print(L(f"нет пакета mcp ({exc}). Поставьте: pip install \"frameproof[mcp]\"",
                f"the mcp package is missing ({exc}). Install it: pip install \"frameproof[mcp]\""),
              file=sys.stderr)
        return 2
    return mcp_main()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="frameproof",
        allow_abbrev=False,
        description=L("Дает ИИ-агенту посмотреть видео: кадр не реже раза в 15 секунд, "
                      "каждая ссылка на кадр проверяется.",
                      "Lets an AI agent watch a video: a frame at least every 15 seconds, "
                      "and each frame reference can be checked."),
    )
    p.add_argument("--version", action="version", version=f"frameproof {__version__}")
    p.add_argument("--ui-lang", choices=("ru", "en"), default=None,
                   help=L("язык вывода программы (иначе FRAMEPROOF_LANG или локаль)",
                          "language of the program output (else FRAMEPROOF_LANG or the locale)"))
    sub = p.add_subparsers(dest="cmd", required=True)
    idx_help = L("папка индекса", "index folder")

    i = sub.add_parser("index", help=L("построить индекс (картинок не отдает)",
                                       "build the index (gives no images)"))
    i.add_argument("target", help=L("ссылка или путь к файлу", "link or path to a file"))
    i.add_argument("--out", help=idx_help)
    i.add_argument("--max-gap", type=float, default=15.0,
                   help=L("участок без кадра не длиннее N секунд (по умолчанию 15)",
                          "no stretch with no frame longer than N seconds (default 15)"))
    i.add_argument("--max-frames", type=int, default=0,
                   help=L("потолок кадров (0 = считать от длительности)",
                          "frame limit (0 = calculate from the duration)"))
    i.add_argument("--fast", action="store_true",
                   help=L("быстрый проход (замер: 1,1 с против 32 на 38-минутном ролике): "
                          "кандидаты берутся из ключевых кадров. Плата: кадр встает туда, куда его "
                          "поставил кодировщик, а не туда, где на экране дописалась мысль",
                          "fast pass (measured: 1.1 s against 32 s on a 38-minute video): "
                          "candidates come from the keyframes. The cost: a frame is where the "
                          "encoder put it, not where the screen content became complete"))
    i.add_argument("--width", type=int, default=1280,
                   help=L("ширина кадра (1280 = 1196 токенов)", "frame width (1280 = 1196 tokens)"))
    i.add_argument("--max-height", type=int, default=1080,
                   help=L("качество скачиваемого потока", "quality of the downloaded stream"))
    i.add_argument("--lang", default=None,
                   help=L("язык расшифровки речи, напр. ru", "language of the speech transcription, for example en"))
    i.add_argument("--ocr", action="store_true",
                   help=L("распознать текст на кадрах: Apple Vision, Windows.Media.Ocr или tesseract",
                          "read the text on the frames: Apple Vision, Windows.Media.Ocr or tesseract"))
    i.add_argument("--ocr-width", type=int, default=0,
                   help=L("ширина копии для распознавания (0 = родное разрешение видео). "
                          "Кадры показа остаются легкими, крупная копия удаляется сразу",
                          "width of the copy for text recognition (0 = native video resolution). "
                          "The display frames stay small, the large copy is deleted immediately"))
    i.add_argument("--ocr-command", default=None,
                   help=L("свой распознаватель: принимает пути к картинкам, "
                          "печатает строки «путь<TAB>текст»",
                          "your own recognizer: gets image paths, prints lines \"path<TAB>text\""))
    i.add_argument("--subs", default=None,
                   help=L("готовые субтитры (.vtt/.srt/.json3) вместо расшифровки",
                          "subtitles (.vtt/.srt/.json3) instead of transcription"))
    i.add_argument("--from", dest="t_from", default=None,
                   help=L("начало окна: индексировать только кусок ролика, напр. 10:00",
                          "start of the window: index only part of the video, for example 10:00"))
    i.add_argument("--to", dest="t_to", default=None,
                   help=L("конец окна, напр. 25:00. Тайм-коды остаются от начала ролика",
                          "end of the window, for example 25:00. Timestamps stay relative to the video start"))
    i.add_argument("--no-cues", action="store_true",
                   help=L("не ставить кадры по указательным репликам («вот здесь», «смотрите»)",
                          "do not add frames at pointing phrases (\"right here\", \"look\")"))
    i.add_argument("--no-transcribe", action="store_true",
                   help=L("не расшифровывать, если нет субтитров",
                          "do not transcribe if there are no subtitles"))
    from .fetch import БРАУЗЕРЫ_С_COOKIES  # локально: не тянуть fetch.py ради других команд

    i.add_argument(
        "--cookies-from-browser", metavar=L("БРАУЗЕР", "BROWSER"), default=None,
        help=L("cookies живой сессии браузера: ДОСТУП К ВАШЕМУ АККАУНТУ YouTube, "
               "не анонимная загрузка. Нужно, только когда 403 держится на каждом "
               "формате. По умолчанию выключено. Браузеры: ",
               "cookies of a live browser session: ACCESS TO YOUR YouTube ACCOUNT, "
               "not an anonymous download. Use it only when every format gives 403. "
               "Off by default. Browsers: ") + ", ".join(БРАУЗЕРЫ_С_COOKIES),
    )
    i.add_argument(
        "--js-runtime", metavar=L("ИМЯ", "NAME"), default=None,
        help=L("чем исполнять JS при загрузке с YouTube: deno, node, bun, quickjs. "
               "Без флага берется первый найденный.",
               "JS runtime for YouTube downloads: deno, node, bun, quickjs. "
               "Without the flag, the first one found is used."),
    )
    i.add_argument(
        "--proxy", metavar=L("АДРЕС", "ADDRESS"), default=None,
        help=L("прокси для загрузки: socks5://127.0.0.1:1080 или http://host:port. "
               "Без флага берется из ALL_PROXY, HTTPS_PROXY или HTTP_PROXY.",
               "proxy for downloads: socks5://127.0.0.1:1080 or http://host:port. "
               "Without the flag, ALL_PROXY, HTTPS_PROXY or HTTP_PROXY is used."),
    )
    i.set_defaults(func=cmd_index)

    s = sub.add_parser("search", help=L("искать по речи и тексту с экрана (картинок не отдает)",
                                        "search the speech and the screen text (gives no images)"))
    s.add_argument("query")
    s.add_argument("--out", required=True, help=idx_help)
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(func=cmd_search)

    f = sub.add_parser("frames", help=L("отдать кадры: единственная команда с картинками",
                                        "give frames: the only command that gives images"))
    f.add_argument("--out", required=True, help=idx_help)
    f.add_argument("--at", help=L("момент: 4:12 / 1:04:12 / 252", "moment: 4:12 / 1:04:12 / 252"))
    f.add_argument("--ids", help=L("идентификаторы через запятую: f0043,f0044",
                                   "comma-separated IDs: f0043,f0044"))
    f.add_argument("--count", type=int, default=1,
                   help=L("сколько кадров вокруг момента", "how many frames around the moment"))
    f.add_argument("--exact", action="store_true",
                   help=L("снять кадр ровно в момент --at, если готового рядом нет",
                          "take a frame exactly at --at if there is no frame near it"))
    f.add_argument("--sheet", action="store_true",
                   help=L("обзорный лист: 16 миниатюр отрезка одной картинкой",
                          "overview sheet: 16 thumbnails of a part in one image"))
    f.add_argument("--from", dest="t_from", help=L("начало отрезка для --sheet", "start of the part for --sheet"))
    f.add_argument("--to", dest="t_to", help=L("конец отрезка для --sheet", "end of the part for --sheet"))
    f.set_defaults(func=cmd_frames)

    c = sub.add_parser("caption", help=L("записать заметку к кадру после просмотра",
                                         "save a note for a frame after you see it"))
    c.add_argument("frame_id", help=L("например f0043", "for example f0043"))
    c.add_argument("text", help=L("что на кадре, своими словами", "what is on the frame, in your words"))
    c.add_argument("--out", required=True, help=idx_help)
    c.set_defaults(func=cmd_caption)

    r = sub.add_parser("report", help=L("показать покрытие готового индекса", "show the coverage of an index"))
    r.add_argument("--out", required=True, help=idx_help)
    r.set_defaults(func=cmd_report)

    v = sub.add_parser("verify", help=L("проверить метки в ответе по индексу",
                                        "check the tags in an answer against the index"))
    v.add_argument("answer", help=L("файл с ответом агента", "file with the agent's answer"))
    v.add_argument("--out", required=True, help=idx_help)
    v.add_argument("--json", action="store_true", help=L("машиночитаемый вывод", "machine-readable output"))
    v.add_argument("--plan", action="store_true",
                   help=L("выдать задания для слепого проверяющего вместо отчета",
                          "give tasks for the blind reviewer instead of the report"))
    v.add_argument("--limit", type=int, default=8,
                   help=L("потолок утверждений для второго взгляда (по умолчанию 8)",
                          "maximum claims for the second look (default 8)"))
    v.set_defaults(func=cmd_verify)

    d = sub.add_parser("doctor", help=L("проверить окружение", "check the system"))
    d.set_defaults(func=cmd_doctor)

    from .install import HOSTS

    n = sub.add_parser("install", help=L("поставить навык, проверяющего и MCP в среды агентов",
                                         "install the skill, the reviewer and MCP into agent hosts"))
    n.add_argument("--for", dest="hosts", default=None,
                   help=L("куда ставить, через запятую: ", "where to install, comma-separated: ")
                   + ", ".join(HOSTS) + L(", all или auto (по умолчанию claude)",
                                          ", all or auto (default claude)"))
    n.add_argument("--no-mcp", action="store_true",
                   help=L("не подключать MCP-сервер", "do not connect the MCP server"))
    n.add_argument("--force", action="store_true",
                   help=L("перезаписать то, что уже стоит", "replace what is already installed"))
    n.add_argument("--dry-run", action="store_true",
                   help=L("только показать, что будет сделано", "only show what will be done"))
    n.set_defaults(func=cmd_install)

    m = sub.add_parser("mcp", help=L("запустить MCP-сервер (stdio) для Claude, Codex, Antigravity, DeepSeek Harness",
                                     "run the MCP server (stdio) for Claude, Codex, Antigravity, DeepSeek Harness"))
    m.set_defaults(func=cmd_mcp)
    return p


def _bad_ui_lang(value: str) -> None:
    print(f"frameproof: error: --ui-lang: ru | en ({value!r})", file=sys.stderr)
    raise SystemExit(2)


def _pre_lang(argv: list[str]) -> list[str]:
    """--ui-lang читается до сборки парсера: от языка зависят тексты справки.

    Флаг убирается из argv, поэтому он работает в любом месте команды, и до
    подкоманды, и после нее. Все после `--` не трогаем: это уже аргументы.
    """
    from . import i18n

    rest: list[str] = []
    n = 0
    while n < len(argv):
        a = argv[n]
        if a == "--":
            rest += argv[n:]
            break
        if a == "--ui-lang" and n + 1 < len(argv):
            value = argv[n + 1]
            if value not in i18n.SUPPORTED:
                _bad_ui_lang(value)
            i18n.set_lang(value)
            n += 2
            continue
        if a.startswith("--ui-lang="):
            value = a.split("=", 1)[1]
            if value not in i18n.SUPPORTED:
                _bad_ui_lang(value)
            i18n.set_lang(value)
            n += 1
            continue
        rest.append(a)
        n += 1
    return rest


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    argv = _pre_lang(argv)
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print(L("\nпрервано", "\ninterrupted"), file=sys.stderr)
        return 130
    except Exception as exc:
        print(L("ошибка: ", "error: ") + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
