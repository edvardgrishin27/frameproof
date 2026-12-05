"""Английский вывод: язык выбирается флагом, переменной или локалью, а русский
текст не просачивается в английский вывод основных команд."""

from __future__ import annotations

import re

import pytest

from frameproof import i18n
from frameproof.__main__ import build_parser, main

CYR = re.compile("[а-яА-ЯёЁ]")


def test_язык_по_переменной_и_локали(monkeypatch):
    monkeypatch.delenv("FRAMEPROOF_LANG", raising=False)
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(var, raising=False)
    assert i18n.lang() == "en"
    monkeypatch.setenv("LANG", "ru_RU.UTF-8")
    assert i18n.lang() == "ru"
    monkeypatch.setenv("LANG", "C.UTF-8")
    assert i18n.lang() == "en"
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    assert i18n.lang() == "en"
    monkeypatch.setenv("FRAMEPROOF_LANG", "ru")
    assert i18n.lang() == "ru"
    i18n.set_lang("en")
    assert i18n.lang() == "en"
    with pytest.raises(ValueError):
        i18n.set_lang("fr")


def test_флаг_ui_lang_переключает_справку(capsys):
    with pytest.raises(SystemExit):
        main(["--ui-lang", "en", "index", "--help"])
    out = capsys.readouterr().out
    assert "link or path to a file" in out
    assert not CYR.search(out)


def test_ui_lang_не_путается_с_lang_расшифровки():
    i18n.set_lang("en")
    args = build_parser().parse_args(["index", "video.mp4", "--lang", "ru"])
    assert args.lang == "ru"


def test_все_подсказки_команд_переведены():
    i18n.set_lang("en")
    p = build_parser()
    text = p.format_help()
    for action in p._subparsers._group_actions:  # noqa: SLF001
        for name, sub in action.choices.items():
            text += sub.format_help()
    found = CYR.findall(text)
    # Имена браузеров и примеры путей латиницей; кириллицы в английской справке нет.
    assert not found, text[:2000]


def _index(tmp_path):
    import json

    d = tmp_path / "idx"
    (d / "frames").mkdir(parents=True)
    (d / "frames" / "f0000.jpg").write_bytes(b"\xff\xd8\xff")
    (d / "index.json").write_text(json.dumps({
        "schema_version": "1", "index_id": "idx_00000000",
        "video": {"title": "demo", "duration_sec": 60.0, "width": 1280, "height": 720, "fps": 30.0},
        "transcript": {"segment_count": 1, "source": "subs-manual", "language": "en"},
        "frames": {"count": 1, "caught_changes": 1, "safety_fills": 0, "est_tokens_per_frame": 1196},
        "coverage": {"complete": False, "ratio": 0.5, "max_gap_target_sec": 15.0,
                     "actual_max_gap_sec": 40.0,
                     "gaps": [{"from": 20.0, "to": 60.0, "tc": "0:20–1:00"}]},
    }), encoding="utf-8")
    (d / "frames.jsonl").write_text(json.dumps(
        {"id": "f0000", "t": 10.0, "path": "frames/f0000.jpg", "w": 1280, "h": 720,
         "est_tokens": 1196, "ocr": "table"}) + "\n", encoding="utf-8")
    (d / "segments.jsonl").write_text(json.dumps(
        {"i": 0, "t0": 5.0, "t1": 15.0, "text": "look at the table"}) + "\n", encoding="utf-8")
    return d


def test_report_verify_по_английски(tmp_path, capsys, monkeypatch):
    out = _index(tmp_path)
    answer = tmp_path / "a.md"
    answer.write_text("- The screen shows a table [0:10 / f0000].\n"
                      "- A frame that does not exist [0:20 / f0999].\n", encoding="utf-8")
    monkeypatch.setenv("FRAMEPROOF_LANG", "en")
    main(["report", "--out", str(out)])
    main(["verify", str(answer), "--out", str(out)])
    main(["search", "table", "--out", str(out)])
    text = capsys.readouterr().out.replace(str(tmp_path), "<tmp>")
    assert "COVERAGE" in text and "CLAIM AUDIT" in text and "NEVER_OPENED" in text
    assert "FRAME_NOT_FOUND" in text and "IN_COVERAGE_GAP" in text
    assert not CYR.search(text), text


def test_заметка_и_нет_ffmpeg_по_английски(tmp_path, capsys, monkeypatch):
    out = _index(tmp_path)
    monkeypatch.setenv("FRAMEPROOF_LANG", "en")
    main(["caption", "f0000", "a pricing table", "--out", str(out)])
    main(["search", "pricing", "--out", str(out)])
    text = capsys.readouterr().out.replace(str(tmp_path), "<tmp>")
    assert "note (agent note)" in text
    assert not CYR.search(text), text

    from frameproof.util import ToolMissing, which

    monkeypatch.setenv("PATH", str(tmp_path / "nobin"))
    with pytest.raises(ToolMissing) as err:
        which("ffprobe")
    assert not CYR.search(str(err.value)), str(err.value)


def test_ui_lang_после_подкоманды(tmp_path, capsys, monkeypatch):
    out = _index(tmp_path)
    monkeypatch.delenv("FRAMEPROOF_LANG", raising=False)
    assert main(["report", "--out", str(out), "--ui-lang", "en"]) == 0
    text = capsys.readouterr().out.replace(str(tmp_path), "<tmp>")
    assert "COVERAGE" in text and not CYR.search(text), text
