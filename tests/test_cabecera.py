# -*- coding: utf-8 -*-
"""La interfaz al estilo de un programa de montaje: el desplegable Filters con
las casillas, la cabecera del visor (Fit, 100 %, - y +), el boton que ensena u
oculta los comentarios de los fotogramas, y la nota que solo se escribe en la
columna derecha."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "cabecera"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
MUESTRA = APP / "tests" / "datos" / "muestra.webm"      # 3 s a 15 fps, 320 x 180

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QWidgetAction

app = QApplication(sys.argv)
import driloboard as visor

# Las pruebas NUNCA tocan la biblioteca real: se les da su propio archivo.
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"


def espera(cond, ms=8000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.003)
    return cond()


carpeta = TMP / "entrega"
carpeta.mkdir()
im = QImage(1600, 900, QImage.Format.Format_RGB32)
im.fill(QColor("#2980b9"))
im.save(str(carpeta / "foto.png"))
if visor.HAS_VIDEO:
    shutil.copy(MUESTRA, carpeta / "clip.webm")

w = visor.MainWindow()
w.resize(1400, 900)
w.show()
w.add_folders([str(carpeta)])
p = w.preview

print("1. LAS CASILLAS, DENTRO DEL DESPLEGABLE FILTERS")
menu = w.b_filters.menu()
panel = [a for a in menu.actions() if isinstance(a, QWidgetAction)][0].defaultWidget()
for c in (w.chk_preview, w.chk_unassigned, w.chk_removed,
          w.chk_autoplay, w.chk_names, w.chk_blind, w.chk_notes, w.chk_time):
    assert panel.isAncestorOf(c), c.text()
# Images, Videos y Sounds no: van arriba a la izquierda, a la vista
for c in (w.chk_images, w.chk_videos, w.chk_sounds):
    assert not panel.isAncestorOf(c) and w.header_row.isAncestorOf(c) and c.isVisible()
assert w.b_filters.text().strip() == "Filters"
w.chk_unassigned.setChecked(True)
assert w.b_filters.text().strip() == "Filters (1)", w.b_filters.text()
w.chk_unassigned.setChecked(False)
assert w.b_filters.text().strip() == "Filters"
print("   todas dentro; el boton cuenta los filtros que quitan archivos")

print("2. SIN BARRA DE NOTA BAJO LA VISTA PREVIA")
w.chk_preview.setChecked(True)
w.view.setCurrentIndex(w.model.index(0))
assert espera(lambda: p.loaded_path is not None)
assert p.notes_box is None and not p.b_notes.isVisible()
ed = w.note_editor
lay = ed.layout()
# las pestanas (archivo / general) sobre su caja, y los botones justo debajo
orden = [lay.itemAt(i) for i in range(lay.count())]


def lleva(it, w):
    return it.layout() is not None and any(it.layout().itemAt(j).widget() is w
                                           for j in range(it.layout().count()))


pos_caja = [i for i, it in enumerate(orden) if lleva(it, ed.stack)][0]
assert lleva(orden[pos_caja], ed.tabs) and ed.stack.indexOf(ed.txt) == 0 \
    and ed.stack.indexOf(ed.gen) == 1, "una sola caja para los dos comentarios"
botones = [i for i, it in enumerate(orden) if lleva(it, ed.b_bank)][0]
assert pos_caja < botones, (pos_caja, botones)
print("   la nota se escribe en la columna derecha, con sus botones bajo la caja")

print("3. ZOOM EN LA CABECERA DEL VISOR")
assert p.header.isVisible() and p.b_fit.isVisible() and p.b_actual.isVisible()
assert p.b_zoom_in.isVisible() and p.b_zoom_out.isVisible()
p.fit()
ajuste = p.zoom_pct()
assert 0 < ajuste < 100, ajuste
p.b_actual.click()
assert abs(p.zoom_pct() - 100) < 0.5, p.zoom_pct()
assert p.lbl_zoom.text() == "100 %"
p.b_zoom_in.click()
assert abs(p.zoom_pct() - 125) < 0.5, p.zoom_pct()
p.b_zoom_out.click()
p.b_zoom_out.click()
assert abs(p.zoom_pct() - 80) < 0.5, p.zoom_pct()
for _ in range(60):
    p.zoom_step(-1)
assert p.zoom_pct() >= visor.PreviewPane.ZOOM_LIMITS[0] - 0.01
p.b_fit.click()
assert abs(p.zoom_pct() - ajuste) < 0.5 and p.lbl_zoom.text() == "%d %%" % round(ajuste)
print("   Fit %d %%, 100 %%, + y - a pasos de 1,25" % round(ajuste))

print("4. ENSENAR U OCULTAR LOS COMENTARIOS")
assert visor.PreviewPane.show_comments
if visor.HAS_VIDEO:
    w.chk_videos.setChecked(True)
    fila = [i for i, x in enumerate(w.model.paths()) if x.endswith(".webm")][0]
    w.view.setCurrentIndex(w.model.index(fila))
    assert espera(lambda: p.showing_video and p.overlay is not None)
    assert p.overlay.isVisible()
    p.b_comments.click()
    assert not visor.PreviewPane.show_comments and not p.overlay.isVisible()
    p.b_annotate.click()                        # anotando, se ven igual
    assert p.review_on and p.overlay.isVisible()
    p.b_annotate.click()
    assert not p.overlay.isVisible()
else:
    p.b_comments.click()
    assert not visor.PreviewPane.show_comments
w.save_state()
data = json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))
assert data["show_comments"] is False, data.get("show_comments")
w.close()
visor.PreviewPane.show_comments = True
w2 = visor.MainWindow()
assert visor.PreviewPane.show_comments is False, "se recuerda al volver a abrir"
assert "hidden" in w2.preview.b_comments.toolTip()
w2.preview.b_comments.click()
assert visor.PreviewPane.show_comments
w2.close()
print("   el boton los oculta en todos los visores, y se recuerda")

print("\nCABECERA OK")
