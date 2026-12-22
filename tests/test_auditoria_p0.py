# -*- coding: utf-8 -*-
"""Pruebas de regresion de la auditoria P0 (Bloque 1):
1. Comentario general, nota de entrega y desglose de rubrica en notas y PDFs + modo compacto.
2. Continuacion de comentarios largos en write_selection_pdf sin truncado silencioso.
3. Progreso modal cancelable y sin reentrancia en write_folder_pdfs.
4. Aislamiento deepcopy en FullRenderTask (sin carrera con el hilo principal).
5. Filtrado de archivos ocultos (._* / .*) en scan_folder y build_tree.
6. Escritura atomica en interfaz.json.
7. Sincronizacion _pending / _running / _inflight en ThumbModel.set_icon_size().
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "auditoria_p0"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QProgressDialog

try:
    from PySide6.QtPdf import QPdfDocument
except ImportError:                                  # pragma: no cover
    QPdfDocument = None

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"
visor.RUBRIC_FILE = TMP / "rubricas_de_pruebas.json"
visor.UI_SCALE_FILE = TMP / "interfaz.json"


def paginas_pdf(ruta) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", Path(ruta).read_bytes()))


def texto_pdf(ruta) -> list[str]:
    assert QPdfDocument is not None, "Se esperaba PySide6.QtPdf para verificar el texto del PDF"
    doc = QPdfDocument()
    doc.load(str(ruta))
    # PDFium a veces inserta \r\n intra-palabra junto a imagenes XObject a 300 dpi
    return [doc.getAllText(i).text() for i in range(doc.pageCount())]


def sin_cortes(t: str) -> str:
    return re.sub(r"\r?\n", "", t)


def guardar_img(ruta: Path, w: int = 300, h: int = 200, color: str = "#336699"):
    im = QImage(w, h, QImage.Format.Format_RGB32)
    im.fill(QColor(color))
    assert im.save(str(ruta))
    return visor.canon_path(str(ruta))


# =========================================================================== #
# 1. FILTRO DE ARCHIVOS OCULTOS (._* / .*) EN scan_folder Y build_tree
# =========================================================================== #
print("1. FILTRO DE ARCHIVOS OCULTOS EN scan_folder Y build_tree")
dir_usb = TMP / "usb"
(dir_usb / "Alumno").mkdir(parents=True)
(dir_usb / "SoloFantasma").mkdir(parents=True)
real1 = guardar_img(dir_usb / "foto.jpg")
guardar_img(dir_usb / "._foto.jpg")
guardar_img(dir_usb / ".oculta.png")
real2 = guardar_img(dir_usb / "Alumno" / "lamina.png")
guardar_img(dir_usb / "Alumno" / "._lamina.png")
guardar_img(dir_usb / "SoloFantasma" / "._fantasma.jpg")

exts = {".jpg", ".png"}
assert visor.scan_folder(str(dir_usb), False, exts) == [real1]
assert visor.scan_folder(str(dir_usb), True, exts) == [real1, real2]
arbol = visor.build_tree(str(dir_usb), exts, tipos={"image": exts})
assert arbol["own"] == 1 and arbol["total"] == 2, arbol
assert arbol["kinds_own"]["image"] == 1 and arbol["kinds"]["image"] == 2, arbol
assert [h["name"] for h in arbol["children"]] == ["Alumno"], arbol["children"]
print("   ._* y .* ignorados en scan_folder (recursivo y plano) y build_tree")


# =========================================================================== #
# 2. ESCRITURA ATOMICA EN interfaz.json
# =========================================================================== #
print("\n2. ESCRITURA ATOMICA EN interfaz.json")
visor.forget_ipad_prefs()
tmps_vistos = []
_orig_replace = Path.replace


def _vigilar_replace(self_p, target):
    if self_p.name.endswith(".json.tmp"):
        tmps_vistos.append((self_p.name, Path(target).name, self_p.exists()))
    return _orig_replace(self_p, target)


with patch.object(Path, "replace", _vigilar_replace):
    visor.save_ui_scale(1.25)
    assert visor.save_player_scale(1.6)
    assert visor.save_ipad_pref("palm", "pencil")

assert len(tmps_vistos) == 3, tmps_vistos
assert all(src == "interfaz.json.tmp" and dst == "interfaz.json" and existio
           for src, dst, existio in tmps_vistos), tmps_vistos
assert not (TMP / "interfaz.json.tmp").exists(), "no debe quedar .json.tmp suelto"
leido = json.loads(visor.UI_SCALE_FILE.read_text(encoding="utf-8"))
assert leido["scale"] == 1.25 and leido["player_buttons"] == 1.6 and leido["palm"] == "pencil"
# error de escritura: devuelve False sin romper el archivo previo
anterior = visor.UI_SCALE_FILE.read_text(encoding="utf-8")
visor.UI_SCALE_FILE = TMP / "no_existe_dir" / "interfaz.json"
assert not visor.save_player_scale(2.0)
assert not visor.save_ipad_pref("hold", False)
visor.UI_SCALE_FILE = TMP / "interfaz.json"
assert visor.UI_SCALE_FILE.read_text(encoding="utf-8") == anterior
print("   _write_ui_file escribe a .json.tmp y hace replace en las tres funciones")


# =========================================================================== #
# 3. CONDICION DE CARRERA EN FullRenderTask (deepcopy)
# =========================================================================== #
print("\n3. AISLAMIENTO deepcopy EN FullRenderTask")
src_img = QImage(80, 60, QImage.Format.Format_RGB32)
src_img.fill(QColor("#224466"))
receta = dict(visor.empty_edit(),
              draw=[{"tipo": "trazo", "puntos": [[1.0, 2.0], [10.0, 20.0]],
                     "color": "#ff0000", "grosor": 3, "alpha": 255}],
              capas=[{"id": "c1", "name": "Capa 1", "visible": True, "opacity": 1.0}])
sigs = visor.EditorSignals()
tarea = visor.FullRenderTask(7, src_img, receta, 1.0, sigs)
# mutaciones concurrentes desde el hilo principal tras crear la tarea
receta["draw"][0]["puntos"][0][0] = 999.0
receta["draw"].append({"tipo": "rect", "puntos": [[0, 0], [5, 5]], "color": "#00ff00", "grosor": 2})
receta["capas"][0]["visible"] = False
assert len(tarea.edit["draw"]) == 1, tarea.edit["draw"]
assert tarea.edit["draw"][0]["puntos"][0][0] == 1.0, tarea.edit["draw"]
assert tarea.edit["capas"][0]["visible"] is True, tarea.edit["capas"]
recibido = []
sigs.rendered.connect(lambda tok, im: recibido.append((tok, im)))
tarea.run()
assert len(recibido) == 1 and recibido[0][0] == 7 and not recibido[0][1].isNull()
print("   FullRenderTask aisla draw y capas con deepcopy")


# =========================================================================== #
# 4. COMENTARIO GENERAL, NOTA DE ENTREGA Y RUBRICA EN NOTAS Y PDFs
# =========================================================================== #
print("\n4. COMENTARIO GENERAL, NOTA DE ENTREGA Y DESGLOSE DE RUBRICA")
clase = TMP / "Clase"
(clase / "Ana").mkdir(parents=True)
(clase / "Luis").mkdir(parents=True)
(clase / "Marta").mkdir(parents=True)
a0 = guardar_img(clase / "Ana" / "e0.png", 300, 200, "#c0392b")
a1 = guardar_img(clase / "Ana" / "e1.png", 200, 300, "#2980b9")
l0 = guardar_img(clase / "Luis" / "e0.png", 300, 200, "#27ae60")
m0 = guardar_img(clase / "Marta" / "e0.png", 300, 200, "#8e44ad")
ana = visor.canon_path(str(clase / "Ana"))
luis = visor.canon_path(str(clase / "Luis"))
marta = visor.canon_path(str(clase / "Marta"))

win = visor.MainWindow()
win.show()
win.chk_recursive.setChecked(True)
win.add_folders([str(clase)])
app.processEvents()

rub = win.rubric_store.put({
    "name": "Rubrica P0",
    "criteria": [
        {"name": "Composicion", "weight": 50,
         "levels": [{"name": "Bajo", "points": 2, "text": "Falta equilibrio."},
                    {"name": "Alto", "points": 10, "text": "Muy equilibrada."}]},
        {"name": "Luz", "weight": 50,
         "levels": [{"name": "Bajo", "points": 2, "text": "Muy plana."},
                    {"name": "Alto", "points": 10, "text": "Gran contraste."}]},
    ],
})

# Ana: solo comentario general (sin nota de entrega ni rubrica ni notas en archivos)
win.folder_comments[ana] = "Muy buena evolucion esta semana, Ana."
filas_ana = win.notes_export_rows([a0, a1])
assert len(filas_ana) == 1 and filas_ana[0]["student"] is True, filas_ana
assert filas_ana[0]["folder"] == "Ana" and filas_ana[0]["grade"] is None
assert filas_ana[0]["comment"] == "Muy buena evolucion esta semana, Ana."

# Luis: rubrica de entrega completa + comentario general
win.assign_rubric(luis, rub["id"], "student")
ctx_luis = win.rubric_context(l0)
win.set_rubric_levels(ctx_luis, {"c1": "l2", "c2": "l1"})
win.folder_comments[luis] = "Entrega correcta pero revisa la luz."

# Marta: rubrica por archivo (en m0 sin pegar a comentario, y comprobaremos tambien con Add to comment)
win.assign_rubric(marta, rub["id"], "file")
ctx_m0 = win.rubric_context(m0)
win.set_rubric_levels(ctx_m0, {"c1": "l2", "c2": "l2"})
win.notes[m0]["comment"] = "Lamina impecable."

# Exportacion por alumno: Ana (solo comentario general), Luis (nota+rubrica+comentario), Marta (rubrica archivo)
salida_alumnos = TMP / "pdfs_alumnos"
salida_alumnos.mkdir()
plan = win.folder_pdf_plan([a0, a1, l0, m0])
hechos = win.write_folder_pdfs(plan, str(salida_alumnos))
por_nombre = {os.path.basename(h): h for h in hechos}
assert set(por_nombre) == {"Ana.pdf", "Luis.pdf", "Marta.pdf"}, por_nombre

# Ana: 1 portada (comentario general) + 2 imagenes = 3 paginas
assert paginas_pdf(por_nombre["Ana.pdf"]) == 3, paginas_pdf(por_nombre["Ana.pdf"])
if QPdfDocument is not None:
    tx_ana = texto_pdf(por_nombre["Ana.pdf"])
    assert "Ana" in tx_ana[0] and "Muy buena evolucion esta semana, Ana." in tx_ana[0], tx_ana[0]
    assert "1 / 3" in tx_ana[0] and "3 / 3" in tx_ana[2], tx_ana

# Luis: 1 portada (nota 6 + comentario general + desglose rubrica) + 1 con la tabla de la
# rubrica (3.4.0) + 1 imagen = 3 paginas
assert paginas_pdf(por_nombre["Luis.pdf"]) == 3, paginas_pdf(por_nombre["Luis.pdf"])
if QPdfDocument is not None:
    tx_luis = texto_pdf(por_nombre["Luis.pdf"])
    assert "Luis" in tx_luis[0] and "6" in tx_luis[0], tx_luis[0]
    assert "Entrega correcta pero revisa la luz." in tx_luis[0], tx_luis[0]
    assert "Composicion: Alto (10/10)" in tx_luis[0] and "Luz: Bajo (2/10)" in tx_luis[0], tx_luis[0]

# Marta: sin datos de entrega no hay portada: m0, con comentario + desglose de su rubrica, y
# detras la tabla de esa rubrica (3.4.0) = 2 paginas
assert paginas_pdf(por_nombre["Marta.pdf"]) == 2, paginas_pdf(por_nombre["Marta.pdf"])
if QPdfDocument is not None:
    tx_marta = sin_cortes(texto_pdf(por_nombre["Marta.pdf"])[0])
    assert "Lamina impecable." in tx_marta, tx_marta
    assert "Composicion: Alto (10/10)" in tx_marta and "Luz: Alto (10/10)" in tx_marta, tx_marta

# Si ya se pego con Add to comment, no debe duplicar la rubrica en el PDF
assert win.rubric_to_comment(ctx_m0)
marta_dup = TMP / "marta_nodup.pdf"
win.write_selection_pdf([m0], str(marta_dup))
if QPdfDocument is not None:
    tx_nodup = sin_cortes(texto_pdf(marta_dup)[0])
    assert tx_nodup.count("Composicion: Alto (10/10)") == 1, tx_nodup

# Sin show_grade ni show_comment, no se pinta pagina de portada ni comentario
salida_limpia = TMP / "pdfs_limpios"
salida_limpia.mkdir()
hechos_limpios = win.write_folder_pdfs(
    plan, str(salida_limpia), show_grade=False, show_comment=False)
por_limpio = {os.path.basename(h): h for h in hechos_limpios}
assert paginas_pdf(por_limpio["Ana.pdf"]) == 2, "sin notas/comentarios no hay portada"
assert paginas_pdf(por_limpio["Luis.pdf"]) == 1
print("   notes_export_rows, portada de entrega, desglose sin duplicar y banderas ok")


# =========================================================================== #
# 5. CONTINUACION DE COMENTARIOS LARGOS SIN TRUNCADO SILENCIOSO
# =========================================================================== #
print("\n5. CONTINUACION DE COMENTARIOS LARGOS EN write_selection_pdf")
lineas_largas = ["Observacion %03d: revisar la composicion, la silueta y el contraste general." % i
                 for i in range(1, 131)]
lineas_largas.append("MARCA_FINAL_INTOCABLE_XYZ")
comentario_largo = "\n".join(lineas_largas)

pdf_cont = TMP / "comentario_largo.pdf"
visor.write_selection_pdf(
    [{"path": a0, "name": "lamina_larga.png", "grade": 7.5, "comment": comentario_largo},
     {"path": a1, "name": "segunda.png", "grade": 9.0, "comment": "Comentario corto."}],
    str(pdf_cont), "Prueba largo",
    summary={"student": "Ana", "grade": 8.0, "comment": "Resumen general corto."})

n_pags = paginas_pdf(pdf_cont)
assert n_pags >= 4, "portada + imagen1 + continuaciones + imagen2: %d" % n_pags
if QPdfDocument is not None:
    textos = [sin_cortes(t) for t in texto_pdf(pdf_cont)]
    assert len(textos) == n_pags
    todo = "\n".join(textos)
    todo_compacto = re.sub(r"\s+", "", todo)
    for marca in ("Observacion 001:", "Observacion 065:", "Observacion 130:",
                  "MARCA_FINAL_INTOCABLE_XYZ", "Comentario corto."):
        assert marca in todo or re.sub(r"\s+", "", marca) in todo_compacto, \
            "se perdio parte del comentario: %s" % marca
    assert any("lamina_larga.png (continued)" in t for t in textos[2:-1]), textos[2:-1]
    for i, t in enumerate(textos, 1):
        assert ("%d / %d" % (i, n_pags)) in t, (i, n_pags, t[-80:])
print("   %d paginas, texto completo sin truncar, cabecera (continued) y pie X / %d ok"
      % (n_pags, n_pags))


# =========================================================================== #
# 6. MODO COMPACTO EN PDF (PESO LIGERO) Y PERSISTENCIA
# =========================================================================== #
print("\n6. MODO COMPACTO EN PDF")
foto_grande = TMP / "foto_2400.png"
if visor.np is not None:
    rng = visor.np.random.default_rng(7)
    yy, xx = visor.np.mgrid[0:1600, 0:2400]
    r = visor.np.clip((xx / 2400 * 210 + 20 + rng.integers(-10, 11, (1600, 2400))), 0, 255).astype(visor.np.uint8)
    g = visor.np.clip((yy / 1600 * 190 + 30 + rng.integers(-10, 11, (1600, 2400))), 0, 255).astype(visor.np.uint8)
    b = visor.np.clip(((xx + yy) / 4000 * 220 + rng.integers(-10, 11, (1600, 2400))), 0, 255).astype(visor.np.uint8)
    rgb = visor.np.stack([r, g, b], axis=-1).copy()
    im_big = QImage(rgb.data, 2400, 1600, 2400 * 3, QImage.Format.Format_RGB888).copy()
else:
    im_big = QImage(2400, 1600, QImage.Format.Format_RGB32)
    pt = QPainter(im_big)
    for y in range(0, 1600, 8):
        for x in range(0, 2400, 8):
            pt.fillRect(x, y, 8, 8, QColor((x * 7 + y) % 256, (y * 5) % 256, (x + y) % 256))
    pt.end()
assert im_big.save(str(foto_grande))

pdf_normal = TMP / "normal.pdf"
pdf_compact = TMP / "compact.pdf"
visor.write_selection_pdf([{"path": str(foto_grande), "name": "foto_2400.png",
                            "grade": 8.0, "comment": "Bien."}], str(pdf_normal), "Normal")
visor.write_selection_pdf([{"path": str(foto_grande), "name": "foto_2400.png",
                            "grade": 8.0, "comment": "Bien."}], str(pdf_compact), "Compact",
                          compact=True)
tam_n, tam_c = pdf_normal.stat().st_size, pdf_compact.stat().st_size
assert paginas_pdf(pdf_normal) == paginas_pdf(pdf_compact) == 1
assert tam_c < tam_n * 0.4, "compact deberia pesar mucho menos (%d vs %d)" % (tam_c, tam_n)
# persistencia de pdf_compact en biblioteca.json
win.pdf_compact = True
win.save_state()
assert json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))["pdf_compact"] is True
win2 = visor.MainWindow()
assert win2.pdf_compact is True
win2._closing = True
win2.close()
print("   normal %d KB -> compacto %d KB (%.0f%%), preferencia guardada ok"
      % (tam_n // 1024, tam_c // 1024, 100.0 * tam_c / tam_n))


# =========================================================================== #
# 7. PROGRESO CANCELABLE Y MODAL EN write_folder_pdfs
# =========================================================================== #
print("\n7. PROGRESO MODAL CANCELABLE EN write_folder_pdfs")
salida_cancel = TMP / "pdfs_cancel"
salida_cancel.mkdir()
modalidades = []


class ProgresoQueCancelaAlPrimero(QProgressDialog):
    def setWindowModality(self, m):
        modalidades.append(m)
        super().setWindowModality(m)

    def setValue(self, v):
        super().setValue(v)
        if v >= 1:
            self.cancel()


with patch.object(visor, "QProgressDialog", ProgresoQueCancelaAlPrimero):
    parcial = win.write_folder_pdfs(plan, str(salida_cancel), con_progreso=True)

assert len(parcial) == 1, parcial
assert len(list(salida_cancel.glob("*.pdf"))) == 1
assert modalidades == [Qt.WindowModality.WindowModal], modalidades
print("   WindowModal y cancelacion limpia tras 1 de %d PDFs ok" % len(plan))


# =========================================================================== #
# 8. SINCRONIZACION _pending / _running / _inflight EN ThumbModel.set_icon_size
# =========================================================================== #
print("\n8. ThumbModel.set_icon_size NO DUPLICA TAREAS EN VUELO")
dir_thumbs = TMP / "thumbs"
dir_thumbs.mkdir()
rutas_t = [guardar_img(dir_thumbs / ("t%02d.png" % i), 120, 90) for i in range(6)]
modelo = visor.ThumbModel()
modelo.pool.setMaxThreadCount(2)            # 2 en vuelo, 4 en cola
lanzadas = []


class PoolFalso:
    """Captura tareas sin ejecutarlas hasta que decidamos completarlas."""

    def __init__(self, max_threads=2):
        self._max = max_threads

    def maxThreadCount(self):
        return self._max

    def start(self, task):
        lanzadas.append(task)


modelo.pool = PoolFalso(2)
modelo.set_paths(rutas_t)
for fila in range(len(rutas_t)):
    modelo.data(modelo.index(fila), Qt.ItemDataRole.DecorationRole)

assert len(lanzadas) == 2 and modelo._inflight == 2, (len(lanzadas), modelo._inflight)
en_vuelo = {t.path for t in lanzadas}
assert modelo._running == en_vuelo
assert len(modelo._queue) == 4 and len(modelo._pending) == 6

# cambiar el tamano de icono mientras esas 2 tareas siguen en vuelo
modelo.set_icon_size(220)
assert len(modelo._queue) == 0, "la cola pendiente se vacio"
assert modelo._running == en_vuelo, "las en vuelo siguen registradas"
assert modelo._pending == en_vuelo, "las en vuelo siguen en _pending, las de cola salieron"

# pedir de nuevo las rutas que siguen en vuelo NO debe lanzar duplicados
for p in en_vuelo:
    modelo.data(modelo.index(rutas_t.index(p)), Qt.ItemDataRole.DecorationRole)
assert len(lanzadas) == 2, "no se debe lanzar una segunda tarea para rutas en vuelo"

# al terminar las tareas en vuelo, se limpian _running/_pending/_inflight y se escalan al nuevo tamano
dummy = QImage(160, 120, QImage.Format.Format_RGB32)
dummy.fill(QColor("#112233"))
for t in list(lanzadas):
    modelo._on_thumb(t.path, visor.edit_signature(None), dummy)
assert modelo._inflight == 0 and not modelo._running and not modelo._pending
for p in en_vuelo:
    assert p in modelo._pix and max(modelo._pix[p].width(), modelo._pix[p].height()) == 220
print("   _running y _pending sincronizados; 0 tareas duplicadas en set_icon_size ok")

win._closing = True
win.close()
print("\nAUDITORIA P0 OK")
