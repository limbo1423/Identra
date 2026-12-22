"""Optional keyboard easter egg. Input is scoped to the main window."""
import json
from time import monotonic

from PyQt6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QApplication, QAbstractButton, QComboBox, QDialog, QLineEdit, QSlider, QWidget

from cascade import Cascade, WIDTH, HEIGHT, coordinates
from theme import save_json
from widgets import CENTER, LEFT, RIGHT, rounded, pix

K = Qt.Key
CODE = (K.Key_Up, K.Key_Up, K.Key_Down, K.Key_Down, K.Key_Left, K.Key_Right,
        K.Key_Left, K.Key_Right, K.Key_B, K.Key_A)
LETTERS = {"и":K.Key_B, "ф":K.Key_A, "з":K.Key_P, "с":K.Key_C, "я":K.Key_Z,
           "к":K.Key_R, "ч":K.Key_X}
PALETTE = ("#4adccf","#ff9b63","#9c80fd","#ff6799","#79a6ff","#feca65",
           "#acdb70","#58ceff","#e580ff")
TEXT, FAINT, MINT = "#ecf3ff","#92a6c6","#63ebce"


def key_of(event):
    return LETTERS.get(event.text().lower(),event.key())


class Secret(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.position = 0
        self.last = 0.
        for widget in [window, *window.findChildren(QWidget)]:
            if widget.focusPolicy()!=Qt.FocusPolicy.NoFocus or widget is window:
                widget.installEventFilter(self)

    def eventFilter(self,obj,event):
        if event.type()!=QEvent.Type.KeyPress or event.isAutoRepeat():
            return False
        owner = self.parent()
        if obj.window()!=owner:
            return False
        # Only consider the initial receiver, not the same event bubbling to a parent.
        if obj is not (owner.focusWidget() or owner):
            return False
        if (QApplication.activeModalWidget() or isinstance(obj,(QLineEdit,QComboBox,QSlider))
                or event.modifiers() & (Qt.KeyboardModifier.ControlModifier |
                                        Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)):
            self.position = 0
            return False
        now = monotonic()
        if now-self.last>3.0:
            self.position = 0
        self.last = now
        key = key_of(event)
        if self.position==0 and key==K.Key_Up:
            self.origin = obj
        if key==CODE[self.position]:
            self.position += 1
        else:
            self.position = min(2,self.position+1) if key==K.Key_Up and self.position<=2 else int(key==K.Key_Up)
        if self.position==len(CODE):
            self.position = 0
            if self.origin.isVisible():
                self.origin.setFocus()
            path = owner.settings_path.with_suffix(".arcade.json") if owner.settings_path else None
            game = Arcade(owner,path)
            game.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            game.open()
            return True
        if self.position and isinstance(obj,QAbstractButton) and obj.group() and key in CODE[:8]:
            # Move focus without changing views, selected metrics or saved appearance.
            peers = [b for b in obj.group().buttons() if b.isVisible() and b.isEnabled()]
            if obj in peers:
                delta = -1 if key in (K.Key_Up,K.Key_Left) else 1
                peers[(peers.index(obj)+delta)%len(peers)].setFocus()
                return True
        return self.position>=9


def ink(p,x,y,w,h,value,size=14,tone=TEXT,weight=600,align=LEFT,mono=False):
    font = QFont("Consolas" if mono else "Segoe UI")
    font.setPixelSize(size)
    font.setWeight(QFont.Weight(weight))
    p.setFont(font)
    p.setPen(QColor(tone))
    p.drawText(QRectF(x,y,w,h),align,str(value))


def tile(p,x,y,s,idx,ghost=False):
    tone = QColor(PALETTE[idx])
    edge = QRectF(x+1.2,y+1.2,s-2.4,s-2.4)
    if ghost:
        faint = QColor(tone)
        faint.setAlpha(34)
        p.setBrush(faint)
        p.setPen(QPen(tone,1.2))
        p.drawRoundedRect(edge,4,4)
        return
    grad = QLinearGradient(x,y,x+s*.6,y+s)
    grad.setColorAt(0,tone.lighter(120))
    grad.setColorAt(1,tone.darker(125))
    p.setBrush(grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(edge,s*.17,s*.17)
    if s>20:
        p.setPen(QPen(QColor(255,255,255,120),1.2))
        p.drawLine(QPointF(x+6,y+3.4),QPointF(x+s-6,y+3.4))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(7,24,50,64))
        p.drawEllipse(QPointF(x+s/2,y+s/2),s*.16,s*.16)
        p.setBrush(QColor(255,255,255,175))
        p.drawEllipse(QPointF(x+s/2,y+s/2),1.8,1.8)


def miniature(p,shape,cx,cy,unit):
    cells = coordinates(shape)
    x0 = cx-(1+max(x for x,y in cells))*unit/2
    y0 = cy-(1+max(y for x,y in cells))*unit/2
    for x,y in cells:
        tile(p,x0+x*unit,y0+y*unit,unit,shape)


def read_record(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path else {}
        value = data.get("best") if isinstance(data,dict) else 0
        return value if type(value) is int and value>0 else 0
    except (OSError,ValueError):
        return 0


class Arcade(QDialog):
    cw,ch = 624,574
    left,top,cell = 30,82,29
    action = QRectF(55,339,211,42)
    pause_btn = QRectF(480,24,114,36)

    def __init__(self,parent,path=None):
        super().__init__(parent)
        self.setWindowTitle("Identra  •  Каскад")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(490,451)
        self.resize(self.cw,min(self.ch,self.screen().availableGeometry().height()-48))
        self.path = path
        self.best = read_record(path)
        self.saved = self.best
        self.game = Cascade()
        self.state = "ready"
        self.pressed = set()
        self.repeat = 0.
        self.timer = QTimer(self,interval=16)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.frame)

    def save_record(self):
        self.best = max(self.best,self.game.score)
        if self.best>self.saved and self.path:
            try:
                save_json({"best":self.best},self.path)
                self.saved = self.best
            except OSError:
                self.parent().notice("Не удалось сохранить рекорд игры.",True)

    def done(self,result):
        self.timer.stop()
        self.save_record()
        super().done(result)

    def changeEvent(self,event):
        if event.type()==QEvent.Type.ActivationChange and not self.isActiveWindow() and self.state=="play":
            self.pause()
        super().changeEvent(event)

    def pause(self):
        self.timer.stop()
        self.pressed.clear()
        self.state = "pause"
        self.update()

    def toggle(self):
        if self.state=="play":
            self.pause()
            return
        if self.state=="over":
            self.game = Cascade()
        self.pressed.clear()
        self.state = "play"
        self.last_tick = monotonic()
        self.timer.start()
        self.update()

    def check_end(self):
        if self.game.over:
            self.state = "over"
            self.pressed.clear()
            self.timer.stop()
            self.save_record()
        self.update()

    def frame(self):
        now = monotonic()
        dt = min(.1,now-self.last_tick)
        self.last_tick = now
        direction = int(K.Key_Right in self.pressed)-int(K.Key_Left in self.pressed)
        if direction:
            self.repeat -= dt
            if self.repeat<=0:
                self.game.slide(direction)
                self.repeat = .062
        self.game.advance(dt,K.Key_Down in self.pressed)
        self.check_end()

    def keyPressEvent(self,event):
        if event.isAutoRepeat():
            return
        k = key_of(event)
        if k==K.Key_Escape:
            self.reject()
            return
        if k in (K.Key_P,K.Key_Return,K.Key_Enter) or (k==K.Key_Space and self.state!="play"):
            self.toggle()
            return
        if k==K.Key_R and self.state in ("pause","over"):
            self.save_record()
            self.state = "over"
            self.toggle()
            return
        if self.state!="play":
            return
        if k in (K.Key_Left,K.Key_Right):
            self.pressed.add(k)
            self.repeat = .16
            self.game.slide(-1 if k==K.Key_Left else 1)
        elif k==K.Key_Down:
            self.pressed.add(k)
            self.game.advance(.042,True)
        elif k in (K.Key_Up,K.Key_X,K.Key_Z):
            self.game.turn(k!=K.Key_Z)
        elif k==K.Key_Space:
            self.game.drop()
        elif k==K.Key_C:
            self.game.hold()
        self.check_end()

    def keyReleaseEvent(self,event):
        if not event.isAutoRepeat():
            self.pressed.discard(event.key())

    def zoom(self):
        return min(self.width()/self.cw,self.height()/self.ch)

    def hit(self,e):
        pos = (e.position()-QPointF(self.width()/2,self.height()/2))/self.zoom()+QPointF(self.cw/2,self.ch/2)
        return self.pause_btn.contains(pos) or self.state!="play" and self.action.contains(pos)

    def mouseMoveEvent(self,event):
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.hit(event) else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.hit(event):
            self.toggle()

    def paintEvent(self,event):
        p = QPainter(self)
        p.fillRect(self.rect(),QColor("#091120"))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width()/2,self.height()/2)
        p.scale(self.zoom(),self.zoom())
        p.translate(-self.cw/2,-self.ch/2)
        field = QRadialGradient(105,40,500)
        field.setColorAt(0,QColor("#19324a"))
        field.setColorAt(1,QColor("#091120"))
        p.fillRect(0,0,self.cw,self.ch,field)
        for i,x in enumerate((0,1,1,2)):
            rounded(p,QRectF(30+11*x,24+i//2*11,9,9),2,(MINT,"#60c7e5","#9f93ff","#df99ff")[i])
        ink(p,74,15,137,38,"Каскад",27,TEXT,700)
        ink(p,187,24,210,24,"IDENTRA   /   ARCADE",13,MINT,600,mono=True)
        rounded(p,self.pause_btn,10,"#21334e")
        p.drawPixmap(493,33,pix("pause" if self.state=="play" else "play",MINT,18))
        caption = {"play":"Пауза","ready":"Играть","pause":"Дальше","over":"Ещё раз"}[self.state]
        ink(p,518,24,73,36,caption,14)
        self.draw_board(p)
        self.draw_info(p)
        if self.state!="play":
            self.overlay(p)

    def draw_board(self,p):
        g = self.game
        x0,y0,u = self.left,self.top,self.cell
        rounded(p,QRectF(x0-6,y0-6,WIDTH*u+12,HEIGHT*u+12),13,"#29405a")
        rounded(p,QRectF(x0-5,y0-5,WIDTH*u+10,HEIGHT*u+10),12,"#080f1e")
        for y in range(HEIGHT):
            for x in range(WIDTH):
                sx,sy = x0+x*u,y0+y*u
                value = g.board[y][x]
                if value is None:
                    rounded(p,QRectF(sx+1,sy+1,u-2,u-2),4,"#101d30" if y%2 else "#112035")
                elif y in g.clearing:
                    alpha = int(210*max(0,g.flash/g.flash_time))
                    rounded(p,QRectF(sx,sy,u,u),3,QColor(152,255,235,alpha))
                else:
                    tile(p,sx,sy,u,value)
        if g.active:
            ghost = g.landing()
            for x,y in g.cells:
                tile(p,x0+(x+g.x)*u,y0+(y+ghost)*u,u,g.shape,True)
            for x,y in g.cells:
                tile(p,x0+(x+g.x)*u,y0+(y+g.y)*u,u,g.shape)
        if g.banner>0 and self.state=="play":
            p.save()
            p.setOpacity(min(1.,g.banner*3))
            rounded(p,QRectF(89,189,142,34),12,"#242e47")
            ink(p,89,189,142,34,f"×{g.chain}   +{g.bonus}",17,MINT,700,CENTER,True)
            p.restore()

    def draw_info(self,p):
        g = self.game
        rounded(p,QRectF(315,76,279,144),15,"#15243b")
        ink(p,332,85,130,21,"ОЧКИ",12,FAINT,700)
        ink(p,332,105,244,39,f"{g.score:,}".replace(","," "),32,MINT,700,mono=True)
        ink(p,456,85,120,21,f"Рекорд   {max(self.best,g.score)}",13,TEXT,600,RIGHT)
        ink(p,332,150,121,26,f"Уровень  {g.level}",15)
        ink(p,455,150,121,26,f"Ряды  {g.lines}",15,TEXT,600,RIGHT)
        for i in range(6):
            rounded(p,QRectF(332+i*41,189,36,7),3,MINT if i<g.lines%6 else "#304361")
        rounded(p,QRectF(315,232,279,107),15,"#15243b")
        ink(p,332,239,90,25,"РЕЗЕРВ",12,FAINT,700)
        ink(p,442,239,135,25,"ДАЛЬШЕ",12,FAINT,700)
        p.fillRect(423,247,1,77,QColor("#2a3d56"))
        if g.held is None:
            ink(p,316,269,106,48,"—",20,FAINT,400,CENTER)
        else:
            p.save()
            p.setOpacity(.45 if g.used_hold else 1.)
            miniature(p,g.held,369,293,18)
            p.restore()
        for i in range(2):
            miniature(p,g.queue[i],469+i*78,293,16)
        rounded(p,QRectF(315,351,279,201),15,"#101e33")
        ink(p,332,359,200,25,"УПРАВЛЕНИЕ",12,FAINT,700)
        for i,(name,key) in enumerate((("Движение","←  →"),("Поворот","↑  /  Z"),("Ускорить","↓"),
                                      ("Сбросить","Пробел"),("Резерв","C"),("Пауза / выход","P  /  Esc"))):
            y = 388+i*26
            ink(p,332,y,140,23,name,14,"#cbd9ed",400)
            ink(p,470,y,106,23,key,14,TEXT,600,RIGHT)

    def overlay(self,p):
        rounded(p,QRectF(25,77,271,474),12,QColor(5,12,25,158))
        rounded(p,QRectF(40,202,241,209),16,"#192a44")
        headline,desc,action = {
            "ready":("Каскад","Заполняй ряды. Блоки упадут\nи могут собрать новый ряд.\nЗа цепочку — больше очков.","Начать   ·   Enter"),
            "pause":("Пауза","Продолжай с той же позиции\nили начни заново клавишей R.","Продолжить   ·   P"),
            "over":("Игра окончена",f"Очки   {self.game.score}\nРяды   {self.game.lines}    ·    Уровень   {self.game.level}","Ещё раз   ·   Enter")
        }[self.state]
        ink(p,46,217,229,36,headline,23,TEXT,700,CENTER)
        ink(p,43,252,235,75,desc,14,"#becee4",400,CENTER)
        rounded(p,self.action,11,MINT)
        ink(p,55,339,211,42,action,15,"#091322",700,CENTER)

