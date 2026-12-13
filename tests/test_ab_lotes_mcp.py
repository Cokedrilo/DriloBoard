# -*- coding: utf-8 -*-
"""Pruebas del Bloque 6:
1. Comparacion A/B ampliada (Overlay, Side by side, Split wipe), Swap y conservacion en ImageViewer.
2. Redaccion con Claude y traduccion con DeepL en lote (BatchAiDialog + apply_batch_ai_changes + Ctrl+Z en un paso).
3. Deteccion de duplicados / similares con dHash (image_dhash, dhash_distance, file_dhash, find_similar_images, DuplicatesDialog).
4. Paridad completa del servidor MCP (filtros en list_files, compare con mode/opacity, y las 8 herramientas nuevas).
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "ab_lotes_mcp"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QMenu

app = QApplication(sys.argv)
import driloboard as visor

# Aislamiento total de archivos de usuario
visor.STATE_FILE = TMP / "biblioteca_pruebas.json"
visor.RUBRIC_FILE = TMP / "rubricas_pruebas.json"
visor.BANK_FILE = TMP / "frases_pruebas.json"
visor.REWRITE_FILE = TMP / "redaccion_pruebas.json"
visor.TRANSLATE_FILE = TMP / "traduccion_pruebas.json"
visor.CACHE_DIR = TMP / "cache"
visor.CACHE_DIR.mkdir(parents=True, exist_ok=True)


def espera(cond, ms=10000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.004)
    return cond()


def wait_compare(pane, a, b, ms=10000):
    assert espera(lambda: (pane.loaded_path, pane.loaded_path_b) == (a, b), ms), \
        (pane.loaded_path, pane.loaded_path_b, a, b)


def make_pattern(path: Path, kind: str, w: int = 200, h: int = 100,
                 shift: int = 0) -> str:
    """Crea imagenes con patrones de luminancia bien diferenciados para dHash y A/B."""
    path.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor("#202020"))
    p = QPainter(img)
    if kind == "grad_lr":
        for x in range(w):
            v = max(0, min(255, int(255 * x / max(1, w - 1)) + shift))
            p.fillRect(x, 0, 1, h, QColor(v, v // 2, 255 - v))
        p.fillRect(w // 4, h // 4, w // 3, h // 2, QColor(240, 220, 40))
    elif kind == "grad_rl":
        for x in range(w):
            v = max(0, min(255, int(255 * (w - 1 - x) / max(1, w - 1)) + shift))
            p.fillRect(x, 0, 1, h, QColor(255 - v, v, v // 2))
        p.fillRect(w // 2, h // 6, w // 4, h // 2, QColor(30, 180, 240))
    elif kind == "checker":
        cols, rows = 8, 6
        cw, ch = max(1, w // cols), max(1, h // rows)
        for r in range(rows):
            for c in range(cols):
                oscuro = (r + c) % 2 == 0
                val = 30 if oscuro else 230
                p.fillRect(c * cw, r * ch, cw, ch, QColor(val, val, val))
    elif kind == "diag":
        for y in range(h):
            for x in range(0, w, 4):
                v = ((x + y * 2) % 64) * 4
                p.fillRect(x, y, 4, 1, QColor(v, 255 - v, (v * 3) % 256))
    else:
        p.fillRect(0, 0, w, h, QColor(kind))
    p.end()
    assert img.save(str(path)), path
    return visor.canon_path(str(path))


# =========================================================================== #
#  PREPARACION DE ARCHIVOS Y VENTANA
# =========================================================================== #
clase = TMP / "clase"
extra_dir = TMP / "otra_clase"
p_a0 = make_pattern(clase / "Ana" / "a0.png", "grad_lr", 200, 100)
p_a1 = make_pattern(clase / "Ana" / "a1.png", "grad_rl", 120, 240)
p_a0_dup = make_pattern(clase / "Luis" / "copia_exacta.png", "grad_lr", 200, 100)
p_a0_near = make_pattern(clase / "Luis" / "casi_igual.png", "grad_lr", 200, 100, shift=8)
p_checker = make_pattern(clase / "Luis" / "tablero.png", "checker", 180, 120)
p_diag = make_pattern(extra_dir / "Marta" / "diag.png", "diag", 160, 160)

w = visor.MainWindow()
w.resize(1300, 860)
w.show()
app.processEvents()
w.chk_recursive.setChecked(True)
w.add_folders([str(clase), str(extra_dir)])
app.processEvents()


# =========================================================================== #
#  1. COMPARACION A/B AMPLIADA (OVERLAY, SIDE BY SIDE, SPLIT WIPE)
# =========================================================================== #
print("1. COMPARACION A/B AMPLIADA")
assert visor.COMPARE_MODES == (("overlay", "Overlay"), ("side", "Side by side"), ("wipe", "Split wipe"))
pv = w.preview
assert pv.compare_mode == "overlay"
assert pv.cmb_cmp_mode.count() == 3
assert [pv.cmb_cmp_mode.itemData(i) for i in range(3)] == ["overlay", "side", "wipe"]

# 1a. Overlay (por defecto)
w.chk_preview.setChecked(True)
pv.compare(p_a0, p_a1, opacity=60)
wait_compare(pv, p_a0, p_a1)
assert pv.comparing and pv.compare_mode == "overlay"
assert pv.sld_opacity.isEnabled() and pv.sld_opacity.isVisible()
assert abs(pv.item_b.opacity() - 0.60) < 1e-6
assert not pv._wipe_line.isVisible()

# 1b. Side by side: item_b a la derecha de item, misma altura visual, deslizador oculto/deshabilitado
pv.cmb_cmp_mode.setCurrentIndex(1)
app.processEvents()
assert pv.compare_mode == "side"
assert not pv.sld_opacity.isEnabled() and not pv.sld_opacity.isVisible()
assert not pv._wipe_line.isVisible()
pa_w = pv.item.pixmap().width()
pa_h = pv.item.pixmap().height()
assert pv.item_b.pos().x() > pa_w, (pv.item_b.pos().x(), pa_w)
assert abs(pv.item_b.pos().y()) < 1e-6
rect_b = pv.item_b.sceneBoundingRect()
assert abs(rect_b.height() - pa_h) < 1.5, (rect_b.height(), pa_h)
assert pv.scene.sceneRect().width() >= rect_b.right() - 1.0
assert abs(pv.item_b.opacity() - 1.0) < 1e-6

# Swap en side mantiene modo side e intercambia rutas
pv.swap_compare()
wait_compare(pv, p_a1, p_a0)
assert pv.compare_mode == "side"
assert (pv.path, pv.path_b) == (p_a1, p_a0)
assert pv.item_b.pos().x() > pv.item.pixmap().width()

# 1c. Split wipe: recorte horizontal + linea divisoria visible
pv.compare(p_a0, p_a0_dup, opacity=50, mode="wipe")
wait_compare(pv, p_a0, p_a0_dup)
assert pv.compare_mode == "wipe"
assert pv.sld_opacity.isEnabled() and pv.sld_opacity.isVisible()
assert pv._wipe_line.isVisible()
pa_w = pv.item.pixmap().width()
assert abs(pv._wipe_line.line().x1() - pa_w * 0.5) < 1.0
assert pv.item_b.isVisible() and abs(pv.item_b.pos().x() - pa_w * 0.5) < 1.5
assert abs(pv.item_b.pixmap().width() - pa_w // 2) <= 1

# 0 % = solo A; 100 % = solo B
pv.sld_opacity.setValue(0)
app.processEvents()
assert not pv.item_b.isVisible()
assert abs(pv._wipe_line.line().x1() - pa_w) < 1.0

pv.sld_opacity.setValue(100)
app.processEvents()
assert pv.item_b.isVisible()
assert abs(pv.item_b.pos().x()) < 1.0
assert pv.item_b.pixmap().width() == pv._pixmap_b_full.width()
assert abs(pv._wipe_line.line().x1()) < 1.0

# 1d. Conservacion en ImageViewer (incl. via open_viewer_current)
pv.sld_opacity.setValue(40)
app.processEvents()
abiertos = []
orig_exec = visor.ImageViewer.exec


def _fake_exec(self):
    wait_compare(self.pane, p_a0, p_a0_dup)
    abiertos.append((self.pane.compare_mode, self.pane.sld_opacity.value(),
                     self.pane._wipe_line.isVisible()))
    self.done(0)
    return 0


visor.ImageViewer.exec = _fake_exec
try:
    w.open_viewer_current()
finally:
    visor.ImageViewer.exec = orig_exec
assert abiertos == [("wipe", 40, True)], abiertos

# Cambiar de wipe a overlay limpia clip y oculta linea divisoria
pv.set_compare_mode("overlay")
app.processEvents()
assert not pv._wipe_line.isVisible()
assert pv.item_b.pixmap().width() == pv._pixmap_b_full.width()

# stop_compare limpia todo
pv.set_compare_mode("wipe")
pv.stop_compare()
assert not pv.comparing and not pv._wipe_line.isVisible() and not pv.item_b.isVisible()
print("   overlay, side by side, split wipe, swap, ImageViewer y limpieza ok")


# =========================================================================== #
#  2. REDACCION Y TRADUCCION IA EN LOTE (BatchAiDialog + 1 paso Ctrl+Z)
# =========================================================================== #
print("\n2. REDACCION Y TRADUCCION IA EN LOTE")
carp_ana = visor.canon_path(str(clase / "Ana"))
w.notes[p_a0] = {"grade": 8.0, "comment": "eh bueno el encuadre esta bien pero falta contraste"}
w.notes[p_a1] = {"grade": 6.5, "comment": "revisa las proporciones de la mano"}
w.notes[p_checker] = {"comment": "comentario que no cambiara"}
w.folder_comments[carp_ana] = "buen progreso en general ana"
w.reload_note_editors()
w.refresh_note_views()

# Comprobamos presencia de las acciones en image_menu y folder_menu sin bloquear en exec
menu_acciones = []
orig_qmenu = visor.QMenu


class _FakeMenu(orig_qmenu):
    def exec(self, *a, **kw):
        menu_acciones.append([act.text() for act in self.actions()])
        return None


visor.QMenu = _FakeMenu
try:
    w.reselect({p_a0, p_a1}, p_a0)
    idx0 = w.model.index(w.model._row[p_a0])
    w.image_menu(w.view.visualRect(idx0).center())
    it_ana = next(it for it in w.folder_tree.all_items()
                  if it.data(0, Qt.ItemDataRole.UserRole) == carp_ana)
    w.folder_tree.expandAll()
    w.folder_menu(w.folder_tree.visualItemRect(it_ana).center())
finally:
    visor.QMenu = orig_qmenu

assert any("Rewrite comments with Claude" in t for t in menu_acciones[0]), menu_acciones[0]
assert any("Translate comments" in t for t in menu_acciones[0]), menu_acciones[0]
assert any("Rewrite comments with Claude" in t for t in menu_acciones[1]), menu_acciones[1]
assert any("Translate comments" in t for t in menu_acciones[1]), menu_acciones[1]

# 2a. BatchAiDialog en modo rewrite con runner asincrono falso
entradas_rw = [
    {"key": p_a0, "label": "a0.png", "text": w.notes[p_a0]["comment"], "is_folder": False},
    {"key": p_a1, "label": "a1.png", "text": w.notes[p_a1]["comment"], "is_folder": False},
    {"key": p_checker, "label": "tablero.png", "text": w.notes[p_checker]["comment"], "is_folder": False},
    {"key": carp_ana, "label": "Ana (general)", "text": w.folder_comments[carp_ana], "is_folder": True},
]
llamadas_rw = []


def runner_rewrite(entry, on_ok, on_err):
    llamadas_rw.append(entry["key"])
    if entry["key"] == p_checker:
        QTimer.singleShot(10, lambda: on_ok(entry["text"]))      # sin cambio -> no debe devolverse
    else:
        QTimer.singleShot(10, lambda t=entry["text"]: on_ok("FORMAL: " + t))


dlg = visor.BatchAiDialog(entradas_rw, mode="rewrite", runner=runner_rewrite, parent=w)
dlg.show()
assert espera(lambda: not dlg.is_running() and dlg.progress.value() == 4)
assert llamadas_rw == [e["key"] for e in entradas_rw], "debe ejecutarse secuencialmente en orden"
assert [dlg.table.item(r, 4).text() for r in range(4)] == ["Done", "Done", "Done", "Done"]

# Edicion manual de la fila 0 y desmarcar fila 1
dlg.table.item(0, 3).setText("Encuadre sólido; conviene aumentar el contraste.")
dlg.table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
cambios = dlg.accepted_changes()
assert [c["key"] for c in cambios] == [p_a0, carp_ana], cambios
assert cambios[0]["text"] == "Encuadre sólido; conviene aumentar el contraste."
assert cambios[1]["is_folder"] is True and cambios[1]["text"].startswith("FORMAL:")
dlg.close()

# Aplicar en un solo paso de undo y verificar Ctrl+Z / Ctrl+Y
undo_antes = len(w._undo)
n_aplicados = w.apply_batch_ai_changes(cambios, "rewrite 2 comments with Claude")
assert n_aplicados == 2
assert len(w._undo) == undo_antes + 1, "todos los cambios del lote van en un solo paso de undo"
assert w.notes[p_a0]["comment"] == "Encuadre sólido; conviene aumentar el contraste."
assert w.notes[p_a0]["grade"] == 8.0, "la nota no se pierde"
assert w.notes[p_a1]["comment"] == "revisa las proporciones de la mano"
assert w.folder_comments[carp_ana].startswith("FORMAL:")

w.undo()
assert w.notes[p_a0]["comment"] == "eh bueno el encuadre esta bien pero falta contraste"
assert w.folder_comments[carp_ana] == "buen progreso en general ana"
w.redo()
assert w.notes[p_a0]["comment"] == "Encuadre sólido; conviene aumentar el contraste."
assert w.folder_comments[carp_ana].startswith("FORMAL:")

# 2b. Modo translate + error en una fila + cancelacion a mitad con Stop
entradas_tr = [
    {"key": p_a0, "label": "a0.png", "text": w.notes[p_a0]["comment"], "is_folder": False},
    {"key": p_a1, "label": "a1.png", "text": w.notes[p_a1]["comment"], "is_folder": False},
    {"key": carp_ana, "label": "Ana (general)", "text": w.folder_comments[carp_ana], "is_folder": True},
]
cancelados = []
iniciados_tr = []


def runner_translate_cancel(entry, on_ok, on_err):
    iniciados_tr.append(entry["key"])
    if len(iniciados_tr) == 1:
        QTimer.singleShot(10, lambda: on_ok("EN: Solid framing; increase contrast."))
        return None
    # El segundo se queda en marcha para probar Stop a mitad
    t = QTimer()
    t.setSingleShot(True)
    t.timeout.connect(lambda: on_ok("NO DEBE LLEGAR"))
    t.start(5000)

    def _cancel():
        t.stop()
        cancelados.append(entry["key"])
    return _cancel


dlg_tr = visor.BatchAiDialog(entradas_tr, mode="translate", runner=runner_translate_cancel, parent=w)
dlg_tr.show()
assert espera(lambda: len(iniciados_tr) == 2 and dlg_tr.table.item(1, 4).text() == "Working")
dlg_tr.b_stop.click()
app.processEvents()
assert not dlg_tr.is_running()
assert cancelados == [p_a1], cancelados
assert iniciados_tr == [p_a0, p_a1], "la tercera fila no debe llegar a lanzarse tras Stop"
assert dlg_tr.table.item(0, 4).text() == "Done"
assert dlg_tr.table.item(1, 4).text() == "Pending"
assert dlg_tr.table.item(2, 4).text() == "Pending"
parciales = dlg_tr.accepted_changes()
assert len(parciales) == 1 and parciales[0]["key"] == p_a0
dlg_tr.close()

# 2c. Flujo de MainWindow.batch_ai_comments (con dialogo aceptado automaticamente)
orig_batch_exec = visor.BatchAiDialog.exec


def _auto_accept_batch(self):
    assert espera(lambda: self._done_count == len(self._entries) and not self.is_running())
    return visor.QDialog.DialogCode.Accepted


visor.BatchAiDialog.exec = _auto_accept_batch
try:
    def runner_tr_rapido(entry, on_ok, on_err):
        if entry["key"] == p_a1:
            QTimer.singleShot(5, lambda: on_err("simulated error"))
        else:
            QTimer.singleShot(5, lambda t=entry["text"]: on_ok("[EN] " + t))

    cambiados_tr = w.batch_ai_comments(entradas_tr[:2], mode="translate", runner=runner_tr_rapido)
finally:
    visor.BatchAiDialog.exec = orig_batch_exec
assert cambiados_tr == 1
assert w.notes[p_a0]["comment"].startswith("[EN] ")
assert w.notes[p_a1]["comment"] == "revisa las proporciones de la mano"
print("   rewrite, translate, edicion manual, desmarcar, Stop a mitad, error y Ctrl+Z ok")


# =========================================================================== #
#  3. DUPLICADOS / SIMILARES CON dHash Y DuplicatesDialog
# =========================================================================== #
print("\n3. DETECCION DE DUPLICADOS / SIMILARES (dHash)")
img_lr = QImage(p_a0)
img_dup = QImage(p_a0_dup)
img_near = QImage(p_a0_near)
img_rl = QImage(p_a1)
img_chk = QImage(p_checker)

h_lr = visor.image_dhash(img_lr)
h_dup = visor.image_dhash(img_dup)
h_near = visor.image_dhash(img_near)
h_rl = visor.image_dhash(img_rl)
h_chk = visor.image_dhash(img_chk)
assert all(isinstance(h, int) for h in (h_lr, h_dup, h_near, h_rl, h_chk))
assert visor.dhash_distance(h_lr, h_dup) == 0
assert visor.dhash_distance(h_lr, h_near) <= 4
assert visor.dhash_distance(h_lr, h_rl) > 15
assert visor.dhash_distance(h_lr, h_chk) > 15
assert visor.image_dhash(QImage()) is None

# Comprobacion de que el fallback puro sin numpy da exactamente el mismo hash
orig_np = visor.np
try:
    visor.np = None
    assert visor.image_dhash(img_lr) == h_lr
    assert visor.image_dhash(img_chk) == h_chk
finally:
    visor.np = orig_np

# file_dhash con cache en disco y sin cache, y excluyendo no-imagenes / vacios
vacio = w.add_empty_file(carp_ana, "Falta entrega", select=False)
video_fake = str(TMP / "clip.mp4")
Path(video_fake).write_bytes(b"")
assert visor.file_dhash(vacio) is None
assert visor.file_dhash(video_fake) is None
# Con cache JPEG de la rejilla, la distancia respecto al original PNG es minima (<= 4)
assert visor.dhash_distance(visor.file_dhash(p_a0), h_lr) <= 4
# Sin cache (o con cache PNG sin perdida), el hash coincide exactamente con image_dhash
visor.drop_thumb_cache(p_a0, None)
assert visor.file_dhash(p_a0) == h_lr
cache_p = visor.thumb_cache_file(p_a0, visor.edit_signature(None), ".png")
assert img_lr.save(str(cache_p))
assert cache_p.exists() and visor.file_dhash(p_a0) == h_lr

grupos = visor.find_similar_images([p_a0, p_a1, p_a0_dup, p_a0_near, p_checker, p_diag, vacio, video_fake],
                                   threshold=6)
assert len(grupos) == 1, grupos
rutas_grp = {p for p, _d in grupos[0]}
assert rutas_grp == {p_a0, p_a0_dup, p_a0_near}, rutas_grp
assert grupos[0][0][1] == 0

# Con umbral 0 solo detecta la copia exacta
grupos_exactos = visor.find_similar_images([p_a0, p_a1, p_a0_dup, p_checker], threshold=0)
assert len(grupos_exactos) == 1
assert {p for p, _d in grupos_exactos[0]} == {p_a0, p_a0_dup}
assert all(d == 0 for _p, d in grupos_exactos[0])

# DuplicatesDialog: escanear, Select group y Compare A/B
dlg_dup = visor.DuplicatesDialog(w)
dlg_dup.show()
app.processEvents()
assert len(dlg_dup.groups) == 1
assert dlg_dup.tree.topLevelItemCount() == 1
assert dlg_dup.b_select.isEnabled() and dlg_dup.b_compare.isEnabled()

sel_grp = dlg_dup.select_current_group()
assert set(sel_grp) == {p_a0, p_a0_dup, p_a0_near}
assert set(w.selected_images()) == {p_a0, p_a0_dup, p_a0_near}

assert dlg_dup.compare_current_group() is True
assert w.preview.comparing and {w.preview.path, w.preview.path_b} <= {p_a0, p_a0_dup, p_a0_near}
wait_compare(w.preview, w.preview.path, w.preview.path_b)
w.preview.stop_compare()
dlg_dup.close()
print("   dHash (numpy + fallback), file_dhash, find_similar_images y DuplicatesDialog ok")


# =========================================================================== #
#  4. PARIDAD COMPLETA DEL SERVIDOR MCP
# =========================================================================== #
print("\n4. PARIDAD COMPLETA DEL SERVIDOR MCP")
mcp = visor.McpTools(w)
nombres_mcp = {t["name"] for t in visor.MCP_TOOLS}
esperadas = {
    "list_virtual_folders", "manage_virtual_folder", "create_rubric",
    "add_phrase", "get_class_stats", "copy_edit",
    "export_marking_time", "export_library",
}
assert esperadas <= nombres_mcp, esperadas - nombres_mcp
for n in esperadas:
    assert hasattr(mcp, "t_" + n), n
assert {"list_virtual_folders", "get_class_stats"} <= visor.MCP_READ_ONLY

# 4a. list_files con nuevos filtros: min_grade, max_grade, has_comment, comment_search, edited_only
w.notes[p_a0] = {"grade": 8.5, "comment": "Buena composición y contraste."}
w.notes[p_a1] = {"grade": 4.0, "comment": "Falta contraste en sombras."}
w.notes[p_a0_dup] = {"grade": 9.5}
w.notes.pop(p_a0_near, None)
w.notes.pop(p_checker, None)
w.set_edit(p_a0, dict(visor.empty_edit(), rot=90, bright=20, gray=True))
w.reload_note_editors()
w.refresh_note_views()

r = mcp.call("list_files", {"folder": str(clase), "min_grade": 8.0})
assert {f["path"] for f in r["files"]} == {p_a0, p_a0_dup}, r

r = mcp.call("list_files", {"folder": str(clase), "min_grade": 5.0, "max_grade": 9.0})
assert [f["path"] for f in r["files"]] == [p_a0], r

r = mcp.call("list_files", {"folder": str(clase), "max_grade": 5.0})
assert [f["path"] for f in r["files"]] == [p_a1], r

r = mcp.call("list_files", {"folder": str(clase), "has_comment": True})
assert {f["path"] for f in r["files"]} == {p_a0, p_a1}, r

r = mcp.call("list_files", {"folder": str(clase), "has_comment": False, "kind": "image"})
assert p_a0 not in {f["path"] for f in r["files"]} and p_a0_dup in {f["path"] for f in r["files"]}

r = mcp.call("list_files", {"folder": str(clase), "comment_search": "sombras contraste"})
assert [f["path"] for f in r["files"]] == [p_a1], r

r = mcp.call("list_files", {"folder": str(clase), "edited_only": True})
assert [f["path"] for f in r["files"]] == [p_a0], r

# 4b. compare con mode y opacity
res_cmp = mcp.call("compare", {"a": p_a0, "b": p_a1, "mode": "wipe", "opacity": 30})
wait_compare(w.preview, p_a0, p_a1)
assert w.preview.comparing and w.preview.compare_mode == "wipe" and w.preview.sld_opacity.value() == 30
assert w.preview._wipe_line.isVisible()

mcp.call("compare", {"mode": "side"})
assert w.preview.compare_mode == "side" and not w.preview._wipe_line.isVisible()
mcp.call("compare", {"stop": True})
assert not w.preview.comparing

# 4c. list_virtual_folders y manage_virtual_folder (create, rename, set_color, add_folders, remove_folders, delete)
assert mcp.call("list_virtual_folders", {}) == {"virtual_folders": []}
s_clase = visor.canon_path(str(clase))
s_extra = visor.canon_path(str(extra_dir))

r_cr = mcp.call("manage_virtual_folder", {
    "action": "create", "name": "Proyecto 1", "color": "#ff9500", "paths": [s_clase]})
vid1 = r_cr["virtual_folder"]["id"]
assert r_cr["virtual_folder"]["real_folders"] == [s_clase]

r_sub = mcp.call("manage_virtual_folder", {
    "action": "create", "name": "Retakes", "parent": vid1})
vid2 = r_sub["virtual_folder"]["id"]

mcp.call("manage_virtual_folder", {"action": "rename", "id": vid2, "name": "Entregas tardias"})
mcp.call("manage_virtual_folder", {"action": "set_color", "id": vid2, "color": "#3fa34d"})
mcp.call("manage_virtual_folder", {"action": "add_folders", "id": vid2, "paths": [s_extra]})

r_lvf = mcp.call("list_virtual_folders", {})
assert len(r_lvf["virtual_folders"]) == 1
vf_raiz = r_lvf["virtual_folders"][0]
assert vf_raiz["id"] == vid1 and vf_raiz["color"] == "#ff9500"
assert set(vf_raiz["real_folders"]) == {s_clase, s_extra}
sub_item = next(it for it in vf_raiz["items"] if isinstance(it, dict))
assert sub_item["name"] == "Entregas tardias" and sub_item["color"] == "#3fa34d"
assert sub_item["real_folders"] == [s_extra]

mcp.call("manage_virtual_folder", {"action": "remove_folders", "id": vid2, "paths": [s_extra]})
assert s_extra not in visor.vfolder_real_folders(visor.find_vfolder(w.virtual_folders, vid2))
assert s_extra in w.folders

mcp.call("manage_virtual_folder", {"action": "delete", "id": vid1})
assert visor.find_vfolder(w.virtual_folders, vid1) is None
assert visor.find_vfolder(w.virtual_folders, vid2) is not None
assert s_clase in w.folders and s_extra in w.folders
mcp.call("undo", {})
assert visor.find_vfolder(w.virtual_folders, vid1) is not None

# 4d. create_rubric
r_rub = mcp.call("create_rubric", {
    "name": "Ilustracion 1",
    "criteria": [
        {"name": "Composicion", "weight": 2, "levels": [
            {"name": "Excelente", "points": 4, "description": "Equilibrio y lectura claros."},
            {"name": "Mejorable", "points": 2, "description": "Falta jerarquia visual."},
        ]},
        {"name": "Color", "weight": 1, "levels": [
            {"name": "Bien", "points": 3, "description": "Paleta armonica."},
            {"name": "Basico", "points": 1, "description": "Saturacion desigual."},
        ]},
    ],
})
assert r_rub["rubric"]["name"] == "Ilustracion 1"
assert len(r_rub["rubric"]["criteria"]) == 2
assert r_rub["rubric"]["criteria"][0]["levels"][0]["descriptor"] == "Equilibrio y lectura claros."
assert any(x["name"] == "Ilustracion 1" for x in mcp.call("list_rubrics", {})["rubrics"])

# 4e. add_phrase
r_ph = mcp.call("add_phrase", {
    "title": "Contraste",
    "text": "Aumenta el contraste entre figura y fondo.",
    "category": "Luz",
    "color": "info",
    "column": 2,
})
assert r_ph["phrase"]["title"] == "Contraste" and r_ph["phrase"]["color"] == "info"
assert r_ph["phrase"]["column"] == 2
assert any(p["label"] == "Contraste" and p.get("tag") == "Luz"
           for p in mcp.call("list_phrases", {})["phrases"])

# 4f. get_class_stats (sin y con include_students)
st_sin = mcp.call("get_class_stats", {"folder": str(clase)})
assert st_sin["graded_files"] == 3 and st_sin["avg"] is not None
assert "student_rows" not in st_sin and len(st_sin["bins"]) == 10
st_con = mcp.call("get_class_stats", {"folder": str(clase), "include_students": True})
assert "student_rows" in st_con and len(st_con["student_rows"]) >= 2

# 4g. copy_edit (adjust vs geometry vs all)
r_ce_adj = mcp.call("copy_edit", {"source": p_a0, "targets": [p_a1], "mode": "adjust"})
assert r_ce_adj["changed"] == 1
assert w.edits[p_a1]["bright"] == 20 and w.edits[p_a1]["gray"] is True
assert w.edits[p_a1]["rot"] == 0, "adjust no debe copiar rotacion"

r_ce_geo = mcp.call("copy_edit", {"source": p_a0, "targets": [p_checker], "mode": "geometry"})
assert r_ce_geo["changed"] == 1
assert w.edits[p_checker]["rot"] == 90 and w.edits[p_checker]["bright"] == 0

r_ce_all = mcp.call("copy_edit", {"source": p_a0, "targets": [p_a0_dup], "mode": "all"})
assert r_ce_all["changed"] == 1
assert w.edits[p_a0_dup]["rot"] == 90 and w.edits[p_a0_dup]["bright"] == 20

# 4h. export_marking_time (.csv summary, .csv sessions, .md, .json y overwrite)
ahora = int(time.time())
w.times[p_a0] = [[ahora - 300, 120], [ahora - 100, 60]]
w.times[p_a1] = [[ahora - 50, 45, "m"]]

f_csv_sum = str(TMP / "tiempos_resumen.csv")
f_csv_ses = str(TMP / "tiempos_sesiones.csv")
f_md = str(TMP / "tiempos.md")
f_json = str(TMP / "tiempos.json")

r_ts = mcp.call("export_marking_time", {"destination": f_csv_sum, "kind": "summary"})
assert r_ts["written"] == visor.canon_path(f_csv_sum) and r_ts["total_seconds"] == 225
assert "TOTAL" in Path(f_csv_sum).read_text(encoding="utf-8-sig")

# Sin overwrite debe fallar
try:
    mcp.call("export_marking_time", {"destination": f_csv_sum})
    raise AssertionError("debia fallar por overwrite=False")
except visor.McpError as e:
    assert "already exists" in str(e)
mcp.call("export_marking_time", {"destination": f_csv_sum, "overwrite": True})

mcp.call("export_marking_time", {"destination": f_csv_ses, "kind": "sessions"})
assert "timed" in Path(f_csv_ses).read_text(encoding="utf-8-sig")
mcp.call("export_marking_time", {"destination": f_md})
assert "Marking time" in Path(f_md).read_text(encoding="utf-8")
mcp.call("export_marking_time", {"destination": f_json})
datos_tj = json.loads(Path(f_json).read_text(encoding="utf-8"))
assert datos_tj["app"] == "DriloBoard" and len(datos_tj["students"]) >= 1

# 4i. export_library (.driloboard y overwrite)
mcp.call("assign_rubric", {"folder": str(clase), "rubric": "Ilustracion 1", "scope": "file"})
f_lib = str(TMP / "mi_clase.driloboard")
r_lib = mcp.call("export_library", {"destination": f_lib})
assert r_lib["written"] == visor.canon_path(f_lib) and r_lib["folders"] == 2
datos_lib = json.loads(Path(f_lib).read_text(encoding="utf-8"))
assert "categories" in datos_lib and "virtual_folders" in datos_lib and "rubrics" in datos_lib
try:
    mcp.call("export_library", {"destination": f_lib})
    raise AssertionError("debia fallar por overwrite=False")
except visor.McpError as e:
    assert "already exists" in str(e)
mcp.call("export_library", {"destination": f_lib, "overwrite": True})
print("   filtros list_files, compare mode/opacity y las 8 herramientas nuevas ok")

w.close()
app.processEvents()
print("\nBLOQUE 6 (A/B, LOTES IA, DHASH Y MCP): TODO OK")
