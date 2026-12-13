# -*- coding: utf-8 -*-
"""Pruebas del Bloque 3 (optimizacion estructural):
1. Undo/Redo con structural sharing (cero aliasing) e invalidacion selectiva de miniaturas.
2. build_tree() con poda real de directorios ocultos, files_of() sin reescanear,
   cero os.path.isdir() en update_folder_labels() y cache de existencia en chk_only_cat.
3. Cache de miniaturas: .jpg para opacas, .png para alfa, prune_cache/drop_thumb_cache en ambos.
4. Slider Size: encoger y volver a agrandar conserva miniaturas en RAM sin relanzar disco/pool,
   y _placeholder() no acumula tamanos.
5. Backups rotativos en backups/ con tope 5 manteniendo biblioteca.json.bak.
6. relocate_folder() reapunta todas las estructuras y se deshace/rehace limpiamente.
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "optimizacion_core"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"
visor.RUBRIC_FILE = TMP / "rubricas_de_pruebas.json"
visor.UI_SCALE_FILE = TMP / "interfaz.json"
visor.CACHE_DIR = TMP / "cache_thumbs"
visor.CACHE_DIR.mkdir(parents=True, exist_ok=True)


def esperar(cond, seg=15.0):
    fin = time.perf_counter() + seg
    while not cond() and time.perf_counter() < fin:
        app.processEvents()
        time.sleep(0.005)
    return cond()


def guardar_opaca(ruta: Path, w: int = 320, h: int = 240, color: str = "#336699") -> str:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    im = QImage(w, h, QImage.Format.Format_RGB32)
    im.fill(QColor(color))
    assert im.save(str(ruta))
    return visor.canon_path(str(ruta))


def guardar_alfa(ruta: Path, w: int = 240, h: int = 180) -> str:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    im = QImage(w, h, QImage.Format.Format_ARGB32)
    im.fill(QColor(40, 120, 200, 128))
    assert im.save(str(ruta))
    return visor.canon_path(str(ruta))


# =========================================================================== #
# 1. UNDO/REDO: STRUCTURAL SHARING + INVALIDACION SELECTIVA DE MINIATURAS
# =========================================================================== #
print("1. UNDO/REDO: STRUCTURAL SHARING E INVALIDACION SELECTIVA")
dir_undo = TMP / "undo_clase"
u0 = guardar_opaca(dir_undo / "foto0.png", 320, 200, "#c0392b")
u1 = guardar_opaca(dir_undo / "foto1.png", 320, 200, "#2980b9")
u2 = guardar_opaca(dir_undo / "foto2.png", 320, 200, "#27ae60")

win = visor.MainWindow()
win.resize(1100, 750)
win.show()
win.add_folders([str(dir_undo)])
app.processEvents()

# Cargamos todas las miniaturas en RAM
for fila in range(win.model.rowCount()):
    win.model.data(win.model.index(fila), Qt.ItemDataRole.DecorationRole)
assert esperar(lambda: not win.model._pending and len(win.model._pix) == 3), (
    len(win.model._pix), win.model._pending)
pix_ids_iniciales = {p: id(pm) for p, pm in win.model._pix.items()}

# Ponemos una edicion en u0 y verificamos structural sharing en snapshots consecutivos
win.set_edit(u0, dict(visor.empty_edit(), rot=90, draw=[
    {"tipo": "trazo", "puntos": [[1.0, 2.0], [10.0, 20.0]], "color": "#ff0000", "grosor": 3, "alpha": 255}
]))
# Regeneramos la miniatura de u0
win.model.data(win.model.index(win.model.paths().index(u0)), Qt.ItemDataRole.DecorationRole)
assert esperar(lambda: u0 in win.model._pix and not win.model._pending)
pix_antes_nota = dict(win.model._pix)

# Creamos una categoria y asignamos u1, y ponemos nota a u2
win.categories.append({"name": "Destacadas", "color": "#ff5500", "images": [], "children": []})
win.refresh_categories()
win.assign_paths("Destacadas", [u1])
win.store_note(u2, {"grade": 8.5, "comment": "Buen encuadre"})

# Comprobamos structural sharing: los dos ultimos snapshots comparten el dict de edits
snap_cat = win._undo[-2][1]
snap_nota = win._undo[-1][1]
assert snap_cat["edits"] is snap_nota["edits"], "edits sin cambios debe compartirse entre snapshots"
assert snap_nota["edits"][u0] is not win.edits[u0], "el snapshot no puede compartir referencia con el dict vivo"

# Mutar win.edits[u0] in-place NO debe corromper el snapshot guardado
win.edits[u0]["draw"][0]["puntos"][0][0] = 777.0
assert snap_nota["edits"][u0]["draw"][0]["puntos"][0][0] == 1.0, "aliasing: mutar in-place corrompio el snapshot"
win.edits[u0]["draw"][0]["puntos"][0][0] = 1.0

# Deshacer la nota: NO debe invalidar ninguna miniatura en _pix
win.undo()
assert u2 not in win.notes
assert set(win.model._pix.keys()) == {u0, u1, u2}, "deshacer una nota tiro miniaturas cargadas"
for p, pm in pix_antes_nota.items():
    assert win.model._pix[p] is pm, "deshacer una nota reemplazo la miniatura de %s" % p

# Deshacer la asignacion de categoria: tampoco invalida miniaturas
win.undo()
assert u1 not in win.cat_by_name("Destacadas")["images"]
assert set(win.model._pix.keys()) == {u0, u1, u2}, "deshacer una categoria tiro miniaturas cargadas"
for p, pm in pix_antes_nota.items():
    assert win.model._pix[p] is pm

# Ahora deshacer la edicion de u0: SI invalida SOLO u0, conservando u1 y u2
win.undo()
assert u0 not in win.edits
assert u0 not in win.model._pix, "deshacer una edicion debe invalidar la ruta editada"
assert u1 in win.model._pix and u2 in win.model._pix, (
    "deshacer la edicion de u0 no debe invalidar u1 ni u2")
assert win.model._pix[u1] is pix_antes_nota[u1] and win.model._pix[u2] is pix_antes_nota[u2]
win._closing = True
win.close()
print("   structural sharing sin aliasing e invalidacion selectiva OK")


# =========================================================================== #
# 2. ESCANEO RAPIDO: PODA DE OCULTOS, files_of() SIN REESCANEAR, 0 isdir()
# =========================================================================== #
print("\n2. ESCANEO RAPIDO, PODA DE OCULTOS Y CERO isdir EN REPINTADOS")
dir_scan = TMP / "escaneo"
s_a0 = guardar_opaca(dir_scan / "AlumnoA" / "a0.png")
s_a1 = guardar_opaca(dir_scan / "AlumnoA" / "a1.png")
s_b0 = guardar_opaca(dir_scan / "AlumnoB" / "sub" / "b0.png")
# Trampa oculta profunda (.git y .oculto): build_tree NO debe entrar nunca
guardar_opaca(dir_scan / ".git" / "objects" / "pack" / "trampa.png")
guardar_opaca(dir_scan / ".oculto" / "suboculta" / "trampa2.png")
guardar_opaca(dir_scan / "AlumnoA" / ".mayaSwatches" / "swatch.png")

scandirs_visitados = []
_orig_scandir = os.scandir


def _contar_scandir(path="."):
    scandirs_visitados.append(os.path.normpath(str(path)))
    return _orig_scandir(path)


with patch("os.scandir", side_effect=_contar_scandir):
    arbol = visor.build_tree(str(dir_scan), {".png"}, {"image": {".png"}})

assert arbol["exists"] is True
assert arbol["total"] == 3 and arbol["own"] == 0, arbol
assert [c["name"] for c in arbol["children"]] == ["AlumnoA", "AlumnoB"]
assert arbol["children"][0]["files_own"] == [s_a0, s_a1]
assert not any(".git" in p or ".oculto" in p or ".mayaSwatches" in p for p in scandirs_visitados), (
    "build_tree entro en directorios ocultos: %s" % scandirs_visitados)

# Carpeta inexistente -> exists False
faltante = visor.build_tree(str(TMP / "no_existe_jamas"), {".png"})
assert faltante["exists"] is False and faltante["total"] == 0 and faltante["files_own"] == []

# files_of() reutiliza _tree_cache sin llamar a scan_folder()
win2 = visor.MainWindow()
win2.chk_recursive.setChecked(True)
win2.add_folders([str(dir_scan)])
app.processEvents()
win2._files_cache.clear()
with patch.object(visor, "scan_folder", side_effect=AssertionError("NO deberia reescanear el disco")):
    todos = win2.files_of(str(dir_scan))
    de_a = win2.files_of(str(dir_scan / "AlumnoA"))
    de_b = win2.files_of(str(dir_scan / "AlumnoB"))
assert todos == [s_a0, s_a1, s_b0], todos
assert de_a == [s_a0, s_a1], de_a
assert de_b == [s_b0], de_b

# update_folder_labels() no llama a os.path.isdir()
with patch("os.path.isdir", side_effect=AssertionError("NO deberia llamar a os.path.isdir")):
    win2.update_folder_labels()

# chk_only_cat reutiliza archivos ya escaneados / cache de existencia sin os.path.exists redundantes
win2.categories.append({"name": "Revisadas", "color": "#11aa44", "images": [s_a0, s_b0], "children": []})
win2.refresh_categories()
win2.cat_tree.setCurrentItem(win2.cat_tree.topLevelItem(0))
win2.cat_tree.topLevelItem(0).setSelected(True)
with patch("os.path.exists", side_effect=AssertionError("rutas ya escaneadas no necesitan os.path.exists")):
    win2.chk_only_cat.setChecked(True)
    app.processEvents()
assert set(win2.model.paths()) == {s_a0, s_b0}
win2.chk_only_cat.setChecked(False)
win2._closing = True
win2.close()
print("   poda de ocultos, files_of sin reescanear, 0 isdir y cache de existencia OK")


# =========================================================================== #
# 3. CACHE DE MINIATURAS: .jpg OPACAS, .png CON ALFA, prune_cache Y drop
# =========================================================================== #
print("\n3. CACHE DE MINIATURAS (.jpg opacas / .png alfa / prune_cache)")
shutil.rmtree(visor.CACHE_DIR, ignore_errors=True)
visor.CACHE_DIR.mkdir(parents=True, exist_ok=True)
dir_cache = TMP / "cache_imgs"
p_opaca = guardar_opaca(dir_cache / "opaca.png", 600, 400, "#4488cc")
p_alfa = guardar_alfa(dir_cache / "con_alfa.png", 400, 300)

sigs = visor.ThumbSignals()
recibidas = {}
sigs.done.connect(lambda p, s, im: recibidas.__setitem__(p, im))

# Ejecutamos ThumbTask con target_side=160 (devuelve ya escalado en el hilo de la tarea)
t_op = visor.ThumbTask(p_opaca, sigs, None, target_side=160)
t_al = visor.ThumbTask(p_alfa, sigs, None, target_side=160)
t_op.run()
t_al.run()

assert max(recibidas[p_opaca].width(), recibidas[p_opaca].height()) == 160
assert max(recibidas[p_alfa].width(), recibidas[p_alfa].height()) == 160
assert recibidas[p_alfa].hasAlphaChannel(), "la miniatura con alfa debe conservar transparencia"

c_opaca = visor.thumb_cache_file(p_opaca, "")
c_alfa = visor.thumb_cache_file(p_alfa, "")
assert c_opaca.suffix == ".jpg" and c_opaca.exists(), c_opaca
assert c_alfa.suffix == ".png" and c_alfa.exists(), c_alfa
assert QImage(str(c_alfa)).hasAlphaChannel()

# drop_thumb_cache borra ambos formatos
visor.drop_thumb_cache(p_opaca, None)
visor.drop_thumb_cache(p_alfa, None)
assert not c_opaca.exists() and not c_alfa.exists()

# prune_cache limpia tanto .jpg como .png viejos
for i in range(15):
    fj = visor.CACHE_DIR / ("viejo_%02d.jpg" % i)
    fp = visor.CACHE_DIR / ("viejo_%02d.png" % i)
    fj.write_bytes(b"\xff\xd8" + b"0" * 120_000)
    fp.write_bytes(b"\x89PNG" + b"0" * 120_000)
    os.utime(fj, (10 + i, 10 + i))
    os.utime(fp, (10 + i, 10 + i))
borrados, liberado = visor.prune_cache(1)
assert borrados > 0 and liberado > 0
restantes = [f for f in visor.CACHE_DIR.iterdir() if f.suffix in (".jpg", ".png")]
assert sum(f.stat().st_size for f in restantes) <= 1024 * 1024
assert len(list(visor.CACHE_DIR.glob("viejo_*.jpg"))) < 15
assert len(list(visor.CACHE_DIR.glob("viejo_*.png"))) < 15
print("   .jpg opacas, .png alfa, target_side, drop y prune_cache OK")


# =========================================================================== #
# 4. SLIDER SIZE: ENCOGER Y VOLVER A AGRANDAR CONSERVA _pix SIN RELANZAR POOL
# =========================================================================== #
print("\n4. SLIDER SIZE CONSERVA _pix EN RAM Y _placeholder NO ACUMULA")
shutil.rmtree(visor.CACHE_DIR, ignore_errors=True)
visor.CACHE_DIR.mkdir(parents=True, exist_ok=True)
dir_sld = TMP / "slider_imgs"
rutas_sld = [guardar_opaca(dir_sld / ("s%02d.png" % i), 500, 400, "#557799") for i in range(8)]

modelo = visor.ThumbModel()
modelo.set_icon_size(240)
modelo.set_paths(rutas_sld)
for r in range(len(rutas_sld)):
    modelo.data(modelo.index(r), Qt.ItemDataRole.DecorationRole)
assert esperar(lambda: not modelo._pending and len(modelo._pix) == len(rutas_sld))
assert all(max(pm.width(), pm.height()) == 240 for pm in modelo._pix.values())
bytes_240 = modelo.ram_bytes()
assert bytes_240 == sum(pm.width() * pm.height() * 4 for pm in modelo._pix.values())

# Encogemos el slider a 120 y luego volvemos a 240: CERO tareas nuevas lanzadas en la pool
tareas_extra = []
_orig_start = modelo.pool.start
with patch.object(modelo.pool, "start", side_effect=lambda t: (tareas_extra.append(t), _orig_start(t))):
    modelo.set_icon_size(120)
    for r in range(len(rutas_sld)):
        pm_peq = modelo.data(modelo.index(r), Qt.ItemDataRole.DecorationRole)
        assert max(pm_peq.width(), pm_peq.height()) == 120
    # _pix conserva los de 240 y _bytes cuadra con _pix
    assert all(max(pm.width(), pm.height()) == 240 for pm in modelo._pix.values())
    assert modelo.ram_bytes() == bytes_240
    assert modelo.ram_bytes() == sum(pm.width() * pm.height() * 4 for pm in modelo._pix.values())

    # Volvemos a agrandar a 240: se devuelven directamente desde _pix sin disco ni pool
    modelo.set_icon_size(240)
    assert not modelo._scaled_pix
    for r in range(len(rutas_sld)):
        pm_gr = modelo.data(modelo.index(r), Qt.ItemDataRole.DecorationRole)
        assert max(pm_gr.width(), pm_gr.height()) == 240

assert len(tareas_extra) == 0, "no debia relanzar tareas al encoger y volver a agrandar: %d" % len(tareas_extra)

# _placeholder guarda solo el tamano actual
for tam in (90, 140, 200, 260, 320):
    modelo.set_icon_size(tam)
    ph = modelo._placeholder()
    assert ph.width() == tam and len(modelo._ph) == 1, len(modelo._ph)
print("   encoger/agrandar sin re-leer disco, _bytes exacto y _ph de tamano 1 OK")


# =========================================================================== #
# 5. BACKUPS ROTATIVOS EN backups/ (MAXIMO 5) MANTENIENDO .bak
# =========================================================================== #
print("\n5. BACKUPS ROTATIVOS (MAX 5) + .bak")
dir_bak = TMP / "backups_test"
dir_bak.mkdir()
visor.STATE_FILE = dir_bak / "biblioteca.json"
visor.STATE_FILE.write_text(json.dumps({"folders": [], "categories": []}), encoding="utf-8")

for sesion in range(8):
    w_bak = visor.MainWindow()
    w_bak.folder_comments = {"/tmp/sesion_%d" % sesion: "texto %d" % sesion}
    w_bak.save_state()
    w_bak._closing = True
    w_bak.close()

bak_simple = visor.STATE_FILE.with_name(visor.STATE_FILE.name + ".bak")
assert bak_simple.exists(), "debe conservar biblioteca.json.bak"
copias = sorted((dir_bak / "backups").glob("biblioteca-*.json"))
assert len(copias) == 5, "debe rotar a maximo 5 copias: %d (%s)" % (len(copias), copias)
# Comprobamos que las 5 que quedan son las mas recientes (sesiones 2..6 guardadas antes de 3..7)
textos_copias = [c.read_text(encoding="utf-8") for c in copias]
assert any("sesion_6" in t for t in textos_copias), "falta la copia mas reciente"
assert not any("sesion_0" in t for t in textos_copias), "no borro las copias mas antiguas"
print("   5 copias rotativas conservadas + .bak intacto OK")


# =========================================================================== #
# 6. RELOCATE FOLDER: REAPUNTA TODAS LAS ESTRUCTURAS + CTRL+Z / CTRL+Y
# =========================================================================== #
print("\n6. RELOCATE FOLDER Y DESHACER CON CTRL+Z")
visor.STATE_FILE = TMP / "biblioteca_relocate.json"
visor.STATE_FILE.unlink(missing_ok=True)
vieja = TMP / "disco_viejo" / "Grupo1"
nueva = TMP / "disco_nuevo" / "Grupo1_movido"
hermana = TMP / "disco_viejo" / "Grupo10"      # prefijo parecido: NO debe tocarse

v_a0 = guardar_opaca(vieja / "Ana" / "e0.png", 200, 150, "#aa3344")
v_a1 = guardar_opaca(vieja / "Ana" / "e1.png", 200, 150, "#33aa44")
(vieja / "Luis").mkdir(parents=True, exist_ok=True)
(vieja / "Luis" / "clip.mp4").write_bytes(b"fake-video")
v_b0 = visor.canon_path(str(vieja / "Luis" / "clip.mp4"))
h_0 = guardar_opaca(hermana / "Otro" / "h0.png", 100, 100, "#777777")

# Copiamos el contenido real a la nueva ubicacion
shutil.copytree(vieja, nueva)
sv = visor.canon_path(str(vieja))
sn = visor.canon_path(str(nueva))
sh = visor.canon_path(str(hermana))
sv_ana = visor.canon_path(str(vieja / "Ana"))
sn_ana = visor.canon_path(str(nueva / "Ana"))
n_a0 = visor.canon_path(str(nueva / "Ana" / "e0.png"))
n_a1 = visor.canon_path(str(nueva / "Ana" / "e1.png"))
n_b0 = visor.canon_path(str(nueva / "Luis" / "clip.mp4"))

w_rel = visor.MainWindow()
w_rel.show()
w_rel.chk_recursive.setChecked(True)
w_rel.add_folders([sv, sh])
app.processEvents()

# Poblamos TODAS las estructuras posibles sobre 'vieja' y una de control sobre 'hermana'
vf = w_rel.create_virtual_folder("Curso 2026", color="#ff9500")
w_rel.reorder_folders([sv], vf["id"], "on")
w_rel.set_folder_color([sv], "#3fa34d")
w_rel.categories.append({"name": "Top", "color": "#2266cc", "images": [v_a0, h_0], "children": []})
w_rel.refresh_categories()
w_rel.edits[v_a0] = dict(visor.empty_edit(), rot=90)
w_rel.notes[v_a0] = {"grade": 9.0, "comment": "Excelente"}
w_rel.notes[h_0] = {"grade": 5.0}
w_rel.folder_comments[sv_ana] = "Muy buena entrega general"
rub = w_rel.rubric_store.put({
    "name": "Rubrica Relocate",
    "criteria": [{"name": "Idea", "weight": 100,
                  "levels": [{"name": "Bien", "points": 8, "text": "Correcta"}]}],
})
w_rel.folder_rubrics[sv_ana] = {"rubric": rub["id"], "scope": "student"}
w_rel.rubric_marks[sv_ana] = {"rubric": rub["id"], "levels": {"c1": "l1"}}
w_rel.folder_grades[sv_ana] = 8.0
w_rel.video_marks[v_b0] = [500, 1200]
w_rel.video_reviews[v_b0] = [{"frame": 5, "shapes": [], "comment": "Ojo aqui"}]
w_rel.video_arcs[v_b0] = [{"id": "arc1", "points": [[1, 2]]}]
w_rel.video_splines[v_b0] = [{"id": "sp1", "nodes": []}]
w_rel.removed.add(v_a1)
v_empty = visor.canon_path(str(vieja / "Ana" / ("Falta" + visor.EMPTY_EXT)))
n_empty = visor.canon_path(str(nueva / "Ana" / ("Falta" + visor.EMPTY_EXT)))
w_rel.empties.add(v_empty)
w_rel.folders_done.add(sv_ana)
w_rel.folders_auto.add(sv_ana)
w_rel.times[v_a0] = [[1_700_000_000, 120]]
w_rel.refresh_folders()
app.processEvents()

pasos_antes = len(w_rel._undo)
assert w_rel.relocate_folder(sv, sn) is True
assert len(w_rel._undo) == pasos_antes + 1, "debe ser un unico paso de deshacer"

# Verificamos TODAS las estructuras tras reubicar
assert sn in w_rel.folders and sv not in w_rel.folders and sh in w_rel.folders
assert visor.vfolder_real_folders(w_rel.virtual_folders[0]) == [sn]
assert w_rel.folder_colors.get(sn) == "#3fa34d" and sv not in w_rel.folder_colors
assert w_rel.cat_by_name("Top")["images"] == [n_a0, h_0]
assert n_a0 in w_rel.edits and v_a0 not in w_rel.edits and w_rel.edits[n_a0]["rot"] == 90
assert w_rel.notes.get(n_a0) == {"grade": 9.0, "comment": "Excelente"} and v_a0 not in w_rel.notes
assert w_rel.notes.get(h_0) == {"grade": 5.0}, "la carpeta hermana con prefijo parecido no debe tocarse"
assert w_rel.folder_comments.get(sn_ana) == "Muy buena entrega general" and sv_ana not in w_rel.folder_comments
assert w_rel.folder_rubrics.get(sn_ana) == {"rubric": rub["id"], "scope": "student"}
assert w_rel.rubric_marks.get(sn_ana) == {"rubric": rub["id"], "levels": {"c1": "l1"}}
assert w_rel.folder_grades.get(sn_ana) == 8.0
assert w_rel.video_marks.get(n_b0) == [500, 1200]
assert w_rel.video_reviews.get(n_b0) == [{"frame": 5, "shapes": [], "comment": "Ojo aqui"}]
assert w_rel.video_arcs.get(n_b0) == [{"id": "arc1", "points": [[1, 2]]}]
assert w_rel.video_splines.get(n_b0) == [{"id": "sp1", "nodes": []}]
assert n_a1 in w_rel.removed and v_a1 not in w_rel.removed
assert n_empty in w_rel.empties and v_empty not in w_rel.empties
assert sn_ana in w_rel.folders_done and sv_ana not in w_rel.folders_done
assert sn_ana in w_rel.folders_auto and sv_ana not in w_rel.folders_auto
assert w_rel.times.get(n_a0) == [[1_700_000_000, 120]] and v_a0 not in w_rel.times

# Ctrl+Z deshace TODO limpiamente
w_rel.undo()
assert sv in w_rel.folders and sn not in w_rel.folders
assert visor.vfolder_real_folders(w_rel.virtual_folders[0]) == [sv]
assert w_rel.folder_colors.get(sv) == "#3fa34d" and sn not in w_rel.folder_colors
assert w_rel.cat_by_name("Top")["images"] == [v_a0, h_0]
assert v_a0 in w_rel.edits and n_a0 not in w_rel.edits
assert w_rel.notes.get(v_a0) == {"grade": 9.0, "comment": "Excelente"} and n_a0 not in w_rel.notes
assert w_rel.folder_comments.get(sv_ana) == "Muy buena entrega general"
assert w_rel.folder_rubrics.get(sv_ana) == {"rubric": rub["id"], "scope": "student"}
assert w_rel.rubric_marks.get(sv_ana) == {"rubric": rub["id"], "levels": {"c1": "l1"}}
assert w_rel.folder_grades.get(sv_ana) == 8.0
assert w_rel.video_marks.get(v_b0) == [500, 1200]
assert w_rel.video_reviews.get(v_b0) == [{"frame": 5, "shapes": [], "comment": "Ojo aqui"}]
assert v_a1 in w_rel.removed and n_a1 not in w_rel.removed
assert v_empty in w_rel.empties and n_empty not in w_rel.empties
assert sv_ana in w_rel.folders_done and sn_ana not in w_rel.folders_done
assert sv_ana in w_rel.folders_auto and sn_ana not in w_rel.folders_auto
assert w_rel.times.get(v_a0) == [[1_700_000_000, 120]] and n_a0 not in w_rel.times

# Ctrl+Y rehace limpiamente
w_rel.redo()
assert sn in w_rel.folders and n_a0 in w_rel.notes and n_a0 in w_rel.times

# ask_relocate_folder via QFileDialog
w_rel.undo()
with patch.object(visor.QFileDialog, "getExistingDirectory", return_value=sn):
    assert w_rel.ask_relocate_folder(sv) is True
assert sn in w_rel.folders

w_rel._closing = True
w_rel.close()
print("   relocate_folder reapunta todas las estructuras y Ctrl+Z/Ctrl+Y OK")

print("\nOPTIMIZACION CORE OK")
sys.stdout.flush()
os._exit(0)
