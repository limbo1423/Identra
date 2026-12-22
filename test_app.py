import csv
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtCore import QPoint, QTimer, Qt, QEvent
from PyQt6.QtGui import QFontDatabase, QKeyEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton, QDateEdit
from journal import Journal, report_header, UNKNOWN
from reports import buckets, load_view, plot_colors, PLOT_PALETTES
from presets import Presets, BUILT_INS, read_presets
from theme import PLOT_KEYS
from cascade import Cascade, WIDTH, HEIGHT, coordinates, rotate, SHAPES
from arcade import Arcade, CODE, read_record
from main import Attendance, application
from reader import check_user, Reader
from theme import theme, DEFAULTS, BASES, Appearance, contrast, read_settings, save_settings, validated
from motion import Surface, companion
from identity import app_icon

APP = application()
for face in ("segoeui", "seguisb", "segoeuib", "consola"):
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+face+".ttf")


class JournalTests(unittest.TestCase):
    def test_grouped_scans_and_unknown_cards(self):
        j = Journal(":memory:")
        self.addCleanup(j.db.close)
        start = datetime(2026, 12, 1, 23, 3)
        for i, name in enumerate(("Иван", "Иван", "Ян", "UNKNOWN")):
            j.record("10", name, "DENIED" if i == 3 else "ALLOWED",
                     start+timedelta(days=i//2, seconds=i))
        j.record("101", "UNKNOWN", "DENIED", start+timedelta(hours=1))
        period = (start.date(),start.date()+timedelta(days=1))
        row, missing = j.breakdown(period,"card")
        self.assertEqual((row.name,row.days,row.values,row.ratio), ("Ян",2,(4,3,1,1),"75,0%"))
        self.assertLess(row.last_access,row.last)
        self.assertEqual((missing.name,missing.first_access,missing.days), (UNKNOWN,"",0))
        self.assertEqual(len(row.export(True)),len(report_header(True)))
        self.assertEqual(missing.export(True)[-2:], ("",""))
        self.assertEqual([r.values for r in j.breakdown(period,"day")], [(2,2,0,1),(3,1,2,1)])
        self.assertEqual([r.key for r in j.breakdown(period,"hour",uid="10")], ["23"])
        self.assertEqual(j.count(period=period,hour=0),1)
        self.assertEqual(j.count(period=period,hour=23,uid="10",result="DENIED"),1)
        hourly = list(buckets(j,period,True))
        self.assertEqual(len(hourly),24)
        self.assertEqual(hourly[23].stats.values,(4,3,1,1))
        self.assertEqual(hourly[7].stats.ratio,"—")

    def test_long_range_unique_counts_and_empty_intervals(self):
        j = Journal(":memory:")
        self.addCleanup(j.db.close)
        start = datetime(2025,12,31)
        for day in (0,1,3,84,85):
            j.record("1","Иван","ALLOWED",start+timedelta(days=day))
        period = (start.date(),start.date()+timedelta(days=84))
        days = list(buckets(j,period,False))
        self.assertEqual(len(days),29)
        self.assertEqual(days[0].stats.values,(2,2,0,1))
        self.assertEqual(days[2].stats.total,0)
        self.assertEqual(days[-1].period,(period[1],)*2)
        self.assertEqual(sum(d.stats.total for d in days),4)
        for d in days:
            self.assertEqual(d.stats.total,j.count(period=d.period))

    def test_midnight_and_legacy_schema(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.sqlite3"
            j = Journal(path)
            when = datetime(2026, 12, 16, 23, 59, 59)
            j.record("123", "Лев", "ALLOWED", when)
            j.record("123", "Лев", "ALLOWED", when)
            j.record("12", "UNKNOWN", "DENIED", when)
            j.record("123", "Лев", "ALLOWED", when + timedelta(seconds=1))
            j.db.close()
            j = Journal(path)
            day = when.date()
            self.assertEqual(j.summary((day, day)), (3, 2, 1))
            self.assertEqual(j.count(query="ЛЕВ"), 3)
            self.assertEqual(j.count(query="неизвест"), 1)
            self.assertEqual(j.count(uid="12"), 1)
            self.assertEqual(next(j.by_card())[2:4], (3, 2))
            with self.assertRaises(ValueError):
                j.seed(when)
            j.db.close()

    def test_validation(self):
        for uid in ("", "0", "4294967296", "-1", "1.5", "001", "٣"):
            with self.assertRaises(ValueError):
                check_user(uid, "Иван", {"1": "Катя"})
        self.assertEqual(check_user("0002", "А, |  Б", {}), ("2", "А Б"))
        self.assertEqual(check_user("4294967295", "А"*26, {})[1], "А"*26)
        for name in ("А"*27, ",|", "a\x00b"):
            with self.assertRaises(ValueError):
                check_user("4294967295", name, {})


class SerialTests(unittest.TestCase):
    def setUp(self):
        self.r = Reader(None)
        self.r.users = {"5": "Аня"}
        self.r.pending = "LIST"

    def test_list_interleaved(self):
        events = []
        self.r.scanned.connect(lambda *args: events.append(args))
        for line in ["USER|7|Игорь", "CARD|7|Игорь|ALLOWED", "ERROR|LOG_OPEN_FAILED",
                     "USER|9|Евгения", "CARD|8|UNKNOWN|DENIED", "CARD|x|X|DENIED"]:
            self.r.handle(line)
        self.assertEqual(self.r.users, {"5": "Аня"})
        self.assertEqual(events, [("7", "Игорь", "ALLOWED"), ("8", "UNKNOWN", "DENIED")])
        self.r.handle("END|LIST|2")
        self.assertEqual(self.r.users, {"7": "Игорь", "9": "Евгения"})
        self.assertTrue(self.r.synced)

    def test_byte_counter(self):
        for i in range(260):
            self.r.handle(f"USER|{i+1}|Студент {i}")
        self.r.handle("END|LIST|4")
        self.assertEqual(len(self.r.users), 260)

    def test_missing_and_duplicate(self):
        self.r.handle("USER|7|A")
        self.r.handle("END|LIST|2")
        self.assertFalse(self.r.synced)
        self.assertEqual(self.r.users, {"5": "Аня"})
        self.r.pending = "LIST"
        self.r.handle("USER|7|B")
        self.r.handle("END|LIST|1")
        self.assertFalse(self.r.synced)
        self.r.pending = "LIST"
        self.r.handle("ERROR|SD_NOT_READY")
        self.assertTrue(self.r.sd_error)
        self.assertFalse(self.r.pending)

    def test_ack(self):
        with patch.object(self.r, "refresh") as refresh:
            self.r.pending = "ADD|123|Оля"
            self.r.handle("OK|DELETED|123")
            self.r.handle("OK|ADDED|124")
            self.assertTrue(self.r.writing)
            self.r.handle("OK|ADDED|123")
            self.assertFalse(self.r.pending)
            refresh.assert_called_once()
            self.r.pending = "DELETE|123"
            self.r.handle("OK|DELETED|123")
            self.assertEqual(refresh.call_count, 2)

    def test_device_session(self):
        r = self.r
        r.pending = "BOOT"
        with patch.object(r.port, "isOpen", return_value=True), patch.object(
                r.port, "write", side_effect=len) as wire:
            r.handle("STATUS|SD_OK")
            r.handle("READY|RFID_SYSTEM")
            wire.assert_called_with(b"LIST\n")
            r.handle("END|LIST|0")
            r.add("11", "Ира")
            wire.assert_called_with("ADD|11|Ира\n".encode())
            self.assertFalse(r.writable)
            r.handle("OK|ADDED|11")
            wire.assert_called_with(b"LIST\n")
            r.handle("USER|11|Ира")
            r.handle("END|LIST|1")
            r.remove("11")
            wire.assert_called_with(b"DELETE|11\n")
            r.handle("OK|DELETED|11")
            r.handle("END|LIST|0")
            self.assertEqual(r.users, {})


class ThemeTests(unittest.TestCase):
    def test_manual_colors_and_invalid_preferences(self):
        prefs = validated({"card_custom":True,"card_first":"#1200BB","card_second":"#000001",
                           "wallpaper_first":"oops","wallpaper_custom":1})
        card = Surface.from_settings(prefs)
        self.assertEqual((card.first,card.second),("#1200bb","#000001"))
        self.assertFalse(prefs["wallpaper_custom"])
        self.assertEqual(prefs["wallpaper_first"],"")
        self.assertEqual(Surface.from_settings(prefs,layer="wallpaper"), Surface.from_settings(DEFAULTS))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"prefs.stats.json"
            path.write_text('{"metric":99,"span":5,"order":true,"curve":1}',encoding="utf-8")
            self.assertEqual(load_view(path),load_view(None) | {"curve":1})

    def test_wallpaper_settings(self):
        self.assertFalse(validated({"design": 3})["wallpaper"])
        self.assertEqual(validated({"wallpaper_speed":201, "wallpaper_pattern":6,
                                    "wallpaper":1, "transparency":-1}), DEFAULTS)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"prefs.json"
            values = DEFAULTS | dict(wallpaper=True,wallpaper_speed=200,wallpaper_pattern=5,transparency=0)
            save_settings(values, path)
            self.assertEqual(read_settings(path),values)

    def test_legacy_theme_and_ranges(self):
        old = validated({"base":"Графит","accent":"#C293FF","design":2,"size":0})
        self.assertEqual((old["base"],old["accent"],old["design"]), ("Графит","#c293ff",2))
        self.assertEqual(old["motion"], 2)
        self.assertEqual(validated({"design":7, "speed":True, "strength":180, "secondary":"!"}), DEFAULTS)
        for i in range(5):
            self.assertEqual(validated({"design":i})["design"],i)
        self.assertIn(256, [size.width() for size in app_icon().availableSizes()])

    def test_pattern_color_interpolation(self):
        a = Surface.from_settings(DEFAULTS | {"design":2})
        b = Surface.from_settings(DEFAULTS | {"design":1, "accent":"#c293ff"})
        self.assertNotEqual(a.first,b.first)
        self.assertEqual(b.second,companion("#c293ff"))
        halfway = a.towards(b,.5)
        self.assertEqual(halfway.weights, (0,.5,.5,0,0))
        self.assertNotIn(halfway.first,(a.first,b.first))
        self.assertEqual(a.towards(b,1),b)

    def test_bad_preferences(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"prefs.json"
            path.write_text("invalid json", encoding="utf-8")
            self.assertEqual(read_settings(path), DEFAULTS)
            path.write_text('{"size": -1, "accent": "not a color", "avatars": 1}', encoding="utf-8")
            self.assertEqual(read_settings(path), DEFAULTS)
            prefs = DEFAULTS | {"base": "Графит", "accent": "#87cafe", "compact": True}
            save_settings(prefs, path)
            self.assertEqual(read_settings(path), prefs)

    def test_contrast(self):
        palette = Appearance()
        for base in BASES:
            for accent in ("#ffffff","#000000","#77ffff","#fa3b6d","#777777"):
                palette.configure({"base":base, "accent":accent})
                c = palette.colors
                self.assertGreaterEqual(contrast(c["brand"], c["onbrand"]), 4.5)
                self.assertGreaterEqual(contrast(c["accent"], c["active"]), 4.5)


class CascadeTests(unittest.TestCase):
    def test_bag_rotations_and_walls(self):
        g = Cascade()
        self.assertEqual(set([g.shape,*g.queue]),set(range(len(SHAPES))))
        for shape in range(len(SHAPES)):
            pts = coordinates(shape)
            self.assertEqual(rotate(rotate(pts),False),pts)
            g.spawn(shape)
            for _ in range(4):
                self.assertTrue(g.turn())
            self.assertEqual(g.cells,pts)
            while g.slide(-1):
                pass
            self.assertEqual(g.x,0)
            g.turn(False)
            self.assertTrue(g.fits())
            while g.slide(1):
                pass
            self.assertTrue(g.fits())
            self.assertFalse(g.slide(1))

    def test_cascade_and_level(self):
        g = Cascade()
        g.lines = 4
        g.board[-1] = [0]*WIDTH
        for x in range(WIDTH):
            g.board[x%2+1][x] = 1
        g.check_rows()
        self.assertFalse(g.active)
        self.assertEqual(g.clearing,[HEIGHT-1])
        g.advance(.25)
        self.assertEqual(g.chain,2)
        self.assertEqual(g.level,2)
        self.assertLess(g.period,.78)
        self.assertEqual(g.score,300)
        g.advance(.25)
        self.assertTrue(g.active)
        self.assertTrue(all(v is None for row in g.board for v in row))

    def test_hold_lock_and_game_over(self):
        g = Cascade()
        first = g.shape
        g.hold()
        g.hold()
        self.assertEqual(g.held,first)
        g.advance(.05,True)
        self.assertEqual((g.y,g.score),(1,1))
        y = g.landing()
        g.drop()
        self.assertEqual(g.score,1+2*(y-1))
        g.hold()
        self.assertEqual(g.shape,first)
        g.y = g.landing()
        g.advance(.1)
        self.assertEqual(g.shape,first)
        g.advance(.3)
        self.assertFalse(g.used_hold)
        g.board[0] = [1]*WIDTH
        g.spawn()
        self.assertTrue(g.over)
        self.assertFalse(g.slide(1))


class UiTests(unittest.TestCase):
    def setUp(self):
        self.w = Attendance(True, settings_path=None)
        self.w.show()
        APP.processEvents()
        self.addCleanup(self.cleanup_window)

    def cleanup_window(self):
        self.w.close()
        self.w.deleteLater()
        APP.sendPostedEvents(None,QEvent.Type.DeferredDelete)

    def dialog(self, open_dialog, interact):
        failures = []

        def run():
            d = QApplication.activeModalWidget()
            try:
                interact(d)
            except Exception as exc:
                failures.append(exc)
            finally:
                if d and d.isVisible():
                    d.reject()

        QTimer.singleShot(20, run)
        open_dialog()
        if failures:
            raise failures[0]

    @staticmethod
    def click(dialog, title):
        next(b for b in dialog.findChildren(QPushButton) if b.text().strip() == title).click()

    def test_demo_registration(self):
        w = self.w

        def unknown(dialog):
            pick = dialog.findChild(QComboBox)
            pick.setCurrentIndex(pick.count()-2)
            self.click(dialog, "Считать")

        self.dialog(w.scan.click, unknown)
        self.assertEqual(w.last.row[3], "DENIED")
        uid = w.last.row[1]

        def fill(dialog):
            key, name = dialog.findChildren(QLineEdit)
            self.assertEqual(key.text(), uid)
            self.click(dialog, "Добавить карту")
            self.assertTrue(dialog.isVisible())
            name.setText("Тест карты")
            self.click(dialog, "Добавить карту")

        self.dialog(lambda: w.register(uid), fill)
        self.assertEqual(w.reader.users[uid], "Тест карты")
        w.reader.simulate(uid)
        self.assertEqual(w.last.row[3], "ALLOWED")
        w.card_history(uid)
        self.assertTrue(all(row[1] == uid for row in w.log.rows))
        w.page(2)
        w.person_search.setText("ТЕСТ КАРТЫ")
        self.assertEqual(len(w.people.rows), 1)
        w.reader.remove(uid)
        self.assertNotIn(uid, w.reader.users)
        self.assertGreaterEqual(w.journal.count(uid=uid), 2)

    def test_chart_palette_apply_cancel_and_reset(self):
        w = self.w
        w.resize(1240,828)
        w.page(3)
        before = w.chart.grab().toImage()
        view = w.report_view.copy()
        def choose(d):
            d.sets[1].click()
            self.assertEqual(d.sample.tones,PLOT_PALETTES["Аврора"])
            self.click(d,"Применить")
        self.dialog(w.plot_palette.click,choose)
        self.assertEqual(plot_colors(theme.values),PLOT_PALETTES["Аврора"])
        self.assertNotEqual(before,w.chart.grab().toImage())
        w.editor.change(accent="#68aaed")
        self.assertEqual(plot_colors(theme.values),PLOT_PALETTES["Аврора"])
        self.assertEqual(view,w.report_view)
        def cancel(d):
            d.sets[2].click()
            d.reject()
        self.dialog(w.plot_palette.click,cancel)
        self.assertEqual(plot_colors(theme.values),PLOT_PALETTES["Аврора"])
        w.page(4)
        def change_one(d):
            def picker(c):
                c.code.selectAll()
                QTest.keyClicks(c.code,"#FFAA00")
                c.submit.click()
            self.dialog(d.swatches[0].click,picker)
            d.automatic[1].click()
            self.click(d,"Применить")
        self.dialog(w.editor.chart_colors.click,change_one)
        self.assertEqual(theme.values["plot_total"],"#ffaa00")
        self.assertEqual(theme.values["plot_allowed"],"")
        self.assertEqual(theme.values["plot_denied"],PLOT_PALETTES["Аврора"][2])
        w.default_style.click()
        self.assertTrue(all(theme.values[k]=="" for k in PLOT_KEYS))

    def test_preset_persistence_rename_replace_and_delete(self):
        w = self.w
        w.page(4)
        snapshot = BUILT_INS["Аврора"] | {"wallpaper_speed":37, "design":2}
        w.apply_settings(snapshot)
        with tempfile.TemporaryDirectory() as folder:
            w.settings_path = Path(folder)/"prefs.json"
            path = w.settings_path.with_suffix(".presets.json")
            def rename(form,name):
                edit = form.findChild(QLineEdit)
                edit.setText(name)
                self.click(form,"Сохранить")
            def create(d):
                self.dialog(d.save.click,lambda f:rename(f,"Волна"))
                self.assertEqual(d.items["Волна"],snapshot)
                def duplicate(form):
                    rename(form," волна ")
                    self.assertTrue(form.isVisible())
                self.dialog(d.save.click,duplicate)
                self.dialog(lambda:d.name_dialog("Волна"),lambda f:rename(f,"Север"))
            self.dialog(w.presets.click,create)
            self.assertEqual(read_presets(path),{"Север":snapshot})
            w.default_style.click()
            self.dialog(w.presets.click,lambda d:d.tiles["Север"].click())
            self.assertEqual(theme.values,snapshot)
            self.assertEqual(read_settings(w.settings_path),snapshot)
            w.editor.change(design=0)
            def update(d):
                self.dialog(lambda:d.replace("Север"),lambda f:self.click(f,"Заменить"))
                self.assertEqual(read_presets(path)["Север"]["design"],0)
                self.dialog(lambda:d.remove("Север"),lambda f:f.reject())
                self.assertIn("Север",d.items)
                self.dialog(lambda:d.remove("Север"),lambda f:self.click(f,"Удалить"))
                self.assertEqual(read_presets(path),{})
            self.dialog(w.presets.click,update)
            self.assertEqual(theme.values["design"],0)

    def test_preset_shortcut_and_damaged_file(self):
        w = self.w
        w.page(3)
        self.select(w.span,1)
        view = w.report_view.copy()
        def shortcut():
            QTest.keyClick(w,Qt.Key.Key_P,Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.dialog(shortcut,lambda d:d.starters[2].click())
        self.assertEqual(theme.values,BUILT_INS["Лёд"])
        self.assertEqual(w.report_view,view)
        self.assertEqual(w.current,3)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"invalid.json"
            path.write_text("{broken",encoding="utf-8")
            d = Presets(w,path)
            self.assertFalse(d.save.isEnabled())
            self.assertEqual(path.read_text(),"{broken")
            d.close()

    def test_secret_and_game_controls(self):
        w = self.w
        count = w.journal.count()
        w.page(1)
        w.query.setFocus()
        for k in CODE:
            QTest.keyClick(w.query,k)
        self.assertIsNone(APP.activeModalWidget())
        self.assertEqual(w.query.text(),"ba")
        w.page(3)
        w.nav[3].setFocus()
        with tempfile.TemporaryDirectory() as folder:
            w.settings_path = Path(folder)/"prefs.json"
            for k in CODE:
                QTest.keyClick(APP.focusWidget(),k)
            APP.processEvents()
            d = APP.activeModalWidget()
            self.assertIsInstance(d,Arcade)
            self.assertEqual(w.current,3)
            self.assertEqual(d.state,"ready")
            QTest.keyClick(d,Qt.Key.Key_Return)
            QTest.keyClick(d,Qt.Key.Key_C)
            self.assertTrue(d.game.used_hold)
            QTest.keyClick(d,Qt.Key.Key_Space)
            points = d.game.score
            self.assertGreater(points,0)
            QTest.keyClick(d,Qt.Key.Key_P)
            self.assertEqual(d.state,"pause")
            self.assertFalse(d.timer.isActive())
            QTest.keyClick(d,Qt.Key.Key_R)
            self.assertEqual((d.state,d.game.score),("play",0))
            QTest.keyClick(d,Qt.Key.Key_Escape)
            self.assertEqual(read_record(w.settings_path.with_suffix(".arcade.json")),points)
            self.assertEqual(w.journal.count(),count)

    def test_secret_russian_layout(self):
        w = self.w
        w.nav[0].setFocus()
        for k in CODE[:-2]:
            QTest.keyClick(APP.focusWidget(),k)
        for key in "иф":
            APP.sendEvent(APP.focusWidget(),QKeyEvent(QEvent.Type.KeyPress,ord(key.upper()),
                                                       Qt.KeyboardModifier.NoModifier,key))
        d = APP.activeModalWidget()
        self.assertIsInstance(d,Arcade)
        d.reject()

    def test_theme_editor(self):
        w = self.w
        w.resize(1240,828)
        w.nav[4].click()
        self.assertEqual(w.current, 4)
        self.assertIn("Identra", w.windowTitle())
        with tempfile.TemporaryDirectory() as folder:
            w.settings_path = Path(folder)/"prefs.json"
            before = w.journal.count()
            w.editor.bases[1].click()
            w.editor.swatches[5].click()
            w.editor.initials.click()
            w.editor.compact.click()
            w.editor.change(density=0,size=2,corners=0,design=1)
            APP.processEvents()
            self.assertTrue(w.compact)
            self.assertFalse(theme.values["avatars"])
            self.assertEqual(read_settings(w.settings_path), theme.values)
            w.editor.example.clicked.emit()
            self.assertTrue(w.editor.denied)
            self.assertEqual(w.journal.count(), before)
            w.undo_style.click()
            self.assertEqual(theme.values,DEFAULTS)
            self.assertFalse(w.compact)
            w.editor.bases[3].click()
            w.page(1)
            w.page(4)
            w.default_style.click()
            self.assertEqual(read_settings(w.settings_path), DEFAULTS)

    def test_hex_picker(self):
        def choose(dialog):
            dialog.code.selectAll()
            QTest.keyClicks(dialog.code, "#00")
            self.assertFalse(dialog.submit.isEnabled())
            QTest.keyClicks(dialog.code, "ABCC")
            self.assertTrue(dialog.submit.isEnabled())
            dialog.submit.click()
        w = self.w
        w.page(4)
        self.dialog(w.editor.custom.click, choose)
        self.assertEqual(theme.values["accent"], "#00abcc")
        self.dialog(w.editor.custom.click, lambda d: d.reject())
        self.assertEqual(theme.values["accent"], "#00abcc")

    def test_motion_and_visibility(self):
        w = self.w
        w.page(4)
        self.assertFalse(w.last.clock.isActive())
        card = w.editor.example
        self.assertTrue(card.clock.isActive())
        w.editor.patterns[2].click()
        w.editor.patterns[1].click()
        self.assertGreater(card.duration,0)
        w.editor.change(motion=1,design=4,speed=2)
        QTest.qWait(460)
        self.assertFalse(card.clock.isActive())
        self.assertEqual(card.target.weights[4],1)
        w.editor.change(motion=0)
        frames = []
        for pattern in w.editor.patterns:
            pattern.click()
            frames.append(card.grab().toImage())
        self.assertTrue(all(x!=y for x,y in zip(frames,frames[1:])))
        self.assertFalse(card.clock.isActive())
        self.assertEqual(card.duration,0)
        w.page(0)
        self.assertIsNone(w.transition.image)
        self.assertFalse(w.last.clock.isActive())

    def test_independent_palettes(self):
        w,e = self.w,self.w.editor
        w.page(4)
        e.wallpaper.click()
        def set_hex(dialog):
            dialog.code.selectAll()
            QTest.keyClicks(dialog.code, "#9d3ef0")
            dialog.submit.click()
        with tempfile.TemporaryDirectory() as folder:
            w.settings_path = Path(folder)/"test.json"
            e.card_colors.custom.click()
            self.assertEqual(theme.values["card_first"],DEFAULTS["accent"])
            self.dialog(e.card_colors.buttons[0].click,set_hex)
            card = e.example.target
            self.assertEqual(card.first,"#9d3ef0")
            self.assertEqual(card,w.last.target)
            e.tab_group.buttons()[1].click()
            self.dialog(e.window_colors.buttons[1].click,set_hex)
            self.assertTrue(e.window_colors.custom.isChecked())
            background = w.wallpaper.target
            self.assertEqual(background.second,"#9d3ef0")
            self.assertNotEqual(card,background)
            e.change(accent="#ffb000",secondary="#25eeff")
            self.assertEqual((e.example.target,w.wallpaper.target),(card,background))
            e.window_colors.custom.click()
            self.assertEqual(w.wallpaper.target.first,"#ffb000")
            self.assertEqual(e.example.target,card)
            e.window_colors.custom.click()
            self.assertEqual(w.wallpaper.target,background)
            self.assertEqual(read_settings(w.settings_path),theme.values)
            w.undo_style.click()
            self.assertEqual(read_settings(w.settings_path),DEFAULTS)

    def test_secondary_picker_and_brightness(self):
        w = self.w
        w.page(4)
        def custom(dialog):
            dialog.code.selectAll()
            QTest.keyClicks(dialog.code, "#e29c5d")
            dialog.submit.click()
        self.dialog(w.editor.secondary.click,custom)
        w.editor.swatches[1].click()
        self.assertEqual(w.editor.example.target.second, "#e29c5d")
        w.editor.automatic.click()
        self.assertEqual(theme.values["secondary"],"")
        w.editor.strength.setValue(28)
        self.assertEqual(w.editor.example.target.strength,.28)
        self.assertEqual(w.editor.percent.text(),"28%")

    def test_window_controls_independent_of_card(self):
        w = self.w
        w.page(4)
        e = w.editor
        e.tab_group.buttons()[1].click()
        self.assertTrue(e.wallpaper.isVisible())
        self.assertFalse(w.wallpaper.clock.isActive())
        card = e.example
        original = card.target
        e.wallpaper.click()
        APP.processEvents()
        self.assertTrue(w.wallpaper.clock.isActive())
        self.assertEqual(w.wallpaper.target.weights,card.target.weights)
        e.wall_speed.setValue(0)
        self.assertFalse(w.wallpaper.clock.isActive())
        self.assertTrue(card.clock.isActive())
        e.transparency.setValue(0)
        frames = []
        for item in e.wall_patterns:
            item.click()
            frames.append(w.wallpaper.grab().toImage())
        self.assertTrue(all(x!=y for x,y in zip(frames,frames[1:])))
        self.assertEqual(original,card.target)
        self.assertEqual(theme.values["speed"], DEFAULTS["speed"])
        e.patterns[2].click()
        self.assertEqual(w.wallpaper.target.weights[4],1)
        e.match_card.click()
        self.assertEqual(w.wallpaper.target.weights,card.target.weights)
        e.change(motion=0,strength=0)
        e.wall_speed.setValue(200)
        self.assertFalse(card.clock.isActive())
        self.assertTrue(w.wallpaper.clock.isActive())
        e.transparency.setValue(100)
        self.assertFalse(w.wallpaper.isVisible())
        self.assertFalse(w.wallpaper.clock.isActive())
        e.transparency.setValue(25)
        self.assertTrue(w.wallpaper.isVisible())
        self.assertTrue(w.wallpaper.clock.isActive())
        w.undo_style.click()
        self.assertEqual(theme.values,DEFAULTS)
        self.assertFalse(w.wallpaper.clock.isActive())

    def test_wallpaper_navigation_and_pause(self):
        w = self.w
        w.editor.change(wallpaper=True, motion=0)
        for index in range(5):
            w.nav[index].click()
            APP.processEvents()
            self.assertEqual(w.current,index)
            self.assertTrue(w.wallpaper.isVisible())
        w.resize(900,560)
        APP.processEvents()
        self.assertEqual(w.wallpaper.geometry(),w.rect())
        start = w.wallpaper.phase
        QTest.qWait(120)
        self.assertGreater(w.wallpaper.phase,start)
        w.showMinimized()
        QTest.qWait(60)
        self.assertFalse(w.wallpaper.clock.isActive())
        w.showNormal()
        QTest.qWait(60)
        self.assertTrue(w.wallpaper.clock.isActive())
        w.editor.wallpaper.click()
        self.assertFalse(w.wallpaper.clock.isActive())

    def test_period_and_chart(self):
        w = self.w
        w.page(3)
        QTest.mouseClick(w.chart, Qt.MouseButton.LeftButton)
        self.assertEqual(w.current, 1)
        self.assertEqual(w.period.currentIndex(), 5)
        self.assertEqual(w.log_filters()["period"][0], w.today-timedelta(days=3))

        def day(dialog):
            first, last = dialog.findChildren(QDateEdit)
            first.setDate(last.date().addDays(-2))
            self.click(dialog, "Применить")

        self.dialog(lambda: w.select_period(5), day)
        a,b = w.log_filters()["period"]
        self.assertEqual(b-a, timedelta(days=2))
        w.full_history()
        self.assertIsNone(w.log_filters()["period"])

    @staticmethod
    def select(box,index):
        box.setCurrentIndex(index)
        box.activated.emit(index)

    def test_hourly_report_filter_and_preferences(self):
        w = self.w
        w.page(3)
        with tempfile.TemporaryDirectory() as folder:
            w.report_settings = Path(folder)/"prefs.stats.json"
            self.select(w.span,2)
            self.select(w.grain,1)
            self.select(w.curve,1)
            w.metrics.button(2).click()
            self.select(w.report_order,2)
            self.assertEqual(load_view(w.report_settings),dict(
                span=2,grain=1,curve=1,metric=2,order=2,table=0))
            self.assertTrue(w.chart.line)
            self.assertEqual(w.chart.metric,2)
            self.assertEqual(len(w.chart.data),24)
            self.assertEqual(w.report.rows[0].denied,max(r.denied for r in w.report_rows))
            target = max(w.chart.data,key=lambda b:b.stats.denied)
            pos = QPoint(round(42+w.chart.step()*(target.hour+.5)),w.chart.height()//2)
            QTest.mouseClick(w.chart, Qt.MouseButton.LeftButton, pos=pos)
            self.assertEqual(w.current,1)
            self.assertEqual(w.log_hour,target.hour)
            self.assertEqual(w.log_filters()["result"],"DENIED")
            self.assertEqual(w.journal.count(**w.log_filters()),target.stats.denied)
            w.clear_hour.click()
            self.assertIsNone(w.log_hour)
            self.assertEqual(w.journal.count(**w.log_filters()),w.metrics.button(2).value)

    def test_report_details_search_export_and_day(self):
        w = self.w
        w.page(3)
        period = w.report_period()
        total = w.metrics.button(0).value
        w.report_search.setText("АННА")
        self.assertEqual(len(w.report_rows),1)
        self.assertEqual(w.metrics.button(0).value,total)
        selected = w.report.rows[0]
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)/"details.csv"
            with patch("main.QFileDialog.getSaveFileName", return_value=(str(out), "")):
                w.export.click()
            with out.open(encoding="utf-8-sig") as file:
                exported = list(csv.reader(file,delimiter=";"))
            self.assertEqual(exported,[list(report_header(True)),list(map(str,selected.export(True)))])
        open_log = lambda dialog:self.click(dialog,"Открыть журнал")
        self.dialog(lambda:w.report.activate(0),open_log)
        self.assertEqual((w.current,w.exact_uid,w.log_filters()["period"]),(1,selected.key,period))
        self.assertEqual(w.journal.count(**w.log_filters()),selected.total)
        w.page(3)
        self.select(w.report_group,1)
        self.assertFalse(w.report_search.isVisible())
        self.assertEqual(sum(r.total for r in w.report_rows),total)
        row = w.report.rows[0]
        self.assertEqual(len(row.export(False)),len(report_header(False)))
        self.dialog(lambda:w.report.activate(0),open_log)
        self.assertEqual((w.current,w.exact_uid,w.log_filters()["period"]),(1,"",(w.today,)*2))
        self.assertEqual(w.journal.count(**w.log_filters()),row.total)

    def test_custom_report_dates_and_empty_data(self):
        w = self.w
        w.page(3)
        def custom(dialog):
            first,last = dialog.findChildren(QDateEdit)
            first.setDate(last.date().addDays(-65))
            last.setDate(last.date().addDays(-55))
            self.click(dialog,"Применить")
        self.dialog(lambda:self.select(w.span,5),custom)
        self.assertEqual(len(w.chart.data),11)
        self.assertTrue(all(b.stats.total==0 for b in w.chart.data))
        self.assertFalse(w.export.isEnabled())
        self.assertTrue(w.report.empty.isVisible())
        self.dialog(lambda:self.select(w.span,5),lambda d:d.reject())
        self.assertEqual(w.span.currentIndex(),5)
        self.select(w.span,3)
        self.assertEqual(w.report_period(),(w.today,)*2)
        self.assertTrue(w.export.isEnabled())
        self.assertEqual(len(w.chart.data),1)

    def test_click_daily_and_details(self):
        w = self.w
        QTest.mouseClick(w.daily, Qt.MouseButton.LeftButton, pos=QPoint(240, 90))
        self.assertEqual(w.current, 1)
        self.assertEqual(len(w.log.rows), 2)
        self.assertEqual(w.log_filters()["result"], "DENIED")
        self.dialog(lambda: w.log.activate(0), lambda d: self.click(d, "История карты"))
        self.assertEqual(w.exact_uid, "991287435")
        self.assertTrue(all(row[1] == w.exact_uid for row in w.log.rows))

    def test_search_pages_and_export(self):
        w = self.w
        for i in range(510):
            w.journal.record("42", "=тест", "ALLOWED", datetime.now())
        w.page(1)
        QTest.keyClicks(w.query, "42")
        w.result.setCurrentIndex(1)
        w.reset_log()
        w.log.pager.after.click()
        self.assertEqual(w.log.pager.page, 1)
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)/"events.csv"
            with patch("main.QFileDialog.getSaveFileName", return_value=(str(out), "")):
                w.export.click()
            with out.open(encoding="utf-8-sig") as file:
                rows = list(csv.reader(file, delimiter=";"))
            self.assertEqual(len(rows), w.journal.count(**w.log_filters())+1)
            self.assertEqual(rows[1][2], "'=тест")
            self.assertGreater(len(rows), 510)

    def test_simulation_and_standalone(self):
        w = self.w
        count = w.journal.count()
        w.device_btn.click()
        self.assertTrue(w.auto.isActive())
        w.device_btn.click()
        self.assertEqual(w.journal.count(), count+1)
        offline = Attendance(False, ":memory:",settings_path=None)
        offline.show()
        APP.processEvents()
        self.assertFalse(offline.reader.connected)
        self.assertFalse(offline.export.isEnabled())
        self.assertIsNone(offline.last.row)
        offline.reader.handle("CARD|11|UNKNOWN|DENIED")
        self.assertEqual(offline.daily.values, (1, 0, 0))
        offline.close()


if __name__ == "__main__":
    unittest.main()

