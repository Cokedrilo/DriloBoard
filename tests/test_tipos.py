# -*- coding: utf-8 -*-
"""Images, Videos y Sounds arriba a la izquierda, cada casilla con cuantos hay,
y en la lista de carpetas cuantos archivos de cada tipo tiene cada una."""
import math
import os
import shutil
import struct
import sys
import wave
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "tipos"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem, QWidgetAction

app = QApplication(sys.argv)
import driloboard as visor

# Las pruebas NUNCA tocan la biblioteca real: se les da su propio archivo.
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.UI_SCALE_FILE = TMP / "interfaz.json"
MUESTRA = APP / "tests" / "datos" / "muestra.webm"


def imagen(ruta):
    im = QImage(80, 60, QImage.Format.Format_RGB32)
    im.fill(QColor("#336699"))
    assert im.save(str(ruta))


def sonido(ruta):
    with wave.open(str(ruta), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(8000)
        f.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(i * 0.3)))
                               for i in range(2000)))


# una clase: Ana (3 imagenes, 2 videos), Luis (2 imagenes, 1 sonido), Marta (1 video)
clase = TMP / "clase"
for alumno, nimg, nvid, nson in (("Ana", 3, 2, 0), ("Luis", 2, 0, 1), ("Marta", 0, 1, 0)):
    d = clase / alumno
    d.mkdir(parents=True)
    for k in range(nimg):
        imagen(d / ("lamina_%d.png" % k))
    for k in range(nvid):
        shutil.copy(MUESTRA, d / ("clip_%d.webm" % k))
    for k in range(nson):
        sonido(d / ("voz_%d.wav" % k))
(clase / "Ana" / "notas.txt").write_text("no cuenta")
(clase / ".oculta").mkdir()
imagen(clase / ".oculta" / "no.png")

print("1. DE QUE TIPO ES CADA ARCHIVO, Y EL RECUENTO AL LEER LA CARPETA")
assert [visor.media_kind(p) for p in ("a.PNG", "a.gif", "b.mp4", "c.wav", "d.missing")] == [
    "image", "image", "video", "sound", "empty"]
tipos = {"image": {".png"}, "video": {".webm"}, "sound": {".wav"}}
arbol = visor.build_tree(str(clase), {".png"}, tipos)
assert arbol["total"] == 5 and arbol["own"] == 0
# los tipos se cuentan todos, se busquen o no; lo oculto y lo que no es medio, no
assert arbol["kinds"] == {"image": 5, "video": 3, "sound": 1}, arbol["kinds"]
assert arbol["kinds_own"] == {"image": 0, "video": 0, "sound": 0}
hijos = {k["name"]: k for k in arbol["children"]}
assert sorted(hijos) == ["Ana", "Luis"], "Marta solo tiene un video: sin Videos no sale"
assert hijos["Ana"]["kinds"] == {"image": 3, "video": 2, "sound": 0}
assert "kinds" not in visor.build_tree(str(clase), {".png"})["children"][0] \
    or visor.build_tree(str(clase), {".png"})["kinds"] == {}, "sin tipos, como siempre"
vacia = visor.build_tree(str(TMP / "no_existe"), {".png"}, tipos)
assert vacia["total"] == 0 and vacia["kinds"] == {"image": 0, "video": 0, "sound": 0}
print("   ok")

w = visor.MainWindow()
w.resize(1300, 800)
w.show()
w.chk_recursive.setChecked(True)
w.add_folders([str(clase)])
app.processEvents()
tree = w.folder_tree
raiz = tree.topLevelItem(0)
fila = lambda it: it.data(0, visor.KINDS_ROLE)
# el arbol se rehace al cambiar lo que se lista: se busca cada vez
hijo = lambda nombre: [it for it in tree.all_items() if it.text(0) == nombre][0]

print("2. LAS CASILLAS, ARRIBA A LA IZQUIERDA Y FUERA DE FILTERS")
panel = [a for a in w.b_filters.menu().actions()
         if isinstance(a, QWidgetAction)][0].defaultWidget()
casillas = (w.chk_images, w.chk_videos, w.chk_sounds)
for c in casillas:
    assert not panel.isAncestorOf(c) and w.kind_box.isAncestorOf(c) and c.isVisible()
    assert not c.icon().isNull() and c.text().isdigit(), c.text()
# a la izquierda del todo, antes del rotulo y del tamano
xs = [c.mapTo(w, c.rect().topLeft()).x() for c in casillas]
assert xs == sorted(xs) and xs[-1] < w.lbl_count.mapTo(w, w.lbl_count.rect().topLeft()).x() \
    < w.size_box.mapTo(w, w.size_box.rect().topLeft()).x()
assert "FILE TYPES" not in [l.text() for l in panel.findChildren(visor.QLabel)]
print("   ok")

if not visor.HAS_VIDEO:
    print("TIPOS OK (sin modulo de video)")
    sys.exit(0)

print("3. CADA CASILLA DICE CUANTOS HAY")
textos = lambda: tuple(c.text() for c in casillas)
assert (w.show_images, w.show_videos, w.show_sounds) == (True, False, False)
# marcada: los que se ven; sin marcar: los que hay en lo elegido y saldrian
assert textos() == ("5", "3", "1"), textos()
assert w.count_text() == "5 images" and w.lbl_count.text() == ""
assert "not listed" in w.chk_videos.toolTip() and "in view" in w.chk_images.toolTip()
w.chk_videos.setChecked(True)
app.processEvents()
assert textos() == ("5", "3", "1") and w.count_text() == "5 images  ·  3 videos"
assert w.model.rowCount() == 8
assert "in view" in w.chk_videos.toolTip()
# con una alumna elegida, lo suyo
raiz = tree.topLevelItem(0)
tree.clearSelection()
hijo("Ana").setSelected(True)
app.processEvents()
assert textos() == ("3", "2", "0"), textos()
w.chk_images.setChecked(False)
app.processEvents()
ana = [it for it in tree.all_items() if it.text(0) == "Ana"][0]
assert ana.isSelected() and textos() == ("3", "2", "0"), textos()
assert w.model.rowCount() == 2 and w.count_text() == "2 videos"
w.chk_images.setChecked(True)
tree.clearSelection()
app.processEvents()
assert textos() == ("5", "3", "1")
# el boton Filters ya no cuenta los tipos
assert w.b_filters.text().strip() == "Filters"
w.chk_images.setChecked(False)
assert w.b_filters.text().strip() == "Filters"
w.chk_images.setChecked(True)
app.processEvents()
print("   ok")

print("4. EN LA LISTA DE CARPETAS, CADA TIPO CON SU ICONO Y SU NUMERO")
raiz = tree.topLevelItem(0)
assert raiz.text(0) == "clase", raiz.text(0)          # el nombre, sin (N)
assert fila(raiz) == [("image", 5, True), ("video", 3, True), ("sound", 1, False)], fila(raiz)
assert fila(hijo("Ana")) == [("image", 3, True), ("video", 2, True)]
assert fila(hijo("Luis")) == [("image", 2, True), ("sound", 1, False)]
assert fila(hijo("Marta")) == [("video", 1, True)]
assert w.folder_count(raiz.data(0, visor.NODE_ROLE)) == 8
assert "3 images" in hijo("Ana").toolTip(0) and "2 videos" in hijo("Ana").toolTip(0)
assert "1 sound (not listed)" in hijo("Luis").toolTip(0), hijo("Luis").toolTip(0)
# sin Videos: se sigue diciendo que los hay, apagados
w.chk_videos.setChecked(False)
app.processEvents()
raiz = tree.topLevelItem(0)
assert fila(raiz) == [("image", 5, True), ("video", 3, False), ("sound", 1, False)]
assert fila(hijo("Ana")) == [("image", 3, True), ("video", 2, False)]
assert w.folder_count(hijo("Ana").data(0, visor.NODE_ROLE)) == 3
# sin subcarpetas, solo lo propio de cada carpeta
w.chk_recursive.setChecked(False)
app.processEvents()
assert fila(tree.topLevelItem(0)) == [], fila(tree.topLevelItem(0))
w.chk_recursive.setChecked(True)
app.processEvents()
raiz = tree.topLevelItem(0)

# la fila se pinta: el nombre y, despues, los iconos (mas ancha que el nombre solo)
delegado = tree.itemDelegate()
assert isinstance(delegado, visor.FolderDelegate)
opcion = QStyleOptionViewItem()
opcion.initFrom(tree)
indice = tree.indexFromItem(hijo("Ana"))
solo = QStyleOptionViewItem(opcion)
con = delegado.sizeHint(opcion, indice).width()
hijo("Ana").setData(0, visor.KINDS_ROLE, [])
sin = delegado.sizeHint(solo, indice).width()
w.update_folder_labels()
assert con > sin + 30, (con, sin)
assert not visor.kind_pixmap("video", 12).isNull() and visor.kind_pixmap("video", 12).width() == 24
lienzo = QImage(400, 30, QImage.Format.Format_ARGB32)
lienzo.fill(QColor(0, 0, 0, 0))
p = QPainter(lienzo)
opcion.rect = lienzo.rect()
delegado.paint(p, opcion, indice)
p.end()
pintado = sum(1 for x in range(0, 400, 2) for y in range(0, 30, 2) if lienzo.pixelColor(x, y).alpha())
assert pintado > 40, pintado
print("   ok")

print("5. LOS VACIOS Y LOS QUITADOS CUENTAN")
ruta_ana = hijo("Ana").data(0, Qt.ItemDataRole.UserRole)
vacio = w.add_empty_file(ruta_ana, "Entrega 4", select=False)
app.processEvents()
assert vacio and ("empty", 1, True) in fila(hijo("Ana")), fila(hijo("Ana"))
assert ("empty", 1, True) in fila(tree.topLevelItem(0))
assert "1 not submitted" in hijo("Ana").toolTip(0)
assert w.lbl_count.text() == "1 empty" and w.count_text() == "5 images  ·  1 empty"
una = [p for p in w.model.paths() if p.endswith("lamina_0.png") and os.sep + "Ana" + os.sep in p][0]
w.remove_selected([una])
app.processEvents()
assert fila(hijo("Ana"))[0] == ("image", 2, True), fila(hijo("Ana"))
assert fila(tree.topLevelItem(0))[0] == ("image", 4, True)
assert w.chk_images.text() == "4"
w.undo()
app.processEvents()
assert fila(hijo("Ana"))[0] == ("image", 3, True) and w.chk_images.text() == "5"
print("   ok")

print("6. ESCONDER UNA CASILLA EN SETTINGS: SU CUENTA PASA AL ROTULO")
assert ("images", "Images") in dict(visor.UI_PARTS)["Above the thumbnails"]
w.set_ui_part("images", False)
app.processEvents()
assert not w.chk_images.isVisible() and w.chk_videos.isVisible()
assert w.lbl_count.text().startswith("5 images"), w.lbl_count.text()
w.set_ui_part("images", True)
app.processEvents()
assert w.chk_images.isVisible() and w.lbl_count.text() == "1 empty"
print("   ok")

print("7. LA VENTANA ESTRECHA: LA CABECERA SE PARTE Y NO OBLIGA A ENSANCHARLA")
w.resize(2000, 800)                 # ancha de sobra tambien con la letra de Windows
app.processEvents()
assert not w.header_row.partida()
w.resize(w.minimumSizeHint().width(), 700)
app.processEvents()
assert w.header_row.partida()
assert all(c.isVisible() and c.width() >= c.sizeHint().width() for c in casillas)
w.resize(2000, 800)
app.processEvents()
assert not w.header_row.partida()
print("   ok")

print("8. SE RECUERDA, Y LAS CASILLAS SIGUEN AL ESTADO")
w.chk_sounds.setChecked(True)
w.save_state()
w.close()
w2 = visor.MainWindow()
w2.show()
app.processEvents()
assert (w2.show_images, w2.show_videos, w2.show_sounds) == (True, False, True)
assert (w2.chk_images.text(), w2.chk_videos.text(), w2.chk_sounds.text()) == ("5", "3", "1")
assert w2.count_text().startswith("5 images  ·  1 sound")
w2.close()
print("   ok")

print("\nTIPOS OK")
sys.stdout.flush()
os._exit(0)
