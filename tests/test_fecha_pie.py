# -*- coding: utf-8 -*-
"""El pie de la vista previa lleva la fecha y hora de modificacion del archivo."""
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "fecha_pie"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca.json"
visor.BANK_FILE = TMP / "frases.json"
visor.RUBRIC_FILE = TMP / "rubricas.json"
visor.UI_SCALE_FILE = TMP / "interfaz.json"
visor.CACHE_DIR = TMP / "cache"
visor.CACHE_DIR.mkdir(parents=True, exist_ok=True)

ruta = TMP / "Ana" / "e0.png"
ruta.parent.mkdir(parents=True)
im = QImage(64, 48, QImage.Format.Format_RGB32)
im.fill(QColor("#336699"))
assert im.save(str(ruta))
t = time.mktime((2026, 3, 7, 9, 5, 0, 0, 0, -1))
os.utime(ruta, (t, t))
p = visor.canon_path(str(ruta))

assert visor.file_date_text(p) == "07/03/2026  09:05", visor.file_date_text(p)
assert visor.file_date_text(str(TMP / "no_existe.png")) == ""
assert visor.file_date_text(str(TMP / ("Falta" + visor.EMPTY_EXT))) == ""

w = visor.MainWindow()
w.show()
w.add_folders([visor.canon_path(str(TMP / "Ana"))])
w.preview.show_path(p, immediate=True)
for _ in range(50):
    app.processEvents()
    if "07/03/2026" in w.preview.caption.text():
        break
    time.sleep(0.05)
texto = w.preview.caption.text()
assert "e0.png" in texto and "64 x 48" in texto and "07/03/2026  09:05" in texto, texto
assert texto.index("64 x 48") < texto.index("07/03/2026"), texto
print("   pie:", texto)
w._closing = True
w.close()
print("\nFECHA EN EL PIE OK")
sys.stdout.flush()
os._exit(0)
