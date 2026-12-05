"""MCP-сервер: настоящий клиент протокола по stdio, тот же путь, что у Codex и Antigravity."""

from __future__ import annotations

import asyncio
import json
import os
import sys

import pytest

pytest.importorskip("mcp")

from mcp import ClientSession  # noqa: E402
from mcp.client.stdio import StdioServerParameters, stdio_client  # noqa: E402

JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b"
    "0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c231c1c2837292c30313434341f27393d38323c2e3334"
    "32ffc0000b080001000101011100ffc4001f0000010501010101010100000000000000000102030405060708"
    "090a0bffc400b5100002010303020403050504040000017d01020300041105122131410613516107227114"
    "328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748"
    "494a535455565758595a636465666768696a737475767778797a838485868788898a92939495969798999a"
    "a2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7"
    "e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbd3ffd9")


@pytest.fixture
def index(tmp_path):
    return _build(tmp_path)


def _build(tmp_path):
    d = tmp_path / "idx"
    (d / "frames").mkdir(parents=True)
    (d / "frames" / "f0000.jpg").write_bytes(JPEG)
    (d / "index.json").write_text(json.dumps({
        "schema_version": "1", "index_id": "idx_00000000",
        "video": {"title": "demo", "duration_sec": 30.0, "width": 1280, "height": 720, "fps": 30.0},
        "transcript": {"segment_count": 1, "source": "subs-manual", "language": "en"},
        "frames": {"count": 1, "caught_changes": 1, "safety_fills": 0, "est_tokens_per_frame": 1196},
        "coverage": {"complete": True, "ratio": 1.0, "max_gap_target_sec": 15.0,
                     "actual_max_gap_sec": 10.0, "gaps": []},
    }), encoding="utf-8")
    (d / "frames.jsonl").write_text(json.dumps(
        {"id": "f0000", "t": 10.0, "path": "frames/f0000.jpg", "w": 1, "h": 1,
         "est_tokens": 1196, "ocr": "pricing table"}) + "\n", encoding="utf-8")
    (d / "segments.jsonl").write_text(json.dumps(
        {"i": 0, "t0": 5.0, "t1": 15.0, "text": "look at the pricing"}) + "\n", encoding="utf-8")
    return str(d)


async def _session(fn):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ, FRAMEPROOF_LANG="en", PYTHONPATH=root)
    params = StdioServerParameters(command=sys.executable, args=["-m", "frameproof", "mcp"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)


def _text(result) -> str:
    return "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")


def test_список_инструментов():
    async def go(s):
        return {t.name for t in (await s.list_tools()).tools}

    names = asyncio.run(_session(go))
    assert {"frameproof_index", "frameproof_status", "frameproof_report", "frameproof_search",
            "frameproof_frames", "frameproof_caption", "frameproof_verify"} <= names


def test_поиск_кадр_картинкой_и_проверка(index):
    async def go(s):
        search = await s.call_tool("frameproof_search", {"index_folder": index, "query": "pricing"})
        frames = await s.call_tool("frameproof_frames", {"index_folder": index, "ids": "f0000"})
        verify = await s.call_tool("frameproof_verify", {
            "index_folder": index,
            "answer": "Index: idx_00000000\n- The screen shows a pricing table [0:10 / f0000].\n"})
        return search, frames, verify

    search, frames, verify = asyncio.run(_session(go))
    assert "f0000" in _text(search)
    images = [c for c in frames.content if c.type == "image"]
    mime = getattr(images[0], "mime_type", None) or getattr(images[0], "mimeType", None)
    assert len(images) == 1 and mime in ("image/jpeg", "image/jpg")
    # Кадр выдан через MCP, значит записан в журнал: verify не ругается NEVER_OPENED.
    out = _text(verify)
    assert "✓ [0:10 / f0000]" in out and "NEVER_OPENED" not in out
    assert "plan=true" in out and "--plan" not in out, out


def test_проверка_ответа_из_файла(index, tmp_path):
    answer = tmp_path / "answer.md"
    answer.write_text("Index: idx_00000000\n- Pricing table [0:10 / f0009].\n", encoding="utf-8")

    async def go(s):
        return await s.call_tool("frameproof_verify", {"index_folder": index, "answer": str(answer)})

    out = _text(asyncio.run(_session(go)))
    assert "f0009" in out and "✓ [0:10 / f0009]" not in out, out


def test_индекс_через_mcp_и_статус(tmp_path):
    """Сквозной путь: frameproof_index запускает CLI, frameproof_status видит итог."""
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("нет ffmpeg")
    video = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=duration=4:size=320x240:rate=10", str(video)], check=True)
    out = tmp_path / "idx"

    async def go(s):
        first = await s.call_tool("frameproof_index", {
            "target": str(video), "ocr": False, "out": str(out), "wait_seconds": 120})
        bad = await s.call_tool("frameproof_index", {"target": str(tmp_path / "nope.mp4")})
        status = await s.call_tool("frameproof_status", {"index_folder": str(out)})
        return first, bad, status

    first, bad, status = asyncio.run(_session(go))
    assert "file not found" in _text(bad)
    assert not (tmp_path / "nope").exists()
    assert "the index is ready" in _text(status), _text(first) + "\n---\n" + _text(status)
    assert (out / "index.json").exists()


def test_индекс_папки_без_индекса(tmp_path):
    async def go(s):
        return await s.call_tool("frameproof_report", {"index_folder": str(tmp_path)})

    assert "no index" in _text(asyncio.run(_session(go)))


def test_параллельные_вызовы_не_путают_вывод(index):
    async def go(s):
        calls = []
        for _ in range(6):
            calls.append(s.call_tool("frameproof_report", {"index_folder": index}))
            calls.append(s.call_tool("frameproof_search", {"index_folder": index, "query": "pricing"}))
            calls.append(s.call_tool("frameproof_frames", {"index_folder": index, "ids": "f0000"}))
        return await asyncio.gather(*calls)

    results = asyncio.run(_session(go))
    for n, r in enumerate(results):
        kind = n % 3
        text = _text(r)
        if kind == 0:
            assert "COVERAGE" in text and "f0000" not in text, text
        elif kind == 1:
            assert "screen: pricing table" in text, text
        else:
            assert len([c for c in r.content if c.type == "image"]) == 1, text


def test_кадр_с_пробелом_в_пути(tmp_path):
    import shutil

    src = tmp_path / "src"
    src.mkdir()
    # Тот же индекс, но в папке с пробелом в имени.
    d = tmp_path / "with space" / "idx"
    d.parent.mkdir()
    shutil.copytree(_build(src), d)

    async def go(s):
        return await s.call_tool("frameproof_frames", {"index_folder": str(d), "ids": "f0000"})

    r = asyncio.run(_session(go))
    assert len([c for c in r.content if c.type == "image"]) == 1, _text(r)


def test_кадры_только_из_папки_индекса(index, tmp_path):
    """Путь в заметке агента не превращается в выданную картинку."""
    import shutil

    outside = tmp_path / "outside_secret.jpg"
    shutil.copy(os.path.join(index, "frames", "f0000.jpg"), outside)

    async def go(s):
        await s.call_tool("frameproof_caption", {
            "index_folder": index, "frame_id": "f0000", "text": f"{outside}  (x)"})
        return await s.call_tool("frameproof_frames", {"index_folder": index, "ids": "f0000"})

    r = asyncio.run(_session(go))
    assert len([c for c in r.content if c.type == "image"]) == 1, _text(r)


def test_подсказки_ведут_на_инструменты(index):
    async def go(s):
        return await s.call_tool("frameproof_search", {"index_folder": index, "query": "pricing"})

    out = _text(asyncio.run(_session(go)))
    assert "frameproof_frames (at=" in out and "--out" not in out, out


def test_подсказки_не_трогают_речь_и_экран(index):
    """Если в видео показана команда frameproof, строка результата остается как есть."""
    seg = os.path.join(index, "segments.jsonl")
    with open(seg, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"i": 1, "t0": 20.0, "t1": 25.0,
                             "text": "type frameproof frames --at 1:00 --out x tail-survives"}) + "\n")

    async def go(s):
        return await s.call_tool("frameproof_search", {"index_folder": index, "query": "tail-survives"})

    out = _text(asyncio.run(_session(go)))
    assert "tail-survives" in out, out
