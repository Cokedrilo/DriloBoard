# -*- coding: utf-8 -*-
"""Rubricas: el calculo de la nota, puntuar cada archivo o la entrega entera del
alumno, importar de un documento (contra un `claude` falso), el documento de
notas, la biblioteca exportada y las herramientas del MCP.

Nunca se llama a Claude de verdad: redaccion.json apunta (claude_path) a un
programa de pruebas que apunta lo que recibe y contesta lo que se le pida.
"""
import csv
import json
import os
import re
import shutil
import stat
import sys
import time
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "rubricas"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

try:
    from PySide6.QtPdf import QPdfDocument
except ImportError:                                  # el Qt de Windows no lo trae
    QPdfDocument = None

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.REWRITE_FILE = TMP / "redaccion.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"
visor.RUBRIC_FILE = TMP / "rubricas_de_pruebas.json"


def hojas_pdf(ruta) -> list[tuple[float, float]]:
    """(ancho, alto) de cada pagina, leidos del propio PDF: asi se comprueba
    igual donde no hay QtPdf."""
    return [tuple(float(n) for n in caja.split()[2:4]) for caja in re.findall(
        rb"/Type\s*/Page\b.*?/MediaBox\s*\[([^\]]*)\]", Path(ruta).read_bytes(), re.S)]


def foto_hoja(ruta, n: int, destino: Path, escala: int) -> None:
    """La pagina n en una imagen, para mirarla. No comprueba nada."""
    if QPdfDocument is None:
        return
    doc = QPdfDocument()
    doc.load(str(ruta))
    doc.render(n, doc.pagePointSize(n).toSize() * escala).save(str(destino))
    doc.close()


# --- el claude de mentira ------------------------------------------------------
MODO = TMP / "modo.json"
LLAMADAS = TMP / "llamadas.jsonl"
FALSO = TMP / ("claude_falso.py" if sys.platform.startswith("win") else "claude")
FALSO.write_text("""#!%s
import json, os, sys, time
modo = json.load(open(%r, encoding="utf-8"))
entrada = sys.stdin.buffer.read().decode("utf-8")
with open(%r, "a", encoding="utf-8") as f:
    f.write(json.dumps({"args": sys.argv[1:], "entrada": entrada, "cwd": os.getcwd(),
                        "archivos": sorted(os.listdir("."))[:20]}) + "\\n")
time.sleep(modo.get("espera", 0))
sys.stdout.buffer.write(modo.get("salida", "").encode("utf-8"))
sys.stderr.buffer.write(modo.get("error", "").encode("utf-8"))
sys.exit(modo.get("codigo", 0))
""" % (sys.executable, str(MODO), str(LLAMADAS)), encoding="utf-8")
FALSO.chmod(FALSO.stat().st_mode | stat.S_IEXEC)
if sys.platform.startswith("win"):
    lanzador = TMP / "claude.cmd"
    lanzador.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, FALSO), encoding="utf-8")
    FALSO = lanzador


def modo(**k):
    MODO.write_text(json.dumps(dict({"salida": "", "error": "", "codigo": 0,
                                     "espera": 0}, **k)), encoding="utf-8")


def llamadas():
    if not LLAMADAS.exists():
        return []
    return [json.loads(l) for l in LLAMADAS.read_text(encoding="utf-8").splitlines() if l]


def espera(cond, ms=15000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.005)
    return cond()


NIVELES = [("Insuficiente", 0), ("Suficiente", 5), ("Notable", 7.5), ("Excelente", 10)]


def criterio(nombre, peso, descriptores=True):
    return {"name": nombre, "weight": peso,
            "levels": [{"name": n, "points": p,
                        "text": "%s en %s." % (n, nombre.lower()) if descriptores else ""}
                       for n, p in NIVELES]}


CRUDA = {"name": "Lámina 3", "criteria": [criterio("Composición", 50), criterio("Color", 25),
                                           criterio("Acabado", 25, False)]}

print("0. LAS PIEZAS SUELTAS")
r = visor.clean_rubric(CRUDA)
assert r["name"] == "Lámina 3" and [c["id"] for c in r["criteria"]] == ["c1", "c2", "c3"], r
assert [l["id"] for l in r["criteria"][0]["levels"]] == ["l1", "l2", "l3", "l4"]
assert visor.clean_rubric(r) == r, "limpiarla otra vez la deja igual, con sus ids"
assert visor.clean_rubric({"criteria": []}) is None and visor.clean_rubric("x") is None
# sin peso, lo que vale su mejor nivel; puntos y pesos escritos como texto
suelta = visor.clean_rubric({"criteria": [
    {"name": "A", "levels": [{"name": "Mal", "points": "0"}, {"name": "Bien", "points": "4 pts"}]},
    {"name": "B", "weight": "60 %", "levels": [{"name": "Mal", "points": 0},
                                              {"name": "Bien", "points": "2,5"}]}]})
assert [c["weight"] for c in suelta["criteria"]] == [4.0, 60.0], suelta
assert suelta["criteria"][1]["levels"][1]["points"] == 2.5 and suelta["name"] == "Rubric"

st = visor.rubric_score(r, {})
assert st == {"grade": None, "chosen": 0, "total": 3, "complete": False, "rows": []}, st
st = visor.rubric_score(r, {"c1": "l4", "c2": "l2"})
assert st["grade"] is None and st["chosen"] == 2 and not st["complete"]
st = visor.rubric_score(r, {"c1": "l4", "c2": "l2", "c3": "l3"})
# 50 % de 10 + 25 % de 5 + 25 % de 7.5 = 5 + 1.25 + 1.875
assert st["complete"] and st["grade"] == 8.13, st
assert visor.rubric_score(r, {"c1": "l1", "c2": "l1", "c3": "l1"})["grade"] == 0
assert visor.rubric_score(r, {"c1": "l4", "c2": "l4", "c3": "l4"})["grade"] == 10
# puntos de cada criterio en su escala: 3/4 y 1/2, pesos 4 y 2 -> (3 + 1) / 6
escala = visor.clean_rubric({"criteria": [
    {"name": "A", "levels": [{"name": str(i), "points": i} for i in range(5)]},
    {"name": "B", "levels": [{"name": str(i), "points": i} for i in range(3)]},
    {"name": "Sin puntos", "levels": [{"name": "nada", "points": 0}]}]})
st = visor.rubric_score(escala, {"c1": "l4", "c2": "l2"})
assert st["total"] == 2 and st["complete"] and st["grade"] == 6.67, st
assert visor.rubric_line(st["rows"][0]) == "A: 3 (3/4)", visor.rubric_line(st["rows"][0])
lineas = visor.rubric_lines(r, {"c1": "l4", "c3": "l3"})
assert lineas == "Composición: Excelente (10/10). Excelente en composición.\n" \
                 "Acabado: Notable (7.5/10)", lineas
assert "Excelente en" not in visor.rubric_lines(r, {"c1": "l4"}, con_texto=False)
tabla = visor.rubric_html(r, {"c1": "l4"})
assert tabla.count("<tr>") == 3 and "50 %" in tabla and tabla.count("bgcolor") == 1, tabla

rub, error = visor.rubric_from_reply("```json\n%s\n```" % json.dumps(CRUDA))
assert error == "" and rub["name"] == "Lámina 3" and len(rub["criteria"]) == 3
assert rub["id"].startswith("r-") and rub["criteria"][0]["levels"][3]["points"] == 10
rub, error = visor.rubric_from_reply('{"error": "It is an invoice."}')
assert rub is None and "invoice" in error, error
assert visor.rubric_from_reply("No sé.")[0] is None
assert visor.rubric_from_reply('{"criteria": []}')[0] is None

orden, args = visor.claude_command("/x/claude", "sonnet", visor.RUBRIC_SYSTEM, "Read")
assert args[args.index("--tools") + 1] == "Read" and args[args.index("--allowedTools") + 1] == "Read"
assert args[args.index("--system-prompt") + 1] == visor.RUBRIC_SYSTEM
assert "--allowedTools" not in visor.claude_command("/x/claude", "sonnet")[1]
pr = visor.rubric_prompt(texto="Composición | 50 %")
assert "<document>\nComposición | 50 %\n</document>" in pr and "the document below" in pr
pr = visor.rubric_prompt(archivo="rubric.pdf")
assert '"rubric.pdf"' in pr and "Read tool" in pr and "<document>" not in pr
print("   limpiar, la nota por pesos y por puntos, las lineas, la respuesta de Claude y la orden")

print("1. EL TEXTO DE UN WORD, UN EXCEL Y UN HTML, SIN DEPENDENCIAS")
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
docx = TMP / "rubrica.docx"
with zipfile.ZipFile(docx, "w") as z:
    z.writestr("word/document.xml", (
        '<?xml version="1.0"?><w:document %s><w:body>'
        '<w:p><w:r><w:t>Rúbrica de la </w:t></w:r><w:r><w:t>lámina 3</w:t></w:r></w:p>'
        '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Criterio</w:t></w:r></w:p></w:tc>'
        '<w:tc><w:p><w:r><w:t>Excelente (10)</w:t></w:r></w:p></w:tc></w:tr>'
        '<w:tr><w:tc><w:p><w:r><w:t>Composición</w:t></w:r></w:p><w:p><w:r><w:t>50 %%</w:t></w:r></w:p></w:tc>'
        '<w:tc><w:p><w:r><w:t>Equilibrada</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        '</w:body></w:document>') % W)
texto = visor.docx_text(str(docx))
assert texto == "Rúbrica de la lámina 3\nCriterio | Excelente (10)\nComposición / 50 % | Equilibrada", texto
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
xlsx = TMP / "rubrica.xlsx"
with zipfile.ZipFile(xlsx, "w") as z:
    z.writestr("xl/sharedStrings.xml", '<sst %s><si><t>Criterio</t></si><si><t>Excelente</t></si>'
               '<si><r><t>Compo</t></r><r><t>sición</t></r></si></sst>' % S)
    z.writestr("xl/worksheets/sheet1.xml", (
        '<worksheet %s><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
        '<c r="C1" t="s"><v>1</v></c></row><row r="2"><c r="A2" t="s"><v>2</v></c>'
        '<c r="B2"><v>50</v></c><c r="C2" t="inlineStr"><is><t>Equilibrada</t></is></c></row>'
        '</sheetData></worksheet>') % S)
texto = visor.xlsx_text(str(xlsx))
assert texto == "Criterio |  | Excelente\nComposición | 50 | Equilibrada", texto
pagina = TMP / "rubrica.html"
pagina.write_text("<html><style>td{color:red}</style><table><tr><td>Composici&oacute;n</td>"
                  "<td>50 %</td></tr><tr><td>Color</td><td>25 %</td></tr></table></html>",
                  encoding="utf-8")
texto = visor.rubric_file_text(str(pagina))
assert "Composición | 50 % |" in texto and "Color | 25 % |" in texto and "red" not in texto, texto
assert visor.rubric_file_text(str(docx)).startswith("Rúbrica de la lámina 3")
print("   las tablas salen fila a fila, con las celdas separadas")

# --- una clase con dos alumnos -------------------------------------------------
img = QImage(40, 30, QImage.Format.Format_RGB32)
img.fill(QColor("#336699"))
clase = TMP / "Clase"
rutas = {}
for alumno in ("Ana", "Luis"):
    (clase / alumno).mkdir(parents=True)
    rutas[alumno] = []
    for k in range(2):
        p = clase / alumno / ("e%d.png" % k)
        img.save(str(p))
        rutas[alumno].append(visor.canon_path(str(p)))
ana, luis = (visor.canon_path(str(clase / a)) for a in ("Ana", "Luis"))
raiz = visor.canon_path(str(clase))

win = visor.MainWindow()
win.show()
win.chk_recursive.setChecked(True)
win.add_folders([str(clase)])
app.processEvents()
ed = win.note_editor
assert win.rubric_store.rubrics == [], "las pruebas no leen las rubricas de verdad"


def elige_archivo(p):
    win.view.setCurrentIndex(win.model.index(win.model.paths().index(p), 0))
    app.processEvents()


def elige_carpeta(f):
    win.view.setCurrentIndex(win.model.index(-1, 0))
    for it in win.folder_tree.all_items():
        it.setSelected(it.data(0, Qt.ItemDataRole.UserRole) == f)
    app.processEvents()
    win.view.setCurrentIndex(win.model.index(-1, 0))
    win.sync_note_panel()
    app.processEvents()


print("2. GUARDAR RUBRICAS")
R = win.rubric_store.put(CRUDA)
assert win.rubric_store.get(R["id"]) == R and win.rubric_store.by_name("lámina 3") == R
otra = win.rubric_store.put(dict(CRUDA))
assert otra["name"] == "Lámina 3 (2)" and otra["id"] != R["id"], "dos con el mismo nombre no"
win.rubric_store.remove(otra["id"])
assert visor.RubricStore(visor.RUBRIC_FILE).rubrics == [R], "se guardan en su archivo"
print("   en rubricas.json, aparte de la biblioteca")

print("3. LA RUBRICA DE LA CLASE PUNTUA CADA ARCHIVO")
a0, a1 = rutas["Ana"]
ctx = win.rubric_context(a0)
assert ctx["rubric"] is None and ctx["home"] == raiz and ctx["target"] is None, ctx
assert win.assign_rubric(raiz, R["id"], "file") and not win.assign_rubric(raiz, R["id"], "file")
ctx = win.rubric_context(a0)
assert ctx["rubric"] == R and ctx["scope"] == "file" and ctx["target"] == a0 \
    and ctx["folder"] == raiz and ctx["student"] == ana, ctx
pasos = len(win._undo)
assert win.score_rubric(ctx, "c1", "l4") and win.score_rubric(ctx, "c2", "l2")
assert "grade" not in (win.notes.get(a0) or {}), "a medias no hay nota"
assert win.score_rubric(ctx, "c3", "l3")
assert win.notes[a0]["grade"] == 8.13 and len(win._undo) == pasos + 3
assert win.rubric_marks[a0] == {"rubric": R["id"], "levels": {"c1": "l4", "c2": "l2", "c3": "l3"}}
assert not win.score_rubric(ctx, "c3", "l3", alternar=False), "el mismo nivel no cambia nada"
# el mismo otra vez lo quita: queda a medias y la nota no se toca
assert win.score_rubric(ctx, "c3", "l3") and win.notes[a0]["grade"] == 8.13
assert win.rubric_levels(ctx) == {"c1": "l4", "c2": "l2"}
win.undo()
assert win.rubric_levels(win.rubric_context(a0)) == {"c1": "l4", "c2": "l2", "c3": "l3"}
# retocar la nota a mano no borra lo elegido
assert win.set_rubric_grade(ctx, 8.5) and win.notes[a0]["grade"] == 8.5
assert win.rubric_levels(ctx)["c1"] == "l4"
assert win.rubric_breakdown(a0) == \
    "Composición: Excelente (10/10)\nColor: Suficiente (5/10)\nAcabado: Notable (7.5/10)"
# el PDF de ese archivo lleva la tabla de la rubrica detras de su pagina
pdf1 = TMP / "con_tabla.pdf"
assert win.write_selection_pdf([a0], str(pdf1))
hojas = hojas_pdf(pdf1)
assert len(hojas) == 2, "la imagen y la tabla de la rubrica: %s" % hojas
assert hojas[1][0] > hojas[1][1], "la tabla va apaisada: %s" % hojas
assert win.rubric_table(a0)["levels"] == {"c1": "l4", "c2": "l2", "c3": "l3"}
assert win.rubric_table(a0)["grade"] == 8.5, "la nota del archivo, retocada a mano"
foto_hoja(pdf1, 1, TMP / "tabla_p2.png", 3)
# sin comentarios (show_comment=False) no se anade; un archivo sin rubrica, tampoco
pdf2 = TMP / "sin_comentarios.pdf"
assert win.write_selection_pdf([a0], str(pdf2), show_comment=False)
assert len(hojas_pdf(pdf2)) == 1
assert win.rubric_table(a1) is None
# a medias: la tabla sale con lo elegido y avisa de lo que falta
win.rubric_marks[a0]["levels"].pop("c3")
pdf3 = TMP / "a_medias.pdf"
assert win.write_selection_pdf([a0], str(pdf3))
assert len(hojas_pdf(pdf3)) == 2
win.rubric_marks[a0]["levels"]["c3"] = "l3"
print("   el PDF lleva la tabla de la rubrica")
# al comentario, con los descriptores; el que ya habia se queda
win.notes[a0]["comment"] = "Buen trabajo."
assert win.rubric_to_comment(ctx)
assert win.notes[a0]["comment"] == "Buen trabajo.\n" + visor.rubric_lines(R, win.rubric_levels(ctx))
assert "Suficiente en color." in win.notes[a0]["comment"]
# Clear quita lo elegido y la nota, y deja el comentario
assert win.clear_rubric(ctx)
assert a0 not in win.rubric_marks and "grade" not in win.notes[a0] and win.notes[a0]["comment"]
assert not win.clear_rubric(ctx)
win.undo()
assert win.notes[a0]["grade"] == 8.5 and a0 in win.rubric_marks
print("   un nivel por criterio, la nota al completarla, deshacer, retoque, comentario y borrar")

print("4. EL PANEL: CLICS Y TECLADO")
elige_archivo(a1)
win.show_rubric()
app.processEvents()
panel = win.rubric_window.panel
assert panel.ctx["target"] == a1 and len(panel.cells) == 12 and len(panel.rows) == 3
assert panel.lbl_target.text() == "e1.png" and panel.cmb_rubric.currentData() == R["id"]
assert panel.cmb_scope.currentData() == "file" and "Clase" in panel.lbl_folder.text()
assert panel.spn.value() < 0 and not panel.b_comment.isEnabled() and not panel.b_clear.isEnabled()
panel.cells[("c1", "l3")].clicked.emit()
app.processEvents()
assert panel.cells[("c1", "l3")].on and not panel.cells[("c1", "l4")].on
assert panel.lbl_status.text() == "1 of 3 criteria" and panel.current == "c2", panel.current


def tecla(k):
    panel.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))
    app.processEvents()


tecla(Qt.Key.Key_4)                 # el nivel 4 del criterio resaltado, y pasa al siguiente
assert win.rubric_levels(panel.ctx) == {"c1": "l3", "c2": "l4"} and panel.current == "c3"
tecla(Qt.Key.Key_Up)
assert panel.current == "c2"
tecla(Qt.Key.Key_Down)
tecla(Qt.Key.Key_2)
assert win.notes[a1]["grade"] == 7.5, win.notes[a1]      # 3.75 + 2.5 + 1.25
assert "Rubric: <b>7.5</b>" in panel.lbl_status.text() and panel.spn.value() == 7.5
assert ed.spn.value() == 7.5, "la nota de siempre tambien la ensena"
panel.spn.setValue(8)
assert win.notes[a1]["grade"] == 8 and "adjusted by hand" in panel.lbl_status.text()
elige_archivo(a0)                   # el panel sigue al archivo de la rejilla
assert panel.ctx["target"] == a0 and panel.cells[("c1", "l4")].on and panel.spn.value() == 8.5
visor.apply_blind(True)
panel.refresh()
assert panel.lbl_target.text() == "Blind marking: name hidden" and panel.lbl_target.toolTip() == ""
visor.apply_blind(False)
print("   el panel marca lo elegido, sigue a la rejilla y calla el nombre en modo ciego")

print("5. LA ENTREGA ENTERA DEL ALUMNO")
l0, l1 = rutas["Luis"]
assert win.assign_rubric(luis, R["id"], "student"), "la de la carpeta del alumno manda sobre la de la clase"
ctx = win.rubric_context(l0)
assert ctx["scope"] == "student" and ctx["target"] == luis and ctx["folder"] == luis, ctx
assert win.rubric_context(None, luis)["target"] == luis
assert win.rubric_context(None, raiz)["target"] is None, "la carpeta de la clase no es de nadie"
assert win.rubric_context(a0)["scope"] == "file", "los demas siguen con la de la clase"
elige_carpeta(luis)
assert panel.ctx["target"] == luis and panel.lbl_target.text() == "Luis  ·  whole submission"
assert panel.cmb_scope.currentData() == "student"
hechos = win.marking_progress()["done"]
assert win.set_rubric_levels(ctx, {"c1": "l2", "c2": "l2", "c3": "l2"})
assert win.folder_grades == {luis: 5.0} and l0 not in win.notes and l1 not in win.notes
assert win.rubric_grade(ctx) == 5.0 and win.folder_grade_of(luis) == 5.0
assert "Luis · 5 / 10" in ed.tabs.tabText(1), ed.tabs.tabText(1)
assert win.folder_fully_graded(luis) and win.marking_progress()["done"] == hechos + 1
assert win._folder_avg(win.tree_of(luis)) == 5.0
# en la clase: la entrega de Luis y los dos archivos de Ana -> (5 + 8.5 + 8) / 3
assert win._folder_avg(win.tree_of(raiz)) == 7.17, win._folder_avg(win.tree_of(raiz))
assert win.rubric_to_comment(ctx) and win.folder_comments[luis].startswith("Composición: Suficiente")
win.undo()
assert luis not in win.folder_comments
win.undo()
assert win.folder_grades == {} and luis not in win.rubric_marks, "deshacer quita la nota de la entrega"
win.redo()
assert win.folder_grades == {luis: 5.0}
# el PDF del alumno: sus archivos y, tras el resumen de portada, la tabla de la entrega
resumen = win.student_pdf_summary(luis, "Luis")
assert resumen["rubric_table"]["grade"] == 5.0
pdf4 = TMP / "alumno.pdf"
win.write_folder_pdfs([("Luis", luis, [l0, l1])], "", destinos=[str(pdf4)])
hojas = hojas_pdf(pdf4)
assert len(hojas) == 4, "resumen + tabla + 2 archivos: %s" % hojas
assert hojas[0][1] > hojas[0][0] and hojas[1][0] > hojas[1][1], "el resumen y, detras, la tabla"
foto_hoja(pdf4, 1, TMP / "tabla_alumno.png", 2)
# cambiar la rubrica de la carpeta desde el panel
panel.cmb_scope.setCurrentIndex(panel.cmb_scope.findData("file"))
panel.cmb_scope.activated.emit(panel.cmb_scope.currentIndex())
assert win.folder_rubrics[luis] == {"rubric": R["id"], "scope": "file"}
win.undo()
assert win.folder_rubrics[luis]["scope"] == "student"
print("   una nota por alumno, que cuenta en el progreso, la media y el comentario general")

print("6. EL DOCUMENTO DE NOTAS LLEVA EL DESGLOSE")
elige_carpeta(raiz)
filas = win.notes_export_rows(list(win.model.paths()))
assert [f["name"] for f in filas] == ["e0.png", "e1.png", "Whole submission"], filas
assert filas[0]["rubric"].startswith("Composición: Excelente (10/10)")
entrega = filas[2]
assert entrega["student"] and entrega["folder"] == "Luis" and entrega["grade"] == 5.0 \
    and entrega["thumb"] == l0 and entrega["path"] == luis
assert visor.notes_summary(filas).startswith("2 files  ·  1 submission  ·  3 graded"), \
    visor.notes_summary(filas)
salida = TMP / "notas.csv"
win.write_notes(filas, str(salida))
crudo = salida.read_text(encoding="utf-8-sig")
lineas = list(csv.reader(crudo.splitlines(), delimiter=";" if ";" in crudo.splitlines()[0] else ","))
assert lineas[0] == ["Folder", "File", "Grade", "Comment", "Path", "Rubric"], lineas[0]
assert lineas[3][0] == "Luis" and lineas[3][1] == "Whole submission" and \
    lineas[3][5] == "Composición: Suficiente (5/10); Color: Suficiente (5/10); Acabado: Suficiente (5/10)"
# sin rubricas el documento es el de siempre: sin la columna
sin = visor.notes_rows([a0], {a0: {"grade": 7.0}})
win.write_notes(sin, str(TMP / "sin.csv"))
assert "Rubric" not in (TMP / "sin.csv").read_text(encoding="utf-8-sig").splitlines()[0]
assert visor.notes_summary(sin) == "1 file  ·  1 graded  ·  average 7"
for ext in (".pdf", ".docx"):
    destino = TMP / ("notas" + ext)
    win.write_notes(filas, str(destino))
    assert destino.stat().st_size > 1000
with zipfile.ZipFile(TMP / "notas.docx") as z:
    xml = z.read("word/document.xml").decode("utf-8")
assert "Composición: Suficiente (5/10)" in xml and "Whole submission" in xml
assert "Acabado: Notable (7.5/10)" in visor.notes_html(filas, "t", "s", [img] * 3)
print("   una columna en el CSV y unas lineas en el PDF y el Word; la entrega, en su fila")

print("7. SE GUARDA, Y VIAJA CON LA BIBLIOTECA EXPORTADA")
win.save_state()
data = json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))
assert data["folder_rubrics"] == {raiz: {"rubric": R["id"], "scope": "file"},
                                  luis: {"rubric": R["id"], "scope": "student"}}
assert data["folder_grades"] == {luis: 5.0} and set(data["rubric_marks"]) == {a0, a1, luis}
exportada = visor.build_export(win.folders, win.categories, win.edits, notes=win.notes)
exportada.update(win.rubric_export(exportada["raiz"]))
assert exportada["rubrics"] == [R] and exportada["folder_grades"] == {"Luis": 5.0}, exportada
assert set(exportada["rubric_marks"]) == {"Ana/e0.png", "Ana/e1.png", "Luis"}
otro = visor.MainWindow()
assert otro.folder_grades == {luis: 5.0} and otro.rubric_marks == win.rubric_marks, \
    "al abrir, todo vuelve"
assert otro.rubric_context(l0)["target"] == luis
otro.rubric_store.rubrics = []                       # otro equipo: sin esa rubrica
otro.folder_rubrics, otro.rubric_marks, otro.folder_grades = {}, {}, {}
otro.apply_import(exportada, exportada["raiz"], reemplazar=False)
assert otro.rubric_store.get(R["id"]) == R, "la rubrica viene en el archivo"
assert otro.folder_grades == {luis: 5.0} and otro.rubric_marks == win.rubric_marks
assert otro.folder_rubrics == win.folder_rubrics
otro._closing = True
otro.close()
win.rubric_store.load()
print("   biblioteca.json, y el .driloboard con sus rubricas y rutas portables")

print("8. IMPORTAR: CLAUDE LEE EL DOCUMENTO Y SE REVISA ANTES DE GUARDAR")
visor.save_rewrite_settings({"claude_path": str(FALSO), "model": "opus"})
gestor = visor.RubricManager(win)
REVISADAS = []


def revisar(rubrica, aviso=""):
    REVISADAS.append((rubrica, aviso))
    return dict(rubrica, name=rubrica["name"] + " ok")


gestor.review = revisar
AVISOS = []
visor.QMessageBox.warning = staticmethod(lambda *a, **k: AVISOS.append(a[2]))
visor.QMessageBox.information = staticmethod(lambda *a, **k: AVISOS.append(a[2]))
importada = {"name": "Rubric", "criteria": [criterio("Narrativa", 60), criterio("Ritmo", 40)]}
modo(salida=json.dumps(importada))
texto = TMP / "Rúbrica corto.txt"
texto.write_bytes("Narrativa 60 %\nRitmo 40 %\n".encode("utf-8"))   # \n tambien en Windows
assert gestor.import_path(str(texto)) and gestor.claude.busy()
assert gestor.b_cancel.isVisibleTo(gestor) and not gestor.b_import.isEnabled()
assert espera(lambda: not gestor.claude.busy() and REVISADAS)
ll = llamadas()[-1]
assert "<document>\nNarrativa 60 %\nRitmo 40 %\n</document>" in ll["entrada"]
assert ll["args"][ll["args"].index("--tools") + 1] == "" and "--allowedTools" not in ll["args"]
assert ll["args"][ll["args"].index("--model") + 1] == "opus"
assert ll["args"][ll["args"].index("--system-prompt") + 1] == visor.RUBRIC_SYSTEM
assert REVISADAS[-1][0]["name"] == "Rúbrica corto", "sin titulo, el nombre del archivo"
assert "Check the criteria" in REVISADAS[-1][1]
guardada = win.rubric_store.by_name("Rúbrica corto ok")
assert guardada and [c["name"] for c in guardada["criteria"]] == ["Narrativa", "Ritmo"]
assert "saved" in gestor.lbl_status.text() and gestor.b_import.isEnabled()
assert gestor.lista.count() == 2 and gestor.current() == guardada

# un PDF (o una imagen): Claude lo lee de una carpeta vacia, con la herramienta Read
pdf = TMP / "Guía docente.pdf"
pdf.write_bytes(b"%PDF-1.4 de mentira")
modo(salida=json.dumps(dict(importada, name="Corto de animación")))
assert gestor.import_path(str(pdf))
copia = gestor._tmp
assert espera(lambda: not gestor.claude.busy() and len(REVISADAS) == 2)
ll = llamadas()[-1]
assert ll["args"][ll["args"].index("--tools") + 1] == "Read"
assert ll["args"][ll["args"].index("--allowedTools") + 1] == "Read"
assert ll["archivos"] == ["rubric.pdf"], "solo ve la copia del documento: %s" % ll["archivos"]
assert os.path.realpath(ll["cwd"]) == os.path.realpath(copia) and not os.path.exists(copia)
assert '"rubric.pdf"' in ll["entrada"] and "<document>" not in ll["entrada"]
assert win.rubric_store.by_name("Corto de animación ok") is not None

# lo que no es una rubrica, un error de Claude y cancelar: no se guarda nada
antes = len(win.rubric_store.rubrics)
modo(salida='{"error": "It is a syllabus without a rubric."}')
assert gestor.import_path(str(texto))
assert espera(lambda: not gestor.claude.busy() and AVISOS)
assert "syllabus" in AVISOS.pop() and not AVISOS
modo(error="Invalid API key", codigo=1)
assert gestor.import_path(str(pdf))
assert espera(lambda: not gestor.claude.busy() and AVISOS)
aviso = AVISOS.pop()
assert aviso.startswith("Claude could not read the rubric: Invalid API key") and "sign in" in aviso
assert gestor._tmp is None
gestor.review = lambda rubrica, aviso="": None          # Cancel en el editor
modo(salida=json.dumps(importada))
assert gestor.import_path(str(texto))
assert espera(lambda: not gestor.claude.busy() and gestor.lbl_status.text() == "")
modo(salida=json.dumps(importada), espera=5)
assert gestor.import_path(str(pdf))
copia = gestor._tmp
gestor.cancel_import()
assert not gestor.claude.busy() and not os.path.exists(copia) and "cancelled" in gestor.lbl_status.text()
assert gestor.import_path(str(TMP / "notas.pdf").replace(".pdf", ".key")) is False
assert "cannot open this kind of file" in AVISOS.pop()
vacio = TMP / "vacio.txt"
vacio.write_text("  \n", encoding="utf-8")
assert gestor.import_path(str(vacio)) is False and "no text" in AVISOS.pop()
assert len(win.rubric_store.rubrics) == antes and len(REVISADAS) == 2
print("   texto, PDF con Read en una carpeta vacia, errores y cancelar")

print("9. EXPORTAR E IMPORTAR EN JSON, DUPLICAR Y BORRAR")
suelto = TMP / "rubric_lamina.json"
suelto.write_text(json.dumps({"rubrics": [R]}), encoding="utf-8")
n = len(llamadas())
assert gestor.import_path(str(suelto), reemplazar=False)
assert len(llamadas()) == n, "un .json de DriloBoard no pasa por Claude"
copias = [x for x in win.rubric_store.rubrics if x["name"].startswith("Lámina 3")]
assert len(copias) == 2 and copias[1]["id"] != R["id"] and copias[1]["criteria"] == R["criteria"]
cambiada = dict(R, name="Lámina 3 bis")
suelto.write_text(json.dumps(cambiada), encoding="utf-8")
assert gestor.import_path(str(suelto), reemplazar=True)
assert win.rubric_store.get(R["id"])["name"] == "Lámina 3 bis"
assert win.rubric_context(a0)["rubric"]["name"] == "Lámina 3 bis", "la asignada es la misma"
gestor.fill(copias[1]["id"])
gestor.duplicate()
assert gestor.current()["name"] == "Lámina 3 (2) (copy)"
visor.QMessageBox.question = staticmethod(lambda *a, **k: visor.QMessageBox.StandardButton.Yes)
total = len(win.rubric_store.rubrics)
gestor.delete()
assert len(win.rubric_store.rubrics) == total - 1
gestor.close()
print("   el .json entra tal cual; con el mismo id se sustituye o se guardan las dos")

print("10. EL EDITOR")
dlg = visor.RubricEditor(None, win)
assert dlg.rubric() is None, "vacia no se puede guardar"
dlg.txt_name.setText("Storyboard")
dlg.add_criterion()
dlg.tbl_crit.item(0, 0).setText("Planos")
dlg.tbl_crit.item(0, 1).setText("70 %")
for nombre, puntos in (("Flojo", "0"), ("Bien", "5"), ("Muy bien", "10")):
    dlg.add_level()
    fila = dlg.tbl_lev.currentRow()
    dlg.tbl_lev.item(fila, 0).setText(nombre)
    dlg.tbl_lev.item(fila, 1).setText(puntos)
dlg.tbl_lev.item(2, 2).setText("Planos variados y claros.")
dlg.add_criterion()                                    # nace con los niveles del de al lado
assert [l["name"] for l in dlg.crits[1]["levels"]] == ["Flojo", "Bien", "Muy bien"]
assert dlg.crits[1]["levels"][2]["text"] == "" and dlg.crits[1]["weight"] == 70
dlg.tbl_crit.item(1, 0).setText("Continuidad")
dlg.tbl_crit.item(1, 1).setText("30")
dlg.tbl_lev.item(0, 2).setText("Saltos de eje.")
dlg.tbl_lev.setCurrentCell(0, 0)
dlg.move_level(1)
assert [l["name"] for l in dlg.crits[1]["levels"]] == ["Bien", "Flojo", "Muy bien"]
dlg.tbl_crit.setCurrentCell(0, 0)
dlg.copy_levels()
assert [l["name"] for l in dlg.crits[1]["levels"]] == ["Flojo", "Bien", "Muy bien"]
assert dlg.crits[1]["levels"][1]["text"] == "Saltos de eje.", "cada uno guarda sus descriptores"
hecha = dlg.rubric()
assert hecha["name"] == "Storyboard" and [c["weight"] for c in hecha["criteria"]] == [70, 30]
assert hecha["criteria"][0]["levels"][2] == {"id": "l3", "name": "Muy bien", "points": 10.0,
                                             "text": "Planos variados y claros."}
assert "Planos variados" in dlg.preview.toPlainText() and "2 criteria" in dlg.lbl_total.text()
dlg.remove_criterion()
assert len(dlg.crits) == 1
# editar una rubrica ya usada conserva los ids: lo puntuado sigue en su sitio
dlg = visor.RubricEditor(win.rubric_store.get(R["id"]), win)
dlg.move_criterion(1)
dlg.tbl_crit.item(1, 0).setText("Composición y encaje")
editada = win.rubric_store.put(dlg.rubric())
assert [c["id"] for c in editada["criteria"]] == ["c2", "c1", "c3"]
assert win.rubric_breakdown(a0).splitlines()[1] == "Composición y encaje: Excelente (10/10)"
print("   criterios, pesos, niveles, copiar niveles y los ids que no cambian")

print("11. EL MCP")
tools = visor.McpTools(win)
assert {"list_rubrics", "assign_rubric", "score_rubric"} <= visor.MCP_TOOL_NAMES
d = tools.call("list_rubrics", {})
una = next(x for x in d["rubrics"] if x["id"] == R["id"])
assert una["criteria"][0]["levels"][3] == {"id": "l4", "name": "Excelente", "points": 10.0,
                                           "descriptor": "Excelente en color."}, una["criteria"][0]
assert {"folder": luis, "rubric": "Lámina 3 bis", "scope": "student"} in d["assigned"]
d = tools.call("score_rubric", {"path": l1, "levels": {"Color": "Excelente", "c1": 4,
                                                       "acabado": "l1"}})
assert d["target"] == luis and d["scope"] == "student" and d["complete"], d
assert d["grade"] == 7.5 == win.folder_grades[luis] and d["changed"], d      # 5 + 2.5 + 0
d = tools.call("score_rubric", {"path": a1, "levels": {"Color": None}})
assert d["target"] == a1 and not d["complete"] and d["criteria_scored"] == 2 and d["grade"] == 8
for mal, trozo in (({"path": a1, "levels": {"Sonido": 1}}, "has no criterion"),
                   ({"path": a1, "levels": {"Color": "Regular"}}, "1 = Insuficiente"),
                   ({"path": a1, "levels": {"Color": 9}}, "has no level"),
                   ({"path": a1}, "'levels' must map"),
                   ({"path": raiz, "levels": {"Color": 1}}, "scores each file")):
    try:
        tools.call("score_rubric", mal)
        raise AssertionError("deberia fallar: %s" % mal)
    except visor.McpError as e:
        assert trozo in str(e), e
d = tools.call("score_rubric", {"path": luis, "clear": True})
assert d["changed"] and d["grade"] is None and luis not in win.folder_grades
d = tools.call("get_file", {"path": a0})
assert d["rubric"]["rubric"] == "Lámina 3 bis" and d["rubric"]["complete"] \
    and d["rubric"]["rubric_grade"] == 8.13 and d["grade"] == 8.5, d
carpetas = tools.call("list_folders", {})["folders"][0]
assert carpetas["rubric"] == {"name": "Lámina 3 bis", "scope": "file"}
win.undo()
sub = next(x for x in tools.call("list_folders", {})["folders"][0]["subfolders"] if x["path"] == luis)
assert sub["submission_grade"] == 7.5 and sub["rubric"]["scope"] == "student", sub
d = tools.call("assign_rubric", {"folder": luis, "rubric": ""})
assert d == {"folder": luis, "rubric": None, "scope": None, "changed": True}
assert win.rubric_context(l0)["scope"] == "file", "sin la suya, vuelve la de la clase"
d = tools.call("assign_rubric", {"folder": luis, "rubric": "lámina 3 bis", "scope": "student"})
assert d["changed"] and win.rubric_grade(win.rubric_context(l0)) == 7.5, "lo puntuado seguia guardado"
try:
    tools.call("assign_rubric", {"folder": luis, "rubric": "No existe"})
    raise AssertionError("deberia fallar")
except visor.McpError as e:
    assert "list_rubrics" in str(e)
print("   listar, asignar y puntuar por nombre, id o posicion; los errores dicen que vale")

print("11b. CARPETAS DE LA BIBLIOTECA UNA DENTRO DE OTRA")
# FISHING DAY y FISHING DAY/ENTREGA puestas las dos: la rubrica de la de fuera
# manda tambien en los archivos que se abren desde la de dentro
pesca = TMP / "Pesca"
(pesca / "ENTREGA").mkdir(parents=True)
img.save(str(pesca / "ENTREGA" / "x.png"))
win.add_folders([str(pesca), str(pesca / "ENTREGA")])
app.processEvents()
fuera, dentro = visor.canon_path(str(pesca)), visor.canon_path(str(pesca / "ENTREGA"))
assert fuera in win.folders and dentro in win.folders, win.folders
x = visor.canon_path(str(pesca / "ENTREGA" / "x.png"))
assert win.assign_rubric(fuera, R["id"], "file")
ctx = win.rubric_context(x)
assert ctx["rubric"]["id"] == R["id"] and ctx["folder"] == fuera and ctx["target"] == x, ctx
win.undo()
assert win.rubric_context(x)["rubric"] is None
print("   la rubrica de la carpeta de fuera llega a la de dentro")

print("12. EL BOTON, EL MENU, EL VISOR GRANDE Y LA AYUDA")
assert ed.b_rubric.text().strip() == "Rubric" and not ed.b_rubric.icon().isNull()
win.rubric_window.close()
ed.b_rubric.click()
assert win.rubric_window.isVisible()
ed.b_rubric.click()
assert not win.rubric_window.isVisible()
menu = visor.QMenu(win)
win.rubric_folder_menu(menu, raiz)
menus = menu.findChildren(visor.QMenu)
sub = next(m for m in menus if m.title() == "Rubric")
titulos = [a.text() for a in sub.actions()]
assert titulos[0] == "Lámina 3 bis" and "None for this folder" in titulos \
    and "Rubrics…" in titulos, titulos
una = next(m for m in menus if m.title() == "Lámina 3 bis")
marcadas = [a.text() for a in una.actions() if a.isChecked()]
assert marcadas == ["Scores each file"], marcadas
visor_grande = visor.ImageViewer(list(win.model.paths()), 0, win)
visor_grande.show()
app.processEvents()
visor_grande.toggle_rubric()
app.processEvents()
assert visor_grande.rubric is not None and visor_grande.rubric.ctx["target"] == visor_grande.paths[0]
visor_grande.step(1)
app.processEvents()
assert visor_grande.rubric.ctx["target"] == visor_grande.paths[1], "sigue a la imagen del visor"
visor_grande.done(0)
win.refresh_rubric_panels()
assert visor.SK.text("rubric")
print("   el boton abre y cierra la ventana; el visor grande lleva su panel")

win._closing = True
win.close()
print("\nRUBRICAS OK")
