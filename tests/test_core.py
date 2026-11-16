import json
from pathlib import Path

from havoc.settings import DEFAULTS, Settings, validate
from havoc.transport import MAX_PLAYERS, FrameStore, bounded_number, sanitize


def test_settings_defaults_and_bounds():
    s = validate({"chams": False, "opacity": 999, "fps": 400, "color": "oops", "max_players": -3})
    assert s["chams"] is False
    assert s["opacity"] == 95
    assert s["fps"] == 60
    assert s["color"] == DEFAULTS["color"]
    assert s["max_players"] == 1
    assert DEFAULTS["chams"] and DEFAULTS["focus_lock"]


def test_settings_disk_roundtrip(tmp_path):
    file = tmp_path / "prefs.json"
    s = Settings(file)
    s.set("fps", 120)
    s.set("chams", False)
    assert json.loads(file.read_text())["fps"] == 120
    new = Settings(file)
    assert new.get("fps") == 120 and new.get("chams") is False


def test_nonfinite_numbers_rejected():
    assert bounded_number(float("nan")) is None
    assert bounded_number(float("inf")) is None
    assert bounded_number(True) is None


def test_bad_packet_rejected():
    assert sanitize({"type": "event"}) is None
    assert sanitize({"type": "players", "viewport": {"w": 0, "h": 0}, "players": []}) is None


def test_player_shapes_parsing():
    data = {
        "type": "players", "viewport": {"w": 1920,"h":1080},
        "players": [{"id": 10, "name": "Tester", "rect": {"x":10,"y":20,"w":100,"h":180},
            "joints": {"Head":[20,25], "Torso":[30,50]},
            "links": [["Head","Torso"]],
            "shapes": [[[5,5], [15,5], [10,20]], [[1,1], ["NaN",2], [5,6]]]}
        ]
    }
    r = sanitize(data)
    assert r["players"]["10"]["shapes"] == [[(5.,5.),(15.,5.),(10.,20.)]]
    assert r["players"]["10"]["links"] == [("Head", "Torso")]


def test_many_players_are_capped():
    persons = [{"id": i+1, "rect": {"x":1,"y":1,"w":30,"h":30}} for i in range(1000)]
    r = sanitize({"type":"players", "viewport":{"w":800,"h":600}, "players":persons})
    assert len(r["players"]) == MAX_PLAYERS


def test_frame_store_constant_size():
    store = FrameStore()
    for i in range(10000):
        store.publish({"viewport": (800, 600), "players": {}}, 10)
    snap = store.snapshot()
    assert snap["version"] == 10000
    assert len(store._received) <= 64
    assert snap["frame"]["viewport"] == (800, 600)


def test_new_effect_settings_roundtrip(tmp_path):
    prefs = Settings(tmp_path / "prefs.json")
    for key in ("health_bar", "distance", "head_dot", "center_dot"):
        prefs.set(key, True)
        assert Settings(prefs.path).get(key) is True

def test_health_distance_and_head_sanitized():
    payload = {"type": "players", "viewport": {"w": 1920, "h": 1080},
        "players": [{"id": 42, "name": "R15", "rect": {"x": 200, "y": 210, "w": 80, "h": 180},
                     "health": 70, "max_health": 100, "distance": 44.5, "head": [240, 220]}]}
    player = sanitize(payload)["players"]["42"]
    assert player["health"] == 70
    assert player["max_health"] == 100
    assert player["head"] == (240, 220)
    assert player["distance"] == 44.5
