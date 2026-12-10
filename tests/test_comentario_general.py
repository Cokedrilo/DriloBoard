# -*- coding: utf-8 -*-
"""Comentario general de cada alumno: va a su carpeta, no a un archivo. Se
escribe en la misma caja que el del archivo: una pestana elige cual se ve. Si
eliges solo la carpeta (sin archivo), se abre sola la pestana general."""
import json
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "comentario_general"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QColor
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"

img = QImage(40, 30, QImage.Format.Format_RGB32)
img.fill(QColor("#336699"))
clase = TMP / "Clase"
rutas = {}
for alumno in ("Ana", "Luis"):
    (clase / alumno / "semana1").mkdir(parents=True)
    rutas[alumno] = []
    for k in range(2):
        p = clase / alumno / ("e%d.png" % k)
        img.save(str(p))
        rutas[alumno].append(visor.canon_path(str(p)))
    img.save(str(clase / alumno / "semana1" / "x.png"))
ana, luis = (visor.canon_path(str(clase / a)) for a in ("Ana", "Luis"))

win = visor.MainWindow()
win.show()
win.chk_recursive.setChecked(True)
win.add_folders([str(clase)])
app.processEvents()
ed = win.note_editor
win.chk_preview.setChecked(True)
app.processEvents()
caja = win.preview.notes_box


def elige_carpeta(f):
    win.view.setCurrentIndex(win.model.index(-1, 0))        # ningun archivo
    for it in win.folder_tree.all_items():
        it.setSelected(it.data(0, Qt.ItemDataRole.UserRole) == f)
    app.processEvents()
    win.view.setCurrentIndex(win.model.index(-1, 0))
    win.sync_note_panel()
    app.processEvents()


print("1. SOLO LA CARPETA: SE ABRE LA PESTANA GENERAL")
assert ed.tabs.count() == 2 and ed.tabs.tabText(0) == "File"
assert ed.stack.indexOf(ed.txt) == 0 and ed.stack.indexOf(ed.gen) == 1, "una sola caja"
elige_carpeta(ana)
assert ed.path is None and not ed.txt.isEnabled()
assert ed.gen_folder == ana and ed.gen.isEnabled(), ed.gen_folder
assert ed.tabs.tabText(1) == "General \u00b7 Ana", ed.tabs.tabText(1)
assert ed.tabs.currentIndex() == 1 and ed.stack.currentWidget() is ed.gen
assert ed.gen.isVisible() and not ed.txt.isVisible(), "se ve una caja, no las dos"
assert ed.active_box() is ed.gen, "sin archivo, el banco y el parrafo van a la general"
assert ed.tabs.tabIcon(1).isNull(), "vacia: sin punto"
ed.gen.setPlainText("Buen trabajo en general")
ed.commit()
assert win.folder_comments == {ana: "Buen trabajo en general"}
assert win.notes == {}, "no toca la nota de ningun archivo"
assert not ed.tabs.tabIcon(1).isNull() and ed.tabs.tabIcon(0).isNull(), \
    "el punto dice que pestana tiene algo escrito"
print("   guardado en la carpeta de Ana")

print("2. UNA SUBCARPETA ES DEL MISMO ALUMNO")
elige_carpeta(visor.canon_path(str(clase / "Ana" / "semana1")))
assert ed.gen_folder == ana and ed.gen.toPlainText() == "Buen trabajo en general"
elige_carpeta(luis)
assert ed.gen_folder == luis and ed.gen.toPlainText() == ""
print("   cambiar de carpeta cambia de alumno")

print("3. CON UN ARCHIVO: DOS PESTANAS, CADA UNA LO SUYO")
win.refresh_images()
fila = win.model.paths().index(rutas["Ana"][0]) if rutas["Ana"][0] in win.model.paths() else None
elige_carpeta(ana)
fila = win.model.paths().index(rutas["Ana"][0])
win.view.setCurrentIndex(win.model.index(fila, 0))
win.sync_note_panel()
app.processEvents()
assert ed.path == rutas["Ana"][0] and ed.txt.isEnabled()
assert ed.gen_folder == ana and ed.gen.toPlainText() == "Buen trabajo en general"
assert ed.tabs.currentIndex() == 0 and ed.txt.isVisible() and not ed.gen.isVisible(), \
    "al elegir un archivo vuelve sola a su pestana"
assert ed.active_box() is ed.txt
assert not ed.tabs.tabIcon(1).isNull(), "desde la del archivo se ve que hay comentario general"
ed.txt.setPlainText("Falta peso")
ed.commit()
assert win.notes[rutas["Ana"][0]]["comment"] == "Falta peso"
assert win.folder_comments[ana] == "Buen trabajo en general"
if caja is not None:
    caja.load(rutas["Ana"][1])
    assert caja.gen_folder == ana and caja.gen.toPlainText() == "Buen trabajo en general", \
        "la barra de la vista previa ensena el mismo general"

print("4. EL BANCO ESCRIBE EN LA PESTANA QUE SE VE")
alto = ed.stack.height()
QTest.mouseClick(ed.tabs, Qt.MouseButton.LeftButton, pos=ed.tabs.tabRect(1).center())
app.processEvents()
assert ed.tabs.currentIndex() == 1 and ed.gen.isVisible() and not ed.txt.isVisible()
assert ed.stack.height() == alto == ed.gen.height(), "la caja no cambia de tamano"
assert ed.active_box() is ed.gen and win.active_note_editor() is ed
ed.gen.moveCursor(visor.QTextCursor.MoveOperation.End)
assert ed.insert_text("Sigue asi.")
assert ed.gen.toPlainText() == "Buen trabajo en general Sigue asi.\n", repr(ed.gen.toPlainText())
assert ed.txt.toPlainText() == "Falta peso"
ed.commit()
assert win.folder_comments[ana] == "Buen trabajo en general Sigue asi."
if caja is not None:
    assert caja.gen.toPlainText() == "Buen trabajo en general Sigue asi.", "los demas se enteran"

print("4b. LA PESTANA ELEGIDA A MANO SE QUEDA; LOS BOTONES VAN CON ELLA")
otro = win.model.paths().index(rutas["Ana"][1])
win.view.setCurrentIndex(win.model.index(otro, 0))
win.sync_note_panel()
app.processEvents()
assert ed.path == rutas["Ana"][1] and ed.tabs.currentIndex() == 1, \
    "al pasar a otro archivo sigue en la general"
assert ed.b_translate.isEnabled() and ed.b_rewrite.isEnabled(), "traducir y redactar, sobre la general"
assert ed.b_clear.isEnabled() and "general" in ed.b_clear.toolTip()
assert ed.b_copy_gen.isVisible() and not ed.b_copy.isVisible()
ed.b_para.click()
assert ed.gen.toPlainText() == "Buen trabajo en general Sigue asi.\n", \
    "el parrafo va a la caja que se ve"
ed.gen.setPlainText("Buen trabajo en general Sigue asi.")
ed.show_general(False)
assert ed.tabs.currentIndex() == 0 and ed.txt.isVisible() and ed.active_box() is ed.txt
assert not ed.b_translate.isEnabled() and "file" in ed.b_clear.toolTip(), \
    "el archivo no tiene comentario: nada que traducir"
ed.show_general()
ed.clear()
assert ana not in win.folder_comments and ed.gen.toPlainText() == "", "Clear quita la general"
assert win.notes[rutas["Ana"][0]]["comment"] == "Falta peso", "y no toca el archivo"
assert ed.tabs.tabIcon(1).isNull()
win.undo()
app.processEvents()
assert win.folder_comments[ana] == "Buen trabajo en general Sigue asi."
ed.show_general(False)
win.view.setCurrentIndex(win.model.index(fila, 0))
win.sync_note_panel()
app.processEvents()
ed.clear()
assert rutas["Ana"][0] not in win.notes and win.folder_comments[ana], "Clear del archivo, solo el"
win.undo()
app.processEvents()
assert win.notes[rutas["Ana"][0]]["comment"] == "Falta peso"

print("4c. TRADUCIR ESCRIBE EN LA CAJA DESDE LA QUE SE PIDIO")
ed.show_general()
ed._translating = (ed.gen, ana, ed.gen.toPlainText(), None)
ed.show_general(False)
ed._translated("Good work overall. Keep it up.")
assert ed.gen.toPlainText() == "Good work overall. Keep it up." and ed.txt.toPlainText() == "Falta peso"
ed._rewriting = (ed.txt, rutas["Ana"][0], "Falta peso", None)
ed._rewritten("Al movimiento le falta peso.")
assert ed.txt.toPlainText() == "Al movimiento le falta peso."
ed._rewriting = (ed.gen, luis, ed.gen.toPlainText(), None)
ed._rewritten("No es de este alumno")
assert ed.gen.toPlainText() == "Good work overall. Keep it up.", "de otro alumno: se descarta"
ed.gen.setPlainText("Buen trabajo en general Sigue asi.")
ed.txt.setPlainText("Falta peso")
ed.commit()

print("4d. EL PUNTO CAMBIA CON EL TEMA; EL ALTO ES DE LAS DOS")
clave = ed.tabs.tabIcon(1).cacheKey()
visor.apply_theme("light" if visor._theme == "dark" else "dark")
app.processEvents()
assert not ed.tabs.tabIcon(1).isNull() and ed.tabs.tabIcon(1).cacheKey() != clave
visor.apply_theme("dark" if visor._theme == "light" else "light")
win.set_note_height(False, 240, guardar=False)
assert ed.txt.maximumHeight() == ed.gen.maximumHeight() == ed.stack.maximumHeight() == 240
win.set_note_height(False, -1, guardar=False)
assert ed.stack.maximumHeight() == visor.NOTE_HEIGHTS[False]

print("4e. EN MODO CIEGO LA PESTANA NO DICE DE QUIEN ES")
for e in [ed] + ([caja] if caja is not None else []):
    assert e.tabs.tabText(1) == "General \u00b7 Ana", e.tabs.tabText(1)
win.set_blind(True)
app.processEvents()
for e in [ed] + ([caja] if caja is not None else []):
    assert e.tabs.tabText(1) == "General", e.tabs.tabText(1)
    assert "Ana" not in e.tabs.tabToolTip(1) and "Ana" not in e.gen.placeholderText()
    assert "Ana" not in e.lbl_file.text()
elige_carpeta(luis)                         # al cambiar de alumno, tampoco
assert ed.gen_folder == luis and ed.tabs.tabText(1) == "General"
assert "Luis" not in ed.tabs.tabToolTip(1) and "Luis" not in ed.gen.placeholderText()
elige_carpeta(ana)
win.view.setCurrentIndex(win.model.index(fila, 0))
win.sync_note_panel()
app.processEvents()
assert ed.tabs.tabText(1) == "General"
win.set_blind(False)
app.processEvents()
assert ed.tabs.tabText(1) == "General \u00b7 Ana" and "Ana" in ed.tabs.tabToolTip(1)
ed.show_general(False)

ed.touch_changed(True)                      # en el iPad, el boton de copiar crece
assert ed.b_copy.width() == ed.b_copy_gen.width() == 34
ed.touch_changed(False)
assert ed.b_copy.width() == ed.b_copy_gen.width() == visor.CORNER_BUTTON

print("5. DESHACER Y GUARDAR")
win.store_folder_comment(ana, "Buen trabajo en general")
app.processEvents()
assert win.folder_comments[ana] == "Buen trabajo en general"
win.save_state()
datos = json.loads(visor.STATE_FILE.read_text())
assert datos["folder_comments"] == {ana: "Buen trabajo en general"}
ed.gen.clear()
ed.commit()
assert ana not in win.folder_comments, "vacio: se borra"
win.undo()
app.processEvents()
win.save_state()

win2 = visor.MainWindow()
assert win2.folder_comments == {ana: "Buen trabajo en general"}, win2.folder_comments
win2.close()

print("6. CON VARIAS CARPETAS ELEGIDAS NO HAY ALUMNO")
win.view.setCurrentIndex(win.model.index(-1, 0))
for it in win.folder_tree.all_items():
    it.setSelected(it.data(0, Qt.ItemDataRole.UserRole) in (ana, luis))
app.processEvents()
win.view.setCurrentIndex(win.model.index(-1, 0))
win.sync_note_panel()
assert ed.gen_folder is None and not ed.gen.isEnabled()
assert ed.tabs.tabText(1) == "General" and not ed.b_clear.isEnabled()
win.close()
print("\nCOMENTARIO GENERAL OK")
