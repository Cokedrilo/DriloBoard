# -*- coding: utf-8 -*-
"""Carpetas renombradas fuera de DriloBoard (en Finder): la biblioteca las
encuentra por su numero en el disco y las notas las siguen.
1. Con la app abierta: el alumno, la clase y la raiz; deshacer no las pierde.
2. Con la app cerrada: al abrir ya estan en su sitio.
3. Una biblioteca de antes, sin numeros: por los archivos que tenia.
4. Solo cambia la mayuscula.
"""
import json
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "renombrar_carpetas"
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
C = visor.canon_path


def imagen(ruta: Path) -> str:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    im = QImage(40, 30, QImage.Format.Format_RGB32)
    im.fill(QColor("#336699"))
    assert im.save(str(ruta))
    return C(str(ruta))


def ventana():
    w = visor.MainWindow()
    w.show()
    app.processEvents()
    return w


def cerrar(w):
    w.save_state()
    w._closing = True
    w.close()
    app.processEvents()


# ------------------------------------------------------------------ 1
print("1. CON LA APP ABIERTA")
raiz = TMP / "Entregas"
a0 = imagen(raiz / "Grupo A" / "Ana" / "e0.png")
l0 = imagen(raiz / "Grupo A" / "Luis" / "e0.png")
w = ventana()
w.chk_recursive.setChecked(True)
w.add_folders([C(str(raiz))])
w.notes[a0] = {"grade": 9.0, "comment": "Muy bien"}
w.notes[l0] = {"grade": 6.0}
ana = C(str(raiz / "Grupo A" / "Ana"))
w.folder_comments[ana] = "Buen trabajo"
w.folder_grades[ana] = 8.5
w.folders_done.add(ana)
w.reload_note_editors()
w.remember_folder_ids()
assert ana in w.folder_ids and C(str(raiz)) in w.folder_ids

# el alumno
os.rename(raiz / "Grupo A" / "Ana", raiz / "Grupo A" / "Ana Garcia")
pares = w.relink_renamed_folders()
ana2 = C(str(raiz / "Grupo A" / "Ana Garcia"))
a2 = C(str(raiz / "Grupo A" / "Ana Garcia" / "e0.png"))
assert pares == [(ana, ana2)], pares
assert w.notes.get(a2) == {"grade": 9.0, "comment": "Muy bien"} and a0 not in w.notes
assert w.folder_comments.get(ana2) == "Buen trabajo" and w.folder_grades.get(ana2) == 8.5
assert ana2 in w.folders_done
assert w.notes.get(l0) == {"grade": 6.0}, "Luis no se toca"
assert w.relink_renamed_folders() == [], "una segunda vez no hace nada"

# la clase (carpeta de en medio, sin datos propios)
os.rename(raiz / "Grupo A", raiz / "Grupo A 2026")
pares = w.relink_renamed_folders()
a3 = C(str(raiz / "Grupo A 2026" / "Ana Garcia" / "e0.png"))
l3 = C(str(raiz / "Grupo A 2026" / "Luis" / "e0.png"))
assert w.notes.get(a3, {}).get("grade") == 9.0 and w.notes.get(l3) == {"grade": 6.0}, w.notes

# la raiz
os.rename(raiz, TMP / "Entregas 2026")
raiz = TMP / "Entregas 2026"
w.rescan()                              # Refresh tambien las busca
a4 = C(str(raiz / "Grupo A 2026" / "Ana Garcia" / "e0.png"))
assert C(str(raiz)) in w.folders and C(str(TMP / "Entregas")) not in w.folders
assert w.notes.get(a4, {}).get("grade") == 9.0
assert a4 in w.model.paths(), "la cuadricula ensena la carpeta nueva"

# deshacer un paso anterior trae rutas viejas: se arreglan solas
w.push_undo("prueba")
w.notes[a4] = {"grade": 3.0}
w.undo()
assert w.notes.get(a4, {}).get("grade") == 9.0
w.push_undo("poner nota")
w.notes[l3.replace(str(TMP / "Entregas"), str(raiz))] = {"grade": 7.0}
w.undo()
assert all(os.path.exists(os.path.dirname(p)) for p in w.notes), w.notes
cerrar(w)
print("   alumno, clase y raiz renombrados: las notas siguen; deshacer OK")

# ------------------------------------------------------------------ 2
print("2. CON LA APP CERRADA")
os.rename(raiz / "Grupo A 2026" / "Luis", raiz / "Grupo A 2026" / "Luis Perez")
w = ventana()
l5 = C(str(raiz / "Grupo A 2026" / "Luis Perez" / "e0.png"))
assert w.notes.get(l5) == {"grade": 6.0}, w.notes
assert not w._missing_at_start
cerrar(w)
print("   renombrada con la app cerrada: al abrir esta OK")

# ------------------------------------------------------------------ 3
print("3. BIBLIOTECA DE ANTES (SIN NUMEROS)")
data = json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))
data.pop("folder_ids", None)
visor.STATE_FILE.write_text(json.dumps(data), encoding="utf-8")
os.rename(raiz / "Grupo A 2026" / "Luis Perez", raiz / "Grupo A 2026" / "Luis P")
imagen(raiz / "Grupo A 2026" / "Otro" / "x.png")     # una nueva que no casa
w = ventana()
l6 = C(str(raiz / "Grupo A 2026" / "Luis P" / "e0.png"))
assert w.notes.get(l6) == {"grade": 6.0}, w.notes
assert C(str(raiz / "Grupo A 2026" / "Luis P")) in w.folder_ids, "ya se apunta"
cerrar(w)
print("   sin numeros, por los archivos: OK")

# ------------------------------------------------------------------ 4
print("4. SOLO LA MAYUSCULA")
w = ventana()
vieja = raiz / "Grupo A 2026" / "Luis P"
tmp = raiz / "Grupo A 2026" / "_tmp_"
os.rename(vieja, tmp)
os.rename(tmp, raiz / "Grupo A 2026" / "LUIS P")
w.relink_renamed_folders()
l7 = C(str(raiz / "Grupo A 2026" / "LUIS P" / "e0.png"))
assert w.notes.get(l7) == {"grade": 6.0}, w.notes
cerrar(w)
print("   cambio de mayusculas OK")

print("\nRENOMBRAR CARPETAS OK")
sys.stdout.flush()
os._exit(0)
