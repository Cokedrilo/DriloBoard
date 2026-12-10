# -*- coding: utf-8 -*-
"""MCP: que una IA maneje DriloBoard. El protocolo (initialize, tools/list,
tools/call) por el mismo camino que el puente `--mcp`, contra una ventana de
pruebas que escucha en su propio socket: ni toca la biblioteca real ni se
cruza con una DriloBoard abierta."""
import base64
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "mcp"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QImage

app = QApplication(sys.argv)
import driloboard as visor

# Las pruebas NUNCA tocan la biblioteca real: se les da su propio archivo.
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.MCP_FILE = TMP / "mcp.json"


def espera(cond, ms=8000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.003)
    return cond()


clase = TMP / "clase"
alumnos = ("Ana", "Luis")
for nombre in alumnos:
    (clase / nombre).mkdir(parents=True)
    for i, color in enumerate(("#c0392b", "#2980b9")):
        im = QImage(200, 100, QImage.Format.Format_RGB32)
        im.fill(QColor(color))
        assert im.save(str(clase / nombre / ("lamina%d.png" % i)))
shutil.copy(APP / "tests" / "datos" / "muestra.webm", clase / "Ana" / "anim.webm")
a0, a1 = (str(clase / "Ana" / ("lamina%d.png" % i)) for i in range(2))
l0, l1 = (str(clase / "Luis" / ("lamina%d.png" % i)) for i in range(2))
video = str(clase / "Ana" / "anim.webm")

w = visor.MainWindow()
w.resize(1300, 850)
w.show()
app.processEvents()
# en /tmp y con nombre corto: un socket de Unix no admite rutas largas
DIRECCION = ("\\\\.\\pipe\\driloboard-test-%d" % os.getpid()) if sys.platform.startswith("win") \
    else "/tmp/driloboard-test-%d.sock" % os.getpid()
w.mcp = visor.McpServer(w, DIRECCION)
assert w.mcp.start(), w.mcp.problem
assert json.loads(visor.MCP_FILE.read_text())["socket"] == w.mcp.address

link = visor.McpLink(w.mcp.address, launch=None)
_n = [0]


def rpc(metodo, params=None):
    """Un mensaje de MCP por el camino del puente, que bloquea: va en otro
    hilo mientras este atiende la ventana, como pasa de verdad (dos procesos)."""
    _n[0] += 1
    msg = {"jsonrpc": "2.0", "id": _n[0], "method": metodo}
    if params is not None:
        msg["params"] = params
    caja = {}
    hilo = threading.Thread(target=lambda: caja.update(r=visor.mcp_handle(msg, link)))
    hilo.start()
    assert espera(lambda: not hilo.is_alive(), 60000), "sin respuesta a %s" % metodo
    r = caja["r"]
    assert r["jsonrpc"] == "2.0" and r["id"] == _n[0], r
    return r


def tool(nombre, **args):
    """Llama a una herramienta: (datos, imagenes). Falla si la herramienta falla."""
    r = rpc("tools/call", {"name": nombre, "arguments": args})["result"]
    assert not r["isError"], "%s: %s" % (nombre, r["content"][0]["text"])
    texto = r["content"][0]["text"]
    try:
        datos = json.loads(texto)
    except ValueError:
        datos = texto
    return datos, [c for c in r["content"] if c["type"] == "image"]


def falla(nombre, **args) -> str:
    r = rpc("tools/call", {"name": nombre, "arguments": args})["result"]
    assert r["isError"], "%s deberia fallar: %s" % (nombre, r)
    return r["content"][0]["text"]


def imagen(bloque) -> QImage:
    img = QImage.fromData(base64.b64decode(bloque["data"]))
    assert not img.isNull(), "la imagen devuelta no se puede leer"
    return img


print("1. EL PROTOCOLO")
r = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "prueba", "version": "0"}})["result"]
assert r["protocolVersion"] == "2025-06-18" and "tools" in r["capabilities"], r
assert r["serverInfo"]["name"] == "driloboard" and r["serverInfo"]["version"] == visor.VERSION
assert "undo" in r["instructions"]
assert rpc("initialize", {"protocolVersion": "1999-01-01"})["result"]["protocolVersion"] \
    == visor.MCP_PROTOCOLS[0], "una version desconocida se contesta con la nuestra"
assert visor.mcp_handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, link) is None
assert rpc("ping")["result"] == {}
assert rpc("resources/list")["error"]["code"] == -32601
herramientas = rpc("tools/list")["result"]["tools"]
nombres = [t["name"] for t in herramientas]
assert len(nombres) == len(set(nombres)) >= 30, nombres
for t in herramientas:
    assert hasattr(visor.McpTools, "t_" + t["name"]), "sin hacer: %s" % t["name"]
    assert t["description"] and t["inputSchema"]["type"] == "object", t["name"]
    assert set(t["inputSchema"]["required"]) <= set(t["inputSchema"]["properties"]), t["name"]
    json.dumps(t)
hechas = {m[2:] for m in dir(visor.McpTools) if m.startswith("t_")}
assert hechas == set(nombres), "herramientas sin declarar: %s" % (hechas ^ set(nombres))
assert rpc("tools/call", {"name": "no_existe", "arguments": {}})["error"]["code"] == -32602
print("   initialize, ping, tools/list (%d herramientas) y los errores" % len(nombres))

print("\n2. CARPETAS Y LO QUE SE VE")
d, _ = tool("get_status")
assert d["version"] == visor.VERSION and d["folders"] == 0, d
assert "Not a folder" in falla("add_folders", paths=[str(TMP / "no_esta")])
d, _ = tool("add_folders", paths=[str(clase)])
assert d["added"] == [str(clase)] and w.folders == [str(clase)], d
tool("set_options", include_subfolders=True, show_videos=True)
assert w.recursive and w.show_videos
d, _ = tool("list_folders")
raiz = d["folders"][0]
assert raiz["files"] == 5 and [s["name"] for s in raiz["subfolders"]] == ["Ana", "Luis"], d
d, _ = tool("list_files")
assert d["total"] == 5 and {f["kind"] for f in d["files"]} == {"image", "video"}, d
d, _ = tool("list_files", folder=str(clase / "Luis"))
assert [f["path"] for f in d["files"]] == [l0, l1], d
d, _ = tool("list_files", kind="video")
assert [f["path"] for f in d["files"]] == [video], d
assert "not in DriloBoard" in falla("list_files", folder=str(TMP))
d, _ = tool("show", folders=[str(clase / "Ana")], files=[a1])
assert d["window"]["selected_folders"] == [str(clase / "Ana")], d
assert d["window"]["files_in_view"] == 3 and d["window"]["selected_files"] == [a1], d
assert espera(lambda: w.preview.path == a1), "el archivo elegido no paso a la vista previa"
d, _ = tool("show", folders=[], search="lamina0")
assert d["window"]["files_in_view"] == 2 and w.search_box.text() == "lamina0", d
tool("show", search="")
assert w.model.rowCount() == 5
print("   anadir carpetas, opciones, listar, elegir carpeta y archivo, buscar")

print("\n3. NOTAS Y COMENTARIOS")
pasos = len(w._undo)
d, _ = tool("set_notes", notes=[{"path": a0, "grade": 8.5, "comment": "Buen encuadre."},
                                {"path": a1, "grade": 6},
                                {"path": l0, "comment": "Falta la luz."}])
assert d["changed"] == 3 and len(w._undo) == pasos + 1, "varias notas, un solo paso de deshacer"
assert w.notes[a0] == {"grade": 8.5, "comment": "Buen encuadre."} and w.notes[a1] == {"grade": 6.0}
assert w.notes[l0] == {"comment": "Falta la luz."}, w.notes
tool("set_notes", notes=[{"path": a0, "comment": "Revisa el horizonte.", "append": True}])
assert w.notes[a0]["comment"] == "Buen encuadre.\nRevisa el horizonte." and w.notes[a0]["grade"] == 8.5
assert tool("set_notes", notes=[{"path": a1, "grade": 6}])[0]["changed"] == 0
assert "0 to 10" in falla("set_notes", notes=[{"path": a1, "grade": 11}])
assert "No such file" in falla("set_notes", notes=[{"path": str(clase / "Ana" / "x.png"), "grade": 5}])
assert w.notes[a1] == {"grade": 6.0}, "un fallo no deja nada a medias"
tool("set_notes", notes=[{"path": l0, "comment": None}])
assert l0 not in w.notes
d, _ = tool("list_files", graded="ungraded", kind="image")
assert [f["path"] for f in d["files"]] == [l0, l1], d
assert tool("undo")[0].startswith("Undone") and w.notes[l0] == {"comment": "Falta la luz."}
assert tool("redo")[0].startswith("Redone") and l0 not in w.notes
d, _ = tool("set_student_comment", folder=a0, comment="Vas muy bien, Ana.")
assert d["student_folder"] == str(clase / "Ana"), d
assert w.folder_comments == {str(clase / "Ana"): "Vas muy bien, Ana."}
d, _ = tool("get_file", path=a0)
assert d["grade"] == 8.5 and d["student_general_comment"] == "Vas muy bien, Ana." \
    and d["size"] == [200, 100], d
tool("set_folder_done", folder=str(clase / "Luis"), done=True)
assert str(clase / "Luis") in w.folders_done
print("   varias de una vez, anadir al comentario, borrar, deshacer; comentario general")

print("\n4. CATEGORIAS Y QUITADOS")
tool("create_category", name="Destacadas", color="#00ff00")
tool("create_category", name="Luz", parent="Destacadas")
assert "already exists" in falla("create_category", name="Luz")
d, _ = tool("assign_category", category="Luz", paths=[a0, l0])
assert d["files"] == 2 and w.cat_by_name("Luz")["images"] == [a0, l0]
d, _ = tool("list_categories")
assert d["categories"][0]["color"] == "#00ff00" \
    and d["categories"][0]["subcategories"][0]["files"] == 2, d
d, _ = tool("show", category="Destacadas")
assert d["window"]["category_filter"] == "Destacadas" and d["window"]["files_in_view"] == 2, d
tool("show", category=None)
assert w.model.rowCount() == 5
tool("assign_category", category="Luz", paths=[l0], remove=True)
tool("rename_category", name="Luz", new_name="Iluminacion")
assert w.cat_by_name("Iluminacion")["images"] == [a0] and not w.cat_by_name("Luz")
assert tool("delete_category", name="Destacadas")[0]["subcategories_deleted"] == 1
assert w.categories == []
tool("remove_files", paths=[l1])
assert w.removed == {l1} and w.model.rowCount() == 4
tool("remove_files", paths=[l1], restore=True)
assert not w.removed and w.model.rowCount() == 5
print("   crear, asignar, filtrar, renombrar y borrar; quitar y recuperar archivos")

print("\n5. VER, EDITAR Y DIBUJAR SOBRE UNA IMAGEN")
antes = (os.path.getmtime(a0), os.path.getsize(a0))
d, imgs = tool("view_file", path=a0)
img = imagen(imgs[0])
assert (img.width(), img.height()) == (200, 100) == tuple(d["size_shown"]), d
assert QColor(img.pixel(100, 50)).red() > 150 and QColor(img.pixel(100, 50)).blue() < 90
d, _ = tool("edit_image", path=a0, rotation=90, gray=True)
assert d["size_edited"] == [100, 200] and w.edits[a0]["rot"] == 90 and w.edits[a0]["gray"]
d, imgs = tool("view_file", path=a0)
img = imagen(imgs[0])
c = QColor(img.pixel(50, 100))
assert (img.width(), img.height()) == (100, 200) and abs(c.red() - c.blue()) < 12, \
    "la imagen se ve girada y en gris"
assert imagen(tool("view_file", path=a0, original=True)[1][0]).width() == 200
# un rectangulo relleno arriba a la izquierda DE LO QUE SE VE (ya girado)
d, _ = tool("annotate_image", path=a0, shapes=[
    {"type": "rect", "points": [[0.1, 0.05], [0.5, 0.25]], "color": "#00ff00", "width": 3},
    {"type": "text", "points": [[0.1, 0.9]], "text": "Mira aqui", "color": "#ffff00"}])
assert d == {"drawings": 2, "added": 2}, d
img = imagen(tool("view_file", path=a0)[1][0])
borde = QColor(img.pixel(10, 20))                 # el lado izquierdo del rectangulo
assert borde.green() > 150 and borde.red() < 110, "el dibujo no cae donde se pidio: %s" % borde.name()
dentro = QColor(img.pixel(30, 30))
assert abs(dentro.red() - dentro.green()) < 30, "el rectangulo no va relleno"
assert "fractions" in falla("annotate_image", path=a0,
                            shapes=[{"type": "line", "points": [[10, 10], [150, 80]]}])
d, _ = tool("edit_image", path=a0, crop=[0.25, 0, 0.5, 1], rotation=0, clear_drawings=True)
assert w.edits[a0]["crop"] == [50, 0, 100, 100] and d["size_edited"] == [100, 100], w.edits[a0]
destino = str(TMP / "copia.png")
assert tool("export_image", path=a0, destination=destino)[0]["written"] == destino
assert QImage(destino).size().width() == 100
assert "already exists" in falla("export_image", path=a0, destination=destino)
assert tool("export_image", path=a0, destination=destino, overwrite=True)[0]["written"] == destino
# ni con overwrite=true se escribe sobre el trabajo de un alumno: el mismo
# original, otro archivo de la biblioteca, o un video que se corrige
antes_l0 = (os.path.getmtime(l0), os.path.getsize(l0))
for origen, dest in ((a0, a0), (a0, l0), (a1, a0)):
    assert "never written over" in falla("export_image", path=origen, destination=dest,
                                         overwrite=True), (origen, dest)
if visor.HAS_VIDEO:
    otro_video = str(clase / "Luis" / "entrega.mp4")
    shutil.copy(APP / "tests" / "datos" / "vertical.mp4", otro_video)
    assert "never written over" in falla("export_video", path=video, destination=otro_video,
                                         overwrite=True)
    assert os.path.getsize(otro_video) == os.path.getsize(APP / "tests" / "datos" / "vertical.mp4")
    os.remove(otro_video)
assert (os.path.getmtime(l0), os.path.getsize(l0)) == antes_l0
tool("edit_image", path=a0, reset=True)
assert a0 not in w.edits
assert (os.path.getmtime(a0), os.path.getsize(a0)) == antes, "el original no se toca"
assert "video" in falla("edit_image", path=video, gray=True)
print("   ver, girar, gris, recortar, dibujar en su sitio, exportar; el original, intacto")

print("\n6. COMPARAR Y LA CAPTURA DE LA VENTANA")
tool("compare", a=a0, b=l0)
assert w.preview.comparing and (w.mark_a, w.mark_b) == (a0, l0)
tool("compare", stop=True)
assert not w.preview.comparing and w.mark_a is None
d, imgs = tool("screenshot", max_side=800)
img = imagen(imgs[0])
assert max(img.width(), img.height()) == 800, (img.width(), img.height())
print("   A/B en la vista previa, y la ventana de %d x %d" % tuple(d["window"]))

if visor.HAS_VIDEO:
    print("\n7. VIDEOS")
    d, imgs = tool("view_file", path=video, time_ms=[0, -1])
    assert len(imgs) == 2 and d["duration_ms"] > 0 and d["fps"] > 0, d
    assert d["frames"][0]["frame"] == 0 < d["frames"][1]["frame"], d
    limpio = imagen(imgs[0])
    medio = d["duration_ms"] / 2
    d, _ = tool("annotate_video", path=video, time_ms=medio, comment="El arco se rompe aqui.",
                shapes=[{"type": "ellipse", "points": [[0.2, 0.2], [0.8, 0.8]],
                         "color": "#ff0000", "width": 5}], hold="next")
    ms = d["time_ms"]
    assert d["drawings"] == 1 and d["frame_comments"] == 1 and abs(ms - medio) < 1000, d
    nota = w.video_reviews[video][0]
    assert nota["comment"] == "El arco se rompe aqui." and nota["hold"] == "next" \
        and (nota["w"], nota["h"]) == (limpio.width(), limpio.height()), nota
    d, imgs = tool("view_file", path=video, time_ms=ms)
    assert d["frames"][0]["annotation"]["comment"] == "El arco se rompe aqui.", d
    con = imagen(imgs[0])
    rojo = QColor(con.pixel(int(con.width() * 0.2), con.height() // 2))
    assert rojo.red() > 150 and rojo.green() < 110, "la elipse no se ve en el fotograma: %s" % rojo.name()
    sin = imagen(tool("view_file", path=video, time_ms=ms, original=True)[1][0])
    assert QColor(sin.pixel(int(sin.width() * 0.2), sin.height() // 2)).name() != rojo.name()
    # el mismo fotograma otra vez: se cambia, no se duplica
    d, _ = tool("annotate_video", path=video, time_ms=ms, comment="Mejor asi.")
    assert d["frame_comments"] == 1 and d["drawings"] == 1 and \
        w.video_reviews[video][0]["comment"] == "Mejor asi.", d
    d, _ = tool("set_keyframes", path=video, times_ms=[0, ms])
    assert d["keyframes_ms"] == [0, ms] == w.video_marks[video], d
    d, _ = tool("get_file", path=video)
    assert d["keyframes_ms"] == [0, ms] and d["frame_comments"][0]["comment"] == "Mejor asi.", d
    destino = str(TMP / "revision.pdf")
    d, _ = tool("export_video", path=video, destination=destino)
    assert d["frames_not_read"] == 0 and os.path.getsize(destino) > 1000, d
    tool("annotate_video", path=video, time_ms=ms, delete=True)
    assert video not in w.video_reviews
    print("   fotogramas, comentario y dibujo en uno, fotogramas clave, PDF de la revision")

print("\n8. DOCUMENTOS")
tool("show", folders=[])
for ext in (".pdf", ".csv", ".docx"):
    destino = str(TMP / ("notas" + ext))
    d, _ = tool("export_grades", destination=destino)
    assert os.path.getsize(destino) > 100 and "graded" in d["summary"], d
assert "Ana" in (TMP / "notas.csv").read_text(encoding="utf-8-sig")
assert ".pdf or .csv" in falla("export_grades", destination=str(TMP / "notas.txt"))
destino = str(TMP / "seleccion.pdf")
assert tool("export_pdf", paths=[a0, l0], destination=destino)[0]["files"] == 2
assert os.path.getsize(destino) > 1000
salida = TMP / "por_alumno"
salida.mkdir()
d, _ = tool("export_student_pdfs", directory=str(salida), paths=[a0, a1, l0], prefix="T1 ")
assert sorted(os.path.basename(p) for p in d["written"]) == ["T1 Ana.pdf", "T1 Luis.pdf"], d
assert "already exist" in falla("export_student_pdfs", directory=str(salida), paths=[a0],
                                 prefix="T1 ")
assert isinstance(tool("list_phrases")[0]["phrases"], list)
assert tool("get_marking_time")[0]["total_seconds"] == 0
print("   notas a PDF, CSV y Word; PDF de una seleccion y uno por alumno")

print("\n9. EL INTERRUPTOR, VARIAS A LA VEZ Y EL CIERRE")
w.set_ai_control(False)
assert "switched off" in falla("get_status")
assert "switched off" in falla("set_notes", notes=[{"path": a1, "grade": 1}])
assert w.notes[a1] == {"grade": 6.0}, "apagado no se toca nada"
w.set_ai_control(True)
w.save_state()
assert json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))["ai_control"] is True
# dos clientes a la vez, uno de ellos leyendo un video (espera dentro de un
# bucle de eventos): las llamadas no se cruzan y cada uno recibe la suya
otro = visor.McpLink(w.mcp.address, launch=None)
cajas = [{}, {}]
hilos = [threading.Thread(target=lambda: cajas[0].update(r=link.call(
             "view_file", {"path": video if visor.HAS_VIDEO else a0, "time_ms": 0}))),
         threading.Thread(target=lambda: cajas[1].update(r=otro.call("get_status", {})))]
for h in hilos:
    h.start()
assert espera(lambda: not any(h.is_alive() for h in hilos), 60000)
assert any(c["type"] == "image" for c in cajas[0]["r"]["content"]), cajas[0]["r"]
assert json.loads(cajas[1]["r"]["content"][0]["text"])["app"] == "DriloBoard"
assert espera(lambda: w.mcp.clients() == 2)
otro.close()
assert espera(lambda: w.mcp.clients() == 1), "la conexion cerrada no se suelta"
# la ventana de conexion: la orden del puente y el estado
w.show_mcp()
app.processEvents()
assert "--mcp" in visor.mcp_config_text() and "Ready" in w._mcp_dialog.lbl_estado.text()
assert json.loads(visor.mcp_config_text())["mcpServers"]["driloboard"]["args"][-1] == "--mcp"
w._mcp_dialog.close()
w.close()
app.processEvents()
assert not w.mcp.listening() and not visor.MCP_FILE.exists(), "al cerrar deja de escuchar"
r = link.call("get_status", {})
assert r["isError"] and "DriloBoard" in r["content"][0]["text"], r
print("   apagado dice que no; dos clientes sin cruzarse; al cerrar ya no escucha")

print("\nTODO OK")
