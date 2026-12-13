# -*- coding: utf-8 -*-
"""Pruebas de previsualizacion hover en miniaturas (GIF y video, estilo FormoXus)
y % Ease in / Ease out en el fotograma seleccionado de las curvas (arcos/splines)."""
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "hover_y_ease"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem

app = QApplication.instance() or QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_pruebas.json"
visor.CACHE_DIR = TMP / "cache"
visor.CACHE_DIR.mkdir(parents=True, exist_ok=True)


def espera(cond, seg=10.0):
    fin = time.monotonic() + seg
    while not cond() and time.monotonic() < fin:
        app.processEvents()
        time.sleep(0.01)
    return cond()


# =========================================================================== #
#  1. PREVISUALIZACION HOVER EN MINIATURAS (GIF Y VIDEO)
# =========================================================================== #
print("1. HOVER PREVIEW EN MINIATURAS (GIF Y VIDEO)")
carp = TMP / "medios"
carp.mkdir()

gif_src = APP / "tests" / "datos" / "muestra.gif"
vid_src = APP / "tests" / "datos" / "muestra.webm"
gif_p = visor.canon_path(str(carp / "anim.gif"))
vid_p = visor.canon_path(str(carp / "clip.webm"))
img_p = visor.canon_path(str(carp / "fija.png"))
static_gif_p = visor.canon_path(str(carp / "quieto.gif"))

shutil.copy2(gif_src, gif_p)
shutil.copy2(vid_src, vid_p)
im_fija = QImage(80, 60, QImage.Format.Format_RGB32)
im_fija.fill(QColor("#336699"))
assert im_fija.save(img_p)
# GIF89a valido de 1 solo fotograma (Qt solo lee GIF, no escribe)
Path(static_gif_p).write_bytes(
    b"GIF89a\x02\x00\x02\x00\x80\x00\x00\x33\x66\x99\xff\xff\xff"
    b"\x2c\x00\x00\x00\x00\x02\x00\x02\x00\x00\x02\x02\x44\x01\x00\x3b"
)

win = visor.MainWindow()
win.resize(1100, 760)
win.show()
win.chk_videos.setChecked(True)
win.add_folders([str(carp)])
app.processEvents()
assert espera(lambda: not win.model._pending and win.model.rowCount() == 4), win.model.paths()

hv = win.thumb_hover
assert hv is not None

# 1a. GIF animado: hover_at recorre fotogramas, cambia pixmap y etiqueta
hv.hover_at(gif_p, 0.05)
st0 = hv.state_for(gif_p)
assert st0 is not None and not st0["pixmap"].isNull(), st0
assert st0["label"].startswith("1 / "), st0["label"]
col0 = st0["pixmap"].toImage().pixelColor(10, 10)

hv.hover_at(gif_p, 0.85)
st1 = hv.state_for(gif_p)
assert st1 is not None and not st1["pixmap"].isNull()
assert st1["label"] != st0["label"], (st0["label"], st1["label"])
col1 = st1["pixmap"].toImage().pixelColor(10, 10)
assert col1 != col0, "el fotograma del GIF debe cambiar al mover el raton"

# Al quedarse quieto arranca reproduccion en bucle dentro de la miniatura
idx_antes = hv._gif.index
hv._start_idle_play()
assert hv._gif.playing
assert espera(lambda: hv._gif.index != idx_antes, seg=3.0), "el GIF debe animarse en hover"

# Pintado real con ThumbDelegate: linea roja #ff453a sobre la miniatura
row_gif = win.model._row[gif_p]
idx_gif = win.model.index(row_gif)
lienzo = QImage(220, 220, QImage.Format.Format_RGB32)
lienzo.fill(QColor("#1e1e1e"))
opt = QStyleOptionViewItem()
opt.rect = lienzo.rect()
opt.decorationSize = win.view.iconSize()
p = QPainter(lienzo)
win.view.itemDelegate().paint(p, opt, idx_gif)
p.end()
# Debe aparecer el color rojo #ff453a de la linea de scrub
rojos = sum(
    1 for y in range(0, 220, 3) for x in range(0, 220, 2)
    if (lienzo.pixelColor(x, y).red() > 230 and lienzo.pixelColor(x, y).green() < 90
        and lienzo.pixelColor(x, y).blue() < 80)
)
assert rojos > 10, f"no se pinto la linea roja de scrub ({rojos})"

# GIF estatico de 1 fotograma e imagen normal no activan hover
hv.hover_at(static_gif_p, 0.5)
assert hv.active_path() is None and hv.state_for(static_gif_p) is None
hv.hover_at(img_p, 0.5)
assert hv.active_path() is None

# 1b. Video: scrub continuo SIN esperar al idle_timer (PausedState debe emitir fotogramas reales)
hv.VIDEO_IDLE_PLAY_MS = 60000            # asegura que no arranca idle play durante el scrub
hv.hover_at(vid_p, 0.10)
st_v = hv.state_for(vid_p)
assert st_v is not None and abs(st_v["fraction"] - 0.10) < 1e-6
assert espera(lambda: hv._vid_loaded and not hv._pixmap.isNull(), seg=8.0), (hv._vid_loaded, hv._vid_dur)
assert not hv._vid_playing, "el primer fotograma debe llegar en pausa sin esperar a idle play"
assert "/" in hv.state_for(vid_p)["label"], hv.state_for(vid_p)["label"]
im_v1 = hv.state_for(vid_p)["pixmap"].toImage()

# Scrub a otro punto del video (0.85) y comprobar que el fotograma CAMBIA realmente
time.sleep(0.08)
hv.hover_at(vid_p, 0.85)
assert abs(hv.state_for(vid_p)["fraction"] - 0.85) < 1e-6
assert espera(lambda: hv.state_for(vid_p)["pixmap"].toImage() != im_v1, seg=5.0), \
    "al mover el raton por el video la miniatura debe cambiar al nuevo fotograma"
assert not hv._vid_playing

# Al salir (evento Leave sobre el viewport) vuelve a la miniatura estatica y suelta el archivo
ev_leave = QEvent(QEvent.Type.Leave)
hv.eventFilter(win.view.viewport(), ev_leave)
assert hv.active_path() is None and hv.state_for(vid_p) is None
assert hv._player is not None and hv._player.source().isEmpty(), "al salir debe soltar el archivo"
hv.VIDEO_IDLE_PLAY_MS = visor.ThumbHoverPreview.VIDEO_IDLE_PLAY_MS
print("   GIF scrub + idle play, linea roja en delegate, video scrub real (PausedState) y limpieza ok")


# =========================================================================== #
#  2. % EASE IN / EASE OUT EN EL FRAME SELECCIONADO (ARCOS / SPLINES)
# =========================================================================== #
print("\n2. EASE IN / EASE OUT EN EL FRAME SELECCIONADO")
nodos = visor.build_spline_nodes([(20, 140), (160, 40), (300, 140)])

# 2a. Etiquetas de SplineBar
sb = visor.SplineBar()
assert sb.sld_ease_in.titulo == "Ease in"
assert sb.sld_ease_out.titulo == "Ease out"

# 2b. Matematica por tramos: ease in/out en un frame intermedio (paso 8 de 16)
sp = {
    "id": "sp_mid", "color": "#00cc66", "grosor": 4.0, "w": 320, "h": 180,
    "start_ms": 100, "frame_ms": 40.0, "steps": 16,
    "ease_start": 0, "ease_end": 0, "eases": {},
    "shape": "circle", "nodes": nodos,
}
visor.set_spline_step_ease(sp, 8, ease_in=80, ease_out=80)
assert visor.spline_step_ease(sp, 8) == (80, 80)
assert abs(visor.spline_eval_ease(8 / 16, sp) - 0.5) < 1e-6, "pasa exactamente por el frame 8"
# Al acercarse al frame 8 (paso 7/16) el spacing se aprieta hacia 0.5 (> 7/16)
assert visor.spline_eval_ease(7 / 16, sp) > 7 / 16 + 0.03, visor.spline_eval_ease(7 / 16, sp)
# Al salir del frame 8 (paso 9/16) el spacing se aprieta saliendo de 0.5 (< 9/16)
assert visor.spline_eval_ease(9 / 16, sp) < 9 / 16 - 0.03, visor.spline_eval_ease(9 / 16, sp)
# Estrictamente monotona en todo [0, 1]
vals = [visor.spline_eval_ease(k / 32, sp) for k in range(33)]
assert all(vals[i] <= vals[i + 1] + 1e-9 for i in range(32)), vals

# Bordes: en step 0 no hay ease_in; en step=steps no hay ease_out
visor.set_spline_step_ease(sp, 0, ease_in=90, ease_out=60)
assert visor.spline_step_ease(sp, 0) == (0, 60)
assert sp["ease_start"] == 60
visor.set_spline_step_ease(sp, 16, ease_in=55, ease_out=90)
assert visor.spline_step_ease(sp, 16) == (55, 0)
assert sp["ease_end"] == 55

# Reescalado proporcional al cambiar steps (16 -> 32: paso 8 pasa a paso 16)
visor.rescale_spline_eases(sp, 32)
assert sp["steps"] == 32
assert visor.spline_step_ease(sp, 16) == (80, 80)
assert visor.spline_step_ease(sp, 0) == (0, 60)
assert visor.spline_step_ease(sp, 32) == (55, 0)

# Persistencia y retrocompatibilidad con bibliotecas viejas (sin clave 'eases')
viejo = {
    "id": "legacy", "color": "#ff3b30", "grosor": 4.0, "w": 320, "h": 180,
    "start_ms": 0, "frame_ms": 40.0, "steps": 10,
    "ease_start": 70, "ease_end": 35, "shape": "cube", "nodes": nodos,
}
limpio = visor.clean_spline(viejo)
assert visor.spline_step_ease(limpio, 0) == (0, 70)
assert visor.spline_step_ease(limpio, 10) == (35, 0)
assert abs(visor.spline_eval_ease(0.25, limpio) - visor.spline_ease(0.25, 70, 35)) < 1e-6

exp = visor.build_export([], [], {}, video_splines={"/tmp/a.mp4": [sp]})
leidas = visor.read_export_splines(exp, exp["raiz"])    # en Windows, \\tmp\\a.mp4
assert len(leidas) == 1, leidas
rec = next(iter(leidas.values()))[0]
assert visor.spline_step_ease(rec, 16) == (80, 80)

# 2c. Flujo interactivo en PreviewPane: los sliders siguen al frame seleccionado
pane = visor.PreviewPane()
pane._ensure_player()
pane.showing_video = True
pane.loaded_path = "/tmp/clip.mp4"
pane._frame_us = 40000
pane._frame_start_us = 100_000           # frame 2 -> step 0 de la curva
pane.video_item.setSize(QRectF(0, 0, 320, 180).size())
pane.overlay.set_box(QRectF(0, 0, 320, 180))

store = {}
pane.splines_for = lambda p: list(store.get(p, []))
pane.on_splines_changed = lambda p, items, desc, coalesce=False: (
    store.__setitem__(p, list(items)) if items else store.pop(p, None))

pane.set_review_mode(True)
pane._on_review_tool("spline")
pane._on_spline_created([[30, 140], [160, 40], [290, 140]])
assert len(pane.splines()) == 1

# En frame inicial (step 0): Ease in deshabilitado, Ease out habilitado
assert not pane.spline_bar.sld_ease_in.isEnabled()
assert pane.spline_bar.sld_ease_out.isEnabled()
pane.spline_bar.sld_ease_out.setValue(45)
assert visor.spline_step_ease(pane.splines()[0], 0) == (0, 45)

# Movemos al frame intermedio (step 8: 100ms + 8*40ms = 420ms)
pane._frame_start_us = 420_000
pane._sync_review(force=True)
assert pane.spline_bar.sld_ease_in.isEnabled()
assert pane.spline_bar.sld_ease_out.isEnabled()
assert pane.spline_bar.sld_ease_in.value() == 0
assert pane.spline_bar.sld_ease_out.value() == 0
assert "8/16" in pane.spline_bar.lbl_ease_frame.text(), pane.spline_bar.lbl_ease_frame.text()

pane.spline_bar.sld_ease_in.setValue(75)
pane.spline_bar.sld_ease_out.setValue(65)
assert visor.spline_step_ease(pane.splines()[0], 8) == (75, 65)
assert visor.spline_step_ease(pane.splines()[0], 0) == (0, 45), "no pisa el ease de otros frames"

# Movemos al ultimo frame (step 16: 100ms + 16*40ms = 740ms)
pane._frame_start_us = 740_000
pane._sync_review(force=True)
assert pane.spline_bar.sld_ease_in.isEnabled()
assert not pane.spline_bar.sld_ease_out.isEnabled()
pane.spline_bar.sld_ease_in.setValue(50)
assert visor.spline_step_ease(pane.splines()[0], 16) == (50, 0)

# Al volver al frame 8, los sliders recuperan (75, 65) automaticamente
pane._frame_start_us = 420_000
pane._sync_review(force=True)
assert (pane.spline_bar.sld_ease_in.value(), pane.spline_bar.sld_ease_out.value()) == (75, 65)

# Clic sobre un tick en ReviewOverlay dispara on_spline_step_clicked
saltos = []
pane.overlay.on_spline_step_clicked = lambda st: saltos.append(st)
sp_now = pane.splines()[0]
tabla = visor.spline_table(sp_now["nodes"], samples_per_seg=32)
tx, ty, _, _ = visor.spline_sample(tabla, visor.spline_eval_ease(4 / 16, sp_now))
hit = pane.overlay._hit_spline(QPointF(tx, ty))
assert hit is not None and hit[2] == "step" and hit[1] == 4, hit

class _Ev:
    def __init__(self, pos):
        self._p = pos
    def button(self): return Qt.MouseButton.LeftButton
    def pos(self): return self._p
    def modifiers(self): return Qt.KeyboardModifier.NoModifier
    def accept(self): pass
    def ignore(self): pass

pane.overlay.mousePressEvent(_Ev(QPointF(tx, ty)))
assert saltos == [4], saltos

# Pintado completo con halo en frame seleccionado y marcas ambar
canvas = QImage(320, 180, QImage.Format.Format_RGB32)
canvas.fill(QColor(12, 12, 12))
p = QPainter(canvas)
pane.overlay.paint(p, None, None)
p.end()
print("   Ease in/out por frame, reescalado, retrocompatibilidad, clic en tick y pintado ok")

win.close()
pane.stop_video()
app.processEvents()
print("\nHOVER Y EASE IN/OUT: TODO OK")
