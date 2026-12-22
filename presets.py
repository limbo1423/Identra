"""Named snapshots of appearance, without attendance data or report filters."""
import json

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QLineEdit, QScrollArea, QSizePolicy, QWidget

from theme import (DEFAULTS, PLOT_KEYS, DESIGNS, Appearance, theme, color, validated,
                   save_json, ACCENT, MUTED, RED)
from motion import draw_surface, Surface
from reports import PLOT_PALETTES, TONES
from widgets import Form, button, label, layout, text, rounded, pix, HAND, CENTER

BUILT_INS = {
    "Аврора": DEFAULTS | dict(accent="#a69aff", design=1, wallpaper=True, wallpaper_pattern=5,
                             card_custom=True, card_first="#57f2ca", card_second="#6385ff",
                             wallpaper_custom=True, wallpaper_first="#584bfa", wallpaper_second="#ef53bd",
                             transparency=43) | dict(zip(PLOT_KEYS, PLOT_PALETTES["Аврора"])),
    "Янтарь": DEFAULTS | dict(base="Графит", accent="#ffb458", design=3, secondary="#fa6b76",
                             wallpaper=True, wallpaper_pattern=3, transparency=70, speed=0
                             ) | dict(zip(PLOT_KEYS, PLOT_PALETTES["Манго"])),
    "Лёд": DEFAULTS | dict(base="Светлая", accent="#1675d3", design=4, secondary="#20c4be",
                          corners=2, wallpaper=True, wallpaper_pattern=1, transparency=77
                          ) | dict(zip(PLOT_KEYS, PLOT_PALETTES["Лагуна"])),
}


def read_presets(path):
    if not path:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data,dict) or any(not name.strip() or not isinstance(v,dict)
                                        for name,v in data.items()):
        raise ValueError("Повреждён список пресетов")
    return {name:validated(v) for name,v in data.items()}


class PresetButton(QAbstractButton):
    def __init__(self,name,values,compact=False):
        super().__init__()
        self.setText(name)
        self.setAccessibleName("Применить пресет «"+name+"»")
        self.setToolTip(name+" · "+values["base"]+" · "+DESIGNS[values["design"]])
        self.setCursor(HAND)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.setFixedHeight(99 if compact else 67)
        self.compact = compact
        self.style_data = Appearance()
        self.style_data.configure(values)

    def paintEvent(self,event):
        style = self.style_data
        values = style.values
        w,h = self.width(),self.height()
        active = values==theme.values
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(1,1,w-2,h-2)
        rounded(p,box,theme.small,"active" if active else "hover" if self.underMouse() else "raised")
        if self.hasFocus() or active or self.underMouse():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(color(ACCENT)),1.4))
            p.drawRoundedRect(box,theme.small,theme.small)
        width = w-16 if self.compact else 99
        height = 55 if self.compact else 51
        p.save()
        p.translate(8,8)
        p.scale(width/385,height/173)
        draw_surface(p,385,173,Surface.from_settings(values),1.,20)
        p.restore()
        rounded(p,QRectF(17,18,23,5),2.5,style.colors["brand"])
        if self.compact:
            text(p,QRectF(6,64,w-12,30),self.text(),14,"body",600,CENTER)
        else:
            text(p,QRectF(119,6,w-155,25),self.text(),15,weight=600)
            text(p,QRectF(119,31,w-206,27),values["base"]+"   ·   "+DESIGNS[values["design"]],13,MUTED)
            for i,key in enumerate(PLOT_KEYS):
                tone = values[key] or style.colors[TONES[i]]
                rounded(p,QRectF(w-78+i*14,40,10,10),5,tone)
        if active:
            rounded(p,QRectF(w-31,8,23,23),11,ACCENT)
            p.drawPixmap(w-27,12,pix("check","onbrand",15))


class Presets(Form):
    def __init__(self,parent,path):
        super().__init__(parent,"Пресеты оформления")
        self.setMinimumWidth(570)
        self.body.setSpacing(8)
        self.path = path
        self.selection = None
        self.items = {}
        self.body.addWidget(label("Готовые темы",14,MUTED,600))
        line = layout()
        self.body.addLayout(line)
        self.starters = []
        for name,values in BUILT_INS.items():
            tile = PresetButton(name,values,True)
            tile.clicked.connect(lambda _,v=values:self.choose(v))
            line.addWidget(tile,1)
            self.starters.append(tile)
        self.body.addSpacing(4)
        header = layout()
        self.body.addLayout(header)
        header.addWidget(label("Мои пресеты",17,weight=600),1)
        self.save = button("Сохранить текущий",lambda:self.name_dialog(),"plus","primary")
        header.addWidget(self.save)
        self.listing = QScrollArea()
        self.listing.setWidgetResizable(True)
        self.listing.setFixedHeight(164)
        self.listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.addWidget(self.listing)
        self.status = label("Нажмите на пресет для применения. Быстрый вызов — Ctrl+Shift+P.",13,MUTED,wrap=True)
        footer = layout()
        self.body.addLayout(footer)
        footer.addWidget(self.status,1)
        footer.addWidget(button("Закрыть",self.reject,style="quiet"))
        try:
            self.items = read_presets(path) if path else parent.session_presets.copy()
        except (OSError,ValueError):
            self.save.setEnabled(False)
            self.status.setText("Не удалось прочитать пресеты. Запись отключена для сохранности файла.")
        self.rebuild()

    def rebuild(self):
        container = QWidget()
        container.setObjectName("shelf")
        container.setStyleSheet("QWidget#shelf {background:transparent}")
        column = layout(container,True,(0,2,5,2),6)
        self.tiles = {}
        if not self.items:
            hint = label("Здесь появятся сохранённые темы, фоны и цвета графиков."
                         if self.save.isEnabled() else "Список недоступен",14,MUTED,wrap=True)
            hint.setAlignment(CENTER)
            column.addWidget(hint,1)
        for name,values in self.items.items():
            row = layout(gap=4)
            column.addLayout(row)
            tile = PresetButton(name,values)
            tile.clicked.connect(lambda _,v=values:self.choose(v))
            self.tiles[name] = tile
            row.addWidget(tile,1)
            for key,title,action in (("edit","Переименовать",self.name_dialog),
                                     ("save","Заменить текущим оформлением",self.replace),
                                     ("trash","Удалить",self.remove)):
                btn = button("",lambda _,n=name,fn=action:fn(n),key,"quiet",title)
                btn.setAutoDefault(False)
                row.addWidget(btn)
        if self.items:
            column.addStretch()
        previous = self.listing.takeWidget()
        if previous:
            previous.deleteLater()
        self.listing.setWidget(container)

    def choose(self,values):
        self.selection = values.copy()
        self.accept()

    def commit(self,items,message):
        try:
            if self.path:
                save_json(items,self.path)
            else:
                self.parent().session_presets = items.copy()
        except OSError:
            self.status.setText("Не удалось записать пресеты. Проверьте доступ к папке.")
            return
        self.items = items
        self.rebuild()
        self.status.setText(message)

    def name_dialog(self,old=""):
        form = Form(self,"Переименовать пресет" if old else "Новый пресет")
        form.body.addWidget(label("Название",14,MUTED,600))
        edit = QLineEdit(old)
        edit.setMaxLength(36)
        edit.setPlaceholderText("Например, Вечерний режим")
        edit.selectAll()
        form.body.addWidget(edit)
        warning = label("",13,RED)
        form.body.addWidget(warning)
        submit = form.actions("Сохранить","check")
        taken = {s.casefold() for s in (*BUILT_INS,*self.items) if s!=old}

        def validate():
            name = edit.text().strip()
            duplicate = name.casefold() in taken
            submit.setEnabled(bool(name) and not duplicate)
            warning.setText("Это название уже используется." if duplicate else "")
        edit.textChanged.connect(validate)
        validate()
        if form.exec():
            name = edit.text().strip()
            items = self.items.copy()
            snapshot = items.pop(old) if old else theme.values.copy()
            self.commit({name:snapshot,**items},"Пресет переименован." if old else "Оформление сохранено.")

    def replace(self,name):
        form = Form(self,"Обновить пресет?",f"Текущее оформление заменит настройки «{name}».")
        form.actions("Заменить","save")
        if form.exec():
            self.commit(self.items | {name:theme.values.copy()},"Пресет обновлён.")

    def remove(self,name):
        form = Form(self,"Удалить пресет?",f"«{name}» исчезнет из списка. Оформление окна сохранится.")
        form.actions("Удалить","trash","danger")
        if form.exec():
            self.commit({k:v for k,v in self.items.items() if k!=name},"Пресет удалён.")

