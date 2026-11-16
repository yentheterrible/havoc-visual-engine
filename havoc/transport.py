"""Bounded, localhost-only WebSocket receiver; parsed frames never accumulate."""
import asyncio
import json
import math
import threading
import time
from collections import deque

from websockets.asyncio.server import serve

HOST = "127.0.0.1"
PORT = 8765
MAX_BYTES = 350_000
MAX_PLAYERS = 48
MAX_SHAPES = 30
MAX_VERTICES = 10
MAX_JOINTS = 25


def bounded_number(value, low=-30_000, high=30_000):
    if type(value) not in (int, float):
        return None
    result = float(value)
    if not math.isfinite(result) or not low <= result <= high:
        return None
    return result


def clean_point(value):
    if not isinstance(value, list) or len(value) != 2:
        return None
    x, y = bounded_number(value[0]), bounded_number(value[1])
    return (x, y) if x is not None and y is not None else None


def sanitize(raw):
    if not isinstance(raw, dict) or raw.get("type") != "players":
        return None
    vp = raw.get("viewport")
    players = raw.get("players")
    if not isinstance(vp, dict) or not isinstance(players, list):
        return None
    w = bounded_number(vp.get("w"), 100, 10_000)
    h = bounded_number(vp.get("h"), 100, 10_000)
    if w is None or h is None:
        return None
    clean = {}
    for item in players[:MAX_PLAYERS]:
        if not isinstance(item, dict) or not isinstance(item.get("rect"), dict):
            continue
        r = item["rect"]
        box = [bounded_number(r.get(k)) for k in ("x", "y", "w", "h")]
        if any(v is None for v in box) or not 2 <= box[2] <= 7000 or not 2 <= box[3] <= 7000:
            continue
        uid = str(item.get("id", ""))[:36]
        if not uid:
            continue
        joints = {}
        if isinstance(item.get("joints"), dict):
            for key, pt in list(item["joints"].items())[:MAX_JOINTS]:
                if isinstance(key, str):
                    p = clean_point(pt)
                    if p:
                        joints[key[:32]] = p
        links = []
        if isinstance(item.get("links"), list):
            for pair in item["links"][:30]:
                if (isinstance(pair, list) and len(pair) == 2 and
                        isinstance(pair[0], str) and isinstance(pair[1], str) and
                        pair[0] in joints and pair[1] in joints):
                    links.append((pair[0], pair[1]))
        shapes = []
        if isinstance(item.get("shapes"), list):
            for polygon in item["shapes"][:MAX_SHAPES]:
                if not isinstance(polygon, list) or not 3 <= len(polygon) <= MAX_VERTICES:
                    continue
                poly = [clean_point(p) for p in polygon]
                if all(p is not None for p in poly):
                    shapes.append(poly)
        health = bounded_number(item.get("health"), 0, 100_000)
        max_health = bounded_number(item.get("max_health"), 1, 100_000)
        distance = bounded_number(item.get("distance"), 0, 100_000)
        head = clean_point(item.get("head"))
        clean[uid] = {
            "rect": tuple(box),
            "name": str(item.get("name", "Player"))[:28],
            "joints": joints,
            "links": links,
            "shapes": shapes,
            "health": health, "max_health": max_health,
            "distance": distance, "head": head,
        }
    return {"viewport": (w, h), "players": clean}


class FrameStore:
    """Holds only the latest frame; no unbounded queue or history."""
    def __init__(self):
        self._lock = threading.Lock()
        self._frame = None
        self._version = 0
        self._updated = 0.0
        self._connections = 0
        self._error = ""
        self._received = deque(maxlen=64)
        self._bytes = 0

    def set_connection(self, delta):
        with self._lock:
            self._connections = max(0, self._connections + delta)

    def set_error(self, msg):
        with self._lock:
            self._error = str(msg)[:160]

    def publish(self, frame, nbytes):
        now = time.monotonic()
        with self._lock:
            self._frame = frame
            self._version += 1
            self._updated = now
            self._received.append(now)
            self._bytes += nbytes

    def snapshot(self):
        now = time.monotonic()
        with self._lock:
            samples = sum((now - t) <= 1.0 for t in self._received)
            return {
                "frame": self._frame,
                "version": self._version,
                "age": now - self._updated if self._updated else 99999,
                "connections": self._connections,
                "error": self._error,
                "rx_hz": samples,
                "total_bytes": self._bytes,
            }


async def _handle_client(ws, store):
    store.set_connection(1)
    try:
        async for message in ws:
            if not isinstance(message, str) or len(message) > MAX_BYTES:
                continue
            try:
                clean = sanitize(json.loads(message))
            except (ValueError, TypeError, OverflowError):
                continue
            if clean is not None:
                store.publish(clean, len(message))
    finally:
        store.set_connection(-1)


async def _run(store):
    async def handler(ws):
        await _handle_client(ws, store)

    # max_queue=1 + compression=None avoid growing buffers/zlib state.
    async with serve(handler, HOST, PORT, max_size=MAX_BYTES,
                     max_queue=1, compression=None, ping_interval=20):
        print(f"Havoc bridge listening on ws://{HOST}:{PORT}", flush=True)
        await asyncio.Future()


def start_server(store):
    def runner():
        try:
            asyncio.run(_run(store))
        except Exception as exc:
            store.set_error(exc)
            print("Havoc bridge failed:", exc, flush=True)

    thread = threading.Thread(target=runner, name="havoc-local-ws", daemon=True)
    thread.start()
    return thread
