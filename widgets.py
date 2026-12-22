"""Visual components shared by the desktop views."""
from functools import lru_cache
from html import escape

from PyQt6.QtCore import Qt, QRectF, QSize, QPointF, pyqtSignal
from PyQt6.QtGui import (QColor, QFont, QIcon, QPainter, QPen, QPixmap,
                         QFontMetrics)
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (QWidget, QFrame, QHBoxLayout, QVBoxLayout, QLabel,
                             QPushButton, QLineEdit, QTableWidget, QTableWidgetItem,
                             QAbstractItemView, QHeaderView, QStyledItemDelegate,
                             QStyle, QSizePolicy, QDialog, QComboBox, QDateEdit)
from motion import AnimatedSurface
from journal import UNKNOWN, RESULTS, display_name, short_time

from theme import theme, color as resolve, INK, MUTED, ACCENT, GREEN, RED, CORAL, LINE

LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
CENTER = Qt.AlignmentFlag.AlignCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
HAND = Qt.CursorShape.PointingHandCursor
# Paths in a common 24-pixel grid keep the icons crisp at Windows display scales.
PATHS = {
    "layers": "M2 7l10-5 10 5-10 5L2 7 M2 12l10 5 10-5 M2 17l10 5 10-5",
    "palette": "M12 3a9 9 0 1 0 0 18c3 0 1-4 3-5 2-1 6 1 6-4a9 9 0 0 0-9-9z M7 12h.4 M9 8h.4 M14 7h.4 M17 11h.4",
    "edit": "M4 16L16 4l4 4L8 20H4z M13 7l4 4",
    "save": "M4 4h13l3 3v13H4z M8 4v6h8V4 M8 20v-6h8v6",
    "swatch": "M12 4a8 8 0 1 1 0 16 8 8 0 1 1 0-16",
    "settings": "M3 6h4 M11 6h10 M3 18h10 M17 18h4 M3 12h10 M17 12h4 M11 6a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M17 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M17 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
    "grid": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "book": "M6 3h13v18H6a3 3 0 0 1 0-6h13 M3 18V6a3 3 0 0 1 3-3 M8 7h6 M8 10h4",
    "people": "M15 20v-1a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v1 M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0 M16 4a3.5 3.5 0 0 1 0 7 M17 14a5 5 0 0 1 5 5v1",
    "chart": "M4 20v-7h3v7z M11 20V4h3v16z M18 20V9h3v11z",
    "chip": "M5 5h14v14H5z M9 9h6v6H9z M9 2v3 M15 2v3 M9 19v3 M15 19v3 M2 9h3 M2 15h3 M19 9h3 M19 15h3",
    "card": "M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2 M2 10h20 M6 15h4",
    "radio": "M5 10q1 2 0 4 M9 7q3 5 0 10 M13 4q5 8 0 16 M17 1q7 11 0 22",
    "down": "M6 9l6 6 6-6", "next": "M9 6l6 6-6 6", "prev": "M15 6l-6 6 6 6",
    "arrow": "M4 12h16 M14 6l6 6-6 6",
    "download": "M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5",
    "check": "M5 12l5 5L20 6", "close": "M6 6l12 12M6 18L18 6",
    "plus": "M5 12h14 M12 5v14",
    "clock": "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 7v5l3 2",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6",
    "refresh": "M4 11a8 8 0 0 1 14-4l2 3m0-6v6h-6 M20 13a8 8 0 0 1-14 4l-2-3m0 6v-6h6",
    "copy": "M9 8h12v13H9z M15 5V3H3v13h3",
    "trash": "M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7",
    "plug": "M7 3v5 M15 3v5 M5 8h12v3a6 6 0 0 1-12 0z M11 17v4h6",
    "info": "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 11v5 M12 7v.4",
    "play": "M6 4l13 8-13 8z", "pause": "M8 5v14 M16 5v14",
}


@lru_cache(maxsize=180)
def _pix(key, color, size):
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
    <path d="{PATHS[key]}" stroke="{color}" stroke-width="1.85" fill="{color if key == 'swatch' else 'none'}"
    stroke-linejoin="round" stroke-linecap="round"/></svg>"""
    result = QPixmap(size*2, size*2)
    result.fill(Qt.GlobalColor.transparent)
    p = QPainter(result)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    result.setDevicePixelRatio(2)
    return result


def pix(key, color, size):
    return _pix(key, resolve(color), size)


def icon(key, color=INK, size=18):
    return QIcon(pix(key, color, size))


def font(size, weight=400, mono=False):
    f = QFont("Consolas" if mono else "Segoe UI")
    f.setPixelSize(theme.px(size))
    f.setWeight(QFont.Weight(weight))
    return f


def text(p, rect, value, size, color=INK, weight=400, align=LEFT, mono=False):
    p.setFont(font(size, weight, mono))
    p.setPen(QColor(resolve(color)))
    value = p.fontMetrics().elidedText(str(value), Qt.TextElideMode.ElideRight, max(0, int(rect.width())))
    p.drawText(QRectF(rect), align, value)


def style_label(item):
    size, color, weight = item.caption_style
    item.setStyleSheet(f"font-size:{theme.px(size)}px;color:{resolve(color)};font-weight:{weight}")


def label(value="", size=14, color=INK, weight=400, wrap=False):
    item = QLabel(value)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.caption_style = (size, color, weight)
    style_label(item)
    item.setWordWrap(wrap)
    return item


def button(title, call, key="", style="", tip=""):
    b = QPushButton((" " if title and key else "") + title)
    b.setCursor(HAND)
    b.setObjectName(style)
    if key:
        color = {"primary": "onbrand", "danger": "white", "link": ACCENT}.get(style, "body")
        b.image_key = (key, color)
        b.setIcon(icon(key, color))
        b.setIconSize(QSize(18, 18))
    b.clicked.connect(call)
    b.setToolTip(tip)
    b.setAccessibleName(title or tip)
    return b


def layout(parent=None, vertical=False, margins=0, gap=10):
    line = (QVBoxLayout if vertical else QHBoxLayout)(parent)
    line.setContentsMargins(*((margins,) * 4 if isinstance(margins, int) else margins))
    line.setSpacing(gap)
    return line


def panel(name="panel"):
    frame = QFrame()
    frame.setObjectName(name)
    return frame


def divider():
    w = panel("line")
    w.setFixedHeight(1)
    return w


def search_box(placeholder):
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    edit.search_icon = edit.addAction(icon("search", MUTED, 16), QLineEdit.ActionPosition.LeadingPosition)
    edit.setClearButtonEnabled(True)
    edit.setMinimumWidth(164)
    return edit


class Form(QDialog):
    def __init__(self, parent, title, caption=""):
        super().__init__(parent)
        self.setWindowTitle("Identra")
        self.setMinimumWidth(440)
        self.body = layout(self, True, 24, 10)
        self.body.addWidget(label(title, 22, weight=700))
        if caption:
            self.body.addWidget(label(caption, 14, MUTED, wrap=True))
        self.body.addSpacing(6)

    def exec(self):
        result = super().exec()
        self.deleteLater()
        return result

    def actions(self, title, key="", style="primary", cancel="Отмена", call=None):
        self.body.addSpacing(9)
        line = layout()
        self.body.addLayout(line)
        line.addStretch()
        line.addWidget(button(cancel, self.reject, style="quiet"))
        submit = button(title, call or self.accept, key, style)
        submit.setDefault(True)
        line.addWidget(submit)
        return submit


class Arrow:
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.drawPixmap(self.width()-26, (self.height()-16)//2, pix("down", MUTED, 16))


class Select(Arrow, QComboBox):
    def __init__(self, values=()):
        super().__init__()
        self.addItems(values)
        self.setCursor(HAND)


class DateField(Arrow, QDateEdit):
    pass


def rounded(p, rect, radius, color):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color if isinstance(color,QColor) else QColor(resolve(color)))
    p.drawRoundedRect(QRectF(rect), radius, radius)


class LastCard(AnimatedSurface):
    clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(310)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.row = None

    def show_row(self, row, today):
        self.row = row
        self.restyle(bool(row and row[3] == "DENIED"))
        self.today = today
        self.setCursor(HAND if row else Qt.CursorShape.ArrowCursor)
        self.setToolTip("Открыть событие" if row else "")
        self.update()

    def mouseReleaseEvent(self, e):
        if self.row and e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        signal = self.paint_background(p)
        ok = not self.row or self.row[3] == "ALLOWED"
        text(p,QRectF(23,16,w-70,24),"Последнее считывание",14,"#d7e6fb",600)
        max_name = w-45-(min(150,w*.34)-21)*signal
        if not self.row:
            text(p, QRectF(23,h/2-26,max_name,34), "Нет считываний", 22, "white", 700)
            text(p, QRectF(23,h/2+12,max_name,22), "Ожидание карты RFID", 14, "#dcecff")
            return
        stamp, uid, name, state = self.row
        name = display_name(name,state)
        size = 25
        while size > 17 and QFontMetrics(font(size,700)).horizontalAdvance(name) > max_name:
            size -= 1
        text(p,QRectF(23,h/2-35,max_name,36), name, size,"white",700)
        text(p,QRectF(24,h/2+3,w-42,24), "UID  "+uid, 15, "#dcecff",400,mono=True)
        width = (122 if ok else 111)+6*theme.scale
        fg = "#73f3cd" if ok else "#ffb8c5"
        rounded(p,QRectF(23,h-49,width,28),min(14,theme.small),"#0d433f" if ok else "#63273b")
        p.drawPixmap(33,h-43,pix("check" if ok else "close",fg,16))
        text(p,QRectF(53,h-50,width-34,29), RESULTS[state],13,fg,600)
        text(p,QRectF(39+width,h-51,w-54-width,30),short_time(stamp,self.today),14,"#dcecff",600,LEFT,True)


class Daily(QWidget):
    selected = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.values = 0, 0, 0
        self.setMinimumWidth(345)
        self.setMouseTracking(True)

    def target(self, point):
        if point.x() < min(180, self.width()*.44):
            return 0
        if 48 <= point.y() < 79:
            return 1
        if 79 <= point.y() < 110:
            return 2
        return 0

    def mouseMoveEvent(self, e):
        self.setCursor(HAND)
        self.setToolTip(["События за сегодня. Учитываются уникальные карты с разрешённым доступом.",
                         "Показать разрешённые считывания за сегодня",
                         "Показать отказы за сегодня"][self.target(e.position())])

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.target(e.position()))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        total, yes, unique = self.values
        x = min(90, w * .22)
        y = h/2
        diameter = min(122, x*1.45, h - 42)
        rect = QRectF(x - diameter/2, y - diameter/2, diameter, diameter)
        p.setPen(QPen(QColor(resolve(CORAL if total else "edge")), 10))
        p.drawEllipse(rect)
        if yes:
            p.setPen(QPen(QColor(resolve(GREEN)), 10, cap=Qt.PenCapStyle.FlatCap))
            p.drawArc(rect, 90*16, -round(5760*yes/total))
        p.save()
        p.translate(x, y)
        p.setPen(QPen(QColor(resolve("track")), 1.15))
        for i in range(48):
            p.drawLine(QPointF(0,diameter/2+10),QPointF(0,diameter/2+(15 if i%4==0 else 13)))
            p.rotate(7.5)
        p.restore()
        text(p, QRectF(x-51, y-31, 102, 39), total, 31 if total<10000 else 22, INK, 700, CENTER)
        forms = {1: "считывание", 2: "считывания", 3: "считывания", 4: "считывания"}
        unit = forms.get(total % 10 if total % 100 not in range(11, 15) else 0, "считываний")
        text(p, QRectF(x-52, y+6, 104, 22), unit, 13, MUTED, 400, CENTER)
        left = int(2*x+2)
        text(p, QRectF(left, 15, w-left-22, 26), "Сегодня", 18, INK, 700)
        for i, (name, value, color) in enumerate([("Разрешено", yes, GREEN), ("Отказано", total-yes, CORAL)]):
            yy = int(52+i*31)
            rounded(p, QRectF(left, yy+9, 9, 9), 4.5, color)
            text(p, QRectF(left+19, yy, w-left-82, 25), name, 14, "body")
            text(p, QRectF(w-76, yy, 53, 25), value, 16, INK, 600, RIGHT)
        p.fillRect(left, h-60, w-left-22, 1, QColor(resolve(LINE)))
        text(p, QRectF(left, h-50, w-left-62, 33), "Уникальных карт", 14, MUTED)
        text(p, QRectF(w-72, h-50, 49, 33), unique, 16, ACCENT, 700, RIGHT)


class Cells(QStyledItemDelegate):
    def paint(self, p, option, index):
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = option.rect
        p.translate(r.topLeft())
        w, h = r.width(), r.height()
        kind, value = index.data(Qt.ItemDataRole.UserRole)
        if option.state & QStyle.StateFlag.State_Selected:
            p.fillRect(0, 0, w, h, QColor(resolve("active")))
        elif index.row() == self.parent().hover_row:
            p.fillRect(0, 0, w, h, QColor(resolve("hover")))
        p.fillRect(0, h-1, w, 1, QColor(resolve("rule")))
        area = QRectF(21, 0, w-25, h)
        if kind == "person" and not theme.values["avatars"]:
            text(p, area, value, 14, INK if value != UNKNOWN else MUTED, 600)
        elif kind == "person":
            unknown = value == UNKNOWN
            bg, fg = ("raised", "muted") if unknown else theme.avatars[sum(map(ord, value)) % len(theme.avatars)]
            circle = QRectF(21, h/2-16, 32, 32)
            rounded(p, circle, 16, bg)
            if unknown:
                p.drawPixmap(28, int(h/2)-9, pix("card", fg, 18))
            else:
                initials = "".join(word[:1] for word in value.split()[:2]).upper()
                text(p, circle, initials, 12, fg, 600, CENTER)
            text(p, QRectF(64, 0, w-68, h), value, 14, MUTED if unknown else INK, 600)
        elif kind == "state":
            ok = value == "ALLOWED"
            fg = GREEN if ok else RED
            rounded(p, QRectF(21, h/2-13, (118 if ok else 106)+6*theme.scale, 26), 13, "positive" if ok else "negative")
            p.drawPixmap(30, int(h/2)-8, pix("check" if ok else "close", fg, 16))
            text(p, QRectF(50, 0, w-51, h), RESULTS[value], 13, fg, 600)
        elif kind == "next":
            p.drawPixmap(4, int(h/2)-8, pix("next", "muted", 16))
        elif kind in ("yes","no"):
            tone = GREEN if kind=="yes" else RED
            text(p,area,value,14,tone if value!="0" else MUTED,600)
        elif kind == "uid":
            text(p, area, value, 14, "muted", mono=True)
        else:
            text(p, area, value, 14, INK if kind == "bold" else "body", 600 if kind == "bold" else 400)
        p.restore()


class Grid(QTableWidget):
    open_row = pyqtSignal(object)

    def __init__(self, columns):
        super().__init__(0, len(columns)+1)
        self.rows = []
        self.hover_row = -1
        self.setItemDelegate(Cells(self))
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setShowGrid(False)
        self.setMouseTracking(True)
        self.viewport().setCursor(HAND)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(theme.row)
        self.columns = None
        self.set_columns(columns)
        self.cellEntered.connect(self.hover)
        self.cellClicked.connect(self.activate)
        self.setMinimumHeight(100)

    def set_columns(self, columns):
        if self.columns == columns:
            return
        self.columns = columns
        self.setRowCount(0)
        self.setColumnCount(len(columns)+1)
        self.setHorizontalHeaderLabels([title for title, _, _ in columns]+[""])
        head = self.horizontalHeader()
        head.setDefaultAlignment(LEFT)
        head.setFixedHeight(39)
        head.setMinimumSectionSize(26)
        self.kinds = [kind for _, kind, _ in columns]+["next"]
        for i, (_, _, width) in enumerate(columns+[("", "next", 38)]):
            head.setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed if width else QHeaderView.ResizeMode.Stretch)
            if width:
                self.setColumnWidth(i, width)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit_rows()

    def fit_rows(self):
        height = self.viewport().height()
        if height > 0:
            count = max(1, round(height/theme.row))
            self.verticalHeader().setDefaultSectionSize(max(theme.row-4, min(theme.row+4, height//count)))

    def hover(self, row, col):
        self.hover_row = row
        self.viewport().update()

    def leaveEvent(self, e):
        self.hover(-1, -1)
        super().leaveEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.activate(self.currentRow())
        else:
            super().keyPressEvent(e)

    def activate(self, row, col=0):
        if 0 <= row < len(self.rows):
            self.open_row.emit(self.rows[row])

    def fill(self, rows, values):
        self.setUpdatesEnabled(False)
        self.rows = rows
        self.setRowCount(0)
        self.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (kind, v) in enumerate(zip(self.kinds, [*values(row), ""])):
                v = str(v)
                item = QTableWidgetItem(RESULTS.get(v, v) if kind == "state" else v)
                item.setData(Qt.ItemDataRole.UserRole, (kind, v))
                if kind in ("person", "uid"):
                    item.setToolTip("<span>"+escape(v)+"</span>")
                self.setItem(r, c, item)
        self.hover_row = -1
        self.setUpdatesEnabled(True)


class Pager(QWidget):
    moved = pyqtSignal()
    size = 40

    def __init__(self):
        super().__init__()
        self.page = 0
        row = layout(self, margins=(18, 8, 13, 8))
        self.info = label("", 13, MUTED)
        self.before = button("", lambda: self.move(-1), "prev", "quiet", "Назад")
        self.after = button("", lambda: self.move(1), "next", "quiet", "Вперёд")
        row.addWidget(self.info)
        row.addStretch()
        row.addWidget(self.before)
        row.addWidget(self.after)

    def move(self, step):
        self.page += step
        self.moved.emit()

    def start(self, total):
        self.page = max(0, min(self.page, (total-1)//self.size))
        begin = self.page*self.size
        end = min(total, begin+self.size)
        self.info.setText(f"{begin+1}–{end} из {total}" if total else "Нет записей")
        self.before.setEnabled(begin > 0)
        self.after.setEnabled(end < total)
        self.setVisible(total > 0)
        return begin
