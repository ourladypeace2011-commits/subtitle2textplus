# Subtitle2TextPlus — Standalone Edition

Convert DaVinci Resolve subtitle tracks into Fusion TextPlus nodes with full animation control.

Based on [nakano000/Resolve_Script](https://github.com/nakano000/Resolve_Script) (MIT License).  
Rewritten as a **single-file standalone tool** with zh-TW / English / Japanese support.

## What it does

```
Subtitle Track → reads text + timecodes → creates Fusion clips → injects TextPlus nodes
```

You get full Fusion animation control over your subtitles (typing effects, motion, shadows, 3D text, etc.)

## Requirements

- DaVinci Resolve **Studio** (free version has limited scripting API)
- Python 3.10+
- `pip install PySide6 pywinctl pyautogui`

## Install

```bash
python install.py
```

This copies the script to Resolve's script directory and creates a launcher.

## Usage

1. In Resolve Edit page, create a **subtitle track** with your captions
2. Place a **Fusion Clip with TextPlus** on the video track (spanning the subtitle range)
3. Position playhead over the Fusion clip
4. **Workspace → Scripts → Edit → Subtitle2TextPlus**
5. Select subtitle track + video track → **Convert**

## Language

Auto-detects system locale (zh/en/ja). Switch anytime via the dropdown in the UI.
