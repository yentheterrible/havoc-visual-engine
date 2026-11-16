# HAVOC / Visual Engine

**A dark, customizable Windows visualizer with Roblox foreground awareness.**

This project combines a executor-compatible Luau data sender with a localhost-only Python/WebSocket renderer. The desktop dashboard includes the provided Havoc portrait as its brand image. There is no external account, cloud service, telemetry, or auto-update code.

## Features

- Near-black, grayscale Havoc UI inspired by the supplied reference, photo branding, a live style preview, tray icon and persisted settings.
- **Chams ON by default:** fills projected character-part outlines (R6/R15), instead of rectangles around limbs.
- Optional outline/glow, corner/full boxes, skeleton, names, tracers, health bars, distance text, head dots, and center markers.
- Up to 120 FPS refresh with 30 Hz geometry packets; 60 FPS recommended.
- Bounded latest-frame storage; no frame history, screenshots, or video recording.
- **Foreground-only mode ON by default.** Checks the active window title **and** its process executable before showing the overlay. If you Alt+Tab to Discord, Chrome, etc., the overlay hides within about 50 ms and reappears when Roblox is active again.
- Receives data only on `127.0.0.1:8765`. Does not inject into or read memory from another Windows process.

## Quick start (Windows 10/11, Python 3.11+)

1. Extract the project somewhere permanent (for example your Desktop).
2. Open PowerShell in the extracted `havoc_visualizer` folder.
3. Install dependencies:

   ```powershell
   py -3 -m pip install -r requirements.txt
   ```

4. Run the app:

   ```powershell
   py -3 main.py
   ```

   Or double-click `start.bat`.

5. Open Roblox and use a compatible Luau runtime with WebSocket support in an environment where you have permission to use this visualization. Run `universal_sender.lua` (same sender as `potassium_sender.lua`).
6. In Havoc, open **Visuals** to configure effects. Switching to Discord hides the overlay automatically; the dashboard remains usable.

**Port already in use?** Quit the old `overlay.py` instance from the previous version before launching Havoc. This application uses the same port: `8765`.

**Duplicate Lua scripts?** The new sender stops both `getgenv().HavocBridgeStop()` and the old `getgenv().LocalOverlayBridgeStop()` when possible. Rejoin Roblox if an even older script continues running.

## Compatibility

The sender checks for common `WebSocket`, `Websocket`, `websocket`, and `syn.websocket` API variants. An executor must actually provide a compatible `connect` function and socket `Send`/`Close` methods. **Universal compatibility cannot be guaranteed**; unsupported executors report an error instead of silently failing. This project does not bypass anti-cheat or recording software.

## Controls

- Overview: bridge connection, player count, RAM, and master/chams/focus toggles.
- Visuals: independent effect toggles and live style preview, fill opacity, outline glow, grayscale colors and box styles.
- Performance: refresh rate, quality, max visible characters, interpolation, and visibility.
- About: architecture and restore defaults.

Changes save to `%APPDATA%\HavocVisualizer\settings.json`. Chams and foreground-only display are enabled by default for a new installation. Existing saved settings are preserved.

## Correctness & limitations

The highlight/chams rendering is a **2D approximation** created by projecting the 3D bounding hull of each rig part. It fills the projected limbs/head/torso and available accessory handles, but it cannot perfectly trace a custom mesh outline. It is **not the native Roblox `Highlight` instance**, and can look less exact on very complex avatar meshes.

The app only draws when Roblox is the **foreground** window. That is different from modifying screen recording, avoiding detection, or excluding the overlay from capture: this project does **not** implement capture evasion. Screen recorders may capture the overlay.

Because the external overlay operates in desktop coordinates, Windows mixed-DPI multi-monitor configurations may require testing. It is designed around the standard desktop Roblox client window (`RobloxPlayerBeta.exe`, title `Roblox`). Roblox Studio isn't selected.

Rendering 24 players with dense accessories can be expensive. Limit visible players, set quality to Performance, or choose 30/60 FPS to save resources. An approximate RAM figure is shown in the dashboard; actual performance depends on the game, hardware, and scene. Lua still performs projections when Roblox is foreground; when Roblox loses focus, `WindowFocusReleased` stops the projection loop.

## Architecture

```text
Roblox + compatible Luau runtime
  potassium_sender.lua (30 Hz projected positions & polygon hulls)
          │ ws://127.0.0.1:8765
          ▼
Python websockets asyncio receiver
  Havoc FrameStore (latest frame ONLY, max 350KB incoming)
          │
          ▼
PySide6 overlay renderer (30 / 60 / 120 FPS)
  ├── Projected full-body silhouette, fills, outlines and glow
  ├── 2D boxes, rig links, labels, tracers
  └── Windows foreground Roblox title + executable check
          │
          ▼
Desktop Havoc UI (saved settings)
```

## Files

- `main.py` — entry point.
- `universal_sender.lua` — main executor-tolerant sender (includes R6/R15 + accessories).
- `potassium_sender.lua` — identical sender retained for prior project users.
- `havoc/transport.py` — bounded local WebSocket parser.
- `havoc/renderer.py` — custom Qt renderer.
- `havoc/window.py` — Windows active-process/window detection.
- `havoc/ui.py` — desktop dashboard.
- `havoc/settings.py` — persistent preferences.
- `assets/havoc_logo.jpg` — user-provided brand image.
- `tests/` — parsing, bounds, settings and transport checks.

## Notes for GitHub

The image in `assets/` is the supplied project artwork. Make sure you have permission to republish that image publicly before pushing it to GitHub. If not, replace it with an image you own or have rights to use.

The app does not ship an .exe and hasn't been tested on the user's specific Windows/Roblox/executor configuration. Python syntax and core tests were checked, but the complete Qt GUI could not be run in the development environment. Python source is provided so it can be inspected and modified.
