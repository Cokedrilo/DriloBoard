# -*- coding: utf-8 -*-
"""Check en las carpetas: se marca solo la primera vez que todos sus archivos
tienen nota, y despues manda el usuario."""
import json
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "check_carpetas"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QColor
from PySide6.QtCore import Qt

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"

img = QImage(40, 30, QImage.Format.Format_RGB32)
img.fill(QColor("#336699"))
rutas = {}
for alumno in ("Ana", "Luis"):
    (TMP / alumno).mkdir()
    rutas[alumno] = []
    for k in range(2):
        p = TMP / alumno / ("e%d.png" % k)
        img.save(str(p))
        rutas[alumno].append(str(p))
ana, luis = str(TMP / "Ana"), str(TMP / "Luis")

win = visor.MainWindow()
win.show()
win.add_folders([ana, luis])
app.processEvents()


def item(f):
    return next(i for i in win.folder_tree.all_items()
                if i.data(0, Qt.ItemDataRole.UserRole) == f)


def marcada(f):
    return item(f).checkState(0) == Qt.CheckState.Checked


print("1. SE MARCA SOLA")
assert not marcada(ana) and not marcada(luis)
win.store_note(rutas["Ana"][0], {"grade": 7.0})
assert not marcada(ana), "falta un archivo"
win.store_note(rutas["Ana"][1], {"comment": "solo comentario"})
assert not marcada(ana), "un comentario no es nota"
win.store_note(rutas["Ana"][1], {"grade": 5.5})
assert marcada(ana) and not marcada(luis)

print("2. A MANO: DESMARCAR Y NO VOLVER A MARCAR")
item(ana).setCheckState(0, Qt.CheckState.Unchecked)
assert ana not in win.folders_done
win.store_note(rutas["Ana"][0], {"grade": 8.0})
assert not marcada(ana), "ya se marco una vez: no se repite"
item(ana).setCheckState(0, Qt.CheckState.Checked)
assert marcada(ana) and ana in win.folders_done

print("3. MARCAR A MANO UNA SIN NOTAS")
item(luis).setCheckState(0, Qt.CheckState.Checked)
assert luis in win.folders_done

print("4. SE GUARDA")
win.save_state()
d = json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))
assert set(d["folders_done"]) == {ana, luis} and ana in d["folders_auto"]
win.close()
win2 = visor.MainWindow()
assert win2.folders_done == {ana, luis}
assert all(i.checkState(0) == Qt.CheckState.Checked
           for i in win2.folder_tree.all_items())
win2.close()
print("5. MEDIA CON COLOR JUNTO AL NOMBRE")
win3 = visor.MainWindow()
win3.show()
win3.add_folders([ana, luis])
app.processEvents()
media = lambda f: next(i for i in win3.folder_tree.all_items()
                       if i.data(0, Qt.ItemDataRole.UserRole) == f).data(0, visor.AVG_ROLE)
assert media(luis) is None
win3.store_note(rutas["Luis"][0], {"grade": 6.0})
assert media(luis) == 6.0, media(luis)
win3.store_note(rutas["Luis"][1], {"grade": 7.5})
assert media(luis) == 6.75, media(luis)
win3.set_show_notes(False)
assert media(luis) is None
win3.set_show_notes(True)
assert media(luis) == 6.75
win3.folder_tree.grab().save(str(TMP / "arbol.png"))    # pinta con el delegado
win3.close()

if visor.HAS_VIDEO:
    print("6. CON TIPOS QUE NO SE LISTAN, NO SE MARCA SOLA")
    visor.STATE_FILE = TMP / "biblioteca_tipos.json"
    clase = TMP / "clase"
    (clase / "Marta").mkdir(parents=True)
    foto = str(clase / "Marta" / "e0.png")
    img.save(foto)
    shutil.copy(APP / "tests" / "datos" / "muestra.webm", clase / "Marta" / "anim.webm")
    marta, raiz = str(clase / "Marta"), str(clase)
    win4 = visor.MainWindow()
    win4.show()
    win4.chk_videos.setChecked(True)
    win4.chk_recursive.setChecked(True)
    win4.add_folders([raiz])
    app.processEvents()
    win4.store_note(foto, {"grade": 8.0})
    assert marta not in win4.folders_done, "el video no tiene nota"
    win4.close()                                # se guarda: subcarpetas y Videos puestos
    # al abrir, la carga no puede refrescar a medias (solo imagenes, sin los
    # videos aun) y dar la carpeta por corregida
    win5 = visor.MainWindow()
    win5.show()
    app.processEvents()
    assert win5.recursive and win5.show_videos
    assert marta not in win5.folders_done and raiz not in win5.folders_done, \
        "al abrir se marco sola una carpeta con un video sin nota"
    # Videos quitado: el video no se ve, pero sigue sin nota
    win5.chk_videos.setChecked(False)
    app.processEvents()
    assert marta not in win5.folders_done and marta not in win5.folders_auto, \
        "con Videos quitado se dio por corregida"
    win5.chk_videos.setChecked(True)
    video = str(clase / "Marta" / "anim.webm")
    win5.store_note(video, {"grade": 6.0})
    assert marta in win5.folders_done, "con todo calificado si se marca"
    win5.close()
    print("   ni al abrir ni con Videos quitado; con todo calificado, si")

print("\nCHECK CARPETAS OK")
