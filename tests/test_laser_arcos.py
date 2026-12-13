# -*- coding: utf-8 -*-
"""Pruebas del pincel efimero (laser) y del arc tracker en DriloBoard."""
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

import driloboard as db

app = QApplication.instance() or QApplication([])


def test_iconos_y_barra():
    for kind in ("laser", "arc"):
        ico = db.tool_icon(kind)
        assert not ico.isNull(), f"icono {kind} nulo"
    rb = db.ReviewBar()
    assert "laser" in rb.tool_buttons
    assert "arc" in rb.tool_buttons
    rb.set_state("0:01.0 · frame 24", False, False, 0, has_arcs=True, arc_active=True)
    assert rb.b_undo.isEnabled()
    assert rb.b_clear.isEnabled()
    assert rb.b_list.isEnabled()
    rb.set_list([], n_arcs=2)
    textos = [a.text() for a in rb.menu_list.actions()]
    assert any("Clear all arcs (2)" in t for t in textos), textos
    print("   iconos y ReviewBar OK")


def test_pincel_efimero():
    ov = db.ReviewOverlay()
    ov.set_box(QRectF(0, 0, 320, 180))
    guardados = []
    ov.on_shape = lambda f: guardados.append(f)
    ov.can_draw = lambda: False  # simula video reproduciendose: el laser igual dibuja

    ov.set_tool("laser")

    class FakeEvent:
        def __init__(self, pos, btn=Qt.MouseButton.LeftButton, mods=Qt.KeyboardModifier.NoModifier):
            self._pos = pos
            self._btn = btn
            self._mods = mods
            self.accepted = False

        def button(self):
            return self._btn

        def pos(self):
            return self._pos

        def modifiers(self):
            return self._mods

        def accept(self):
            self.accepted = True

        def ignore(self):
            self.accepted = False

    ov.mousePressEvent(FakeEvent(QPointF(20, 30)))
    assert ov.live is not None and ov.live["tipo"] == "laser"
    ov.mouseMoveEvent(FakeEvent(QPointF(80, 90)))
    ov.mouseMoveEvent(FakeEvent(QPointF(150, 70)))
    ov.mouseReleaseEvent(FakeEvent(QPointF(150, 70)))

    assert ov.live is None
    assert len(guardados) == 0, "el pincel efimero no debe guardar formas"
    assert len(ov.ephemeral) == 1
    assert ov._laser_timer.isActive()

    # Pintado sobre imagen real
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    img.fill(QColor(20, 20, 20))
    p = QPainter(img)
    ov.paint(p, None, None)
    p.end()
    assert img.pixelColor(20, 30) != QColor(20, 20, 20), "el inicio del trazo laser debe pintarse"
    assert img.pixelColor(150, 70) != QColor(20, 20, 20), "el final del trazo laser debe pintarse"

    # Expiracion automatica
    ov.ephemeral[0]["born"] = time.monotonic() - (db.LASER_HOLD_S + db.LASER_FADE_S + 0.1)
    ov._tick_laser()
    assert len(ov.ephemeral) == 0
    assert not ov._laser_timer.isActive()
    print("   pincel efimero (dibujo, render y expiracion) OK")


def test_arc_tracker_datos_y_render():
    raw = {
        "/tmp/shot.mp4": [
            {
                "id": "arc1",
                "color": "#ff3b30",
                "grosor": 4.0,
                "w": 320,
                "h": 180,
                "puntos": [
                    {"ms": 200, "frame": 5, "x": 160.0, "y": 40.0},
                    {"ms": 100, "frame": 2, "x": 40.0, "y": 140.0},
                    {"ms": 300, "frame": 7, "x": 280.0, "y": 140.0},
                ],
            }
        ]
    }
    limpios = db.clean_arcs(raw)
    assert "/tmp/shot.mp4" in limpios
    pts = limpios["/tmp/shot.mp4"][0]["puntos"]
    assert [pt["ms"] for pt in pts] == [100, 200, 300], "debe ordenar por ms"

    # Exportacion e importacion portable
    exp = db.build_export([], [], {}, video_arcs=limpios)
    assert "video_arcs" in exp
    vueltos = db.read_export_arcs(exp, exp["raiz"])
    assert len(vueltos) == 1

    # Pintado con review_frame_image
    base = QImage(320, 180, QImage.Format.Format_RGB32)
    base.fill(QColor(15, 15, 15))
    pintada = db.review_frame_image(base, None, caption=False,
                                    arcs=limpios["/tmp/shot.mp4"], ms=200.0, tol_ms=20.0)
    assert pintada.pixelColor(160, 40) != QColor(15, 15, 15), "el arco debe pintarse en el frame"
    print("   arc tracker (datos, exportacion y render) OK")


def test_arc_tracker_flujo_preview():
    pane = db.PreviewPane()
    pane._ensure_player()
    pane.showing_video = True
    pane.loaded_path = "/tmp/clip.mp4"
    pane._frame_us = 40000
    pane._frame_start_us = 100_000
    pane.video_item.setSize(QRectF(0, 0, 320, 180).size())
    pane.overlay.set_box(QRectF(0, 0, 320, 180))

    store = {}
    pane.arcs_for = lambda p: list(store.get(p, []))
    pane.on_arcs_changed = lambda p, items, desc: store.__setitem__(p, list(items)) if items else store.pop(p, None)

    pane.set_review_mode(True)
    pane._on_review_tool("arc")

    # Punto en frame 100ms
    pane._on_arc_point(QPointF(50, 120), False)
    # Punto en frame 200ms
    pane._frame_start_us = 200_000
    pane._on_arc_point(QPointF(150, 60), False)
    # Punto en frame 300ms
    pane._frame_start_us = 300_000
    pane._on_arc_point(QPointF(250, 120), False)

    arcos = pane.arcs()
    assert len(arcos) == 1
    assert len(arcos[0]["puntos"]) == 3

    # Shift+clic inicia un segundo arco del mismo color
    pane._on_arc_point(QPointF(260, 140), True)
    assert len(pane.arcs()) == 2

    # Cambiar de color inicia un tercer arco
    pane._on_review_color(db.REVIEW_COLORS[1])
    pane._on_arc_point(QPointF(100, 100), False)
    assert len(pane.arcs()) == 3

    # Clic derecho quita el punto del frame actual en el arco activo (y borra el arco si queda vacio)
    pane._on_arc_remove()
    assert len(pane.arcs()) == 2

    # Undo quita el punto del segundo arco
    pane.undo_review_shape()
    assert len(pane.arcs()) == 1

    # Clear all arcs
    pane.clear_all_arcs()
    assert len(pane.arcs()) == 0
    print("   arc tracker (flujo completo en PreviewPane) OK")


def test_spline_matematicas_y_datos():
    for kind in ("spline", "shape_none", "shape_circle", "shape_cube", "shape_triangle"):
        assert not db.tool_icon(kind).isNull(), f"icono {kind} nulo"

    # Auto-tangentes suaves
    nodos = db.build_spline_nodes([(20, 140), (160, 40), (300, 140)])
    assert len(nodos) == 3
    # El nodo central tiene tiradores colineales opuestos
    hi, ho = nodos[1]["hin"], nodos[1]["hout"]
    assert hi[0] < 0 and ho[0] > 0

    # Curva de timing / peso en extremos (estrictamente monotona)
    assert abs(db.spline_ease(0.25, 0, 0) - 0.25) < 1e-6
    assert db.spline_ease(0.25, 80, 0) < 0.18, "peso al inicio debe apretar puntos al principio"
    assert db.spline_ease(0.75, 0, 80) > 0.82, "peso al final debe apretar puntos al final"
    assert abs(db.spline_ease(0.5, 80, 80) - 0.5) < 0.02, "peso igual en ambos extremos debe ser simetrico"
    for ea, eb in ((0, 0), (100, 0), (0, 100), (100, 100), (80, 30)):
        vals = [db.spline_ease(k / 20, ea, eb) for k in range(21)]
        assert all(vals[i] <= vals[i + 1] for i in range(20)), f"no monotona para {ea},{eb}"

    # Limpieza y exportacion portable
    raw = {
        "/tmp/shot.mp4": [{
            "id": "sp1", "color": "#00cc66", "grosor": 4.0, "w": 320, "h": 180,
            "start_ms": 100, "frame_ms": 40.0, "steps": 12,
            "ease_start": 70, "ease_end": 20, "shape": "triangle",
            "nodes": nodos,
        }]
    }
    limpios = db.clean_splines(raw)
    assert len(limpios["/tmp/shot.mp4"]) == 1
    exp = db.build_export([], [], {}, video_splines=limpios)
    vueltos = db.read_export_splines(exp, exp["raiz"])
    assert len(vueltos) == 1

    # Pintado en fotograma exportado para las 3 figuras (circulo, cubo, triangulo)
    for sh in ("circle", "cube", "triangle"):
        sp = dict(limpios["/tmp/shot.mp4"][0], shape=sh)
        base = QImage(320, 180, QImage.Format.Format_RGB32)
        base.fill(QColor(15, 15, 15))
        pintada = db.review_frame_image(base, None, caption=False, splines=[sp], ms=340.0)
        # En el centro aproximado de la curva debe haber pixeles pintados
        distintos = sum(
            1 for y in range(0, 180, 4) for x in range(0, 320, 4)
            if pintada.pixelColor(x, y) != QColor(15, 15, 15)
        )
        assert distintos > 20, f"spline con figura {sh} no pinto"
    print("   motion path (matematicas, peso, persistencia y figuras) OK")


def test_spline_interaccion_y_tiradores():
    pane = db.PreviewPane()
    pane._ensure_player()
    pane.showing_video = True
    pane.loaded_path = "/tmp/clip.mp4"
    pane._frame_us = 40000
    pane._frame_start_us = 100_000
    pane.video_item.setSize(QRectF(0, 0, 320, 180).size())
    pane.overlay.set_box(QRectF(0, 0, 320, 180))

    store = {}
    def save_sp(p, items, desc, coalesce=False):
        if items:
            store[p] = list(items)
        else:
            store.pop(p, None)

    pane.splines_for = lambda p: list(store.get(p, []))
    pane.on_splines_changed = save_sp

    pane.set_review_mode(True)
    pane._on_review_tool("spline")
    assert pane.spline_bar.isVisible() or not pane.isVisible()

    class FakeEvent:
        def __init__(self, pos, btn=Qt.MouseButton.LeftButton, mods=Qt.KeyboardModifier.NoModifier):
            self._pos, self._btn, self._mods = pos, btn, mods
        def button(self): return self._btn
        def pos(self): return self._pos
        def modifiers(self): return self._mods
        def accept(self): pass
        def ignore(self): pass

    ov = pane.overlay
    # 1) Poner 3 puntos, deshacer el ultimo con Ctrl+Z / Cmd+Z, volver a ponerlo y cerrar con Enter
    ov.mousePressEvent(FakeEvent(QPointF(30, 140)))
    ov.mousePressEvent(FakeEvent(QPointF(160, 40)))
    ov.mousePressEvent(FakeEvent(QPointF(200, 100)))
    assert len(ov.spline_draft) == 3
    assert pane.review_bar.b_undo.isEnabled()
    assert pane.undo_spline_draft() is True
    assert len(ov.spline_draft) == 2
    ov.mousePressEvent(FakeEvent(QPointF(290, 140)))
    assert len(ov.spline_draft) == 3
    assert pane.spline_bar.b_finish.isEnabled()

    assert ov.finish_spline_draft()
    assert pane.undo_spline_draft() is False
    assert len(ov.spline_draft) == 0
    assert len(pane.splines()) == 1
    sp = pane.splines()[0]
    assert len(sp["nodes"]) == 3

    # 2) Arrastrar tirador hout del nodo central (tangente unificada -> mueve hin opuesto)
    nd1 = sp["nodes"][1]
    hx0 = nd1["x"] + nd1["hout"][0]
    hy0 = nd1["y"] + nd1["hout"][1]
    ov.mousePressEvent(FakeEvent(QPointF(hx0, hy0)))
    assert ov._sp_drag is not None and ov._sp_drag["part"] == "hout"
    ov.mouseMoveEvent(FakeEvent(QPointF(nd1["x"] + 40, nd1["y"] - 30)))
    ov.mouseReleaseEvent(FakeEvent(QPointF(nd1["x"] + 40, nd1["y"] - 30)))
    nd1_new = pane.splines()[0]["nodes"][1]
    assert not nd1_new["broken"]
    assert nd1_new["hout"] == [40.0, -30.0]
    assert nd1_new["hin"][0] < 0 and nd1_new["hin"][1] > 0, "tangente unificada debe girar el opuesto"

    # 3) Arrastrar tirador con Alt -> rompe tangente sin mover el opuesto
    hin_antes = list(nd1_new["hin"])
    ov.mousePressEvent(FakeEvent(QPointF(nd1_new["x"] + 40, nd1_new["y"] - 30)))
    ov.mouseMoveEvent(FakeEvent(QPointF(nd1_new["x"] + 50, nd1_new["y"] + 25),
                                mods=Qt.KeyboardModifier.AltModifier))
    ov.mouseReleaseEvent(FakeEvent(QPointF(nd1_new["x"] + 50, nd1_new["y"] + 25),
                                   mods=Qt.KeyboardModifier.AltModifier))
    nd1_broken = pane.splines()[0]["nodes"][1]
    assert nd1_broken["broken"] is True
    assert nd1_broken["hin"] == hin_antes, "con Alt no debe mover el tirador opuesto"

    # 4) Cambiar subdivisiones, peso y figura + preview animado
    pane._update_active_spline(steps=20, ease_start=75, ease_end=15, shape="cube")
    sp_ed = pane.splines()[0]
    assert sp_ed["steps"] == 20 and sp_ed["ease_start"] == 75 and sp_ed["shape"] == "cube"
    pane._set_spline_play(True)
    assert pane._spline_play_on and pane._spline_timer.isActive()
    pane._tick_spline_preview()
    assert pane._spline_play_step == 1
    pane._set_spline_play(False)
    assert not pane._spline_timer.isActive()

    # 5) Pintado en modo edicion con tiradores
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    img.fill(QColor(10, 10, 10))
    p = QPainter(img)
    ov.paint(p, None, None)
    p.end()

    # 6) Borrar trayectoria
    pane.clear_all_splines()
    assert len(pane.splines()) == 0
    print("   motion path (interaccion, Enter, tiradores y preview) OK")


if __name__ == "__main__":
    test_iconos_y_barra()
    test_pincel_efimero()
    test_arc_tracker_datos_y_render()
    test_arc_tracker_flujo_preview()
    test_spline_matematicas_y_datos()
    test_spline_interaccion_y_tiradores()
    print("LASER Y ARCOS OK")
