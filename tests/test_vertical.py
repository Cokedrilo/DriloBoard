# -*- coding: utf-8 -*-
"""Videos grabados en vertical: el archivo viene tumbado y dice que se ensena
girado un cuarto de vuelta. El visor lo tiene que ver de pie, a todo el alto, y
los fotogramas de memoria (los que salen al arrastrar la barra) sin estirar."""
import os
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "vertical"
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "clase").mkdir(parents=True, exist_ok=True)
MUESTRA = APP / "tests" / "datos" / "vertical.mp4"      # 320 x 180 girado 90: se ve a 180 x 320

from PySide6.QtCore import QRectF, QSizeF
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"


def espera(cond, ms=8000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.003)
    return cond()


# ---- sin ventana ------------------------------------------------------------- #
print("1. LA MEDIDA CON QUE SE VE")
tumbado, de_pie = QSizeF(1024, 576), QSizeF(576, 1024)
assert visor.shown_video_size(tumbado, 1024, 576, 90) == de_pie
assert visor.shown_video_size(tumbado, 1024, 576, 270) == de_pie
assert visor.shown_video_size(tumbado, 1024, 576, 0) == tumbado
assert visor.shown_video_size(tumbado, 1024, 576, 180) == tumbado
assert visor.shown_video_size(de_pie, 1024, 576, 90) == de_pie, "si Qt ya la da girada, no se toca"
assert visor.shown_video_size(QSizeF(500, 500), 500, 500, 90) == QSizeF(500, 500)
print("   girado un cuarto de vuelta se ve de pie; del derecho o boca abajo, igual")


class _Formato:
    def __init__(self, v):
        self.v = v

    def rotation(self):
        return self.v


class _Fotograma:
    def __init__(self, v):
        self.v = v

    def surfaceFormat(self):
        return _Formato(self.v)


class _Valor:
    value = 270


assert visor.frame_turn(_Fotograma(90)) == 90 and visor.frame_turn(_Fotograma(_Valor())) == 270
assert visor.frame_turn(_Fotograma(0)) == 0 and visor.frame_turn(object()) == 0
print("   el giro se lee del fotograma, venga como numero o como enumerado")

print("\n2. LO ANOTADO EN LA CAJA TUMBADA")
# el video (576 x 1024) se veia centrado en una caja de 1024 x 576: a 324 x 576, desde x = 350
vieja = {"ms": 1000, "frame": 30, "w": 1024, "h": 576, "comment": "mira",
         "draw": [{"tipo": "linea", "puntos": [[350.0, 0.0], [674.0, 576.0], [512.0, 288.0]],
                   "color": "#e6542f", "grosor": 4.5}]}
assert visor.review_needs_turn(vieja, 576, 1024)
assert not visor.review_needs_turn(vieja, 1024, 576), "en un video apaisado esta bien como esta"
assert not visor.review_needs_turn(dict(vieja, w=576, h=1024), 576, 1024)
assert not visor.review_needs_turn(dict(vieja, w=0, h=0), 576, 1024)
assert not visor.review_needs_turn(vieja, 720, 1280 * 2), "otra proporcion: no es de este fallo"
nueva = visor.turned_review(vieja)
assert (nueva["w"], nueva["h"]) == (576, 1024) and nueva["comment"] == "mira" and nueva["ms"] == 1000
assert nueva["draw"][0]["puntos"] == [[0.0, 0.0], [576.0, 1024.0], [288.0, 512.0]], nueva["draw"]
assert abs(nueva["draw"][0]["grosor"] - 8.0) < 0.01, nueva["draw"][0]["grosor"]
assert vieja["w"] == 1024 and vieja["draw"][0]["puntos"][0] == [350.0, 0.0], "la original no se toca"
print("   las esquinas del video siguen siendo las esquinas, y el trazo engorda lo mismo")

# en el PDF y en el video exportado, sin haber abierto el video en el visor
fot = QImage(576, 1024, QImage.Format.Format_RGB32)
fot.fill(QColor("#ffffff"))
raya = dict(vieja, comment="", draw=[{"tipo": "linea", "color": "#000000", "grosor": 20.0,
                                      "puntos": [[512.0, 100.0], [512.0, 476.0]]}])
for hoja in (visor.review_page_image(fot, raya), visor.review_frame_image(fot, raya)):
    assert (hoja.width(), hoja.height()) == (576, 1024), (hoja.width(), hoja.height())
    assert hoja.pixelColor(288, 512).lightness() < 60, "la raya no esta en el centro"
    assert hoja.pixelColor(100, 512).lightness() > 200 and hoja.pixelColor(288, 60).lightness() > 200
print("   el PDF y el video exportado las pintan de pie y sin estirar el fotograma")

if not visor.HAS_VIDEO:
    print("\nVERTICAL OK (sin modulo de video)")
    sys.exit(0)

# ---- con la ventana y un video ---------------------------------------------- #
print("\n3. EN EL VISOR")
video = TMP / "clase" / "salto.mp4"
shutil.copy(MUESTRA, video)
vpath = str(video)
visor.FRAME_CACHE_DELAY_MS = 0

w = visor.MainWindow()
w.resize(1300, 900)
w.show()
w.activateWindow()
# anotado antes del arreglo: en la caja tumbada (320 x 180), el video a 101 x 180 desde x = 109
w.video_reviews[vpath] = [{"ms": 1000, "frame": 15, "w": 320, "h": 180, "comment": "",
                           "draw": [{"tipo": "linea", "color": "#e6542f", "grosor": 4.5,
                                     "puntos": [[160.0, 90.0], [109.4, 0.0]]}]}]
w.add_folders([str(TMP / "clase")])
w.chk_videos.setChecked(True)
w.chk_preview.setChecked(True)
w.view.setCurrentIndex(w.model.index(0))
p = w.preview
if not espera(lambda: p.showing_video and p.player.duration() > 0):
    print("   este equipo no sabe abrir el video de prueba (H.264): no se puede probar aqui")
    print("\nVERTICAL OK (sin decodificador)")
    sys.exit(0)
assert espera(lambda: p.video_item.size() == QSizeF(180, 320)), p.video_item.size()
assert p.scene.sceneRect().size() == QSizeF(180, 320), p.scene.sceneRect()
assert p.overlay.box.size() == QSizeF(180, 320) and p.onion.box.size() == QSizeF(180, 320)
print("   la caja del video es de pie: %d x %d" % (p.video_item.size().width(),
                                                    p.video_item.size().height()))
marco = p.video_item.boundingRect()
assert (marco.x(), marco.y(), marco.width(), marco.height()) == (0, 0, 180, 320), marco
espera(lambda: False, 200)                  # la vista se asienta y se vuelve a encuadrar
visto = p.view.mapFromScene(p.scene.sceneRect()).boundingRect()
hueco = p.view.viewport().rect()
assert visto.height() <= hueco.height() + 2 and visto.width() <= hueco.width() + 2, (visto, hueco)
assert visto.height() >= hueco.height() - 4, "el video no llena el alto de la vista: %s en %s" % (visto, hueco)
print("   y se encuadra entera, a todo el alto de la vista")
assert "180 x 320" in p.caption.text(), p.caption.text()
print("   y el pie lo dice: %s" % p.caption.text().split("\n")[0][:60])

assert espera(lambda: p.cache.complete(), 20000), len(p.cache._data)
tamanos = {(p.cache.image(i).width(), p.cache.image(i).height()) for i in p.cache._data}
assert tamanos == {(180, 320)}, tamanos
p._go_to_frame_us(20 * p._frame_us)
assert p.scrub_item.isVisible(), "el fotograma 20 esta en memoria"
caja = p.scrub_item.sceneBoundingRect()
assert (round(caja.width()), round(caja.height())) == (180, 320), caja
assert (round(caja.x()), round(caja.y())) == (0, 0), caja
print("   el fotograma de memoria ocupa lo mismo que el video, sin estirarse")
assert espera(lambda: not p.scrub_item.isVisible()), "el reproductor no llego al fotograma"

a = w.video_reviews[vpath][0]
assert (a["w"], a["h"]) == (180, 320), a
(x0, y0), (x1, y1) = a["draw"][0]["puntos"]
assert abs(x0 - 90) < 1 and abs(y0 - 160) < 1 and abs(x1) < 1 and abs(y1) < 1, a["draw"]
print("   lo anotado antes se ha llevado a la caja de pie: del centro a la esquina")

p._go_to_frame_us(30 * p._frame_us)
p._store_review(2000, comment="nueva")
b = [x for x in w.video_reviews[vpath] if x["comment"] == "nueva"][0]
assert (b["w"], b["h"]) == (180, 320), b
print("   y lo que se anota ahora nace ya en ella")
w.close()

print("\nVERTICAL OK")
