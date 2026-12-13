# -*- coding: utf-8 -*-
"""El tamano de los botones de las barras de video, GIF y sonido: un 20 % mas
grandes de entrada, y se cambia en Settings o con el tirador que hay sobre la
barra del video. Es una preferencia de este ordenador (interfaz.json)."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "barra_video"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
MUESTRA = APP / "tests" / "datos" / "muestra.webm"      # 3 s a 15 fps, 320 x 180

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolButton

app = QApplication(sys.argv)
import driloboard as visor


def letra(w) -> float:
    """El tamano de letra pedido, en px. No el que sale: una letra de mapa de
    bits (la de Windows sin pantalla) da el mismo a tamanos parecidos."""
    f = w.font()
    return f.pixelSize() if f.pixelSize() > 0 else f.pointSizeF() * w.logicalDpiY() / 72


def como_va(w):
    """Lo que hace falta para saber por que falla en otro sistema."""
    f, fi = w.font(), w.fontInfo()
    return dict(letra=letra(w), px=f.pixelSize(), pt=f.pointSizeF(), sale=fi.pixelSize(),
                familia=fi.family(), visible=w.isVisible(), hoja=w.styleSheet(),
                base=p._font_base, hoja_barra=p.video_row.styleSheet())


# Las pruebas NUNCA tocan la biblioteca real ni las preferencias de este ordenador.
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.UI_SCALE_FILE = TMP / "interfaz.json"
visor.forget_ipad_prefs()


def espera(cond, ms=8000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.003)
    return cond()


def guardado():
    return json.loads(visor.UI_SCALE_FILE.read_text(encoding="utf-8"))


print("1. LA PREFERENCIA")
assert visor.PLAYER_SCALE_DEFAULT == 1.2, "un 20 % mas grandes de entrada"
assert visor.load_player_scale() == 1.2, "sin archivo, el tamano de entrada"
for crudo, limpio in ((1.0, 1.0), (1.23, 1.25), (0.3, 1.0), (9, 2.5), ("1.4", 1.4),
                      ("grande", 1.2), (None, 1.2), (float("nan"), 1.2)):
    assert visor.clean_player_scale(crudo) == limpio, (crudo, visor.clean_player_scale(crudo))
visor.UI_SCALE_FILE.write_text(json.dumps({"scale": 1.1, "touch": "off"}))
assert visor.save_player_scale(1.6) and visor.load_player_scale() == 1.6
assert guardado() == {"scale": 1.1, "touch": "off", "player_buttons": 1.6}, \
    "no pisa el tamano de la interfaz ni lo del iPad"
visor.save_ui_scale(1.0)
assert visor.load_player_scale() == 1.6, "y lo demas no lo pisa a el"
visor.UI_SCALE_FILE.write_text(json.dumps({"player_buttons": "roto"}))
assert visor.load_player_scale() == 1.2
visor.UI_SCALE_FILE.unlink()
print("   de 100 % a 250 %, de 5 en 5; va en interfaz.json junto a lo demas")

print("2. LOS ICONOS, A CUALQUIER TAMANO")
assert visor.tool_icon("play").availableSizes()[0].width() == 20, "los demas, como siempre"
grande = visor.tool_icon("play", escala=2.4).availableSizes()[0]
assert (grande.width(), grande.height()) == (48, 48)
for nombre in ("play", "pause", "loop", "onion", "mark_a", "key_add", "volume"):
    img = visor.tool_icon(nombre, escala=3).pixmap(60, 60).toImage()
    pintados = [(x, y) for x in range(0, 60, 2) for y in range(0, 60, 2)
                if img.pixelColor(x, y).alpha() > 40]
    assert pintados, nombre
    assert max(x for x, _y in pintados) > 34 and max(y for _x, y in pintados) > 34, \
        "%s: el dibujo crece con el icono, no se queda en una esquina" % nombre
print("   el mismo dibujo, mas grande")

if not visor.HAS_VIDEO:
    print("sin QtMultimedia: no hay barra de video que probar")
    print("\nBARRA DE VIDEO OK (sin modulo de video)")
    sys.exit(0)

print("3. UN 20 % MAS GRANDES DE ENTRADA")
carpeta = TMP / "clase"
carpeta.mkdir()
video = carpeta / "gesto.webm"
shutil.copy(MUESTRA, video)
w = visor.MainWindow()
w.resize(1300, 900)
w.show()
w.add_folders([str(carpeta)])
w.chk_videos.setChecked(True)
w.chk_preview.setChecked(True)
w.view.setCurrentIndex(w.model.index(0))
p = w.preview
assert espera(lambda: p.showing_video and p.player.duration() > 0)
base = p._icon_base
assert base >= 12 and visor.PreviewPane.player_scale == 1.2
botones = p.video_row.findChildren(QToolButton)
assert len(botones) >= 14 and p.b_play in botones and p.b_annotate in botones
for b in botones + p.gif_bar.findChildren(QToolButton) + p.audio_bar.findChildren(QToolButton):
    assert b.iconSize().width() == round(base * 1.2), (b.toolTip(), b.iconSize())
assert p.b_gif_play.iconSize().width() == p.b_au_play.iconSize().width() == round(base * 1.2), \
    "las barras del GIF y del sonido, igual"
assert max(s.width() for s in p.b_play.icon().availableSizes()) >= round(base * 1.2) * 2, \
    "el icono se dibuja a su tamano (y al doble, para Retina): no se estira uno pequeno"
alto_120, letra_120 = p.b_play.height(), letra(p.lbl_time)
al_120 = como_va(p.lbl_time)
ancho_vol = p.sld_vol.width()
print("   icono de %d px (antes %d), boton de %d px" % (round(base * 1.2), base, alto_120))

print("4. SE CAMBIA EN SETTINGS, AL MOMENTO Y EN TODOS LOS VISORES")
w.show_settings()
s = w._settings
assert s.cmb_player.currentData() == 1.2 and "default" in s.cmb_player.currentText()
assert [s.cmb_player.itemData(i) for i in range(s.cmb_player.count())] == list(visor.PLAYER_SCALES)
s.cmb_player.setCurrentIndex(s.cmb_player.findData(1.0))
s.cmb_player.activated.emit(s.cmb_player.currentIndex())
app.processEvents()
assert visor.PreviewPane.player_scale == 1.0 and guardado()["player_buttons"] == 1.0
assert p.b_play.iconSize().width() == base and p.video_row.styleSheet() == "", \
    "al 100 % queda como estaba antes"
assert espera(lambda: p.b_play.height() < alto_120), "los botones encogen sin reiniciar"
alto_100 = p.b_play.height()
# Windows sin pantalla (la maquina de GitHub) no tiene ninguna letra: QFontInfo
# da -1 y familia vacia, asi que alli no hay tamanos de letra que comparar
hay_letras = p._font_base > 0
# al 100 % no lleva hoja: la letra de siempre, la que sirve de base al 120 %
assert not hay_letras or p.lbl_time.fontInfo().pixelSize() == p._font_base < letra_120, \
    (p.lbl_time.fontInfo().pixelSize(), p._font_base, letra_120)
assert p.sld_vol.width() < ancho_vol, (p.sld_vol.width(), ancho_vol)
w.set_player_size(2.0)
app.processEvents()
assert p.b_play.iconSize().width() == base * 2 and guardado()["player_buttons"] == 2.0
assert espera(lambda: p.b_play.height() >= alto_100 + base - 2), (p.b_play.height(), alto_100)

if hay_letras:
    # esperando: la hoja de la barra puede tardar un ciclo en llegar a cada rotulo
    assert espera(lambda: letra(p.lbl_time) > letra_120), \
        ("los rotulos crecen con los botones", al_120, como_va(p.lbl_time))
    assert espera(lambda: letra(p.lbl_key) == letra(p.lbl_time)), \
        ("tambien los que van en negrita", como_va(p.lbl_key), como_va(p.lbl_time))
    assert espera(lambda: letra(p.b_annotate) == letra(p.lbl_time)), \
        (como_va(p.b_annotate), como_va(p.lbl_time))
assert s.cmb_player.currentData() == 2.0, "Settings sigue lo que hay"
for _b, n, op in p._onion_ui:
    assert n.height() == 48 and n.width() == 148 and op.width() == 184, (n.size(), op.size())
visor.apply_theme("light" if visor._theme == "dark" else "dark")
app.processEvents()
assert max(sz.width() for sz in p.b_play.icon().availableSizes()) >= base * 4, \
    "al cambiar de tema el icono sigue siendo el grande"
visor.apply_theme("dark" if visor._theme == "light" else "light")
p.toggle_play()
app.processEvents()
assert max(sz.width() for sz in p.b_play.icon().availableSizes()) >= base * 4, \
    "y al pasar de play a pausa"
p.toggle_play()
grande = visor.ImageViewer(w.model.paths(), 0, w)
grande.show()
app.processEvents()
assert grande.pane.b_play.iconSize().width() == base * 2, "la ventana grande nace con ese tamano"
w.set_player_size(1.4)
app.processEvents()
assert grande.pane.b_play.iconSize().width() == p.b_play.iconSize().width() == round(base * 1.4)
grande.close()
app.processEvents()
print("   100 %%: %d px de alto; 200 %%: icono de %d px" % (alto_100, base * 2))

print("5. EL TIRADOR DE ENCIMA DE LA BARRA")
t = p.bar_grip
assert t.isVisible() and t.arriba and t.height() == 9
assert p.video_bar.layout().indexOf(t) == 0, "encima de la barra de tiempo"
w.set_player_size(1.2)
app.processEvents()
def coge():
    """Coge el tirador; devuelve donde, en la pantalla (el tirador se mueve con la barra)."""
    origen = t.mapToGlobal(t.rect().center())
    QTest.mousePress(t, Qt.MouseButton.LeftButton, pos=t.rect().center())
    return origen


def lleva(origen, dy, soltar=False):
    QTest.mouseMove(t, t.mapFromGlobal(origen + QPoint(0, dy)))
    app.processEvents()
    if soltar:
        QTest.mouseRelease(t, Qt.MouseButton.LeftButton,
                           pos=t.mapFromGlobal(origen + QPoint(0, dy)))
        app.processEvents()


o = coge()
lleva(o, -base)                                             # subirlo un icono: +100 %
assert visor.PreviewPane.player_scale == 2.2, visor.PreviewPane.player_scale
assert p.b_play.iconSize().width() == round(base * 2.2), "cambia mientras se arrastra"
assert guardado()["player_buttons"] == 1.2, "no se guarda hasta soltar"
lleva(o, -base // 2, soltar=True)
assert visor.PreviewPane.player_scale == 1.7 and guardado()["player_buttons"] == 1.7, \
    visor.PreviewPane.player_scale
assert s.cmb_player.currentData() == 1.7 and s.cmb_player.count() == len(visor.PLAYER_SCALES) + 1, \
    "un tamano que no esta en la lista sale en Settings igual"
o = coge()
lleva(o, 400, soltar=True)                                  # hacia abajo: mas pequenos, con tope
assert visor.PreviewPane.player_scale == 1.0 == guardado()["player_buttons"]
o = coge()
lleva(o, -3000, soltar=True)
assert visor.PreviewPane.player_scale == 2.5, "y por arriba, tambien"
QTest.mouseDClick(t, Qt.MouseButton.LeftButton, pos=t.rect().center())
app.processEvents()
assert visor.PreviewPane.player_scale == 1.2 == guardado()["player_buttons"], \
    "doble clic: el tamano de siempre"
assert s.cmb_player.currentData() == 1.2 and s.cmb_player.count() == len(visor.PLAYER_SCALES)
print("   subirlo agranda, bajarlo achica, doble clic vuelve al 120 %")

print("6. EN EL IPAD LAS BARRAS DE NUMERO NO BAJAN DE SU ALTO TACTIL")
n = p._onion_ui[0][1]
n.touch_changed(True)
assert n.height() == 36, n.height()
n.touch_changed(False)
assert n.height() == n.alto == round(24 * 1.2), "y al salir vuelven al de la barra"
otra = visor.BarSlider("Size")
otra.touch_changed(True)
assert otra.height() == 36
otra.touch_changed(False)
assert otra.height() == 26, "las demas barras, como siempre"
w.set_ipad_pref("touch", "on")
assert espera(lambda: visor.touch_on(p))
w.set_player_size(1.0)
app.processEvents()
assert n.height() == 36 and n.alto == 24
w.set_ipad_pref("touch", "auto")
assert espera(lambda: not visor.touch_on(p))
w.set_player_size(1.2)

print("7. SE RECUERDA AL VOLVER A ABRIR")
w.set_player_size(1.6)
w.close()
w2 = visor.MainWindow()
assert visor.PreviewPane.player_scale == 1.6
assert w2.preview.b_play.iconSize().width() == round(w2.preview._icon_base * 1.6)
visor.UI_SCALE_FILE.unlink()
w2.close()
w3 = visor.MainWindow()
assert visor.PreviewPane.player_scale == 1.2, "sin archivo, otra vez el 120 %"
w3.close()
print("\nBARRA DE VIDEO OK")
