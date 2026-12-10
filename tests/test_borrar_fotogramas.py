# -*- coding: utf-8 -*-
"""Borrar fotogramas dibujados de un video: uno, varios elegidos en una lista
o todos, siempre en un solo paso de deshacer."""
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "borrar_fotogramas"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
MUESTRA = APP / "tests" / "datos" / "muestra.webm"      # 3 s a 15 fps, 320 x 180

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"

if not visor.HAS_VIDEO:
    print("sin QtMultimedia: no hay reproductor que probar")
    print("\nBORRAR FOTOGRAMAS OK (sin modulo de video)")
    sys.exit(0)


def espera(cond, ms=8000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.003)
    return cond()


carpeta = TMP / "clase"
carpeta.mkdir()
video = carpeta / "gesto.webm"
shutil.copy(MUESTRA, video)
vpath = visor.canon_path(str(video))

w = visor.MainWindow()
w.resize(1300, 900)
w.show()
w.add_folders([str(carpeta)])
w.chk_videos.setChecked(True)
w.chk_preview.setChecked(True)
w.view.setCurrentIndex(w.model.index(0))
p = w.preview
assert espera(lambda: p.showing_video and p.player.duration() > 0)
assert espera(lambda: abs(p._frame_us - 66666.7) < 50), p._frame_us

FOTOGRAMAS = (2, 5, 8, 12)
ms_de = {n: int(round(n * 66.6667)) for n in FOTOGRAMAS}
trazo = {"tipo": "flecha", "puntos": [[10, 10], [60, 40]], "color": "#e6542f", "grosor": 3}
original = [{"ms": ms_de[n], "frame": n, "w": 320, "h": 180,
             "comment": "mira el %d" % n if n != 8 else "", "draw": [trazo]}
            for n in FOTOGRAMAS]
w.video_reviews[vpath] = [dict(a) for a in original]
p.refresh_marks()
frames = lambda: [a["frame"] for a in w.reviews_of(vpath)]
assert frames() == [2, 5, 8, 12] and len(p.rv_track.lista) == 4

print("1. UNO, DESDE LA PISTA")
p.rv_track.deleteOne.emit(ms_de[5])
assert frames() == [2, 8, 12] and len(p.rv_track.lista) == 3
assert "frame 5" in visor.shown_text(w._undo[-1][0]), visor.shown_text(w._undo[-1][0])
w.undo()
assert frames() == [2, 5, 8, 12], "Ctrl+Z lo trae"
print("   borrado el fotograma 5; Ctrl+Z lo devuelve")

print("\n2. VARIOS, EN LA LISTA")
p._go_to_frame_us(ms_de[8] * 1000)
assert espera(lambda: p._want_us is None and p.frame_index(p._frame_start_us) == 8)
vistos = []


def elegir(dlg, marcar):
    vistos.append(dlg.chosen())
    for i in range(dlg.lista.count()):
        it = dlg.lista.item(i)
        if it.data(Qt.ItemDataRole.UserRole) in marcar:
            dlg.lista.itemClicked.emit(it)          # un clic en la fila la marca
    assert dlg.b_ok.isEnabled() and dlg.b_ok.text() == "Delete %d" % len(dlg.chosen())
    return QDialog.DialogCode.Accepted


visor.DeleteReviewsDialog.exec = lambda dlg: elegir(dlg, {ms_de[2]})
p.choose_reviews_to_delete()
assert vistos[-1] == [ms_de[8]], "sale marcado el fotograma en que estas: %s" % vistos
assert frames() == [5, 12], frames()
pasos = len(w._undo)
w.undo()
assert frames() == [2, 5, 8, 12] and len(w._undo) == pasos - 1, "un solo paso de deshacer"
print("   marcado el actual (8), anadido el 2: se borran los dos en un paso")

print("\n3. TODOS, CON EL BOTON ALL")


def todos(dlg):
    dlg._mark_all(True)
    assert len(dlg.chosen()) == 4
    dlg._mark_all(False)
    assert not dlg.b_ok.isEnabled(), "sin nada marcado no se puede borrar"
    dlg._mark_all(True)
    return QDialog.DialogCode.Accepted


visor.DeleteReviewsDialog.exec = todos
p.choose_reviews_to_delete()
assert frames() == [] and vpath not in w.video_reviews
assert not p.rv_track.lista
w.undo()
assert frames() == [2, 5, 8, 12]
visor.DeleteReviewsDialog.exec = lambda dlg: QDialog.DialogCode.Rejected
p.choose_reviews_to_delete()
assert frames() == [2, 5, 8, 12], "Cancel no borra nada"
print("   All, None y Cancel")

print("\n4. EL MENU DE COMMENTS Y LA REJILLA")
p.set_review_mode(True)
app.processEvents()
textos = [a.text() for a in p.review_bar.menu_list.actions()]
assert textos[-1] == "Delete drawn frames…", textos
w.delete_all_reviews([vpath])
assert frames() == [] and not p.rv_track.lista
assert "4 drawn frames deleted" in w.statusBar().currentMessage()
w.undo()
assert frames() == [2, 5, 8, 12]
print("   la lista de Comments la ofrece; la rejilla borra todos los del video")

print("\n5. MCP")
mcp = visor.McpTools(w)
r = mcp.t_delete_video_annotations({"path": vpath, "frames": [5, 12]})
assert r == {"deleted": 2, "frame_comments": 2} and frames() == [2, 8], r
try:
    mcp.t_delete_video_annotations({"path": vpath, "frames": [99]})
    raise AssertionError("un fotograma sin anotar deberia fallar")
except visor.McpError as e:
    assert "99" in str(e)
r = mcp.t_delete_video_annotations({"path": vpath})
assert r["deleted"] == 2 and frames() == []
w.undo()
w.undo()
assert frames() == [2, 5, 8, 12]
print("   unos pocos por numero de fotograma, o todos")

w.close()
print("\nBORRAR FOTOGRAMAS OK")
