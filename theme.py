"""Identra appearance. Use the same color roles for QSS, icons and custom painting."""
import json
import re
from pathlib import Path

from PyQt6.QtCore import QIODevice, QSaveFile
from PyQt6.QtGui import QColor, QPalette

SETTINGS = Path(__file__).with_name("identra-theme.json")
BASES = {
    #                 canvas     rail       surface    raised     border     strong     secondary  muted
    "Полночь":      ("#090e19", "#0e1524", "#121c2d", "#19253a", "#243349", "#f0f5ff", "#c4d2e8", "#93a5c1"),
    "Графит":       ("#111215", "#17181d", "#1c1e24", "#272a31", "#353942", "#f3f4f7", "#d0d2db", "#a0a5b3"),
    "Чёрная":       ("#000000", "#060708", "#0c0e11", "#16191e", "#292d32", "#f5f6fa", "#cbd2db", "#a0aab6"),
    "Светлая":      ("#f2f5fa", "#ffffff", "#ffffff", "#f3f6fb", "#dce3ee", "#162139", "#36455f", "#5b6d87"),
}
ACCENTS = ["#54adff", "#52e0cc", "#8ade85", "#ffba62", "#ff829c", "#c293ff", "#8995ff"]
PLOT_KEYS = ("plot_total", "plot_allowed", "plot_denied", "plot_unique")
DEFAULTS = dict(base="Полночь", accent=ACCENTS[0], size=1, density=1, corners=1, design=1,
                avatars=True, compact=False, secondary="", motion=2, speed=1, strength=74,
                wallpaper=False, wallpaper_pattern=0, transparency=45, wallpaper_speed=70,
                card_custom=False, card_first="", card_second="",
                wallpaper_custom=False, wallpaper_first="", wallpaper_second="")
DEFAULTS.update(dict.fromkeys(PLOT_KEYS, ""))
COLOR_KEYS = {"accent", "secondary", "card_first", "card_second", "wallpaper_first", "wallpaper_second", *PLOT_KEYS}
SCALES = ("Мелкий", "Обычный", "Крупный")
DENSITIES = ("Компактные", "Обычные", "Свободные")
CORNERS = ("Прямые", "Умеренные", "Скруглённые")
DESIGNS = ("Сигнал", "Волны", "Градиент", "Рельеф", "Звёзды")
MOTION = ("Без анимации", "Только переходы", "Живой фон")
SPEEDS = ("Медленно", "Обычно", "Быстро")
LIMITS = {"design":len(DESIGNS), "strength":101, "wallpaper_pattern":len(DESIGNS)+1,
          "transparency":101, "wallpaper_speed":201}
INK, MUTED, ACCENT, GREEN, RED, CORAL, LINE = "ink", "muted", "accent", "green", "red", "coral", "edge"


def mix(a, b, amount):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x*(1-amount)+y*amount) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))).name()


def luminance(value):
    rgb = QColor(value).getRgbF()[:3]
    return sum((c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4)*weight
               for c, weight in zip(rgb, (.2126, .7152, .0722)))


def contrast(fg, bg):
    light, dark = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (light+.05)/(dark+.05)


def readable(value, bg, minimum=4.5):
    target = "#000000" if luminance(bg) > .18 else "#ffffff"
    for i in range(21):
        candidate = mix(value, target, i / 20)
        if contrast(candidate, bg) >= minimum:
            return candidate
    return target


def validated(data):
    result = DEFAULTS.copy()
    if not isinstance(data, dict):
        return result
    for key, default in DEFAULTS.items():
        value = data.get(key)
        if type(value) is not type(default):
            continue
        if key in COLOR_KEYS and re.fullmatch(r"#[a-fA-F0-9]{6}", value):
            result[key] = value.lower()
        elif key == "base" and value in BASES:
            result[key] = value
        elif type(default) is bool:
            result[key] = value
        elif type(default) is int and 0 <= value < LIMITS.get(key,3):
            result[key] = value
    return result


def read_settings(path=SETTINGS):
    try:
        return validated(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return DEFAULTS.copy()


def save_settings(values, path=SETTINGS):
    save_json(validated(values), path)


def save_json(values, path):
    stream = QSaveFile(str(path))
    data = json.dumps(values, ensure_ascii=False, indent=2).encode("utf-8")
    if not stream.open(QIODevice.OpenModeFlag.WriteOnly) or stream.write(data) != len(data) or not stream.commit():
        raise OSError(stream.errorString())


class Appearance:
    def __init__(self):
        self.configure(DEFAULTS)

    def configure(self, values):
        self.values = v = validated(values)
        self.dark = v["base"] != "Светлая"
        self.scale = v["size"] - 1
        self.row = (43, 54, 65)[v["density"]]
        self.radius = (3, 15, 23)[v["corners"]]
        self.small = (3, 9, 17)[v["corners"]]
        self.colors = c = dict(zip(("canvas", "rail", "panel", "raised", "edge", "ink", "body", "muted"),
                                   BASES[v["base"]]))
        c["brand"] = readable(v["accent"], c["panel"], 3.2)
        c["active"] = mix(c["rail"], c["brand"], .16 if self.dark else .12)
        c["accent"] = readable(v["accent"], c["active"])
        c["onbrand"] = readable("#06101c" if luminance(c["brand"]) > .18 else "#ffffff", c["brand"])
        c["hot"] = mix(c["brand"], "#fff" if c["onbrand"] != "#ffffff" else "#000", .13)
        c["green"] = "#49dfb3" if self.dark else "#087757"
        c["red"] = "#ff8599" if self.dark else "#b02747"
        c["coral"] = "#ff718d" if self.dark else "#ec5474"
        c["positive"] = mix(c["panel"], c["green"], .13 if self.dark else .1)
        c["negative"] = mix(c["panel"], c["red"], .13 if self.dark else .1)
        c["stroke"] = mix(c["edge"], c["muted"], .18)
        c["hover"] = mix(c["panel"], c["brand"], .08)
        c["track"] = mix(c["edge"], c["muted"], .32)
        c["rule"] = mix(c["panel"], c["edge"], .72)
        c["input"] = mix(c["canvas"], c["panel"], .55) if self.dark else "#ffffff"
        self.avatars = [(mix(c["panel"], hue, .17), readable(hue, c["raised"]))
                        for hue in ("#5bd9cc", "#af93ff", "#78afff", "#ffb66c", "#ff91ba", "#abdc79")]

    def px(self, n):
        return n + self.scale if n >= 12 else n

    @property
    def show_wallpaper(self):
        return self.values["wallpaper"] and self.values["transparency"] < 100

    def apply(self, app):
        pal = app.style().standardPalette()
        for role, token in dict(Window="panel", WindowText="ink", Text="ink", ButtonText="ink",
                                Base="input", AlternateBase="raised", Button="raised",
                                Highlight="brand", HighlightedText="onbrand", PlaceholderText="muted",
                                Link="accent", ToolTipBase="raised", ToolTipText="ink").items():
            pal.setColor(getattr(QPalette.ColorRole, role), QColor(self.colors[token]))
        app.setPalette(pal)
        params = dict(self.colors, normal=self.px(14), tiny=self.px(13), navsize=self.px(15),
                      radius=self.radius, small=self.small)
        params.update(panelFill=params["panel"], railFill=params["rail"], tableFill=params["panel"])
        if self.show_wallpaper:
            # Only the panel fills are translucent. All text and controls stay opaque.
            for role, alpha in (("rail", 194), ("panel", 181)):
                r,g,b,_ = QColor(params[role]).getRgb()
                params[role+"Fill"] = f"rgba({r},{g},{b},{alpha})"
            params["tableFill"] = "transparent"
        app.setStyleSheet(re.sub(r"@(\w+)", lambda m: str(params[m[1]]), STYLE).replace(" px", "px"))


theme = Appearance()


def color(key):
    return theme.colors.get(key, key)


STYLE = """
* {color:@ink;font-family:'Segoe UI';font-size:@normal px;outline:0}
QWidget#window {background:@canvas}
QFrame#rail {background:@railFill;border-right:1px solid @edge}
QDialog,QMessageBox,QMenu,QCalendarWidget,QColorDialog {background:@panel}
QFrame#panel {background:@panelFill;border-radius:@radius px;border:1px solid @edge}
QFrame#device {background:@raised;border-radius:@radius px;border:1px solid @edge}
QFrame#line {background:@edge}
QLabel {background:transparent}
QToolTip {color:@ink; background:@raised; border:1px solid @stroke;padding:6px}
QPushButton, QLineEdit, QDateEdit, QComboBox {
 background:@raised; border:1px solid @stroke;border-radius:@small px;min-height:20px;padding:8px 13px;
 selection-background-color:@brand;selection-color:@onbrand}
QPushButton {font-weight:600}
QPushButton:hover {background:@active;border-color:@brand}
QPushButton:focus, QLineEdit:focus,QDateEdit:focus,QComboBox:focus {border:1px solid @accent}
QPushButton:pressed {background:@hover}
QPushButton#primary {background:@brand;border:1px solid @brand;color:@onbrand}
QPushButton#primary:hover {background:@hot}
QPushButton#danger {background:#bc3952;color:white;border:1px solid #bc3952}
QPushButton#danger:hover {background:#9e3642}
QPushButton#link,QPushButton#quiet {color:@accent;border:none;background:transparent;padding:6px 9px}
QPushButton#quiet {color:@body}
QPushButton#link:hover,QPushButton#quiet:hover {background:@hover}
QPushButton#nav {text-align:left;background:transparent;color:@muted;border:1px solid transparent;
 padding:11px 12px;font-size:@navsize px;border-radius:@small px}
QPushButton#nav:hover {background:@raised;color:@body}
QPushButton#nav:checked {background:@active;color:@accent}
QPushButton#nav:focus:!checked,QPushButton#link:focus,QPushButton#quiet:focus {border:1px solid @stroke}
QPushButton:disabled,QPushButton#primary:disabled,QPushButton#danger:disabled {
 background:@raised;color:@muted;border:1px solid @edge}
QPushButton#quiet:disabled {background:transparent;border:none}
QLineEdit, QComboBox, QDateEdit {background:@input;font-weight:400;padding-left:9px}
QComboBox, QDateEdit {padding-right:7px}
QComboBox::drop-down,QDateEdit::drop-down {width:26px;border:none}
QComboBox QAbstractItemView,QMenu {background:@panel;border:1px solid @stroke;
 selection-background-color:@active;selection-color:@accent;padding:4px}
QMenu::item {padding:8px 16px}
QMenu::item:selected {background:@active;border-radius:5px}
QTableWidget {border:0;background:@tableFill;gridline-color:@panel}
QHeaderView {background:@raised}
QHeaderView::section {border:0;background:@raised;color:@muted;
 font-size:@tiny px;font-weight:600;padding:0 0 0 21px}
QScrollBar:vertical {width:7px;background:@panel}
QScrollBar::handle:vertical {background:@track;min-height:28px;border-radius:3px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent}
QCalendarWidget QWidget {alternate-background-color:@raised}
QCalendarWidget QWidget#qt_calendar_navigationbar,QCalendarWidget QToolButton {background:@raised;color:@ink;padding:5px}
QCalendarWidget QAbstractItemView {background:@panel;selection-background-color:@brand;selection-color:@onbrand}
QScrollArea {border:0;background:transparent}
QPushButton#section {background:transparent;color:@muted;border-color:transparent;padding:7px 4px}
QPushButton#section:checked {background:@active;color:@accent}
QPushButton#section:hover {border-color:@stroke}
QSlider::groove:horizontal {height:5px;border-radius:2px;background:@stroke}
QSlider::sub-page:horizontal {background:@brand;border-radius:2px}
QSlider::handle:horizontal {width:15px;margin:-5px 0;background:@brand;border-radius:7px}
QCheckBox {spacing:10px}
QCheckBox::indicator {width:16px;height:16px;background:@input;border:1px solid @stroke;border-radius:5px}
QCheckBox::indicator:checked {background:@brand;border:3px solid @input; width:12px;height:12px}
"""

