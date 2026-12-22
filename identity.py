"""Single vector source for Identra's mark, title bar and exported icons."""
from functools import lru_cache
from pathlib import Path
import struct

from PyQt6.QtCore import QByteArray, QBuffer, QIODevice, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from theme import color, mix


def mark_svg(primary="#54adff", secondary="#9572ff", tile=False, small=False):
    base = '<rect width="64" height="64" rx="15" fill="#0c1425"/>' if tile else ""
    transform = 'translate(6 6) scale(.8125)' if tile else ''
    # Keep a wider negative space between the strokes at taskbar sizes.
    outline = ('M10 39V28a22 22 0 0 1 44 0V47' if small else
               'M7 36v-7a25 25 0 0 1 50 0v7')
    inner = '' if small else '<path d="M19.5 49V29a12.5 12.5 0 0 1 25 0v21"/>'
    stroke = 10 if small else 7
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 64 64">
<title>Identra</title>
<defs><linearGradient id="signal" gradientUnits="userSpaceOnUse" x1="13" y1="8" x2="46" y2="56">
<stop stop-color="{primary}"/><stop offset="1" stop-color="{secondary}"/>
</linearGradient></defs>
{base}
<g transform="{transform}">
<g transform="translate(4 0) skewX(-7)" fill="none" stroke="url(#signal)" stroke-width="{stroke}" stroke-linecap="round">
<path d="{outline}"/>{inner}
<path d="M32 43v14" stroke-width="{stroke+1}"/>
<circle cx="32" cy="29" r="{stroke*.62}" fill="{primary}" stroke="none"/>
</g></g></svg>"""


@lru_cache(maxsize=48)
def raster(primary, secondary, size, tile=False):
    pixmap = QPixmap(size,size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(mark_svg(primary,secondary,tile,size<=24).encode()).render(painter)
    painter.end()
    return pixmap


def logo():
    first = color("accent")
    result = raster(first, mix(first, "#8463ff", .55), 84)
    result = result.copy()
    result.setDevicePixelRatio(2)
    return result


def app_icon():
    icon = QIcon()
    for size in (16,24,32,48,64,128,256):
        icon.addPixmap(raster("#54adff","#9572ff",size,True))
    return icon


def export_brand():
    folder = Path(__file__).with_name("assets")
    folder.mkdir(exist_ok=True)
    (folder/"identra.svg").write_text(mark_svg(), encoding="utf-8")
    (folder/"identra-mono.svg").write_text(mark_svg("#171e32","#171e32"), encoding="utf-8")
    if not raster("#54adff","#9572ff",512).save(str(folder/"identra.png")):
        raise OSError("Logo export failed")
    sizes = [16,24,32,48,64,128,256]
    header = struct.pack("<HHH", 0,1,len(sizes))
    content = bytearray()
    for size in sizes:
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not raster("#54adff","#9572ff",size,True).save(buffer,"PNG"):
            raise OSError("Icon export failed")
        header += struct.pack("<BBBBHHII",size%256,size%256,0,0,1,32,len(data),6+16*len(sizes)+len(content))
        content.extend(bytes(data))
    (folder/"identra.ico").write_bytes(header+content)


if __name__ == "__main__":
    import os
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtGui import QGuiApplication
    app = QGuiApplication([])
    export_brand()

