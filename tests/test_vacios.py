# -*- coding: utf-8 -*-
"""Archivos vacios: lo que un alumno no entrego. Un hueco en su carpeta que no
esta en el disco, se califica como los demas y cuenta en su media."""
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "vacios"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication, QInputDialog
from PySide6.QtGui import QImage, QColor

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"
visor.MCP_FILE = TMP / "mcp.json"


def espera(cond, ms=8000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.003)
    return cond()


clase = TMP / "clase"
img = QImage(40, 30, QImage.Format.Format_RGB32)
img.fill(QColor("#336699"))
for alumno in ("Ana", "Luis"):
    (clase / alumno).mkdir(parents=True)
    for k in range(2):
        img.save(str(clase / alumno / ("e%d.png" % k)))
ana = visor.canon_path(str(clase / "Ana"))
a0, a1 = (visor.canon_path(str(clase / "Ana" / ("e%d.png" % k))) for k in range(2))

win = visor.MainWindow()
win.resize(1200, 800)
win.show()
win.chk_recursive.setChecked(True)
win.add_folders([str(clase)])
app.processEvents()
assert win.model.rowCount() == 4
win.notes[a0] = {"grade": 8.0}
win.notes[a1] = {"grade": 6.0}
win.refresh_folders()
nodo_ana = lambda: win.tree_of(visor.canon_path(str(clase)))["children"][0]
assert win._folder_avg(nodo_ana()) == 7.0

print("1. ANADIR UN ARCHIVO VACIO")
QInputDialog.getText = staticmethod(lambda *a, **k: ("Ejercicio 3", True))
antes = sorted(os.listdir(clase / "Ana"))
p = win.add_empty_file(ana)
vacio = visor.canon_path(os.path.join(ana, "Ejercicio 3" + visor.EMPTY_EXT))
assert p == vacio and vacio in win.empties
assert sorted(os.listdir(clase / "Ana")) == antes, "NO SE ESCRIBE NADA EN EL DISCO"
assert win.model.rowCount() == 5 and vacio in win.model.paths()
assert win.current_image_path() == vacio, "queda elegido, listo para calificar"
assert visor.file_kind(vacio) == "empty" and not visor.is_image(vacio)
assert visor.shown_name(vacio) == "Ejercicio 3"
assert "1 empty" in win.lbl_count.text(), win.lbl_count.text()
raiz = win.folder_tree.topLevelItem(0)
assert win.folder_count(raiz.data(0, visor.NODE_ROLE)) == 5
assert ("empty", 1, True) in raiz.data(0, visor.KINDS_ROLE), raiz.data(0, visor.KINDS_ROLE)
assert win.add_empty_file(ana, "Ejercicio 3") is None, "el mismo nombre dos veces no"
assert win.add_empty_file(ana, "../fuera") is None, "ni barras en el nombre"
assert win.add_empty_file(ana, "  ") is None
print("   en la rejilla, elegido, sin tocar el disco; nombres repetidos o raros no")

print("\n2. LA NOTA CUENTA EN LA MEDIA")
assert win._folder_avg(nodo_ana()) == 7.0, "sin nota todavia no cuenta"
win.notes[vacio] = {"grade": 0.0, "comment": "No lo entrego"}
win.reload_note_editors()                   # el panel ensena el archivo elegido: el vacio
assert win._folder_avg(nodo_ana()) == round(14 / 3, 2), win._folder_avg(nodo_ana())
filas = win.notes_export_rows([a0, a1, vacio])
assert [f["name"] for f in filas] == ["e0.png", "e1.png", "Ejercicio 3"], filas
assert "average 4.67" in visor.notes_summary(filas)
pdf = str(TMP / "notas.pdf")
win.write_notes(filas, pdf)
assert os.path.getsize(pdf) > 1000
assert win.write_selection_pdf([a0, vacio], str(TMP / "seleccion.pdf"))
plan = win.folder_pdf_plan([a0, a1, vacio])
assert any(vacio in ps for _n, _c, ps in plan)
dibujo = visor.empty_file_picture(200, 150)
assert not dibujo.isNull() and dibujo.size().width() == 200
print("   media 4.67 con el 0; en el documento de notas y en los PDF")

print("\n3. SE GUARDA, SE DESHACE Y SE BORRA")
win.commit_note()
win.save_state()
data = json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))
assert data["empties"] == [vacio] and data["notes"][vacio]["grade"] == 0.0
win.delete_empty_files([vacio])
assert vacio not in win.empties and vacio not in win.notes and win.model.rowCount() == 4
assert win._folder_avg(nodo_ana()) == 7.0
win.undo()
assert vacio in win.empties and win.notes[vacio]["grade"] == 0.0 and win.model.rowCount() == 5
win.redo()
assert vacio not in win.empties
win.undo()
# quitar desde la rejilla (Supr) lo borra: no esta en el disco, no hay nada que recuperar
win.remove_selected([vacio, a1])
assert vacio not in win.empties and a1 in win.removed and vacio not in win.removed
win.undo()
win.undo()
assert vacio in win.empties and a1 not in win.removed
win.close()
app.processEvents()
win2 = visor.MainWindow()
win2.show()
app.processEvents()
assert vacio in win2.empties and vacio in win2.model.paths(), "se recuerda al abrir"
assert win2._folder_avg(win2.tree_of(visor.canon_path(str(clase)))["children"][0]) \
    == round(14 / 3, 2)
print("   en la biblioteca, Ctrl+Z y Ctrl+Y, Supr lo borra, y vuelve al abrir")

print("\n4. MCP")
DIRECCION = ("\\\\.\\pipe\\driloboard-vacios-%d" % os.getpid()) \
    if sys.platform.startswith("win") else "/tmp/driloboard-vacios-%d.sock" % os.getpid()
win2.mcp = visor.McpServer(win2, DIRECCION)
assert win2.mcp.start(), win2.mcp.problem
link = visor.McpLink(win2.mcp.address, launch=None)


def tool(nombre, **args):
    caja = {}
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": nombre, "arguments": args}}
    hilo = threading.Thread(target=lambda: caja.update(r=visor.mcp_handle(msg, link)))
    hilo.start()
    assert espera(lambda: not hilo.is_alive(), 60000)
    r = caja["r"]["result"]
    texto = r["content"][0]["text"]
    return r["isError"], (json.loads(texto) if not r["isError"] else texto)


luis = visor.canon_path(str(clase / "Luis"))
err, d = tool("add_empty_file", folder=luis, name="Ejercicio 3", grade=0)
assert not err, d
assert d["added"]["kind"] == "empty" and d["added"]["empty"] and d["added"]["grade"] == 0
assert "folder_average" not in d or d["folder_average"] == 0
err, d = tool("list_files", folder=luis, kind="empty")
assert not err and d["total"] == 1 and d["files"][0]["name"] == "Ejercicio 3", d
err, d = tool("view_file", path=d["files"][0]["path"])
assert err and "empty file" in d
lv = visor.canon_path(os.path.join(luis, "Ejercicio 3" + visor.EMPTY_EXT))
err, d = tool("set_notes", notes=[{"path": lv, "grade": 2.5}])
assert not err and win2.notes[lv]["grade"] == 2.5, d
err, d = tool("add_empty_file", folder=luis, name="Ejercicio 3")
assert err and "already" in d
err, d = tool("remove_files", paths=[lv])
assert not err and lv not in win2.empties
win2.close()
app.processEvents()
print("   add_empty_file, list_files kind=empty, set_notes, view_file dice que no, borrar")

print("\nTODO OK")
