#!/usr/bin/env python3
"""Воспроизводимый замер: frameproof против claude-video на одном видео.

Честность замера обеспечивается четырьмя вещами:

1. Оба инструмента получают ОДИН И ТОТ ЖЕ локальный файл. Никто не качает своё.
2. claude-video запускается СВОИМ кодом со своими параметрами по умолчанию —
   не пересказом его алгоритма.
3. Меряется то, что можно проверить: число кадров, максимальный разрыв, доля
   хронометража в зонах без кадров. Не «качество разбора», которое неизмеримо.
4. У frameproof меряется то, что РЕАЛЬНО ОТДАЁТСЯ пользователю — вместе
   с якорями по речи.

Про четвёртый пункт отдельно, потому что он тут появился не сразу.

Раньше замер звал `select_frames` без `cues` и показывал 225 кадров, тогда как
продукт на том же ролике даёт 228: при наличии транскрипта он ставит кадры ещё
и в моменты, где речь показывает на экран («вот здесь», «смотрите»). Транскрипт
есть почти всегда — у ролика с YouTube субтитры берутся даром. Получалось, что
собственный замер занижал инструмент на его же ключевой особенности.

Это не даёт форы: у claude-video такого механизма нет вовсе, и сравнивать
всё равно приходится продукт с продуктом. Прятать разницу, занижая себя,
так же нечестно, как завышать.

Запуск:
    python3 bench/benchmark.py --url "https://www.youtube.com/watch?v=..."
        — субтитры подтянутся сами, якоря будут учтены;

    python3 bench/benchmark.py --video path/to/video.mp4 --transcript /tmp/demo
        — транскрипт берётся из готового индекса (segments.jsonl);

    python3 bench/benchmark.py --video path/to/video.mp4
        — без транскрипта. Числа выйдут ЗАНИЖЕННЫМИ, о чём будет сказано вслух.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

CLAUDE_VIDEO_REPO = "https://github.com/bradautomates/claude-video.git"


def mmss(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


def gap_stats(times: list[float], duration: float) -> dict:
    if not times:
        return {"frames": 0, "max_gap": duration, "blind_seconds": duration,
                "blind_ratio": 1.0, "biggest": (0.0, duration)}
    edges = [0.0] + sorted(times) + [duration]
    gaps = [(b - a, a, b) for a, b in zip(edges, edges[1:])]
    biggest = max(gaps)
    blind = sum(g for g, _, _ in gaps if g > 30.0)
    return {
        "frames": len(times),
        "max_gap": biggest[0],
        "blind_seconds": blind,
        "blind_ratio": blind / duration if duration else 0.0,
        "biggest": (biggest[1], biggest[2]),
        # Сами моменты кадров: по ним рисуется картинка покрытия в README,
        # и любой может пересчитать разрывы без повторного прогона.
        "times": [round(t, 2) for t in sorted(times)],
    }


def run_frameproof(video: str, duration: float, *, cues: list[float] | None = None,
                   extract_frames: bool = True) -> tuple[dict, float]:
    """Полный проход: детекция И извлечение, с якорями по речи если они есть.

    Извлечение включено намеренно. Прежняя версия бенча меряла у нас только детекцию,
    а у claude-video — детекцию вместе с извлечением, и «41 с против 55 с» было
    сравнением разных стадий. Честно они идут вровень.

    `cues` — моменты, где речь показывает на экран. Продукт их ставит всегда, когда
    есть транскрипт, поэтому и замер обязан. Без них выходит 225 кадров вместо 228,
    и инструмент оказывается занижен ровно на свою отличительную черту.
    """
    import tempfile as _tf

    from frameproof.analyze import analyze
    from frameproof.extract import extract
    from frameproof.probe import probe
    from frameproof.select import select_frames

    t0 = time.time()
    info = probe(video)
    sig = analyze(info)
    sel = select_frames(sig, info.duration, cues=cues or [])
    detect = time.time() - t0
    if extract_frames:
        extract(info, sel.picks, _tf.mkdtemp(prefix="fp-bench-frames-"))
    elapsed = time.time() - t0

    cue_picks = sum(1 for p in sel.picks if p.is_cue)
    stats = gap_stats(sel.times, duration)
    stats["coverage_complete"] = not sel.gaps
    stats["caught_changes"] = len(sel.picks) - sel.safety_count - cue_picks
    stats["cue_anchors"] = cue_picks
    stats["safety_fills"] = sel.safety_count
    stats["detect_seconds"] = round(detect, 1)
    stats["mode"] = "по умолчанию"
    return stats, elapsed


def cues_from_index(path: str) -> list[float]:
    """Якоря по речи из `segments.jsonl` готового индекса.

    Принимает и папку индекса, и сам файл — чтобы не заставлять помнить структуру.
    """
    from frameproof.transcribe import Segment, Transcript, pointing_cues

    seg_file = path if path.endswith(".jsonl") else os.path.join(path, "segments.jsonl")
    if not os.path.exists(seg_file):
        raise SystemExit(f"не нашёл транскрипт: {seg_file}")
    segments = []
    with open(seg_file, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            segments.append(Segment(i=row["i"], t0=row["t0"], t1=row["t1"], text=row["text"]))
    if not segments:
        raise SystemExit(f"транскрипт пуст: {seg_file}")
    return pointing_cues(Transcript(segments=segments, source="index", language=None))


def _load_cv(repo_dir: str):
    scripts = os.path.join(repo_dir, "skills", "watch", "scripts")
    if not os.path.exists(scripts):
        raise SystemExit(f"не нашёл {scripts} — склонируйте {CLAUDE_VIDEO_REPO}")
    sys.path.insert(0, scripts)
    import frames as CV  # type: ignore

    return CV


#: Все три режима конкурента, а не только слабейший.
#: Мерить только `balanced` нечестно: их же движок в `efficient` без капа даёт
#: покрытие ЛУЧШЕ нашего. Об этом надо говорить вслух, а не прятать.
CV_MODES = [
    # Режимы и потолки взяты из их config.py и watch.py (версия 0.3.2):
    # efficient = ключевые кадры, потолок 50; balanced = смена сцен, потолок 100
    # (режим по умолчанию); token-burner = смена сцен без потолка.
    ("balanced (по умолчанию)", dict(engine="scene", resolution=512, max_frames=100, dedup=True)),
    ("efficient", dict(engine="keyframe", resolution=512, max_frames=50, dedup=True)),
    ("token-burner", dict(engine="scene", resolution=512, max_frames=None, dedup=True)),
    # Не режим из их документации, а настройка вручную: --detail efficient,
    # --no-dedup и потолок снят. Их CLI принимает только положительное
    # --max-frames, поэтому здесь функция зовется с max_frames=None; в CLI это
    # равносильно очень большому --max-frames.
    ("efficient, вручную: без потолка (max_frames=None) и --no-dedup",
     dict(engine="keyframe", resolution=512, max_frames=None, dedup=False)),
]

#: Режимы claude-real-video. Их README советует --text-anchors для слайдов и
#: записей экрана и --adaptive для медленных изменений, поэтому меряются и они.
CRV_MODES = [
    ("(по умолчанию)", []),
    ("--text-anchors", ["--text-anchors"]),
    ("--adaptive", ["--adaptive"]),
]


def run_claude_video(video: str, duration: float, repo_dir: str, mode: dict) -> tuple[dict, float]:
    from pathlib import Path

    CV = _load_cv(repo_dir)
    out = Path(tempfile.mkdtemp(prefix="cv-bench-"))
    t0 = time.time()
    if mode["engine"] == "scene":
        # Как в их watch.py: бюджет auto_fps при снятом потолке остается 100.
        budget = mode["max_frames"] if mode["max_frames"] is not None else 100
        fps, target = CV.auto_fps(duration, max_frames=budget)
        picked, meta = CV.extract_scene_or_uniform(
            str(video), out, fps=fps, target_frames=target,
            resolution=mode["resolution"], max_frames=mode["max_frames"],
            dedup=mode.get("dedup", True),
        )
    else:
        picked, meta = CV.extract_keyframes(
            str(video), out, resolution=mode["resolution"],
            max_frames=mode["max_frames"], dedup=mode.get("dedup", True),
        )
    elapsed = time.time() - t0
    stats = gap_stats([p["timestamp_seconds"] for p in picked], duration)
    stats["engine"] = meta.get("engine")
    stats["fallback"] = meta.get("fallback")
    stats["candidates"] = meta.get("candidate_count")
    stats["resolution"] = mode["resolution"]
    return stats, elapsed


def crv_source(video: str, segments) -> str:
    """Папка, где рядом с видео лежат субтитры в виде, который понимает crv.

    --text-anchors берет моменты реплик из файла `<имя видео>.vtt` рядом с видео.
    Субтитры те же, что получает frameproof, только переписаны в .vtt: у одного
    из роликов они в .json3, а этот формат crv не читает.
    """
    d = tempfile.mkdtemp(prefix="crv-src-")
    src = os.path.join(d, "source" + os.path.splitext(video)[1])
    os.symlink(os.path.abspath(video), src)
    if segments:
        def ts(t: float) -> str:
            ms = int(round(t * 1000))
            return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"
        with open(os.path.join(d, "source.vtt"), "w", encoding="utf-8") as fh:
            fh.write("WEBVTT\n\n")
            for seg in segments:
                fh.write(f"{ts(seg.t0)} --> {ts(max(seg.t1, seg.t0 + 0.01))}\n{seg.text}\n\n")
    return src


def run_crv(video: str, duration: float, python: str,
            extra: list[str] | None = None) -> tuple[dict, float]:
    """claude-real-video своим CLI, без расшифровки.

    Кадры и их время берутся из frames.json, который пишет сам инструмент.
    Расшифровка выключена: она не влияет на выбор кадров, а время замера
    должно сравнивать одно и то же (у frameproof расшифровка тоже не входит).
    """
    out = tempfile.mkdtemp(prefix="crv-bench-")
    t0 = time.time()
    subprocess.run([python, "-m", "claude_real_video", video, "-o", out,
                    "--no-transcribe", "--overwrite", *(extra or [])], check=True,
                   stdout=subprocess.DEVNULL)
    elapsed = time.time() - t0
    with open(os.path.join(out, "frames.json"), encoding="utf-8") as fh:
        frames = json.load(fh)["frames"]
    stats = gap_stats([f["timestamp_sec"] for f in frames], duration)
    stats["engine"] = "crv " + (" ".join(extra) if extra else "по умолчанию")
    stats["candidates"] = None
    return stats, elapsed


def tool_versions(repo: str, crv_python: str | None) -> dict:
    """Версии всех участников: без них таблицу нельзя перепроверить."""
    import frameproof
    v = {"frameproof": frameproof.__version__}
    try:
        v["claude-video"] = json.load(open(os.path.join(repo, ".claude-plugin", "plugin.json")))["version"]
        v["claude-video commit"] = subprocess.run(
            ["git", "-C", repo, "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True).stdout.strip()
    except (OSError, ValueError, KeyError):
        pass
    if crv_python:
        v["claude-real-video"] = subprocess.run(
            [crv_python, "-c", "import claude_real_video as c; print(c.__version__)"],
            capture_output=True, text=True).stdout.strip()
    v["ffmpeg"] = subprocess.run(["ffmpeg", "-version"], capture_output=True,
                                 text=True).stdout.split("\n")[0]
    return v


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video", help="локальный файл")
    ap.add_argument("--url", help="ссылка (скачается один раз, оба инструмента получат её)")
    ap.add_argument("--repo", default=os.path.join(os.path.dirname(__file__), "claude-video"),
                    help="папка с клоном claude-video")
    ap.add_argument("--json", help="куда сложить результат в JSON")
    ap.add_argument("--transcript", help="папка готового индекса или segments.jsonl — "
                                         "оттуда берутся якоря по речи")
    ap.add_argument("--subs", help="файл субтитров (.vtt/.srt) — оттуда якоря по речи")
    ap.add_argument("--crv-python", help="python, в котором стоит claude-real-video; "
                                         "без него этот участник пропускается")
    ap.add_argument("--only-crv", action="store_true",
                    help="перемерить только claude-real-video и дописать в готовый --json")
    args = ap.parse_args()

    video = args.video
    cues: list[float] = []
    if not video:
        if not args.url:
            ap.error("нужен --video или --url")
        from frameproof.fetch import fetch
        work = tempfile.mkdtemp(prefix="fp-bench-")
        print(f"качаю {args.url} ...")
        got = fetch(args.url, work, max_height=1080)
        video = got.video_path
        if got.subtitle_path:
            from frameproof.transcribe import from_subtitles, pointing_cues
            transcript = from_subtitles(
                got.subtitle_path, auto=got.subtitle_auto, lang=got.subtitle_lang
            )
            cues = pointing_cues(transcript)

    if args.transcript:
        cues = cues_from_index(args.transcript)
    segments = []
    if args.subs:
        from frameproof.transcribe import from_subtitles, pointing_cues
        tr = from_subtitles(args.subs, auto=True, lang=None)
        segments = tr.segments
        cues = pointing_cues(tr)

    if not os.path.exists(args.repo):
        print(f"клонирую claude-video в {args.repo} ...")
        subprocess.run(["git", "clone", "--depth", "1", CLAUDE_VIDEO_REPO, args.repo], check=True)

    from frameproof.probe import probe
    duration = probe(video).duration
    print(f"видео: {os.path.basename(video)}  {mmss(duration)}\n")

    if cues:
        print(f"якорей по речи («вот здесь», «смотрите»): {len(cues)}\n")
    else:
        print("⚠ транскрипта нет — якоря по речи не ставятся, и frameproof выйдет\n"
              "  ЗАНИЖЕННЫМ относительно того, что получает пользователь.\n"
              "  Добавьте --url или --transcript <папка индекса>.\n")

    runs = []
    if args.only_crv:
        if not (args.json and os.path.exists(args.json) and args.crv_python):
            ap.error("--only-crv нужен готовый --json и --crv-python")
        old = json.load(open(args.json, encoding="utf-8"))
        runs = [(r["name"], r["stats"], r["seconds"]) for r in old["runs"]
                if not r["name"].startswith("claude-real-video")]
        # Уже измеренные режимы crv не перемеряются: файл и версия те же.
        done = [(r["name"], r["stats"], r["seconds"]) for r in old["runs"]
                if r["name"].startswith("claude-real-video")]
    else:
        for label, mode in CV_MODES:
            st, sec = run_claude_video(video, duration, args.repo, mode)
            runs.append((f"claude-video {label}", st, sec))
    crv_runs = list(done) if args.only_crv else []
    if args.crv_python:
        src = crv_source(video, segments)
        for label, extra in CRV_MODES:
            if "--text-anchors" in extra and not segments:
                continue
            if any(n == f"claude-real-video {label}" for n, _, _ in crv_runs):
                continue
            st, sec = run_crv(src, duration, args.crv_python, extra)
            crv_runs.append((f"claude-real-video {label}", st, sec))
    if args.only_crv:
        fp_i = next(i for i, r in enumerate(runs) if r[0] == "frameproof")
        runs[fp_i:fp_i] = crv_runs
        fp, fp_time = runs[-1][1], runs[-1][2]
    else:
        runs += crv_runs
        fp, fp_time = run_frameproof(video, duration, cues=cues)
        runs.append(("frameproof", fp, fp_time))

    head = ("инструмент / режим", "кадров", "макс. разрыв", ">30 с без кадра", "время")
    table = [head] + [
        (name, str(st["frames"]), mmss(st["max_gap"]),
         f"{st['blind_ratio'] * 100:.0f} %", f"{sec:.0f} с")
        for name, st, sec in runs
    ]
    widths = [max(len(r[i]) for r in table) for i in range(len(head))]
    for n, row in enumerate(table):
        print("  ".join(v.ljust(widths[i]) for i, v in enumerate(row)))
        if n == 0:
            print("  ".join("─" * w for w in widths))

    print()
    print(f"frameproof: детекция {fp['detect_seconds']} с + извлечение "
          f"{fp['frames']} кадров = {fp_time:.0f} с (like-for-like: их время тоже с извлечением)")
    якоря = f", якоря по речи {fp['cue_anchors']}" if fp["cue_anchors"] else ""
    print(f"  переходов {fp['caught_changes']}{якоря}, страховки {fp['safety_fills']}, "
          f"покрытие полное: {fp['coverage_complete']}")
    for name, st, _ in runs[:-1]:
        print(f"{name}: движок «{st['engine']}», кандидатов {st['candidates']}, "
              f"крупнейшая дыра {mmss(st['biggest'][0])} → {mmss(st['biggest'][1])}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"duration": duration, "video": os.path.basename(video),
                       "date": time.strftime("%Y-%m-%d"),
                       "versions": tool_versions(args.repo, args.crv_python),
                       "runs": [{"name": n, "stats": s, "seconds": sec} for n, s, sec in runs]},
                      fh, ensure_ascii=False, indent=2)
        print(f"\nJSON: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
