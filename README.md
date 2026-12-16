# RIXSUN AI Studio Local

Create dialogue films, episodic stories, YouTube Shorts, images, and animated clips. Browse photos and play finished videos in the studio.

![RIXSUN AI Studio Local](app/Latar.jpg)

## Mac download

**[⬇️ RIXSUN-AI-Studio-Local.dmg](https://github.com/maulanaikya99/rixsun-ai-studio-local/releases/latest/download/RIXSUN-AI-Studio-Local.dmg)** (~3 MB). The AI models are downloaded on first launch.

### Requirements
- Mac with Apple silicon (M1/M2/M3/M4). Intel Macs are not supported.
- 16 GB RAM or more.
- ~20 GB (Basic) to ~52 GB (Full) of free disk space. An external SSD is recommended.
- Internet connection for the first-time setup.

### Install
1. Open the DMG and drag **RIXSUN AI STUDIO LOCAL** into **Applications**.
2. First launch: **right-click → Open → Open**. The app is not signed by Apple. If macOS still blocks it, go to System Settings → Privacy & Security → **Open Anyway**.
3. On the **Setup** screen, choose a location and the packages, then click **Install**. A Terminal window opens and downloads everything automatically (1–3 hours). If the connection drops, click Install again; downloads resume where they stopped.
4. Content package only: VoiceStudio opens. Finish its setup wizard, then press Enter in the Terminal window.
5. Done: click **Check Again**.

> **Language:** the app follows your Mac's language (English or Indonesian). Change it anytime in **Settings** (gear icon, or ⌘,).

### Windows x64

**[Download RIXSUN AI Studio for Windows](https://github.com/maulanaikya99/rixsun-ai-studio-local/releases/download/windows-latest/RIXSUN-AI-Studio-Windows.zip)**

Extract the entire ZIP and double-click **Install Windows.cmd**. If the first Windows release is still building, use the [main branch archive](https://github.com/maulanaikya99/rixsun-ai-studio-local/archive/refs/heads/main.zip). The installer detects RAM, NVIDIA VRAM and CUDA, tests local speech and video export, and creates a desktop shortcut. Existing output folders and voice settings are preserved.

Windows and Mac share the script checks, music generator and final 1080×1920, 30 fps H.264/AAC assembly. The Windows model engines, voices, fonts and timing can produce different results. See the [Windows setup and troubleshooting guide](windows/README.md) for profiles and optional models.

The [Windows workflow](../../actions/workflows/windows-package.yml) runs tests and sample exports before publishing the ZIP and SHA-256 checksum. These tests use sample media in place of generative inference. The rolling Windows download is separate from the Mac DMG.

## Mac features

| Menu | Engine |
|---|---|
| Automatic YouTube Shorts | Script (AI brain) → OmniVoice narrator → Whisper → FLUX → LTX-2.3 → 1080×1920 MP4 + upload metadata |
| Create image | FLUX.1 schnell (MLX, 4-bit) |
| Image → video | LTX-2.3 (MLX, 4-bit) |
| Upscale image | Real-ESRGAN x2 |

The content workflow saves an MP4 and a `.youtube.txt` file with a suggested title, description, hashtags, search tags, the scene-by-scene narration, and the research links used for the script.

### AI brain (writes scripts & prompts)

| Brain | Notes |
|---|---|
| Gemma 3 12B | Local, free, offline (default) |
| Claude Sonnet / Opus | Requires [Claude Code](https://claude.com/claude-code) installed and signed in |
| DeepSeek V4.1 Flash | Free through [OpenCode](https://opencode.ai) (daily limit) |
| DeepSeek via Genspark / API | Requires paid credits |

If an online brain fails (quota used up, no internet), the studio automatically falls back to local Gemma.

## Support the developer ❤️

RIXSUN AI Studio Local is free. If it helps you, open **Support the Dev** in the app (Saweria and crypto). Starring this repo also helps a lot ⭐

## Model licenses

Models are downloaded directly from their official sources and are subject to their own licenses:
FLUX.1 schnell (Apache-2.0), Gemma 3 (Gemma Terms of Use), LTX-2.3 (LTX-2 Community License),
Whisper (MIT), Real-ESRGAN (BSD-3), [VoiceStudio](https://github.com/debpalash/VoiceStudio) (AGPL-3.0),
OmniVoice (**CC-BY-NC, non-commercial**). Check each license before using the output commercially.

## Layout

```
studio.sh          controller (gambar | video | perbesar | konten | otak)
otak.py            LLM selector (gemma, claude, opus, opencode, genspark, deepseek)
terjemah.py        Indonesian description -> English prompt
perbesar.py        Real-ESRGAN x2
konten/            automatic content pipeline (script, voice, image, video, assembly)
app/AIStudio.swift SwiftUI app
app/build.sh       builds the app; `build.sh dmg` creates the installer
app/pasang/        setup.sh (new-Mac installer) + mflux-req.txt
```
