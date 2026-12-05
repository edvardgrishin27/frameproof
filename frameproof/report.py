"""Отчёт покрытия — то, чего нет ни у одного аналога.

Смысл простой: агент не должен рассуждать об экране там, где кадра не было.
Инструмент обязан сказать вслух, что именно он видел, а что пропустил.
Молчаливая слепота хуже честного «здесь я не смотрел».
"""

from __future__ import annotations

from .budget import DEFAULT_FRAMES_PER_CALL, effective_tokens
from .select import Selection
from .i18n import L, count
from .util import plural, tc_short


def coverage_lines(sel: Selection, *, frame_w: int = 0, frame_h: int = 0) -> list[str]:
    lines: list[str] = []
    total = len(sel.picks)
    caught = total - sel.safety_count

    cues = sum(1 for p in sel.picks if p.is_cue)
    caught -= cues
    parts = [L(f"переходы: {caught}", f"changes: {caught}")]
    if cues:
        parts.append(L(f"якоря по речи: {cues}", f"speech anchors: {cues}"))
    parts.append(L(f"страховка покрытия: {sel.safety_count}", f"coverage fills: {sel.safety_count}"))
    lines.append(L(f"кадров: {total}  ({', '.join(parts)})", f"frames: {total}  ({', '.join(parts)})"))
    span = sel.duration - sel.start
    where = (L("окно ", "window ") + f"{tc_short(sel.start)}–{tc_short(sel.duration)} ({tc_short(span)})"
             if sel.start > 0 else tc_short(sel.duration))
    lines.append(
        L(f"хронометраж: {where}   1 кадр на {span / total:.1f} с",
          f"duration: {where}   1 frame per {span / total:.1f} s") if total
        else L("хронометраж: нет кадров", "duration: no frames")
    )

    if not sel.gaps:
        lines.append(L(
            f"покрытие: полное, нет участка без кадра длиннее {sel.max_gap_target:.0f} с. "
            f"Самый длинный участок без кадра {sel.actual_max_gap:.1f} с.",
            f"coverage: full, no stretch with no frame longer than {sel.max_gap_target:.0f} s. "
            f"Longest stretch with no frame: {sel.actual_max_gap:.1f} s."
        ))
    else:
        uncovered = sum(b - a for a, b in sel.gaps)
        lines.append(L(
            f"покрытие: {sel.coverage * 100:.0f} %, "
            f"{len(sel.gaps)} {plural(len(sel.gaps), 'участок', 'участка', 'участков')} "
            f"без кадров ({uncovered:.0f} с). НЕ утверждай, что показано на экране в них.",
            f"coverage: {sel.coverage * 100:.0f} %, "
            f"{count(len(sel.gaps), ('', '', ''), ('stretch', 'stretches'))} with no frame "
            f"({uncovered:.0f} s). Do NOT claim what the screen shows in them."
        ))
        for a, b in sel.gaps[:8]:
            lines.append(L(f"    БЕЗ КАДРА  {tc_short(a)} – {tc_short(b)}   ({b - a:.0f} с)",
                           f"    NO FRAME  {tc_short(a)} – {tc_short(b)}   ({b - a:.0f} s)"))
        if len(sel.gaps) > 8:
            lines.append(L(f"    ... и еще {len(sel.gaps) - 8}", f"    ... and {len(sel.gaps) - 8} more"))

    if sel.missing:
        lines.append(L(
            f"не удалось снять {sel.missing} "
            f"{plural(sel.missing, 'кадр', 'кадра', 'кадров')}: ffmpeg не смог извлечь "
            f"их из файла. Покрытие выше посчитано по снятым.",
            f"could not take {count(sel.missing, ('', '', ''), ('frame', 'frames'))}: ffmpeg "
            f"could not extract them from the file. The coverage above counts the frames taken."
        ))

    if sel.dropped_duplicates:
        lines.append(L(f"схлопнуто дублей: {sel.dropped_duplicates}",
                       f"duplicates removed: {sel.dropped_duplicates}"))
    if sel.dropped_budget:
        lines.append(L(
            f"прорежено бюджетом: {sel.dropped_budget} "
            f"(самые избыточные, правило покрытия соблюдено)",
            f"removed by the budget: {sel.dropped_budget} "
            f"(the most redundant ones; the coverage rule is kept)"
        ))

    if sel.cap_exceeded:
        lines.append(L(
            f"потолок кадров {sel.cap} не выдержан: чтобы закрыть таймлайн без разрывов, "
            f"нужно {len(sel.picks)}. Меньше кадров дало бы участки без кадра.",
            f"the frame limit {sel.cap} is exceeded: to cover the timeline with no gaps, "
            f"{len(sel.picks)} frames are necessary. Fewer frames would leave stretches with no frame."
        ))

    if frame_w and frame_h:
        per = effective_tokens(frame_w, frame_h)
        lines.append(L(
            f"токены: {per} на кадр ({frame_w}x{frame_h}), "
            f"{per * DEFAULT_FRAMES_PER_CALL} за показ {DEFAULT_FRAMES_PER_CALL} кадров, "
            f"{per * total} если показать все",
            f"tokens: {per} per frame ({frame_w}x{frame_h}), "
            f"{per * DEFAULT_FRAMES_PER_CALL} for {DEFAULT_FRAMES_PER_CALL} frames, "
            f"{per * total} for all frames"
        ))
    return lines


def render(sel: Selection, *, title: str = "", frame_w: int = 0, frame_h: int = 0) -> str:
    head = L("ОТЧЕТ ПОКРЫТИЯ", "COVERAGE REPORT") + (f" · {title}" if title else "")
    body = coverage_lines(sel, frame_w=frame_w, frame_h=frame_h)
    return "\n".join([head, "─" * len(head), *body])


def compare(before: list[float], after: Selection, duration: float, *,
            label_before: str = "наивный порог сцен", label_after: str = "frameproof") -> str:
    """Таблица «до/после» на одном и том же материале."""

    def stats(times: list[float]) -> tuple[int, float, float]:
        if not times:
            return 0, duration, duration
        edges = [0.0] + sorted(times) + [duration]
        gaps = [b - a for a, b in zip(edges, edges[1:])]
        return len(times), max(gaps), sum(g for g in gaps if g > 30.0)

    n_b, max_b, blind_b = stats(before)
    n_a, max_a, blind_a = stats(after.times)

    rows = [
        ("кадров", f"{n_b}", f"{n_a}"),
        ("максимальный разрыв", f"{max_b:.0f} с", f"{max_a:.0f} с"),
        ("в зонах >30 с без кадра", f"{blind_b:.0f} с ({blind_b / duration * 100:.0f} %)",
         f"{blind_a:.0f} с ({blind_a / duration * 100:.0f} %)"),
    ]
    w0 = max(len(r[0]) for r in rows)
    w1 = max(len(label_before), max(len(r[1]) for r in rows))
    w2 = max(len(label_after), max(len(r[2]) for r in rows))
    out = [
        f"{'':<{w0}}  {label_before:<{w1}}  {label_after:<{w2}}",
        f"{'':─<{w0}}  {'':─<{w1}}  {'':─<{w2}}",
    ]
    out += [f"{a:<{w0}}  {b:<{w1}}  {c:<{w2}}" for a, b, c in rows]
    return "\n".join(out)
