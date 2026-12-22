"""Identra — RFID attendance desktop client."""
import sqlite3
import reports
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from PyQt6.QtCore import QDate, QLocale, QSize, Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut, QRegularExpressionValidator
from PyQt6.QtCore import QRegularExpression
from PyQt6.QtSerialPort import QSerialPortInfo
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog,
                             QLineEdit, QMessageBox, QStackedWidget, QWidget, QLabel, QPushButton)
from journal import (Journal, RESULTS, EVENT_HEADER, display_name, interval, report_header,
                     export_rows, save_csv, short_time)
from reader import Reader, valid
from theme import (theme, color as resolve, INK, MUTED, ACCENT, GREEN, RED, DEFAULTS,
                   SETTINGS, read_settings, save_settings, PLOT_KEYS)
from appearance import Editor
from presets import Presets
from arcade import Secret
from identity import logo as logo_image, app_icon
from motion import PageTransition, WindowBackground
from widgets import (style_label, CENTER, LastCard, Daily, Select, DateField,
                     Grid, Pager, Form, layout, label, panel, button, icon, pix,
                     divider, search_box)

ROOT = Path(__file__).resolve().parent
RU = QLocale(QLocale.Language.Russian)
PAGES = ("Обзор", "Журнал", "Пользователи", "Статистика", "Оформление")
NAV_KEYS = ("grid", "book", "people", "chart", "settings")
EVENT_COLUMNS = [("Пользователь", "person", 0), ("UID карты", "uid", 150), ("Результат", "state", 163)]



def uid_input(value=""):
    edit = QLineEdit(value)
    edit.setValidator(QRegularExpressionValidator(QRegularExpression("[0-9]{0,10}")))
    edit.setPlaceholderText("Число от 1 до 4294967295")
    return edit


class Attendance(QWidget):
    def __init__(self, demo=False, db_path=None, settings_path=SETTINGS):
        super().__init__()
        self.demo = demo
        self.settings_path = settings_path
        self.session_presets = {}
        theme.configure(read_settings(settings_path) if settings_path else DEFAULTS)
        theme.apply(QApplication.instance())
        self.before_edit = theme.values.copy()
        self.notice_error = False
        self.setObjectName("window")
        self.setWindowTitle("Identra   •   Учёт посещаемости" + ("   •   Демо" if demo else ""))
        self.setWindowIcon(app_icon())
        self.setMinimumSize(900, 560)
        available = self.screen().availableGeometry()
        self.resize(min(1240, available.width()-30), min(828, available.height()-50))
        self.journal = Journal(":memory:" if demo else db_path or ROOT / "attendance.sqlite3")
        now = datetime.now()
        self.today = now.date()
        self.reader = Reader(self, self.journal.seed(now) if demo else None)
        self.log_hour = None
        self.report_settings = settings_path.with_suffix(".stats.json") if settings_path else None
        self.report_view = reports.load_view(self.report_settings)
        self.custom_report = interval(7,self.today)
        self.previous_span = self.report_view["span"]
        self.exact_uid = ""
        self.custom = (self.today, self.today)
        self.previous_period = 0
        self.current = 0
        self.shortcuts = []
        self.auto = QTimer(self, interval=5000)
        self.auto.timeout.connect(self.next_demo)
        self.demo_pos = 0
        self.compact = None

        self.wallpaper = WindowBackground(self)
        root = layout(self, gap=0)
        self.sidebar(root)
        self.main = layout(vertical=True, margins=(30, 24, 30, 24), gap=19)
        root.addLayout(self.main, 1)
        header = layout(gap=10)
        self.main.addLayout(header)
        title_box = layout(vertical=True, gap=2)
        header.addLayout(title_box, 1)
        self.title = label("", 29, weight=700)
        self.subtitle = label("", 14, MUTED)
        self.title.setMinimumWidth(225)
        title_box.addWidget(self.title)
        title_box.addWidget(self.subtitle)
        self.reload = button("", self.reader.refresh, "refresh", "", "Загрузить карты с Arduino")
        self.span = Select(reports.PERIODS)
        self.span.setAccessibleName("Период статистики")
        self.span.setCurrentIndex(self.report_view["span"])
        self.span.activated.connect(self.select_report_period)
        header.addWidget(self.span)
        self.clear_hour = button("",self.remove_hour,"close","link","Снять фильтр по часу")
        header.addWidget(self.clear_hour)
        self.export = button("Экспорт CSV", self.export_csv, "download")
        self.add = button("Добавить карту", lambda: self.register(), "plus", "primary")
        self.scan = button("Считать карту", self.simulator, "radio", "primary")
        self.connect = button("Подключить", self.connection, "plug", "primary")
        self.undo_style = button("Отменить", lambda: self.apply_settings(self.before_edit), style="quiet")
        self.presets = button("Пресеты",self.pick_preset,"layers",tip="Пресеты оформления  (Ctrl+Shift+P)")
        self.default_style = button("По умолчанию", lambda: self.apply_settings(DEFAULTS), "refresh")
        for b in (self.reload, self.export, self.add, self.scan, self.connect, self.presets, self.undo_style, self.default_style):
            header.addWidget(b)

        self.notice_box = panel("device")
        line = layout(self.notice_box, margins=(15, 5, 6, 5))
        self.message = label("", wrap=True)
        line.addWidget(self.message, 1)
        line.addWidget(button("", self.notice_box.hide, "close", "quiet", "Закрыть"))
        self.main.addWidget(self.notice_box)
        self.notice_box.hide()
        self.hide_timer = QTimer(self, singleShot=True, interval=3500)
        self.hide_timer.timeout.connect(self.notice_box.hide)

        self.stack = QStackedWidget()
        self.main.addWidget(self.stack, 1)
        self.transition = PageTransition(self)
        self.overview()
        self.history()
        self.directory()
        self.analytics()
        self.editor = Editor()
        self.stack.addWidget(self.editor)
        self.editor.edited.connect(self.apply_settings)
        self.editor.palette_requested.connect(self.pick_plot_colors)
        self.pending_save = QTimer(self, singleShot=True, interval=200)
        self.pending_save.timeout.connect(self.persist_style)
        self.reader.changed.connect(self.reader_changed)
        self.reader.scanned.connect(self.record_scan)
        self.reader.notice.connect(self.notice)
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        self.reader_changed()
        self.page(0)
        self.wallpaper.configure()
        self.tick()
        self.secret = Secret(self)
        for sequence, action in [("Ctrl+F", self.find), ("Ctrl+E", self.export_csv), ("Ctrl+Shift+P", self.pick_preset),
                                 ("Ctrl+,", lambda: self.page(4)), ("Ctrl+N", self.register), ("F5", self.reader.refresh)]:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(action)
            self.shortcuts.append(shortcut)

    def sidebar(self, root):
        self.rail = rail = panel("rail")
        rail.setFixedWidth(213)
        root.addWidget(rail)
        self.side = side = layout(rail, True, (16, 26, 16, 19), gap=5)
        self.brand = brand = layout(margins=(10, 0, 0, 0))
        self.logo = logo = label()
        logo.setPixmap(logo_image())
        logo.setFixedSize(42, 42)
        logo.setAlignment(CENTER)
        brand.addWidget(logo)
        self.brand_name = label("Identra", 25, INK, 700)
        brand.addWidget(self.brand_name)
        brand.addStretch()
        side.addLayout(brand)
        side.addSpacing(34)
        self.nav = []
        self.group = QButtonGroup(self)
        for i, key in enumerate(NAV_KEYS):
            if i == 4:
                side.addStretch()
            b = button("   " + PAGES[i], lambda checked, n=i: self.page(n), key, "nav")
            b.setIconSize(QSize(20, 20))
            b.setToolTip(PAGES[i])
            b.setCheckable(True)
            self.group.addButton(b)
            side.addWidget(b)
            self.nav.append(b)
        side.addSpacing(8)
        device = panel("device")
        side.addWidget(device)
        self.area = area = layout(device, True, 13, 6)
        row = layout(gap=8)
        self.chip = label()
        self.chip.setPixmap(pix("radio" if self.demo else "chip", ACCENT, 19))
        row.addWidget(self.chip)
        self.device_name = label("Демо-режим" if self.demo else "Считыватель", 14, INK, 600)
        row.addWidget(self.device_name, 1)
        area.addLayout(row)
        self.status = label("", 13, ACCENT, 600)
        area.addWidget(self.status)
        self.device_btn = button("", self.toggle_demo if self.demo else self.connection)
        area.addSpacing(4)
        area.addWidget(self.device_btn)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.wallpaper.setGeometry(self.rect())
        self.transition.clear()
        self.adapt_layout()

    def adapt_layout(self):
        compact = self.width() < 1060 or theme.values["compact"]
        if compact != self.compact:
            self.compact = compact
            self.rail.setFixedWidth(74 if compact else 213)
            self.brand_name.setVisible(not compact)
            self.device_name.setVisible(not compact)
            self.chip.setVisible(not compact)
            self.status.setVisible(not compact)
            self.area.setContentsMargins(*([0 if compact else 13]*4))
            self.brand.setContentsMargins(0 if compact else 10, 0, 0, 0)
            for i, b in enumerate(self.nav):
                b.setText("" if compact else "    "+PAGES[i])
                b.setStyleSheet("padding:11px 8px;text-align:center" if compact else "")
            self.controls()
        x = 18 if compact else 30
        y = 12 if self.height() < 710 else 24
        self.main.setContentsMargins(x, y, x, y)
        self.main.setSpacing(10 if self.height() < 710 else 19)
        self.chart.setMinimumHeight(98 + min(98, max(0, (self.height()-650)*2//5)))
        self.fit_report()

    def fit_report(self):
        # On narrow windows the full timestamp stays available in the row details.
        width = self.width() - self.rail.width() - (36 if self.compact else 60)
        self.report.setColumnHidden(5, self.report.columns == reports.CARD_COLUMNS and width < 890)

    def view(self):
        w = QWidget()
        self.stack.addWidget(w)
        return layout(w, True, gap=18)

    def table_panel(self, body, columns, handler, pager=True):
        frame = panel()
        body.addWidget(frame, 1)
        column = layout(frame, True, (1, 1, 1, 8), 0)
        tools = layout(margins=(20, 14, 18, 14))
        column.addLayout(tools)
        grid = Grid(columns)
        grid.open_row.connect(handler)
        column.addWidget(grid, 1)
        empty = label("", 15, MUTED, wrap=True)
        empty.setAlignment(CENTER)
        column.addWidget(empty, 1)
        grid.empty = empty
        if pager:
            column.addWidget(divider())
            grid.pager = Pager()
            column.addWidget(grid.pager)
        return tools, grid

    def overview(self):
        body = self.view()
        cards = QWidget()
        cards.setFixedHeight(184)
        top = layout(cards, gap=17)
        body.addWidget(cards)
        self.last = LastCard()
        self.last.clicked.connect(lambda: self.event_info(self.last.row))
        top.addWidget(self.last, 49)
        frame = panel()
        top.addWidget(frame, 51)
        self.daily = Daily()
        self.daily.selected.connect(self.today_history)
        self.daily.setToolTip("Уникальные карты с разрешённым доступом за сегодня")
        layout(frame).addWidget(self.daily)
        tools, self.recent = self.table_panel(body, [("Время", "bold", 159), *EVENT_COLUMNS],
                                               self.event_info, False)
        tools.addWidget(label("Последние события", 18, INK, 600))
        tools.addStretch()
        more = button("Весь журнал", self.full_history, "arrow", "link")
        more.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        tools.addWidget(more)

    def history(self):
        body = self.view()
        tools, self.log = self.table_panel(body, [("Дата и время", "normal", 186), *EVENT_COLUMNS],
                                           self.event_info)
        self.query = search_box("Имя или UID карты")
        self.query.textEdited.connect(self.typed)
        self.period = Select(["Всё время", "Сегодня", "Вчера", "За 7 дней", "За 30 дней", "Выбрать даты…"])
        self.period.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.period.activated.connect(self.select_period)
        self.result = Select(["Все результаты", "Разрешено", "Отказано"])
        self.result.activated.connect(self.reset_log)
        tools.addWidget(self.query, 1)
        tools.addWidget(self.period)
        tools.addWidget(self.result)
        tools.addWidget(button("", self.full_history, "refresh", "quiet", "Сбросить фильтры"))
        self.log.pager.moved.connect(self.render_log)

    def directory(self):
        body = self.view()
        tools, self.people = self.table_panel(body, [
            ("Пользователь", "person", 0), ("UID карты", "uid", 156),
            ("Доступов", "bold", 112), ("Последний доступ", "normal", 192)], self.person_info)
        self.person_search = search_box("Имя или UID карты")
        self.person_search.textChanged.connect(self.reset_people)
        self.person_order = Select(["По имени", "По последнему доступу", "По UID"])
        self.person_order.activated.connect(self.reset_people)
        tools.addWidget(self.person_search, 1)
        tools.addWidget(self.person_order)
        self.people.pager.moved.connect(self.render_people)

    def analytics(self):
        body = self.view()
        body.setSpacing(12)
        frame = panel()
        body.addWidget(frame)
        chart_area = layout(frame, True, (15, 11, 15, 9), 7)
        metrics = layout(gap=8)
        chart_area.addLayout(metrics)
        self.metrics = QButtonGroup(self)
        for i in range(len(reports.METRICS)):
            metric = reports.Metric(i)
            self.metrics.addButton(metric,i)
            metric.setChecked(i==self.report_view["metric"])
            metrics.addWidget(metric,1)
        self.metrics.idClicked.connect(lambda index:self.report_choice("metric",index))
        chart_area.addWidget(divider())
        tools = layout()
        chart_area.addLayout(tools)
        self.chart_title = label("",16,weight=600)
        tools.addWidget(self.chart_title,1)
        self.grain = self.report_select("grain",["По дням","По часам"],"Группировка графика")
        self.curve = self.report_select("curve",["Столбцы","Линия"],"Вид графика")
        self.plot_palette = button("Цвета",self.pick_plot_colors,"palette",tip="Цвета графиков")
        tools.addWidget(self.plot_palette)
        tools.addWidget(self.grain)
        tools.addWidget(self.curve)
        self.chart = reports.Chart()
        self.chart.selected.connect(self.bucket_history)
        chart_area.addWidget(self.chart,1)
        tools,self.report = self.table_panel(body,reports.CARD_COLUMNS,self.report_details)
        tools.setContentsMargins(17,9,16,9)
        tools.addWidget(label("Подробности",17,weight=600))
        self.report_group = self.report_select("table",reports.GROUPS,"Группировка таблицы")
        self.report_order = self.report_select("order",reports.ORDERS,"Сортировка таблицы")
        self.report_search = search_box("Имя или UID")
        self.report_search.setToolTip("Поиск по таблице карт и её экспорту. График показывает весь период.")
        self.report_search.textChanged.connect(self.filter_report)
        tools.addWidget(self.report_search,1)
        tools.addStretch()
        tools.addWidget(self.report_group)
        tools.addWidget(self.report_order)
        self.report.pager.moved.connect(self.fill_report)

    def report_select(self,key,items,title):
        box = Select(items)
        box.setAccessibleName(title)
        box.setCurrentIndex(self.report_view[key])
        box.activated.connect(lambda n:self.report_choice(key,n))
        return box

    def report_choice(self,key,index):
        self.report_view[key] = index
        try:
            reports.save_view(self.report_settings,self.report_view)
        except OSError as exc:
            self.notice("Не удалось сохранить вид статистики. "+str(exc),True)
        if key in ("metric","curve"):
            self.draw_report()
        elif key == "order":
            self.filter_report()
        else:
            self.reset_report()

    def page(self, index):
        if index != self.current:
            self.transition.begin(self.stack)
        if index == 4 and self.current != 4:
            self.before_edit = theme.values.copy()
        self.current = index
        self.stack.setCurrentIndex(index)
        self.nav[index].setChecked(True)
        for i, key in enumerate(NAV_KEYS):
            self.nav[i].setIcon(icon(key, ACCENT if i == index else MUTED, 20))
        self.title.setText("Посещаемость" if index == 0 else PAGES[index])
        self.export.setToolTip(("События за сегодня", "Все события по фильтрам",
                                "Список карт по фильтрам", "Все строки таблицы подробностей за выбранный период", "")[index] + "  (Ctrl+E)")
        self.controls()
        self.render()

    def controls(self):
        r = self.reader
        self.presets.setVisible(self.current == 4)
        self.undo_style.setVisible(self.current == 4)
        self.undo_style.setEnabled(theme.values != self.before_edit)
        self.default_style.setVisible(self.current == 4)
        self.export.setVisible(self.current != 4)
        self.span.setVisible(self.current == 3)
        self.clear_hour.setVisible(self.current == 1 and self.log_hour is not None)
        self.reload.setVisible(self.current == 2 and not self.demo and r.connected)
        self.reload.setEnabled(not r.pending)
        self.add.setVisible((self.current == 2 or (self.current == 0 and not self.demo)) and r.connected)
        self.add.setEnabled(r.writable)
        self.connect.setVisible(not r.connected and self.current in (0, 2))
        self.scan.setVisible(self.demo and self.current in (0, 1))
        self.device_btn.setEnabled(not r.writing)
        if self.demo:
            active = self.auto.isActive()
            caption = "Остановить" if active else "Автопоказ"
            self.status.setText("Карта каждые 5 с" if active else "Данные действуют\nдо закрытия окна")
            tip = "Остановить показ" if active else "Считывать карты каждые 5 секунд"
            self.device_btn.setIcon(icon("pause" if active else "play", ACCENT, 17))
        else:
            caption = "Отключить" if r.connected else "Подключить"
            tip = caption + " Arduino   ·   " + self.status.text()
            self.device_btn.setIcon(icon("plug", ACCENT if r.connected else MUTED, 17))
        self.device_btn.setText("" if self.compact else " "+caption)
        self.device_btn.setStyleSheet("padding:9px 5px" if self.compact else "")
        self.device_btn.setToolTip(tip)
        self.device_btn.setAccessibleName(caption)

    def reader_changed(self):
        r = self.reader
        color = ACCENT
        if self.demo:
            status, color = "", MUTED
        elif not r.connected:
            status, color = "Нет связи", MUTED
        elif r.sd_error:
            status, color = "Ошибка SD-карты", RED
        elif r.pending:
            status = {"BOOT": "Подключение…", "LIST": "Загрузка карт…"}.get(r.pending, "Запись на SD…")
        elif not r.synced:
            status, color = "Сбой загрузки", RED
        else:
            status = r.port.portName()+"  ·  9600 бод"
        self.status.setText("●  " + status)
        self.status.caption_style = (13, color, 600)
        style_label(self.status)
        self.controls()
        if self.current == 2:
            self.render_people()
        elif self.current == 0 and not self.last.row:
            self.render_home()

    def notice(self, value, error=False):
        self.hide_timer.stop()
        self.message.setText(value)
        self.notice_error = error
        self.style_notice()
        self.notice_box.show()
        if not error:
            self.hide_timer.start()

    def style_notice(self):
        self.message.caption_style = (14, RED if self.notice_error else GREEN, 600)
        style_label(self.message)
        bg = resolve("negative" if self.notice_error else "positive")
        self.notice_box.setStyleSheet("QFrame#device{background:"+bg+"}")

    def pick_preset(self):
        path = self.settings_path.with_suffix(".presets.json") if self.settings_path else None
        dialog = Presets(self,path)
        if dialog.exec():
            self.apply_settings(dialog.selection)

    def pick_plot_colors(self):
        dialog = reports.PlotDialog(self)
        if dialog.exec():
            self.apply_settings(theme.values | dialog.changes)

    def apply_settings(self, values):
        before = theme.values
        was_visible = theme.show_wallpaper
        theme.configure(values)
        changed = {key for key, v in theme.values.items() if before[key] != v}
        if "base" in changed:
            self.transition.begin(self.stack)
        else:
            self.transition.clear()
        if was_visible != theme.show_wallpaper or changed & {"base", "size", "accent", "corners", "compact", "avatars", "density"}:
            self.apply_interface()
        if changed and changed <= self.editor.sliders.keys():
            self.editor.sync_sliders()
        else:
            self.editor.sync()
        if changed & {"wallpaper", "transparency", "wallpaper_speed", "wallpaper_pattern",
                      "wallpaper_custom", "wallpaper_first", "wallpaper_second",
                      "base", "accent", "secondary", "design"}:
            self.wallpaper.configure()
        if changed & {"motion", "speed", "strength", "design", "card_custom",
                      "card_first", "card_second", "accent", "secondary"}:
            self.last.restyle()
            self.editor.example.restyle()
        if changed.intersection(PLOT_KEYS) or changed & {"accent", "base"}:
            self.chart.update()
            for metric in self.metrics.buttons():
                metric.update()
        self.undo_style.setEnabled(theme.values != self.before_edit)
        if any(self.editor.sliders[k][0].isSliderDown() for k in changed & self.editor.sliders.keys()):
            self.pending_save.start()
        elif changed:
            self.persist_style()

    def persist_style(self):
        self.pending_save.stop()
        if self.settings_path:
            try:
                save_settings(theme.values, self.settings_path)
            except OSError as exc:
                self.notice("Не удалось сохранить оформление. " + str(exc), True)

    def apply_interface(self):
        self.setUpdatesEnabled(False)
        try:
            theme.apply(QApplication.instance())
            self.logo.setPixmap(logo_image())
            self.chip.setPixmap(pix("radio" if self.demo else "chip", ACCENT, 19))
            for item in self.findChildren(QLabel):
                if hasattr(item, "caption_style"):
                    style_label(item)
            for btn in self.findChildren(QPushButton):
                if hasattr(btn, "image_key"):
                    btn.setIcon(icon(*btn.image_key))
            for edit in (self.query, self.person_search, self.report_search):
                edit.search_icon.setIcon(icon("search", MUTED, 16))
            for grid in self.findChildren(Grid):
                grid.fit_rows()
                grid.viewport().update()
            self.style_notice()
            self.adapt_layout()
            self.page(self.current)
        finally:
            self.setUpdatesEnabled(True)

    def render_editor(self):
        self.subtitle.setText("Автосохранение включено")
        self.editor.sync()

    def tick(self):
        now = datetime.now()
        if now.date() != self.today:
            self.today = now.date()
            self.render()
        if self.current == 0:
            day = RU.toString(QDate.currentDate(), "dddd, d MMMM yyyy").capitalize()
            self.subtitle.setText(day+"    ·    "+now.strftime("%H:%M:%S"))

    def render(self):
        (self.render_home, self.render_log, self.render_people, self.render_report, self.render_editor)[self.current]()

    def populate(self, grid, rows, mapper, empty):
        grid.fill(rows, mapper)
        grid.empty.setText(empty)
        grid.empty.setVisible(not rows)
        grid.setVisible(bool(rows))

    def render_home(self):
        self.tick()
        rows = list(self.journal.rows(limit=12))
        self.last.show_row(rows[0] if rows else None, self.today)
        self.daily.values = self.journal.summary((self.today, self.today))
        self.daily.update()
        self.export.setEnabled(bool(self.daily.values[0]))
        self.populate(self.recent, rows, lambda r: (short_time(r[0], self.today), display_name(*r[2:]), r[1], r[3]),
                      "Подключите считыватель и приложите карту, чтобы увидеть первое событие."
                      if not self.reader.connected else "Приложите карту к считывателю.")

    def log_filters(self):
        today = self.today
        periods = [None, (today, today), (today-timedelta(days=1),)*2, interval(7, today),
                   interval(30, today), self.custom]
        return dict(period=periods[self.period.currentIndex()], uid=self.exact_uid, hour=self.log_hour,
                    query="" if self.exact_uid else self.query.text(),
                    result=["", "ALLOWED", "DENIED"][self.result.currentIndex()])

    def remove_hour(self):
        self.log_hour = None
        self.clear_hour.hide()
        self.reset_log()

    def typed(self):
        self.exact_uid = ""
        self.reset_log()

    def reset_log(self):
        self.log.pager.page = 0
        self.render_log()

    def render_log(self):
        filters = self.log_filters()
        total = self.journal.count(**filters)
        offset = self.log.pager.start(total)
        rows = list(self.journal.rows(self.log.pager.size, offset, **filters))
        self.export.setEnabled(total > 0)
        self.subtitle.setText((f"Карта {self.exact_uid}    ·    " if self.exact_uid else "Локальный журнал    ·    ")+
                              f"Событий — {total}")
        self.populate(self.log, rows, lambda r: (datetime.fromisoformat(r[0]).strftime("%d.%m.%Y  %H:%M:%S"),
                                                display_name(*r[2:]), r[1], r[3]),
                      "Нет событий по выбранным условиям. Измените фильтры или период.")

    def reset_people(self):
        self.people.pager.page = 0
        self.render_people()

    def person_rows(self):
        lookup = {uid: (count, stamp) for uid, _, count, _, stamp in self.journal.by_card()}
        q = self.person_search.text().strip().casefold()
        rows = [(uid, name, *lookup.get(uid, (0, ""))) for uid, name in self.reader.users.items()
                if q in name.casefold() or q in uid]
        order = self.person_order.currentIndex()
        return sorted(rows, key=[lambda r:r[1].casefold(), lambda r:r[3], lambda r:int(r[0])][order],
                      reverse=order == 1)

    def render_people(self):
        rows = self.person_rows()
        offset = self.people.pager.start(len(rows))
        self.export.setEnabled(bool(rows))
        r = self.reader
        if not r.connected:
            prompt = "Подключите Arduino, чтобы загрузить список пользователей с SD-карты."
        elif r.pending:
            prompt = "Идёт обмен данными с Arduino…"
        elif not r.synced:
            prompt = "Обновите список карт на устройстве."
        elif r.users:
            prompt = "Ничего не найдено. Проверьте имя или UID."
        else:
            prompt = "Карт пока нет. Добавьте первую карту."
        self.subtitle.setText(f"Карт RFID — {len(r.users)}    ·    Данные за всё время" if r.synced
                              else "Нет подключения" if not r.connected else "Список не обновлён")
        self.populate(self.people, rows[offset:offset+self.people.pager.size],
                      lambda r: (r[1], r[0], r[2], short_time(r[3], self.today)), prompt)

    def report_period(self):
        index = self.span.currentIndex()
        if index == 5:
            return self.custom_report
        if index == 4:
            return (self.today-timedelta(days=1),)*2
        return interval((7,14,30,1)[index], self.today)

    def select_report_period(self,index):
        if index == 5:
            dates = self.choose_dates("Период статистики", self.custom_report)
            if not dates:
                self.span.setCurrentIndex(self.previous_span)
                return
            self.custom_report = dates
            self.reset_report()
        else:
            self.report_choice("span",index)

    def reset_report(self):
        self.report.pager.page = 0
        self.render_report()

    def render_report(self):
        period = self.report_period()
        self.previous_span = self.span.currentIndex()
        total,yes,unique = self.journal.summary(period)
        for i,n in enumerate((total,yes,total-yes,unique)):
            self.metrics.button(i).set_value(n,total)
        self.report_buckets = list(reports.buckets(self.journal,period,self.report_view["grain"]))
        self.draw_report()
        self.subtitle.setText(f"{period[0]:%d.%m.%Y} — {period[1]:%d.%m.%Y}    ·    Нажмите на график для перехода в журнал")
        self.by_cards = self.report_view["table"]==0
        self.report_search.setVisible(self.by_cards)
        self.report.set_columns(reports.CARD_COLUMNS if self.by_cards else reports.DAY_COLUMNS)
        self.fit_report()
        self.raw_report = list(self.journal.breakdown(period,"card" if self.by_cards else "day"))
        self.fill_report()

    def draw_report(self):
        metric = self.report_view["metric"]
        data = self.report_buckets
        self.chart.configure(data,metric,self.report_view["curve"])
        peak = max(data, key=lambda b:b.stats.values[metric])
        value = peak.stats.values[metric]
        if not value:
            detail = "Нет событий" if not self.metrics.button(0).value else "За период — 0"
        elif len(data)==1:
            detail = data[0].caption(True)
        elif peak.hour is not None:
            detail = f"Максимум {value} в {peak.caption(True)}"
        elif data[0].period[0] != data[0].period[1]:
            step = (data[0].period[1]-data[0].period[0]).days+1
            detail = f"Дней в интервале — {step}"
        else:
            detail = f"Максимум {value} за {peak.caption()}"
        self.chart_title.setText(f"{reports.METRICS[metric]}   ·   {detail}")

    def filter_report(self):
        self.report.pager.page = 0
        self.fill_report()

    def fill_report(self):
        q = self.report_search.text().strip().casefold() if self.by_cards else ""
        rows = [r for r in self.raw_report if not q or q in r.name.casefold() or q in r.key]
        order = self.report_view["order"]
        rows.sort(key=lambda r:((r.last,r.total,r.denied)[order],r.last),reverse=True)
        self.report_rows = rows
        self.export.setEnabled(bool(rows))
        offset = self.report.pager.start(len(rows))

        def cells(r):
            if self.by_cards:
                last = datetime.fromisoformat(r.last).strftime("%d.%m   %H:%M")
                return r.name,r.key,r.days,r.allowed,r.denied,last
            return date.fromisoformat(r.key).strftime("%d.%m.%Y"),r.total,r.unique,r.allowed,r.denied,r.ratio

        self.populate(self.report,rows[offset:offset+self.report.pager.size],cells,
                      "Карты не найдены." if q else "За выбранный период нет событий.")

    def report_details(self,row):
        if self.by_cards:
            uid = row.key
            period = self.report_period()
            form = self.details(uid,row.name)
            self.info_row(form,"Период",f"{period[0]:%d.%m.%Y} — {period[1]:%d.%m.%Y}")
            self.info_row(form,"Дней с разрешённым доступом",str(row.days))
        else:
            uid = ""
            period = (date.fromisoformat(row.key),)*2
            form = Form(self,f"Сводка за {period[0]:%d.%m.%Y}")
            self.info_row(form,"Карт с разрешённым доступом",str(row.unique))
        form.body.addWidget(divider())
        self.info_row(form,"Всего событий",str(row.total))
        self.info_row(form,"Разрешено",f"{row.allowed}   ·   {row.ratio}",GREEN)
        self.info_row(form,"Отказано",str(row.denied),RED)
        hours = self.journal.breakdown(period,"hour",uid=uid)
        peak = max(hours,key=lambda h:h.total,default=None)
        if peak:
            self.info_row(form,"Самый активный час",f"{peak.key}:00–{peak.key}:59   ·   {peak.total} соб.")
        form.body.addWidget(divider())
        for title,stamp in [("Первое событие",row.first),("Последнее событие",row.last),
                            ("Первый доступ",row.first_access),("Последний доступ",row.last_access)]:
            fmt = "%d.%m.%Y   %H:%M:%S" if uid else "%H:%M:%S"
            self.info_row(form,title,datetime.fromisoformat(stamp).strftime(fmt) if stamp else "—")
        form.actions("Открыть журнал","book",cancel="Закрыть")
        if form.exec():
            self.full_history(uid=uid,dates=period)

    def bucket_history(self,bucket):
        result = (0,1,2,1)[self.report_view["metric"]]
        self.full_history(dates=bucket.period,hour=bucket.hour,result=result)

    def find(self):
        if self.current == 3 and self.by_cards:
            edit = self.report_search
        elif self.current == 2:
            edit = self.person_search
        else:
            self.page(1)
            edit = self.query
        edit.setFocus()
        edit.selectAll()

    def set_range(self, dates):
        self.custom = dates
        a, b = dates
        title = f"{a:%d.%m.%Y}" if a == b else f"{a:%d.%m.%y} – {b:%d.%m.%y}"
        self.period.setItemText(5, title)
        self.period.setCurrentIndex(5)
        self.previous_period = 5

    def choose_dates(self,title,dates):
        form = Form(self,title,"Обе даты входят в выборку.")
        fields = []
        for name,value in zip(["Начало","Конец"],dates):
            field = DateField(QDate(value.year,value.month,value.day))
            field.setCalendarPopup(True)
            field.setDisplayFormat("dd.MM.yyyy")
            field.setMaximumDate(QDate.currentDate())
            fields.append(field)
            form.body.addWidget(label(name,13,MUTED,600))
            form.body.addWidget(field)
        submit = form.actions("Применить","check")
        for edit in fields:
            edit.dateChanged.connect(lambda: submit.setEnabled(fields[0].date() <= fields[1].date()))
        if form.exec():
            return tuple(field.date().toPyDate() for field in fields)

    def select_period(self, index):
        if index == 5:
            dates = self.choose_dates("Период журнала", self.custom)
            if not dates:
                self.period.setCurrentIndex(self.previous_period)
                return
            self.set_range(dates)
        else:
            self.period.setItemText(5, "Выбрать даты…")
            self.previous_period = index
        self.reset_log()

    def full_history(self, checked=False, uid="", dates=None, hour=None, result=0):
        self.log_hour = hour
        if hour is not None:
            self.clear_hour.setText(f" {hour:02d}:00–{hour:02d}:59")
        self.exact_uid = uid
        self.query.setText(uid)
        self.period.setCurrentIndex(0)
        self.previous_period = 0
        self.period.setItemText(5, "Выбрать даты…")
        self.result.setCurrentIndex(result)
        if dates:
            self.set_range(dates)
        self.log.pager.page = 0
        self.page(1)

    def card_history(self, uid, period=None):
        self.full_history(uid=uid, dates=period)

    def day_history(self, day):
        self.full_history(dates=(day, day))

    def today_history(self, result):
        self.full_history()
        self.period.setCurrentIndex(1)
        self.previous_period = 1
        self.result.setCurrentIndex(result)
        self.reset_log()

    def export_csv(self):
        if self.current == 4 or not self.export.isEnabled():
            return
        if self.current < 2:
            filters = dict(period=(self.today, self.today)) if not self.current else self.log_filters()
            header = EVENT_HEADER
            rows = export_rows(self.journal.rows(**filters))
        elif self.current == 2:
            header = ("Пользователь", "UID карты", "Разрешено", "Последний доступ")
            rows = ((name, uid, count, stamp[:19].replace("T", " ")) for uid, name, count, stamp in self.person_rows())
        else:
            cards = self.by_cards
            header = report_header(cards)
            rows = (row.export(cards) for row in self.report_rows)
        name = ("Демо_" if self.demo else "") + PAGES[self.current] + f"_{self.today}.csv"
        if self.current == 3:
            first,last = self.report_period()
            name = ("Демо_" if self.demo else "") + ("Карты" if cards else "Дни") + f"_{first}_{last}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт CSV", name, "Таблица CSV (*.csv)")
        if path:
            try:
                save_csv(path, header, rows)
            except (OSError, sqlite3.Error) as exc:
                self.notice("Не удалось сохранить файл. " + str(exc), True)
            else:
                self.notice("Сохранено — " + Path(path).name)

    def record_scan(self, uid, name, state):
        try:
            self.journal.record(uid, name, state, datetime.now())
        except sqlite3.Error as exc:
            self.notice("Не удалось сохранить событие в SQLite. " + str(exc), True)
            return
        if self.current == 4:
            return
        grid = (self.recent, self.log, self.people, self.report)[self.current]
        scroll = grid.verticalScrollBar().value()
        self.render()
        if self.current == 0:
            self.recent.scrollToTop()
        else:
            grid.verticalScrollBar().setValue(scroll)
        if self.current and not self.auto.isActive() and (self.notice_box.isHidden() or self.hide_timer.isActive()):
            self.notice(f"{display_name(name, state)}   ·   {uid}   ·   {RESULTS[state]}")

    @staticmethod
    def info_row(form, title, value, color=INK):
        line = layout()
        line.addWidget(label(title, 14, MUTED))
        line.addStretch()
        line.addWidget(label(value, 14, color, 600))
        form.body.addLayout(line)

    def details(self, uid, title):
        form = Form(self, title)
        line = layout()
        line.addWidget(label("UID карты", 14, MUTED))
        line.addStretch()
        line.addWidget(label(uid, 15, weight=600))
        copy = button("", lambda: QApplication.clipboard().setText(uid), "copy", "quiet", "Скопировать UID")
        copy.clicked.connect(lambda: copy.setIcon(icon("check", ACCENT)))
        copy.setAutoDefault(False)
        line.addWidget(copy)
        form.body.addLayout(line)
        return form

    def event_info(self, row):
        stamp, uid, name, state = row
        form = self.details(uid, display_name(name, state))
        self.info_row(form, "Дата и время", datetime.fromisoformat(stamp).strftime("%d.%m.%Y   %H:%M:%S"))
        self.info_row(form, "Результат", RESULTS[state], GREEN if state == "ALLOWED" else RED)
        form.body.addWidget(divider())
        if state == "DENIED" and uid not in self.reader.users and self.reader.writable and int(uid):
            form.body.addWidget(button("Зарегистрировать карту", lambda: form.done(2), "plus", "primary"))
        form.actions("История карты", "book", "", "Закрыть")
        result = form.exec()
        if result == 1:
            self.card_history(uid)
        elif result == 2:
            self.register(uid)

    def person_info(self, row):
        uid, name, count, stamp = row
        form = self.details(uid, name)
        self.info_row(form, "Разрешённых считываний", str(count))
        self.info_row(form, "Последний доступ", short_time(stamp, self.today))
        form.body.addWidget(divider())
        if self.demo:
            form.body.addWidget(button("Считать эту карту", lambda: form.done(3), "radio", "primary"))
        remove = button("Удалить карту", lambda: form.done(2), "trash")
        remove.setEnabled(self.reader.writable)
        form.body.addWidget(remove)
        form.actions("История карты", "book", "", "Закрыть")
        result = form.exec()
        if result == 1:
            self.card_history(uid)
        elif result == 2:
            confirm = Form(self, "Удалить карту?", f"{name}   ·   UID {uid}")
            note = "Записи журнала сохранятся."
            if not self.demo:
                note += " Карта будет удалена из users.csv. Не отключайте Arduino во время записи."
            confirm.body.addWidget(label(note, 14, INK, wrap=True))
            confirm.actions("Удалить", "trash", "danger").setDefault(False)
            if confirm.exec() and self.reader.users.get(uid) == name:
                self.reader.remove(uid)
        elif result == 3:
            self.page(0)
            self.reader.simulate(uid)

    def register(self, initial=""):
        if not self.reader.writable:
            return self.notice("Подключите Arduino и дождитесь загрузки карт.", True)
        note = "UID взят из события. Проверьте его и укажите имя." if initial else (
            "Введите UID вручную." if self.demo else
            "Приложите карту к считывателю или введите UID вручную.")
        form = Form(self, "Новая карта", note)
        uid = uid_input(initial)
        name = QLineEdit()
        name.setPlaceholderText("Например, Анна Смирнова")
        for caption, field in [("UID карты", uid), ("Фамилия и имя", name)]:
            form.body.addWidget(label(caption, 13, MUTED, 600))
            form.body.addWidget(field)
        error = label("", 13, RED, wrap=True)
        form.body.addWidget(error)

        def submit():
            try:
                self.reader.add(uid.text(), name.text())
            except ValueError as exc:
                error.setText(str(exc))
            else:
                form.accept()

        def capture(key, *_):
            if not uid.text():
                uid.setText(key)
                name.setFocus()

        form.actions("Добавить карту", "plus", call=submit)
        if initial:
            name.setFocus()
        self.reader.scanned.connect(capture)
        try:
            if form.exec():
                self.person_search.clear()
                self.people.pager.page = 0
                self.render()
        finally:
            self.reader.scanned.disconnect(capture)

    def simulator(self):
        form = Form(self, "Считать карту", "Выберите пользователя или введите UID для проверки.")
        choice = Select()
        for uid, name in sorted(self.reader.users.items(), key=lambda item: item[1]):
            choice.addItem(name, uid)
        unknown = next(str(n) for n in range(991287435, 4294967296) if str(n) not in self.reader.users)
        choice.addItem("Неизвестная карта", unknown)
        choice.addItem("Ввести UID вручную", "")
        edit = uid_input(choice.currentData())
        edit.setReadOnly(True)

        def choose():
            edit.setText(choice.currentData())
            edit.setReadOnly(bool(choice.currentData()))
            if not edit.isReadOnly():
                edit.setFocus()

        choice.currentIndexChanged.connect(choose)
        form.body.addWidget(label("Пользователь", 13, MUTED, 600))
        form.body.addWidget(choice)
        form.body.addWidget(label("UID карты", 13, MUTED, 600))
        form.body.addWidget(edit)
        submit = form.actions("Считать", "radio")
        edit.textChanged.connect(lambda s: submit.setEnabled(valid(s) and int(s) != 0))
        if form.exec():
            if self.current != 0:
                self.page(0)
            self.reader.simulate(edit.text())

    def toggle_demo(self):
        if self.auto.isActive():
            self.auto.stop()
        else:
            self.auto.start()
            self.next_demo()
        self.controls()

    def next_demo(self):
        if not self.demo or QApplication.activeModalWidget():
            return
        cards = list(self.reader.users)
        if not cards or self.demo_pos % 5 == 3:
            uid = next(str(n) for n in range(991287435, 4294967296) if str(n) not in self.reader.users)
        else:
            uid = cards[(self.demo_pos + 1) % len(cards)]
        self.demo_pos += 1
        self.reader.simulate(uid)

    def connection(self):
        r = self.reader
        if r.connected:
            if not r.writing:
                r.disconnect_port()
                self.notice("Arduino отключена")
            return
        form = Form(self, "Подключить Arduino", "Arduino Uno   ·   USB Serial   ·   9600 бод")
        line = layout()
        form.body.addLayout(line)
        ports = Select()
        ports.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        line.addWidget(ports, 1)
        form.body.addWidget(label("Закройте Serial Monitor, если он использует этот порт.", 13, MUTED, wrap=True))
        submit = form.actions("Подключить", "plug")

        def refresh():
            ports.clear()
            for port in QSerialPortInfo.availablePorts():
                ports.addItem(f"{port.portName()}   {port.description()}", port.portName())
            submit.setEnabled(bool(ports.count()))
            if not ports.count():
                ports.addItem("COM-порты не найдены")

        line.addWidget(button("", refresh, "refresh", "", "Обновить список портов"))
        refresh()
        if form.exec() and ports.currentData():
            r.connect_port(ports.currentData())

    def closeEvent(self, e):
        if self.reader.writing:
            self.notice("Дождитесь окончания записи на SD-карту.", True)
            e.ignore()
            return
        self.clock.stop()
        self.auto.stop()
        self.wallpaper.clock.stop()
        self.transition.clear()
        if self.pending_save.isActive():
            self.persist_style()
        if self.reader.port.isOpen():
            self.reader.disconnect_port()
        self.journal.db.close()
        super().closeEvent(e)


def application():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("Identra")
    app.setWindowIcon(app_icon())
    QLocale.setDefault(RU)
    theme.apply(app)
    return app


if __name__ == "__main__":
    app = application()
    try:
        window = Attendance("--demo" in sys.argv)
    except sqlite3.Error as exc:
        QMessageBox.critical(None, "Identra", "Не удалось открыть журнал SQLite.\n" + str(exc))
        sys.exit(1)
    window.show()
    sys.exit(app.exec())

