# Havoc Visual Engine

A Windows prototype for displaying Roblox character geometry in a local Qt overlay. The Luau sender supplies projected parts; the Python side renders them and keeps only the latest frame.

## Desktop app

Requires Windows 10/11 and Python 3.11 or later.

```powershell
py -3 -m pip install -r requirements.txt
py -3 main.py
```

`start.bat` is also available. The receiver listens on `127.0.0.1:8765`, and settings are saved in `%APPDATA%\HavocVisualizer\settings.json`.

The bridge accepts geometry at 30 Hz; the renderer offers 30, 60 or 120 FPS modes. It retains one bounded frame rather than recording a history. The bridge is local, with no account or telemetry. Use it only with a permitted client environment.

## Code

- [havoc/renderer.py](havoc/renderer.py): Qt overlay drawing.
- [havoc/transport.py](havoc/transport.py): WebSocket receiver and latest-frame storage.
- [havoc/window.py](havoc/window.py): Windows foreground-window checks.
- [havoc/ui.py](havoc/ui.py): settings UI.
- [universal_sender.lua](universal_sender.lua): Luau data sender; `potassium_sender.lua` is an identical copy retained for the older filename.
- [protocol_example.json](protocol_example.json): example packet.
- [tests/](tests/): parsing, bounds, settings and transport tests.

## Notes

The silhouettes are projected 2D approximations of rig parts, not native Roblox highlights. Custom meshes and mixed-DPI monitor setups may display inaccurately. The overlay is foreground-only by default; it does not implement capture evasion.

This is a source-only prototype. The [core test workflow](https://github.com/yentheterrible/havoc-visual-engine/actions/runs/52925823517) passed on `32e70e3`. The full Qt GUI and live integration still need testing, and the artwork's redistribution rights have not been verified.
