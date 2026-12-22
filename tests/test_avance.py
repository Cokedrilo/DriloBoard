# -*- coding: utf-8 -*-
"""3.5: avance.json, como va cada carpeta de clase en cifras, para otros
programas. Sin nombres de alumnos, sin notas y sin comentarios."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "avance"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QColor

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"
visor.RUBRIC_FILE = TMP / "rubricas_de_pruebas.json"
visor.DATA_DIR = TMP                        # errores.log, si lo hubiera
AVANCE = TMP / "avance.json"

img = QImage(40, 30, QImage.Format.Format_RGB32)
img.fill(QColor("#336699"))


def carpeta(*partes, imagenes=0, otros=()):
    """Una carpeta con imagenes y otros archivos; devuelve su ruta y las de las imagenes."""
    d = TMP.joinpath(*partes)
    d.mkdir(parents=True, exist_ok=True)
    rutas = []
    for k in range(imagenes):
        img.save(str(d / ("trabajo%d.png" % k)))
        rutas.append(visor.canon_path(str(d / ("trabajo%d.png" % k))))
    for n in otros:
        (d / n).write_bytes(b"x")
    return visor.canon_path(str(d)), rutas


def leido():
    return json.loads(AVANCE.read_text(encoding="utf-8"))


def fila(ruta):
    return next((f for f in leido()["folders"] if f["path"] == ruta), None)


print("1. SIN CARPETAS DE CLASE NO SE CREA NADA")
win = visor.MainWindow()
win.show()
win.chk_recursive.setChecked(True)
win.save_state()
assert visor.STATE_FILE.exists() and not AVANCE.exists()

print("2. LAS CIFRAS DE UNA CLASE")
clase, sueltas = carpeta("2026_CLASE_B", "03_BODEGON", imagenes=1,
                         otros=("Clase_Ana Perez_feedback.pdf",))      # sueltos en la clase
ana, de_ana = carpeta("2026_CLASE_B", "03_BODEGON", "Ana Perez", imagenes=2)
luis, de_luis = carpeta("2026_CLASE_B", "03_BODEGON", "Luis Gomez", imagenes=1)
eva, de_eva = carpeta("2026_CLASE_B", "03_BODEGON", "Eva Ruiz")
maya, de_maya = carpeta("2026_CLASE_B", "03_BODEGON", "Eva Ruiz", "proyecto", "images",
                        imagenes=1)                                    # el trabajo, mas adentro
teo, de_teo = carpeta("2026_CLASE_B", "03_BODEGON", "Teo Sanz", imagenes=1)
zip_, _ = carpeta("2026_CLASE_B", "03_BODEGON", "Iker Mora",
                  otros=("entrega.zip", "intento.txt"))                # sin descomprimir
nada, _ = carpeta("2026_CLASE_B", "03_BODEGON", "Noa Vidal")  # no entrego
win.add_folders([clase])
win.save_state()
assert fila(clase) == {
    "path": clase, "name": "03_BODEGON", "submissions": 4, "unseen": 2, "started": 0,
    "done": 0, "finished": False, "seconds": 0, "timed": 0, "last": 0, "rubric": None}, fila(clase)
d = leido()
assert d["app"] == "DriloBoard" and d["version"] == visor.VERSION and d["format"] == 1
assert abs(d["updated"] - time.time()) < 60
print("   4 entregas y 2 en las que no se ve nada")

T0 = 1_800_000_000
visor.add_time(win.times, de_ana[0], T0, 300)
visor.add_time(win.times, de_ana[1], T0 + 400, 100)
visor.add_time(win.times, de_luis[0], T0 + 900, 20)         # mirada de pasada: no esta empezada
visor.add_time(win.times, sueltas[0], T0 + 5000, 500)       # lo suelto no es de ningun alumno
win.save_state()
f = fila(clase)
assert (f["started"], f["timed"], f["seconds"]) == (1, 1, 420), f
assert f["last"] == T0 + 920, "la ultima vez que se miro algo de un alumno"
visor.add_time(win.times, de_luis[0], T0 + 2000, 45)        # 65 s entre las dos
win.save_state()
assert (fila(clase)["started"], fila(clase)["timed"]) == (2, 2), fila(clase)
win.times[de_luis[0]] = [[T0, 20]]
win.store_note(de_luis[0], {"grade": 6.5, "comment": "Muy buen encuadre"})  # con nota, si
win.video_reviews[de_maya[0]] = [{"ms": 0, "text": "ojo"}]  # y con una anotacion, aunque este dentro
win.save_state()
f = fila(clase)
assert (f["started"], f["timed"]) == (3, 1), f
assert f["done"] == 1, "Luis tiene nota en todo: DriloBoard lo marca solo"
win.folder_comments[teo] = "Repasa el ritmo"                # el comentario general va por carpeta
win.folders_done.add(ana)
win.save_state()
f = fila(clase)
assert (f["started"], f["done"], f["finished"]) == (4, 2, False), f
win.folders_done.add(clase)                                 # la marca de la clase entera
win.save_state()
assert fila(clase)["finished"] is True and fila(clase)["done"] == 2
print("   empezadas, hechas, terminada y tiempo ok")

print("3. NI NOMBRES, NI NOTAS, NI COMENTARIOS")
crudo = AVANCE.read_text(encoding="utf-8")
for secreto in ("Ana", "Perez", "Luis", "Eva", "Teo", "Iker", "Noa", "trabajo", "feedback",
                "6.5", "encuadre", "ojo", "ritmo", "Repasa"):
    assert secreto not in crudo, secreto

print("4. LO QUITADO Y LO NO ENTREGADO")
win.removed.add(de_teo[0])                                  # quitado entero de DriloBoard
win.save_state()
assert fila(clase)["submissions"] == 3, fila(clase)
win.removed.add(de_ana[0])                                  # a Ana aun le queda otro
win.save_state()
assert fila(clase)["submissions"] == 3
win.removed.clear()
win.add_empty_file(nada, "Not submitted 1", select=False)   # ya se ha dicho que no entrego
win.save_state()
assert (fila(clase)["submissions"], fila(clase)["unseen"]) == (4, 1), fila(clase)

print("5. SOLO SE ESCRIBE SI CAMBIA ALGO")
antes = AVANCE.stat().st_mtime_ns
time.sleep(0.02)
win.slider.setValue(win.slider.value() + 10)
win.save_state()
assert AVANCE.stat().st_mtime_ns == antes, "un cambio que no toca las cifras no lo reescribe"
visor.add_time(win.times, de_ana[0], T0 + 9000, 60)
win.save_state()
assert AVANCE.stat().st_mtime_ns != antes
assert fila(clase)["seconds"] == 300 + 100 + 20 + 60, fila(clase)
assert not AVANCE.with_suffix(".tmp").exists()

print("6. CARPETAS DENTRO DE CARPETAS")
ejercicio, _ = carpeta("CURSO_3D", "DIA DE CAMPO")
carpeta("CURSO_3D", "DIA DE CAMPO", "REFERENCIAS", imagenes=1)
entrega, _ = carpeta("CURSO_3D", "DIA DE CAMPO", "ENTREGA")
for n in ("Uno", "Dos", "Tres"):
    carpeta("CURSO_3D", "DIA DE CAMPO", "ENTREGA", n, imagenes=1)
win.add_folders([ejercicio, entrega])
win.save_state()
assert fila(entrega)["submissions"] == 3 and fila(ejercicio)["submissions"] == 2
# la carpeta de un alumno, puesta aparte, no es una clase y no debe salir su nombre
carpeta("2026_CLASE_B", "03_BODEGON", "Ana Perez", "v1", imagenes=1)
carpeta("2026_CLASE_B", "03_BODEGON", "Ana Perez", "v2", imagenes=1)
carpeta("2026_CLASE_B", "03_BODEGON", "Ana Perez", "v3", imagenes=1)
win.rescan()
win.add_folders([ana, eva, luis])
win.save_state()
assert {f["path"] for f in leido()["folders"]} == {clase, ejercicio, entrega}, \
    [f["path"] for f in leido()["folders"]]
assert "Perez" not in AVANCE.read_text(encoding="utf-8")

print("7. LA RUBRICA DE LA CLASE, POR SU NOMBRE")
win.rubric_store.rubrics.append(visor.read_rubric_json({"rubrics": [
    {"id": "r-1", "name": "Escena 3D", "criteria": [
        {"name": "Camara", "weight": 1, "levels": [{"name": "Bien", "points": 10}]}]}]})[0])
rid = win.rubric_store.rubrics[0]["id"]
win.folder_rubrics[ejercicio] = {"rubric": rid, "scope": "file"}
win.save_state()
assert fila(ejercicio)["rubric"] == "Escena 3D"
assert fila(entrega)["rubric"] == "Escena 3D", "la hereda de la carpeta de fuera"
assert fila(clase)["rubric"] is None

print("8. UNA CARPETA QUE YA NO ESTA NO SALE")
shutil.move(str(TMP / "CURSO_3D"), str(TMP / "aparte"))
win.rescan()
win.save_state()
assert {f["path"] for f in leido()["folders"]} == {clase}
shutil.move(str(TMP / "aparte"), str(TMP / "CURSO_3D"))
win.rescan()

print("9. SI FALLA, LA BIBLIOTECA SE GUARDA IGUAL")
visor.STATE_FILE.unlink()
bueno = win.class_progress
llamadas = []


def roto():
    llamadas.append(1)
    raise RuntimeError("a proposito")


win.class_progress = roto
real, sys.__stderr__ = sys.__stderr__, None                 # sin ensuciar la salida
win.save_state()
win.save_state()
sys.__stderr__ = real
assert visor.STATE_FILE.exists() and len(llamadas) == 1, "se intenta una vez, no a cada cambio"
assert "a proposito" in (TMP / visor.ERROR_LOG).read_text(encoding="utf-8")
win.class_progress = bueno
win._progress_broken = False

print("10. AL CERRAR QUEDA AL DIA")
visor.add_time(win.times, de_ana[1], T0 + 20000, 90)
win.close()
assert fila(clase)["last"] == T0 + 20090, fila(clase)

print("AVANCE.JSON OK")
