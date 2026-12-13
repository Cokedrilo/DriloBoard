# -*- coding: utf-8 -*-
"""Pruebas del bloque 4: cache compartida de video y _trim O(log N), LRU en GIF,
cache de overlay y presets en exportacion de video anotado, motor grafico de
edicion (soft_layer LRU, brillo/contraste y HSL sin copias, rot+flip combinados)
y forma de onda ligera en la barra de tiempo."""
import heapq
import math
import os
import shutil
import struct
import sys
import time
import wave
from collections import OrderedDict
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "optimizacion_media"
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "clase").mkdir(parents=True, exist_ok=True)
MUESTRA = APP / "tests" / "datos" / "muestra.webm"      # 3 s a 15 fps, 320 x 180

from PySide6.QtCore import QByteArray, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QTransform
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"


def espera(cond, ms=10000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.003)
    return cond()


def crear_gif_largo(destino: Path, colores: list[tuple[int, int, int]],
                    w: int = 32, h: int = 24):
    """Escribe un GIF89a animado valido con un fotograma solido por color (LZW 9-bit)."""
    n_col = len(colores)
    assert 2 <= n_col <= 255
    paleta = bytearray(256 * 3)
    for idx, (r, g, b) in enumerate(colores):
        paleta[idx * 3:idx * 3 + 3] = bytes((r, g, b))
    out = bytearray()
    out += b"GIF89a"
    out += struct.pack("<HHBBB", w, h, 0xF7, 0, 0)      # GCT de 256 colores
    out += paleta
    # Extension NETSCAPE2.0 para bucle
    out += b"\x21\xFF\x0BNETSCAPE2.0\x03\x01\x00\x00\x00"

    def lzw_solido(indice: int, total: int) -> bytes:
        # min_code_size=8 => ancho fijo de 9 bits emitiendo Clear cada 250 pixeles
        bits = 0
        nbits = 0
        datos = bytearray()

        def emit(code: int):
            nonlocal bits, nbits
            bits |= (code << nbits)
            nbits += 9
            while nbits >= 8:
                datos.append(bits & 0xFF)
                bits >>= 8
                nbits -= 8

        emit(256)                                       # Clear
        cuenta = 0
        for _ in range(total):
            emit(indice)
            cuenta += 1
            if cuenta == 250:
                emit(256)
                cuenta = 0
        emit(257)                                       # EOI
        if nbits:
            datos.append(bits & 0xFF)
        sub = bytearray([8])                            # LZW min code size
        for k in range(0, len(datos), 255):
            trozo = datos[k:k + 255]
            sub.append(len(trozo))
            sub += trozo
        sub.append(0)
        return bytes(sub)

    for idx in range(n_col):
        out += b"\x21\xF9\x04\x04\x05\x00\x00\x00"      # GCE: 50 ms
        out += b"\x2C" + struct.pack("<HHHHB", 0, 0, w, h, 0)
        out += lzw_solido(idx, w * h)
    out += b"\x3B"
    destino.write_bytes(bytes(out))


# =========================================================================== #
# 1. FrameCache: _trim() con heaps en O(log N) y cache compartida entre visores
# =========================================================================== #
print("1. FRAMECACHE: _TRIM CON HEAPS Y CACHE COMPARTIDA")

c = visor.FrameCache()
n_claves = 4000
bloque = QByteArray(b"x" * 2048)                        # 2 KB cada fotograma
mb_antes = visor.FRAME_CACHE_MB
try:
    visor.FRAME_CACHE_MB = 1                            # tope: 1 MB (~512 fotogramas)
    t0 = time.perf_counter()
    c._focus = 2500
    for k in range(n_claves):
        c._data[k] = bloque
        heapq.heappush(c._min_h, k)
        heapq.heappush(c._max_h, -k)
        c._bytes += bloque.size()
    c._trim()
    dt = time.perf_counter() - t0
    assert c._bytes <= 1024 * 1024, c._bytes
    assert 500 <= len(c._data) <= 512, len(c._data)
    lo, hi = min(c._data), max(c._data)
    assert lo < c._focus < hi, (lo, c._focus, hi)
    assert abs((c._focus - lo) - (hi - c._focus)) <= 1, (lo, c._focus, hi)
    assert dt < 1.0, f"_trim lento: {dt:.3f}s"
    # desplazar foco y anadir mas entradas: los heaps deben seguir exactos y compactos
    c._focus = 3900
    for k in range(n_claves, n_claves + 400):
        c._data[k] = bloque
        heapq.heappush(c._min_h, k)
        heapq.heappush(c._max_h, -k)
        c._bytes += bloque.size()
    c._trim()
    assert c._bytes <= 1024 * 1024
    assert max(c._data) == n_claves + 399
    assert len(c._min_h) <= max(128, len(c._data) * 4)
    assert len(c._max_h) <= max(128, len(c._data) * 4)
finally:
    visor.FRAME_CACHE_MB = mb_antes
    c.close()
print("   _trim() sobre %d claves sinteticas en %.1f ms (ventana %d..%d)"
      % (n_claves, dt * 1000, lo, hi))

# Cache compartida entre dos FrameCache (y entre PreviewPane e ImageViewer)
if visor.HAS_VIDEO:
    video = TMP / "clase" / "compartido.webm"
    shutil.copy(MUESTRA, video)
    visor._FRAME_CACHE_POOL.clear()
    c1 = visor.FrameCache()
    c2 = visor.FrameCache()
    c1.open(str(video), 1_000_000 / 15.0, 3000)
    assert espera(lambda: c1.complete(), 20000), (len(c1._data), c1.count)
    bytes_c1 = c1._bytes
    assert bytes_c1 > 0 and c1.count == 45
    assert len(visor._FRAME_CACHE_POOL) == 1
    clave_pool = next(iter(visor._FRAME_CACHE_POOL))
    assert visor._FRAME_CACHE_POOL[clave_pool]["refs"] == 1

    # Segundo visor abre el mismo video: reutiliza al instante sin duplicar RAM ni decodificar
    avisos_c2 = []
    c2.changed.connect(lambda: avisos_c2.append(1))
    c2.open(str(video), 1_000_000 / 15.0, 3000)
    assert c2._data is c1._data, "deberian compartir el mismo diccionario de fotogramas"
    assert c2._bytes == bytes_c1 and c2.complete() and c2.has(10)
    assert c2.image(10) is not None and c2.image(10).size().width() == 320
    assert c2._player is None, "ya completo: no deberia abrir otro QMediaPlayer"
    assert avisos_c2, "deberia avisar al visor de que ya hay tramos cacheados"
    assert visor._FRAME_CACHE_POOL[clave_pool]["refs"] == 2

    # Cerrar el primero mantiene vivo el pool para el segundo
    c1.close()
    assert c1._bytes == 0 and not c1._data
    assert visor._FRAME_CACHE_POOL[clave_pool]["refs"] == 1
    assert c2.has(10) and c2._bytes == bytes_c1

    # Cerrar el segundo libera por completo la entrada compartida
    c2.close()
    assert clave_pool not in visor._FRAME_CACHE_POOL
    assert not visor._FRAME_CACHE_POOL

    # Tambien entre PreviewPane principal e ImageViewer
    w = visor.MainWindow()
    w.resize(1200, 800)
    w.show()
    w.add_folders([str(TMP / "clase")])
    w.chk_videos.setChecked(True)
    w.chk_preview.setChecked(True)
    w.view.setCurrentIndex(w.model.index(0))
    pv = w.preview
    assert espera(lambda: pv.showing_video and pv.cache.complete(), 20000)
    iv = visor.ImageViewer([str(video)], 0, w)
    iv.show()
    assert espera(lambda: iv.pane.showing_video and iv.pane.cache.complete(), 8000)
    assert iv.pane.cache._data is pv.cache._data
    assert iv.pane.cache._bytes == pv.cache._bytes
    iv.done(0)
    assert pv.cache.complete() and pv.cache.has(5)
    w.close()
    assert not visor._FRAME_CACHE_POOL, "al cerrarse ambos visores debe liberarse el pool"
    print("   cache compartida entre visores: cero duplicacion y liberacion al cerrar")


# =========================================================================== #
# 2. GifPlayer con cache LRU real (OrderedDict)
# =========================================================================== #
print("\n2. GIFPLAYER CON CACHE LRU")
colores_gif = [((k * 11) % 256, (255 - k * 9) % 256, (k * 23 + 40) % 256)
               for k in range(24)]
gif_largo = TMP / "largo.gif"
crear_gif_largo(gif_largo, colores_gif, 32, 24)

gp = visor.GifPlayer()
assert isinstance(gp._frames, OrderedDict)
assert gp.max_bytes == visor.GIF_CACHE_MB * 1024 * 1024
assert gp.open(str(gif_largo), 0, None)
assert gp.count == 24
tam_frame = gp.image.sizeInBytes()
gp.max_bytes = tam_frame * 5                            # caben 5 fotogramas

# Contar rebobinados
rebobinados = []
orig_rewind = gp._rewind


def espia_rewind():
    rebobinados.append(1)
    return orig_rewind()


gp._rewind = espia_rewind

# Avanzar hasta el final del GIF
for i in range(1, 24):
    assert gp.go(i, reprogramar=False)
assert len(gp._frames) == 5, len(gp._frames)
assert list(gp._frames.keys()) == [19, 20, 21, 22, 23], list(gp._frames.keys())
assert gp._bytes <= gp.max_bytes

# Retroceder por la zona final: todo hits en LRU, cero rebobinados
rebobinados.clear()
for i in (22, 21, 20, 19, 21, 23):
    assert gp.go(i, reprogramar=False)
    r, g, b = colores_gif[i]
    cpx = gp.image.pixelColor(4, 4)
    assert (cpx.red(), cpx.green(), cpx.blue()) == (r, g, b), (i, cpx.getRgb(), colores_gif[i])
assert not rebobinados, f"no debio rebobinar en la zona caliente: {rebobinados}"
# 23 fue el ultimo tocado -> debe estar al final del OrderedDict
assert next(reversed(gp._frames)) == 23

# Con techo diminuto mantiene siempre al menos 2 fotogramas
gp.max_bytes = 1
assert gp.go(10, reprogramar=False)
assert gp.go(11, reprogramar=False)
assert len(gp._frames) == 2 and list(gp._frames.keys()) == [10, 11], list(gp._frames.keys())
gp.close()
print("   24 fotogramas con techo de 5: scrub final sin rebobinados y orden LRU exacto")


# =========================================================================== #
# 3. AnnotatedVideoWriter: cache de overlay RGBA y presets de calidad/escala
# =========================================================================== #
print("\n3. ANNOTATEDVIDEOWRITER: OVERLAY CACHE Y PRESETS")
assert set(visor.VIDEO_EXPORT_PRESETS) >= {"high", "compact", "light"}
assert visor.video_export_size(3840, 2160, "high") == (3840, 2160)
assert visor.video_export_size(3840, 2160, "compact") == (1920, 1080)
assert visor.video_export_size(3840, 2160, "light") == (1280, 720)
assert visor.video_export_size(2160, 3840, "compact") == (1080, 1920)
assert visor.video_export_size(2160, 3840, "light") == (720, 1280)
assert visor.video_export_size(320, 180, "light") == (320, 180)
assert visor.video_export_size(321, 181, "high") == (320, 180)

if visor.HAS_VIDEO_EXPORT:
    F = 1000.0 / 15.0
    anot = [{
        "ms": int(round(5 * F)),
        "frame": 5,
        "w": 320,
        "h": 180,
        "hold": 10,
        "comment": "Hold de prueba",
        "draw": [
            {"tipo": "linea", "puntos": [[20, 20], [300, 150]],
             "color": "#ff3030", "grosor": 8, "alpha": 255},
            {"tipo": "rect", "puntos": [[60, 40], [160, 110]],
             "color": "#30ff60", "grosor": 4, "alpha": 255, "relleno": True},
        ],
    }]
    # Comprobar igualdad visual entre _compose_frame (con cache de overlay) y review_frame_image
    dummy = visor.AnnotatedVideoWriter(str(MUESTRA), anot, str(TMP / "dummy.mp4"), preset="high")
    dummy._frame_ms = F
    dummy._total_ms = 3000
    base_fr = QImage(320, 180, QImage.Format.Format_RGB32)
    base_fr.fill(QColor("#263448"))
    ref_img = visor.review_frame_image(base_fr, anot[0], caption=True)
    for k in range(5, 15):
        out_img = dummy._compose_frame(base_fr, k * F)
        assert out_img.size() == ref_img.size()
        # Diferencia por canal <= 1 (redondeo de premultiplicado en bordes antialias)
        max_diff = 0
        for y in range(0, 180, 3):
            for x in range(0, 320, 3):
                ca, cb = out_img.pixelColor(x, y), ref_img.pixelColor(x, y)
                d = max(abs(ca.red() - cb.red()), abs(ca.green() - cb.green()),
                        abs(ca.blue() - cb.blue()))
                if d > max_diff:
                    max_diff = d
        assert max_diff <= 1, f"frame {k}: max_diff={max_diff}"
    assert dummy._ov_builds == 1 and dummy._ov_hits == 9, (dummy._ov_builds, dummy._ov_hits)

    # Comprobar reescalado por preset y calidad configurada en _rec
    big_fr = QImage(2560, 1440, QImage.Format.Format_RGB32)
    big_fr.fill(QColor("#102030"))
    calidad_esperada = {
        "high": visor.QMediaRecorder.Quality.VeryHighQuality,
        "compact": visor.QMediaRecorder.Quality.NormalQuality,
        "light": visor.QMediaRecorder.Quality.LowQuality,
    }
    for pr, esperado in (("high", (2560, 1440)), ("compact", (1920, 1080)), ("light", (1280, 720))):
        ew = visor.AnnotatedVideoWriter(str(MUESTRA), anot, str(TMP / f"d_{pr}.mp4"), preset=pr)
        ew._frame_ms = F
        ew._total_ms = 3000
        ew._configure()
        assert ew._rec.quality() == calidad_esperada[pr], (pr, ew._rec.quality())
        res_big = ew._compose_frame(big_fr, 6 * F)
        assert (res_big.width(), res_big.height()) == esperado, (pr, res_big.size())

    # Exportacion real con los 3 presets y verificacion de cache hit en Hold
    for pr in ("high", "compact", "light"):
        dest = TMP / f"export_{pr}.mp4"
        ew = visor.AnnotatedVideoWriter(str(MUESTRA), anot, str(dest), preset=pr)
        bien, err = ew.run()
        if not bien and "encod" in err.lower():
            print("   sin codificador H.264 (%s): omitida escritura real" % err)
            break
        assert bien, (pr, err)
        assert dest.exists() and dest.stat().st_size > 2000
        assert ew._ov_builds == 1 and ew._ov_hits >= 5, (pr, ew._ov_builds, ew._ov_hits)
    print("   overlay RGBA reutilizado en Hold (builds=1, hits>=5) y presets high/compact/light OK")


# =========================================================================== #
# 4. Motor de edicion: soft_layer LRU, brillo/contraste, HSL y rot+flip
# =========================================================================== #
print("\n4. MOTOR DE EDICION")

# 4a. soft_layer LRU
visor._SOFT_CACHE.clear()
visor._SOFT_CACHE_BYTES = 0
forma_suave = {
    "tipo": "trazo",
    "puntos": [[20, 20], [80, 60], [140, 40]],
    "presion": [0.4, 1.0, 0.5],
    "color": "#e6542f",
    "grosor": 24,
    "dureza": 30,
    "alpha": 255,
}
t_id = QTransform()
area = QRect(0, 0, 200, 150)
img1, pt1 = visor.soft_layer(forma_suave, t_id, area)
assert len(visor._SOFT_CACHE) == 1
# Segunda llamada: debe salir de cache sin invocar pressure_outline
llamadas_po = []
orig_po = visor.pressure_outline
try:
    visor.pressure_outline = lambda *a, **k: (llamadas_po.append(1), orig_po(*a, **k))[1]
    img2, pt2 = visor.soft_layer(forma_suave, t_id, area)
    assert not llamadas_po, "debio ser hit de cache sin recalcular pressure_outline"
    assert pt1 == pt2 and img1.size() == img2.size()
    assert bytes(img1.constBits()) == bytes(img2.constBits())
finally:
    visor.pressure_outline = orig_po

# Texto blando tambien cacheado
forma_txt = {
    "tipo": "texto",
    "puntos": [[20, 80]],
    "texto": "Hola",
    "color": "#3366ff",
    "grosor": 8,
    "dureza": 40,
}
tx1, tp1 = visor.soft_layer(forma_txt, t_id, area)
tx2, tp2 = visor.soft_layer(forma_txt, t_id, area)
assert tp1 == tp2 and bytes(tx1.constBits()) == bytes(tx2.constBits())

# Tope LRU de SOFT_CACHE_MAX_ITEMS (64)
for k in range(80):
    f_k = {"tipo": "linea", "puntos": [[10, 10], [50 + k, 40]],
           "color": "#ff0000", "grosor": 12, "dureza": 20}
    visor.soft_layer(f_k, t_id, area)
assert len(visor._SOFT_CACHE) <= visor.SOFT_CACHE_MAX_ITEMS
assert visor._SOFT_CACHE_BYTES <= visor.SOFT_CACHE_MAX_BYTES
print("   soft_layer LRU: hits sin recalculo y limite de %d entradas / %d MB"
      % (visor.SOFT_CACHE_MAX_ITEMS, visor.SOFT_CACHE_MAX_BYTES // (1024 * 1024)))

# 4b. _brightness_contrast exactitud pixel a pixel
W, H = 53, 37                                           # medidas impares
grad = QImage(W, H, QImage.Format.Format_RGB32)
for y in range(H):
    for x in range(W):
        grad.setPixelColor(x, y, QColor((x * 5) % 256, (y * 7) % 256, (x * 3 + y * 2) % 256))


def ref_bc(img: QImage, bright: int, contrast: int) -> QImage:
    im = img.convertToFormat(QImage.Format.Format_RGB32)
    k = (contrast + 100) / 100.0
    off = bright * 2.55
    tabla = bytes(min(255, max(0, int((i - 127.5) * k + 127.5 + off))) for i in range(256))
    datos = bytes(im.constBits()).translate(tabla)
    return QImage(datos, im.width(), im.height(), im.bytesPerLine(),
                  QImage.Format.Format_RGB32).copy()


for br, ct in ((-80, 0), (50, 0), (0, -100), (0, 75), (35, -40), (-25, 60)):
    got = visor._brightness_contrast(grad, br, ct)
    exp = ref_bc(grad, br, ct)
    assert got.size() == exp.size()
    for y in range(H):
        for x in range(W):
            assert got.pixel(x, y) == exp.pixel(x, y), (br, ct, x, y)
            assert (got.pixel(x, y) >> 24) == 255
print("   _brightness_contrast: igualdad exacta pixel a pixel")

# 4c. _hsl_adjust exactitud numerica
if visor.np is not None:
    np = visor.np

    def ref_hsl(img: QImage, hue: int, sat: int, light: int) -> QImage:
        im = img.convertToFormat(QImage.Format.Format_RGB32)
        w_, h_ = im.width(), im.height()
        a = np.frombuffer(bytes(im.constBits()), np.uint8).reshape(h_, -1, 4).copy()
        rgb = a[:, :w_, 2::-1].astype(np.float32)
        s = 1.0 + sat / 100.0
        lum = np.array([[0.213, 0.715, 0.072]] * 3, np.float32)
        msat = s * np.eye(3, dtype=np.float32) + (1 - s) * lum
        cc, nn = math.cos(math.radians(hue)), math.sin(math.radians(hue))
        mhue = np.array([
            [.213 + cc * .787 - nn * .213, .715 - cc * .715 - nn * .715, .072 - cc * .072 + nn * .928],
            [.213 - cc * .213 + nn * .143, .715 + cc * .285 + nn * .140, .072 - cc * .072 - nn * .283],
            [.213 - cc * .213 - nn * .787, .715 - cc * .715 + nn * .715, .072 + cc * .928 + nn * .072],
        ], np.float32)
        out = rgb @ (mhue @ msat).T
        if light > 0:
            out += (255 - out) * (light / 100.0)
        elif light < 0:
            out *= 1 + light / 100.0
        a[:, :w_, :3] = np.clip(out, 0, 255).astype(np.uint8)[:, :, ::-1]
        return QImage(a.tobytes(), w_, h_, a.shape[1] * 4,
                      QImage.Format.Format_RGB32).copy()

    for hu, sa, li in ((120, 0, 0), (-75, 45, 25), (30, -100, -35), (180, 60, -80)):
        got = visor._hsl_adjust(grad, hu, sa, li)
        exp = ref_hsl(grad, hu, sa, li)
        assert bytes(got.constBits()) == bytes(exp.constBits()), (hu, sa, li)
    print("   _hsl_adjust: igualdad exacta bit a bit")

# 4d. apply_edit: las 16 combinaciones de rot + flip_h + flip_v
grid = [[grad.pixel(x, y) for x in range(W)] for y in range(H)]


def rotar_matriz(g, rot):
    if rot == 0:
        return g
    hh, ww = len(g), len(g[0])
    if rot == 90:
        return [[g[hh - 1 - x][y] for x in range(hh)] for y in range(ww)]
    if rot == 180:
        return [[g[hh - 1 - y][ww - 1 - x] for x in range(ww)] for y in range(hh)]
    if rot == 270:
        return [[g[x][ww - 1 - y] for x in range(hh)] for y in range(ww)]
    raise ValueError(rot)


def voltear_matriz(g, fh, fv):
    if fv:
        g = list(reversed(g))
    if fh:
        g = [list(reversed(fila)) for fila in g]
    return g


for rot in (0, 90, 180, 270):
    for fh in (False, True):
        for fv in (False, True):
            ed = dict(visor.empty_edit(), rot=rot, flip_h=fh, flip_v=fv)
            got = visor.apply_edit(grad, ed)
            exp = voltear_matriz(rotar_matriz(grid, rot), fh, fv)
            eh, ew = len(exp), len(exp[0])
            assert (got.width(), got.height()) == (ew, eh), (rot, fh, fv)
            for y in range(eh):
                for x in range(ew):
                    assert got.pixel(x, y) == exp[y][x], (rot, fh, fv, x, y)
print("   apply_edit (rot + flip_h + flip_v): 16/16 combinaciones exactas pixel a pixel")


# =========================================================================== #
# 5. MarkSlider.set_waveform y WaveformLoader
# =========================================================================== #
print("\n5. WAVEFORM EN BARRA DE TIEMPO")
visor.apply_theme("dark")
app.processEvents()
sl = visor.MarkSlider()
sl.resize(320, visor.TIMELINE_H)
sl.setRange(0, 2000)


def capturar_slider(slider) -> QImage:
    im = QImage(slider.size(), QImage.Format.Format_ARGB32)
    im.fill(Qt.GlobalColor.transparent)
    slider.render(im)
    return im


sin_onda = capturar_slider(sl)
picos_prueba = [abs(math.sin(k * 0.25)) for k in range(160)]
sl.set_waveform(picos_prueba)
assert sl.waveform is not None and len(sl.waveform) == 160
con_onda_dark = capturar_slider(sl)
assert bytes(con_onda_dark.constBits()) != bytes(sin_onda.constBits()), \
    "la forma de onda debe pintarse en el carril"
visor.apply_theme("light")
app.processEvents()
con_onda_light = capturar_slider(sl)
assert bytes(con_onda_light.constBits()) != bytes(con_onda_dark.constBits())
visor.apply_theme("dark")
app.processEvents()
sl.set_waveform(None)
assert sl.waveform is None
despues_onda = capturar_slider(sl)
if bytes(despues_onda.constBits()) != bytes(sin_onda.constBits()):
    d = [(x, y, hex(sin_onda.pixel(x, y)), hex(despues_onda.pixel(x, y)))
         for y in range(sin_onda.height()) for x in range(sin_onda.width())
         if sin_onda.pixel(x, y) != despues_onda.pixel(x, y)]
    raise AssertionError(f"diffs={len(d)} sample={d[:6]}")
print("   MarkSlider.set_waveform pinta en tema oscuro/claro y se limpia con None")

if visor.HAS_VIDEO_EXPORT and visor.np is not None:
    wav = TMP / "clase" / "tono.wav"
    with wave.open(str(wav), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(8000)
        f.writeframes(b"".join(
            struct.pack("<h", int((2000 + 18000 * (i / 16000)) * math.sin(i * 2 * math.pi * 440 / 8000)))
            for i in range(16000)
        ))
    visor._WAVEFORM_CACHE.clear()
    wf = visor.WaveformLoader()
    recibidos = []
    wf.ready.connect(lambda p, peaks: recibidos.append((p, peaks)))
    wf.load(str(wav))
    assert espera(lambda: len(recibidos) == 1, 8000), "WaveformLoader no emitio ready"
    ruta_r, picos_r = recibidos[0]
    assert ruta_r == str(wav) and len(picos_r) == visor.WAVEFORM_BARS
    assert max(picos_r) == 1.0 and min(picos_r) >= 0.0
    assert picos_r[-1] > picos_r[0], "la rampa creciente debe reflejarse en los picos"
    assert not wf.active()
    assert wf._dec is None or wf._dec.source().isEmpty(), "al acabar debe soltar el archivo"

    # Segunda carga: cache hit inmediato en _WAVEFORM_CACHE
    wf2 = visor.WaveformLoader()
    rec2 = []
    wf2.ready.connect(lambda p, peaks: rec2.append((p, peaks)))
    wf2.load(str(wav))
    assert len(rec2) == 1 and rec2[0][1] == picos_r
    assert wf2._dec is None, "con cache hit no debe crear QAudioDecoder"

    # Integracion en PreviewPane + limpieza al cerrar
    w2 = visor.MainWindow()
    w2.resize(1200, 800)
    w2.show()
    w2.add_folders([str(TMP / "clase")])
    w2.chk_sounds.setChecked(True)
    w2.chk_images.setChecked(False)
    w2.chk_videos.setChecked(False)
    w2.chk_preview.setChecked(True)
    app.processEvents()
    idx_wav = [i for i, p in enumerate(w2.model.paths()) if p.endswith("tono.wav")][0]
    w2.view.setCurrentIndex(w2.model.index(idx_wav))
    pv2 = w2.preview
    assert espera(lambda: pv2.showing_audio and pv2.sld_audio.waveform is not None, 8000)
    assert len(pv2.sld_audio.waveform) == visor.WAVEFORM_BARS
    w2.close()
    assert not pv2.waveform.active()
    assert pv2.sld_audio.waveform is None
    assert pv2.waveform._dec is None or pv2.waveform._dec.source().isEmpty()
    print("   WaveformLoader: decodifica, cachea en LRU y suelta QAudioDecoder al cerrar")

print("\nOPTIMIZACION MEDIA OK")
sys.stdout.flush()
os._exit(0)
