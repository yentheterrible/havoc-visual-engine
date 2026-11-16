"""Premium dark Havoc desktop control center (Qt Widgets, no web dependency)."""
import os
import time
from pathlib import Path

import psutil
from PySide6.QtCore import QEasingCurve, Qt, QRectF, QPointF, QTimer, QVariantAnimation
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QLinearGradient,
                            QPainter, QPainterPath, QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox,
    QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QScrollArea,
    QSlider, QStackedWidget, QSystemTrayIcon, QMenu, QVBoxLayout, QWidget)

from . import __version__
from .settings import DEFAULTS

ASSETS = Path(__file__).resolve().parent.parent / "assets"
LOGO_PATH = ASSETS / "havoc_logo.jpg"

STYLE = """
* { font-family: 'Segoe UI Variable', 'Segoe UI', Arial; }
QWidget#base { background: #08090b; color: #f3f3f4; }
QFrame#sidebar { background: #0a0b0e; border-right: 1px solid #222326; }
QFrame#titlebar { background: #090a0c; border-bottom: 1px solid #242426; }
QLabel { color: #efeff1; background: transparent; }
QLabel#muted { color: #8d8d94; }
QLabel#tiny { color: #82828a; font-size: 10px; letter-spacing: 1px; font-weight: 700; }
QLabel#h1 { font-size: 30px; font-weight: 750; }
QLabel#h2 { font-size: 16px; font-weight: 700; }
QLabel#body { color: #9c9ca4; font-size: 12px; }
QFrame#card { background: #101114; border: 1px solid #292a2d; border-radius: 18px; }
QFrame#subcard { background: #151619; border: 1px solid #2b2c30; border-radius: 12px; }
QFrame#statusbar { background: #0b0c0e; border-top: 1px solid #242528; }
QPushButton { border: 0; color: #eeeeef; background: transparent; font-size: 12px; font-weight: 600; }
QPushButton#nav { color: #9c9ca3; text-align: left; border-radius: 10px; padding: 13px 17px; }
QPushButton#nav:hover { background: #1e1f22; color: #ffffff; }
QPushButton#nav[chosen="true"] { background: #242528; color: #ffffff; border-left: 2px solid #f2f2f3; }
QPushButton#primary { background: #eeeeef; color: #0b0b0d; padding: 12px 18px; border-radius: 10px; }
QPushButton#primary:hover { background: #ffffff; }
QPushButton#secondary { background: #222326; color: #e8e8eb; padding: 11px 17px; border-radius: 10px; border: 1px solid #393a3e; }
QPushButton#secondary:hover { background: #303135; }
QPushButton#windowControl, QPushButton#exitControl { color: #b0b0b6; min-width: 35px; min-height: 30px; border-radius: 8px; font-size: 16px; }
QPushButton#windowControl:hover { background: #25262a; color: #ffffff; }
QPushButton#exitControl:hover { background: #522329; color: #ffffff; }
QComboBox { background: #202125; color: #f2f2f3; border: 1px solid #36373c; border-radius: 9px; padding: 8px 12px; min-width: 135px; }
QComboBox:hover { border-color: #84848b; }
QComboBox QAbstractItemView { background: #1b1c1f; color: #f4f4f5; selection-background-color: #44454a; border: 1px solid #44454a; padding: 5px; }
QSlider { min-height: 28px; }
QSlider::groove:horizontal { height: 6px; border-radius: 3px; background: #34353a; }
QSlider::sub-page:horizontal { height: 6px; background: #d4d4d8; border-radius: 3px; }
QSlider::handle:horizontal { background: #f7f7f8; border: 3px solid #8b8b91; width: 17px; height: 17px; border-radius: 11px; margin: -8px 0; }
QSlider::handle:horizontal:hover { border-color: #ffffff; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 6px; }
QScrollBar::handle:vertical { background: #414247; border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
"""


def text_label(label, style=None, word_wrap=False):
    item = QLabel(label)
    if style:
        item.setObjectName(style)
    item.setWordWrap(word_wrap)
    return item


def make_card(layout=None, name="card"):
    card = QFrame()
    card.setObjectName(name)
    if layout is None:
        layout = QVBoxLayout(card)
    else:
        card.setLayout(layout)
    layout.setContentsMargins(19, 18, 19, 18)
    layout.setSpacing(10)
    return card, layout


class Switch(QCheckBox):
    def __init__(self, checked=False):
        super().__init__()
        self.setFixedSize(53, 29)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setChecked(checked)
        self._pos = 1.0 if checked else 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(170)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._move_thumb)
        self.toggled.connect(self._animate)

    def _move_thumb(self, value):
        self._pos = float(value)
        self.update()

    def _animate(self, state):
        self._animation.stop()
        self._animation.setStartValue(self._pos)
        self._animation.setEndValue(1.0 if state else 0.0)
        self._animation.start()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1, 3, 50, 23)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#37383d" if self._pos < .5 else "#d9d9dc"))
        painter.drawRoundedRect(rect, 11, 11)
        painter.setBrush(QColor("#e6e6e8" if self._pos < .5 else "#151518"))
        painter.drawEllipse(QRectF(4 + self._pos * 25, 6, 17, 17))
        painter.end()


class RoundedLogo(QWidget):
    def __init__(self, size=54):
        super().__init__()
        self.setFixedSize(size, size)
        self.pixmap = QPixmap(str(LOGO_PATH))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1, 1, self.width()-2, self.height()-2)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)
        p.setClipPath(path)
        p.fillRect(self.rect(), QColor("#282336"))
        if not self.pixmap.isNull():
            src = self.pixmap.rect()
            side = min(src.width(), src.height())
            x = (src.width() - side) * .5
            y = (src.height() - side) * .30
            p.drawPixmap(self.rect(), self.pixmap, QRectF(x, y, side, side).toRect())
        p.setClipping(False)
        p.setPen(QPen(QColor("#64557d"), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 14, 14)
        p.end()


class BrandHero(QFrame):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(190)
        self.setMaximumHeight(210)
        self.photo = QPixmap(str(LOGO_PATH))
        content = QVBoxLayout(self)
        content.setContentsMargins(28, 22, 28, 20)
        content.setSpacing(6)
        content.addWidget(text_label("HAVOC   /   VISUAL ENGINE   /   04", "tiny"))
        title = text_label("The quiet,\nall-in-one visual lab.", "h1")
        f = title.font(); f.setPointSize(21); f.setBold(True)
        title.setFont(f)
        content.addWidget(title)
        subtitle = text_label("Smooth projections. Low overhead.\nYour desktop, your controls.", "body", True)
        subtitle.setStyleSheet("color:#a7a7ae; font-size:13px;")
        content.addWidget(subtitle)
        content.addStretch()
        label = text_label("LOCAL ENGINE   •   LIVE CONTROLS", "tiny")
        label.setStyleSheet("color:#b8b8be;")
        content.addWidget(label)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(r.adjusted(1, 1, -1, -1), 15, 15)
        p.setClipPath(shape)
        base = QLinearGradient(0, 0, self.width(), self.height())
        base.setColorAt(0.0, QColor("#111215"))
        base.setColorAt(0.68, QColor("#191a1e"))
        base.setColorAt(1.0, QColor("#292a30"))
        p.fillRect(r, QBrush(base))
        if not self.photo.isNull():
            dst = QRectF(self.width()*.61, -12, self.width()*.43, self.height()+26)
            sw, sh = self.photo.width(), self.photo.height()
            aspect = dst.width()/dst.height()
            if sw/sh > aspect:
                cropw = sh * aspect
                source = QRectF((sw-cropw)/2, 0, cropw, sh)
            else:
                croph = sw / aspect
                source = QRectF(0, (sh-croph)*0.35, sw, croph)
            p.drawPixmap(dst, self.photo, source)
            fade = QLinearGradient(self.width()*.53, 0, self.width()*.9, 0)
            fade.setColorAt(0.0, QColor(17, 18, 21, 255))
            fade.setColorAt(.65, QColor(18, 19, 22, 125))
            fade.setColorAt(1, QColor(20, 21, 24, 110))
            p.fillRect(r, QBrush(fade))
        p.setClipping(False)
        p.setPen(QPen(QColor("#3b3c42"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), 15, 15)
        p.end()


class SilhouettePreview(QWidget):
    """Live, entirely local preview of what the chosen render style looks like."""
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.setMinimumHeight(280)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(), self.sizePolicy().verticalPolicy())

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#111214"))
        # Subtle engineering grid.
        p.setPen(QPen(QColor("#29292d"), .6))
        for x in range(0, self.width()+25, 25):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height()+25, 25):
            p.drawLine(0, y, self.width(), y)
        p.setPen(QColor("#a6a6ad"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        p.drawText(16, 23, "STYLE PREVIEW")
        p.setPen(QColor("#77777c"))
        p.drawText(16, self.height()-15, "R15   •   SILHOUETTE")
        c = self.settings.data
        cx = self.width()*.53
        unit = min(self.height()/290, self.width()/280)
        p.save()
        p.translate(cx, self.height()*.49)
        p.scale(unit, unit)
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        path.addEllipse(QRectF(-24,-105,48,48))
        for coords in [(-36,-53,72,92), (-67,-49,30,89), (37,-49,30,89),
                       (-32,33,29,95), (3,33,29,95), (-65,30,29,15), (36,30,29,15)]:
            path.addRoundedRect(QRectF(*coords), 9, 9)
        edge = path.simplified()
        if c["chams"] or c["outline"]:
            if c["chams"]:
                fill = QColor(c["color"])
                fill.setAlpha(round(255*c["opacity"]/100))
                p.setBrush(fill)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawPath(path)
            if c["outline"]:
                p.setBrush(Qt.BrushStyle.NoBrush)
                if c["glow"]:
                    p.setPen(QPen(QColor(221, 221, 226, 55), 5 + c["glow"]/19))
                    p.drawPath(edge)
                p.setPen(QPen(QColor(c["color"]), 2))
                p.drawPath(edge)
        if c["boxes"]:
            p.setPen(QPen(QColor(c["box_color"]), 2))
            if c["box_style"] == "Full":
                p.drawRoundedRect(QRectF(-75,-116,150,253), 4, 4)
            else:
                for sx in (-1,1):
                    for sy in (-1,1):
                        x = sx*75; y = 10 + sy*126
                        p.drawLine(QPointF(x,y),QPointF(x-sx*18,y))
                        p.drawLine(QPointF(x,y),QPointF(x,y-sy*18))
        if c["skeleton"]:
            p.setPen(QPen(QColor("#e7e4ff"), 3))
            for a,b in [((0,-83),(0,-25)),((0,-25),(0,35)),((0,-25),(-52,12)),
                        ((0,-25),(52,12)),((0,35),(-17,89)),((0,35),(17,89))]:
                p.drawLine(QPointF(*a),QPointF(*b))
        if c["head_dot"]:
            p.setBrush(QColor(c["color"]))
            p.setPen(QPen(QColor("#111111"), 2))
            p.drawEllipse(QPointF(0, -81), 5, 5)
        if c["center_dot"]:
            p.setBrush(QColor(c["color"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(0, 4), 4, 4)
        if c["health_bar"]:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#38383b"))
            p.drawRoundedRect(QRectF(-86, -109, 5, 241), 2, 2)
            p.setBrush(QColor("#dadadd"))
            p.drawRoundedRect(QRectF(-86, -55, 5, 187), 2, 2)
        if c["names"] or c["distance"]:
            p.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            p.setPen(QColor("#f3f1ff"))
            p.drawText(QRectF(-80,-143,160,21),Qt.AlignmentFlag.AlignCenter,"PLAYER_01 · 42 studs" if c["distance"] else "PLAYER_01")
        p.restore()
        p.end()


class SettingRow(QWidget):
    def __init__(self, title, subtitle, control):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 7, 0, 7)
        row.setSpacing(15)
        col = QVBoxLayout(); col.setSpacing(3)
        name = QLabel(title)
        name.setStyleSheet("font-weight:650; color:#eeeeef; font-size:12px;")
        sub = QLabel(subtitle)
        sub.setWordWrap(True)
        sub.setStyleSheet("font-size:11px; color:#909097;")
        col.addWidget(name); col.addWidget(sub)
        row.addLayout(col, 1)
        row.addWidget(control, alignment=Qt.AlignmentFlag.AlignVCenter)
        if isinstance(control, QCheckBox):
            self._toggle_control = control
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self._toggle_control = None

    def mouseReleaseEvent(self, event):
        if (self._toggle_control is not None and
                event.button() == Qt.MouseButton.LeftButton):
            self._toggle_control.toggle()
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class SliderRow(QWidget):
    def __init__(self, title, description, low, high, value, callback, suffix="%"):
        super().__init__()
        self.suffix = suffix
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 4, 0, 6)
        row = QHBoxLayout()
        label = QLabel(title)
        label.setStyleSheet("font-size:12px;font-weight:650;")
        self.value_label = QLabel(str(value) + suffix)
        self.value_label.setStyleSheet("color:#f0f0f1;font-size:12px;font-weight:700;")
        row.addWidget(label); row.addStretch(); row.addWidget(self.value_label)
        col.addLayout(row)
        sub = text_label(description, "body", True)
        col.addWidget(sub)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high); slider.setValue(value)
        slider.valueChanged.connect(lambda v: (self.value_label.setText(str(v)+suffix), callback(v)))
        col.addWidget(slider)
        self.slider = slider
        # Slider handles can be dragged without the mouse wheel accidentally changing values.
        slider.setFocusPolicy(Qt.FocusPolicy.StrongFocus)


class TitleBar(QFrame):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setObjectName("titlebar")
        self.setFixedHeight(58)
        self.drag_offset = None
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 4, 16, 4)
        brand = QLabel("H  /  HAVOC")
        brand.setStyleSheet("font-size:13px;font-weight:850;letter-spacing:2px;color:#f3f3f5;")
        row.addWidget(brand)
        crumb = QLabel("    VISUAL ENGINE  /  DESKTOP")
        crumb.setStyleSheet("color:#898990; font-size:10px; letter-spacing:1px;")
        row.addWidget(crumb)
        row.addStretch()
        minimize = QPushButton("—")
        minimize.setObjectName("windowControl")
        minimize.clicked.connect(owner.showMinimized)
        close = QPushButton("×")
        close.setObjectName("exitControl")
        close.clicked.connect(owner.close)
        row.addWidget(minimize); row.addWidget(close)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = event.globalPosition().toPoint() - self.owner.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.owner.move(event.globalPosition().toPoint() - self.drag_offset)
            event.accept()

    def mouseReleaseEvent(self, _event):
        self.drag_offset = None


class MainWindow(QMainWindow):
    def __init__(self, settings, store, overlay):
        super().__init__()
        self.settings = settings
        self.store = store
        self.overlay = overlay
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(240)
        self._save_timer.timeout.connect(self.settings.save)
        self._widgets = {}
        self.proc = psutil.Process(os.getpid())
        self.setWindowTitle("HAVOC — Visual Engine")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.resize(1160, 790)
        self.setMinimumSize(980, 660)
        self.setStyleSheet(STYLE)
        self.setWindowIcon(QIcon(str(LOGO_PATH)))

        root = QWidget(); root.setObjectName("base")
        self.setCentralWidget(root)
        column = QVBoxLayout(root)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(TitleBar(self))
        middle = QHBoxLayout(); middle.setContentsMargins(0,0,0,0); middle.setSpacing(0)
        column.addLayout(middle, 1)

        side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(236)
        s = QVBoxLayout(side); s.setContentsMargins(17, 26, 17, 20); s.setSpacing(6)
        logo_row = QHBoxLayout(); logo_row.setSpacing(13)
        logo_row.addWidget(RoundedLogo(53))
        lc = QVBoxLayout(); lc.setSpacing(2)
        label = QLabel("HAVOC"); label.setStyleSheet("font-size:19px;font-weight:850;letter-spacing:3px;")
        lc.addWidget(label)
        label = QLabel("V I S U A L   L A B")
        label.setStyleSheet("font-size:8px;font-weight:700;color:#a9a9af;")
        lc.addWidget(label)
        logo_row.addLayout(lc); logo_row.addStretch()
        s.addLayout(logo_row)
        s.addSpacing(30)
        s.addWidget(text_label("WORKSPACE", "tiny"))
        s.addSpacing(10)
        self.nav = []
        for icon, name in (("◫", "Overview"),("◈", "Visuals"),("▤", "Performance"),("◎", "About")):
            b = QPushButton(f"{icon}      {name}")
            b.setObjectName("nav")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            idx = len(self.nav)
            b.clicked.connect(lambda _, n=idx: self.navigate(n))
            s.addWidget(b)
            self.nav.append(b)
        s.addStretch()
        small, small_layout = make_card(name="subcard")
        small_layout.addWidget(text_label("LOCAL CONNECTION", "tiny"))
        self.sidebar_connection = QLabel("●  Waiting for sender")
        self.sidebar_connection.setStyleSheet("color:#b7b7bd; font-size:11px;")
        small_layout.addWidget(self.sidebar_connection)
        s.addWidget(small)
        s.addSpacing(13)
        s.addWidget(text_label("HAVOC ENGINE   ·   v"+__version__, "tiny"))
        middle.addWidget(side)

        right = QVBoxLayout(); right.setContentsMargins(0,0,0,0); right.setSpacing(0)
        middle.addLayout(right, 1)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        self.stack.addWidget(self._scroll_page(self._overview()))
        self.stack.addWidget(self._scroll_page(self._visuals()))
        self.stack.addWidget(self._scroll_page(self._performance()))
        self.stack.addWidget(self._scroll_page(self._about()))
        status = QFrame(); status.setObjectName("statusbar"); status.setFixedHeight(35)
        sr = QHBoxLayout(status); sr.setContentsMargins(22,0,24,0)
        self.footer_left = text_label("●  READY", "tiny")
        self.footer_left.setStyleSheet("color:#b9b9bd; font-size:10px;")
        sr.addWidget(self.footer_left); sr.addStretch()
        sr.addWidget(text_label("127.0.0.1:8765    •    LOCAL ONLY", "tiny"))
        right.addWidget(status)

        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(QIcon(str(LOGO_PATH)))
        menu = QMenu()
        menu.addAction("Open Havoc", self.bring_to_front)
        menu.addAction("Exit", self.close)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.bring_to_front() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.navigate(0)
        self.status_timer = QTimer(self); self.status_timer.setInterval(750)
        self.status_timer.timeout.connect(self.update_status)
        self.status_timer.start()
        self.update_status()

    def _scroll_page(self, body):
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        return scroll

    def _page(self, title, subtitle):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(30, 28, 31, 27)
        col.setSpacing(17)
        col.addWidget(text_label(title, "h1"))
        col.addWidget(text_label(subtitle, "body", True))
        return page, col

    def _toggle(self, key, title, description):
        switch = Switch(self.settings.get(key))
        switch.toggled.connect(lambda checked, k=key: self.update_setting(k, checked))
        self._widgets.setdefault(key, []).append(switch)
        return SettingRow(title, description, switch)

    def _slider(self, key, title, desc, lo=0, hi=100, suffix="%"):
        widget = SliderRow(title, desc, lo, hi, self.settings.get(key),
                           lambda value, k=key: self.update_setting(k, value), suffix)
        self._widgets.setdefault(key, []).append(widget.slider)
        return widget

    def _combo(self, key, values, title, desc):
        cb = QComboBox(); cb.addItems([str(v) for v in values]); cb.setCurrentText(str(self.settings.get(key)))
        cb.currentTextChanged.connect(lambda value: self.update_setting(key, int(value) if key in ("fps", "max_players") else value))
        self._widgets.setdefault(key, []).append(cb)
        return SettingRow(title, desc, cb)

    def _overview(self):
        page, col = self._page("Overview", "Your active visual workspace, at a glance.")
        col.addWidget(BrandHero())
        stats = QHBoxLayout(); stats.setSpacing(12)
        self.stat_labels = {}
        for key, heading, hint in (("connection","BRIDGE", "Local WebSocket"),
                                   ("players","PLAYERS", "In current frame"),
                                   ("ram","MEMORY", "Application usage")):
            card, layout = make_card(name="card")
            layout.addWidget(text_label(heading, "tiny"))
            val = QLabel("—")
            val.setStyleSheet("font-size:24px;font-weight:800;color:#f1f1f2;")
            layout.addWidget(val)
            layout.addWidget(text_label(hint, "body"))
            self.stat_labels[key] = val
            stats.addWidget(card, 1)
        col.addLayout(stats)
        card, content = make_card(name="card")
        content.addWidget(text_label("QUICK CONTROLS", "tiny"))
        content.addWidget(self._toggle("enabled", "Enable overlay", "Draw visuals when Roblox is active and data is fresh."))
        content.addWidget(self._toggle("chams", "Full-body chams", "Fill projected rig-part silhouettes. Enabled by default."))
        content.addWidget(self._toggle("focus_lock", "Hide outside Roblox", "Automatically hide on Discord, browsers and Alt+Tab."))
        col.addWidget(card)
        col.addStretch()
        return page

    def _visuals(self):
        page, col = self._page("Visuals", "Tune every layer without editing any Lua or Python files.")
        layout = QHBoxLayout(); layout.setSpacing(14)
        left, l = make_card(name="card")
        l.addWidget(text_label("CHARACTER LAYERS", "tiny"))
        for key, title, desc in (
            ("chams","Full-body chams","Fill projected body silhouettes, enabled by default."),
            ("outline","Highlight outlines","Sharp contour edges with optional soft glow."),
            ("boxes","2D boxes","Draw clean corner or full bounding boxes."),
            ("skeleton","Skeleton rig","R6 / R15 joint connections."),
            ("names","Player labels","Compact labels above characters."),
            ("tracers","Tracers","Optional lines from the viewport bottom."),
            ("health_bar","Health bars","Compact bars next to the projected character."),
            ("distance","Distance labels","Show character distance in Roblox studs."),
            ("head_dot","Head dots","Small markers at the projected head position."),
            ("center_dot","Center dots","Small markers at character centers.")):
            l.addWidget(self._toggle(key, title, desc))
        l.addStretch()
        layout.addWidget(left, 6)
        right = QVBoxLayout(); right.setSpacing(14)
        preview_card, preview = make_card(name="card")
        preview.setContentsMargins(10,10,10,10)
        self.preview = SilhouettePreview(self.settings)
        preview.addWidget(self.preview)
        right.addWidget(preview_card, 2)
        palette_card, palette = make_card(name="card")
        palette.addWidget(text_label("COLOR PALETTE", "tiny"))
        row = QHBoxLayout()
        for hue in ("#ffffff", "#d0d0d3", "#a6a6ae", "#74747d", "#d4d2cb"):
            b = QPushButton(); b.setFixedSize(32,32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("QPushButton { background:"+hue+"; border:2px solid #45454b; border-radius:9px;} QPushButton:hover{border:2px solid white;}")
            b.clicked.connect(lambda _, hex_color=hue: self.update_setting("color", hex_color))
            row.addWidget(b)
        row.addStretch()
        custom = QPushButton("CUSTOM")
        custom.setObjectName("secondary")
        custom.clicked.connect(self.custom_color)
        row.addWidget(custom)
        palette.addLayout(row)
        right.addWidget(palette_card, 1)
        layout.addLayout(right, 4)
        col.addLayout(layout)
        fine, fl = make_card(name="card")
        fl.addWidget(text_label("FINISH & DETAIL", "tiny"))
        sliders = QHBoxLayout(); sliders.setSpacing(25)
        sliders.addWidget(self._slider("opacity", "Fill opacity", "Transparency of the character fill.",5,95), 1)
        sliders.addWidget(self._slider("glow", "Outline glow", "Soft aura surrounding the silhouette.",0,100), 1)
        fl.addLayout(sliders)
        fl.addWidget(self._combo("box_style", ("Corners", "Full"), "Box appearance", "Choose your preferred 2D box shape."))
        col.addWidget(fine)
        col.addStretch()
        return page

    def _performance(self):
        page, col = self._page("Performance", "Smoothness first. Bounded buffers and zero background buildup.")
        card, layout = make_card(name="card")
        layout.addWidget(text_label("RENDERING ENGINE", "tiny"))
        layout.addWidget(self._combo("fps", (30,60,120), "Refresh rate", "60 FPS recommended; 120 costs more CPU/GPU."))
        layout.addWidget(self._combo("quality", ("Performance","Balanced","Ultra"), "Render quality", "Ultra adds a second glow pass and may use more CPU."))
        layout.addWidget(self._combo("max_players", (8,16,24,32,48), "Maximum visible players", "Limit expensive per-character drawing."))
        layout.addWidget(self._slider("interpolation", "Motion interpolation", "Blend frame movement between Luau updates.",0,100))
        col.addWidget(card)
        second, l = make_card(name="card")
        l.addWidget(text_label("APPLICATION BEHAVIOR", "tiny"))
        l.addWidget(self._toggle("focus_lock", "Focus-aware visibility", "Strict Roblox title + process check; hide instantly on switching apps."))
        l.addWidget(self._toggle("enabled", "Master render toggle", "Pauses overlay rendering, keeping the local listener available."))
        col.addWidget(second)
        hints, l = make_card(name="subcard")
        for line in ("•  No screenshots or frames are retained on disk.",
                     "•  Incoming packets replace the previous frame (bounded memory).",
                     "•  WebSocket compression is off and the queue is capped at one frame.",
                     "•  Silhouette paths are constructed once per incoming packet, not 60 times/second.",
                     "•  Overlay is restricted to Roblox's client area, rather than the full desktop."):
            l.addWidget(text_label(line,"body",True))
        col.addWidget(hints); col.addStretch()
        return page

    def _about(self):
        page, col = self._page("About Havoc", "A modern local visualization project built with Python, Qt and Luau.")
        hero = BrandHero(); col.addWidget(hero)
        card, l = make_card(name="card")
        l.addWidget(text_label("PROJECT ARCHITECTURE", "tiny"))
        for heading, desc in (
            ("EXECUTOR / LUAU", "Project Roblox character data and transmit it locally at 30 Hz."),
            ("LOCAL WEBSOCKET", "Move bounded JSON frames through 127.0.0.1:8765."),
            ("PYTHON / QT", "Render independent, click-through character silhouettes."),
            ("WIN32 FOREGROUND", "Show only while the active Windows process is RobloxPlayerBeta.exe.")):
            name = QLabel(heading); name.setStyleSheet("color:#d9d9dd;font-weight:800;font-size:11px;")
            l.addWidget(name)
            l.addWidget(text_label(desc,"body",True))
            l.addSpacing(8)
        col.addWidget(card)
        button = QPushButton("RESTORE DEFAULT SETTINGS")
        button.setObjectName("secondary")
        button.clicked.connect(self.reset_settings)
        col.addWidget(button)
        col.addStretch()
        return page

    def navigate(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, button in enumerate(self.nav):
            button.setProperty("chosen", "true" if i == idx else "false")
            button.style().unpolish(button)
            button.style().polish(button)

    def custom_color(self):
        chosen = QColorDialog.getColor(QColor(self.settings.get("color")), self, "Havoc accent color")
        if chosen.isValid():
            self.update_setting("color", chosen.name())

    def update_setting(self, key, value):
        self.settings.set(key, value, persist=False)
        self._save_timer.start()
        value = self.settings.get(key)
        for widget in self._widgets.get(key, []):
            if isinstance(widget, Switch):
                if widget.isChecked() != self.settings.get(key):
                    widget.blockSignals(True)
                    widget.setChecked(self.settings.get(key))
                    widget._pos = 1.0 if self.settings.get(key) else 0.0
                    widget.blockSignals(False)
                    widget.update()
            elif isinstance(widget, QSlider):
                if widget.value() != self.settings.get(key):
                    widget.blockSignals(True); widget.setValue(self.settings.get(key)); widget.blockSignals(False)
                    row = widget.parentWidget()
                    if hasattr(row, "value_label"):
                        row.value_label.setText(str(self.settings.get(key)) + row.suffix)
            elif isinstance(widget, QComboBox):
                if widget.currentText() != str(self.settings.get(key)):
                    widget.blockSignals(True); widget.setCurrentText(str(self.settings.get(key))); widget.blockSignals(False)
        if key == "fps":
            self.overlay.set_refresh_rate()
        elif key in ("quality","max_players"):
            self.overlay.seen_version = -1  # rebuild paths on next tick
        if key == "enabled" and not value:
            self.overlay.clear()
        if hasattr(self, "preview"):
            self.preview.update()

    def reset_settings(self):
        for key, value in DEFAULTS.items():
            self.update_setting(key, value)

    def update_status(self):
        s = self.store.snapshot()
        live = s["connections"] > 0 and s["age"] < .8
        players = len(s["frame"]["players"]) if live and s["frame"] else 0
        self.stat_labels["connection"].setText("ONLINE" if live else "IDLE")
        self.stat_labels["players"].setText(str(players))
        memory = self.proc.memory_info().rss / 1_048_576
        self.stat_labels["ram"].setText(f"{memory:.0f} MB")
        self.sidebar_connection.setText("●  Receiving frames" if live else "●  Waiting for sender")
        self.sidebar_connection.setStyleSheet("color:"+("#6be0c4" if live else "#a49ab8")+"; font-size:11px;")
        self.footer_left.setText((f"●  LIVE  •  {s['rx_hz']} Hz  •  {players} PLAYERS") if live else
                                 ("●  PORT BUSY / ERROR" if s["error"] else "●  READY  •  WAITING FOR ROBLOX"))

    def bring_to_front(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        self.overlay.clear()
        self.overlay.timer.stop()
        self._save_timer.stop()
        self.settings.save()
        self.tray.hide()
        QApplication.quit()
        event.accept()
