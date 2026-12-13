# -*- coding: utf-8 -*-
"""Bloque 5: filtros de evaluacion, ordenacion de rejilla (con aleatorio),
busqueda ampliada a comentarios/notas, estadisticas de clase con histograma y
CSV para campus virtual, y copiar/pegar receta de edicion."""
import csv
import json
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "filtros_orden_stats"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QMenu, QWidgetAction

app = QApplication(sys.argv)
import driloboard as visor

# Las pruebas NUNCA tocan la biblioteca ni las rubricas reales.
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.RUBRIC_FILE = TMP / "rubricas_de_pruebas.json"


def crear_imagen(ruta: Path, color: str, w: int = 80, h: int = 60) -> str:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    im = QImage(w, h, QImage.Format.Format_RGB32)
    im.fill(QColor(color))
    assert im.save(str(ruta)), ruta
    return str(ruta)


# --------------------------------------------------------------------------- #
#  1. Funciones puras: busqueda ampliada y copy/paste de recetas
# --------------------------------------------------------------------------- #
print("1. BUSQUEDA AMPLIADA Y HELPERS DE EDICION")
assert visor.matches_search("/x/Ana/retrato.png", ["ana", "retrato"])
assert not visor.matches_search("/x/Ana/retrato.png", ["luis"])
nota_baja = {"grade": 4.25, "comment": "Falta contraste en la iluminación."}
nota_alta = {"grade": 8.5, "comment": "Excelente composición"}
assert visor.matches_search("/x/Ana/a.png", ["iluminacion"], note=nota_baja)
assert not visor.matches_search("/x/Ana/a.png", ["iluminacion"], note=None)
assert visor.matches_search("/x/Ana/a.png", ["<5"], note=nota_baja)
assert not visor.matches_search("/x/Ana/a.png", ["<5"], note=nota_alta)
assert not visor.matches_search("/x/Ana/a.png", ["<5"], note=None)
assert visor.matches_search("/x/Ana/a.png", ["<=4,25"], note=nota_baja)
assert visor.matches_search("/x/Ana/a.png", [">=8.5"], note=nota_alta)
assert visor.matches_search("/x/Ana/a.png", [">8", "composicion"], note=nota_alta)
assert visor.matches_search("/x/Ana/a.png", ["=8,5"], note=nota_alta)
assert not visor.matches_search("/x/Ana/a.png", ["=9"], note=nota_alta)
assert visor.matches_search("/x/Ana/a.png", ["ungraded"], note=None)
assert visor.matches_search("/x/Ana/a.png", ["sinnota"], note={"comment": "solo texto"})
assert not visor.matches_search("/x/Ana/a.png", ["ungraded"], note=nota_baja)
assert visor.matches_search("/x/Ana/a.png", ["graded"], note=nota_baja)
assert visor.matches_search("/x/Ana/a.png", ["connota"], note=nota_alta)
assert not visor.matches_search("/x/Ana/a.png", ["graded"], note=None)
assert visor.matches_search("/x/Ana/a.png", ["edited"], edited=True)
assert visor.matches_search("/x/Ana/a.png", ["editada"], edited=True)
assert not visor.matches_search("/x/Ana/a.png", ["edited"], edited=False)

receta_origen = dict(
    visor.empty_edit(),
    rot=90, angle=3.5, flip_h=True, crop=[5, 6, 40, 30], pad=[2, 2, 2, 2], resize=[60, 45],
    gray=True, bright=25, contrast=15, hue=-10, sat=20, light=5, blur=4,
    draw=[{"tipo": "flecha", "pts": [[1, 1], [10, 10]]}],
    capas=[{"id": "c1", "nombre": "Capa 1"}],
)
receta_dest = dict(
    visor.empty_edit(),
    rot=180, crop=[1, 2, 20, 20], bright=-10,
    draw=[{"tipo": "rect", "pts": [[2, 2], [8, 8]]}],
)
solo_adj = visor.extract_edit_parts(receta_origen, "adjust")
assert set(solo_adj) == set(visor.EDIT_ADJUST_KEYS)
solo_geo = visor.extract_edit_parts(receta_origen, "geometry")
assert set(solo_geo) == set(visor.EDIT_GEOMETRY_KEYS)
todo = visor.extract_edit_parts(receta_origen, "all")
assert set(todo) == set(visor.empty_edit())
# deepcopy: mutar la copia no toca el origen
todo["crop"][0] = 999
todo["draw"].append({"tipo": "extra"})
assert receta_origen["crop"][0] == 5 and len(receta_origen["draw"]) == 1

mezcla_adj = visor.merge_edit_paste(receta_dest, receta_origen, "adjust")
assert mezcla_adj["bright"] == 25 and mezcla_adj["contrast"] == 15 and mezcla_adj["gray"] is True
assert mezcla_adj["rot"] == 180 and mezcla_adj["crop"] == [1, 2, 20, 20], "no toca geometria"
assert mezcla_adj["draw"] == receta_dest["draw"], "no toca dibujos"

mezcla_geo = visor.merge_edit_paste(receta_dest, receta_origen, "geometry")
assert mezcla_geo["rot"] == 90 and mezcla_geo["crop"] == [5, 6, 40, 30] and mezcla_geo["flip_h"] is True
assert mezcla_geo["bright"] == -10 and mezcla_geo["draw"] == receta_dest["draw"]

mezcla_all = visor.merge_edit_paste(receta_dest, receta_origen, "all")
assert mezcla_all == receta_origen and mezcla_all is not receta_origen
print("   operadores de busqueda, comentarios y extract/merge de recetas verificados")

# --------------------------------------------------------------------------- #
#  2. Filtros de evaluacion en el panel Filters y contador Filters (N)
# --------------------------------------------------------------------------- #
print("\n2. FILTROS DE EVALUACION EN FILTERS")
raiz = TMP / "clase"
p_ana1 = crear_imagen(raiz / "Ana" / "foto2.png", "#c0392b")
p_ana2 = crear_imagen(raiz / "Ana" / "foto10.png", "#e67e22")
p_luis = crear_imagen(raiz / "Luis" / "lamina.png", "#2980b9")
p_marta = crear_imagen(raiz / "Marta" / "boceto.png", "#27ae60")
p_pepe = crear_imagen(raiz / "Pepe" / "final.png", "#8e44ad")

# Fechas de modificacion controladas para probar mtime_desc
base_ts = time.time() - 500
for idx_ts, ruta_ts in enumerate((p_ana1, p_ana2, p_luis, p_marta, p_pepe)):
    os.utime(ruta_ts, (base_ts + idx_ts * 20, base_ts + idx_ts * 20))
# Hacemos p_luis el mas reciente de todos
os.utime(p_luis, (base_ts + 400, base_ts + 400))

w = visor.MainWindow()
w.resize(1360, 860)
w.show()
app.processEvents()
w.add_folders([str(raiz)])
w.chk_recursive.setChecked(True)
app.processEvents()

# Todos los controles nuevos viven dentro de filters_panel
panel = [a for a in w.b_filters.menu().actions() if isinstance(a, QWidgetAction)][0].defaultWidget()
for ctrl in (w.chk_ungraded, w.chk_graded, w.chk_failed, w.chk_edited,
             w.chk_commented, w.b_reset_filters, w.cmb_grid_sort, w.b_reshuffle):
    assert panel.isAncestorOf(ctrl), ctrl

# Ponemos notas, comentarios, una edicion y una categoria
w.store_note(p_ana1, {"grade": 8.5, "comment": "Buen encuadre y luz"})
w.store_note(p_ana2, {"grade": 4.0, "comment": "Revisar perspectiva"})
w.store_note(p_luis, {"grade": 10.0})
w.store_note(p_marta, {"comment": "Falta pulir bordes"})  # comentario sin nota
# p_pepe: sin nota ni comentario
w.set_edit(p_ana2, dict(visor.empty_edit(), bright=20, contrast=10, rot=90))
w.categories.append({"name": "Destacados", "color": "#3fa34d", "images": [p_ana1], "children": []})
w.rebuild_index()
w.refresh_images()
app.processEvents()

assert len(w.model.paths()) == 5
assert w.b_filters.text().strip() == "Filters"
assert not w.b_reset_filters.isEnabled()

# Ungraded only: p_marta y p_pepe
w.chk_ungraded.setChecked(True)
assert set(w.model.paths()) == {p_marta, p_pepe}, w.model.paths()
assert w.b_filters.text().strip() == "Filters (1)", w.b_filters.text()
assert w.b_reset_filters.isEnabled()

# Exclusion mutua con Graded only
w.chk_graded.setChecked(True)
assert not w.chk_ungraded.isChecked() and w.chk_graded.isChecked()
assert set(w.model.paths()) == {p_ana1, p_ana2, p_luis}, w.model.paths()
assert w.b_filters.text().strip() == "Filters (1)"

# Volver a activar ungraded apaga graded
w.chk_ungraded.setChecked(True)
assert w.chk_ungraded.isChecked() and not w.chk_graded.isChecked()
w.chk_ungraded.setChecked(False)

# Below 5: solo p_ana2 (4.0)
w.chk_failed.setChecked(True)
assert w.model.paths() == [p_ana2], w.model.paths()
assert w.b_filters.text().strip() == "Filters (1)"

# Edited only: solo p_ana2
w.chk_failed.setChecked(False)
w.chk_edited.setChecked(True)
assert w.model.paths() == [p_ana2], w.model.paths()

# With comments: p_ana1, p_ana2, p_marta
w.chk_edited.setChecked(False)
w.chk_commented.setChecked(True)
assert set(w.model.paths()) == {p_ana1, p_ana2, p_marta}, w.model.paths()

# Varios filtros combinados + Clear filters (incluido unassigned y removed)
w.chk_unassigned.setChecked(True)
w.chk_removed.setChecked(True)
w.chk_graded.setChecked(True)
assert w.b_filters.text().strip() == "Filters (4)", w.b_filters.text()
assert set(w.model.paths()) == {p_ana2}, "con comentarios, sin categoria y con nota"

# Proyectando en clase (show_notes=False): los filtros de nota/comentario se deshabilitan y no filtran
w.set_show_notes(False)
for c in (w.chk_ungraded, w.chk_graded, w.chk_failed, w.chk_commented):
    assert not c.isEnabled()
# Solo siguen activos unassigned + removed (2)
assert w.b_filters.text().strip() == "Filters (2)", w.b_filters.text()
assert set(w.model.paths()) == {p_ana2, p_luis, p_marta, p_pepe}, "unassigned sigue, notas no"
w.set_show_notes(True)
for c in (w.chk_ungraded, w.chk_graded, w.chk_failed, w.chk_commented):
    assert c.isEnabled()
assert w.b_filters.text().strip() == "Filters (4)"

# Clear filters limpia todos de golpe
w.b_reset_filters.click()
assert all(not c.isChecked() for c in (w.chk_unassigned, w.chk_removed, w.chk_ungraded,
                                       w.chk_graded, w.chk_failed, w.chk_edited, w.chk_commented))
assert w.b_filters.text().strip() == "Filters"
assert not w.b_reset_filters.isEnabled()
assert len(w.model.paths()) == 5
print("   todos los filtros, exclusion mutua, modo proyeccion y Clear filters OK")

# --------------------------------------------------------------------------- #
#  3. Ordenacion de la rejilla central (incluido Random / shuffle)
# --------------------------------------------------------------------------- #
print("\n3. ORDENACION DE LA REJILLA")
assert tuple(w.cmb_grid_sort.itemData(i) for i in range(w.cmb_grid_sort.count())) == tuple(
    k for k, _ in visor.GRID_SORTS)
assert not w.b_reshuffle.isEnabled() and w.b_reshuffle.isHidden()

# Anadimos un archivo vacio para verificar mtime_desc y kind
vacio = str(raiz / "Pepe" / ("sin_entrega" + visor.EMPTY_EXT))
w.empties.add(vacio)
w._files_cache.clear()
w.refresh_images()
orden_default = list(w.model.paths())
assert len(orden_default) == 6 and vacio in orden_default

def pon_orden(clave: str):
    i = w.cmb_grid_sort.findData(clave)
    assert i >= 0, clave
    w.cmb_grid_sort.setCurrentIndex(i)
    app.processEvents()

# grade_desc: 10 (luis), 8.5 (ana1), 4.0 (ana2), luego los sin nota al final
pon_orden("grade_desc")
ps = w.model.paths()
assert ps[:3] == [p_luis, p_ana1, p_ana2], ps
assert set(ps[3:]) == {p_marta, p_pepe, vacio}

# grade_asc: 4.0 (ana2), 8.5 (ana1), 10 (luis), luego los sin nota al final
pon_orden("grade_asc")
ps = w.model.paths()
assert ps[:3] == [p_ana2, p_ana1, p_luis], ps
assert set(ps[3:]) == {p_marta, p_pepe, vacio}

# mtime_desc: p_luis primero (mas reciente), p_pepe segundo, ..., vacio al final
pon_orden("mtime_desc")
ps = w.model.paths()
assert ps[0] == p_luis and ps[1] == p_pepe and ps[-1] == vacio, ps

# kind: imagenes en orden natural (foto2 antes que foto10!), vacio al final
pon_orden("kind")
ps = w.model.paths()
assert ps[-1] == vacio
assert ps.index(p_ana1) < ps.index(p_ana2), "foto2 debe ir antes que foto10: %s" % ps

# random: estable al puntuar o etiquetar; reshuffle_grid cambia semilla y orden
pon_orden("random")
assert w.b_reshuffle.isEnabled() and not w.b_reshuffle.isHidden()
orden_rand_1 = list(w.model.paths())
semilla_1 = w._shuffle_seed
w.store_note(p_pepe, {"grade": 6.5})
w.refresh_images()
assert list(w.model.paths()) == orden_rand_1, "puntuar no puede hacer saltar el orden aleatorio"
w.reshuffle_grid()
assert w._shuffle_seed != semilla_1
orden_rand_2 = list(w.model.paths())
assert orden_rand_2 != orden_rand_1, "reshuffle debe cambiar el orden"

# Persistencia de grid_sort en biblioteca.json
pon_orden("grade_desc")
w.save_state()
datos = json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))
assert datos["grid_sort"] == "grade_desc", datos.get("grid_sort")
w._closing = True
w.close()

w2 = visor.MainWindow()
w2.resize(1360, 860)
w2.show()
app.processEvents()
assert w2.grid_sort() == "grade_desc", w2.grid_sort()
assert w2.cmb_grid_sort.currentData() == "grade_desc"
w2.cmb_grid_sort.setCurrentIndex(w2.cmb_grid_sort.findData("default"))
app.processEvents()
print("   default, grade_desc, grade_asc, mtime_desc, kind, random estable y persistencia OK")

# --------------------------------------------------------------------------- #
#  4. Busqueda ampliada en MainWindow
# --------------------------------------------------------------------------- #
print("\n4. BUSQUEDA EN COMENTARIOS Y FILTROS RAPIDOS EN VENTANA")
assert "<5" in w2.search_box.toolTip() and "ungraded" in w2.search_box.toolTip()

def buscar(texto: str) -> set[str]:
    w2.search_box.setText(texto)
    w2._search_timer.stop()
    w2.refresh_images()
    return set(w2.model.paths())

assert buscar("perspectiva") == {p_ana2}
assert buscar("<5") == {p_ana2}
assert buscar(">=8") == {p_ana1, p_luis}
assert buscar("ungraded") == {p_marta, vacio}
assert buscar("edited") == {p_ana2}
assert buscar("encuadre >=8") == {p_ana1}

# Con notas ocultas no revela comentarios ni notas
w2.set_show_notes(False)
assert buscar("perspectiva") == set()
assert buscar("<5") == set()
w2.set_show_notes(True)
assert buscar("perspectiva") == {p_ana2}

# Modo ciego sigue apagando la busqueda
w2.set_blind(True)
assert not w2.search_box.isEnabled()
assert len(w2.model.paths()) == 6
w2.set_blind(False)
w2.search_box.setText("")
w2._search_timer.stop()
w2.refresh_images()
print("   busqueda por comentario, <5, >=8, ungraded, edited y privacidad OK")

# --------------------------------------------------------------------------- #
#  5. Estadisticas de clase, histograma, dialogo y CSV para LMS
# --------------------------------------------------------------------------- #
print("\n5. ESTADISTICAS DE CLASE, HISTOGRAMA Y CSV LMS")
rub_cruda = {
    "name": "Rúbrica Proyecto",
    "criteria": [
        {"name": "Composición", "weight": 60, "levels": [
            {"name": "Bajo", "points": 2, "text": ""},
            {"name": "Medio", "points": 6, "text": ""},
            {"name": "Alto", "points": 10, "text": ""},
        ]},
        {"name": "Acabado", "weight": 40, "levels": [
            {"name": "Bajo", "points": 0, "text": ""},
            {"name": "Alto", "points": 5, "text": ""},
        ]},
    ],
}
rub = w2.rubric_store.put(rub_cruda)
cid1, cid2 = rub["criteria"][0]["id"], rub["criteria"][1]["id"]
l1_alto = rub["criteria"][0]["levels"][2]["id"]
l1_medio = rub["criteria"][0]["levels"][1]["id"]
l2_alto = rub["criteria"][1]["levels"][1]["id"]
l2_bajo = rub["criteria"][1]["levels"][0]["id"]

carpeta_ana = str(raiz / "Ana")
carpeta_luis = str(raiz / "Luis")
carpeta_marta = str(raiz / "Marta")
carpeta_pepe = str(raiz / "Pepe")

w2.folder_comments[carpeta_ana] = "Muy buena evolución en la entrega."
w2.folder_grades[carpeta_marta] = 7.0
w2.rubric_marks[carpeta_marta] = {"rubric": rub["id"], "levels": {cid1: l1_medio, cid2: l2_alto}}
w2.rubric_marks[p_ana1] = {"rubric": rub["id"], "levels": {cid1: l1_alto, cid2: l2_bajo}}
w2.rubric_marks[p_luis] = {"rubric": rub["id"], "levels": {cid1: l1_alto, cid2: l2_alto}}

rutas_vista = [p for p in w2.model.paths() if p not in w2.removed]
grupos = visor.folder_groups(rutas_vista, w2.selected_folders() or w2.folders)
st = visor.class_statistics(
    rutas_vista, w2.notes, grupos,
    folder_grades=w2.folder_grades,
    folder_comments=w2.folder_comments,
    rubric_marks=w2.rubric_marks,
    rubrics=w2.rubric_store,
)
assert st["files"] == 6 and st["graded_files"] == 4 and st["ungraded_files"] == 2
assert st["students"] == 4
# Ana (2/2 con nota), Luis (1/1 con nota), Marta (folder_grade=7.0), Pepe (1/2: falta vacio)
assert st["students_done"] == 3, st
# Notas efectivas: Ana (8.5, 4.0), Luis (10.0), Marta (7.0 entrega), Pepe (6.5) -> 5 notas
assert sorted(st["grades"]) == [4.0, 6.5, 7.0, 8.5, 10.0], st["grades"]
assert st["avg"] == 7.2 and st["median"] == 7.0
assert st["min"] == 4.0 and st["max"] == 10.0
assert st["stdev"] is not None and st["stdev"] > 0
assert st["passed"] == 4 and st["failed"] == 1 and st["pass_rate"] == 80.0
assert len(st["bins"]) == 10 and sum(st["bins"]) == 5
assert st["bins"][9] == 1, "la nota 10.0 debe entrar en el ultimo tramo 9-10: %s" % st["bins"]
assert st["bins"][4] == 1 and st["bins"][6] == 1 and st["bins"][7] == 1 and st["bins"][8] == 1

# Criterios de rubrica: 3 evaluaciones por criterio
assert len(st["criteria"]) == 2
c_comp = next(c for c in st["criteria"] if c["criterion"] == "Composición")
assert c_comp["count"] == 3 and c_comp["max_points"] == 10.0
assert c_comp["levels"]["Alto"] == 2 and c_comp["levels"]["Medio"] == 1
assert abs(c_comp["avg_points"] - 8.67) < 0.02

# Filas por alumno
por_al = {r["student"]: r for r in st["student_rows"]}
assert por_al["Ana"]["grade"] == 6.25 and por_al["Ana"]["general_comment"].startswith("Muy buena")
assert "Buen encuadre" in por_al["Ana"]["file_comments"]
assert por_al["Marta"]["grade"] == 7.0 and "Composición: Medio" in por_al["Marta"]["rubric"]

# Caso vacio
st_vacio = visor.class_statistics([], {}, [])
assert st_vacio["avg"] is None and st_vacio["bins"] == [0] * 10 and st_vacio["passed"] == 0

# Menu Library -> Class statistics...
menu_lib = next(m for m in w2.menuBar().findChildren(QMenu) if "Library" in m.title())
assert any("Class statistics" in a.text() for a in menu_lib.actions())

# Renderizado de GradeHistogram y ClassStatsDialog en tema oscuro y claro
for tema in ("dark", "light"):
    w2.set_theme(tema)
    hist = visor.GradeHistogram(st["bins"])
    hist.resize(420, 180)
    assert not hist.grab().toImage().isNull()
    hist_vacio = visor.GradeHistogram([])
    hist_vacio.resize(420, 180)
    assert not hist_vacio.grab().toImage().isNull()
    dlg = visor.ClassStatsDialog(w2)
    dlg.show()
    app.processEvents()
    assert dlg.tbl_criteria is not None and dlg.tbl_criteria.rowCount() == 2
    assert dlg.b_export_csv.isEnabled()
    assert not dlg.grab().toImage().isNull()
    dlg.close()

# Exportacion CSV para LMS
csv_path = TMP / "resumen_lms.csv"
visor.write_lms_csv(st["student_rows"], str(csv_path))
crudo_csv = csv_path.read_bytes()
assert crudo_csv.startswith(b"\xef\xbb\xbf"), "debe llevar BOM UTF-8"
coma = QLocale().decimalPoint() == ","
delim = ";" if coma else ","
with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
    filas_csv = list(csv.reader(f, delimiter=delim))
assert filas_csv[0][0] == "Student" and "Rubric" in filas_csv[0], filas_csv[0]
assert len(filas_csv) == 1 + 4
fila_ana = next(r for r in filas_csv[1:] if r[0] == "Ana")
assert ("6,25" if coma else "6.25") == fila_ana[1]
assert "Muy buena" in fila_ana[4]
fila_marta = next(r for r in filas_csv[1:] if r[0] == "Marta")
assert "Composición: Medio" in fila_marta[-1]
print("   class_statistics, histograma, ClassStatsDialog y write_lms_csv OK")

# --------------------------------------------------------------------------- #
#  6. Copy edit / Paste edit + Ctrl+Z en un solo paso + menu contextual
# --------------------------------------------------------------------------- #
print("\n6. COPY EDIT / PASTE EDIT Y DESHACER EN UN PASO")
# Sin copiar nada, paste devuelve 0 y el menu deshabilita Paste
assert w2._copied_edit is None
assert w2.paste_edit([p_luis], "all") == 0

# Imagen sin edicion: copy_edit devuelve False
assert w2.copy_edit(p_pepe) is False and w2._copied_edit is None

# Preparamos una edicion completa en p_ana2 y geometria previa en p_luis
w2.set_edit(p_ana2, dict(
    visor.empty_edit(),
    rot=90, flip_h=True, crop=[4, 4, 40, 30], bright=30, contrast=20, sat=15,
    draw=[{"tipo": "linea", "pts": [[0, 0], [10, 10]]}],
))
w2.set_edit(p_luis, dict(visor.empty_edit(), rot=180, crop=[2, 2, 20, 20]))

# Comprobamos acciones en image_menu antes y despues de copiar
acciones_edit = []
orig_qmenu = visor.QMenu

class _MenuCaptura(orig_qmenu):
    def exec(self, *args, **kwargs):
        for sub in self.findChildren(orig_qmenu):
            if sub.title() == "Edit":
                acciones_edit.append([
                    (sa.text(), sa.isEnabled())
                    for sa in sub.actions() if not sa.isSeparator()
                ])
        return None

visor.QMenu = _MenuCaptura
try:
    idx_ana2 = w2.model.index(w2.model.paths().index(p_ana2))
    pos_ana2 = w2.view.visualRect(idx_ana2).center()
    w2.image_menu(pos_ana2)
    menu_antes = dict(acciones_edit[-1])
    assert menu_antes["Copy edit"] is True
    assert menu_antes["Paste edit"] is False
    assert menu_antes["Paste adjustments only"] is False

    # Copiamos desde p_ana2
    assert w2.copy_edit(p_ana2) is True and w2._copied_edit is not None
    w2.image_menu(pos_ana2)
    menu_despues = dict(acciones_edit[-1])
    assert menu_despues["Paste edit"] is True
    assert menu_despues["Paste adjustments only"] is True
finally:
    visor.QMenu = orig_qmenu

# Paste adjustments only sobre multiples imagenes (incluyendo vacio que se ignora)
pasos_antes = len(w2._undo)
pegadas = w2.paste_edit([p_luis, p_marta, vacio], mode="adjust")
assert pegadas == 2, pegadas
assert len(w2._undo) == pasos_antes + 1, "debe ser un unico paso de undo"
assert w2.edits[p_luis]["bright"] == 30 and w2.edits[p_luis]["contrast"] == 20
assert w2.edits[p_luis]["rot"] == 180 and w2.edits[p_luis]["crop"] == [2, 2, 20, 20], \
    "adjust no debe pisar rot ni crop de p_luis"
assert w2.edits[p_marta]["bright"] == 30 and w2.edits[p_marta]["rot"] == 0
assert vacio not in w2.edits

# Un solo Ctrl+Z deshace p_luis y p_marta a la vez
w2.undo()
assert w2.edits[p_luis]["bright"] == 0 and w2.edits[p_luis]["rot"] == 180
assert p_marta not in w2.edits

# Paste edit ("all") sobre p_marta y p_pepe en un solo paso de undo
pasos_antes = len(w2._undo)
pegadas_all = w2.paste_edit([p_marta, p_pepe], mode="all")
assert pegadas_all == 2
assert len(w2._undo) == pasos_antes + 1
assert w2.edits[p_marta]["rot"] == 90 and w2.edits[p_marta]["bright"] == 30
assert w2.edits[p_marta]["draw"] == w2.edits[p_ana2]["draw"]
assert w2.edits[p_pepe]["flip_h"] is True and w2.edits[p_pepe]["crop"] == [4, 4, 40, 30]
w2.undo()
assert p_marta not in w2.edits and p_pepe not in w2.edits
print("   Copy edit, Paste edit, Paste adjustments only, menu contextual y Ctrl+Z OK")

w2._closing = True
w2.close()
print("\nFILTROS, ORDEN, STATS Y COPY/PASTE OK")
