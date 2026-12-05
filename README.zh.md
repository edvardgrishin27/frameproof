[🇷🇺 Русский](README.md) · [🇬🇧 English](README.en.md) · 🇨🇳 中文 · [🇪🇸 Español](README.es.md)

![FrameProof：在一段 38:32 的录屏上，claude-video 默认模式有 20:51 没有画面，FrameProof 最长只有 0:14](docs/og.en.png)

# FrameProof

**FrameProof 让 AI 智能体能够“看”视频。默认情况下，智能体至少每 15 秒获得一帧画面，而且它在回答中引用的每一帧，你都可以用一条命令核对。**

[![PyPI](https://img.shields.io/pypi/v/frameproof?color=1f6feb)](https://pypi.org/project/frameproof/)
[![tests](https://github.com/edvardgrishin27/frameproof/actions/workflows/ci.yml/badge.svg)](https://github.com/edvardgrishin27/frameproof/actions/workflows/ci.yml)
[![python](https://img.shields.io/badge/python-3.10%2B-3776ab)](#安装)
[![API keys](https://img.shields.io/badge/API%20keys-none-555555)](#局限)
[![license](https://img.shields.io/badge/license-MIT-97ca00)](LICENSE)

YouTube · Loom · Kinescope · Zoom 录像 · 本地 mp4 · Claude Code · Codex · Antigravity · DeepSeek Harness

## 快速试用

```bash
pip install "frameproof[net,mcp]"
frameproof install --for auto
```

`--for auto` 会把技能（skill）、审查智能体和 MCP 服务器安装到它找到的每个智能体环境中：
Claude Code、Codex、Antigravity、DeepSeek Harness。重启智能体环境，然后像平常一样提出请求：

> 看一下 `https://youtube.com/watch?v=...`，告诉我他在 4:12 输入了什么命令

需要 Python 3.10 或更高版本以及 `ffmpeg`。检查系统环境：`frameproof doctor`。

> **给新手的说明。** 智能体自己无法观看视频。通常它只能拿到几十帧画面。在录屏视频上，
> 这意味着它会错过视频中很长的片段，之后还会描述它根本没看到的内容。FrameProof 给智能体
> 提供没有长间隔的画面，并要求智能体引用具体的某一帧。你打开引用，就能看出智能体说得对不对。

![终端中的五个步骤：覆盖报告、搜索、取帧、智能体的回答、核对回答](docs/demo.en.gif)

<sub>这是 FrameProof 在一段 8:51 视频上的真实输出。智能体的回答是示例：其中有 2 个失效引用，还有 1 帧智能体没有打开过。</sub>

## 你能得到什么

- **智能体不会错过视频中的长片段。** 画面明显变化时，FrameProof 取一帧；此外至少每 15 秒
  取一帧。如果某处没能取到画面，报告会标出这个空档：`NO FRAME  25:30 – 25:59   (29 s)`。
- **回答可以核对。** 每条关于画面的说法都带有标记，例如 `[12:30 / f0097]`。
  `frameproof verify` 命令能找出编造的帧或错误的时间，而且不调用任何模型。
- **视频留在你的电脑上。** FrameProof 在本地运行，不需要 API 密钥。
- **智能体不浪费你的额度。** 智能体先在语音和屏幕文字中搜索，不看图片；只为需要的时刻打开
  画面。一帧大约 1,200 个 token。
- **Kinescope 课程。** yt-dlp 没有 Kinescope 下载器，FrameProof 自己下载这类课程。

## 适合谁

- 你通过视频课程学习，需要准确的命令和时间点。
- 你要根据通话录像整理笔记，但不能把录像上传到云服务。
- 你在写一篇视频点评，需要引用具体时刻。
- 你在分析客户发来的 bug 录屏。

**什么时候不需要 FrameProof：** 视频很短，而且你的问题只和语音有关。这时文字稿或
claude-video 就够了。

## 为什么需要它

claude-video 默认在场景切换时取帧。录屏视频里场景几乎不变：终端里多了一行字，对场景检测
来说太小了。在一段 38 分钟的录屏上，claude-video 连续 20 分 51 秒没有任何画面。
claude-real-video 会在场景切换之间补帧，但也有长达 2 分 23 秒的空档。

我们于 2026 年 12 月 5 日在三段视频上测试了三个工具。空档指这段时间里没有取到任何画面。
如果画面没变，智能体什么也没丢；如果画面变了，智能体就看不到这个变化。测试结果不能说明
属于哪种情况。

![三段视频上的画面覆盖：FrameProof、claude-video 和 claude-real-video](docs/coverage.en.png)

| 视频 | claude-video 0.3.2 | claude-real-video 0.10.8 | FrameProof 0.8.0 |
|---|---|---|---|
| 录屏教程，38:32 | 19 帧，最长 **20:51** 没有画面 | 311 帧，最长 2:23 | 231 帧，最长 **0:14** |
| 带幻灯片的演讲，59:47 | 19 帧，最长 **8:54** | 600 帧，最长 0:46 | 287 帧，最长 **0:14** |
| 剪辑过的视频，8:51 | 100 帧，最长 2:28 | 422 帧，最长 **0:09** | 53 帧，最长 0:14 |
| 处理 38:32 录屏所用时间 | 50 秒 | 318 秒 | 46 秒 |

三个工具都使用默认模式、同一个文件，在 Apple M5 Pro 上运行。在剪辑过的视频上，
claude-real-video 的空档比 FrameProof 短，但它用的帧数是 FrameProof 的 8 倍。使用它的 README 为录屏推荐的
`--text-anchors` 参数后，它在录屏上的空档缩短到 1:39。
在 claude-video 中，可以手动设置 `efficient` 模式，并配合较大的 `--max-frames` 和 `--no-dedup`。
这样在三段视频上的空档都比 FrameProof 短，但你得知道这三个设置，而且在演讲视频上它取了
107,523 帧。

测试使用的是 0.8.0 版本，0.9.1 的取帧方式与它相同。完整测试、版本信息和复现命令见
[bench/RESULTS.md](bench/RESULTS.md)（俄文）。

## 支持的环境

| 环境 | `frameproof install` 安装的内容 | 2026-12-05 实测 |
|---|---|---|
| Claude Code 2.1 | 技能、审查智能体、MCP | MCP：画面以图片形式返回，回答通过 `verify` |
| Codex 0.153 | 技能、审查智能体、MCP | MCP：索引、搜索、以图片形式取帧、`verify`；审查智能体作为子智能体运行，自己打开画面并推翻了一条错误说法 |
| Antigravity 2.37 | 技能、审查智能体、MCP | 在 CLI 1.5（`agy -p`）中通过 MCP：索引、搜索、取帧、`verify`；审查智能体根据画面推翻了一条错误说法 |
| DeepSeek Harness 0.2 | 技能（与 Codex 共用）、MCP | 技能和 MCP 可用；DeepSeek 模型看不了图片，所以回答依据屏幕文字，智能体也会说明这一点 |

MCP 服务器用于智能体自己无法打开图片文件的环境：`frameproof_frames` 工具会把画面直接放在
工具结果里返回。手动启动：`frameproof mcp`。

在没有界面的 Antigravity CLI（`agy -p`）中，需要在 `permissions.allow` 设置里允许 MCP 调用，
例如 `mcp(frameproof/frameproof_frames)`。图形界面的应用会自己询问权限。

## 工作原理

![FrameProof 的工作方式：视频、索引、搜索、取帧、核对](docs/how.en.png)

1. **索引。** `frameproof index` 取帧，获取字幕或在本地生成文字稿，还可以识别屏幕上的文字
   （OCR）。这一步不向智能体发送任何图片。
2. **搜索。** `frameproof search` 在语音和屏幕文字中查找词语，并给出时间点。
3. **取帧。** `frameproof frames --at 4:12` 只返回这一时刻的画面。
4. **核对。** `frameproof verify` 把回答中的每个标记与索引对照。

## 与其他工具的区别

对比时间为 2026-12-05。🔬 表示“我们实测过”。[doc] 链接指向作者 README 中我们核对过的那次提交。

| | FrameProof 0.9.1 | claude-video 0.3.2 | claude-real-video 0.10.8 |
|---|---|---|---|
| 默认如何取帧 | 画面每次明显变化时取帧，且至少每 15 秒一帧 | 场景切换时取帧，最多 100 帧 [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#detail-and-focus) | 场景切换时取帧，去除重复 [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| 最长无画面片段，38:32 录屏 | 🔬 0:14 | 🔬 20:51 | 🔬 2:23 |
| 核对回答中的帧引用 | 有，`verify`，11 种代码 | 无 | 无 |
| 屏幕文字（OCR） | 有：macOS 和 Windows 内置，Linux 用 tesseract | 无，文档建议提高分辨率 [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md) | 免费版没有，付费版有 [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| 视频留在你的电脑上 | 始终 | `local` 模式下是；使用 Gemini 密钥时视频会传给 Google [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#choose-an-engine) | 是 [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| MCP 服务器 | 有，`frameproof mcp` | 无 | 有 [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md#mcp-server-claude-desktop--cursor--any-mcp-client) |
| 在所有看过的视频中搜索 | 无 | 无 | 有，`crv-ask` [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md#memory--ask-across-everything-youve-watched) |
| Codex | 技能、审查智能体和 MCP | Codex 插件 [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#codex) | 通过 `npx skills` 安装技能 [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| Kinescope | 有，自带下载器 | 通过 yt-dlp，截至 2026-12-05 它没有 Kinescope 下载器 | 通过 yt-dlp，截至 2026-12-05 它没有 Kinescope 下载器 |

其他工具更强的地方：claude-real-video 可以在所有看过的视频中搜索，FrameProof 一次只在一个
索引里搜索。Gemini 等云端模型能看完整个视频，但你得把视频上传并使用 API 密钥。

## 核对回答

![frameproof verify 在 8:51 视频上的输出：三个标记吻合，一个时间错误，一帧不在索引中，一帧智能体没打开过](docs/verify.en.png)

```bash
frameproof verify answer.md --out ~/.frameproof/<索引文件夹>
```

`verify` 给出 11 种代码，不调用任何模型。其中 6 种是失败，即引用失效，例如：这一帧不存在、
时间不对、这一时刻落在空档里。另外 5 种是疑问，例如：引用的文字不在屏幕上、`frames` 命令
从未给出过这一帧。`verify` 不检查画面的含义，这由第二层负责：一个独立的审查智能体只看到
画面和说法，并尝试证明这条说法是错的。只有你要求时它才会启动。

## 安装

```bash
pip install "frameproof[net,mcp]"   # net：用于链接的 yt-dlp；mcp：MCP 服务器
frameproof doctor                   # 显示系统状况和找到的智能体环境
frameproof install --for auto       # 安装到所有找到的环境；或 --for codex,antigravity
```

执行 `pip install -U` 后，请再运行一次 `frameproof install --for auto --force`：Codex、
Antigravity 和 DeepSeek Harness 使用的是技能的副本。

- **ffmpeg** 是必需的：macOS 上 `brew install ffmpeg`，Debian 和 Ubuntu 上 `sudo apt install ffmpeg`。
- **YouTube** 需要 JavaScript 运行时：`deno`、`node`、`bun` 或 `quickjs`。用
  `frameproof doctor` 检查，看 JS 那一行。
- **屏幕文字**（`--ocr`）在 macOS（Apple Vision）和 Windows（Windows.Media.Ocr）上无需额外安装。
  在 Linux 上请安装 tesseract：`sudo apt install tesseract-ocr`，中文还需要
  `tesseract-ocr-chi-sim`，并设置 `FRAMEPROOF_OCR_LANG=chi_sim+eng`。在 macOS 上要识别中文，请设置
  `FRAMEPROOF_OCR_LANG=zh-Hans,en-US`。找到了哪个引擎，`frameproof doctor` 会显示。

其他能读取技能格式的智能体（Cursor、Copilot）：`npx skills add edvardgrishin27/frameproof -g`。
我们没有实测过它们。

## 命令

| 命令 | 作用 |
|---|---|
| `index` | 建立视频索引并显示覆盖报告 |
| `search` | 在语音和屏幕文字中查找词语，不看图片 |
| `frames` | 返回某一时刻的画面，或一张缩略图总览 |
| `caption` | 记录智能体对某一帧的备注 |
| `report` | 显示索引的覆盖情况 |
| `verify` | 把回答中的标记与索引对照 |
| `doctor` | 检查系统环境 |
| `install` | 把技能、审查智能体和 MCP 安装到智能体环境 |
| `mcp` | 为智能体环境启动 MCP 服务器 |

## 局限

- 如果某个变化在两帧之间出现又消失，即持续不到 15 秒，FrameProof 可能会错过它。
- FrameProof 不检查含义。`verify` 检查的是帧引用，而不是智能体对画面的理解。
- FrameProof 不会把视频发到网络上，但智能体所用的模型能看到智能体打开的画面。
- 默认模式并不快。在 38 分钟的视频上，选帧和取帧花了 46 秒，不含下载、转写和 OCR。
  `--fast` 参数能把这段时间缩短到几秒，但画面会更少。
- 程序输出为英文或俄文，跟随系统语言。要使用英文：`--ui-lang en` 或 `FRAMEPROOF_LANG=en`。
  技能和审查智能体同样只有英文和俄文版本。
- 完整参考文档只有英文和俄文版本。

## 更多信息

- [完整参考文档](docs/reference.en.md)（英文）：参数、所有 `verify` 代码、Kinescope、Windows 和 Linux。
- [我们的承诺以及如何核对](CLAIMS.md)（俄文）。
- [与其他工具的对比测试](bench/RESULTS.md)（俄文）。

## 许可证

[MIT](LICENSE)。作者：Edvard Grishin。
