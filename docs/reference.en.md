[🇷🇺 Русский](reference.ru.md) · 🇬🇧 English · [← back to the short README](../README.en.md)

# FrameProof: full reference

The short description, install steps and the comparison are in the [README](../README.en.md). This page has the details: how the index works, what the commands print, all `verify` codes, Kinescope, Windows and Linux, all flags and the limits.

## What it does

Ask Claude Code to "watch this tutorial" and it samples frames on a scene-change
threshold. On a screencast that threshold cannot fire. A tool may warn that coverage
is sparse, but it will not tell you WHERE the hole is — so the agent cannot tell
"few frames" from "no frames for twenty minutes straight".

`frameproof` builds an index instead: frame ↔ timestamp ↔ spoken line. It searches
speech **and on-screen text**, hands over pictures only when asked, and can audit its
own answer afterwards.

```
   video   YouTube · Kinescope · Loom · Zoom recording · local mp4
     │
     ▼
  ┌──────────────────────────────────────────────────────────────┐
  │  index    per-cell change detection (not a global threshold) │
  │           + speech anchors ("look here", "see this")         │
  │           + gap fill on a grid — no stretch over --max-gap    │
  │           + OCR on a separate full-resolution copy            │
  └──────────────────────────────────────────────────────────────┘
     │
     │   index.json · segments.jsonl · frames.jsonl · frames/*.jpg
     │
     ├─► search   [9:57 / f0050] screen: OpenRouter • cheaper direct
     │            ⚠ 1 gap near your hit: 15:00–18:00          no images
     │
     ├─► frames   [18:38 / f0097] frames/f0097.jpg (1196 tokens)
     │                                        images — this one only
     │
     └─► verify   FRAME_NOT_FOUND · TIME_MISMATCH · NEVER_OPENED · UNTAGGED
                                    11 codes, zero model calls     
```

```bash
pip install "frameproof[net]"   # [net] adds yt-dlp, which links need
frameproof index "https://youtube.com/watch?v=..." --ocr
```

## Why the threshold cannot work

ffmpeg's `scene` filter measures the **mean** delta across the whole frame. Measured on
ffmpeg 8.0.1 with real terminal colours (`#cccccc` on `#1e1e1e`, 640×360):

| what changed on screen | scene score | threshold 0.3 |
|---|---|---|
| one full-width line of text | 0.0579 | no |
| three lines | 0.149 | no |
| half the screen | 0.745 | yes |

Real glyphs cover 10–15 % of a line's area, so a typed command scores around
**0.006 — off by a factor of about 40**. Lowering the threshold does not help: what
rescues a screencast buries a fast-cut video under thousands of frames.

`frameproof` measures the **fraction of changed pixels per grid cell**, calibrated
against each cell's own baseline. A cell that moves constantly — the presenter's
webcam, a running timer, a cursor — is suppressed automatically. A cell that stays
quiet most of the video and then changes is an event. The median tells those apart,
not the amplitude: a slide and a terminal change in bursts against long stillness,
a camera changes continuously.

### The coverage rule

**No stretch of the timeline is left without a frame for longer than `--max-gap`
seconds** (15 by default). When the detectors stay silent, frames are placed on a
grid — `_fill_gaps()` in `select.py`. Thinning down to the frame cap physically
cannot break it: in `_thin()` a frame whose removal would produce `new_gap > max_gap`
is skipped by `continue` and never considered.

And when the coverage rule cannot be met, the tool **says so**:

```
покрытие: 97 % — 2 участка без кадров (57 с). НЕ утверждай, что показано на экране в них.
    БЕЗ КАДРА  25:30 – 25:59   (29 с)
```

Silent blindness is worse than an honest "I did not look here".

## Benchmark

The benchmark from 5 December 2026 (three videos, claude-video 0.3.2, claude-real-video 0.10.8) is in [bench/RESULTS.md](../bench/RESULTS.md). The README shows the summary.

## Who this is for

| you are | the pain | what you get |
|---|---|---|
| **A developer** having an agent watch a tutorial for an unfamiliar tool | The agent confidently names a command that was never on screen, and checking costs more than doing the work yourself | Every screen claim carries `[MM:SS / fNNNN]`, and `frameproof verify` checks it with arithmetic — including "the frame exists but was never shown to the agent" |
| **A reviewer or news creator** covering other people's videos | Citing a video means watching all of it and typing timestamps by hand; a transcript retelling lies exactly where it matters — numbers, UI, code on screen | Search runs over speech AND on-screen text (SQLite FTS5 trigrams, so inflected languages just work); a frame loads only for the moment you name |
| **Someone studying from a paid course** on Kinescope | `yt-dlp` refuses the host — the extractor request has been open since 2022, and handing it the manifest makes it estimate 96 GiB for a 121 MB lecture | Our own fetch: the server honours any byte range, downloaded in 32 MB chunks with resume. End-to-end run on an 82-minute lecture: 497 frames, no stretch over 15 s without a frame |
| **Whoever writes up calls and internal meetings** | An NDA Zoom recording cannot go to the cloud. Since 0.3.0 claude-video can transcribe locally, but with a Gemini key it uploads the whole video to Google. And a call is not only sound: the screen share, the table, the diagram | Zero API keys, no cloud mode at all. `--from 40:00 --to 55:00` indexes just the part you need. After `index`, `search` and `frames` work with the network unplugged. Caveat: whatever frames and lines the agent reads do reach the agent's own model provider |
| **Support and QA** triaging a customer's screen recording | Twenty minutes of screencast and "it broke somewhere here". The scene threshold cannot fire on a screencast, so automation returns three frames from the intro and outro | Per-cell change detection against each cell's own baseline: a new terminal line clears the 0.015 threshold comfortably, while a twitching webcam or cursor is masked as noise |
| **A technical writer** needing screenshots from someone else's demo | A screenshot without a timestamp proves nothing, and a frame from mid-animation is useless — the line is half-typed, the slide is still sliding in | The frame is taken **after** the picture settles (quiet threshold 0.004): the last frame of a burst carries the most finished text. Hence 3.6 reliable terms per frame against 1.7 |
| **Whoever has to check someone else's write-up** — editor, compliance, supervisor | An LLM summary looks equally convincing whether it is right or invented, so verifying means watching the video yourself | Two layers. Mechanical: `verify` catches an invented frame, a drifted timestamp, a moment inside a coverage gap, a quote absent from the frame's OCR. Semantic: a blind subagent sees ONLY the frame and the claim, and its job is to refute |

## Install

```bash
pip install frameproof          # core
pip install "frameproof[net]"   # + yt-dlp for links
pip install "frameproof[mlx]"   # + fast local transcription on Apple Silicon
```

```bash
frameproof doctor               # what is available, what is missing
frameproof install --for auto   # skill, reviewer and MCP into agent hosts
```

```bash
npx skills add edvardgrishin27/frameproof -g   # Cursor, Copilot and other hosts
```

> We tested Claude Code, Codex, Antigravity and DeepSeek Harness live; see
> [Agent hosts and MCP](#agent-hosts-and-mcp). We did not test Cursor or Copilot.

Requires `ffmpeg`. Everything else is optional and degrades gracefully.
**No API keys, ever.**

## Three commands, on purpose

| command | what it does | images |
|---|---|---|
| `index` | builds the index, prints coverage | none |
| `search` | searches speech **and on-screen text**, and names the gaps next to what it found | none |
| `frames` | returns images | yes — the only one |

This is a split at the command level, not advice in the documentation. If search could
return pictures, the savings would vanish on the first query: a 1280×720 frame costs
about 1196 visual tokens, while the transcript of an hour is about 50 KB. Most questions
are answered without loading a single image.

```bash
frameproof search "openrouter" --out ~/.frameproof/hermes
# [9:57 / f0050] screen: ... OpenRouter • дешевле напрямую ...

frameproof frames --at 18:38 --out ~/.frameproof/hermes
# [18:38 / f0097] ~/.frameproof/hermes/frames/f0097.jpg  (1196 токенов)
#
# 1 кадр, примерно 1196 визуальных токенов.
```

Search is substring-based, over trigrams. Every query word must match, in any order,
by a rough stem: "таблица" finds "таблицу", `memories` finds "memory". Ё and е are the
same letter here. When there are more hits than the limit, output says so:
"показано 20 из 27". Queries shorter than three characters (`AI`,
`v2`) are below trigram resolution, so a direct line scan handles those. No vector
index, no external service.

### Search tells you where it could not look

A hit is an answer. It is not the whole answer if part of the recording has no frames
at all, so `search` ends with the gaps sitting near the hit:

```
[12:30 / seg#1] speech: цена подписки двадцать долларов

1 совпадение. Ни одной картинки не загружено.

⚠ рядом с найденным 1 участок без кадров: 15:00–18:00
  Ответ мог быть и там. Проверьте: frameproof report --out ~/.frameproof/hermes
```

`gaps_near_hits()` measures distance from every gap to the nearest hit, so this is a
caveat about YOUR answer, not general statistics: a gap forty minutes away from
everything you found stays quiet.

## Two speed tiers

```bash
frameproof index <url> --fast     # 1 second
frameproof index <url>            # 32 seconds, frames land better
```

`--fast` takes candidates from keyframes instead of decoding the whole video.
Measured on the same 38-minute tutorial:

| mode | frames | reliable on-screen terms | per frame | time |
|---|---|---|---|---|
| `--fast` | 231 | 672 | 2.9 | **1.1 s** |
| default | 225 | **789** | **3.5** | 32 s |

The fast tier returns 85 % of the information for 3 % of the time. The trade is honest:
frames land where the encoder put a keyframe, not where the thought on screen finished.

The frame budget scales with duration instead of being a constant: a one-minute clip
gets 40, a 38-minute tutorial 231, a three-hour lecture 600.

## A citation you can check

`[18:38 / f0097]` is not decoration. It points at a row of the index, and arithmetic
checks it:

```bash
frameproof verify answer.md --out ~/.frameproof/hermes
```

```
✗ [20:00 / f9999] The memory architecture diagram is on screen.
      FAIL  FRAME_NOT_FOUND: no frame f9999 in the index — the reference is invented
✗ [5:00 / f0097] Here he opens the router settings.
      FAIL  TIME_MISMATCH: the tag says 5:00, frame f0097 was taken at 18:38
?  [29:31 / f0160] A list of ten skills is shown.
      WARN  NEVER_OPENED: the frame exists but `frames` never served it —
            the claim looks made without looking
```

Eleven checks, zero model calls: broken references (`FRAME_NOT_FOUND`, `TIME_MISMATCH`,
`BAD_TIMECODE`), another index build (`INDEX_MISMATCH`), moments with no frames
(`IN_COVERAGE_GAP`, `OUTSIDE_WINDOW`), **frames never served** (`NEVER_OPENED`), quotes
missing from the frame and from nearby speech (`QUOTE_NOT_ON_SCREEN`,
`QUOTE_NOT_IN_SPEECH`), quotes with nothing to check against (`QUOTE_UNCHECKED`), and
screen claims with no tag at all (`UNTAGGED`). A quote word that is absent even with a
typo fails the quote; one wrong letter in a long word is treated as an OCR slip.

`NEVER_OPENED` is possible only because serving and indexing are separate: `_log_served()`
appends every delivered frame id to `served.jsonl`. Honest limit: the log knows what
`frames` served, not whether the agent opened the image.

## A blind second look

Meaning is beyond arithmetic. For that there is a separate subagent that gets a numbered
list of claims with frame paths — not the user's question, not the author's reasoning.
It is declared with `tools: Read` and its job is to refute. Honest limit: the claims come
as one list and `Read` can open any file, so the blindness is held by instructions, not
by a sandbox. Doubtful claims go first.

```bash
frameproof verify answer.md --out <index> --plan   # tasks carrying no context at all
```

It runs **only when explicitly asked**. Refuted claims are **flagged, not deleted**:
measured adversarial panels raise false alarms on up to a third of correct claims, so
the call stays with the human. This is a tool for a person, not an automatic filter.

## Kinescope

A Russian video host carrying courses and webinars. `yt-dlp` cannot fetch it: the
extractor request has been open since 2022 and the page returns "Unsupported URL".
Handing it the manifest directly does not help either — 1243 "segments" point at one
file through byte ranges, and the downloader reads `media` while ignoring `mediaRange`.
Measured on an 82-minute lecture: `yt-dlp` estimated **96 GiB** for a video that weighs
**121 MB** ([yt-dlp#12687](https://github.com/yt-dlp/yt-dlp/issues/12687)).

So the fetch is our own, and it is simpler: the server honours any range asked of it,
so the whole file is addressable directly.

```bash
frameproof index "https://kinescope.io/embed/<id>" --ocr
```

Some videos sit behind a signed link: without `expires` and `sign` the manifest returns
403 in DASH and HLS alike. Pass the URL whole, parameters included; if it has none, they
are looked up on the player page. Downloads run in 32 MB chunks with resume — the server
drops a single large request, and a partial file survives both the drop and a restart.

Audio sits in the manifest under a different shape — `BaseURL` plus byte ranges — and is
fetched alongside the video. DASH carries no subtitles, but some videos have a ready
track in the HLS manifest of the same video: when one is found it is used and the audio
is not downloaded at all. Auto-generated tracks are flagged as such — the host serves
ASR, and ASR is wrong sometimes.

ClearKey-encrypted videos are refused out loud rather than half downloaded: decryption
needs `mp4decrypt` from Bento4, a separate binary we do not ship.

On YouTube: when the server answers 403 for the chosen format — which happens per
format, not per video — the tool walks the remaining ones down to lower resolution.
Updating `yt-dlp` helps too, and the tool warns when the installed version is more than
four months old. If every format returns 403, YouTube is asking for a login, and
`--cookies-from-browser <browser>` uses a live session — that is access to your account,
not an anonymous download, so keep a separate one for it.

## Off the Mac

`--ocr` selects the text recognizer itself. `frameproof doctor` shows which one it found.

| System | Engine | What you install |
|---|---|---|
| macOS | Apple Vision | nothing; `swiftc` comes with Xcode Command Line Tools (`xcode-select --install`) |
| Windows 10 and 11 | Windows.Media.Ocr, part of Windows | nothing; the pywinrt packages are installed with FrameProof |
| Linux, or macOS without Xcode | tesseract | `sudo apt install tesseract-ocr tesseract-ocr-rus` (Debian, Ubuntu) |

All three work offline and send nothing to the network.

- **Windows** uses the Russian recognition language if it is installed (it also reads
  Latin text), else the languages of your profile. To add a language: Settings, Time &
  language, Language & region.
- **tesseract** uses `rus+eng` if these languages are installed, else the first installed
  language. FrameProof gives it a copy of the frame that is at least 2560 px wide and
  removes words with a confidence below 60. On 7 frames of a screencast, these two
  settings gave 0.64 of the words that Apple Vision found, with 30 extra words; without them,
  0.55 with 195 extra words. tesseract is slower: approximately 2 to 5 seconds for each frame on
  each CPU core, so 300 frames take a few minutes on 8 cores.
- To select the language: `FRAMEPROOF_OCR_LANG` (for example `ru`, `en-US` on Windows,
  `rus+eng` for tesseract).

Your own recognizer, or your own subtitles instead of transcription:

```bash
# your own recognizer: takes image paths, prints "path<TAB>text"
frameproof index video.mp4 --ocr --ocr-command "my-ocr --fast"

# your own subtitles instead of transcription: .vtt, .srt or .json3
frameproof index video.mp4 --subs speech.srt
```

`--ocr-command` uses the same contract as the built-in recognizers in
`frameproof/contrib/`. Reply in UTF-8; a reply in the system ANSI encoding is also
accepted.

On resolution. Display frames are scaled down to `--width` (1280 is a token-cost
decision), and small interface text does not survive that: the same frame of a GitHub
page yielded one word at 1280 and full filenames and commit lines at 2560. Recognition
therefore runs on a separate full-resolution copy that is deleted right after, controlled
by `--ocr-width`. What you show stays cheap.

## Agent hosts and MCP

```bash
pip install "frameproof[net,mcp]"
frameproof install --for auto            # all hosts found
frameproof install --for codex,dsh       # or by name: claude, codex, antigravity, dsh
frameproof install --for all --dry-run   # only show what goes where
```

| Host | Skill | Reviewer agent | MCP server |
|---|---|---|---|
| Claude Code | `~/.claude/skills/frameproof` (link) | `~/.claude/agents/frameproof-adversary.md` | `claude mcp add --scope user` |
| Codex | `~/.agents/skills/frameproof` (copy) | `$CODEX_HOME/agents/frameproof-adversary.toml`, no shell, apps or plugins | `codex mcp add` |
| Antigravity | `~/.gemini/config/skills/frameproof` (copy) | `~/.gemini/config/agents/frameproof-adversary.md`, `read_file` only | `~/.gemini/config/mcp_config.json` |
| DeepSeek Harness | `~/.agents/skills/frameproof` (shared with Codex) | no agent files: the skill starts a subagent with `references/adversary.md` | an `@deepseek-ai/dsh-mcp-client` row in `$DSH_HOME/cordis.patch.yml` |

The paths come from the official documentation of each host on 2026-12-05. Before it
changes `mcp_config.json` or `cordis.patch.yml`, install keeps a `*.frameproof-backup` copy.
It does not replace an existing install without `--force`. The MCP server starts with an
absolute Python path, because apps started from the Dock do not see the terminal PATH.

**MCP tools:** `frameproof_index` (builds the index in a separate process and waits up to
45 s; if it is not ready, it returns the index folder), `frameproof_status`,
`frameproof_report`, `frameproof_search`, `frameproof_frames` (returns the frames as images
and logs them like the CLI), `frameproof_caption`, `frameproof_verify` (takes the answer text
or a file path).

**Output language.** The program writes in English or Russian: the `--ui-lang ru|en` flag,
the `FRAMEPROOF_LANG` variable. If you set neither, the program uses the system language (on macOS, apps started from the
Dock use the language from the system settings). `--lang` of `index` is the speech
transcription language, not the UI language. The skill is installed in the same language.

**Live tests on 2026-12-05:**
- Claude Code 2.1.327: `frameproof install --for claude` ran `claude mcp add --scope user`;
  the server status was Connected. Through it, the agent opened a frame as an image; the
  answer passed `verify`.
- Antigravity CLI 1.5.25: through MCP, built the index of a local file, searched, opened
  frames as images, `verify` with no failures. The `frameproof-adversary` reviewer opened the
  frames with `read_file`, confirmed the correct claim and refuted the false one.
- DeepSeek Harness 0.3.0-rc.2 (app, tested 2026-12-16, model V4.1 Flash): through MCP, built
  the index of a video with no text, opened two frames as images, named the shapes, their
  number and colors correctly, `verify` with no failures. The V4 Pro model declares no image
  input: with it, the agent answers from speech and screen text. The second look on frames
  with V4.1 Flash is not tested.
- Codex 0.153.4 (`codex exec`, model gpt-6-astra): through MCP, built the index of a local
  file, searched, got the frames as images; both answers were correct, `verify` with no
  failures. Through the skill and the CLI, the answer was also correct and passed `verify`,
  but the log has no image view: the answer can come from the screen text. For the second
  look, the main agent called `spawn_agent` with the type `frameproof-adversary` and no
  conversation history; the subagent opened both frames with `view_image`, confirmed the
  correct claim and refuted the false one.

## Use in Claude Code

After `frameproof install`, just ask: *"watch this video and tell me which command he
shows at 4:12"*. The skill enforces one rule the agent cannot skip:

> Never claim what was on screen without having seen a frame. Every statement about
> the screen carries a `[MM:SS / fNNNN]` tag so a human can check it.

Every headline claim is tied to a command that checks it: `pytest -k потолок` — that a
missed coverage rule is stated out loud; `pytest -k скринкаст` — that transitions are caught
where the threshold is blind; `pytest -k голова` — that a constantly moving camera is not
a transition; `pytest -k токен` — that the token formula matches six control values from
Anthropic's official table.

## Honest limits

The full list is in [CLAIMS.md](../CLAIMS.md). The short version:

- **One author.** Other tools have more users, forks and marketplace plugins.
- **The benchmark from 5 December 2026 uses three videos** (a screencast, a lecture with
  slides, an edited video) against claude-video 0.3.2 and claude-real-video 0.10.8. Three
  videos are not sufficient for general conclusions. See [bench/RESULTS.md](../bench/RESULTS.md).
- **The best claude-video mode has better coverage:** with no frame limit and no dedup, it
  gives a 0:07 gap against our 0:14, in 1 second. Our advantage is narrow: their result
  needs two flags.
- **The default is slow:** approximately 45 seconds for a 38-minute video, against 1 second
  for claude-video `efficient`. `--fast` decreases this to approximately 1 second, but you
  lose part of the information.
- **Cheaper only up to a point**: break-even is around 20 frames shown per session.
  Anyone paging honestly through a whole video pays more here. A contact sheet
  (`frames --sheet`, 16 thumbnails for the price of one frame) covers part of that case,
  but its savings were never measured, so no number is claimed here.
- **Cursor and Copilot are not tested live.** Claude Code, Codex, Antigravity and DeepSeek
  Harness are; see [Agent hosts and MCP](#agent-hosts-and-mcp).
- **Grew on a MacBook.** Text recognition is now built in on all three systems, and CI
  makes each engine read a real image with text on macOS, Windows and Linux. But we did not
  measure the quality on Windows, and tesseract on Linux reads less than Apple Vision (see
  the OCR section). Local speech transcription is still fast only on Apple Silicon
  (mlx-whisper); on other systems, use `openai-whisper` or your own subtitles (`--subs`).
- **Kinescope rests on one public video** — no encryption, no signature. Chunked
  download over a *signed* link has never run live: the person who held such a link hit
  a 410 before reaching it. ClearKey videos are refused on principle.
- **The blind reviewer is noisy** — a third false alarms on correct claims. It never
  runs on its own and never deletes anything. Selling it as "automatic verification"
  would be a lie.
- **No speaker diarisation, no web UI, no search across all videos.** Other tools have them.

Russian reference: [reference.ru.md](reference.ru.md)

MIT, see [LICENSE](../LICENSE).
