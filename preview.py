"""Render the actual widgets without opening windows or connecting hardware."""
import os
from random import Random
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QFontDatabase
from main import application, Attendance, ROOT
from theme import theme, DEFAULTS
from presets import BUILT_INS
from arcade import Arcade
from cascade import Cascade


def save_window(name):
    w.transition.clear()
    w.last.duration = w.editor.example.duration = w.wallpaper.duration = 0
    w.wallpaper.frame = None
    app.processEvents()
    app.processEvents()
    file = ROOT / (name+".png")
    file.parent.mkdir(exist_ok=True)
    if not w.grab().save(str(file)):
        raise OSError(file)


def save_dialog(name,open_dialog):
    shots = []
    def capture():
        dialog = app.activeModalWidget()
        shots.append(dialog.grab())
        dialog.reject()
    QTimer.singleShot(60,capture)
    open_dialog()
    if not shots[0].save(str(ROOT/(name+".png"))):
        raise OSError(name)


if __name__ == "__main__":
    app = application()
    for face in ["segoeui", "seguisb", "segoeuib", "consola"]:
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+face+".ttf")
    w = Attendance(True, settings_path=None)
    w.show()
    for sz in [(1240,828), (900,560)]:
        w.resize(*sz)
        for i, key in enumerate(["preview", "history", "users", "report", "appearance"]):
            w.page(i)
            w.nav[i].setFocus()
            save_window(key if sz[0]>1000 else "__pycache__/"+key+"-small")
    w.resize(1240,828)
    w.editor.change(wallpaper=True,wallpaper_pattern=5,transparency=27,
                    card_custom=True,card_first="#3ef4e2",card_second="#447cff",strength=94,
                    wallpaper_custom=True,wallpaper_first="#976bff",wallpaper_second="#f24ebb",
                    accent="#a9eb80")
    save_window("palettes")
    w.editor.tab_group.buttons()[1].click()
    save_window("wallpaper")
    w.session_presets = {"Звёздная ночь":theme.values.copy(), "Рабочая тема":DEFAULTS.copy()}
    save_dialog("presets",w.presets.click)
    w.page(3)
    w.nav[3].setFocus()
    w.apply_settings(BUILT_INS["Аврора"])
    save_dialog("plot-colors",w.plot_palette.click)
    w.metrics.button(3).click()
    for box in (w.grain,w.curve,w.report_group):
        box.setCurrentIndex(1)
        box.activated.emit(1)
    save_window("report-hours")
    save_dialog("report-detail",lambda:w.report.activate(0))
    game = Arcade(w)
    game.game = g = Cascade(Random(26))
    g.hold()
    for dest in (0,6,3,1,5,2,7,0,3):
        while g.x!=dest and g.slide(1 if g.x<dest else -1):
            pass
        g.drop()
        while g.clearing:
            g.advance(.25)
    game.show()
    app.processEvents()
    game.toggle()
    if not game.grab().save(str(ROOT/"cascade.png")):
        raise OSError("cascade.png")
    game.close()
    w.close()



