"""Selectable attendance metrics and chart rendering."""
from dataclasses import dataclass
from datetime import timedelta
import json
from math import ceil

from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import QPainter, QPainterPath, QLinearGradient, QColor, QPen
from PyQt6.QtWidgets import QAbstractButton, QWidget, QToolTip, QSizePolicy

from journal import Summary
from theme import (theme, color, INK, MUTED, ACCENT, GREEN, CORAL, LINE, PLOT_KEYS,
                   readable, save_json, contrast)
from widgets import HAND, CENTER, RIGHT, text, rounded, pix, button, icon, label, Form, layout
from appearance import ColorForm
from motion import rgba

METRICS = ("Все события","Разрешено","Отказано","Уникальные карты")
TONES = (ACCENT, GREEN, CORAL, ACCENT)
ICONS = ("radio","check","close","card")
GROUPS = ("По картам","По дням")
ORDERS = ("Сначала новые","Больше событий","Больше отказов")
PERIODS = ("7 дней","14 дней","30 дней","Сегодня","Вчера","Свои даты…")
CARD_COLUMNS = [("Пользователь","person",0),("UID карты","uid",138),("Дней","bold",75),
                ("Разрешено","yes",115),("Отказано","no",105),("Последнее","normal",154)]
DAY_COLUMNS = [("Дата","bold",0),("События","normal",99),("Карт","bold",87),
               ("Разрешено","yes",127),("Отказано","no",114),("Доля доступа","normal",147)]
LIMITS = {"span":5,"metric":4,"grain":2,"curve":2,"table":2,"order":3}


def load_view(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path else {}
    except (OSError,ValueError):
        data = {}
    if not isinstance(data,dict):
        data = {}
    return {key:v if type(v) is int and 0 <= v < limit else 0
            for key,limit in LIMITS.items() for v in [data.get(key)]}


def save_view(path, values):
    if path:
        save_json(values, path)


def plot_colors(values):
    return tuple(values[key] or color(role) for key, role in zip(PLOT_KEYS, TONES))


PLOT_PALETTES = {
    "Из темы": ("", "", "", ""),
    "Аврора": ("#aa92ff", "#46dfec", "#fc81bd", "#d7f895"),
    "Манго": ("#ffb458", "#55e6bc", "#ff7866", "#9cb2ff"),
    "Лагуна": ("#378ee0", "#1cb59e", "#dd6781", "#976be9"),
}


class ColorPreview(QWidget):
    """Sample the four series without changing the active chart or journal."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(102)
        self.tones = plot_colors(theme.values)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        all_scans, success, denied, unique = self.tones
        w = self.width()
        rounded(p, self.rect(), theme.small, "panel")
        for y in (24, 46, 68, 90):
            p.fillRect(10,y,w-20,1,QColor(color(LINE)))
        points = []
        for i,(a,b,c) in enumerate(((34,9,23),(47,12,33),(36,4,26),(39,13,22),
                                     (56,8,38),(50,5,28),(59,14,33),(48,7,30),(63,6,42))):
            x = 13+(w-26)*(i+.5)/9
            rounded(p,QRectF(x-10,90-a,20,a),3,success)
            rounded(p,QRectF(x-10,88-a-b,20,b),3,denied)
            points.append((QPointF(x,81-a-b),QPointF(x,90-c)))
        for j,tone in enumerate((all_scans,unique)):
            p.setPen(QPen(QColor(color("panel")),4.5))
            p.drawPolyline([pair[j] for pair in points])
            p.setPen(QPen(QColor(tone),2.5))
            p.drawPolyline([pair[j] for pair in points])
            p.setBrush(QColor(tone))
            p.setPen(QPen(QColor(color("panel")),1.2))
            for pair in points:
                p.drawEllipse(pair[j],3.6,3.6)


class PlotDialog(Form):
    def __init__(self,parent):
        super().__init__(parent,"Цвета графиков")
        self.setMinimumWidth(492)
        self.changes = {k:theme.values[k] for k in PLOT_KEYS}
        self.sample = ColorPreview()
        self.body.addWidget(self.sample)
        row = layout(gap=5)
        self.body.addLayout(row)
        self.sets = []
        for name,tones in PLOT_PALETTES.items():
            btn = button(name,lambda _,t=tones:self.replace(t),style="section")
            btn.setCheckable(True)
            row.addWidget(btn,1)
            self.sets.append(btn)
        self.swatches = []
        self.automatic = []
        for i,title in enumerate(METRICS):
            row = layout()
            self.body.addLayout(row)
            row.addWidget(label(title,14,"body",600),1)
            swatch = button("",lambda _,n=i:self.choose(n),tip="Цвет серии «"+title+"»")
            swatch.setFixedWidth(140)
            self.swatches.append(swatch)
            row.addWidget(swatch)
            auto = button("Авто",lambda _,n=i:self.change(n,""),style="section",tip="Использовать цвет темы")
            auto.setCheckable(True)
            auto.setFixedWidth(64)
            self.automatic.append(auto)
            row.addWidget(auto)
        self.note = label("",13,MUTED,wrap=True)
        self.note.setFixedHeight(39)
        self.body.addWidget(self.note)
        self.actions("Применить","check")
        self.refresh()

    def choose(self,index):
        picker = ColorForm(self,plot=(METRICS[index],self.sample.tones[index]))
        if picker.exec():
            self.change(index,picker.sample.name())

    def change(self,index,tone):
        self.changes[PLOT_KEYS[index]] = tone
        self.refresh()

    def replace(self,tones):
        self.changes = dict(zip(PLOT_KEYS,tones))
        self.refresh()

    def refresh(self):
        tones = self.sample.tones = plot_colors(self.changes)
        self.sample.update()
        for btn,values in zip(self.sets,PLOT_PALETTES.values()):
            btn.setChecked(tuple(self.changes.values())==values)
        for i,tone in enumerate(tones):
            self.swatches[i].setText("  "+tone.upper())
            self.swatches[i].setIcon(icon("swatch",tone))
            self.automatic[i].setChecked(not self.changes[PLOT_KEYS[i]])
        note = "В общих столбцах видны разрешения и отказы. Цвет всех событий задаёт цвет общей линии."
        if tones[1]==tones[2]:
            note = "Цвета разрешений и отказов совпадают. В одном столбце их будет сложно различить."
        elif min(contrast(tone,color("panel")) for tone in tones)<2:
            note = "Один из оттенков сливается с фоном. Для лучшей видимости измените его яркость."
        self.note.setText(note)


@dataclass(frozen=True)
class Bucket:
    stats: Summary
    period: tuple
    hour: int | None = None

    def caption(self, detailed=False):
        if self.hour is not None:
            return f"{self.hour:02}:00–{self.hour:02}:59" if detailed else f"{self.hour:02}"
        first,last = self.period
        if not detailed:
            return f"{first:%d.%m}"
        if first==last:
            return f"{first:%d.%m.%Y}"
        return f"{first:%d.%m.%Y} – {last:%d.%m.%Y}"


def buckets(journal,period,hourly):
    first,last = period
    n = (last-first).days+1
    step = max(1,ceil(n/42))
    group = "hour" if hourly else "day"
    rows = {r.key:r for r in journal.breakdown(period,group,step=step)}
    if hourly:
        for i in range(24):
            key = f"{i:02}"
            yield Bucket(rows.get(key,Summary(key)),period,i)
    else:
        for i in range(0,n,step):
            day = first+timedelta(days=i)
            key = day.isoformat()
            yield Bucket(rows.get(key,Summary(key)), (day, first+timedelta(days=min(i+step,n)-1)))


class Metric(QAbstractButton):
    def __init__(self, number):
        super().__init__()
        self.number = number
        self.value = 0
        self.part = ""
        self.setCursor(HAND)
        self.setCheckable(True)
        self.setAccessibleName(METRICS[number])
        self.setToolTip(("Все успешные и отклонённые считывания",
                         "Успешные считывания, включая повторы",
                         "Отклонённые считывания",
                         "Каждый UID с разрешённым доступом учитывается один раз за период")[number])
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.setFixedHeight(69)
        self.setMinimumWidth(127)

    def set_value(self, value, total):
        self.value = value
        self.part = f"{100*value/total:.1f}%".replace(".",",") if self.number in (1,2) and total else ""
        self.setAccessibleName(f"{METRICS[self.number]} {value} {self.part}")
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tone = plot_colors(theme.values)[self.number]
        w,h = self.width(),self.height()
        box = QRectF(.5,.5,w-1,h-1)
        if self.isChecked() or self.underMouse():
            rounded(p,box,theme.small,rgba(color(tone),.11 if self.isChecked() else .055))
        if self.isChecked() or self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(rgba(color(tone),.65),1.2))
            p.drawRoundedRect(box,theme.small,theme.small)
        p.drawPixmap(11,10,pix(ICONS[self.number],tone,17))
        text(p,QRectF(34,5,w-37,25),METRICS[self.number],13,"body",600)
        text(p,QRectF(12,27,w-(71 if self.part else 18),36),self.value,
             24 if self.value<10000 else 18,INK,700)
        if self.part:
            text(p,QRectF(w-74,31,62,29),self.part,13,readable(tone,color("panel")),600,RIGHT)


class Chart(QWidget):
    selected = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.data = []
        self.line = False
        self.metric = 0
        self.active = -1
        self.setMinimumHeight(98)
        self.setMaximumHeight(205)
        self.setMouseTracking(True)
        self.setCursor(HAND)

    def configure(self,data,metric,line):
        self.data = data
        self.metric = metric
        self.line = line
        self.active = -1
        self.update()

    def step(self):
        return (self.width()-62)/len(self.data)

    def mouseMoveEvent(self,e):
        if not self.data:
            return
        self.active = int((e.position().x()-42)//self.step())
        if 0<=self.active<len(self.data):
            item = self.data[self.active]
            stats = item.stats
            tip = (f"{item.caption(True)}\nСобытий — {stats.total}\nРазрешено — {stats.allowed}"
                   f"\nОтказано — {stats.denied}\nКарт с доступом — {stats.unique}"
                   f"\nДоля разрешений — {stats.ratio}")
            QToolTip.showText(e.globalPosition().toPoint(),tip,self)
        else:
            QToolTip.hideText()
        self.update()

    def leaveEvent(self,e):
        self.active = -1
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            self.mouseMoveEvent(e)
            if 0<=self.active<len(self.data):
                QToolTip.hideText()
                self.selected.emit(self.data[self.active])

    def paintEvent(self,e):
        if not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        values = [item.stats.values[self.metric] for item in self.data]
        slices = 4 if self.height()>121 else 3
        top = max(slices,ceil(max(values)/slices)*slices)
        tones = plot_colors(theme.values)
        tone = tones[self.metric]
        step = self.step()
        width = min(36,step*.56)
        height = self.height()-42
        base = height+17
        for i in range(slices+1):
            y = int(base-height*i/slices)
            p.fillRect(42,y,self.width()-62,1,QColor(color(LINE)))
            text(p,QRectF(0,y-10,35,20),top*i//slices,12,MUTED,align=RIGHT)
        points = []
        spacing = 26 if self.data[0].hour is not None else 47
        stride = max(1,ceil(spacing/step))
        for i,(bucket,value) in enumerate(zip(self.data,values)):
            x = 42+step*(i+.5)
            y = base-height*value/top
            points.append(QPointF(x,y))
            if self.active==i:
                rounded(p,QRectF(x-step*.46,9,step*.92,height+9),5,"hover")
            if i%stride==0:
                text(p,QRectF(x-24,base+3,48,21),bucket.caption(),12,MUTED,align=CENTER)
            if not self.line and value:
                if self.metric==0:
                    low = height*bucket.stats.allowed/top
                    high = height*bucket.stats.denied/top
                    if low:
                        rounded(p,QRectF(x-width/2,base-low,width,low),3,tones[1])
                    if high:
                        rounded(p,QRectF(x-width/2,y-(2 if low else 0),width,high),3,tones[2])
                else:
                    rounded(p,QRectF(x-width/2,y,width,base-y),3,tone)
        if self.line and len(points)>1:
            edge = QPainterPath(points[0])
            for point in points[1:]:
                edge.lineTo(point)
            area = QPainterPath(edge)
            area.lineTo(points[-1].x(),base)
            area.lineTo(points[0].x(),base)
            area.closeSubpath()
            fade = QLinearGradient(0,12,0,base)
            fade.setColorAt(0,rgba(color(tone),.24))
            fade.setColorAt(1,rgba(color(tone),0))
            p.fillPath(area,fade)
            p.strokePath(edge,QPen(QColor(color(tone)),2.3))
        for i,point in enumerate(points):
            if self.line:
                p.setPen(QPen(QColor(color("panel")),1.4))
                p.setBrush(QColor(color(tone)))
                r = 5 if i==self.active else 3.8
                p.drawEllipse(point,r,r)
            if step>52 or i==self.active:
                text(p,QRectF(point.x()-30,point.y()-19,60,17),values[i],12,"body",600,CENTER)

