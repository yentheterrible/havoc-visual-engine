"""Small persistent and validated UI configuration."""
import json
import os
from pathlib import Path

DEFAULTS = {
    "enabled": True,
    "focus_lock": True,
    "chams": True,
    "outline": True,
    "boxes": True,
    "skeleton": False,
    "names": True,
    "tracers": False,
    "health_bar": False,
    "distance": False,
    "head_dot": False,
    "center_dot": False,
    "color": "#e9e9eb",
    "box_color": "#ffffff",
    "opacity": 47,
    "glow": 18,
    "interpolation": 65,
    "fps": 60,
    "max_players": 24,
    "quality": "Balanced",
    "box_style": "Corners",
}
CONFIG_DIR = Path(os.getenv("APPDATA", str(Path.home()))) / "HavocVisualizer"
CONFIG_FILE = CONFIG_DIR / "settings.json"


def validate(source):
    out = DEFAULTS.copy()
    if not isinstance(source, dict):
        return out
    for key in ("enabled", "focus_lock", "chams", "outline", "boxes", "skeleton", "names", "tracers", "health_bar", "distance", "head_dot", "center_dot"):
        if isinstance(source.get(key), bool):
            out[key] = source[key]
    for key in ("color", "box_color"):
        v = source.get(key)
        if isinstance(v, str) and len(v) == 7 and v.startswith("#"):
            if all(c in "0123456789abcdefABCDEF" for c in v[1:]):
                out[key] = v.lower()
    for key, lo, hi in (("opacity", 5, 95), ("glow", 0, 100),
                        ("interpolation", 0, 100), ("max_players", 1, 48)):
        v = source.get(key)
        if type(v) is int:
            out[key] = min(hi, max(lo, v))
    if source.get("fps") in (30, 60, 120):
        out["fps"] = source["fps"]
    if source.get("quality") in ("Performance", "Balanced", "Ultra"):
        out["quality"] = source["quality"]
    if source.get("box_style") in ("Corners", "Full"):
        out["box_style"] = source["box_style"]
    return out


class Settings:
    def __init__(self, path=CONFIG_FILE):
        self.path = Path(path)
        try:
            self.data = validate(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            self.data = DEFAULTS.copy()

    def get(self, key):
        return self.data[key]

    def set(self, key, value, persist=True):
        incoming = self.data.copy()
        incoming[key] = value
        validated = validate(incoming)
        if validated == self.data:
            return
        self.data = validated
        if persist:
            self.save()

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Atomic replacement avoids losing preferences if the app exits mid-write.
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            temporary.replace(self.path)
        except OSError as exc:
            print("Havoc settings save failed:", exc)

    def reset(self):
        for key, value in DEFAULTS.items():
            self.set(key, value)
