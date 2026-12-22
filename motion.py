"""Procedural Identra card and window backgrounds, driven by separate clocks."""
from dataclasses import dataclass, replace
from math import cos, sin, tau
from random import Random
from time import monotonic

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, QVariantAnimation, QEasingCurve
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient, QPixmap
from PyQt6.QtWidgets import QWidget

from theme import DESIGNS, mix, theme, readable


def companion(accent):
    """Analogous hue for automatic two-color mode."""
    h, s, v, _ = QColor(accent).getHsvF()
    return QColor.fromHsvF((h+.125) % 1., min(1.,s*1.12), v).name()


def palette_pair(values, layer, custom=None):
    first = values["accent"]
    second = values["secondary"] or companion(first)
    if custom is None:
        custom = values.get(layer+"_custom", False)
    if custom:
        return (values.get(layer+"_first") or first, values.get(layer+"_second") or second)
    return first, second


def rgba(value, alpha):
    c = QColor(value)
    c.setAlphaF(max(0.,min(1.,alpha)))
    return c


@dataclass(frozen=True)
class Surface:
    first: str
    second: str
    strength: float
    weights: tuple
    alarm: float

    @classmethod
    def from_settings(cls, values, denied=False, layer="card"):
        first, second = palette_pair(values, layer)
        if not values.get(layer+"_custom"):
            first, second = readable(first, "#081227", 4), readable(second, "#081227", 3.2)
        return cls(first, second,
                   values["strength"]/100, tuple(float(i == values["design"]) for i in range(len(DESIGNS))),
                   float(denied))

    def towards(self, other, t):
        if t >= 1:
            return other
        return Surface(mix(self.first,other.first,t),mix(self.second,other.second,t),
                       self.strength+(other.strength-self.strength)*t,
                       tuple(a+(b-a)*t for a,b in zip(self.weights,other.weights)),
                       self.alarm+(other.alarm-self.alarm)*t)


def glow(p, x, y, r, tone, power):
    gradient = QRadialGradient(x, y, r)
    gradient.setColorAt(0, rgba(tone,power))
    gradient.setColorAt(.5, rgba(tone,power*.42))
    gradient.setColorAt(1, rgba(tone,0))
    p.fillRect(QRectF(x-r,y-r,2*r,2*r), gradient)


def waves(p, w, h, first, second, phase):
    """Two flexible ribbons. Each strand has a slightly different phase and tension."""
    glow(p, w*.85, h*(.51+.16*cos(phase)), w*.42, first, .32)
    glow(p, w*.72, h*(.67+.12*sin(phase)), w*.34, second, .48)
    light = mix(first, "#ffffff", .42)
    for layer in (1, 0):
        brush = QLinearGradient(w*.18,0,w,h*.36)
        brush.setColorAt(0, rgba(first,0))
        brush.setColorAt(.33, rgba(second,.21))
        brush.setColorAt(.65, QColor(second if layer else first))
        brush.setColorAt(.83, QColor(first if layer else light))
        brush.setColorAt(1, QColor(first if layer else second))
        pen = QPen(QBrush(brush), 1.05)
        count = 13 if layer else 21
        for i in range(count):
            u = i/(count-1)
            t = phase + u*1.68 + layer*2.7
            y0 = h * (.70+.12*cos(t)+.38*u)
            y1 = h * (.55+.17*sin(t*.94)+.21*u+.07*layer)
            y2 = h * (.22+.19*sin(t*1.12)+.41*u+.14*layer)
            y3 = h * (.27+.17*cos(t)+.43*u)
            x1 = w*(.63+.04*sin(t))
            x2 = w*(.885+.035*cos(t))
            # Mirrored control handles give the joins a continuous tangent.
            dy1, dy2 = h*(.18+.15*cos(t)), h*(.16+.17*sin(t))
            path = QPainterPath(QPointF(w*.19,y0))
            path.cubicTo(w*.38,y0-h*(.39+.32*sin(t)),x1-w*.115,y1+dy1,x1,y1)
            path.cubicTo(x1+w*.115,y1-dy1,x2-w*.08,y2-dy2,x2,y2)
            path.cubicTo(x2+w*.08,y2+dy2,w*1.01,y3,w*1.12,y3)
            p.save()
            p.setOpacity(p.opacity()*(.32 if layer else .67+.30*cos(t+u)))
            p.strokePath(path,pen)
            p.restore()


def signal(p, w, h, first, second, phase):
    p.translate(w-min(89,w*.205),h*.49)
    k = min(1., w/435, h/180)
    p.scale(k,k)
    glow(p,0,0,135,second,.66)
    glow(p,0,0,58,first,.36+.17*sin(phase*2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for r in (35,45,68,84,110):
        p.setPen(QPen(rgba(first,.68 if r == 35 else .32),1.1))
        p.drawEllipse(QPointF(),r,r)
    wave = (phase*.31) % 1
    r = 34+wave*90
    p.setPen(QPen(rgba(first,.48*sin(wave*3.14159)),1.6))
    p.drawEllipse(QPointF(),r,r)
    p.save()
    p.rotate(phase*21)
    for i in range(60):
        p.setPen(QPen(rgba(first,.8 if i%5==0 else .44),1.3))
        p.drawLine(0,51,0,58 if i%5==0 else 54)
        p.rotate(6)
    p.setPen(QPen(QColor(mix(first,"#fff",.5)),2.4,cap=Qt.PenCapStyle.RoundCap))
    for a in range(15,360,90):
        p.drawArc(QRectF(-45,-45,90,90),a*16,31*16)
    p.restore()
    p.setPen(QPen(QColor("#eef6ff"),3,cap=Qt.PenCapStyle.RoundCap))
    for i in range(4):
        r = 5+i*7
        p.drawArc(QRectF(-9-r,-r,2*r,2*r),-39*16,78*16)


def gradient(p,w,h,first,second,phase):
    glow(p,w*(.79+.16*sin(.7*phase)),h*(.27+.29*cos(phase)),w*.55,first,.93)
    glow(p,w*(.87+.10*cos(phase)),h*(.84+.19*sin(phase)),w*.4,second,.97)


def terrain(p,w,h,first,second,phase):
    glow(p,.83*w,.58*h,w*.4,second,.41)
    points = []
    for z in range(15):
        row = []
        for i in range(27):
            x = i/26
            d = z/14
            y = .4+.65*d+.19*cos(11*x+phase+d*3)+.085*sin(18*x-d*4-phase*.6)
            row.append(QPointF(w*(.12+x*1.04+(x-.64)*d*.45),h*y))
        points.append(row)
    for family in (points,zip(*points)):
        for row in family:
            path = QPainterPath(row[0])
            for point in row[1:]:
                path.lineTo(point)
            grad = QLinearGradient(.39*w,0,w,0)
            grad.setColorAt(0,rgba(first,0))
            grad.setColorAt(.6,rgba(first,.72))
            grad.setColorAt(1,rgba(second,.94))
            p.strokePath(path,QPen(QBrush(grad),.95))


def stars():
    rng = Random(23)
    return [(rng.uniform(.45,1.08), rng.uniform(-.06,1.1), rng.uniform(0,tau)) for _ in range(42)]


STARS = stars()


def constellation(p,w,h,first,second,phase,reach=60):
    glow(p,.84*w,.39*h,w*.37,second,.55)
    light = mix(first,"#fff",.6)
    limit = reach*reach
    points = [QPointF(x*w+13*cos(phase*.55+a),y*h+11*sin(phase*.9+a*2)) for x,y,a in STARS]
    for i,point in enumerate(points):
        alpha = min(1,max(0,(point.x()/w-.45)*3.2))
        for other in points[:i]:
            dist = (point.x()-other.x())**2+(point.y()-other.y())**2
            if dist < limit:
                p.setPen(QPen(rgba(first,alpha*.67*(1-dist/limit)),.9))
                p.drawLine(point,other)
        r = 1.65+.78*cos(phase*1.6+i)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rgba(light,alpha))
        p.drawEllipse(point,r,r)


PATTERNS = (signal,waves,gradient,terrain,constellation)


def draw_surface(p, w, h, style, phase, radius):
    p.save()
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(.5,.5,w-1,h-1),radius,radius)
    p.setClipPath(clip,Qt.ClipOperation.IntersectClip)
    first, second = style.first, style.second
    base = mix("#0d1529","#431527",style.alarm)
    grad = QLinearGradient(0,0,w,h)
    grad.setColorAt(0,QColor(mix(base,first,.13)))
    grad.setColorAt(.63,QColor(mix(base,second,.20)))
    grad.setColorAt(1,QColor(mix(base,first,.28)))
    p.fillPath(clip,grad)
    for pattern, amount in zip(PATTERNS,style.weights):
        if amount < .001:
            continue
        p.save()
        p.setOpacity(amount*style.strength)
        p.translate(w*.22*(1-amount),0)
        pattern(p,w,h,first,second,phase)
        p.restore()
    cover = QLinearGradient(w*.25,0,w*.84,0)
    cover.setColorAt(0,rgba(base,.52))
    cover.setColorAt(.42,rgba(base,.42))
    cover.setColorAt(1,rgba(base,0))
    p.fillPath(clip,cover)
    p.setPen(QPen(rgba(first,.41),1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(clip)
    p.restore()


class AnimatedSurface(QWidget):
    """Interpolate from the current frame, even when a selection interrupts a transition."""
    layer = "card"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.denied_state = False
        self.source = self.target = Surface.from_settings(theme.values, layer=self.layer)
        self.phase = .7
        self.start = self.last_tick = monotonic()
        self.duration = 0
        self.clock = QTimer(self,interval=33)
        self.clock.setTimerType(Qt.TimerType.PreciseTimer)
        self.clock.timeout.connect(self.advance)

    def settings(self):
        return theme.values

    def rate(self):
        return (.36,.79,1.52)[theme.values["speed"]] if theme.values["motion"] == 2 else 0

    def sample(self, now):
        if not self.duration:
            return self.target
        x = max(0,min(1,(now-self.start)/self.duration))
        return self.source.towards(self.target,x*x*(3-2*x))

    def restyle(self, denied=None):
        if denied is not None:
            self.denied_state = denied
        values = self.settings()
        style = Surface.from_settings(values,self.denied_state,self.layer)
        now = monotonic()
        if not values["motion"] or not self.isVisible():
            self.duration = 0
            self.source = self.target = style
        elif style != self.target and replace(self.target,strength=style.strength) == style:
            self.source = replace(self.source,strength=style.strength)
            self.target = style
        elif style != self.target:
            self.source = self.sample(now)
            self.target = style
            self.start = now
            self.duration = (.82,.55,.34)[values["speed"]]
        self.schedule()
        self.update()

    def schedule(self):
        continuous = self.rate() > 0 and self.target.strength > 0
        if self.isVisible() and not self.window().isMinimized() and (self.duration or continuous):
            if not self.clock.isActive():
                self.last_tick = monotonic()
                self.clock.start()
        else:
            self.clock.stop()

    def advance(self):
        now = monotonic()
        self.phase += min(.1,now-self.last_tick)*self.rate()
        self.last_tick = now
        if now-self.start >= self.duration:
            self.duration = 0
        self.schedule()
        self.update()

    def showEvent(self,event):
        super().showEvent(event)
        self.restyle()

    def hideEvent(self,event):
        self.clock.stop()
        self.duration = 0
        super().hideEvent(event)

    def paint_background(self,p):
        surface = self.sample(monotonic())
        draw_surface(p,self.width(),self.height(),surface,self.phase,theme.radius)
        return surface.weights[0]


def landscape(p, width, height, style, phase):
    """Spread each card motif across the window, including the left navigation."""
    first, second = style.first, style.second
    for i, amount in enumerate(style.weights):
        if amount < .001:
            continue
        p.save()
        p.setOpacity(amount)
        if i == 0:
            p.setOpacity(amount*.68)
            size = max(width, height)*.0035
            p.translate(width*.61, height*.48)
            p.scale(size,size)
            p.translate(-371,-90)
            signal(p,460,184,first,second,phase)
        elif i == 1:
            p.translate(-width*.73,-height*.18)
            waves(p,width*1.72,height*1.22,first,second,phase)
        elif i == 2:
            glow(p,width*(.26+.26*sin(phase)),height*(.35+.32*cos(phase*.6)),width*.67,first,.93)
            glow(p,width*(.76+.2*cos(phase)),height*(.6+.3*sin(phase)),width*.6,second,.9)
        elif i == 3:
            p.translate(-width*.88,-height*.26)
            terrain(p,width*1.88,height*1.27,first,second,phase)
        else:
            for n in range(2):
                p.save()
                p.translate(width*(.5*n-.48), 0)
                constellation(p,width*.97,height,first if n else second,second if n else first,phase+n,
                              reach=width*.154)
                p.restore()
        p.restore()


class WindowBackground(AnimatedSurface):
    """A single non-interactive layer behind the rail, page and tables."""
    layer = "wallpaper"
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.clock.setInterval(40)
        self.frame = None
        self.lower()
        self.hide()

    def settings(self):
        v = theme.values
        # 0 tracks the card. Other indices refer to explicit wallpaper choices.
        index = v["wallpaper_pattern"]
        return v | {"design": index-1 if index else v["design"],
                    "motion": 2 if self.rate() else 0, "speed": 1, "strength": 100}

    def rate(self):
        return theme.values["wallpaper_speed"]*.0079 if theme.show_wallpaper else 0

    def configure(self):
        self.frame = None
        if not theme.show_wallpaper:
            self.hide()
            self.clock.stop()
            return
        self.setGeometry(self.parentWidget().rect())
        self.restyle()
        self.show()
        self.lower()

    def resizeEvent(self, event):
        self.frame = None
        super().resizeEvent(event)

    def advance(self):
        self.frame = None
        super().advance()

    def render_frame(self):
        # Bound the cost of the blur and line work on high-DPI or maximized windows.
        factor = min(1., 1024/max(1,self.width()), 720/max(1,self.height()))
        w,h = max(1,round(self.width()*factor)),max(1,round(self.height()*factor))
        frame = QPixmap(w,h)
        canvas = theme.colors["canvas"]
        frame.fill(QColor(canvas))
        style = self.sample(monotonic())
        if not theme.dark and not theme.values["wallpaper_custom"]:
            style = replace(style,first=readable(style.first,canvas,3),second=readable(style.second,canvas,3))
        p = QPainter(frame)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        glow(p,w*(.22+.15*sin(self.phase)), h*.66, w*.57,style.second,.30)
        glow(p,w*(.78+.12*cos(self.phase)), h*.18, w*.59,style.first,.33)
        landscape(p,w,h,style,self.phase)
        # Keep the header legible and attenuate the whole composition uniformly.
        veil = QLinearGradient(0,0,0,h*.36)
        opacity = 1-theme.values["transparency"]/100
        veil.setColorAt(0,rgba(canvas,1-.23*opacity))
        veil.setColorAt(1,rgba(canvas,1-.87*opacity))
        p.fillRect(frame.rect(),veil)
        p.end()
        return frame

    def paintEvent(self,event):
        if self.frame is None:
            self.frame = self.render_frame()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(self.rect(),self.frame)


class PageTransition(QWidget):
    """A mouse-transparent layer fades away the previous view after navigation."""
    def __init__(self, parent):
        super().__init__(parent)
        self.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.fade = QVariantAnimation(self)
        self.fade.setStartValue(1.)
        self.fade.setEndValue(0.)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.valueChanged.connect(self.update_opacity)
        self.fade.finished.connect(self.clear)
        self.image = None

    def clear(self):
        self.fade.stop()
        self.image = None
        self.hide()

    def begin(self, widget):
        self.clear()
        if theme.values["motion"] and widget.isVisible() and not widget.window().isMinimized():
            self.image = widget.grab()
            self.setGeometry(widget.geometry())
            self.opacity = 1.
            self.show()
            self.raise_()
            self.fade.setDuration((380,265,185)[theme.values["speed"]])
            self.fade.start()

    def update_opacity(self,value):
        self.opacity = value
        self.update()

    def paintEvent(self,event):
        if self.image is not None:
            p = QPainter(self)
            p.setOpacity(self.opacity)
            p.drawPixmap(0,0,self.image)

