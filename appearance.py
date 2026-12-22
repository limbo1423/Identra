"""Live appearance editor for Identra."""
from datetime import datetime
import re
from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QLinearGradient, QPainterPath
from PyQt6.QtWidgets import (QAbstractButton, QWidget, QScrollArea, QCheckBox,
                             QLineEdit, QSizePolicy, QSlider, QStackedWidget, QButtonGroup)

from theme import (BASES, ACCENTS, SCALES, DENSITIES, CORNERS, DESIGNS, MOTION, SPEEDS, Appearance,
                   theme, MUTED, ACCENT, color, readable)
from widgets import (Grid, LastCard, Select, button, divider, label, layout, panel, Form,
                     icon, pix, rounded, text, CENTER, HAND)
from journal import UNKNOWN
from motion import companion, draw_surface, Surface, palette_pair


class Option(QAbstractButton):
    """A small palette preview or a single accent swatch."""
    def __init__(self, value, caption):
        super().__init__()
        self.value = value
        self.setCursor(HAND)
        self.setToolTip(caption)
        self.setAccessibleName(caption)
        self.setCheckable(True)
        if value in BASES:
            self.setMinimumWidth(76)
            self.setFixedHeight(86)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.setFixedSize(33, 33)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h = self.width(),self.height()
        chosen = self.isChecked()
        edge = ACCENT if chosen else MUTED if self.underMouse() or self.hasFocus() else "edge"
        if self.value in BASES:
            bg, rail, surface, raised, _, _, secondary, _ = BASES[self.value]
            area = QRectF(1,1,w-2,53)
            radius = min(9, theme.small)
            rounded(p, area, radius, bg)
            rounded(p, QRectF(7,7,w*.22,41),3,rail)
            rounded(p, QRectF(10,12,w*.22-6,5),2,theme.values["accent"])
            for dy in (22,30):
                rounded(p,QRectF(10,dy,w*.22-6,3),1,raised)
            x = 12+w*.22
            rounded(p,QRectF(x,8,w-x-7,16),3,theme.values["accent"])
            rounded(p,QRectF(x,28,w-x-7,19),3,surface)
            for dy in (33,39):
                rounded(p,QRectF(x+4,dy,w-x-17,2),1,secondary)
            text(p,QRectF(0,55,w,29),self.value,13,ACCENT if chosen else "body",600,CENTER)
        else:
            area = QRectF(1,1,w-2,h-2)
            radius = 16
            rounded(p,QRectF(4,4,w-8,h-8),13,self.value)
            if chosen:
                p.drawPixmap(8,8,pix("check",readable("#081226",self.value),17))
            edge = self.value if chosen else edge
        p.setPen(QPen(QColor(color(edge)), 2 if chosen else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(area, radius, radius)


class PatternButton(QAbstractButton):
    def __init__(self, number, name, layer):
        super().__init__()
        self.number = number
        self.layer = layer
        self.setText(name)
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.setCheckable(True)
        self.setCursor(HAND)
        self.setMinimumWidth(60)
        self.setFixedHeight(78)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        radius = min(9, theme.small)
        area = QRectF(1,1,w-2,49)
        state = Surface.from_settings(theme.values | {"design":self.number,"strength":92},layer=self.layer)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(area, radius, radius)
        p.setClipPath(clip)
        p.scale(w/255, 51/184)
        p.translate(-204,0)
        draw_surface(p,460,184,state,.7,0)
        p.restore()
        edge = ACCENT if self.isChecked() else MUTED if self.underMouse() or self.hasFocus() else "edge"
        p.setPen(QPen(QColor(color(edge)), 2 if self.isChecked() else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(area,radius,radius)
        text(p,QRectF(0,51,w,27),self.text(),12,ACCENT if self.isChecked() else "body",600,CENTER)


class Switch(QCheckBox):
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y = self.height()/2
        on = self.isChecked()
        rounded(p, QRectF(1,y-9,33,18), 9, "brand" if on else "track")
        rounded(p, QRectF(19 if on else 4,y-6,12,12), 6, "onbrand" if on else "panel")
        text(p,QRectF(45,0,self.width()-45,self.height()),self.text(),14,"body")
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(color(ACCENT)),1))
            p.drawRoundedRect(QRectF(.5,y-11,36,22),11,11)

    def hitButton(self, pos):
        return self.rect().contains(pos)


class PaletteControls(QWidget):
    """Keep both manual tones while temporarily following the interface theme."""
    def __init__(self, editor, layer, title):
        super().__init__()
        self.editor = editor
        self.layer = layer
        self.title = title
        column = layout(self,True,gap=5)
        row = layout()
        column.addLayout(row)
        row.addWidget(label(title,16,weight=600),1)
        self.custom = Switch("Свои цвета")
        self.custom.setCursor(HAND)
        self.custom.setAccessibleName(title+" · свои цвета")
        self.custom.setToolTip("Выключите, чтобы взять цвета темы. Выбранные вручную оттенки сохранятся.")
        self.custom.setFixedSize(144,26)
        self.custom.clicked.connect(self.toggle)
        row.addWidget(self.custom)
        row = layout(gap=8)
        column.addLayout(row)
        self.buttons = []
        for i, caption in enumerate(("Первый цвет","Второй цвет")):
            btn = button("",lambda _, index=i:self.choose(index),tip=caption+" · "+title)
            self.buttons.append(btn)
            row.addWidget(btn,1)
        self.strip = panel("strip")
        self.strip.setFixedHeight(5)
        column.addWidget(self.strip)

    def store(self, first, second):
        self.editor.change(**{self.layer+"_custom":True, self.layer+"_first":first,
                              self.layer+"_second":second})

    def toggle(self, enabled):
        if enabled:
            self.store(*palette_pair(theme.values,self.layer,custom=True))
        else:
            self.editor.change(**{self.layer+"_custom":False})

    def choose(self, index):
        pair = list(palette_pair(theme.values,self.layer))
        dialog = ColorForm(self, layer=self.layer, index=index)
        if dialog.exec():
            pair[index] = dialog.sample.name()
            self.store(*pair)

    def sync(self):
        pair = palette_pair(theme.values,self.layer)
        self.custom.setChecked(theme.values[self.layer+"_custom"])
        for btn,tone in zip(self.buttons,pair):
            btn.setText("   "+tone.upper())
            btn.setIcon(icon("swatch",tone,18))
        self.strip.setStyleSheet("QFrame#strip {border-radius:2px;background:qlineargradient("
                                 f"x1:0,y1:0,x2:1,y2:0,stop:0 {pair[0]}, stop:1 {pair[1]})}}")


class Editor(QWidget):
    edited = pyqtSignal(dict)
    palette_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        body = layout(self, gap=17)
        left = panel()
        body.addWidget(left, 11)
        column = layout(left, True, margins=(6,12,6,12), gap=10)
        tabs = layout(margins=(10,0,10,0), gap=6)
        column.addLayout(tabs)
        self.sections = QStackedWidget()
        self.tab_group = QButtonGroup(self)
        column.addWidget(self.sections, 1)
        pages = []
        for i,title in enumerate(("Цвет и карта","Фон окна","Интерфейс")):
            tab = button(title,lambda _, ix=i:self.sections.setCurrentIndex(ix),style="section")
            self.tab_group.addButton(tab)
            tab.setCheckable(True)
            tab.setChecked(i==0)
            tabs.addWidget(tab,1)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.sections.addWidget(scroll)
            sheet = QWidget()
            sheet.setObjectName("sheet")
            sheet.setStyleSheet("QWidget#sheet {background:transparent}")
            scroll.setWidget(sheet)
            pages.append(layout(sheet, True, (12,3,12,5), 10))
        options,background,interface = pages
        options.addWidget(label("Тема", 17, weight=600))
        row = layout(gap=8)
        options.addLayout(row)
        self.bases = []
        for name in BASES:
            item = Option(name, name)
            item.clicked.connect(lambda _, value=name: self.change(base=value))
            row.addWidget(item)
            self.bases.append(item)
        options.addWidget(divider())
        options.addWidget(label("Акцентный цвет", 17, weight=600))
        row = layout(gap=5)
        options.addLayout(row)
        self.swatches = []
        for code, name in zip(ACCENTS, ("Голубой", "Мятный", "Зелёный", "Янтарный",
                                       "Розовый", "Фиолетовый", "Индиго")):
            item = Option(code, name)
            item.clicked.connect(lambda _, value=code: self.change(accent=value))
            self.swatches.append(item)
            row.addWidget(item)
        row.addStretch()
        self.custom = button("", lambda:self.choose(), tip="Выбрать свой цвет или ввести HEX")
        self.custom.setMinimumWidth(92)
        row.addWidget(self.custom)
        options.addWidget(divider())
        row = layout()
        options.addLayout(row)
        row.addWidget(label("Второй цвет темы",14,"body",600),1)
        self.automatic = button("Авто",lambda:self.change(secondary=""), style="section",
                                tip="Подобрать второй цвет по акценту")
        self.automatic.setCheckable(True)
        self.automatic.setFixedWidth(61)
        row.addWidget(self.automatic)
        self.secondary = button("",lambda:self.choose(True),tip="Выбрать второй цвет фона")
        self.secondary.setMinimumWidth(92)
        row.addWidget(self.secondary)
        options.addWidget(divider())
        self.card_colors = PaletteControls(self,"card","Фон карты")
        options.addWidget(self.card_colors)
        self.patterns = self.pattern_row(options,"design")

        self.choices = {}
        interface.addWidget(label("Текст и таблицы",17,weight=600))
        for page, key, title, choices in ((options,"motion","Анимация",MOTION),
                                          (options,"speed","Скорость",SPEEDS),
                                          (interface,"size","Размер текста",SCALES),
                                          (interface,"density","Строки таблиц",DENSITIES),
                                          (interface,"corners","Углы панелей",CORNERS)):
            row = layout(gap=6)
            page.addLayout(row)
            field = Select(choices)
            field.setMinimumWidth(179)
            field.setAccessibleName(title)
            field.activated.connect(lambda index, k=key: self.change(**{k:index}))
            self.choices[key] = field
            row.addWidget(label(title, 14, "body", 600), 1)
            row.addWidget(field)
        self.sliders = {}
        self.strength,self.percent = self.slider_row(options,"strength","Яркость эффекта")
        options.addStretch()

        self.wallpaper = Switch("Анимированный фон всего окна")
        self.wallpaper.setFixedHeight(32)
        self.wallpaper.setCursor(HAND)
        self.wallpaper.clicked.connect(lambda checked:self.change(wallpaper=checked))
        background.addWidget(self.wallpaper)
        background.addWidget(label("Фон виден за меню и панелями во всех разделах приложения.",
                                   13, MUTED, wrap=True))
        background.addSpacing(5)
        background.addWidget(divider())
        self.window_colors = PaletteControls(self,"wallpaper","Цвета окна")
        background.addWidget(self.window_colors)
        head = layout()
        head.addWidget(label("Рисунок",17,weight=600))
        head.addStretch()
        self.match_card = button("Как на карте",lambda:self.change(wallpaper_pattern=0),style="section",
                                 tip="Повторять рисунок карты, сохраняя палитру окна")
        self.match_card.setCheckable(True)
        head.addWidget(self.match_card)
        background.addLayout(head)
        self.wall_patterns = self.pattern_row(background,"wallpaper_pattern")
        background.addWidget(divider())
        background.addWidget(label("Параметры фона",17,weight=600))
        self.transparency,_ = self.slider_row(background,"transparency","Прозрачность")
        background.addWidget(label("При 100% рисунок полностью скрыт.",13,MUTED,wrap=True))
        background.addSpacing(6)
        self.wall_speed,_ = self.slider_row(background,"wallpaper_speed","Скорость",200)
        background.addWidget(label("При 0% фон неподвижен. Скорость карты задаётся отдельно.",13,MUTED,wrap=True))
        background.addStretch()
        interface.addWidget(divider())
        interface.addWidget(label("Навигация и профили",17,weight=600))
        self.initials = Switch("Показывать инициалы в таблицах")
        self.initials.setFixedHeight(26)
        self.initials.setCursor(HAND)
        self.initials.clicked.connect(lambda enabled: self.change(avatars=enabled))
        interface.addWidget(self.initials)
        self.compact = Switch("Всегда сворачивать боковое меню")
        self.compact.setFixedHeight(26)
        self.compact.setCursor(HAND)
        self.compact.clicked.connect(lambda enabled: self.change(compact=enabled))
        interface.addWidget(self.compact)
        interface.addWidget(divider())
        self.chart_colors = button("Цвета графиков",lambda:self.palette_requested.emit(),"palette")
        interface.addWidget(self.chart_colors)
        interface.addStretch()

        right = layout(vertical=True, gap=16)
        body.addLayout(right, 10)
        self.example = LastCard()
        self.example.setFixedHeight(184)
        self.example.clicked.connect(self.flip)
        self.denied = True
        self.flip()
        right.addWidget(self.example)
        demo = panel()
        right.addWidget(demo,1)
        contents = layout(demo,True,(1,1,1,9),0)
        head = layout(margins=(18,11,11,11))
        head.addWidget(label("Предпросмотр",16,weight=600))
        head.addStretch()
        head.addWidget(button("Сменить статус",self.flip,style="link"))
        contents.addLayout(head)
        self.table = Grid([("Пользователь","person",0),("Результат","state",147)])
        self.table.setColumnHidden(2, True)
        self.table.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setSelectionMode(Grid.SelectionMode.NoSelection)
        self.table.fill([("Анна Смирнова","ALLOWED"),(UNKNOWN,"DENIED"),
                         ("Кирилл Зайцев","ALLOWED"),("Дарья Власова","ALLOWED"),
                         ("Максим Попов","ALLOWED"),("София Белова","ALLOWED"),
                         ("Артём Волков","ALLOWED")], lambda item:item)
        contents.addWidget(self.table,1)
        self.sync()

    def pattern_row(self, page, key):
        row = layout(gap=6)
        page.addLayout(row)
        items = []
        for index, name in enumerate(DESIGNS):
            item = PatternButton(index,name,"card" if key=="design" else "wallpaper")
            items.append(item)
            row.addWidget(item,1)
            number = index+1 if key=="wallpaper_pattern" else index
            item.clicked.connect(lambda _, n=number:self.change(**{key:n}))
        return items

    def slider_row(self, page, key, title, maximum=100):
        row = layout(gap=10)
        page.addLayout(row)
        caption = label(title,14,"body",600)
        caption.setMinimumWidth(120)
        row.addWidget(caption)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setAccessibleName(title)
        slider.setRange(0,maximum)
        slider.valueChanged.connect(lambda n:self.change(**{key:n}))
        row.addWidget(slider,1)
        value = label("",13,ACCENT,600)
        value.setFixedWidth(45)
        value.setAlignment(CENTER)
        row.addWidget(value)
        self.sliders[key] = (slider,value)
        return slider,value

    def sync_sliders(self):
        for key,(slider,value) in self.sliders.items():
            n = theme.values[key]
            blocked = slider.blockSignals(True)
            slider.setValue(n)
            slider.blockSignals(blocked)
            value.setText(f"{n}%")

    def flip(self):
        self.denied = not self.denied
        now = datetime.now()
        card = ("991287435","UNKNOWN","DENIED") if self.denied else ("1623625340","Анна Смирнова","ALLOWED")
        self.example.show_row((now.isoformat(), *card), now.date())
        self.example.setToolTip("Сменить статус примера")

    def change(self, **changes):
        self.edited.emit(theme.values | changes)

    def choose(self, secondary=False):
        dialog = ColorForm(self,secondary)
        if dialog.exec():
            self.change(**{("secondary" if secondary else "accent"):dialog.sample.name()})

    def sync(self):
        values = theme.values
        self.card_colors.sync()
        self.window_colors.sync()
        for item in self.bases + self.swatches:
            item.setChecked(item.value in (values["base"], values["accent"]))
            item.update()
        for key, field in self.choices.items():
            field.setCurrentIndex(values[key])
        for pattern in self.patterns:
            pattern.setChecked(values["design"] == pattern.number)
            pattern.update()
        self.wallpaper.setChecked(values["wallpaper"])
        self.match_card.setChecked(values["wallpaper_pattern"]==0)
        selected = (values["wallpaper_pattern"] or values["design"]+1)-1
        for pattern in self.wall_patterns:
            pattern.setChecked(pattern.number==selected)
            pattern.update()
        self.automatic.setChecked(not values["secondary"])
        second = values["secondary"] or companion(values["accent"])
        self.secondary.setText(second.upper())
        self.secondary.setStyleSheet("padding:6px;color:"+readable(second,color("raised")))
        self.choices["speed"].setEnabled(values["motion"] != 0)
        self.sync_sliders()
        self.initials.setChecked(values["avatars"])
        self.compact.setChecked(values["compact"])
        self.custom.setText(values["accent"].upper())
        self.custom.setStyleSheet("padding:6px;color:"+color(ACCENT))
        self.example.update()
        self.table.fit_rows()
        self.table.viewport().update()



class ColorPlane(QWidget):
    """Saturation/value field with a separate hue strip."""
    picked = pyqtSignal(QColor)
    box_height = 162
    bar_top = 181

    def __init__(self):
        super().__init__()
        self.setFixedHeight(207)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.hue = self.sat = self.value = 0.
        self.drag = None

    def show_color(self, sample):
        hue, self.sat, self.value, _ = sample.getHsvF()
        if hue >= 0:
            self.hue = hue
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag = "plane" if e.position().y() < self.bar_top-7 else "hue"
            self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if self.drag is None:
            return
        x = max(0., min(1., (e.position().x()-7)/(self.width()-14)))
        if self.drag == "plane":
            self.sat = x
            self.value = 1-max(0., min(1., (e.position().y()-7)/self.box_height))
        else:
            self.hue = x
        self.picked.emit(QColor.fromHsvF(self.hue, self.sat, self.value))
        self.update()

    def mouseReleaseEvent(self, e):
        self.drag = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        span = self.width()-14
        field = QPainterPath()
        field.addRoundedRect(QRectF(7,7,span,self.box_height),10,10)
        ramp = QLinearGradient(7,0,span+7,0)
        ramp.setColorAt(0,QColor("white"))
        ramp.setColorAt(1,QColor.fromHsvF(self.hue,1.,1.))
        p.fillPath(field,ramp)
        fade = QLinearGradient(0,7,0,7+self.box_height)
        fade.setColorAt(0,QColor(0,0,0,0))
        fade.setColorAt(1,QColor("black"))
        p.fillPath(field,fade)
        rainbow = QLinearGradient(7,0,span+7,0)
        for i in range(7):
            rainbow.setColorAt(i/6,QColor.fromHsvF(i/6,1.,1.))
        bar = QPainterPath()
        bar.addRoundedRect(QRectF(7,self.bar_top,span,14),7,7)
        p.fillPath(bar,rainbow)
        for point in (QPointF(7+span*self.sat,7+self.box_height*(1-self.value)),
                      QPointF(7+span*self.hue,self.bar_top+7)):
            for width, tone in ((4,"#252734"),(2,"white")):
                p.setPen(QPen(QColor(tone),width))
                p.drawEllipse(point,5.,5.)


class ColorForm(Form):
    def __init__(self, parent, secondary=False, layer=None, index=0, plot=None):
        title = "Второй цвет темы" if secondary else "Свой акцентный цвет"
        if layer:
            title = ("Фон карты" if layer=="card" else "Фон окна")+(" · второй цвет" if index else " · первый цвет")
        if plot:
            title = plot[0]
        super().__init__(parent, title,
                         "Выберите оттенок на шкале или введите код HEX.")
        self.layer = layer
        self.plot = plot
        self.index = index
        self.secondary = secondary
        second = theme.values["secondary"] or companion(theme.values["accent"])
        self.sample = QColor(plot[1] if plot else palette_pair(theme.values,layer)[index] if layer else
                             second if secondary else theme.values["accent"])
        self.plane = ColorPlane()
        self.body.addWidget(self.plane)
        row = layout()
        self.body.addLayout(row)
        row.addWidget(label("HEX", 13, MUTED, 600))
        self.code = QLineEdit()
        self.code.setMaxLength(7)
        self.code.setFixedWidth(126)
        self.code.setPlaceholderText("#54ADFF")
        row.addWidget(self.code)
        self.example = label("Образец кнопки", 14)
        self.example.setAlignment(CENTER)
        self.example.setFixedHeight(38)
        row.addWidget(self.example,1)
        self.tip = label("",13,MUTED,wrap=True)
        self.tip.setFixedHeight(37)
        self.body.addWidget(self.tip)
        self.submit = self.actions("Применить","check")
        self.plane.picked.connect(self.from_plane)
        self.code.textEdited.connect(self.from_code)
        self.plane.show_color(self.sample)
        self.from_plane(self.sample)

    def from_code(self, value):
        if re.fullmatch(r"#?[0-9a-fA-F]{6}",value):
            self.sample = QColor("#"+value.lstrip("#"))
            self.plane.show_color(self.sample)
            self.refresh()
        else:
            self.tip.setText("Нужны шесть символов от 0 до 9 или от A до F.")
            self.submit.setEnabled(False)

    def from_plane(self, sample):
        self.sample = sample
        self.code.setText(sample.name().upper())
        self.refresh()

    def refresh(self):
        if self.plot:
            tone = self.sample.name()
            self.example.setText("Образец")
            self.example.setStyleSheet(f"border-radius:8px;background:{tone};color:{readable('#fff',tone)}")
            self.tip.setText("Этот цвет будет закреплён за выбранным показателем.")
            self.submit.setEnabled(True)
            return
        if self.layer:
            colors = list(palette_pair(theme.values,self.layer))
            colors[self.index] = self.sample.name()
            self.example.setText("")
            self.example.setStyleSheet("border-radius:8px;background:qlineargradient("
                                       f"x1:0,y1:0,x2:1,y2:0,stop:0 {colors[0]},stop:1 {colors[1]})")
            self.tip.setText("Оба оттенка сохранятся независимо от акцента приложения.")
            self.submit.setEnabled(True)
            return
        if self.secondary:
            self.example.setText("Градиент темы")
            first = theme.values["accent"]
            second = self.sample.name()
            self.example.setStyleSheet("font-weight:600;border-radius:8px;color:white;"
                f"background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {readable(first,'#fff')},"
                f"stop:1 {readable(second,'#fff')})")
            self.tip.setText("Второй цвет останется фиксированным, пока не включите «Авто».")
            self.submit.setEnabled(True)
            return
        palette = Appearance()
        palette.configure(theme.values | {"accent": self.sample.name()})
        c = palette.colors
        self.example.setStyleSheet(f"background:{c['brand']};color:{c['onbrand']};"
                                   f"font-weight:600;border-radius:{theme.small}px")
        self.tip.setText("Для читаемости яркость кнопки скорректирована." if c["brand"] != self.sample.name()
                         else "Для текста и значков Identra подбирает контрастный оттенок.")
        self.submit.setEnabled(True)

