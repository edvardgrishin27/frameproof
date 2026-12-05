"""Встроенный OCR: выбор движка на каждой системе и живое распознавание.

Живые тесты идут там, где движок есть: tesseract на Linux в CI, Windows.Media.Ocr на
Windows в CI, Apple Vision на macOS. Без движка тест пропускается, а не зеленеет зря.
"""

from __future__ import annotations

import os
import shutil
import sys

import pytest

from frameproof import ocr


def _fake_which(available: set[str]):
    return lambda name: f"/usr/bin/{name}" if name in available else None


@pytest.mark.parametrize("platform, tools, winrt, want", [
    ("darwin", {"swiftc", "tesseract"}, False, "vision"),
    ("darwin", {"tesseract"}, False, "tesseract"),
    ("linux", {"swiftc", "tesseract"}, False, "tesseract"),  # swiftc без Vision не в счет
    ("linux", set(), False, None),
    ("win32", {"tesseract"}, True, "windows"),
    ("win32", {"tesseract"}, False, "tesseract"),
])
def test_выбор_движка(monkeypatch, platform, tools, winrt, want):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(shutil, "which", _fake_which(tools))
    monkeypatch.setattr(ocr, "_winrt_ok", lambda: winrt)
    assert ocr.engine() == want
    assert ocr.available() is (want is not None)


def test_свой_распознаватель_главнее(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(shutil, "which", _fake_which({"swiftc", "myocr"}))
    assert ocr.engine("myocr --fast") == "command"
    assert ocr.engine("nope --fast") is None


def test_ширина_копии_для_tesseract():
    assert ocr.ocr_width("tesseract", 1280) == 2560
    assert ocr.ocr_width("tesseract", 3840) == 3840
    assert ocr.ocr_width("vision", 1280) == 1280
    assert ocr.ocr_width("windows", 1920) == 1920


def test_tsv_tesseract_отсекает_мусор():
    tess = ocr.contrib_module("ocr_tesseract")
    head = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = [
        "5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t96\tnpm",
        "5\t1\t1\t1\t1\t2\t0\t0\t1\t1\t91\tinstall",
        "5\t1\t1\t1\t1\t3\t0\t0\t1\t1\t20\tjunk",      # низкая уверенность
        "5\t1\t1\t1\t1\t4\t0\t0\t1\t1\t95\t—=",        # ни буквы, ни цифры
        "5\t1\t2\t1\t1\t1\t0\t0\t1\t1\t88\tПрайс",
        "4\t1\t2\t1\t1\t0\t0\t0\t1\t1\t-1\t",
    ]
    assert tess._из_tsv("\n".join([head, *rows])) == "npm install ⏎ Прайс"


def test_языки_tesseract(monkeypatch, capsys):
    tess = ocr.contrib_module("ocr_tesseract")
    monkeypatch.setattr(tess, "installed", lambda binary=None: ["eng", "rus", "deu"])
    monkeypatch.setenv("FRAMEPROOF_OCR_LANG", "deu")
    assert tess.languages() == "deu"
    monkeypatch.setenv("FRAMEPROOF_OCR_LANG", "deu+xyz")
    assert tess.languages() == "deu"
    assert "xyz" in capsys.readouterr().err
    monkeypatch.setenv("FRAMEPROOF_OCR_LANG", "xyz")
    assert tess.languages() == "rus+eng"  # ничего годного: автоматический выбор
    monkeypatch.delenv("FRAMEPROOF_OCR_LANG")
    monkeypatch.undo()
    tess = ocr.contrib_module("ocr_tesseract")

    class R:
        def __init__(self, out):
            self.stdout = out.encode()

    import subprocess

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: R(
        'List of available languages in "/x" (3):\neng\nosd\nrus\n'))
    assert tess.languages("/usr/bin/tesseract") == "rus+eng"
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: R(
        'List of available languages in "/x" (2):\nosd\nfra\n'))
    assert tess.languages("/usr/bin/tesseract") == "fra"


def _картинка_с_текстом(path: str) -> None:
    PIL = pytest.importorskip("PIL")  # noqa: F841
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (1600, 400), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=96)
    except TypeError:  # Pillow < 10.1
        pytest.skip("Pillow без масштабируемого шрифта по умолчанию")
    d.text((60, 140), "FRAMEPROOF 2026", fill="black", font=font)
    img.save(path)


@pytest.mark.parametrize("lang_env", ["", "en"])
def test_живое_распознавание(tmp_path, monkeypatch, lang_env):
    """Настоящий движок этой системы читает крупный текст на картинке.

    Второй прогон задает язык через FRAMEPROOF_OCR_LANG в формате своего движка.
    """
    name = ocr.engine()
    if lang_env:
        if name is None:
            pytest.skip("на этой системе нет распознавателя")
        monkeypatch.setenv("FRAMEPROOF_OCR_LANG",
                           {"vision": "en-US", "windows": "en-US", "tesseract": "eng"}[name])
    if name is None:
        pytest.skip("на этой системе нет распознавателя")
    img = str(tmp_path / "text.png")
    _картинка_с_текстом(img)
    errors: list[str] = []
    got = ocr.recognize([img], cache_dir=str(tmp_path / "cache"), errors=errors)
    if name == "windows" and errors and "language" in " ".join(errors).lower():
        pytest.skip("в этой Windows нет языка распознавания: " + "; ".join(errors))
    text = got.get(img, "")
    assert "FRAMEPROOF" in text.upper().replace(" ", ""), (name, got, errors)
    assert "2026" in text, (name, got, errors)


@pytest.mark.skipif(os.name == "nt", reason="скрипт-заглушка на sh")
def test_tesseract_без_языка_это_ошибка(tmp_path, monkeypatch):
    """Не прочиталась ни одна картинка: код 1 и причина, а не тихое «текста нет»."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stub = bindir / "tesseract"
    stub.write_text('#!/bin/sh\nif [ "$1" = "--list-langs" ]; then echo "List:"; echo eng; exit 0; fi\n'
                    'echo "Failed loading language" >&2; exit 1\n', encoding="utf-8")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr(sys, "platform", "linux")
    errors: list[str] = []
    got = ocr.recognize([str(tmp_path / "a.png")], cache_dir=str(tmp_path), errors=errors)
    assert got == {}
    assert errors and "Failed loading language" in errors[0], errors


def test_index_ocr_и_поиск_по_экрану(tmp_path):
    """Сквозной путь: index --ocr без --ocr-command, потом search по тексту с экрана."""
    import subprocess

    if ocr.engine() is None or not shutil.which("ffmpeg"):
        pytest.skip("нужны распознаватель и ffmpeg")
    img = str(tmp_path / "slide.png")
    _картинка_с_текстом(img)
    video = str(tmp_path / "talk.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-loop", "1", "-i", img, "-t", "3",
                    "-vf", "scale=1280:-2,format=yuv420p", "-r", "10", video], check=True)
    out = tmp_path / "idx"
    env = dict(os.environ, FRAMEPROOF_LANG="en", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-m", "frameproof", "index", video, "--ocr",
                        "--out", str(out)], capture_output=True, text=True, env=env,
                       encoding="utf-8", timeout=300)
    assert r.returncode == 0, r.stderr
    assert "reading the text on the frames" in r.stderr, r.stderr
    s = subprocess.run([sys.executable, "-m", "frameproof", "search", "2026", "--out", str(out)],
                       capture_output=True, text=True, env=env, encoding="utf-8")
    assert "screen:" in s.stdout and "2026" in s.stdout, s.stdout + s.stderr


@pytest.mark.parametrize("engine_name, value, want", [
    ("tesseract", "ru-RU,en-US", "rus+eng"),
    ("tesseract", "zh-Hans,en", "chi_sim+eng"),
    ("tesseract", "spa+eng", "spa+eng"),
    ("vision", "rus+eng", "ru-RU,en-US"),
    ("vision", "zh_CN, en", "zh-Hans,en-US"),
    ("windows", "chi_sim+eng", "zh-Hans,en-US"),
    ("windows", "es", "es-ES"),
    ("tesseract", "klingon", "klingon"),  # незнакомый код идет как есть, движок скажет сам
    ("tesseract", "zh-Hant", "chi_tra"),
    ("tesseract", "zh-TW,zh-HK", "chi_tra"),
    ("vision", "zh-Hant", "zh-Hant"),
    ("windows", "chi_tra", "zh-Hant"),
    ("vision", "en-GB", "en-GB"),          # тег с регионом для Vision и Windows не трогаем
    ("windows", "pt-PT", "pt-PT"),
    ("tesseract", "en-GB,pt-PT", "eng+por"),
    ("tesseract", "zh-Hant-TW", "chi_tra"),
    ("tesseract", "zh-MO", "chi_tra"),
    ("tesseract", "zh-Hans-CN", "chi_sim"),
])
def test_язык_в_формате_движка(engine_name, value, want):
    assert ocr.lang_for(engine_name, value) == want


@pytest.mark.skipif(os.name == "nt", reason="скрипты-заглушки на sh")
def test_запасной_движок_если_основной_сломан(tmp_path, monkeypatch):
    """Vision не собрался: текст все равно читает tesseract."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in {
        "swiftc": "#!/bin/sh\necho 'error: no SDK' >&2; exit 1\n",
        "tesseract": ('#!/bin/sh\nif [ "$1" = "--list-langs" ]; then printf "List:\\neng\\n"; exit 0; fi\n'
                      'printf "level\\tpage_num\\tblock_num\\tpar_num\\tline_num\\tword_num\\tleft\\ttop'
                      '\\twidth\\theight\\tconf\\ttext\\n5\\t1\\t1\\t1\\t1\\t1\\t0\\t0\\t1\\t1\\t95\\tHELLO\\n"\n'),
    }.items():
        f = bindir / name
        f.write_text(body, encoding="utf-8")
        f.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr(sys, "platform", "darwin")
    errors: list[str] = []
    got = ocr.recognize([str(tmp_path / "a.png")], cache_dir=str(tmp_path / "c"), errors=errors)
    assert got == {str(tmp_path / "a.png"): "HELLO"}, (got, errors)


@pytest.mark.skipif(os.name == "nt", reason="скрипт-заглушка на sh")
def test_tesseract_ответил_не_таблицей(tmp_path, monkeypatch):
    """Нет конфига tsv: tesseract печатает обычный текст. Это ошибка, а не пустой кадр."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    f = bindir / "tesseract"
    f.write_text('#!/bin/sh\nif [ "$1" = "--list-langs" ]; then printf "List:\\neng\\n"; exit 0; fi\n'
                 'echo "plain text"\n', encoding="utf-8")
    f.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr(sys, "platform", "linux")
    errors: list[str] = []
    got = ocr.recognize([str(tmp_path / "a.png")], cache_dir=str(tmp_path), errors=errors)
    assert got == {} and errors and "tsv" in errors[0], (got, errors)


def test_неизвестный_язык_tesseract_с_предупреждением(tmp_path, monkeypatch):
    if ocr.engine() != "tesseract":
        pytest.skip("живой tesseract нужен как основной движок")
    img = str(tmp_path / "text.png")
    _картинка_с_текстом(img)
    monkeypatch.setenv("FRAMEPROOF_OCR_LANG", "klingon")
    errors: list[str] = []
    got = ocr.recognize([img], cache_dir=str(tmp_path / "c"), errors=errors)
    assert "2026" in got.get(img, ""), (got, errors)
    assert any("klingon" in e for e in errors), errors


def test_свой_распознаватель_с_логами_не_дает_ложных_ошибок(tmp_path):
    """Свой --ocr-command пишет в stderr прогресс: при коде 0 это не сбой кадров."""
    script = tmp_path / "noisy.py"
    script.write_text("import sys\nfor p in sys.argv[1:]:\n"
                      "    print('progress', p, file=sys.stderr)\n    print(p + '\\tok')\n",
                      encoding="utf-8")
    paths = [str(tmp_path / "a.png"), str(tmp_path / "b.png")]
    errors: list[str] = []
    got = ocr.recognize(paths, cache_dir=str(tmp_path), command=f'"{sys.executable}" "{script}"',
                        errors=errors)
    assert got == {p: "ok" for p in paths} and errors == [], (got, errors)
