# -*- coding: utf-8 -*-
"""Las casillas Images y Sounds: que se lista, y que un sonido se oye y no se edita."""
import math
import os
import shutil
import struct
import sys
import time
import wave
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "sonidos"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QImage

app = QApplication(sys.argv)
import driloboard as visor

# Las pruebas NUNCA tocan la biblioteca real: se les da su propio archivo.
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"


def espera(cond, ms=8000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.005)
    return cond()


carpeta = TMP / "clase"
carpeta.mkdir()
fija = QImage(80, 60, QImage.Format.Format_RGB32)
fija.fill(QColor("#8e6cd0"))
assert fija.save(str(carpeta / "lamina.png"))
sonido = carpeta / "pitido.wav"
with wave.open(str(sonido), "wb") as f:              # 2 s de un La
    f.setnchannels(1)
    f.setsampwidth(2)
    f.setframerate(8000)
    f.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(i * 2 * math.pi * 440 / 8000)))
                           for i in range(16000)))

assert visor.is_audio("a/B.MP3") and not visor.is_audio("a.mp4") and not visor.is_audio(None)
assert visor.is_image("a.png") and not visor.is_image("a.wav") and not visor.is_image("a.mov")

if not visor.HAS_VIDEO:
    print("SONIDOS OK (sin modulo de video)")
    sys.exit(0)

print("1. LAS CASILLAS")
w = visor.MainWindow()
w.resize(1200, 800)
w.show()
app.processEvents()
w.add_folders([str(carpeta)])
app.processEvents()
nombres = lambda: sorted(os.path.basename(p) for p in w.model.paths())
assert w.chk_images.isChecked() and not w.chk_sounds.isChecked()
assert nombres() == ["lamina.png"], nombres()
w.chk_sounds.setChecked(True)
app.processEvents()
assert nombres() == ["lamina.png", "pitido.wav"], nombres()
assert w.count_text() == "1 image  ·  1 sound", w.count_text()
w.chk_images.setChecked(False)
app.processEvents()
assert nombres() == ["pitido.wav"], nombres()
assert w.count_text() == "1 sound", w.count_text()
w.chk_sounds.setChecked(False)
app.processEvents()
assert nombres() == [] and w.count_text() == "", w.count_text()
assert (w.chk_images.text(), w.chk_sounds.text()) == ("1", "1"), "sin marcar dicen cuantos hay"
w.chk_sounds.setChecked(True)
app.processEvents()
print("   cada casilla quita y pone lo suyo")

print("2. SE RECUERDAN")
w.save_state()
w2 = visor.MainWindow()
assert not w2.chk_images.isChecked() and w2.chk_sounds.isChecked()
w2.close()
print("   al volver a abrir siguen como estaban")

print("3. CON LAS IMAGENES ESCONDIDAS NO SE MARCA SOLA LA CARPETA")
wav = [p for p in w.model.paths()][0]
w.notes[wav] = {"grade": 8.0}
assert not w.auto_check_folders() and not w.folders_done
w.notes.pop(wav)
print("   la carpeta no se da por corregida con una parte a la vista")

print("4. SE OYE")
w.chk_images.setChecked(True)
w.chk_preview.setChecked(True)
app.processEvents()
fila = w.model.paths().index(wav)
w.view.setCurrentIndex(w.model.index(fila, 0))
pv = w.preview
assert espera(lambda: pv.showing_audio and pv.sound.duration() > 1000)
assert pv.audio_bar.isVisible() and not pv.video_bar.isVisible()
assert not pv.item.pixmap().isNull()
assert pv.space_shortcut.isEnabled()
pv.toggle_play()
assert espera(pv.audio_playing), "no arranca"
pv.toggle_play()
assert espera(lambda: not pv.audio_playing())
assert espera(lambda: w.model.durations.get(wav, 0) > 1000), "la miniatura sin duracion"
assert w._panel_target() is None, "un sonido no se edita"
png = [p for p in w.model.paths() if p.endswith(".png")][0]
w.view.setCurrentIndex(w.model.index(w.model.paths().index(png), 0))
assert espera(lambda: not pv.showing_audio and pv.loaded_path == png)
assert not pv.audio_bar.isVisible()
print("   suena en la vista previa y la barra se va al pasar a una imagen")

print("5. EXPORTAR")
img = visor.pdf_page_image(wav, None)
assert not img.isNull()
destino = TMP / "sonido.pdf"
assert w.write_selection_pdf([wav], str(destino), con_progreso=False)
assert destino.stat().st_size > 1000
print("   en el PDF sale con su dibujo")

w.close()
print("\nSONIDOS OK")
