---
name: frameproof
description: Watches a video (YouTube, Loom, Kinescope, Zoom recording, local mp4) and answers questions about it with a frame at least every 15 seconds and a frame reference for each screen claim. Searches speech and screen text offline, opens frames only on request, and checks each [MM:SS / fNNNN] tag with frameproof verify. Use it for "watch this video", "what is on the screen at 4:12", "find the moment where", "make notes or an article from this video".
allowed-tools: Bash(frameproof:*) Bash(python3 -m frameproof:*) Read Grep Glob
---

# FrameProof: watch a video and prove what you saw

## The main rule

**Never say what was on the screen if you did not see the frame.**

The index report shows the coverage. If the report names a stretch with no frame
("NO FRAME", or "БЕЗ КАДРА" in Russian output), say so directly: "there is no frame here; from the audio: ...".
A guess given as an observation makes the whole answer worthless.

**Each claim about the screen gets a tag `[MM:SS / fNNNN]`.** `frameproof verify` checks
each tag against the index without a model. An invented reference is found by arithmetic.

Answer in the language of the person. The program output can be Russian or English;
`--ui-lang en` or `FRAMEPROOF_LANG=en` selects English.

## Two ways to work

- **MCP tools** (if your host shows `frameproof` MCP tools such as `frameproof_index`,
  `frameproof_search`, `frameproof_frames`, `frameproof_verify`): use them. The frames tool
  returns the images directly.
- **Command line**: run the `frameproof` commands below in the shell, then open the frame
  files that `frames` prints with your image or file viewing tool.

The steps are the same for both.

**If your model cannot view images** (for example, DeepSeek V4 Pro; DeepSeek V4.1 Flash can
view them), say so to the person. If you are not sure, open one frame and check. Without images, use the screen text from
search and from `frames.jsonl` (field `ocr`) only for text claims, and do not claim that
you saw the layout, colors or pictures. The blind second look (step 7) also needs a model
that can view images; without one, say that it was not possible.

## Steps

### 1. Index

```bash
frameproof index "<link or path>" --ocr
```

A one-hour video takes several minutes. Use a 10-minute timeout or run it in the
background and wait for the end.

Read the coverage report first: number of frames, longest stretch with no frame, and the
stretches with no frame. The last lines of the output give:
- the build tag `Index: idx_…` (`Индекс: idx_…` in Russian output). Put it on the first
  line of your answer (step 5);
- the index folder. Use it as `--out` in all other commands.

`--ocr` reads the text on the frames, offline: Apple Vision on macOS, Windows.Media.Ocr
on Windows, tesseract on Linux if it is installed. Then commands, file names and URLs on
the screen are found by search, with no images. If the index output says that there is no
text recognizer, tell the person to run `frameproof doctor`.

Useful flags: `--max-gap 10` (denser coverage), `--max-frames 400` (long video),
`--lang en` (speech language if there are no subtitles), `--from 40:00 --to 55:00`
(only a part of a long recording; timestamps stay relative to the video start),
`--subs speech.srt` (subtitles next to the video: faster and more accurate).

### 2. Read the map

Read `<index>/index.json`. It is small. It has the duration, the frame count, the
transcript source and the `coverage` block.

### 3. Search with text, not with images

```bash
frameproof search "<query>" --out <index>
```

It searches the speech and the screen text and prints lines with timestamps. **No
images, no visual tokens.** Most questions end here.

All query words must match, in any order, by word stem. Results are in time order. If the
output says "showing 20 of N", these are the earliest; use `--limit N` for all. Do not say
"the topic is only at the start" before you see all results.

For complex queries, search `<index>/segments.jsonl` (speech) and `<index>/frames.jsonl`
(screen text, field `ocr`) with grep.

### 4. Open frames only when you must

```bash
frameproof frames --at 4:12 --out <index>                       # nearest frame
frameproof frames --at 4:12 --exact --out <index>               # a frame exactly at 4:12
frameproof frames --ids f0043,f0044 --out <index>               # specific frames
frameproof frames --sheet --from 10:00 --to 14:00 --out <index> # 16 thumbnails of a part
```

The nearest frame can be 8 to 15 seconds from the moment. For an exact second, use
`--exact`. A sheet costs as much as one frame: use it to choose frames, not to read text.

This is the only command that gives images. Open the printed paths with your image or file
viewing tool.

**Open only the paths that `frames` printed.** It keeps a log, and `verify` uses it to
find claims about frames that nobody opened (`NEVER_OPENED`).

After you see a frame that you will need again, save a note:

```bash
frameproof caption f0043 "pricing table: Free, Pro $20, Team" --out <index>
```

Search finds the note, marked as an agent note. It is not evidence: still tag the claim
with the frame.

**Budget: 4 to 8 frames at a time.** One 1280×720 frame costs approximately 1,196 visual
tokens.

### 5. Answer with evidence

Put the build tag from `index` on the first line:

> Index: idx_4e5d567f

Then `verify` can tell an answer for another build of the index from invented references.

A claim about the screen:

> At 18:38 the screen shows the model routing table: MAIN is expensive and smart,
> AUXILIARY is cheap and fast. `[18:38 / f0097]`

For an article or notes, insert frames as images from the paths that `frames` gave, with
the timestamp next to each one.

A screen claim with no tag gets `UNTAGGED`: it cannot be checked. For things known only
from the audio, write "from the audio" and use a time tag `[MM:SS]`.

### 6. Check the answer

The mechanical check is free and fast. Run it on any answer longer than two paragraphs:

```bash
frameproof verify <answer-file.md> --out <index>
```

It does not check meaning. It checks each reference: the frame exists, its time matches,
the moment is not in a stretch with no frame, the frame was given by `frames`, and the
quoted text is in the frame text or in the speech near it.

`FAIL` is a broken reference: fix it. `WARN` is a question: open the frame and look.

Frequent codes:
- `FRAME_NOT_FOUND`, `TIME_MISMATCH`, `BAD_TIMECODE`: the tag is broken. Fix it.
- `IN_COVERAGE_GAP`, `OUTSIDE_WINDOW`: there is no frame at that moment. Write "no frame;
  from the audio: ...".
- `NEVER_OPENED`: `frames` did not give this frame. Open it and look.
- `QUOTE_NOT_ON_SCREEN`, `QUOTE_NOT_IN_SPEECH`: the quote is not in the frame text or in
  the speech near it.
- `QUOTE_UNCHECKED`: nothing to check the quote with (index without `--ocr`). Look yourself.
- `UNTAGGED`: a screen claim with no tag.

### 7. Blind second look: only when the person asks

When the person says "check the answer", "are you sure you saw this", run the adversarial
check:

```bash
frameproof verify <file> --out <index> --plan
```

It prints JSON tasks. Give them to one reviewer in one call:
- if your host has the `frameproof-adversary` agent, delegate to it;
- if not, start one subagent with the instructions in `references/adversary.md` of this
  skill. Use a subagent that does not see this conversation and can view images.

**Give the reviewer only the numbered claims and frame paths from the JSON.** Do not give
the question, your reasoning, the rest of the answer, or a hint about the expected
verdict. A reviewer that knows the expected answer only confirms it.

Verdicts:
- `CONFIRMED`: keep the claim.
- `REFUTED`: **mark it, do not delete it**: `[not confirmed by the second look: <reason>]`.
  Reviewers often refute correct claims, so the person decides.
- `UNSUPPORTED`: say honestly that the frame does not show it.

Do not run this pass on your own after each answer. It costs tokens and time.

## Do not

- **Do not retell the transcript and call it a screen analysis.** Speech and screen
  differ: the speaker says "open router", the screen says
  `openrouter/pareto-code (min_coding_score 0.65)`. Only frames and OCR have the second.
- **Do not load frames in batches "just in case".** Search first, then open specific frames.
- **Do not give OCR text as the exact code.** OCR confuses punctuation (`[main` becomes
  `Imain`). Use OCR to FIND the frame, then read the frame yourself.
- **Do not hide stretches with no frame.** If the report names them, tell the person.

## If something is missing

```bash
frameproof doctor
```

It shows what is installed. Required: `ffmpeg` and `numpy`. `yt-dlp` only for links.
Transcription: `mlx-whisper` (Apple Silicon) or `openai-whisper` (any system). No API keys.
