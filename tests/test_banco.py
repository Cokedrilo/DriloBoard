# -*- coding: utf-8 -*-
"""1.8: banco de frases para los comentarios (lo de Feedback 3000)."""
import json
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "banco"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
from PySide6.QtGui import QImage, QColor
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

app = QApplication(sys.argv)
import driloboard as visor

# Las pruebas NUNCA tocan la biblioteca real ni el banco real
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"

ESP = [{"plano": "0010", "texto": "0010: ", "tag": "Plano", "col": 1, "color": "info"},
       {"plano": "Muy bueno", "texto": "Muy buen ejercicio :)", "tag": "Positivo", "col": 2,
        "color": "success"},
       {"plano": "Tarde", "texto": "Entregado {} dias tarde.", "tag": "Entrega", "col": 2,
        "color": "error"},
       {"plano": "Arco", "texto": "Falta arco en {} y en {}.", "tag": "Animación", "col": 1,
        "color": "purple"}]
(TMP / "feedback3000_ESP.json").write_text(json.dumps(ESP, ensure_ascii=False), encoding="utf-8")
ENG = [{"plano": "0210", "tomorrow": "0210:", "tag": "Shot", "col": 1, "color": "info"},
       {"plano": "Good", "texto": "Good.", "tag": "Positive", "col": 2, "color": "rainbow"},
       "basura", {"plano": "", "texto": "  "}]
(TMP / "feedback3000_ENG.json").write_text(json.dumps(ENG), encoding="utf-8")

print("1. DATOS")
assert visor.bank_name_from_file("/x/feedback3000_ESP.json") == "ESP"
assert visor.bank_name_from_file("/x/Mis frases.json") == "Mis frases"
limpias = visor.clean_phrases(ENG)
assert len(limpias) == 2, limpias
assert limpias[0]["texto"] == "" and limpias[0]["plano"] == "0210", "la errata no rompe nada"
assert limpias[1]["color"] == "white", "un color desconocido pasa a blanco"
respuestas = iter(["12", ""])
assert visor.fill_blanks("Falta en {} y en {}.", lambda n, t: next(respuestas)) == \
    "Falta en 12 y en ___."
assert visor.fill_blanks("a {} b", lambda n, t: None) is None, "cancelar no inserta nada"
assert visor.fill_blanks("sin huecos", lambda n, t: 1 / 0) == "sin huecos"
assert "<b>Muy bueno</b>" in visor.phrase_html(ESP[1]) and "___" in visor.phrase_html(ESP[2])
assert "&lt;b&gt;" in visor.phrase_html({"plano": "x", "texto": "<b>", "tag": ""})

store = visor.PhraseBank(TMP / "solo.json")
assert store.names() == ["Phrases"] and store.phrases == []
store.add_bank("ESP", ESP)
store.add_bank("ESP", ESP[:1])
assert store.names() == ["Phrases", "ESP", "ESP (2)"] and store.current == 2
store.rename("Inglés")
store.select(1)
otra = visor.PhraseBank(TMP / "solo.json")
assert otra.names() == ["Phrases", "ESP", "Inglés"] and otra.current == 1
assert len(otra.phrases) == 4 and otra.tags() == ["Animación", "Entrega", "Plano", "Positivo"]
otra.delete_bank()
assert otra.names() == ["Phrases", "Inglés"]
(TMP / "suelto.json").write_text(json.dumps(ESP), encoding="utf-8")
assert len(visor.PhraseBank(TMP / "suelto.json").phrases) == 4, "un banco suelto de Feedback 3000"
print("   limpiar, huecos, nombres, varios bancos y guardar/leer ok")

print("\n2. EL PANEL")
fotos = TMP / "fotos"
fotos.mkdir()
img = QImage(80, 60, QImage.Format.Format_RGB32)
img.fill(QColor("#4080c0"))
for n in ("ana.png", "luis.png"):
    img.save(str(fotos / n))
ana, luis = str(fotos / "ana.png"), str(fotos / "luis.png")

win = visor.MainWindow()
win.resize(1200, 800)
win.show()
win.show_bank()
app.processEvents()
bw = win.bank_window
bank = bw.bank
assert bank.import_file(str(TMP / "feedback3000_ESP.json"))
assert win.bank_store.name == "ESP" and len(win.bank_store.phrases) == 4
assert bank.lists[1].count() == 2 and bank.lists[2].count() == 2
assert "(2)" in bank.lbl_col[1].text()
assert bank.import_file(str(TMP / "feedback3000_ESP.json"), reemplazar=True)
assert win.bank_store.names().count("ESP") == 1, "reemplazar no duplica"
assert bank.import_file(str(TMP / "feedback3000_ENG.json"))
assert win.bank_store.name == "ENG" and len(win.bank_store.phrases) == 2
win.bank_store.select(win.bank_store.index_of("ESP"))
app.processEvents()
assert bank.cmb_bank.currentText() == "ESP" and bank.lists[1].count() == 2

# filtros
bank.cmb_tag[2].setCurrentIndex(bank.cmb_tag[2].findData("Entrega"))
assert [bank.lists[2].item(r).isHidden() for r in range(2)] == [True, False]
assert "1 / 2" in bank.lbl_col[2].text()
bank.cmb_tag[2].setCurrentIndex(0)
bank.txt_find[1].setText("arco")
assert [bank.lists[1].item(r).isHidden() for r in range(2)] == [True, False]
bank.txt_find[1].clear()
print("   importar (tambien con erratas), reemplazar, cambiar de banco y filtrar ok")

print("\n3. INSERTAR EN EL COMENTARIO")
win.note_editor.set_path(ana)
win._active_note = None
assert bank._editor() is win.note_editor
bank.insert_phrase(1)                                   # "Muy buen ejercicio :)"
assert win.note_editor.txt.toPlainText() == "Muy buen ejercicio :)\n", "y salta de linea"
pedidos = []
QInputDialog.getText = staticmethod(lambda *a, **k: (pedidos.append(a[2]) or ("3", True)))
bank.insert_phrase(2)                                   # "Entregado {} dias tarde."
assert win.note_editor.txt.toPlainText() == "Muy buen ejercicio :)\nEntregado 3 dias tarde.\n"
assert len(pedidos) == 1 and "Entregado {} dias tarde." in pedidos[0]
QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))
bank.insert_phrase(3)                                   # cancelar: nada
assert win.note_editor.txt.toPlainText().endswith("tarde.\n")
bank.insert_paragraph()
bank.insert_phrase(0)                                   # "0010: ": sin espacio colgando
assert win.note_editor.txt.toPlainText() == \
    "Muy buen ejercicio :)\nEntregado 3 dias tarde.\n\n0010:\n", repr(win.note_editor.txt.toPlainText())
win.note_editor.commit()
assert win.notes[ana]["comment"] == "Muy buen ejercicio :)\nEntregado 3 dias tarde.\n\n0010:"
# en mitad del texto, donde esta el cursor: al final de una linea no dobla el salto
c = win.note_editor.txt.textCursor()
c.setPosition(len("Muy buen ejercicio :)"))
win.note_editor.txt.setTextCursor(c)
bank.insert_phrase(1)
assert win.note_editor.txt.toPlainText().startswith(
    "Muy buen ejercicio :) Muy buen ejercicio :)\nEntregado"), repr(win.note_editor.txt.toPlainText())
assert win.note_editor.txt.textCursor().position() == len(
    "Muy buen ejercicio :) Muy buen ejercicio :)\n"), "el cursor queda en la linea siguiente"
win.undo()
app.processEvents()
assert win.notes[ana]["comment"].startswith("Muy buen ejercicio :)\nEntregado"), "se deshace"
# el editor que tocaste ultimo manda
win.preview.notes_box.set_path(luis) if win.preview.notes_box is not None else None
if win.preview.notes_box is not None:
    win.note_focused(win.preview.notes_box)
    assert bank._editor() is win.preview.notes_box
    win._active_note = None
# sin archivo elegido no se escribe
win.note_editor.set_path(None)
bank.insert_phrase(1)
assert "Choose a file" in bank.lbl_msg.text() and bank.lbl_msg.isVisibleTo(bank), \
    "el aviso sale en el propio banco"
win.note_editor.set_path(ana)
# con un clic de raton sobre la tarjeta
lst = bank.lists[2]
rect = lst.visualItemRect(lst.item(0))
antes = win.note_editor.txt.toPlainText()
QTest.mouseClick(lst.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
assert win.note_editor.txt.toPlainText() == antes + " Muy buen ejercicio :)\n", "el clic inserta"
assert bank.lbl_msg.text().startswith("\u2713 Added to the comment of ana.png")
# un doble clic de verdad (pulsar, soltar, doble, soltar) la pone una sola vez
win.note_editor.txt.clear()
for paso in ("press", "release", "dclick", "release"):
    {"press": QTest.mousePress, "release": QTest.mouseRelease,
     "dclick": QTest.mouseDClick}[paso](lst.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
assert win.note_editor.txt.toPlainText() == "Muy buen ejercicio :)\n", \
    "doble clic = una frase: %r" % win.note_editor.txt.toPlainText()
antes = win.note_editor.txt.toPlainText()
z = lst.delegate.zones(rect)
QTest.mouseClick(lst.viewport(), Qt.MouseButton.LeftButton, pos=z["check"].center())
assert bank.checked == {1} and bank.bulk.isVisibleTo(bank)
assert win.note_editor.txt.toPlainText() == antes, "la casilla no inserta"
# la barra de "varias a la vez" encoge la lista: en Windows sale una barra de
# desplazamiento con anchura y las tarjetas se estrechan. Se mide de nuevo
app.processEvents()
z = lst.delegate.zones(lst.visualItemRect(lst.item(0)))
eventos = []


class Espia(visor.QObject):
    def eventFilter(self, obj, e):
        if e.type() in (visor.QEvent.Type.MouseButtonPress, visor.QEvent.Type.MouseButtonRelease,
                        visor.QEvent.Type.MouseButtonDblClick):
            eventos.append((e.type().name, e.position().toPoint().toTuple()))
        return False


espia = Espia()
lst.viewport().installEventFilter(espia)
QTest.mouseClick(lst.viewport(), Qt.MouseButton.LeftButton, pos=z["edit"].center())
lst.viewport().removeEventFilter(espia)
assert bank.edit_idx == 1 and bank.in_title.text() == "Muy bueno" and bank.b_update.isVisibleTo(bank), \
    "lapiz: edit_idx=%r titulo=%r eventos=%r zonas=%r rect=%r viewport=%r zona_en=%r texto=%r msg=%r" % (
        bank.edit_idx, bank.in_title.text(), eventos, {k: v.getRect() for k, v in z.items()},
        lst.visualItemRect(lst.item(0)).getRect(), lst.viewport().size().toTuple(),
        lst.delegate.zone_at(lst.visualItemRect(lst.item(0)), z["edit"].center()),
        win.note_editor.txt.toPlainText()[-40:], win.statusBar().currentMessage())
bank.cancel_edit()
# un doble clic de verdad (como lo ve Windows) tambien llega a la zona
QTest.mouseDClick(lst.viewport(), Qt.MouseButton.LeftButton, pos=z["edit"].center())
QTest.mouseRelease(lst.viewport(), Qt.MouseButton.LeftButton, pos=z["edit"].center())
assert bank.edit_idx == 1, "el segundo clic seguido no se pierde"
bank.cancel_edit()
bank.clear_checks()
print("   clic, huecos {}, cancelar, parrafo, cursor, deshacer, casilla y lapiz ok")

print("\n4. EDITAR EL BANCO")
bank.in_title.setText("Luz")
bank.in_tag.setEditText("Iluminación")
bank.in_text.setPlainText("Revisa la luz del plano {}.")
bank.in_color.setCurrentIndex(bank.in_color.findData("warning"))
bank.add_phrase(1)
f = win.bank_store.phrases[-1]
assert f == {"plano": "Luz", "texto": "Revisa la luz del plano {}.", "tag": "Iluminación",
             "col": 1, "color": "warning"}, f
assert bank.in_title.text() == "" and bank.lists[1].count() == 3
assert "Iluminación" in [bank.cmb_tag[1].itemText(i) for i in range(bank.cmb_tag[1].count())]
bank.start_edit(4)
bank.in_text.setPlainText("Revisa la luz.")
bank.confirm_edit()
assert win.bank_store.phrases[4]["texto"] == "Revisa la luz." and bank.edit_idx is None
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
bank.delete_phrase(4)
assert len(win.bank_store.phrases) == 4
# varias a la vez
bank.toggle_check(0)
bank.toggle_check(3)
bank.cmb_bulk_color.setCurrentIndex(bank.cmb_bulk_color.findData("pink"))
bank.bulk_color()
assert [win.bank_store.phrases[i]["color"] for i in (0, 3)] == ["pink", "pink"]
assert not bank.checked and bank.bulk.isHidden()
bank.toggle_check(0)
bank.bulk_column(2)
assert win.bank_store.phrases[-1]["plano"] == "0010" and win.bank_store.phrases[-1]["col"] == 2
assert bank.lists[1].count() == 1 and bank.lists[2].count() == 3
bank.select_all(2)
assert len(bank.checked) == 3
bank.clear_checks()
# arrastrar de una columna a otra: se simula como queda tras soltar
a, b = bank.lists[1], bank.lists[2]
it = b.takeItem(0)
a.insertItem(0, it)
bank.on_reordered()
assert [f["plano"] for f in win.bank_store.phrases if f["col"] == 1] == ["Muy bueno", "Arco"]
# otro banco abierto a la vez se entera
otro = visor.CommentBank(win.bank_store, win, win.active_note_editor)
assert otro.lists[1].count() == 2 and otro.lists[2].count() == 2
bank.toggle_check(0)
bank.bulk_delete()
assert otro.lists[1].count() == 1, "los dos paneles comparten las frases"
otro.deleteLater()
# exportar en el formato de Feedback 3000
destino = TMP / "salida.json"
from PySide6.QtWidgets import QFileDialog
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(destino), ""))
bank.export_bank()
datos = json.loads(destino.read_text(encoding="utf-8"))
assert isinstance(datos, list) and set(datos[0]) == {"plano", "texto", "tag", "col", "color"}
assert len(datos) == len(win.bank_store.phrases)
print("   alta, edicion, borrado, color/columna en bloque, arrastre, dos paneles y exportar ok")

print("\n5. LA VENTANA GRANDE Y EL ESTADO")
viewer = visor.ImageViewer([ana, luis], 1, win)
viewer.show()
app.processEvents()
viewer.toggle_bank()
app.processEvents()
assert viewer.bank is not None and viewer.bank.isVisible()
assert viewer.bank._editor() is viewer.pane.notes_box and viewer.pane.notes_box.path == luis
viewer.pane.notes_box.txt.clear()
win.bank_store.set_phrases(win.bank_store.phrases + [
    {"plano": "Bien", "texto": "Bien hecho.", "tag": "", "col": 2, "color": "success"}])
viewer.bank.insert_phrase(len(win.bank_store.phrases) - 1)
assert viewer.pane.notes_box.txt.toPlainText() == "Bien hecho.\n"
assert win.active_note_editor() is not viewer.pane.notes_box, "la ventana suelta no escribe ahi"
viewer.pane.notes_box.toggle_bank = None
win.toggle_bank(viewer.pane.notes_box)                  # el boton Phrases de la ventana grande
assert viewer.bank.isHidden()
viewer.done(0)
assert win.notes[luis]["comment"] == "Bien hecho."

bw.chk_top.setChecked(True)
win.save_state()
st = json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))["bank_window"]
assert st["visible"] is True and st["on_top"] is True and len(st["geometry"]) == 4
win.toggle_bank()
assert not bw.isVisible()
win.toggle_bank()
assert bw.isVisible()
win.close()
st = json.loads(visor.STATE_FILE.read_text(encoding="utf-8"))["bank_window"]
assert st["visible"] is True, "cerrar DriloBoard recuerda que estaba abierta"
win2 = visor.MainWindow()
app.processEvents()
QTest.qWait(400)
assert win2.bank_window is not None and win2.bank_window.chk_top.isChecked()
assert win2.bank_store.name == win.bank_store.name
win2.close()
print("   panel en la ventana grande, el boton Phrases y la ventana recordada ok")

print("\n6. LOS FALLOS QUEDAN APUNTADOS")
visor.DATA_DIR = TMP
win3 = visor.MainWindow()
try:
    raise ValueError("fallo de prueba")
except ValueError:
    visor.log_errors(*sys.exc_info())
log = (TMP / visor.ERROR_LOG).read_text(encoding="utf-8")
assert "fallo de prueba" in log and "DriloBoard %s" % visor.VERSION in log
assert visor.ERROR_LOG in win3.statusBar().currentMessage()
win3.close()
print("   errores.log y aviso en la ventana ok")

print("\n7. PARRAFOS A PHRASES Y PHRASES EN ANOTACIONES DE FRAME")
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QDialog
import time as _time

assert visor.suggest_phrase_title("El arco del brazo derecho se rompe arriba en el extremo final") == \
    "El arco del brazo derecho se rompe"

win4 = visor.MainWindow()
win4.resize(1300, 860)
win4.show()
win4.add_folders([str(fotos)])
win4.chk_preview.setChecked(True)
win4.note_editor.set_path(ana)
win4.show_bank()
app.processEvents()
b4 = win4.bank_window.bank
assert b4.g_dst.isHidden(), "con una imagen no sale el selector File/Frame"

# guardar un parrafo del comentario de archivo en Phrases usando el boton +
win4.note_editor.txt.setPlainText("Primer parrafo\n\nRevisa el spacing del brazo en la bajada")
app.processEvents()
closer = win4.note_editor.closers[0]
bloque2 = win4.note_editor.txt.document().findBlockByNumber(2)
y2 = win4.note_editor.txt.blockBoundingGeometry(bloque2).translated(
    win4.note_editor.txt.contentOffset()).center().y()
p2 = QPointF(30, y2)
app.sendEvent(win4.note_editor.txt.viewport(), QMouseEvent(
    QEvent.Type.MouseMove, p2, win4.note_editor.txt.viewport().mapToGlobal(p2),
    Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
assert not closer.x.isHidden() and not closer.add.isHidden() and closer.linea == 2
assert closer.add.geometry().right() < win4.note_editor.txt.viewport().geometry().left(), \
    "el boton + no debe tapar el texto"

orig_exec = visor.SavePhraseDialog.exec
def _aceptar_b(self):
    self.in_tag.setEditText("Spacing")
    self._accept_col(2)
    return QDialog.DialogCode.Accepted
visor.SavePhraseDialog.exec = _aceptar_b
n_antes = len(win4.bank_store.phrases)
closer.add.click()
app.processEvents()
assert len(win4.bank_store.phrases) == n_antes + 1
nueva = win4.bank_store.phrases[-1]
assert nueva["texto"] == "Revisa el spacing del brazo en la bajada"
assert nueva["tag"] == "Spacing" and nueva["col"] == 2
assert "Saved to Phrases" in b4.lbl_msg.text()
# cancelar no anade nada
visor.SavePhraseDialog.exec = lambda self: QDialog.DialogCode.Rejected
app.sendEvent(win4.note_editor.txt.viewport(), QMouseEvent(
    QEvent.Type.MouseMove, p2, win4.note_editor.txt.viewport().mapToGlobal(p2),
    Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
closer.add.click()
assert len(win4.bank_store.phrases) == n_antes + 1
visor.SavePhraseDialog.exec = orig_exec
print("   boton + en parrafos guarda en Phrases (banco, categoria, columna) y cancelar no toca nada")

if visor.HAS_VIDEO:
    muestra = APP / "tests" / "datos" / "muestra.webm"
    vdest = fotos / "clip.webm"
    shutil.copy(muestra, vdest)
    vpath = str(vdest)
    win4.chk_videos.setChecked(True)
    win4.rescan()
    win4.note_editor.set_path(vpath)
    pv = win4.preview
    pv.show_path(vpath, immediate=True)
    lim = _time.time() + 6
    while _time.time() < lim and not (pv.showing_video and pv.player.duration() > 0
                                      and abs(pv._frame_us - 66666.7) < 50):
        app.processEvents()
        _time.sleep(0.01)
    assert pv.showing_video
    pv.step_frame(4)
    lim = _time.time() + 4
    while _time.time() < lim and not (pv._want_us is None and pv.frame_index(pv._frame_start_us) == 4):
        app.processEvents()
        _time.sleep(0.01)

    b4.refresh_target()
    assert not b4.g_dst.isHidden() and b4.b_dst_file.isChecked()
    # cambiar al destino Frame desde Phrases abre Annotate si estaba cerrado e inserta
    b4.b_dst_frame.click()
    app.processEvents()
    assert pv.review_on and b4.b_dst_frame.isChecked()
    assert "frame 4" in b4.lbl_target.text(), b4.lbl_target.text()

    # funciona aunque Notas/Grades este oculto
    win4.show_notes = False
    idx_nueva = len(win4.bank_store.phrases) - 1
    b4.insert_phrase(idx_nueva)
    assert pv.review_bar.txt.toPlainText() == "Revisa el spacing del brazo en la bajada"
    assert pv.reviews()[0]["frame"] == 4
    assert pv.reviews()[0]["comment"] == "Revisa el spacing del brazo en la bajada"

    # segunda frase con hueco {} en el mismo fotograma: entra en parrafo aparte, sin salto colgando
    win4.bank_store.add_phrase_to(win4.bank_store.current, {
        "plano": "Arco", "texto": "Falta arco en {}.", "tag": "Animación", "col": 1, "color": "info"})
    idx_arco = len(win4.bank_store.phrases) - 1
    QInputDialog.getText = staticmethod(lambda *a, **k: ("la mano", True))
    b4.insert_phrase(idx_arco)
    assert pv.review_bar.txt.toPlainText() == \
        "Revisa el spacing del brazo en la bajada\nFalta arco en la mano."
    assert pv.reviews()[0]["comment"] == \
        "Revisa el spacing del brazo en la bajada\nFalta arco en la mano."

    # el boton + tambien aparece en la caja del fotograma y guarda su parrafo
    pv.review_bar.txt.setFocus()
    app.processEvents()
    rcloser = pv.review_bar.txt.closer
    rbl = pv.review_bar.txt.document().findBlockByNumber(1)
    ry = pv.review_bar.txt.blockBoundingGeometry(rbl).translated(
        pv.review_bar.txt.contentOffset()).center().y()
    rp = QPointF(30, ry)
    app.sendEvent(pv.review_bar.txt.viewport(), QMouseEvent(
        QEvent.Type.MouseMove, rp, pv.review_bar.txt.viewport().mapToGlobal(rp),
        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    assert not rcloser.add.isHidden() and rcloser.linea == 1
    visor.SavePhraseDialog.exec = _aceptar_b
    n_fr = len(win4.bank_store.phrases)
    rcloser.add.click()
    visor.SavePhraseDialog.exec = orig_exec
    assert len(win4.bank_store.phrases) == n_fr + 1
    assert win4.bank_store.phrases[-1]["texto"] == "Falta arco en la mano."

    # al cambiar de fotograma, Phrases sigue escribiendo en el fotograma nuevo
    pv.step_frame(3)
    lim = _time.time() + 4
    while _time.time() < lim and not (pv._want_us is None and pv.frame_index(pv._frame_start_us) == 7):
        app.processEvents()
        _time.sleep(0.01)
    b4.insert_phrase(idx_nueva)
    assert [a["frame"] for a in pv.reviews()] == [4, 7]
    assert pv.reviews()[1]["comment"] == "Revisa el spacing del brazo en la bajada"

    # volver a File escribe de nuevo en el comentario del archivo
    win4.show_notes = True
    b4.b_dst_file.click()
    win4.note_editor.txt.clear()
    b4.insert_phrase(idx_nueva)
    assert win4.note_editor.txt.toPlainText() == "Revisa el spacing del brazo en la bajada\n"

    # en la ventana grande (ImageViewer), el boton Phrases de la barra de anotar apunta al frame
    iv = visor.ImageViewer([vpath], 0, win4)
    iv.show()
    lim = _time.time() + 6
    while _time.time() < lim and not (iv.pane.showing_video and iv.pane.player.duration() > 0):
        app.processEvents()
        _time.sleep(0.01)
    iv.pane.set_review_mode(True)
    iv.pane.step_frame(2)
    lim = _time.time() + 4
    while _time.time() < lim and not (iv.pane._want_us is None and iv.pane.frame_index(iv.pane._frame_start_us) == 2):
        app.processEvents()
        _time.sleep(0.01)
    iv.pane.review_bar.b_phrases.click()
    app.processEvents()
    assert iv.bank is not None and iv.bank.isVisible() and iv.bank.b_dst_frame.isChecked()
    iv.bank.insert_phrase(idx_nueva)
    assert iv.pane.review_bar.txt.toPlainText() == "Revisa el spacing del brazo en la bajada"
    assert any(a["frame"] == 2 for a in win4.reviews_of(vpath))
    iv.done(0)

    # volver a una imagen oculta el selector y devuelve Phrases al comentario del archivo
    pv.show_path(ana, immediate=True)
    app.processEvents()
    b4.refresh_target()
    assert b4.g_dst.isHidden() and b4._editor() is win4.note_editor
    print("   Phrases inserta en fotogramas (previa y ventana grande), cambia de frame y vuelve a File ok")
win4.close()

print("\nBANCO OK")
