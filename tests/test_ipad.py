# -*- coding: utf-8 -*-
"""El iPad de pantalla del Mac (Sidecar): mandos grandes para el dedo, la palma
de la mano que no cuenta mientras trabaja el Pencil, el Pencil quieto como clic
derecho y los trazos que engordan con la presion."""
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "ipad"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import (QColor, QImage, QInputDevice, QMouseEvent, QPainter,
                           QPointingDevice, QTabletEvent, QWheelEvent)
from PySide6.QtWidgets import (QApplication, QComboBox, QPushButton, QSlider, QSpinBox,
                               QVBoxLayout, QWidget)

app = QApplication(sys.argv)
import driloboard as visor

# Las pruebas NUNCA tocan la biblioteca ni las preferencias reales.
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.UI_SCALE_FILE = TMP / "interfaz.json"
visor.forget_ipad_prefs()

T = QEvent.Type
B = Qt.MouseButton
RATON = QPointingDevice.primaryPointingDevice()
LAPIZ = QPointingDevice("lapiz de pruebas", 77, QInputDevice.DeviceType.Stylus,
                        QPointingDevice.PointerType.Pen,
                        QInputDevice.Capability.Position | QInputDevice.Capability.Pressure,
                        1, 1)


def pasos(n=3):
    for _ in range(n):
        app.processEvents()


def poner(**prefs):
    for k, v in prefs.items():
        assert visor.save_ipad_pref(k, v), (k, v)
    visor.ipad_input().refresh_all()
    pasos()


print("1. LAS PREFERENCIAS")
assert visor.ipad_prefs() == {"touch": "auto", "palm": "auto", "pressure": True, "hold": True}
visor.save_ui_scale(1.25)
assert visor.save_ipad_pref("palm", "pencil") and visor.save_ipad_pref("pressure", False)
assert not visor.save_ipad_pref("palm", "lo que sea") and not visor.save_ipad_pref("otra", 1)
visor.forget_ipad_prefs()
assert visor.ipad_prefs()["palm"] == "pencil" and visor.ipad_prefs()["pressure"] is False
assert visor.load_ui_scale() == 1.25, "guardar una preferencia no pierde el tamano"
visor.save_ui_scale(1.0)
visor.forget_ipad_prefs()
assert visor.ipad_prefs()["palm"] == "pencil", "ni guardar el tamano pierde las preferencias"
(TMP / "interfaz.json").write_text('{"touch": 7, "palm": "x", "hold": "si"}', encoding="utf-8")
visor.forget_ipad_prefs()
assert visor.ipad_prefs() == visor.IPAD_DEFAULTS, "lo que no vale se ignora"
(TMP / "interfaz.json").write_text("{ roto", encoding="utf-8")
visor.forget_ipad_prefs()
assert visor.ipad_prefs() == visor.IPAD_DEFAULTS and visor.load_ui_scale() == 1.0
(TMP / "interfaz.json").unlink()
visor.forget_ipad_prefs()
print("   se guardan junto al tamano de la interfaz, y un archivo raro no estorba")

print("2. TRAZOS CON PRESION")
recto = {"tipo": "trazo", "puntos": [[20, 50], [60, 50], [100, 50], [140, 50], [180, 50]],
         "color": "#ff0000", "grosor": 10, "presion": [0.0, 0.0, 0.5, 1.0, 1.0]}
assert visor.shape_pressure(recto) == recto["presion"]
assert visor.shape_pressure(dict(recto, presion=[0.5])) is None, "no casa con los puntos"
assert visor.shape_pressure(dict(recto, presion=[0, 0, "x", 1, 1])) is None
assert visor.shape_pressure(dict(recto, presion=[0, 0, 2, 1, 1])) is None
assert visor.shape_pressure(dict(recto, tipo="rotulador")) is None, "solo el lapiz"
assert visor.shape_pressure({"tipo": "trazo", "puntos": [[1, 1]]}) is None, "los de antes"
lo, hi = visor.PRESSURE_RANGE
assert abs(visor.pressure_width(10, 0.0) - 10 * lo) < 1e-6
assert abs(visor.pressure_width(10, 1.0) - 10 * hi) < 1e-6
assert lo < 1 < hi, "el grosor elegido queda en medio"


def pintar(forma, w=200, h=100):
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    visor.paint_shape(p, forma)
    p.end()
    return img


def alto_en(img, x):
    """Cuantos pixeles de esa columna estan pintados."""
    return sum(1 for y in range(img.height()) if img.pixelColor(x, y).green() < 128)


img = pintar(recto)
fino, gordo = alto_en(img, 30), alto_en(img, 170)
assert 2 <= fino <= 5 and 14 <= gordo <= 17, (fino, gordo)
assert fino < alto_en(img, 100) < gordo, "y en medio, a medias"
fijo = pintar({k: v for k, v in recto.items() if k != "presion"})
assert alto_en(fijo, 30) == alto_en(fijo, 170) == 10, "sin presion, el de siempre"
# un trazo que vuelve sobre si mismo no deja huecos donde se pisa
vuelta = {"tipo": "trazo", "color": "#ff0000", "grosor": 12, "presion": [0.6] * 5,
          "puntos": [[30, 50], [150, 50], [150, 56], [30, 56], [150, 50]]}
img = pintar(vuelta)
for x in range(40, 140, 7):
    assert img.pixelColor(x, 53).green() < 128, x
assert visor.pressure_outline(vuelta) is visor.pressure_outline(vuelta), "se guarda hecho"
# la caja cuenta con lo que engorda al apretar
assert visor.shape_box(recto).height() > visor.shape_box(
    {k: v for k, v in recto.items() if k != "presion"}).height()
# con borde blando y dentro de una imagen editada tambien sale de grosor variable
base = QImage(200, 100, QImage.Format.Format_RGB32)
base.fill(QColor("#ffffff"))
for extra in ({}, {"dureza": 40}, {"opacidad": 60}):
    capa = {"id": "a", "nombre": "Layer 1"}
    hecho = visor.draw_annotations(base, {"draw": [dict(recto, capa="a", **extra)],
                                          "capas": [capa]}, 200, 100)
    assert alto_en(hecho, 170) > alto_en(hecho, 30) + 4, extra
# las anotaciones de un video la conservan al leerse de la biblioteca
limpio = visor.clean_review_shape(recto)
assert limpio["presion"] == [0.0, 0.0, 0.5, 1.0, 1.0]
assert "presion" not in visor.clean_review_shape(dict(recto, presion=[1, 2]))
assert "presion" not in visor.clean_review_shape(dict(recto, tipo="flecha"))
medio = visor.scaled_edit({"draw": [recto]}, 0.5)["draw"][0]
assert medio["presion"] == recto["presion"] and medio["grosor"] == 5
print("   fino al apretar poco, gordo al apretar mucho, sin huecos y en todas las salidas")

print("3. MANDOS GRANDES")
f = visor.ipad_input()
assert f is visor.ipad_input()
reloj = [1000.0]
f.clock = lambda: reloj[0]
avisos = []
f.notice = avisos.append


class Ventana(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        self.boton = QPushButton("Pulsar")
        self.clics = 0
        self.boton.clicked.connect(lambda: setattr(self, "clics", self.clics + 1))
        self.otro = QPushButton("Con menu")
        self.otro.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.menus = 0
        self.otro_clics = 0
        self.otro.clicked.connect(lambda: setattr(self, "otro_clics", self.otro_clics + 1))
        self.otro.customContextMenuRequested.connect(
            lambda _p: setattr(self, "menus", self.menus + 1))
        self.barra = QSlider(Qt.Orientation.Horizontal)
        self.barra.setRange(0, 100)
        self.combo = QComboBox()
        self.combo.addItems(["uno", "dos", "tres"])
        self.numero = QSpinBox()
        self.propia = visor.BarSlider("Size", "%d px")
        self.asa = visor.GripBar(self.boton)
        for w in (self.boton, self.otro, self.barra, self.combo, self.numero, self.propia,
                  self.asa):
            lay.addWidget(w)
        self.resize(420, 420)


v = Ventana()
v.show()
pasos()
assert not visor.touch_on(v.boton), "en una pantalla normal, como siempre"
alto_normal = v.boton.sizeHint().height()
assert v.propia.height() == 26 and v.asa.height() == 9
poner(touch="on")
assert visor.touch_on(v.boton) and v.windowHandle().property("drilo_touch")
assert v.boton.sizeHint().height() >= 38 > alto_normal, v.boton.sizeHint()
assert v.combo.sizeHint().height() >= 36 and v.numero.sizeHint().height() >= 34
assert v.propia.height() == 36 and v.asa.height() == 18, "las piezas propias tambien"
poner(touch="off")
assert not visor.touch_on(v.boton) and v.boton.sizeHint().height() == alto_normal
assert v.propia.height() == 26 and v.styleSheet() == ""
poner(touch="auto")
assert not visor.touch_on(v.boton), "automatico: solo en el iPad, y aqui no hay"


class Pantalla:
    def __init__(self, nombre):
        self._n = nombre

    def name(self):
        return self._n

    def model(self):
        return ""

    def manufacturer(self):
        return ""


assert visor.is_ipad_screen(Pantalla("Sidecar Display"))
assert visor.is_ipad_screen(Pantalla("iPad de Jorge"))
assert not visor.is_ipad_screen(Pantalla("Color LCD")) and not visor.is_ipad_screen(None)
assert "No iPad" in visor.ipad_status_text()
print("   botones, listas y barras crecen solo donde toca, y vuelven a su sitio")


def raton(w, tipo, boton=B.LeftButton, botones=None, aparato=RATON, donde=None):
    local = w.mapTo(w.window(), donde if donde is not None else w.rect().center())
    g = w.window().mapToGlobal(local)
    if botones is None:
        botones = B.NoButton if tipo == T.MouseButtonRelease else boton
    ev = QMouseEvent(tipo, QPointF(local), QPointF(g), boton, botones,
                     Qt.KeyboardModifier.NoModifier, aparato)
    QCoreApplication.sendEvent(w.window().windowHandle(), ev)


def clic(w, aparato=RATON, boton=B.LeftButton):
    raton(w, T.MouseButtonPress, boton, aparato=aparato)
    raton(w, T.MouseButtonRelease, boton, aparato=aparato)
    pasos(1)


def tableta(w, tipo, presion=0.5):
    local = w.mapTo(w.window(), w.rect().center())
    g = w.window().mapToGlobal(local)
    abajo = tipo != T.TabletRelease and presion > 0
    ev = QTabletEvent(tipo, LAPIZ, QPointF(local), QPointF(g), presion, 0, 0, 0, 0, 0,
                      Qt.KeyboardModifier.NoModifier,
                      B.LeftButton if tipo != T.TabletMove else B.NoButton,
                      B.LeftButton if abajo else B.NoButton)
    QCoreApplication.sendEvent(w.window().windowHandle(), ev)


print("4. LA PALMA")
clic(v.boton)
assert v.clics == 1, "sin Pencil a la vista, un clic es un clic"
# el Pencil dibuja: lo que no viene de el es la palma
poner(touch="on", palm="auto")
tableta(v.boton, T.TabletPress)
assert f.pen_down and f.pen_active() and f.pen_screen is not None
antes = f.rejected
clic(v.boton)
assert v.clics == 1 and f.rejected == antes + 1, "con el Pencil apoyado no cuenta"
clic(v.otro, boton=B.RightButton)
assert v.menus == 0, "ni su clic derecho (macOS lo saca al mantener el dedo)"
rueda = QWheelEvent(QPointF(20, 20), QPointF(v.mapToGlobal(QPoint(20, 20))), QPoint(0, -30),
                    QPoint(0, -120), B.NoButton, Qt.KeyboardModifier.NoModifier,
                    Qt.ScrollPhase.ScrollUpdate, False)
assert f.eventFilter(v.windowHandle(), rueda), "ni desplaza la pagina"
# el propio Pencil si pulsa
clic(v.boton, aparato=LAPIZ)
assert v.clics == 2, "el Pencil pulsa lo que toca"
tableta(v.boton, T.TabletRelease, 0.0)
assert not f.pen_down
reloj[0] += 0.4
clic(v.boton)
assert v.clics == 2, "recien levantado, la palma sigue sin contar"
reloj[0] += 1.0
clic(v.boton)
assert v.clics == 3, "pasado un segundo, el dedo vuelve a valer"
assert not f.eventFilter(v.windowHandle(), rueda)
# un Pencil que ronda la pantalla (sin tocarla) tambien cuenta
ev = QEvent(T.TabletEnterProximity)
f.eventFilter(app, ev)
reloj[0] += 2.0
clic(v.boton)
assert v.clics == 3, "cerca de la pantalla: aguanta mas"
f.eventFilter(app, QEvent(T.TabletLeaveProximity))
reloj[0] += 1.5
clic(v.boton)
assert v.clics == 4
# un clic descartado no deja el boton a medias: soltar sin pulsar no hace nada raro
tableta(v.boton, T.TabletPress)
raton(v.boton, T.MouseButtonPress)
tableta(v.boton, T.TabletRelease, 0.0)
reloj[0] += 5
raton(v.boton, T.MouseButtonRelease)
assert v.clics == 4 and not f._blocked and not v.boton.isDown()
clic(v.boton)
assert v.clics == 5
# apagado: nada se descarta
poner(palm="off")
tableta(v.boton, T.TabletPress)
clic(v.boton)
assert v.clics == 6
tableta(v.boton, T.TabletRelease, 0.0)
reloj[0] += 5
# una tableta de dibujo en una pantalla normal no es un iPad: ahi no hay palma
poner(palm="auto", touch="auto")
tableta(v.boton, T.TabletPress)
clic(v.boton)
assert v.clics == 7, "sin iPad ni mandos grandes, el raton manda aunque haya lapiz"
tableta(v.boton, T.TabletRelease, 0.0)
reloj[0] += 5
print("   mientras trabaja el Pencil (y un segundo despues) lo demas no pulsa ni desplaza")

print("5. SOLO EL PENCIL")
poner(palm="pencil")
avisos.clear()
clic(v.boton)
assert v.clics == 7 and len(avisos) == 1 and "Pencil" in avisos[0], avisos
clic(v.boton)
assert v.clics == 7 and len(avisos) == 1, "el aviso no se repite a cada toque"
clic(v.boton, aparato=LAPIZ)
assert v.clics == 8
assert not f.eventFilter(v.windowHandle(), rueda), "los dedos siguen desplazando"
f.pen_screen = None
clic(v.boton)
assert v.clics == 9, "hasta que no se ha visto un Pencil, no se cierra el paso a nadie"
poner(palm="auto", touch="on")
print("   en la pantalla del Pencil solo pulsa el Pencil, y lo dice")

print("6. EL PENCIL QUIETO ES EL CLIC DERECHO")
tableta(v.otro, T.TabletPress)
raton(v.otro, T.MouseButtonPress, aparato=LAPIZ)
assert f._hold is not None and f._hold_timer.isActive()
f._hold_timer.stop()
f._hold_fire()
assert v.menus == 1, "sale su menu"
raton(v.otro, T.MouseButtonRelease, aparato=LAPIZ)
tableta(v.otro, T.TabletRelease, 0.0)
pasos()
assert v.otro_clics == 0 and not v.otro.isDown(), "y no cuenta como pulsado"
assert v.menus == 1 and not f._eat_release
# un toque normal del Pencil sigue siendo un clic
clic(v.otro, aparato=LAPIZ)
assert v.otro_clics == 1 and v.menus == 1 and f._hold is None
# si se mueve, no es mantener: es arrastrar
raton(v.otro, T.MouseButtonPress, aparato=LAPIZ)
raton(v.otro, T.MouseMove, B.NoButton, B.LeftButton, LAPIZ, donde=QPoint(60, 4))
assert f._hold is None
raton(v.otro, T.MouseButtonRelease, aparato=LAPIZ)
# sobre una barra, mantener es arrastrar despacio: no saca menu
raton(v.barra, T.MouseButtonPress, aparato=LAPIZ)
f._hold_timer.stop()
f._hold_fire()
assert not f._eat_release
raton(v.barra, T.MouseButtonRelease, aparato=LAPIZ)
# desactivado, o fuera del modo iPad, no hay espera
poner(hold=False)
raton(v.otro, T.MouseButtonPress, aparato=LAPIZ)
assert f._hold is None
raton(v.otro, T.MouseButtonRelease, aparato=LAPIZ)
poner(hold=True)
tableta(v.otro, T.TabletRelease, 0.0)
reloj[0] += 5
print("   mantenerlo abre el menu sin pulsar el boton; moverlo o levantarlo, no")

print("7. BARRAS Y RUEDAS CON EL DEDO")
v.barra.setValue(0)
raton(v.barra, T.MouseButtonPress, donde=QPoint(int(v.barra.width() * 0.75),
                                                 v.barra.height() // 2))
raton(v.barra, T.MouseButtonRelease, donde=QPoint(int(v.barra.width() * 0.75),
                                                   v.barra.height() // 2))
assert 65 <= v.barra.value() <= 85, v.barra.value()


def rueda_en(w, fase):
    c = w.rect().center()
    ev = QWheelEvent(QPointF(c), QPointF(w.mapToGlobal(c)), QPoint(0, -30), QPoint(0, -120),
                     B.NoButton, Qt.KeyboardModifier.NoModifier, fase, False)
    QCoreApplication.sendEvent(w, ev)


v.combo.setCurrentIndex(0)
v.propia.setValue(10)
rueda_en(v.combo, Qt.ScrollPhase.ScrollUpdate)
rueda_en(v.propia, Qt.ScrollPhase.ScrollUpdate)
assert v.combo.currentIndex() == 0 and v.propia.value() == 10, \
    "un dedo que desplaza no cambia lo que pisa"
poner(touch="off")
rueda_en(v.propia, Qt.ScrollPhase.ScrollUpdate)
assert v.propia.value() != 10, "fuera del modo iPad, la rueda de siempre"
print("   un toque lleva el mando a su sitio y arrastrar un dedo no cambia valores")

print("8. EL EDITOR: UN DEDO MUEVE, EL PENCIL DIBUJA CON PRESION")
lamina = QImage(800, 600, QImage.Format.Format_RGB32)
lamina.fill(QColor("#446"))
ruta = TMP / "lamina.png"
assert lamina.save(str(ruta))
poner(touch="on")
d = visor.EditorDialog(str(ruta), None)
d.resize(1000, 1000)      # alto de sobra: la letra de Windows es mas alta
d.show()
pasos(6)
assert visor.touch_on(d.view)
d.set_zoom(300)
pasos()
h, vv = d.view.horizontalScrollBar(), d.view.verticalScrollBar()
x0, y0, zoom0 = h.value(), vv.value(), d.sld_zoom.value()
rueda_en(d.view.viewport(), Qt.ScrollPhase.ScrollUpdate)
assert vv.value() > y0 and d.sld_zoom.value() == zoom0, "un dedo mueve la imagen"
c = d.view.viewport().rect().center()
ev = QWheelEvent(QPointF(c), QPointF(d.view.viewport().mapToGlobal(c)), QPoint(), QPoint(0, 120),
                 B.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
QCoreApplication.sendEvent(d.view.viewport(), ev)
assert d.sld_zoom.value() > zoom0, "la rueda de un raton sigue siendo el zoom"
d.set_zoom(100)
pasos()
assert d.view.pen_hold_ok()
d.set_tool("trazo")
assert not d.view.pen_hold_ok(), "dibujando, mantener el Pencil quieto es dibujar"
vp = d.view.viewport()
camino = [(QPoint(100 + 12 * i, 60 + 3 * i), min(1.0, 0.1 + 0.06 * i)) for i in range(16)]


def lapiz_en(tipo_tableta, tipo_raton, punto, presion):
    local = vp.mapTo(d, punto)
    g = d.mapToGlobal(local)
    abajo = tipo_tableta != T.TabletRelease
    QCoreApplication.sendEvent(d.windowHandle(), QTabletEvent(
        tipo_tableta, LAPIZ, QPointF(local), QPointF(g), presion, 0, 0, 0, 0, 0,
        Qt.KeyboardModifier.NoModifier, B.LeftButton if tipo_tableta != T.TabletMove
        else B.NoButton, B.LeftButton if abajo else B.NoButton))
    boton = B.NoButton if tipo_raton == T.MouseMove else B.LeftButton
    QCoreApplication.sendEvent(d.windowHandle(), QMouseEvent(
        tipo_raton, QPointF(local), QPointF(g), boton,
        B.LeftButton if abajo else B.NoButton, Qt.KeyboardModifier.NoModifier, LAPIZ))


d.view.smooth = 0
lapiz_en(T.TabletPress, T.MouseButtonPress, *camino[0])
assert visor.pen_pressure() is not None and d.view._presion is not None
for punto, presion in camino[1:]:
    lapiz_en(T.TabletMove, T.MouseMove, punto, presion)
assert d.view._preview is not None and d.view._contorno_n == len(camino)
lapiz_en(T.TabletRelease, T.MouseButtonRelease, camino[-1][0], 0.0)
pasos()
trazo = d.edit["draw"][-1]
assert trazo["tipo"] == "trazo" and len(trazo["presion"]) == len(trazo["puntos"]) >= 10
assert trazo["presion"][0] < 0.2 and max(trazo["presion"]) > 0.9, trazo["presion"]
assert visor.shape_pressure(trazo) is not None
# con el raton, el trazo de siempre (pasado el rato en que seria la palma)
reloj[0] += 5
assert vp.height() > 260 and vp.width() > 400, vp.size()
raton(vp, T.MouseButtonPress, donde=QPoint(120, 150))
raton(vp, T.MouseMove, B.NoButton, B.LeftButton, donde=QPoint(220, 170))
raton(vp, T.MouseButtonRelease, donde=QPoint(220, 170))
pasos()
assert "presion" not in d.edit["draw"][-1] and len(d.edit["draw"]) == 2
# y si no se quiere, el Pencil tambien pinta de grosor fijo
poner(pressure=False)
lapiz_en(T.TabletPress, T.MouseButtonPress, QPoint(150, 100), 0.3)
lapiz_en(T.TabletMove, T.MouseMove, QPoint(210, 110), 0.9)
lapiz_en(T.TabletRelease, T.MouseButtonRelease, QPoint(210, 110), 0.0)
pasos()
assert "presion" not in d.edit["draw"][-1] and len(d.edit["draw"]) == 3
poner(pressure=True)
# el trazo sale a la imagen final con su grosor variable
final = visor.apply_edit(QImage(str(ruta)), d.edit)
assert not final.isNull()
d._sig_inicial = visor.edit_signature(d.edit)   # sin cambios pendientes: cierra sin preguntar
d.close()
reloj[0] += 5
print("   la presion va punto a punto hasta la biblioteca; el raton pinta como siempre")

print("9. ANOTAR UN VIDEO CON PRESION")
capa = visor.ReviewOverlay()
capa.set_box(visor.QRectF(0, 0, 640, 360))
capa.set_tool("trazo")
capa.smooth = 0
hechos = []
capa.on_shape = hechos.append


class Ev:                                   # lo justo de un evento de raton de la escena
    def __init__(self, x, y):
        self._p = QPointF(x, y)

    def button(self):
        return B.LeftButton

    def pos(self):
        return self._p

    def modifiers(self):
        return Qt.KeyboardModifier.NoModifier

    def accept(self):
        pass

    def ignore(self):
        pass


f.mouse_from_pen, f.pressure = True, 0.2
capa.mousePressEvent(Ev(10, 10))
for i in range(1, 12):
    f.pressure = min(1.0, 0.2 + 0.08 * i)
    capa.mouseMoveEvent(Ev(10 + 14 * i, 10 + 5 * i))
capa.mouseReleaseEvent(Ev(170, 70))
assert len(hechos) == 1 and len(hechos[0]["presion"]) == len(hechos[0]["puntos"]) > 5
assert hechos[0]["presion"][0] == 0.2 and hechos[0]["presion"][-1] > 0.9
f.mouse_from_pen = False
capa.mousePressEvent(Ev(10, 100))
capa.mouseMoveEvent(Ev(120, 130))
capa.mouseReleaseEvent(Ev(120, 130))
assert len(hechos) == 2 and "presion" not in hechos[1]
print("   igual sobre el fotograma de un video")

print("10. LOS AJUSTES")
poner(touch="auto", palm="auto", hold=True, pressure=True)
w = visor.MainWindow()
w.resize(1376, 1000)
w.show()
pasos()
w.show_settings()
s = w._settings
pasos()
assert s.ipad_combos["touch"].currentData() == "auto"
assert s.ipad_combos["palm"].currentData() == "auto"
assert s.ipad_checks["pressure"].isChecked() and s.ipad_checks["hold"].isChecked()
assert "iPad" in s.lbl_ipad.text()
alto = w.b_settings.sizeHint().height()
w.set_ipad_pref("touch", "on")
pasos()
assert visor.touch_on(w.b_settings) and w.b_settings.sizeHint().height() > alto
assert s.ipad_combos["touch"].currentData() == "on" and visor.touch_on(s)
s.ipad_checks["pressure"].setChecked(False)
assert visor.ipad_prefs()["pressure"] is False
w.set_ipad_pref("palm", "pencil")
visor.forget_ipad_prefs()
assert visor.ipad_prefs() == {"touch": "on", "palm": "pencil", "pressure": False, "hold": True}
# cabe en la pantalla de un iPad Pro de 13" (1376 x 1032 puntos) con los mandos grandes
assert w.minimumSizeHint().width() <= 1376 and w.minimumSizeHint().height() <= 1000, \
    w.minimumSizeHint()
w.set_ipad_pref("touch", "auto")
pasos()
assert not visor.touch_on(w.b_settings) and w.b_settings.sizeHint().height() == alto
w.close()
print("    se cambian sin reiniciar y se recuerdan")

print("11. TRACKPAD DEL MAC: SCROLL SUAVE PARA ZOOM Y PINCHAR+ARRASTRAR PARA MOVER")
poner(touch="off")
sc = visor.QGraphicsScene(0, 0, 1600, 1200)
zv = visor.ZoomView(sc)
zv.setDragMode(visor.QGraphicsView.DragMode.ScrollHandDrag)
zv.resize(400, 300)
zv.show()
pasos(4)
assert not visor.touch_on(zv), "fuera del modo iPad"
zv.centerOn(800, 600)
pasos()
hz, vz = zv.horizontalScrollBar(), zv.verticalScrollBar()
assert hz.maximum() > 100 and vz.maximum() > 100
m0 = zv.transform().m11()
cz = zv.viewport().rect().center()
gz = zv.viewport().mapToGlobal(cz)

# inicio, fin, inercia al soltar y gesto lateral: no cambian el zoom
for fase, pix, ang in (
    (Qt.ScrollPhase.ScrollBegin, QPoint(0, 0), QPoint(0, 0)),
    (Qt.ScrollPhase.ScrollEnd, QPoint(0, 0), QPoint(0, 0)),
    (Qt.ScrollPhase.ScrollMomentum, QPoint(0, 40), QPoint(0, 160)),
    (Qt.ScrollPhase.ScrollUpdate, QPoint(-30, 0), QPoint(-120, 0)),
):
    QCoreApplication.sendEvent(zv.viewport(), QWheelEvent(
        QPointF(cz), QPointF(gz), pix, ang,
        B.NoButton, Qt.KeyboardModifier.NoModifier, fase, False))
assert abs(zv.transform().m11() - m0) < 1e-6, "inicio/fin/inercia/lateral no deben hacer zoom"

# scroll vertical suave en trackpad: proporcional a los pixeles (mucho mas suave que 1.15x/evento)
for _ in range(10):
    QCoreApplication.sendEvent(zv.viewport(), QWheelEvent(
        QPointF(cz), QPointF(gz), QPoint(0, 15), QPoint(0, 60),
        B.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False))
m1 = zv.transform().m11()
esperado = m0 * (2.0 ** (150.0 / visor.TRACKPAD_ZOOM_PX))
assert abs(m1 - esperado) < 1e-4, (m1, esperado)
assert m1 < m0 * 1.25, "150 px de gesto deben acercar con suavidad, no dispararse"

# pinchar y arrastrar con clic izquierdo mueve la imagen ampliada
zv.centerOn(800, 600)
pasos()
x0, y0 = hz.value(), vz.value()
p1, p2 = QPointF(200, 150), QPointF(140, 110)
vpz = zv.viewport()
QCoreApplication.sendEvent(vpz, QMouseEvent(
    T.MouseButtonPress, p1, QPointF(vpz.mapToGlobal(p1.toPoint())),
    B.LeftButton, B.LeftButton, Qt.KeyboardModifier.NoModifier))
QCoreApplication.sendEvent(vpz, QMouseEvent(
    T.MouseMove, p2, QPointF(vpz.mapToGlobal(p2.toPoint())),
    B.NoButton, B.LeftButton, Qt.KeyboardModifier.NoModifier))
QCoreApplication.sendEvent(vpz, QMouseEvent(
    T.MouseButtonRelease, p2, QPointF(vpz.mapToGlobal(p2.toPoint())),
    B.LeftButton, B.NoButton, Qt.KeyboardModifier.NoModifier))
assert hz.value() == x0 + 60 and vz.value() == y0 + 40, (hz.value() - x0, vz.value() - y0)

# rueda horizontal de raton (dy == 0): no hace zoom
QCoreApplication.sendEvent(zv.viewport(), QWheelEvent(
    QPointF(cz), QPointF(gz), QPoint(), QPoint(120, 0),
    B.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
assert abs(zv.transform().m11() - m1) < 1e-6, "rueda horizontal no debe alejar"

# rueda vertical de raton: sigue haciendo zoom de siempre (1.15x)
QCoreApplication.sendEvent(zv.viewport(), QWheelEvent(
    QPointF(cz), QPointF(gz), QPoint(), QPoint(0, 120),
    B.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
assert abs(zv.transform().m11() - m1 * 1.15) < 1e-4
zv.close()

# en el editor (CropView) fuera del modo iPad: pasos finos del trackpad se acumulan
# sin perderse por redondeo del deslizador entero
d2 = visor.EditorDialog(str(ruta), None)
d2.resize(900, 700)
d2.show()
pasos(6)
assert not visor.touch_on(d2.view)
d2.set_zoom(50)
d2.sld_zoom.setValue(50)
pasos()
ce = d2.view.viewport().rect().center()
ge = d2.view.viewport().mapToGlobal(ce)
for _ in range(15):
    QCoreApplication.sendEvent(d2.view.viewport(), QWheelEvent(
        QPointF(ce), QPointF(ge), QPoint(0, 10), QPoint(0, 40),
        B.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False))
assert d2.sld_zoom.value() > 55, d2.sld_zoom.value()
d2._sig_inicial = visor.edit_signature(d2.edit)
d2.close()
print("    scroll suave en trackpad sin inercia; pinchar y arrastrar mueve; raton igual")

v.close()
print("\nOK ipad")
