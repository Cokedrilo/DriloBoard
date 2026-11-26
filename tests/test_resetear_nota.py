# -*- coding: utf-8 -*-
"""Boton y tecla (º) de resetear la nota: quita la nota del archivo, deja el
comentario y se deshace con Ctrl+Z."""
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "resetear_nota"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QImage, QKeySequence
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"

carpeta = TMP / "entregas"
carpeta.mkdir()
for i in range(2):
    im = QImage(80, 60, QImage.Format.Format_RGB32)
    im.fill(QColor("#336699"))
    assert im.save(str(carpeta / ("e%d.png" % i)))
p0 = visor.canon_path(str(carpeta / "e0.png"))

w = visor.MainWindow()
w.resize(1300, 850)
w.show()
app.processEvents()
w.add_folders([str(carpeta)])
app.processEvents()
ed = w.note_editor

print("1. EL ATAJO")
assert visor.SK.seq("grade_reset") == "º"
assert QKeySequence(visor.SK.seq("grade_reset"))[0].key() == Qt.Key.Key_masculine
print("   º por defecto, cambiable en Keyboard shortcuts")

print("\n2. EL BOTON")
assert not ed.b_reset.isEnabled(), "sin archivo, apagado"
w.view.setCurrentIndex(w.model.index(0))
app.processEvents()
assert ed.path == p0 and not ed.b_reset.isEnabled(), "sin nota, apagado"
ed.spn.setValue(7.5)
ed.txt.setPlainText("Buen trabajo.")
ed.commit()
assert w.notes[p0] == {"grade": 7.5, "comment": "Buen trabajo."}, w.notes[p0]
assert ed.b_reset.isEnabled() and "º" in ed.b_reset.toolTip()
ed.b_reset.click()
app.processEvents()
assert w.notes[p0] == {"comment": "Buen trabajo."}, w.notes[p0]
assert ed.spn.value() < 0 and ed.txt.toPlainText() == "Buen trabajo."
assert not ed.b_reset.isEnabled()
print("   quita la nota y deja el comentario")

print("\n3. UN PASO DE DESHACER")
w.undo()
app.processEvents()
assert w.notes[p0] == {"grade": 7.5, "comment": "Buen trabajo."}, w.notes[p0]
assert ed.spn.value() == 7.5 and ed.b_reset.isEnabled()
print("   Ctrl+Z devuelve la nota")

print("\n4. LA TECLA, DESDE LA VENTANA Y DESDE LA CAJA DE LA NOTA")
w.view.setFocus()
app.processEvents()
QTest.keyClick(w.view, Qt.Key.Key_masculine, Qt.KeyboardModifier.NoModifier, 0)
app.processEvents()
assert "grade" not in w.notes[p0], w.notes[p0]
w.undo()
app.processEvents()
assert w.notes[p0].get("grade") == 7.5
ed.focus_grade()
app.processEvents()
QTest.keyClick(ed.spn, Qt.Key.Key_masculine, Qt.KeyboardModifier.NoModifier, 0)
app.processEvents()
assert "grade" not in w.notes[p0], w.notes[p0]
assert "º" not in ed.spn.text()
w.undo()
app.processEvents()
print("   la tecla borra la nota, tambien con el cursor en la caja de la nota")

print("\n5. EN LA CAJA DEL COMENTARIO SE ESCRIBE")
ed.txt.setFocus()
ed.txt.moveCursor(ed.txt.textCursor().MoveOperation.End)
app.processEvents()
QTest.keyClicks(ed.txt, "º")
app.processEvents()
ed.commit()
assert ed.txt.toPlainText() == "Buen trabajo.º", ed.txt.toPlainText()
assert w.notes[p0].get("grade") == 7.5, "escribiendo no deberia borrar la nota"
print("   º en el comentario es una letra mas: la nota sigue")

print("\n6. SIN NOTA NO HACE NADA")
ed.b_reset.click()
app.processEvents()
pasos = len(w._undo)
w.reset_grade()
assert len(w._undo) == pasos and w.notes[p0].get("comment")
print("   sin nota, ni cambia ni gasta un paso de deshacer")

print("\n7. LA AYUDA LO NOMBRA")
assert "Reset the grade" in visor.help_html()
print("   sale en la ayuda")

w.close()
print("\nTODO OK")
