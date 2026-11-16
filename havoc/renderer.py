"""Low-allocation Qt renderer for bounded 2D character projections.

The renderer paints only inside the foreground Roblox client rectangle.
No window capture exclusions, game memory editing or process injection.
"""
import math
import time

from PySide6.QtCore import Qt, QRect, QRectF, QPointF, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .window import roblox_foreground


def mix(a, b, t):
    return a + (b - a) * t


def blend_box(old, new, t):
    if not old:
        return new
    return tuple(mix(a, b, t) for a, b in zip(old, new))


def color(hex_value, alpha=255):
    result = QColor(hex_value)
    result.setAlpha(max(0, min(255, int(alpha))))
    return result


class PlayerVisual:
    """Precompute silhouette paths ONCE per incoming packet, not per paint event."""
    __slots__ = ("name", "rect", "joints", "links", "path", "outline", "health", "max_health", "distance", "head")

    def __init__(self, data, quality="Balanced"):
        self.name = data["name"]
        self.health = data.get("health")
        self.max_health = data.get("max_health")
        self.distance = data.get("distance")
        self.head = data.get("head")
        self.rect = data["rect"]
        self.joints = data["joints"]
        self.links = data["links"]
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        for vertices in data["shapes"]:
            poly = QPolygonF([QPointF(x, y) for x, y in vertices])
            path.addPolygon(poly)
            path.closeSubpath()
        self.path = path
        if not path.isEmpty() and quality != "Performance":
            # Resolves intersecting part outlines into one outer contour.
            self.outline = path.simplified()
        else:
            self.outline = path


def paint_corners(painter, x, y, w, h, color_value):
    pen = QPen(color_value, 2.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    quarter = max(6, min(22, min(w, h) * 0.23))
    for sx in (0, 1):
        for sy in (0, 1):
            xx = x + (w if sx else 0)
            yy = y + (h if sy else 0)
            dx = -quarter if sx else quarter
            dy = -quarter if sy else quarter
            painter.drawLine(QPointF(xx, yy), QPointF(xx + dx, yy))
            painter.drawLine(QPointF(xx, yy), QPointF(xx, yy + dy))


class GameOverlay(QWidget):
    """Topmost, no-focus, click-through overlay, hidden on Alt+Tab."""
    def __init__(self, settings, store):
        super().__init__()
        self.settings = settings
        self.store = store
        self.previous = {}
        self.current = {}
        self.viewport = (1.0, 1.0)
        self.prev_time = 0.0
        self.current_time = 0.0
        self.seen_version = -1
        self.last_focus_poll = 0.0
        self.foreground_rect = None
        self._showing = False

        flags = (Qt.WindowType.FramelessWindowHint |
                 Qt.WindowType.WindowStaysOnTopHint |
                 Qt.WindowType.Tool |
                 Qt.WindowType.WindowTransparentForInput |
                 Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Havoc Visual Surface")
        # Qt 6 native topmost/no-activate flags prevent stealing Roblox focus.
        self.setGeometry(0, 0, 320, 240)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.set_refresh_rate()

    def set_refresh_rate(self):
        fps = self.settings.get("fps")
        self.timer.start(max(1, round(1000 / fps)))

    def clear(self):
        self.previous = self.current = {}
        self._hide()

    def _hide(self):
        if self._showing:
            self.hide()
            self._showing = False

    def _refresh_target(self):
        client = roblox_foreground()
        if client is None:
            self.foreground_rect = None
            return
        x, y, w, h, scale = client
        # Win32 uses physical pixels; Qt uses device-independent coordinates.
        # Normally scale=1 on 100% Windows displays.
        rect = QRect(round(x / scale), round(y / scale),
                     max(1, round(w / scale)), max(1, round(h / scale)))
        self.foreground_rect = rect
        if self.geometry() != rect:
            self.setGeometry(rect)

    def tick(self):
        now = time.monotonic()
        snap = self.store.snapshot()
        if snap["version"] != self.seen_version:
            self.seen_version = snap["version"]
            frame = snap["frame"]
            if frame is not None:
                self.previous = self.current
                self.prev_time = self.current_time
                self.current_time = now
                self.viewport = frame["viewport"]
                self.current = {
                    uid: PlayerVisual(data, self.settings.get("quality"))
                    for uid, data in list(frame["players"].items())[:self.settings.get("max_players")]
                }
        # Quickly remove stale player data if Roblox crashes/disconnects.
        fresh = snap["age"] < 0.55
        if not self.settings.get("enabled") or not fresh or not self.current:
            self._hide()
            return
        if self.settings.get("focus_lock"):
            # 50ms foreground polling: Discord/Alt+Tab hides the overlay.
            if now - self.last_focus_poll >= 0.05:
                self._refresh_target()
                self.last_focus_poll = now
            if self.foreground_rect is None:
                self._hide()
                return
        elif now - self.last_focus_poll >= 0.2:
            # When focus-lock is deliberately off, still use the last known
            # Roblox client geometry rather than following the active app.
            client = roblox_foreground()
            if client:
                self._refresh_target()
            self.last_focus_poll = now
        if self.foreground_rect is None:
            self._hide()
            return
        if not self._showing:
            self.show()
            self._showing = True
        self.update()

    def paintEvent(self, _event):
        if not self.current or not self.settings.get("enabled"):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        vw, vh = self.viewport
        if vw <= 0 or vh <= 0:
            painter.end()
            return
        painter.scale(self.width() / vw, self.height() / vh)
        settings = self.settings.data
        accent = QColor(settings["color"])
        contrast = QColor(settings["box_color"])
        now = time.monotonic()
        delta = self.current_time - self.prev_time
        period = max(0.02, min(0.14, delta if delta > 0 else 0.05))
        progress = min(1.0, max(0.0, (now - self.current_time) / period))
        # Don't lag far behind the latest frame on sharp camera changes.
        # A shorter interpolation period tracks yaw changes without rubber-banding.
        blend = 1.0 - (settings["interpolation"] / 100.0) * (1.0 - progress)
        max_render = settings["max_players"]
        for n, (uid, player) in enumerate(self.current.items()):
            if n >= max_render:
                break
            prev = self.previous.get(uid)
            box = blend_box(prev.rect if prev else None, player.rect, blend)
            x, y, w, h = box
            if w < 3 or h < 3 or x > vw + 80 or y > vh + 80 or x + w < -80 or y + h < -80:
                continue
            if (settings["chams"] or settings["outline"]) and not player.path.isEmpty():
                # Approximate movement smoothly by translating/scaling the
                # most recent silhouette without re-projecting geometry.
                src_x, src_y, src_w, src_h = player.rect
                # Avoid visually squashing players when the camera rotates.
                # Translation smoothing helps, while geometry stays in its actual projected shape.
                sx = 1.0
                sy = 1.0
                painter.save()
                painter.translate(x - src_x, y - src_y)
                painter.scale(sx, sy)
                if settings["chams"]:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(color(settings["color"], round(255 * settings["opacity"] / 100)))
                    painter.drawPath(player.path)
                if settings["outline"]:
                    edge = player.outline
                    glow = settings["glow"] / 100.0
                    if settings["quality"] == "Ultra" and glow > 0:
                        painter.setBrush(Qt.BrushStyle.NoBrush)
                        painter.setPen(QPen(color(settings["color"], 18 + 35 * glow), 10))
                        painter.drawPath(edge)
                    if glow > 0 and settings["quality"] != "Performance":
                        painter.setBrush(Qt.BrushStyle.NoBrush)
                        painter.setPen(QPen(color(settings["color"], 35 + 55 * glow), 5.0))
                        painter.drawPath(edge)
                    painter.setPen(QPen(color(settings["color"], 245), 1.6))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(edge)
                painter.restore()
            if settings["tracers"]:
                p = QPen(color(settings["color"], 145), 1.5)
                painter.setPen(p)
                painter.drawLine(QPointF(vw * .5, vh - 4), QPointF(x + w * .5, y + h))
            if settings["skeleton"]:
                for left, right in player.links:
                    a = player.joints.get(left)
                    b = player.joints.get(right)
                    if not a or not b:
                        continue
                    if prev and left in prev.joints and right in prev.joints:
                        a = (mix(prev.joints[left][0], a[0], blend),
                             mix(prev.joints[left][1], a[1], blend))
                        b = (mix(prev.joints[right][0], b[0], blend),
                             mix(prev.joints[right][1], b[1], blend))
                    painter.setPen(QPen(color("#10121d", 180), 4.0))
                    painter.drawLine(QPointF(*a), QPointF(*b))
                    painter.setPen(QPen(color("#f2eeff", 242), 1.8))
                    painter.drawLine(QPointF(*a), QPointF(*b))
            if settings["boxes"]:
                if settings["box_style"] == "Corners":
                    paint_corners(painter, x, y, w, h, contrast)
                else:
                    painter.setPen(QPen(contrast, 1.8))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(QRectF(x, y, w, h), 3.5, 3.5)
            if settings["health_bar"] and player.health is not None and player.max_health:
                ratio = max(0.0, min(1.0, player.health / player.max_health))
                hx, hy, hh = x - 8, y, h
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color("#111215", 215))
                painter.drawRoundedRect(QRectF(hx, hy, 4, hh), 2, 2)
                painter.setBrush(QColor("#e8e8ea") if ratio > .5 else QColor("#b2b2b7"))
                painter.drawRoundedRect(QRectF(hx, hy + (1-ratio)*hh, 4, ratio*hh), 2, 2)
            if settings["head_dot"] and player.head:
                hx, hy = player.head
                if prev and prev.head:
                    hx = mix(prev.head[0], hx, blend)
                    hy = mix(prev.head[1], hy, blend)
                painter.setPen(QPen(color("#060606", 205), 2))
                painter.setBrush(color(settings["color"], 230))
                painter.drawEllipse(QPointF(hx, hy), 4, 4)
            if settings["center_dot"]:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color(settings["color"], 215))
                painter.drawEllipse(QPointF(x + w * .5, y + h * .5), 3, 3)
            if settings["names"] or settings["distance"]:
                label = player.name if settings["names"] else ""
                if settings["distance"] and player.distance is not None:
                    label += ("  ·  " if label else "") + f"{player.distance:.0f} studs"
                self._nameplate(painter, label, x, y, w)
        painter.end()

    @staticmethod
    def _nameplate(painter, name, x, y, width):
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        font_metrics = painter.fontMetrics()
        label = font_metrics.elidedText(name, Qt.TextElideMode.ElideRight, 190)
        tw = max(46, font_metrics.horizontalAdvance(label) + 20)
        left = x + width / 2 - tw / 2
        top = y - 28
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color("#080a13", 224))
        painter.drawRoundedRect(QRectF(left, top, tw, 23), 7, 7)
        painter.setPen(color("#f7f5ff", 248))
        painter.drawText(QRectF(left + 8, top + 1, tw - 16, 20),
                         Qt.AlignmentFlag.AlignCenter, label)
