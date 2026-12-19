<div align="center">

<img src="logos/KareemSuite.png" alt="KareemSuite Logo" width="128" />

# KareemSuite

**A unified, open-source 20-app Windows desktop studio built with Python, PyQt6 & CustomTkinter.**

One cohesive **3D Obsidian Dark & Warm Ivory Off-White** design system · Low-RAM system tray mode · Zero telemetry · 100% free forever.

[![License: MIT](https://img.shields.io/badge/License-MIT-10b981.svg?style=for-the-badge)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6.svg?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/Kareem6362/KareemSuite)
[![Apps: 20](https://img.shields.io/badge/Apps-20%20Desktop%20Tools-f59e0b.svg?style=for-the-badge)](#app-gallery)

</div>

---

## Why KareemSuite?

Most free Windows utility tools are cluttered, ad-supported, inconsistent, or bloated Electron wrappers eating hundreds of megabytes of RAM. **KareemSuite** replaces them with **19 lightweight, native-feeling Python desktop apps** that share:

- **Unified 3D Studio UI (`tools/ui_theme.py`)** — Tactile raised cards, extruded 3D buttons that physically depress on click, zero heavy shaders, and instant switching between **Obsidian Charcoal Dark** (`#141416`) and **Warm Ivory Off-White** (`#F2EFE9`) — synced globally across every app.
- **Cohesive Brand Identity** — 20 bespoke obsidian-gunmetal 3D squircle logos crafted as one unmistakable studio collection.
- **Low-RAM Background Mode** — Background apps include a one-click **Hide to System Tray** button that pauses UI repaints while keeping monitoring, hotkeys, servers, and timers alive.
- **Privacy First** — 100% local execution, zero tracking, zero subscriptions, MIT-licensed open source.
- **Windows-Native Polish** — High-DPI scaling, `CREATE_NO_WINDOW` subprocess execution (no flashing black CMD windows under `pythonw.exe`), atomic JSON config persistence, and freely resizable scrollable layouts.

---

## App Gallery

### System, Network & Security

| Logo | App | Description | Launch |
| :---: | :--- | :--- | :--- |
| <img src="logos/PulseNet.png" width="48" alt="PulseNet" /> | **PulseNet** | Real-time bandwidth monitor, per-process data usage tracker (SQLite WAL), daily quota guard, floating widget, ping monitor & AI diagnostics. | `python main.py` |
| <img src="logos/PortSentinel.png" width="48" alt="PortSentinel" /> | **PortSentinel** | Live listening port/server watcher (`Node`, `Vite`, `Python`, `XAMPP`, `SQL`) with **total live disk write rate**, server RAM total & safe process termination. | `python tools/server_watch.py` |
| <img src="logos/PingRoute.png" width="48" alt="PingRoute" /> | **PingRoute** | One-click DNS switcher with live ping benchmarking, preset gaming/privacy resolvers, custom IPv4 validation & DNS flush. | `python tools/dns_switcher.py` |
| <img src="logos/NetCut.png" width="48" alt="NetCut" /> | **NetCut** | Tactical network kill-switch that dynamically disables/restores active adapters with persistent state recovery & `Ctrl+K` shortcut. | `python tools/net_kill_switch.py` |
| <img src="logos/TapForge.png" width="48" alt="TapForge" /> | **TapForge** | Thread-safe auto-clicker using Win32 `SendInput`, live CPS readout, speed presets, click limits & configurable global hotkeys (`F6`–`F9`). | `python tools/auto_clicker.py` |
| <img src="logos/SleepTimer.png" width="48" alt="SleepTimer" /> | **SleepTimer** | Smart shutdown/restart/sleep scheduler with monotonic countdown & optional **Download-Finish Guard** (waits until network drops idle). | `python tools/auto_shutdown.py` |
| <img src="logos/LaunchDock.png" width="48" alt="LaunchDock" /> | **LaunchDock** | Custom multi-app workspace launcher with live running-process detection, skip-already-running toggle & persistent app list. | `python tools/quick_launch.py` |
| <img src="logos/ChronoBell.png" width="48" alt="ChronoBell" /> | **ChronoBell** | Precision alarm clock & countdown timer with instant purge stop, `+5 min` snooze, `Esc` silence & system tray persistence. | `python tools/quick_alarm.py` |

### Media, Audio & Capture

| Logo | App | Description | Launch |
| :---: | :--- | :--- | :--- |
| <img src="logos/SonicRip.png" width="48" alt="SonicRip" /> | **SonicRip** | Clean YouTube-to-MP3 studio powered by `yt-dlp` & auto-discovered FFmpeg, with cover-art embedding, ID3 tags & live ETA/speed. | `python tools/youtube_to_mp3.py` |
| <img src="logos/StreamVault.png" width="48" alt="StreamVault" /> | **StreamVault** | YouTube video downloader with resolution selection, H.264/AAC bitrate re-encoding, timestamp trimming & clean cancel/retry. | `python tools/youtube_video_pro.py` |
| <img src="logos/SoundDeck.png" width="48" alt="SoundDeck" /> | **SoundDeck** | Instant Windows audio output switcher with live master volume/mute slider, plug/unplug detection & HDMI audio diagnostics. | `python tools/audio_switcher.py` |
| <img src="logos/FrameCast.png" width="48" alt="FrameCast" /> | **FrameCast** | Multi-monitor HiDPI screen recorder (`FFmpeg gdigrab`) with graceful faststart MP4 finalization & built-in video compressor. | `python tools/screen_recorder.py` |
| <img src="logos/SnapLens.png" width="48" alt="SnapLens" /> | **SnapLens** | HiDPI-accurate multi-monitor screenshot & region snipping tool with delayed capture, clipboard copy toast & `Ctrl+Shift+S/F` shortcuts. | `python tools/quick_shot.py` |

### Productivity, Files, AI & Interactive

| Logo | App | Description | Launch |
| :---: | :--- | :--- | :--- |
| <img src="logos/MorphOrb.png" width="48" alt="MorphOrb" /> | **MorphOrb** | Floating 3D radial file converter overlay (DOCX/PPTX/Excel/PDF/Image) with full Arabic/Unicode fallback & Word/LibreOffice support. | `python tools/quick_convert_overlay.py` |
| <img src="logos/AirBridge.png" width="48" alt="AirBridge" /> | **AirBridge** | Zero-cloud local LAN file transfer server with QR code, drag-and-drop sharing, path-traversal protection & responsive mobile web UI. | `python tools/quick_drop.py` |
| <img src="logos/DeckView.png" width="48" alt="DeckView" /> | **DeckView** | Lightweight PPTX presentation viewer with non-destructive LANCZOS image scaling, speaker notes drawer & `F5` fullscreen. | `python tools/quick_slides_pro.py` |
| <img src="logos/ScriptPull.png" width="48" alt="ScriptPull" /> | **ScriptPull** | YouTube transcript extractor (`youtube-transcript-api` v1.x + `yt-dlp` fallback) with timestamps, search & `.txt`/`.srt` export. | `python tools/quick_transcript_pro.py` |
| <img src="logos/VoxType.png" width="48" alt="VoxType" /> | **VoxType** | Live voice-to-text dictation studio (Arabic & English, Google/Whisper) with `F9` quick toggle, Auto-Pour typing & compact floating pill. | `python apps/voxtype/app.py` |
| <img src="logos/JellyCube.png" width="48" alt="JellyCube" /> | **JellyCube** | Interactive 3D soft-body physics desktop sandbox (Three.js + Web Audio) with automatic idle-pause when hidden. | `python tools/jelly_desktop.py` |
| <img src="logos/KareemSuite.png" width="48" alt="QuickReader" /> | **QuickReader** | Neural text-to-speech reader (`edge-tts` + `pygame`) supporting Egyptian/Gulf Arabic & English voices for documents and copied text. | `python tools/quick_reader_pro.py` |

---

## Quick Start

```bash
# 1. Clone the repository
git clone https://github.com/Kareem6362/KareemSuite.git
cd KareemSuite

# 2. Install dependencies
pip install -r requirements.txt

# 3. Launch any app (example: PulseNet or PortSentinel)
pythonw main.py
pythonw tools/server_watch.py
```

> **Tip:** Launch with `pythonw` instead of `python` for silent desktop execution with no console window.

---

## Project Structure

```text
KareemSuite/
├── main.py                  # PulseNet entry point
├── ui/                      # PulseNet views, floating widget & 3D stylesheets
├── tools/
│   ├── ui_theme.py          # Shared 3D Obsidian Dark & Warm Ivory theme engine
│   ├── icons/               # Multi-size Windows .ico icons (256 -> 16px)
│   ├── jelly_3d/            # Three.js interactive scene for JellyCube
│   └── *.py                 # 17 standalone desktop tools
├── apps/
│   └── voxtype/             # VoxType voice dictation studio
├── logos/                   # 20 high-res 512x512 transparent 3D logos
├── requirements.txt
└── LICENSE                  # MIT License
```

---

## Contributing

Contributions, bug reports, feature suggestions, and translations are welcome!

1. Fork the repository
2. Create a feature branch (`git checkout -b feat/my-improvement`)
3. Commit your changes (`git commit -m "feat: add improvement"`)
4. Push to your branch and open a Pull Request

---

## License

Released under the [MIT License](LICENSE). Built with care by **[Kareem Khaled (Kareem6362)](https://github.com/Kareem6362)**.
