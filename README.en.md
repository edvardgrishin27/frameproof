[🇷🇺 Русский](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/README.md) · 🇬🇧 English · [🇨🇳 中文](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/README.zh.md) · [🇪🇸 Español](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/README.es.md)

![FrameProof: on a 38:32 screencast, claude-video in its default mode has 20:51 with no frame, FrameProof has at most 0:14](https://raw.githubusercontent.com/edvardgrishin27/frameproof/v0.9.2/docs/og.en.png)

# FrameProof

**FrameProof lets an AI agent watch a video. By default, the agent gets a frame at least
every 15 seconds, and you can check each frame reference in its answer with one command.**

[![PyPI](https://img.shields.io/pypi/v/frameproof?color=1f6feb)](https://pypi.org/project/frameproof/)
[![tests](https://github.com/edvardgrishin27/frameproof/actions/workflows/ci.yml/badge.svg)](https://github.com/edvardgrishin27/frameproof/actions/workflows/ci.yml)
[![python](https://img.shields.io/badge/python-3.10%2B-3776ab)](#install)
[![API keys](https://img.shields.io/badge/API%20keys-none-555555)](#limits)
[![license](https://img.shields.io/badge/license-MIT-97ca00)](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/LICENSE)

YouTube · Loom · Kinescope · Zoom recording · local mp4 · Claude Code · Codex · Antigravity · DeepSeek Harness

## Try it

```bash
pip install "frameproof[net,mcp]"
frameproof install --for auto
```

`--for auto` installs the skill, the reviewer agent and the MCP server into each agent host
that it finds: Claude Code, Codex, Antigravity, DeepSeek Harness. Restart the host, then give
the agent a normal request:

> watch https://youtube.com/watch?v=... and tell me which command he types at 4:12

You need Python 3.10 or newer and `ffmpeg`. To check your system, run `frameproof doctor`.

> **For beginners.** An agent cannot watch a video on its own. Usually it gets a few dozen
> frames. On a screen recording, it then misses long parts of the video. After that, it
> describes things that it did not see. FrameProof gives the agent frames without long
> gaps. It also makes the agent refer to a specific frame. You open the reference and see
> if the agent is correct.

![Five steps in a terminal: coverage report, search, frames, the agent's answer, answer check](https://raw.githubusercontent.com/edvardgrishin27/frameproof/v0.9.2/docs/demo.en.gif)

<sub>Real FrameProof output on an 8:51 video. The agent's answer is a sample: it has 2 broken references and 1 frame that the agent did not open.</sub>

## What you get

- **The agent does not miss long parts of the video.** FrameProof takes a frame when the
  screen changes clearly. It also takes a frame at least every 15 seconds. If a frame is not
  available, the report shows the gap: `NO FRAME  25:30 – 25:59   (29 s)`.
- **You can check the answer.** Each claim about the screen has a tag, for example
  `[12:30 / f0097]`. The `frameproof verify` command finds an invented frame or an
  incorrect time. It does not call a model.
- **The video stays on your computer.** FrameProof works locally. You do not need API keys.
- **The agent does not waste your limit.** The agent searches the speech and the screen
  text without images. It opens a frame only for the moment that it needs. One frame costs
  approximately 1,200 tokens.
- **Kinescope courses.** yt-dlp has no downloader for Kinescope. FrameProof downloads these
  courses itself.

## Who it is for

- You learn from video lessons and courses, and you need exact commands and timestamps.
- You make notes from a call, and you cannot upload the recording to a cloud service.
- You write a review of a video, and you refer to specific moments.
- You examine a screen recording of a bug from a customer.

**When you do not need FrameProof:** the video is short and your question is only about the
speech. Then a transcript or claude-video is sufficient.

## Why you need it

By default, claude-video selects frames when the scene changes. On a screen recording, the
scene changes very little. A new line in a terminal is too small for a scene detector. On a
38-minute screencast, claude-video had no frame for 20 minutes and 51 seconds continuously.
claude-real-video adds frames between scene changes, but it also has gaps of up to 2 minutes
and 23 seconds.

We tested three tools on three videos on 5 December 2026. A gap means that no frame was
taken in that time. If the screen did not change, the agent lost nothing. If the screen
changed, the agent does not see the change. The benchmark does not show which case occurred.

![Frame coverage on three videos: FrameProof, claude-video and claude-real-video](https://raw.githubusercontent.com/edvardgrishin27/frameproof/v0.9.2/docs/coverage.en.png)

| Video | claude-video 0.3.2 | claude-real-video 0.10.8 | FrameProof 0.8.0 |
|---|---|---|---|
| Screencast guide, 38:32 | 19 frames, up to **20:51** with no frame | 311 frames, up to 2:23 | 231 frames, up to **0:14** |
| Talk with slides, 59:47 | 19 frames, up to **8:54** | 600 frames, up to 0:46 | 287 frames, up to **0:14** |
| Edited video, 8:51 | 100 frames, up to 2:28 | 422 frames, up to **0:09** | 53 frames, up to 0:14 |
| Time on the 38:32 screencast | 50 s | 318 s | 46 s |

All three tools are in their default mode, with the same file, on an Apple M5 Pro. On the
edited video, claude-real-video has a shorter gap than FrameProof, but it uses 8 times more
frames. With the `--text-anchors` flag that its README recommends for screen recordings, its gap on
the screencast decreases to 1:39.
In claude-video, you can manually set the `efficient` mode with a large `--max-frames` and
`--no-dedup`. On all three videos, this gives shorter gaps than FrameProof. But you must know
these three settings, and on the talk it gave 107,523 frames.

We measured version 0.8.0. Frame selection is the same in 0.9.2. For the full benchmark, the
versions and the commands to repeat it, see
[bench/RESULTS.md](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/bench/RESULTS.md).

## Where it works

| Host | What `frameproof install` adds | Live test on 2026-12-05 |
|---|---|---|
| Claude Code 2.1 | skill, reviewer agent, MCP | MCP: frames arrive as images, the answer passed `verify` |
| Codex 0.153 | skill, reviewer agent, MCP | MCP: index, search, frames as images, `verify`; the reviewer ran as a subagent, opened the frames itself and refuted a false claim |
| Antigravity 2.37 | skill, reviewer agent, MCP | in CLI 1.5 (`agy -p`) through MCP: index, search, frames, `verify`; the reviewer refuted a false claim from the frame |
| DeepSeek Harness 0.3 | skill (shared with Codex), MCP | in the app with the V4.1 Flash model: index, frames as images, `verify`; V4 Pro cannot view images, so it answers from speech and screen text |

The MCP server is for hosts where the agent cannot open an image file itself: the
`frameproof_frames` tool returns the frame in the tool result. To start it manually:
`frameproof mcp`.

In the Antigravity CLI without a UI (`agy -p`), you must allow the MCP calls in the
`permissions.allow` setting, for example `mcp(frameproof/frameproof_frames)`. The app asks
for permission itself.

## How it works

![How FrameProof works: video, index, search, frame, check](https://raw.githubusercontent.com/edvardgrishin27/frameproof/v0.9.2/docs/how.en.png)

1. **Index.** `frameproof index` takes frames and gets the subtitles or makes a local
   transcript. It can also read the text on the screen (OCR). It sends no images to the agent.
2. **Search.** `frameproof search` finds words in the speech and the screen text. It shows
   the timestamps.
3. **Frame.** `frameproof frames --at 4:12` gives the image for that moment only.
4. **Check.** `frameproof verify` compares each tag in the answer with the index.

## How it is different

Comparison as of 2026-12-05. 🔬 means "we measured it". A [doc] link goes to the author's
README at the commit we checked.

| | FrameProof 0.9.2 | claude-video 0.3.2 | claude-real-video 0.10.8 |
|---|---|---|---|
| How it selects frames by default | at each clear change on the screen, and at least every 15 s | at scene changes, up to 100 frames [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#detail-and-focus) | at scene changes, without duplicates [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| Longest stretch with no frame, 38:32 screencast | 🔬 0:14 | 🔬 20:51 | 🔬 2:23 |
| Checks the frame references in the answer | yes, `verify`, 11 codes | no | no |
| Screen text (OCR) | yes: built in on macOS and Windows, tesseract on Linux | no, the docs suggest a higher resolution [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md) | not in the free version, yes in the paid one [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| The video stays on your computer | always | in `local` mode; with a Gemini key, the video goes to Google [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#choose-an-engine) | yes [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| MCP server | yes, `frameproof mcp` | no | yes [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md#mcp-server-claude-desktop--cursor--any-mcp-client) |
| Search across all watched videos | no | no | yes, `crv-ask` [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md#memory--ask-across-everything-youve-watched) |
| Codex | skill, reviewer agent and MCP | Codex plugin [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#codex) | skill through `npx skills` [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| Kinescope | yes, its own downloader | through yt-dlp, which has no Kinescope downloader on 2026-12-05 | through yt-dlp, which has no Kinescope downloader on 2026-12-05 |

Where other tools are better: claude-real-video can search across all watched videos;
FrameProof searches one index at a time. Cloud models such as Gemini watch the full video, but you
must upload the video and use an API key.

## Check an answer

![frameproof verify on an 8:51 video: three tags match, one has an incorrect time, one frame is not in the index, one frame the agent did not open](https://raw.githubusercontent.com/edvardgrishin27/frameproof/v0.9.2/docs/verify.en.png)

```bash
frameproof verify answer.md --out ~/.frameproof/<index folder>
```

`verify` gives 11 codes and does not call a model. Six codes are failures, that is, broken
references. For example: the frame does not exist, the time is incorrect, the moment is in a
gap. Five codes are questions. For example: the quote is not on the screen, the `frames` command never gave this
frame. `verify` does not check the meaning of a frame. For this, there is a second level: a
separate reviewer agent sees only the frame and the claim, and tries to prove the claim
wrong. It starts only when you ask for it.

## Install

```bash
pip install "frameproof[net,mcp]"   # net: yt-dlp for links; mcp: the MCP server
frameproof doctor                   # shows your system and the agent hosts that it finds
frameproof install --for auto       # all hosts found; or --for codex,antigravity
```

After `pip install -U`, run `frameproof install --for auto --force` again: Codex,
Antigravity and DeepSeek Harness get a copy of the skill.

- **ffmpeg** is necessary: `brew install ffmpeg` on macOS, `sudo apt install ffmpeg` on
  Debian and Ubuntu.
- **YouTube** needs a JavaScript runtime: `deno`, `node`, `bun` or `quickjs`. To check it,
  run `frameproof doctor` and read the JS line.
- **Screen text** (`--ocr`) works without setup on macOS (Apple Vision) and Windows
  (Windows.Media.Ocr). On Linux, install tesseract: `sudo apt install tesseract-ocr`.
  To see which engine FrameProof found, run `frameproof doctor`.

Other agents that read the skill format (Cursor, Copilot):
`npx skills add edvardgrishin27/frameproof -g`. We did not test them live.

## Commands

| Command | What it does |
|---|---|
| `index` | makes the video index and shows the coverage report |
| `search` | finds words in the speech and the screen text, without images |
| `frames` | gives the frame for a moment, or a contact sheet |
| `caption` | records the agent's note about a frame |
| `report` | shows the coverage of an index |
| `verify` | checks the tags in an answer against the index |
| `doctor` | checks your system |
| `install` | adds the skill, the reviewer agent and MCP to agent hosts |
| `mcp` | starts the MCP server for agent hosts |

## Limits

- FrameProof can miss a change that starts and stops between two frames, that is, in less
  than 15 seconds.
- FrameProof does not check meaning. `verify` checks the frame reference, not the agent's
  understanding of the frame.
- FrameProof does not send the video to the network. But the agent's model sees the frames
  that the agent opens.
- The default mode is not fast. On a 38-minute video, frame selection and extraction took
  46 seconds, without download, transcription and OCR. The `--fast` flag decreases this to
  seconds, but you get fewer frames.
- The program output is in English or Russian. It uses the system language. To set English,
  use `--ui-lang en` or `FRAMEPROOF_LANG=en`.

## More information

- [Full reference](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/docs/reference.en.md):
  flags, all `verify` codes, Kinescope, Windows and Linux.
- [What we promise and how to check it](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/CLAIMS.md).
- [Benchmark against other tools](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/bench/RESULTS.md).

## License

[MIT](https://github.com/edvardgrishin27/frameproof/blob/v0.9.2/LICENSE). Author: Edvard Grishin.
