# -*- coding: utf-8 -*-
"""La X de cada parrafo del comentario: sale al pasar el raton y lo borra."""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
TMP = Path(os.environ.get("SCRATCH", RAIZ / "tests" / "_tmp")) / "borrar_parrafo"

import shutil

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

import driloboard as visor

shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True)
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"     # nunca la real
app = QApplication.instance() or QApplication([])

print("1. QUE LINEAS SE VAN")
tramo = visor.paragraph_span
assert tramo(["a", "b", "c"], 1) == (1, 2)
assert tramo(["a", "", "b", "", "c"], 2) == (2, 4)       # no quedan dos vacias
assert tramo(["a", "", "b"], 2) == (1, 3)                # ni una colgando
assert tramo(["a", "", "b"], 0) == (0, 2)

print("2. LA X")
(TMP / "clase").mkdir()
img = QImage(60, 40, QImage.Format.Format_RGB32)
img.fill(QColor("#336699"))
foto = str(TMP / "clase" / "a.png")
img.save(foto)
w = visor.MainWindow()
w.resize(1400, 850)
w.folders = [str(TMP / "clase")]
w.refresh_folders()
w.rescan()
w.show()
ed = w.note_editor
w.notes[foto] = {"comment": "uno\n\ndos\n\ntres"}
ed.load(foto)
app.processEvents()
closer = ed.closers[0]


def pasar(linea):
    b = ed.txt.document().findBlockByNumber(linea)
    y = ed.txt.blockBoundingGeometry(b).translated(ed.txt.contentOffset()).center().y()
    p = QPointF(30, y)
    app.sendEvent(ed.txt.viewport(), QMouseEvent(
        QEvent.Type.MouseMove, p, ed.txt.viewport().mapToGlobal(p),
        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


pasar(1)
assert closer.x.isHidden(), "una linea vacia no lleva X"
pasar(2)
assert not closer.x.isHidden() and closer.linea == 2
assert closer.x.geometry().right() < ed.txt.viewport().geometry().left(), "la X tapa el texto"
if os.environ.get("FOTO"):
    ed.grab().save(os.environ["FOTO"])
closer.x.click()
assert ed.txt.toPlainText() == "uno\n\ntres", repr(ed.txt.toPlainText())
assert w.notes[foto]["comment"] == "uno\n\ntres", "no se ha guardado al momento"
assert closer.x.isHidden()
w.undo()
assert w.notes[foto]["comment"] == "uno\n\ndos\n\ntres", "Ctrl+Z no lo trae"
ed.load(foto)
app.processEvents()
for esperado in ("dos\n\ntres", "tres", ""):
    pasar(0)
    closer.x.click()
    assert ed.txt.toPlainText() == esperado, repr(ed.txt.toPlainText())
assert not (w.notes.get(foto) or {}).get("comment")
w.close()
print("\nBORRAR PARRAFO OK")
