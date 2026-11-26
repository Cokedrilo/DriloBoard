#!/usr/bin/env python3
"""
DriloBoard - image board for teaching: folders, categories and annotations.
Tres columnas: carpetas (izquierda) | miniaturas (centro) | categorias (derecha).

Las categorias son etiquetas virtuales: NUNCA se mueven ni se copian archivos.
El estado se guarda en biblioteca.json, junto a este script.
"""
from __future__ import annotations

import base64
import copy
import csv
import datetime
import getpass
import hashlib
import html
import json
import math
import ntpath
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unicodedata
import time
import weakref
import zipfile
from collections import OrderedDict, deque
from pathlib import Path

try:                      # sin numpy el color (tono/saturacion/luz) no se aplica
    import numpy as np
except ImportError:       # pragma: no cover
    np = None

from PySide6.QtCore import (QAbstractListModel, QBuffer, QByteArray, QEvent, QEventLoop,
                            QCoreApplication, QItemSelectionModel, QLocale, QMetaObject, Q_ARG,
                            QMarginsF, QMimeData, QModelIndex,
                            QObject, QPoint, QPointF, QProcess, QProcessEnvironment,
                            QRect, QRectF, QRunnable, QSize, QSizeF,
                            Qt, QThreadPool, QTimer, QUrl, Signal, Slot)
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QFont, QGuiApplication, QIcon,
                           QImage, QImageReader, QPageLayout, QPageSize, QPdfWriter,
                           QTextDocument,
                           QImageWriter, QKeySequence, QPainter, QPainterPath,
                           QPainterPathStroker, QPalette, QPen, QPixmap, QPolygonF, QShortcut,
                           QFontMetricsF,
                           QTextCursor, QTransform)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QBoxLayout, QCheckBox, QLayout,
                               QComboBox,
                               QDialog, QDialogButtonBox, QDoubleSpinBox, QStyleOptionViewItem,
                               QFileDialog, QFrame, QGraphicsItem, QGraphicsPixmapItem,
                               QGraphicsScene,
                               QGraphicsView, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListView, QListWidget, QListWidgetItem, QMainWindow,
                               QMenu, QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton,
                               QScrollArea, QSizePolicy, QSlider, QSplitter, QStackedWidget,
                               QButtonGroup, QColorDialog, QGraphicsPathItem, QWidgetAction,
                               QSpinBox, QStyle, QStyledItemDelegate, QStyleOptionSlider,
                               QTextBrowser, QTableWidget, QTableWidgetItem, QHeaderView, QKeySequenceEdit,
                               QToolButton,
                               QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)
from PySide6.QtNetwork import (QLocalServer, QNetworkAccessManager, QNetworkReply,
                               QNetworkRequest, QSslSocket)

# El video es opcional: QtMultimedia viene en PySide6-Addons, no en Essentials.
# Sin el, DriloBoard sigue siendo un visor de imagenes y la casilla se apaga.
try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer, QVideoSink
    from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
    HAS_VIDEO = True
    VIDEO_IMPORT_ERROR = ""
except ImportError as _e:                               # pragma: no cover
    HAS_VIDEO = False
    VIDEO_IMPORT_ERROR = str(_e)

def qt_call(obj, metodo: str, *args):
    """Llama a un slot de un objeto de Qt (reproductor, salida de sonido,
    grabador) sin tener cogido el cerrojo de Python. args: (tipo, valor).

    Por que: obj.setPosition(x) llamado tal cual se ejecuta con el cerrojo de
    Python (el GIL) cogido. El reproductor, al saltar, parar o cambiar de
    archivo, deshace sus hilos y espera por ellos; y esos hilos, al
    deshacerse, avisan a objetos creados desde Python (el QAudioOutput), para
    lo que necesitan ese mismo cerrojo. Cada uno espera al otro y la ventana
    se queda congelada para siempre: pasaba pocas veces, al mover la barra de
    tiempo, pasar fotogramas o tocar el volumen justo despues de un salto.

    Aqui la llamada se deja en la cola de eventos del objeto y se despacha en
    el acto con sendPostedEvents, que suelta el cerrojo mientras Qt trabaja:
    hace lo mismo y en el mismo momento, pero sin el abrazo mortal."""
    QMetaObject.invokeMethod(obj, metodo, Qt.ConnectionType.QueuedConnection,
                             *[Q_ARG(tipo, valor) for tipo, valor in args])
    QCoreApplication.sendPostedEvents(obj, QEvent.Type.MetaCall.value)


# Grabar video (exportar un video con sus anotaciones) pide las entradas de
# fotogramas y de sonido de Qt 6.8; con un Qt mas viejo el boton se apaga.
try:
    from PySide6.QtMultimedia import (QAudioBufferInput, QAudioBuffer, QAudioDecoder,
                                      QMediaCaptureSession, QMediaFormat, QMediaRecorder,
                                      QVideoFrame, QVideoFrameInput)
    HAS_VIDEO_EXPORT = HAS_VIDEO
except ImportError:                                     # pragma: no cover
    HAS_VIDEO_EXPORT = False

APP_NAME = "DriloBoard"
VERSION = "2.9.0"


def app_dir() -> Path:
    """La carpeta del programa. Empaquetado, la del ejecutable: es portable,
    todo (biblioteca y cache) vive junto al .exe y se puede llevar en un USB.

    En macOS el ejecutable va dentro de DriloBoard.app/Contents/MacOS, y
    escribir dentro del paquete rompe su firma: los datos van en la carpeta
    que contiene DriloBoard.app, igual que en Windows van junto al .exe.
    """
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        if sys.platform == "darwin" and exe.parent.name == "MacOS" \
                and exe.parents[2].suffix == ".app":
            return exe.parents[3]
        return exe.parent
    return Path(__file__).resolve().parent


def user_data_dir() -> Path:
    """La carpeta de datos del sistema, para cuando la del programa no sirve."""
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / APP_NAME


def writable(carpeta: Path) -> bool:
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        prueba = carpeta / ".escritura"
        prueba.write_text("ok", encoding="utf-8")
        prueba.unlink()
        return True
    except OSError:
        return False


def data_dir() -> Path:
    """Donde se guardan biblioteca.json y la cache: junto al programa si se puede.

    No se puede, por ejemplo, en una carpeta de solo lectura o cuando macOS
    ejecuta una app recien descargada desde una copia aislada y de solo lectura
    (App Translocation). Entonces se usa la carpeta de datos del usuario, que
    siempre funciona, en vez de perder la clasificacion al cerrar.
    """
    carpeta = app_dir()
    if "/AppTranslocation/" not in str(carpeta) and writable(carpeta):
        return carpeta
    carpeta = user_data_dir()
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


APP_DIR = app_dir()
DATA_DIR = data_dir()

# --------------------------------------------------------------------------- #
#  Tamano de la interfaz
#
#  Qt solo admite el factor de escala al arrancar, asi que se guarda aqui
#  (preferencia de este ordenador, como atajos.json) y se aplica en main()
#  antes de crear la aplicacion. Escala por igual ventana, menus, dialogos e
#  iconos. Para que se note al momento, la app se reinicia sola.
# --------------------------------------------------------------------------- #
UI_SCALE_FILE = DATA_DIR / "interfaz.json"
UI_SCALES = (0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0)
_restart_requested = False


def load_ui_scale() -> float:
    try:
        v = float(json.loads(UI_SCALE_FILE.read_text(encoding="utf-8")).get("scale", 1.0))
    except (OSError, ValueError, TypeError, AttributeError):
        return 1.0
    return v if UI_SCALES[0] <= v <= UI_SCALES[-1] else 1.0


def save_ui_scale(v: float):
    UI_SCALE_FILE.write_text(json.dumps({"scale": v}), encoding="utf-8")


def scale_label(v: float) -> str:
    return "%d %%" % round(v * 100)


def fit_to_screen(w: int, h: int, disponible: tuple[int, int]) -> tuple[int, int]:
    """El tamano que se quiere, sin pasarse del 95 % de la pantalla."""
    return min(w, int(disponible[0] * 0.95)), min(h, int(disponible[1] * 0.95))
STATE_FILE = DATA_DIR / "biblioteca.json"
MIME_IMAGES = "application/x-driloboard-images"
THUMB_BOX = 512                      # tamano al que se cachea la miniatura en disco
THUMB_RAM_MB = 256                   # tope de miniaturas guardadas en memoria
THUMB_KEEP_MIN = 120                 # nunca se baja de tantas, aunque se pase
THUMB_QUEUE_MAX = 400                # peticiones en cola; las viejas se descartan
CACHE_MAX_MB = 500                   # tope de la cache de miniaturas en disco
EDIT_PREVIEW_MAX = 2400              # resolucion a la que trabaja el editor
UNDO_LIMIT = 40                      # pasos de deshacer que se recuerdan
ZOOM_MIN, ZOOM_MAX = 5, 800          # porcentaje de zoom en el editor
PATH_ROLE = int(Qt.ItemDataRole.UserRole) + 1
NODE_ROLE = int(Qt.ItemDataRole.UserRole) + 2     # el nodo del arbol de carpetas
AVG_ROLE = int(Qt.ItemDataRole.UserRole) + 3      # media de notas de la carpeta (o None)
DURATION_ROLE = int(Qt.ItemDataRole.UserRole) + 2     # ms de un video, o None

# Solo se buscan si esta marcada la casilla "Videos"
VIDEO_EXTS = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".mpg",
              ".mpeg", ".ogv", ".3gp", ".flv", ".mts", ".m2ts"}
VIDEO_THUMB_TIMEOUT_MS = 8000        # un video que no da fotograma en este tiempo, falla
# Los GIF son imagenes (salen siempre), pero en la vista previa y en el visor
# grande se animan, con su barra de fotogramas
GIF_EXTS = {".gif"}
GIF_CACHE_MB = 300                   # fotogramas de un GIF guardados ya decodificados
GRADE_MAX = 10.0                     # las notas van de 0 a 10
KEYFRAME_COLOR = "#f0a500"           # los fotogramas clave, en la barra y en los botones

# Atajos del reproductor. Van en los bocadillos de los botones y en la ayuda,
# asi que se definen una sola vez
VIDEO_KEYS = {
    "frame_prev": (",", "Previous frame"),
    "frame_next": (".", "Next frame"),
    "key_add": ("-", "Set keyframe"),
    "key_prev": ("Ctrl+,", "Go to previous keyframe"),
    "key_next": ("Ctrl+.", "Go to next keyframe"),
    "key_del": ("Ctrl+-", "Delete keyframe"),
    "loop": ("L", "Loop playback"),
    "loop_in": ("I", "Loop from this frame"),
    "loop_out": ("O", "Loop up to this frame"),
    "loop_clear": ("Shift+L", "Clear the loop range"),
    "onion": ("S", "Onion skin: ghost the frames before and after"),
    "speed_down": ("J", "Play slower"),
    "speed_up": ("K", "Play faster"),
}
PLAY_RATES = (0.25, 0.5, 1.0, 1.5, 2.0)      # velocidades de reproduccion
SCRUB_SETTLE_MS = 130                # parado este rato sobre un fotograma, se pide el de verdad
STEP_SETTLE_MS = 70
LOOP_COLOR = "#2d8fd5"               # el tramo en bucle, sobre la barra de tiempo
REVIEW_MARK_COLOR = "#e0457b"        # comentarios y dibujos de un video, en la barra

MAC = sys.platform == "darwin"


def keys_text(texto: str) -> str:
    """Los atajos de un texto escritos como los ve cada sistema.

    Qt ya hace que "Ctrl" sea la tecla Comando en macOS; esto solo cambia lo que
    se lee en la ayuda y en los bocadillos: Ctrl+Z pasa a ser ⌘Z. Rehacer en
    Mac es ⇧⌘Z, no Ctrl+Y.
    """
    if not MAC:
        return texto
    texto = texto.replace("Ctrl+Y", "⇧⌘Z")
    return re.sub(r"\bCtrl\b\+?", "⌘", texto)


# --------------------------------------------------------------------------- #
#  Atajos de teclado configurables
#
#  Cada atajo tiene un id y una tecla por defecto. Lo que cambia el usuario va
#  a atajos.json, junto a biblioteca.json pero aparte: son preferencias de
#  este ordenador, no parte de la clasificacion que se exporta. Todo atajo se
#  crea con SK.bind*, que lo apunta en un registro para poder cambiarlo en
#  caliente sin reiniciar. Deshacer, rehacer, el zoom del editor y las teclas
#  del visor grande son los del sistema y no se tocan.
# --------------------------------------------------------------------------- #
SHORTCUT_DEFS = [
    ("preview", "Show / hide the preview", "V"),
    ("fit", "Fit the image in view", "0"),
    ("compare", "Compare A and B", "C"),
    ("mark_a", "Mark the image as A", "A"),
    ("mark_b", "Mark the image as B", "B"),
    ("edit", "Open the editor", "E"),
    ("note", "Grade / comment the image", "N"),
    ("grade_reset", "Reset the grade of the file (keeps the comment)", "\u00ba"),
    ("search", "Search files", "Ctrl+F"),
    ("show_notes", "Show / hide grades and comments", "Ctrl+G"),
    ("blind", "Blind marking: hide / show file names", "Ctrl+B"),
    ("bank", "Show / hide the comment bank (phrases)", "Ctrl+Shift+F"),
    ("timer", "Show / hide the marking timer", "Ctrl+Shift+T"),
    ("panel_left", "Fold / unfold the folders panel", "Ctrl+Shift+L"),
    ("panel_right", "Fold / unfold the search and categories panel", "Ctrl+Shift+R"),
    ("before", "Before / after (hold to see the original)", "Z"),
    ("refresh", "Refresh folders", "F5"),
    ("theme", "Switch dark / light theme", "Ctrl+T"),
    ("help", "Open the help", "F1"),
    ("shortcuts", "Keyboard shortcuts", "Ctrl+K"),
    *[("assign_%d" % n, "Assign to category %d" % n, "Ctrl+%d" % n)
      for n in range(1, 10)],
    *[(k, "Video: " + v[1][0].lower() + v[1][1:], v[0])
      for k, v in VIDEO_KEYS.items()],
]
SHORTCUT_FIXED = [
    ("Undo", "Ctrl+Z"), ("Redo", "Ctrl+Y"),
    ("Zoom in / out (editor)", "Ctrl++ / Ctrl+-"),
    ("Large viewer: previous / next image", "\u2190 / \u2192"),
    ("Play / pause a video or GIF", "Space"),
    ("Large viewer: full screen", "F / F11"),
    ("Close a window", "Esc"),
]
SHORTCUTS_FILE = DATA_DIR / "atajos.json"


class ShortcutRegistry:
    def __init__(self):
        self.defaults = {i: k for i, _t, k in SHORTCUT_DEFS}
        self.labels = {i: t for i, t, _k in SHORTCUT_DEFS}
        self.over: dict[str, str] = {}
        self.items: list = []              # (id, QShortcut | QAction | HoldKey)
        self.listeners: list = []          # se llaman al cambiar (bocadillos...)
        self.load()

    def load(self):
        try:
            crudo = json.loads(SHORTCUTS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return
        if isinstance(crudo, dict):
            self.over = {k: v for k, v in crudo.items()
                         if k in self.defaults and isinstance(v, str)}

    def seq(self, id: str) -> str:
        return self.over.get(id, self.defaults[id])

    def text(self, id: str) -> str:
        """La tecla como se lee en este sistema, para bocadillos y ayuda."""
        return QKeySequence(self.seq(id)).toString(
            QKeySequence.SequenceFormat.NativeText) or "(none)"

    def bind(self, owner, id: str, fn) -> QShortcut:
        sc = QShortcut(QKeySequence(self.seq(id)), owner, fn)
        self.items.append((id, sc))
        return sc

    def bind_action(self, action, id: str):
        action.setShortcut(QKeySequence(self.seq(id)))
        self.items.append((id, action))

    def save(self):
        try:
            SHORTCUTS_FILE.write_text(json.dumps(self.over, indent=1,
                                                 sort_keys=True), encoding="utf-8")
        except OSError:
            pass

    def set_all(self, nuevos: dict[str, str]):
        self.over = {i: k for i, k in nuevos.items() if k != self.defaults[i]}
        self.save()
        self.apply()

    def apply(self):
        vivos = []
        for id, obj in self.items:
            try:
                if isinstance(obj, QShortcut):
                    obj.setKey(QKeySequence(self.seq(id)))
                elif isinstance(obj, QAction):
                    obj.setShortcut(QKeySequence(self.seq(id)))
                else:
                    obj.set_sequence(self.seq(id))
                vivos.append((id, obj))
            except RuntimeError:           # el objeto ya murio con su ventana
                pass
        self.items = vivos
        for f in list(self.listeners):
            try:
                f()
            except RuntimeError:
                self.listeners.remove(f)


SK = ShortcutRegistry()


def extra_redo_shortcut(parent, fn):
    """Ctrl+Shift+Z tambien rehace, salvo donde ya es el atajo del sistema
    (macOS, Linux): dos atajos iguales se anulan y no haria nada ninguno."""
    extra = QKeySequence("Ctrl+Shift+Z")
    if extra not in QKeySequence.keyBindings(QKeySequence.StandardKey.Redo):
        QShortcut(extra, parent, fn)


# Colores de categoria, asignados por orden de creacion
PALETTE = ["#e6542f", "#f0a500", "#3fa34d", "#2d8fd5", "#8e6cd0",
           "#d94f8a", "#00a3a3", "#a0761f", "#5b6b7c", "#c33b3b"]

# Tema claro u oscuro. Botones, menus y listas los pinta el estilo del sistema;
# esto es lo que pone DriloBoard por su cuenta: la rejilla, los lienzos, los
# textos secundarios, la tinta de los iconos dibujados y el marco de seleccion.
THEMES = {
    "dark": {"grid": "#18191b", "grid_text": "#dddddd", "canvas": "#141516",
             "caption": "#b4b6bb", "dim": "#8b8e95", "ink": "#c8cad0",
             "select": "#f2a93b",
             # interfaz: fondo, paneles, botones, bordes, texto y acento
             "bg": "#202124", "panel": "#18191b", "raised": "#2b2c30",
             "hover": "#35373c", "border": "#383a40", "text": "#e8e9ec",
             "accent": "#f2a93b", "accent_hover": "#f7b95a",
             "on_accent": "#1b1b1d", "accent_soft": "#4a3a1c", "row_alt": "#212226"},
    "light": {"grid": "#ffffff", "grid_text": "#1f1f1f", "canvas": "#dfe0e3",
              "caption": "#4a4c52", "dim": "#6b6e76", "ink": "#3a3c42",
              "select": "#d98a0b",
              "bg": "#f1f2f4", "panel": "#ffffff", "raised": "#ffffff",
              "hover": "#eceef1", "border": "#d3d5da", "text": "#1d1e21",
              "accent": "#e59a1f", "accent_hover": "#d98a0b",
              "on_accent": "#1b1b1d", "accent_soft": "#fbe7c3", "row_alt": "#f3f4f6"},
}
_theme = "dark"


def theme_color(clave: str) -> str:
    return THEMES[_theme][clave]


def cache_dir() -> Path:
    """Cache de miniaturas junto al programa, para que sea portable de verdad.

    Si esa carpeta no se puede escribir (por ejemplo instalado en Archivos de
    programa), se recurre a la del sistema en vez de fallar.
    """
    portatil = DATA_DIR / "cache" / "thumbs"
    if writable(portatil):
        return portatil
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    d = base / "DriloBoard" / "thumbs"
    d.mkdir(parents=True, exist_ok=True)
    return d


CACHE_DIR = cache_dir()


def supported_exts() -> set[str]:
    exts = {"." + bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}
    exts.discard(".pdf")
    return exts


def is_video(path: str | None) -> bool:
    return bool(path) and os.path.splitext(path)[1].lower() in VIDEO_EXTS


def is_gif(path: str | None) -> bool:
    return bool(path) and os.path.splitext(path)[1].lower() in GIF_EXTS


# Modo ciego: corregir sin saber de quien es el trabajo. Con el en marcha ningun
# nombre de archivo sale en pantalla (miniaturas, pies, paneles, avisos, titulos).
# Las carpetas y lo que se exporta no cambian.
_blind = False


def apply_blind(on: bool):
    global _blind
    _blind = bool(on)


def shown_name(path: str | None) -> str:
    """El nombre del archivo tal como se ensena: vacio en modo ciego."""
    return "" if _blind or not path else os.path.basename(path)


def scrub_name(texto: str, path: str | None) -> str:
    """Quita de un texto ajeno (un error de Qt, por ejemplo) el nombre del archivo."""
    if not _blind or not path:
        return texto
    nombre = os.path.basename(path)
    for trozo in (QUrl.fromLocalFile(path).toString(), path,
                  bytes(QUrl.toPercentEncoding(nombre)).decode(), nombre):
        if trozo:
            texto = texto.replace(trozo, "\u2026")
    return texto


class NamedText(str):
    """Un texto con el nombre de un archivo dentro; .plain es el mismo sin el nombre.

    Los pasos de deshacer se guardan con su descripcion y se leen mas tarde, quiza
    con el modo ciego ya cambiado: por eso el nombre no se decide al guardarlos."""
    plain = ""


def with_name(texto: str, path: str | None) -> str:
    """'edit (foto.png)'; shown_text() lo deja en 'edit' en modo ciego."""
    out = NamedText("%s (%s)" % (texto, os.path.basename(path)) if path else texto)
    out.plain = texto
    return out


def shown_text(texto: str) -> str:
    return texto.plain if _blind and isinstance(texto, NamedText) else str(texto)


def format_duration(ms: int | None) -> str:
    """6000 -> 0:06, 3725000 -> 1:02:05."""
    s = max(0, int(ms or 0) // 1000)
    h, m = s // 3600, (s // 60) % 60
    return "%d:%02d:%02d" % (h, m, s % 60) if h else "%d:%02d" % (m, s % 60)


def steady_width(label: QLabel, plantilla: str, minimo: int = 0):
    """Fija el ancho de una etiqueta que cambia en cada fotograma al de su texto
    mas largo (cada cifra, la mas ancha de la fuente). Si siguiera al texto, el
    ancho minimo de la fila cambiaria con cada fotograma y, con la ventana
    estrecha, la ventana entera temblaria al reproducir."""
    label.ensurePolished()                  # la fuente de la hoja de estilo
    fm = label.fontMetrics()
    cifra = max("0123456789", key=fm.horizontalAdvance)
    ancho = max(minimo, fm.horizontalAdvance(re.sub(r"\d", cifra, plantilla)) + 6)
    if label.minimumWidth() != ancho or label.maximumWidth() != ancho:
        label.setFixedWidth(ancho)


def fold_text(texto: str) -> str:
    """Minusculas y sin acentos: 'Álvaro' se encuentra escribiendo 'alvaro'."""
    d = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in d if not unicodedata.combining(c))


def search_terms(consulta: str) -> list[str]:
    return fold_text(consulta).split()


def matches_search(path: str, terms: list[str]) -> bool:
    """Todas las palabras, en cualquier orden, en el nombre del archivo o en el
    de su carpeta (el alumno, cuando las entregas van una carpeta por alumno)."""
    if not terms:
        return True
    carpeta, nombre = os.path.split(path)
    texto = fold_text(os.path.basename(carpeta) + " " + nombre)
    return all(t in texto for t in terms)


def natural_key(s: str):
    # los trozos impares son siempre los numeros: isdigit() no vale, porque da
    # True con un '²' que int() no sabe leer
    return [int(t) if i % 2 else t.lower() for i, t in enumerate(re.split(r"(\d+)", s))]


def canon_path(p: str) -> str:
    """La misma ruta escrita siempre igual.

    En macOS una tilde puede llegar compuesta (i con tilde) o descompuesta
    (i + tilde) segun quien escribio el nombre: Finder, OneDrive, un dialogo.
    El disco las trata como el mismo archivo, pero como clave de las notas o
    de las ediciones son textos distintos y la nota se 'pierde'. Se usa
    siempre la compuesta (NFC). En Windows y Linux no se toca: alli el disco
    si las distingue.
    """
    return unicodedata.normalize("NFC", p) if MAC and not p.isascii() else p


def canon_keys(d: dict, merge=None) -> dict:
    """El diccionario con sus rutas en forma canonica. Si la misma ruta estaba
    escrita de las dos formas, gana la que ya era canonica; con 'merge' se
    juntan las dos."""
    out: dict = {}
    for p, v in sorted(d.items(), key=lambda kv: canon_path(kv[0]) != kv[0]):
        c = canon_path(p)
        if c not in out:
            out[c] = v
        elif merge is not None:
            out[c] = merge(out[c], v)
    return out


def scan_folder(folder: str, recursive: bool, exts: set[str]) -> list[str]:
    out: list[str] = []
    try:
        if recursive:
            for root, dirs, files in os.walk(folder):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for f in files:
                    if os.path.splitext(f)[1].lower() in exts:
                        out.append(canon_path(os.path.join(root, f)))
        else:
            with os.scandir(folder) as it:
                for e in it:
                    if e.is_file() and os.path.splitext(e.name)[1].lower() in exts:
                        out.append(canon_path(e.path))
    except OSError:
        return []
    out.sort(key=lambda p: (natural_key(os.path.dirname(p)),
                            natural_key(os.path.basename(p))))
    return out


def build_tree(root: str, exts: set[str]) -> dict:
    """Recorre 'root' una sola vez y devuelve el arbol de subcarpetas.

    Cada nodo: {path, name, own (imagenes propias), total (con subcarpetas),
    children}. Se omiten las carpetas ocultas y las que no tienen ninguna
    imagen ni arriba ni abajo, para no llenar la columna de ruido.
    """
    root = canon_path(os.path.normpath(root))
    nodes: dict[str, dict] = {}
    try:
        walker = os.walk(root, topdown=False, onerror=None)
        for dirpath, dirnames, filenames in walker:
            dirpath = canon_path(os.path.normpath(dirpath))
            rel = os.path.relpath(dirpath, root)
            if rel != "." and any(part.startswith(".")
                                  for part in rel.split(os.sep)):
                continue                       # dentro de una carpeta oculta
            own = sum(1 for f in filenames
                      if os.path.splitext(f)[1].lower() in exts)
            children = []
            for d in sorted(dirnames, key=natural_key):
                if d.startswith("."):
                    continue
                kid = nodes.get(os.path.join(dirpath, canon_path(d)))
                if kid and kid["total"]:
                    children.append(kid)
            nodes[dirpath] = {
                "path": dirpath,
                "name": os.path.basename(dirpath) or dirpath,
                "own": own,
                "total": own + sum(k["total"] for k in children),
                "children": children,
            }
    except OSError:
        pass
    return nodes.get(root, {"path": root, "name": os.path.basename(root) or root,
                            "own": 0, "total": 0, "children": []})


def reordered(order: list, moved: list, target, below: bool) -> list:
    """Coloca 'moved' antes o despues de 'target' dentro de 'order'.

    target None (se solto en el hueco de abajo) los manda al final.
    """
    moved = [x for x in order if x in moved]        # respeta el orden original
    if not moved or target in moved:
        return list(order)
    rest = [x for x in order if x not in moved]
    if target is None or target not in rest:
        return rest + moved
    i = rest.index(target) + (1 if below else 0)
    return rest[:i] + moved + rest[i:]


# --------------------------------------------------------------------------- #
#  Arbol de categorias. Cada una: {name, color, images:[...], children:[...]}
#  Los nombres son unicos en todo el arbol: son la clave para asignar y guardar.
# --------------------------------------------------------------------------- #
def iter_cats(cats: list, depth: int = 0):
    for c in cats:
        yield c, depth
        yield from iter_cats(c["children"], depth + 1)


def find_cat(cats: list, name: str) -> dict | None:
    for c, _ in iter_cats(cats):
        if c["name"] == name:
            return c
    return None


def locate_cat(cats: list, name: str):
    """Devuelve (lista_que_la_contiene, indice) o None."""
    for i, c in enumerate(cats):
        if c["name"] == name:
            return cats, i
        found = locate_cat(c["children"], name)
        if found:
            return found
    return None


def subtree_images(cat: dict) -> list[str]:
    """Imagenes de la categoria y de todas las que cuelgan de ella."""
    seen, out = set(), []
    for c, _ in iter_cats([cat]):
        for p in c["images"]:
            if p not in seen:
                seen.add(p)
                out.append(p)
    return out


def sort_cats(cats: list, reverse: bool):
    cats.sort(key=lambda c: natural_key(c["name"]), reverse=reverse)
    for c in cats:
        sort_cats(c["children"], reverse)


def normalize_cats(cats: list, counter=None) -> list:
    """Completa lo que falte. Tambien migra el formato plano antiguo."""
    counter = counter if counter is not None else [0]
    out = []
    for c in cats:
        if not isinstance(c, dict) or not c.get("name"):
            continue
        c.setdefault("images", [])
        c.setdefault("color", PALETTE[counter[0] % len(PALETTE)])
        counter[0] += 1
        c["children"] = normalize_cats(c.get("children", []), counter)
        out.append(c)
    return out


# --------------------------------------------------------------------------- #
#  Edicion no destructiva
#
#  Nunca se toca el archivo original: cada imagen guarda en biblioteca.json
#  una receta que se aplica al vuelo a la miniatura y a la vista previa, y
#  solo se escribe en disco al exportar una copia.
#
#  Orden de la receta: girar un angulo libre -> recortar -> rotar 90 ->
#  voltear -> gris -> brillo y contraste -> tono/saturacion/luz -> desenfoque -> redimensionar. El recorte va en
#  coordenadas del original ya enderezado (sin angulo, las del ORIGINAL), asi
#  que rotar 90 o voltear despues no lo invalida.
# --------------------------------------------------------------------------- #
# (clave de la receta, rotulo, minimo, maximo): los usan el editor y el panel
ADJUST_SLIDERS = [("bright", "Brightness", -100, 100),
                  ("contrast", "Contrast", -100, 100),
                  ("hue", "Hue", -180, 180),
                  ("sat", "Saturation", -100, 100),
                  ("light", "Lightness", -100, 100),
                  ("blur", "Blur", 0, 50)]


def empty_edit() -> dict:
    return {"crop": None, "rot": 0, "angle": 0, "flip_h": False, "flip_v": False,
            "gray": False, "bright": 0, "contrast": 0, "blur": 0, "hue": 0, "sat": 0, "light": 0,
            "resize": None, "pad": None,
            "draw": [], "capas": []}


def edit_angle(edit: dict | None) -> float:
    """El giro libre en grados, entre -180 y 180. 0 si no hay."""
    a = float((edit or {}).get("angle") or 0) % 360
    if a > 180:
        a -= 360
    return 0.0 if abs(a) < 1e-9 else a


def rotated_size(w: int, h: int, angle: float) -> tuple[int, int]:
    """El lienzo en el que cabe entera una imagen w x h girada 'angle' grados."""
    a = math.radians(angle)
    c, s = abs(math.cos(a)), abs(math.sin(a))
    return (max(1, math.ceil(w * c + h * s - 1e-6)),
            max(1, math.ceil(w * s + h * c - 1e-6)))


def angle_transform(w: int, h: int, angle: float) -> QTransform:
    """Gira sobre el centro y deja la imagen centrada en su lienzo nuevo."""
    W, H = rotated_size(w, h, angle)
    t = QTransform.fromTranslate(-w / 2, -h / 2)
    t *= QTransform().rotate(angle)
    t *= QTransform.fromTranslate(W / 2, H / 2)
    return t


def straightened_size(edit: dict | None, w: int, h: int) -> tuple[int, int]:
    """Tamano sobre el que se recorta: el original, o su lienzo si esta girado."""
    a = edit_angle(edit)
    return rotated_size(w, h, a) if a else (w, h)


def rotate_free(img: QImage, angle: float) -> QImage:
    """Gira la imagen; las esquinas que quedan al descubierto, transparentes."""
    W, H = rotated_size(img.width(), img.height(), angle)
    out = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setTransform(angle_transform(img.width(), img.height(), angle))
    p.drawImage(0, 0, img)
    p.end()
    return out


# --------------------------------------------------------------------------- #
#  Dibujos encima de la imagen
#
#  Se guardan como objetos (trazos, formas, texto) en coordenadas del ORIGINAL,
#  igual que el recorte. Asi rotar o recortar despues los lleva consigo, y
#  cualquiera se puede borrar solo, sin tocar los demas ni el archivo.
# --------------------------------------------------------------------------- #
def source_to_display_transform(edit: dict | None, src_w: int, src_h: int) -> QTransform:
    """Del original a lo que se ve, recorriendo la receta en orden."""
    edit = edit or empty_edit()
    crop = edit.get("crop")
    cx, cy, cw, ch = crop if crop else (0, 0, *straightened_size(edit, src_w, src_h))
    rot = edit.get("rot", 0) % 360
    W, H = (ch, cw) if rot in (90, 270) else (cw, ch)

    angulo = edit_angle(edit)
    t = angle_transform(src_w, src_h, angulo) if angulo else QTransform()
    t *= QTransform.fromTranslate(-cx, -cy)             # recorte
    if rot == 90:                                       # (u,v) -> (ch-v, u)
        t *= QTransform(0, 1, -1, 0, ch, 0)
    elif rot == 180:
        t *= QTransform(-1, 0, 0, -1, cw, ch)
    elif rot == 270:                                    # (u,v) -> (v, cw-u)
        t *= QTransform(0, -1, 1, 0, 0, cw)
    if edit.get("flip_h"):
        t *= QTransform(-1, 0, 0, 1, W, 0)
    if edit.get("flip_v"):
        t *= QTransform(1, 0, 0, -1, 0, H)
    rs = edit.get("resize")
    if rs and rs[0] > 0 and rs[1] > 0 and W and H:
        t *= QTransform.fromScale(rs[0] / W, rs[1] / H)
    return t


def shape_path(forma: dict) -> QPainterPath:
    """El contorno de una forma, en las coordenadas en que vengan sus puntos."""
    pts = [QPointF(x, y) for x, y in forma.get("puntos", [])]
    path = QPainterPath()
    if not pts:
        return path
    tipo = forma.get("tipo")
    if tipo in ("trazo", "rotulador", "borrar"):
        path.moveTo(pts[0])
        for p in pts[1:]:
            path.lineTo(p)
        if len(pts) == 1:                    # un simple clic: un punto
            path.lineTo(pts[0].x() + 0.01, pts[0].y())
    elif tipo == "linea":
        path.moveTo(pts[0])
        path.lineTo(pts[-1])
    elif tipo in ("rect", "difuminar"):
        path.addRect(QRectF(pts[0], pts[-1]).normalized())
    elif tipo == "elipse":
        path.addEllipse(QRectF(pts[0], pts[-1]).normalized())
    elif tipo == "flecha":
        a, b = pts[0], pts[-1]
        path.moveTo(a)
        path.lineTo(b)
        dx, dy = b.x() - a.x(), b.y() - a.y()
        largo = math.hypot(dx, dy)
        if largo > 0.5:
            cabeza = max(6.0, forma.get("grosor", 4) * 3.5)
            ang = math.atan2(dy, dx)
            for giro in (2.6, -2.6):
                path.moveTo(b)
                path.lineTo(b.x() + cabeza * math.cos(ang + giro),
                            b.y() + cabeza * math.sin(ang + giro))
    return path


def shape_opacity(forma: dict) -> int:
    """La opacidad de la capa, de 0 a 100 (sin la clave, 100)."""
    try:
        return max(0, min(100, int(forma.get("opacidad", 100))))
    except (TypeError, ValueError):
        return 100


def shape_alpha(forma: dict) -> int:
    """La transparencia propia (la del rotulador) por la opacidad de la capa."""
    return round(int(forma.get("alpha", 255)) * shape_opacity(forma) / 100)


def shape_hardness(forma: dict) -> int:
    """La dureza del borde, de 0 (muy difuminado) a 100 (nitido, sin la clave)."""
    try:
        return max(0, min(100, int(forma.get("dureza", 100))))
    except (TypeError, ValueError):
        return 100


def soft_layer(forma: dict, t: QTransform, area: QRect):
    """Un trazo con el borde blando, como un pincel: pasadas del borde hacia
    dentro, cada una mas estrecha y mas opaca, que se pisan (modo Source). Con
    dureza 100 todo es nucleo; con 0, el degradado va del centro al borde.
    Devuelve (imagen, esquina) en coordenadas de lo que se ve, o None. La
    opacidad de la capa se aplica al pegarla."""
    estira = math.sqrt(abs(t.determinant())) or 1.0
    h = shape_hardness(forma) / 100
    caja = t.mapRect(shape_box(forma)).toAlignedRect().adjusted(-3, -3, 3, 3).intersected(area)
    if caja.width() < 2 or caja.height() < 2:
        return None
    capa = QImage(caja.size(), QImage.Format.Format_ARGB32_Premultiplied)
    capa.fill(Qt.GlobalColor.transparent)
    q = QPainter(capa)
    q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    q.translate(-caja.x(), -caja.y())
    q.setTransform(t, True)
    color = QColor(forma.get("color", "#e6542f"))
    if forma.get("tipo") == "texto":
        # el texto no tiene trazo que estrechar: se desenfoca un poco
        q.end()
        radio = max(1, int(round((1 - h) * text_font(forma).pixelSize() * estira * 0.25)))
        q = QPainter(capa)
        q.translate(-caja.x(), -caja.y())
        q.setTransform(t, True)
        paint_shape(q, dict(forma, alpha=255, opacidad=100, dureza=100))
        q.end()
        return _blur(capa, radio), caja.topLeft()
    g = max(0.1, float(forma.get("grosor", 4)))
    nucleo = g * h
    pasos = int(max(3, min(32, (g - nucleo) / 2 * estira)))
    path = shape_path(forma)
    if forma.get("relleno"):
        relleno = QColor(color)
        relleno.setAlpha(85)
        q.fillPath(path, relleno)
    q.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    q.setBrush(Qt.BrushStyle.NoBrush)
    for k in range(1, pasos + 1):
        ancho = g - (g - nucleo) * (k - 1) / pasos
        c = QColor(color)
        c.setAlpha(round(255 * k / pasos))
        pen = QPen(c, max(0.1, ancho))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        q.setPen(pen)
        q.drawPath(path)
    if nucleo >= 0.5:
        c = QColor(color)
        pen = QPen(c, nucleo)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        q.setPen(pen)
        q.drawPath(path)
    q.end()
    return capa, caja.topLeft()


def paint_shape(p: QPainter, forma: dict):
    if forma.get("tipo") in ("difuminar", "solido", "guia", "borrar") or forma.get("oculto"):
        return                               # difuminar y el color de fondo, aparte
    color = QColor(forma.get("color", "#e6542f"))
    color.setAlpha(shape_alpha(forma))
    if forma.get("tipo") == "texto":
        f = QFont()
        f.setPixelSize(max(4, int(forma.get("grosor", 4) * 5)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(color)
        pts = forma.get("puntos") or [[0, 0]]
        p.drawText(QPointF(pts[0][0], pts[0][1]), forma.get("texto", ""))
        return
    pen = QPen(color, max(0.1, float(forma.get("grosor", 4))))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    relleno = QColor(color)
    relleno.setAlpha(shape_alpha(forma) // 3)
    p.setBrush(relleno if forma.get("relleno") else Qt.BrushStyle.NoBrush)
    p.drawPath(shape_path(forma))


def blur_regions(img: QImage, formas: list, t: QTransform) -> QImage:
    """Desenfoca las zonas marcadas con la herramienta Blur area.

    Se aplican antes que el resto de dibujos, sobre la imagen ya editada, asi
    que una flecha o un texto encima de la zona se quedan nitidos."""
    zonas = [f for f in formas if f.get("tipo") == "difuminar" and f.get("puntos")
             and not f.get("oculto")]
    if not zonas:
        return img
    if img.format() not in (QImage.Format.Format_ARGB32, QImage.Format.Format_RGB32):
        img = img.convertToFormat(QImage.Format.Format_ARGB32)
    else:
        img = QImage(img)
    for f in zonas:
        a, b = f["puntos"][0], f["puntos"][-1]
        r = t.mapRect(QRectF(QPointF(*a), QPointF(*b)).normalized()) \
             .toAlignedRect().intersected(img.rect())
        if r.width() < 2 or r.height() < 2:
            continue
        parte = _blur(img.copy(r), max(4, min(r.width(), r.height()) // 6))
        p = QPainter(img)
        p.drawImage(r.topLeft(), parte)
        p.end()
    return img


# --------------------------------------------------------------------------- #
#  Guias de composicion: se dibujan sobre el encuadre final (lo que se ve),
#  se ajustan a su proporcion y son una capa mas (ojo, color, opacidad).
# --------------------------------------------------------------------------- #
PHI = (1 + 5 ** 0.5) / 2
GUIDES = (("tercios", "Rule of thirds"), ("centro", "Centre"), ("diagonales", "Diagonals"),
          ("phi", "Golden ratio grid"), ("armadura", "Dynamic symmetry"),
          ("triangulos", "Golden triangles"), ("espiral", "Golden spiral"))
GUIDE_NAMES = dict(GUIDES)


def _ray_to_border(p: QPointF, d: QPointF, W: float, H: float) -> QPointF:
    """Desde p (dentro o en el borde) en la direccion d, hasta el borde."""
    ts = []
    if abs(d.x()) > 1e-9:
        ts += [(0 - p.x()) / d.x(), (W - p.x()) / d.x()]
    if abs(d.y()) > 1e-9:
        ts += [(0 - p.y()) / d.y(), (H - p.y()) / d.y()]
    t = min((t for t in ts if t > 1e-6), default=0)
    return QPointF(p.x() + d.x() * t, p.y() + d.y() * t)


def _foot(p: QPointF, a: QPointF, b: QPointF) -> QPointF:
    """El pie de la perpendicular desde p a la recta ab."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    t = ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / (dx * dx + dy * dy or 1)
    return QPointF(a.x() + dx * t, a.y() + dy * t)


def golden_spiral(W: float, H: float, giro: int = 0, vueltas: int = 10) -> QPainterPath:
    """La espiral aurea y sus cuadrados, estirada al encuadre. giro 0-3 la
    voltea en horizontal (bit 1) y en vertical (bit 2)."""
    vertical = H > W
    w, h = (PHI, 1.0)
    x, y = 0.0, 0.0
    curva, cortes = [], []

    def cuarto(c, a, b):
        a0 = math.atan2(a[1] - c[1], a[0] - c[0])
        a1 = math.atan2(b[1] - c[1], b[0] - c[0])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        r = math.hypot(a[0] - c[0], a[1] - c[1])
        return [(c[0] + r * math.cos(a0 + da * i / 16), c[1] + r * math.sin(a0 + da * i / 16))
                for i in range(17)]
    for k in range(vueltas):
        lado = min(w, h)
        if k % 4 == 0:              # cuadrado a la izquierda
            curva += cuarto((x + lado, y + lado), (x, y + lado), (x + lado, y))
            cortes.append(((x + lado, y), (x + lado, y + h)))
            x, w = x + lado, w - lado
        elif k % 4 == 1:            # arriba
            curva += cuarto((x, y + lado), (x, y), (x + lado, y + lado))
            cortes.append(((x, y + lado), (x + w, y + lado)))
            y, h = y + lado, h - lado
        elif k % 4 == 2:            # a la derecha
            curva += cuarto((x + w - lado, y), (x + w, y), (x + w - lado, y + lado))
            cortes.append(((x + w - lado, y), (x + w - lado, y + h)))
            w = w - lado
        else:                       # abajo
            curva += cuarto((x + lado, y + h - lado), (x + lado, y + h), (x, y + h - lado))
            cortes.append(((x, y + h - lado), (x + w, y + h - lado)))
            h = h - lado

    def mapa(pt):
        u, v = pt[0] / PHI, pt[1]               # 0-1 en los dos ejes
        if vertical:
            u, v = v, u                         # en vertical, la espiral se tumba
        if giro & 1:
            u = 1 - u
        if giro & 2:
            v = 1 - v
        return QPointF(u * W, v * H)
    path = QPainterPath()
    path.moveTo(mapa(curva[0]))
    for pt in curva[1:]:
        path.lineTo(mapa(pt))
    for a, b in cortes:
        path.moveTo(mapa(a))
        path.lineTo(mapa(b))
    return path


def guide_path(regla: str, W: float, H: float, giro: int = 0) -> QPainterPath:
    path = QPainterPath()

    def linea(a: QPointF, b: QPointF):
        path.moveTo(a)
        path.lineTo(b)
    esq = [QPointF(0, 0), QPointF(W, 0), QPointF(W, H), QPointF(0, H)]
    if regla in ("tercios", "phi"):
        cortes = (1 / 3, 2 / 3) if regla == "tercios" else (1 - 1 / PHI, 1 / PHI)
        for f in cortes:
            linea(QPointF(W * f, 0), QPointF(W * f, H))
            linea(QPointF(0, H * f), QPointF(W, H * f))
    elif regla == "centro":
        linea(QPointF(W / 2, 0), QPointF(W / 2, H))
        linea(QPointF(0, H / 2), QPointF(W, H / 2))
        r = min(W, H) * 0.04
        path.addEllipse(QPointF(W / 2, H / 2), r, r)
    elif regla == "diagonales":
        linea(esq[0], esq[2])
        linea(esq[1], esq[3])
    elif regla == "armadura":
        # las dos diagonales y, desde cada esquina, la reciproca: perpendicular
        # a la diagonal que no pasa por ella, hasta el lado de enfrente
        linea(esq[0], esq[2])
        linea(esq[1], esq[3])
        for desde, a, b in ((esq[1], esq[0], esq[2]), (esq[3], esq[0], esq[2]),
                            (esq[0], esq[1], esq[3]), (esq[2], esq[1], esq[3])):
            pie = _foot(desde, a, b)
            d = QPointF(pie.x() - desde.x(), pie.y() - desde.y())
            linea(desde, _ray_to_border(desde, d, W, H))
    elif regla == "triangulos":
        a, b = (esq[0], esq[2]) if giro % 2 == 0 else (esq[1], esq[3])
        linea(a, b)
        for desde in [e for e in esq if e not in (a, b)]:
            linea(desde, _foot(desde, a, b))
    elif regla == "espiral":
        return golden_spiral(W, H, giro)
    return path


def paint_guide(p: QPainter, forma: dict, W: int, H: int):
    """La guia sobre lo que se ve; el grosor va con el tamano de la imagen."""
    c = QColor(forma.get("color", "#ffffff"))
    c.setAlpha(shape_alpha(forma))
    pen = QPen(c, max(1.5, min(W, H) * 0.0035 * float(forma.get("grosor", 6)) / 6))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(guide_path(forma.get("regla", "tercios"), W, H, int(forma.get("giro", 0))))
    p.restore()


# --- capas: cada una agrupa trazos. Los dibujos guardan su capa en "capa" y
# la receta lleva "capas" (de abajo arriba) con nombre, ojo y opacidad. Las
# recetas de antes no tienen capas: cada dibujo era una, y asi se siguen viendo.
def new_layer_id() -> str:
    import uuid
    return uuid.uuid4().hex[:10]


def layer_groups(formas: list, capas: list | None) -> list[tuple[dict, list]]:
    """[(capa, [dibujos])] de abajo arriba, cada capa con sus dibujos en orden."""
    if not capas:
        return [({"id": None}, [f]) for f in formas]
    por_id = {c.get("id"): [] for c in capas}
    sueltos = []
    for f in formas:
        (por_id[f["capa"]] if f.get("capa") in por_id else sueltos).append(f)
    grupos = [(c, por_id[c.get("id")]) for c in capas]
    return grupos + [({"id": None}, [f]) for f in sueltos]       # sin capa: una cada uno


def layer_name(forma: dict) -> str:
    """El nombre de la capa que sale de un dibujo de antes (sin opacidad)."""
    if forma.get("tipo") == "guia":
        return GUIDE_NAMES.get(forma.get("regla"), "Guide")
    return shape_label(dict(forma, opacidad=100, dureza=100))


def normalize_layers(edit: dict) -> dict:
    """Una receta con capas. Las de antes pasan a una capa por dibujo (con su
    ojo), asi que se ven exactamente igual. No toca la que le dan."""
    edit = dict(edit or empty_edit())
    formas = [dict(f) for f in edit.get("draw") or []]
    capas = [dict(c) for c in edit.get("capas") or [] if isinstance(c, dict) and c.get("id")]
    ids = {c["id"] for c in capas}
    for f in formas:
        if f.get("capa") in ids:
            continue
        capa = {"id": new_layer_id(), "nombre": layer_name(f)}
        if f.pop("oculto", False):
            capa["oculto"] = True
        f["capa"] = capa["id"]
        capas.append(capa)
        ids.add(capa["id"])
    edit["draw"], edit["capas"] = formas, capas
    return edit


def layer_opacity(capa: dict) -> int:
    return shape_opacity(capa)


def _paint_one(p: QPainter, forma: dict, t: QTransform, area: QRect):
    """Un dibujo sobre p (que tiene puesta la transformacion t)."""
    tipo = forma.get("tipo")
    if tipo == "guia":                          # guia de composicion: sobre lo que se ve
        p.resetTransform()
        paint_guide(p, forma, area.width(), area.height())
        p.setTransform(t)
    elif tipo == "solido":                      # una capa de color: toda la imagen
        c = QColor(forma.get("color", "#ffffff"))
        c.setAlpha(shape_alpha(forma))
        p.resetTransform()
        p.fillRect(area, c)
        p.setTransform(t)
    elif tipo == "borrar":                      # la goma: quita de su capa
        p.save()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        if shape_hardness(forma) < 100:
            suave = soft_layer(dict(forma, color="#000000"), t, area)
            if suave is not None:
                p.resetTransform()
                p.setOpacity(shape_alpha(forma) / 255)
                p.drawImage(suave[1], suave[0])
        else:
            c = QColor(0, 0, 0, shape_alpha(forma))
            pen = QPen(c, max(0.1, float(forma.get("grosor", 4))))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(shape_path(forma))
        p.restore()
    elif shape_hardness(forma) < 100 and tipo != "difuminar":
        suave = soft_layer(forma, t, area)
        if suave is not None:
            p.resetTransform()
            if tipo != "texto":                 # el texto ya trae su opacidad
                p.setOpacity(shape_alpha(forma) / 255)
            p.drawImage(suave[1], suave[0])
            p.setOpacity(1.0)
            p.setTransform(t)
    else:
        paint_shape(p, forma)


def draw_annotations(img: QImage, edit: dict | None, src_w: int, src_h: int) -> QImage:
    formas = (edit or {}).get("draw") or []
    if not formas or img.isNull():
        return img
    grupos = layer_groups(formas, (edit or {}).get("capas"))
    visibles = [f for c, fs in grupos if not c.get("oculto") for f in fs]
    img = blur_regions(img, visibles, source_to_display_transform(edit, src_w, src_h))
    if img.format() not in (QImage.Format.Format_ARGB32,
                            QImage.Format.Format_RGB32,
                            QImage.Format.Format_ARGB32_Premultiplied):
        img = img.convertToFormat(QImage.Format.Format_ARGB32)
    else:
        img = QImage(img)                    # no pintar sobre la que nos dieron
    t = source_to_display_transform(edit, src_w, src_h)
    area = img.rect()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for capa, fs in grupos:
        fs = [f for f in fs if not f.get("oculto")]
        if capa.get("oculto") or not fs:
            continue
        op = layer_opacity(capa)
        if op >= 100 and not any(f.get("tipo") == "borrar" for f in fs):
            p.setTransform(t)                   # lo normal: directo sobre la imagen
            for f in fs:
                _paint_one(p, f, t, area)
            continue
        # con goma u opacidad de capa: la capa se pinta aparte y se pega entera
        hoja = QImage(img.size(), QImage.Format.Format_ARGB32_Premultiplied)
        hoja.fill(Qt.GlobalColor.transparent)
        q = QPainter(hoja)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        q.setTransform(t)
        for f in fs:
            _paint_one(q, f, t, area)
        q.end()
        p.resetTransform()
        p.setOpacity(op / 100)
        p.drawImage(0, 0, hoja)
        p.setOpacity(1.0)
    p.end()
    return img


def is_empty_edit(edit: dict | None) -> bool:
    if not edit:
        return True
    d = empty_edit()
    return all(edit.get(k, v) == v for k, v in d.items())


def edit_signature(edit: dict | None) -> str:
    if is_empty_edit(edit):
        return ""
    d = empty_edit()
    d.update({k: v for k, v in edit.items() if k in d})
    if not edit_angle(d):
        # sin giro libre la firma queda como antes de existir el angulo, y las
        # miniaturas ya cacheadas de ediciones viejas siguen valiendo
        del d["angle"]
    for k in ("blur", "hue", "sat", "light", "pad", "capas"):
        if not d.get(k):
            d.pop(k, None)           # idem: las ediciones viejas conservan su firma
    return json.dumps(d, sort_keys=True)


def _brightness_contrast(img: QImage, bright: int, contrast: int) -> QImage:
    """Tabla de 256 entradas aplicada de golpe: en Python pixel a pixel no vale."""
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    k = (contrast + 100) / 100.0            # -100 -> plano, +100 -> el doble
    off = bright * 2.55
    tabla = bytes(min(255, max(0, int((i - 127.5) * k + 127.5 + off)))
                  for i in range(256))
    datos = bytes(img.constBits()).translate(tabla)
    # en RGB32 el cuarto byte se ignora al pintar, asi que traducirlo es inocuo
    return QImage(datos, img.width(), img.height(), img.bytesPerLine(),
                  QImage.Format.Format_RGB32).copy()


def _hsl_adjust(img: QImage, hue: int, sat: int, light: int) -> QImage:
    """Tono (-180..180 grados), saturacion y luz (-100..100) de golpe.

    Tono y saturacion son una sola matriz 3x3 sobre RGB; la luz mezcla hacia
    blanco o negro. Todo vectorizado: pixel a pixel en Python no vale."""
    if np is None:
        return img
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    w, h = img.width(), img.height()
    a = np.frombuffer(bytes(img.constBits()), np.uint8).reshape(h, -1, 4).copy()
    rgb = a[:, :w, 2::-1].astype(np.float32)          # la memoria es B,G,R,A
    s = 1.0 + sat / 100.0
    lum = np.array([[0.213, 0.715, 0.072]] * 3, np.float32)
    msat = s * np.eye(3, dtype=np.float32) + (1 - s) * lum
    c, n = math.cos(math.radians(hue)), math.sin(math.radians(hue))
    mhue = np.array([
        [.213 + c * .787 - n * .213, .715 - c * .715 - n * .715, .072 - c * .072 + n * .928],
        [.213 - c * .213 + n * .143, .715 + c * .285 + n * .140, .072 - c * .072 - n * .283],
        [.213 - c * .213 - n * .787, .715 - c * .715 + n * .715, .072 + c * .928 + n * .072],
    ], np.float32)
    out = rgb @ (mhue @ msat).T
    if light > 0:
        out += (255 - out) * (light / 100.0)
    elif light < 0:
        out *= 1 + light / 100.0
    a[:, :w, :3] = np.clip(out, 0, 255).astype(np.uint8)[:, :, ::-1]
    return QImage(a.tobytes(), w, h, a.shape[1] * 4,
                  QImage.Format.Format_RGB32).copy()


def _blur(img: QImage, radio: int) -> QImage:
    """Desenfoque barato: encoger y volver a ampliar suavizado (en Python pixel
    a pixel no vale). El radio va en pixeles de la imagen decodificada."""
    w, h = img.width(), img.height()
    f = 1 + radio
    pw, ph = max(1, w // f), max(1, h // f)
    if (pw, ph) == (w, h):
        return img
    peq = img.scaled(pw, ph, Qt.AspectRatioMode.IgnoreAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    return peq.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation)


def crop_canvas(img: QImage, crop, pad: str | None) -> QImage:
    """Recorta, o amplia el lienzo si el encuadre se sale de la imagen.

    Lo que cae fuera queda del color 'pad' (None = transparente).
    """
    r = QRect(*crop)
    todo = QRect(0, 0, img.width(), img.height())
    if r.isEmpty():
        return img
    if todo.contains(r):
        return img.copy(r)
    fondo = QColor(pad) if pad else QColor(0, 0, 0, 0)
    opaco = fondo.alpha() == 255 and not img.hasAlphaChannel()
    out = QImage(r.size(), QImage.Format.Format_RGB32 if opaco
                 else QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(fondo)
    dentro = r.intersected(todo)
    if not dentro.isEmpty():
        p = QPainter(out)
        p.drawImage(dentro.topLeft() - r.topLeft(), img.copy(dentro))
        p.end()
    return out


def apply_edit(img: QImage, edit: dict | None) -> QImage:
    if img.isNull() or is_empty_edit(edit):
        return img
    src_w, src_h = img.width(), img.height()
    angulo = edit_angle(edit)
    if angulo:
        img = rotate_free(img, angulo)
    crop = edit.get("crop")
    if crop:
        img = crop_canvas(img, crop, edit.get("pad"))
    rot = edit.get("rot", 0) % 360
    if rot:
        img = img.transformed(QTransform().rotate(rot),
                              Qt.TransformationMode.SmoothTransformation)
    if edit.get("flip_h") or edit.get("flip_v"):
        img = img.transformed(
            QTransform().scale(-1 if edit.get("flip_h") else 1,
                               -1 if edit.get("flip_v") else 1),
            Qt.TransformationMode.SmoothTransformation)
    # gris, brillo y contraste trabajan sin transparencia: se aparta y se
    # devuelve despues, o las esquinas de una imagen girada saldrian negras
    alfa = None
    color = (edit.get("hue") or edit.get("sat") or edit.get("light")) and np
    if ((edit.get("gray") or edit.get("bright") or edit.get("contrast") or color)
            and img.hasAlphaChannel()):
        alfa = img.convertToFormat(QImage.Format.Format_Alpha8)
    if edit.get("gray"):
        img = img.convertToFormat(QImage.Format.Format_Grayscale8) \
                 .convertToFormat(QImage.Format.Format_RGB32)
    if edit.get("bright") or edit.get("contrast"):
        img = _brightness_contrast(img, edit.get("bright", 0),
                                   edit.get("contrast", 0))
    if color:
        img = _hsl_adjust(img, edit.get("hue", 0), edit.get("sat", 0),
                          edit.get("light", 0))
    if alfa is not None:
        img = img.convertToFormat(QImage.Format.Format_ARGB32)
        img.setAlphaChannel(alfa)
    if edit.get("blur"):
        img = _blur(img, int(edit["blur"]))
    rs = edit.get("resize")
    if rs and rs[0] > 0 and rs[1] > 0 and (img.width(), img.height()) != tuple(rs):
        img = img.scaled(rs[0], rs[1], Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    # los dibujos van al final: asi un rotulador rojo sigue rojo en blanco y negro
    return draw_annotations(img, edit, src_w, src_h)


def scaled_edit(edit: dict | None, k: float) -> dict | None:
    """La misma receta para una imagen decodificada a escala k.

    Sin esto, decodificar reducido dejaria el recorte en coordenadas del
    original y cortaria por donde no es.
    """
    if is_empty_edit(edit) or k == 1.0:
        return edit
    e = dict(edit)
    if e.get("crop"):
        x, y, w, h = e["crop"]
        e["crop"] = [int(x * k), int(y * k), max(1, int(w * k)), max(1, int(h * k))]
    if e.get("blur"):                     # el desenfoque encoge con la imagen
        e["blur"] = int(round(e["blur"] * k))
    if e.get("draw"):                     # los dibujos encogen con la imagen
        e["draw"] = [dict(f, puntos=[[x * k, y * k] for x, y in f.get("puntos", [])],
                          grosor=max(0.1, f.get("grosor", 4) * k))
                     for f in e["draw"]]
    return e


def edited_size(edit: dict | None, w: int, h: int) -> tuple[int, int]:
    """Tamano final sin llegar a decodificar la imagen."""
    if is_empty_edit(edit):
        return w, h
    crop = edit.get("crop")
    if crop:
        w, h = crop[2], crop[3]
    else:
        w, h = straightened_size(edit, w, h)
    if edit.get("rot", 0) % 360 in (90, 270):
        w, h = h, w
    rs = edit.get("resize")
    if rs and rs[0] > 0 and rs[1] > 0:
        w, h = rs[0], rs[1]
    return w, h


def display_to_source_rect(rect, edit: dict | None, src_w: int, src_h: int):
    """Pasa un rectangulo dibujado sobre lo que se ve a coordenadas del original.

    Deshace, en orden inverso, el redimensionado, los volteos y la rotacion,
    y por ultimo suma el origen del recorte que ya hubiera. Con giro libre, el
    resultado queda en coordenadas del lienzo enderezado, que es donde recorta.
    """
    edit = edit or empty_edit()
    crop = edit.get("crop")
    cx, cy, cw, ch = crop if crop else (0, 0, *straightened_size(edit, src_w, src_h))
    rot = edit.get("rot", 0) % 360
    W, H = (ch, cw) if rot in (90, 270) else (cw, ch)
    x, y, w, h = (float(v) for v in rect)

    rs = edit.get("resize")
    if rs and rs[0] > 0 and rs[1] > 0:
        kx, ky = W / rs[0], H / rs[1]
        x, y, w, h = x * kx, y * ky, w * kx, h * ky
    if edit.get("flip_h"):
        x = W - x - w
    if edit.get("flip_v"):
        y = H - y - h
    if rot == 90:
        u, v, rw, rh = y, ch - x - w, h, w
    elif rot == 180:
        u, v, rw, rh = cw - x - w, ch - y - h, w, h
    elif rot == 270:
        u, v, rw, rh = cw - y - h, x, h, w
    else:
        u, v, rw, rh = x, y, w, h
    return [int(round(cx + u)), int(round(cy + v)),
            max(1, int(round(rw))), max(1, int(round(rh)))]


def suggested_export_name(path: str) -> str:
    base, ext = os.path.splitext(path)
    return base + "_editada" + ext


def unique_path(path: str) -> str:
    """Nunca se pisa un archivo que ya existe: se numera."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists("%s (%d)%s" % (base, n, ext)):
        n += 1
    return "%s (%d)%s" % (base, n, ext)


def export_edited(path: str, edit: dict | None, destino: str):
    """Escribe una copia con la receta aplicada, a resolucion completa."""
    try:
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        img = apply_edit(reader.read(), edit)
        if img.isNull():
            return False, "could not read the image"
        ext = os.path.splitext(destino)[1].lower().lstrip(".")
        if ext.encode() not in QImageWriter.supportedImageFormats():
            destino = os.path.splitext(destino)[0] + ".png"   # formato de reserva
            ext = "png"
        if img.hasAlphaChannel() and ext not in ("png", "webp", "tif", "tiff"):
            # un formato sin transparencia pintaria de negro las esquinas que
            # deja un giro libre: mejor sobre blanco, como en papel
            fondo = QImage(img.size(), QImage.Format.Format_RGB32)
            fondo.fill(QColor("white"))
            p = QPainter(fondo)
            p.drawImage(0, 0, img)
            p.end()
            img = fondo
        writer = QImageWriter(destino, ext.encode())
        if ext in ("jpg", "jpeg", "webp"):
            writer.setQuality(95)
        if not writer.write(img):
            return False, writer.errorString()
        return True, destino
    except Exception as e:
        return False, str(e)


# --------------------------------------------------------------------------- #
#  Notas y comentarios a un documento: PDF con miniaturas, hoja de calculo
#  (CSV) o Word (.docx). El .docx se escribe a mano, sin dependencias: es un
#  zip con unos pocos XML.
# --------------------------------------------------------------------------- #
NOTES_THUMB = 200                    # lado de las miniaturas del documento, en px


def notes_rows(paths: list[str], notes: dict) -> list[dict]:
    """Los archivos con nota o comentario, en el orden dado."""
    filas = []
    for p in paths:
        n = notes.get(p)
        if n:
            filas.append({"path": p, "name": os.path.basename(p),
                          "folder": os.path.basename(os.path.dirname(p)),
                          "grade": n.get("grade"), "comment": n.get("comment", "")})
    return filas


def notes_summary(filas: list[dict]) -> str:
    notas = [f["grade"] for f in filas if f["grade"] is not None]
    texto = "%d file%s" % (len(filas), "" if len(filas) == 1 else "s")
    if notas:
        texto += "  ·  %d graded  ·  average %s" % (
            len(notas), format_grade(round(sum(notas) / len(notas), 2)))
    return texto


def report_thumb(path: str, edit: dict | None, lado: int = NOTES_THUMB) -> QImage:
    """La miniatura de un archivo para el documento, con sus ediciones.

    Sale de la cache si ya esta (asi tambien los videos); si no, se decodifica
    reducida. Siempre sobre blanco: las esquinas que deja un giro libre no
    deben salir negras en el PDF.
    """
    cache = thumb_cache_file(path, edit_signature(edit))
    img = QImage(str(cache)) if cache.exists() else QImage()
    if img.isNull() and not is_video(path):
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        tam = reader.size()
        k = 1.0
        if tam.isValid() and max(tam.width(), tam.height()) > 2 * lado:
            menor = tam.scaled(QSize(2 * lado, 2 * lado), Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(menor)
            k = menor.width() / tam.width()
        img = apply_edit(reader.read(), scaled_edit(edit, k))
    if img.isNull():
        # un video aun sin miniatura, o un archivo que ya no esta: un hueco gris
        img = QImage(lado, lado * 3 // 4, QImage.Format.Format_RGB32)
        img.fill(QColor("#9a9ca1"))
        if is_video(path):
            pt = QPainter(img)
            pt.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pt.setPen(Qt.PenStyle.NoPen)
            pt.setBrush(QColor("white"))
            c = QPointF(img.width() / 2, img.height() / 2)
            pt.drawPolygon([c + QPointF(-12, -16), c + QPointF(-12, 16), c + QPointF(16, 0)])
            pt.end()
    if img.width() > lado or img.height() > lado:
        img = img.scaled(lado, lado, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    fondo = QImage(img.size(), QImage.Format.Format_RGB32)
    fondo.fill(QColor("white"))
    pt = QPainter(fondo)
    pt.drawImage(0, 0, img)
    pt.end()
    return fondo


def write_notes_csv(filas: list[dict], destino: str):
    """Para Excel o Numbers. Con coma decimal (espanol) el separador es ';',
    que es lo que esa hoja de calculo espera; si no, ','."""
    coma = QLocale().decimalPoint() == ","
    with open(destino, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";" if coma else ",")
        w.writerow(["Folder", "File", "Grade", "Comment", "Path"])
        for r in filas:
            g = "" if r["grade"] is None else format_grade(r["grade"])
            w.writerow([r["folder"], r["name"], g.replace(".", ",") if coma else g,
                        r["comment"], r["path"]])


def notes_html(filas: list[dict], titulo: str, subtitulo: str, thumbs: list[QImage]) -> str:
    """El documento en el HTML que entiende QTextDocument, para el PDF."""
    def celda_nota(g):
        if g is None:
            return "<td align='center' style='color:#999999'>\u2014</td>"
        return ("<td align='center' bgcolor='%s' style='color:white; font-weight:bold; "
                "font-size:13pt'>%s</td>" % (grade_color(g), format_grade(g)))
    filas_html = []
    for i, (r, img) in enumerate(zip(filas, thumbs)):
        k = min(1.0, 110 / max(img.width(), img.height(), 1))
        filas_html.append(
            "<tr><td width='120' align='center'><img src='thumb:%d' width='%d' height='%d'></td>"
            "<td width='150'><b>%s</b><br><span style='color:#777777'>%s</span></td>%s"
            "<td>%s</td></tr>"
            % (i, img.width() * k, img.height() * k, html.escape(r["name"]),
               html.escape(r["folder"]), celda_nota(r["grade"]),
               html.escape(r["comment"]).replace("\n", "<br>")))
    return ("<h2 style='margin-bottom:0'>%s</h2><p style='color:#555555'>%s</p>"
            "<table width='100%%' cellspacing='0' cellpadding='6' border='1' "
            "style='border-color:#cccccc; border-collapse:collapse'>"
            "<thead><tr style='background:#eeeeee'><th>&nbsp;</th><th align='left'>File</th>"
            "<th width='60'>Grade</th><th align='left'>Comment</th></tr></thead>%s</table>"
            % (html.escape(titulo), html.escape(subtitulo), "".join(filas_html)))


def write_notes_pdf(filas: list[dict], destino: str, titulo: str, subtitulo: str,
                    thumbs: list[QImage]):
    writer = QPdfWriter(destino)
    writer.setTitle(titulo)
    writer.setCreator(APP_NAME)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                                     QPageLayout.Orientation.Portrait,
                                     QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
    doc = QTextDocument()           # print_ ya deja sus 2 cm de margen y el numero de pagina
    f = QFont()
    f.setPointSize(10)
    doc.setDefaultFont(f)
    for i, img in enumerate(thumbs):
        doc.addResource(int(QTextDocument.ResourceType.ImageResource),
                        QUrl("thumb:%d" % i), img)
    doc.setHtml(notes_html(filas, titulo, subtitulo, thumbs))
    doc.print_(writer)


def _png_bytes(img: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def write_notes_docx(filas: list[dict], destino: str, titulo: str, subtitulo: str,
                     thumbs: list[QImage]):
    """Un .docx minimo: titulo, una linea de resumen y una tabla con la
    miniatura, el archivo, la nota (en su color) y el comentario."""
    def x(t):
        return html.escape(t, quote=False)

    def parrafo(texto, negrita=False, tam=None, color=None, centro=False, relleno=None):
        props = '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>'
        if negrita:
            props += "<w:b/>"
        if color:
            props += '<w:color w:val="%s"/>' % color
        if tam:
            props += '<w:sz w:val="%d"/>' % tam
        trozos = []
        for n, linea in enumerate(texto.split("\n")):
            if n:
                trozos.append("<w:r><w:br/></w:r>")
            trozos.append('<w:r><w:rPr>%s</w:rPr><w:t xml:space="preserve">%s</w:t></w:r>'
                          % (props, x(linea)))
        ppr = '<w:pPr><w:spacing w:after="0"/>%s</w:pPr>' % ('<w:jc w:val="center"/>' if centro else "")
        return "<w:p>%s%s</w:p>" % (ppr, "".join(trozos))

    def celda(ancho, contenido, relleno=None, centro_v=True):
        tcpr = '<w:tcW w:w="%d" w:type="dxa"/>' % ancho
        if relleno:
            tcpr += '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % relleno
        if centro_v:
            tcpr += '<w:vAlign w:val="center"/>'
        return "<w:tc><w:tcPr>%s</w:tcPr>%s</w:tc>" % (tcpr, contenido)

    def imagen(n, img):
        emu_px = 9525                                   # 1 px a 96 ppp
        k = min(1.0, 110 / max(img.width(), img.height(), 1))
        cx, cy = int(img.width() * k * emu_px), int(img.height() * k * emu_px)
        return (
            '<w:p><w:pPr><w:spacing w:after="0"/><w:jc w:val="center"/></w:pPr><w:r><w:drawing>'
            '<wp:inline distT="0" distB="0" distL="0" distR="0">'
            '<wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="Picture %d"/>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic><pic:nvPicPr><pic:cNvPr id="%d" name="image%d.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            '<pic:blipFill><a:blip r:embed="rIdImg%d"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
            '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
            % (cx, cy, n, n, n, n, n, cx, cy))

    anchos = (1900, 2300, 1000, 4438)                  # en veinteavos de punto: 17 cm
    cab = "".join(celda(a, parrafo(t, negrita=True), relleno="EEEEEE")
                  for a, t in zip(anchos, ("", "File", "Grade", "Comment")))
    filas_xml = ['<w:tr><w:trPr><w:tblHeader/></w:trPr>%s</w:tr>' % cab]
    for n, (r, img) in enumerate(zip(filas, thumbs), 1):
        g = r["grade"]
        nota = (celda(anchos[2], parrafo("\u2014", color="999999", centro=True)) if g is None
                else celda(anchos[2], parrafo(format_grade(g), negrita=True, tam=26,
                                              color="FFFFFF", centro=True),
                           relleno=grade_color(g).lstrip("#").upper()))
        filas_xml.append(
            '<w:tr><w:trPr><w:cantSplit/></w:trPr>%s%s%s%s</w:tr>'
            % (celda(anchos[0], imagen(n, img)),
               celda(anchos[1], parrafo(r["name"], negrita=True) + parrafo(r["folder"], color="777777")),
               nota, celda(anchos[3], parrafo(r["comment"]), centro_v=False)))
    borde = '<w:%s w:val="single" w:sz="4" w:space="0" w:color="BBBBBB"/>'
    # el orden de los hijos de tblPr lo fija el esquema, y Word lo exige
    tabla = ('<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/>'
             '<w:tblBorders>%s</w:tblBorders><w:tblLayout w:type="fixed"/>'
             '<w:tblCellMar><w:top w:w="60" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
             '<w:bottom w:w="60" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar>'
             '</w:tblPr><w:tblGrid>%s</w:tblGrid>%s</w:tbl>'
             % (sum(anchos), "".join(borde % b for b in ("top", "left", "bottom", "right",
                                                          "insideH", "insideV")),
                "".join('<w:gridCol w:w="%d"/>' % a for a in anchos), "".join(filas_xml)))
    cuerpo = (parrafo(titulo, negrita=True, tam=36) + parrafo(subtitulo, color="555555")
              + "<w:p/>" + tabla +
              '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="850" w:right="850" '
              'w:bottom="850" w:left="850" w:header="425" w:footer="425" w:gutter="0"/></w:sectPr>')
    documento = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<w:body>%s</w:body></w:document>' % cuerpo)
    tipos = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/word/document.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/docProps/core.xml" '
        'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
    raiz = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/'
        'relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s'
            '</Relationships>' % "".join(
                '<Relationship Id="rIdImg%d" Type="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships/image" Target="media/image%d.png"/>' % (n, n)
                for n in range(1, len(filas) + 1)))
    ahora = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
            'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>%s</dc:title><dc:creator>%s</dc:creator>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created>'
            '</cp:coreProperties>' % (x(titulo), APP_NAME, ahora))
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", tipos)
        z.writestr("_rels/.rels", raiz)
        z.writestr("word/document.xml", documento)
        z.writestr("word/_rels/document.xml.rels", rels)
        z.writestr("docProps/core.xml", core)
        for n, img in enumerate(thumbs, 1):
            z.writestr("word/media/image%d.png" % n, _png_bytes(img))


# --------------------------------------------------------------------------- #
#  Una seleccion de imagenes a PDF: una por pagina, con la edicion aplicada y,
#  si se pide, el nombre, la nota y el comentario debajo.
# --------------------------------------------------------------------------- #
PDF_IMG_MAX = 2400                   # lado mayor de la imagen en el PDF, en px


def pdf_page_image(path: str, edit: dict | None, lado: int = PDF_IMG_MAX) -> QImage:
    """La imagen de una pagina: con sus ediciones, reducida si es enorme y
    siempre sobre blanco (un giro libre deja esquinas transparentes)."""
    img = QImage()
    if not is_video(path):
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        tam = reader.size()
        k = 1.0
        if tam.isValid() and max(tam.width(), tam.height()) > lado:
            menor = tam.scaled(QSize(lado, lado), Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(menor)
            k = menor.width() / tam.width()
        img = apply_edit(reader.read(), scaled_edit(edit, k))
        if not img.isNull() and max(img.width(), img.height()) > lado:
            img = img.scaled(lado, lado, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    if img.isNull():
        return report_thumb(path, edit, lado // 2)      # un video, o un archivo que no esta
    fondo = QImage(img.size(), QImage.Format.Format_RGB32)
    fondo.fill(QColor("white"))
    pt = QPainter(fondo)
    pt.drawImage(0, 0, img)
    pt.end()
    return fondo


BEFORE_AFTER_LABELS = ("Original", "Edited")
OLD_BEFORE_AFTER_LABELS = ["Original", "Corrected"]      # los de la 1.11.0


def before_after_image(antes: QImage, despues: QImage, rotulos=BEFORE_AFTER_LABELS) -> QImage:
    """La original y la editada en una sola imagen, cada una con su rotulo.
    Lado a lado o una encima de otra: lo que las deje mas grandes en un A4."""
    def lado_a_lado():
        h = max(antes.height(), despues.height())
        return [antes.scaledToHeight(h, Qt.TransformationMode.SmoothTransformation),
                despues.scaledToHeight(h, Qt.TransformationMode.SmoothTransformation)]

    def apiladas():
        w = max(antes.width(), despues.width())
        return [antes.scaledToWidth(w, Qt.TransformationMode.SmoothTransformation),
                despues.scaledToWidth(w, Qt.TransformationMode.SmoothTransformation)]

    def aprovecha(imgs, horizontal):
        hueco = int(max(i.width() for i in imgs + [antes]) * 0.03)
        if horizontal:
            W, H = sum(i.width() for i in imgs) + hueco, imgs[0].height()
        else:
            W, H = imgs[0].width(), sum(i.height() for i in imgs) + hueco
        pag = (297, 210) if W >= H else (210, 297)       # la pagina gira si hace falta
        return min(pag[0] / W, pag[1] / H), hueco

    a, b = lado_a_lado(), apiladas()
    (ka, hueco_a), (kb, hueco_b) = aprovecha(a, True), aprovecha(b, False)
    horizontal = ka >= kb
    imgs, hueco = (a, hueco_a) if horizontal else (b, hueco_b)
    ref = imgs[0].height() if horizontal else imgs[0].width()
    rotulo = max(18, int(ref * 0.05))                    # alto de la banda del rotulo
    if horizontal:
        W, H = imgs[0].width() + imgs[1].width() + hueco, imgs[0].height() + rotulo
        sitios = [QPoint(0, rotulo), QPoint(imgs[0].width() + hueco, rotulo)]
    else:
        W = imgs[0].width()
        H = imgs[0].height() + imgs[1].height() + hueco + 2 * rotulo
        sitios = [QPoint(0, rotulo), QPoint(0, imgs[0].height() + hueco + 2 * rotulo)]
    out = QImage(W, H, QImage.Format.Format_RGB32)
    out.fill(QColor("white"))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    fuente = QFont()
    fuente.setPixelSize(max(10, int(rotulo * 0.62)))
    fuente.setBold(True)
    p.setFont(fuente)
    for img, sitio, texto, color in zip(imgs, sitios, rotulos, ("#555555", "#16a34a")):
        p.drawImage(sitio, img)
        p.setPen(QColor(color))
        sangria = int(rotulo * 0.25)
        p.drawText(QRect(sitio.x() + sangria, sitio.y() - rotulo, img.width() - sangria, rotulo),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), texto)
    p.end()
    return out


def write_selection_pdf(items: list[dict], destino: str, titulo: str, *,
                        show_name: bool = True, show_grade: bool = True,
                        show_comment: bool = True, images=None,
                        before_after: bool = False, labels=BEFORE_AFTER_LABELS):
    """items: {path, name, grade, comment}. 'images' da la imagen de cada uno
    (por defecto, la editada); asi las pruebas no dependen de disco. Un hueco
    (None) en 'images' es la imagen editada de ese archivo."""
    writer = QPdfWriter(destino)
    writer.setTitle(titulo)
    writer.setCreator(APP_NAME)
    writer.setResolution(300)
    margen_mm = 12
    painter = None
    for n, it in enumerate(items):
        img = images[n] if images and images[n] is not None else \
            pdf_page_image(it["path"], it.get("edit"))
        if before_after and not is_empty_edit(it.get("edit")) and not is_video(it["path"]):
            # la original al lado, para que el alumno vea el cambio
            img = before_after_image(pdf_page_image(it["path"], None), img, labels)
        horizontal = img.width() > img.height() * 1.15
        writer.setPageLayout(QPageLayout(
            QPageSize(QPageSize.PageSizeId.A4),
            QPageLayout.Orientation.Landscape if horizontal else QPageLayout.Orientation.Portrait,
            QMarginsF(margen_mm, margen_mm, margen_mm, margen_mm), QPageLayout.Unit.Millimeter))
        if painter is None:
            painter = QPainter(writer)
        else:
            writer.newPage()
        area = QRect(0, 0, painter.device().width(), painter.device().height())
        pie = painter.fontMetrics().height()                 # hueco del numero de pagina
        nota = it.get("grade") if show_grade else None
        comentario = (it.get("comment") or "").strip() if show_comment else ""
        nombre = (it.get("name") or "") if show_name else ""
        # --- el pie de la imagen: nombre y nota en una linea, comentario debajo
        f_nombre, f_texto = QFont(), QFont()
        f_nombre.setPointSizeF(12)
        f_nombre.setBold(True)
        f_texto.setPointSizeF(11)
        painter.setFont(f_nombre)
        alto_nombre = painter.fontMetrics().height() * 1.6
        painter.setFont(f_texto)
        flags = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
                    | Qt.TextFlag.TextWordWrap)
        alto_coment = 0
        if comentario:
            alto_coment = painter.boundingRect(
                QRect(0, 0, area.width(), 10 ** 5), flags, comentario).height()
        alto_linea = int(alto_nombre) if (nombre or nota is not None) else 0
        tope = int(area.height() * 0.35)
        alto_pie = min(tope, alto_linea + (alto_coment + 20 if comentario else 0))
        hueco = int(painter.fontMetrics().height() * 0.8) if alto_pie else 0
        caja = QRect(area.left(), area.top(), area.width(),
                     area.height() - alto_pie - hueco - pie - 20)
        # --- la imagen, centrada en el resto de la pagina
        escala = min(caja.width() / img.width(), caja.height() / img.height())
        w, h = int(img.width() * escala), int(img.height() * escala)
        x0 = caja.left() + (caja.width() - w) // 2
        y0 = caja.top() + (caja.height() - h) // 2 if not alto_pie else caja.top()
        painter.drawImage(QRect(x0, y0, w, h), img)
        # --- el pie
        y = y0 + h + hueco
        if alto_pie:
            x = area.left()
            if nota is not None:
                etiqueta = format_grade(nota)
                painter.setFont(f_nombre)
                ancho = painter.fontMetrics().horizontalAdvance(etiqueta) + 40
                badge = QRect(x, y, ancho, int(alto_nombre))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(grade_color(nota)))
                painter.drawRoundedRect(badge, 12, 12)
                painter.setPen(QColor("white"))
                painter.drawText(badge, int(Qt.AlignmentFlag.AlignCenter), etiqueta)
                x += ancho + 30
            if nombre:
                painter.setFont(f_nombre)
                painter.setPen(QColor("#222222"))
                painter.drawText(QRect(x, y, area.right() - x, int(alto_nombre)),
                                 int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                                 painter.fontMetrics().elidedText(
                                     nombre, Qt.TextElideMode.ElideMiddle, area.right() - x))
            if comentario:
                painter.setFont(f_texto)
                painter.setPen(QColor("#333333"))
                linea = painter.fontMetrics().lineSpacing()
                libre = max(linea, (alto_pie - alto_linea - 20) // linea * linea)
                painter.drawText(QRect(area.left(), y + alto_linea + 20, area.width(), libre),
                                 flags, comentario)           # sin media linea cortada
        # --- numero de pagina
        f_pie = QFont()
        f_pie.setPointSizeF(8)
        painter.setFont(f_pie)
        painter.setPen(QColor("#888888"))
        painter.drawText(QRect(area.left(), area.bottom() - pie, area.width(), pie),
                         int(Qt.AlignmentFlag.AlignCenter), "%d / %d" % (n + 1, len(items)))
    if painter is not None:
        painter.end()


# --------------------------------------------------------------------------- #
#  Anotaciones de un video en un PDF: una pagina por fotograma comentado o
#  dibujado, con el dibujo encima y el comentario debajo, con su marca de tiempo
# --------------------------------------------------------------------------- #
class FrameGrabber(QObject):
    """Saca fotogramas concretos de un video, uno tras otro, con su propio
    reproductor (el del visor sigue donde estaba). grab() espera dentro de un
    bucle de eventos, asi que la ventana no se congela. El salto a un
    fotograma sigue el mismo truco que el visor: al primer cuarto del
    fotograma y, si cae en otro, reintentar un poco antes o despues.

    Un ms negativo (LAST) pide el ultimo fotograma, que no se sabe hasta abrir
    el video. Tras grab(), times_ms dice el ms de cada uno y frame_us cuanto
    dura un fotograma."""
    FRAME_TIMEOUT_MS = 4000
    LAST = -1

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self.path = path
        self._loop = QEventLoop(self)
        self._player = QMediaPlayer(self)
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)
        self._player.mediaStatusChanged.connect(self._on_status)
        self._player.errorOccurred.connect(lambda *_: self._finish())
        self._sink.videoFrameChanged.connect(self._on_frame)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.FRAME_TIMEOUT_MS)
        self._timer.timeout.connect(self._on_timeout)
        self._frame_us = 40000.0
        self._queue: list[int] = []
        self._images: list[QImage] = []
        self.times_ms: list[int] = []
        self._want_us = None
        self._tries = 0
        self._last = QImage()                # el ultimo fotograma que llego
        self._progress = None
        self._started = False
        self._fps_known = False

    def grab(self, mss: list[int], progress=None) -> list[QImage]:
        """Un QImage por cada ms (nulo si no se pudo). progress(i, n) -> False cancela."""
        self._queue = list(mss)
        self._images = []
        self.times_ms = []
        self._progress = progress
        if not self._queue:
            return []
        qt_call(self._player, "setSource", ("QUrl", QUrl.fromLocalFile(self.path)))
        self._timer.start()                  # tambien vale para que abra el archivo
        self._loop.exec()
        self._timer.stop()
        qt_call(self._player, "stop")
        qt_call(self._player, "setSource", ("QUrl", QUrl()))       # suelta el archivo: en Windows lo bloquea
        self._images += [QImage()] * (len(mss) - len(self._images))
        self.times_ms += [max(0, int(m)) for m in mss[len(self.times_ms):]]
        return self._images

    @property
    def frame_us(self) -> float:
        return self._frame_us

    def _on_status(self, estado):
        if estado == QMediaPlayer.MediaStatus.LoadedMedia and not self._started:
            self._started = True
            try:
                fps = float(self._player.metaData().value(QMediaMetaData.Key.VideoFrameRate))
            except (TypeError, ValueError):
                fps = 0.0
            self._fps_known = fps > 0
            if fps > 0:
                self._frame_us = 1_000_000 / fps
            qt_call(self._player, "pause")
            self._next()
        elif estado == QMediaPlayer.MediaStatus.InvalidMedia:
            self._finish()

    def _next(self):
        if len(self._images) >= len(self._queue):
            self._finish()
            return
        ms = self._queue[len(self._images)]
        if ms < 0:                           # el ultimo: su principio, no el final del video
            ms = max(0.0, (self._player.duration() * 1000 - self._frame_us) / 1000)
            ms = round(ms * 1000 / self._frame_us) * self._frame_us / 1000
        self._want_us = ms * 1000.0
        self.times_ms.append(int(round(ms)))
        self._tries = 0
        self._last = QImage()
        self._timer.start()
        qt_call(self._player, "setPosition", ("qint64", (int(round((self._want_us + self._frame_us / 4) / 1000)))))

    def _on_frame(self, frame):
        if self._want_us is None or not frame.isValid() or frame.startTime() < 0:
            return
        inicio = frame.startTime()
        if not self._fps_known and frame.endTime() > inicio:
            self._frame_us = frame.endTime() - inicio
        error = inicio - self._want_us
        if abs(error) > self._frame_us * 0.3 and self._tries < 3:
            self._tries += 1
            destino = self._want_us + (1000 if error > 0 else self._frame_us * 0.6)
            self._last = frame.toImage()
            qt_call(self._player, "setPosition", ("qint64", (int(math.ceil(destino / 1000)))))
            return
        self._accept(frame.toImage())

    def _on_timeout(self):
        if self._want_us is None:            # aun abriendo el archivo
            self._finish()
        else:
            self._accept(self._last)          # el mas cercano que llego, o nada

    def _accept(self, img: QImage):
        self._want_us = None
        self._images.append(img)
        if self._progress is not None and self._progress(len(self._images), len(self._queue)) is False:
            self._finish()
            return
        QTimer.singleShot(0, self._next)

    def _finish(self):
        self._want_us = None
        if self._loop.isRunning():
            self._loop.quit()


# --------------------------------------------------------------------------- #
#  Exportar un video con sus anotaciones
#
#  Un reproductor sin sonido recorre el video a toda velocidad; a cada
#  fotograma se le pinta encima la anotacion que le toca (review_shown) y se
#  le pasa a un QMediaRecorder, que lo codifica en H.264 dentro de un MP4. El
#  sonido se decodifica aparte y se le pasa tal cual. Todo con lo que trae Qt:
#  la version portable no puede contar con un ffmpeg instalado.
# --------------------------------------------------------------------------- #
class AnnotatedVideoWriter(QObject):
    """Escribe en 'destino' una copia de 'path' con las anotaciones de 'lista'
    encima, cada una mientras aguanta. run() espera dentro de un bucle de
    eventos (la ventana sigue viva) y devuelve (bien, por que no)."""
    progressed = Signal(int, int)           # ms hechos, ms totales
    finished = Signal(bool, str)

    QUEUE = 8                               # fotogramas pintados que esperan al codificador
    AUDIO_QUEUE = 64
    STALL_MS = 20000                        # sin avanzar este tiempo, se da por colgado
    RATE = 8.0

    def __init__(self, path: str, lista: list[dict], destino: str, parent=None,
                 captions: bool = True, audio: bool = True):
        super().__init__(parent)
        self.path, self.destino = path, destino
        self.lista = sorted((dict(a) for a in lista), key=lambda a: a["ms"])
        self.captions, self.audio = captions, audio
        self.frames = 0                     # fotogramas escritos
        self.has_audio = False
        self._vq: deque = deque()
        self._aq: deque = deque()
        self._started = self._loaded = self._ended = False
        self._v_eos = self._v_done = False
        self._a_eos = self._a_done = True   # sin sonido, ya esta
        self._cancelled = False
        self._result = None
        self._frame_ms = 40.0
        self._total_ms = 0
        self._loop = QEventLoop(self)
        self._on_progress = None
        self._player = QMediaPlayer(self)
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)       # sin salida de sonido: tan rapido como pueda
        self._player.mediaStatusChanged.connect(self._on_status)
        self._player.errorOccurred.connect(lambda _e, texto: self._fail(texto or "cannot read the video"))
        self._sink.videoFrameChanged.connect(self._on_frame)
        self._session = QMediaCaptureSession(self)
        self._vin = QVideoFrameInput(self)
        self._session.setVideoFrameInput(self._vin)
        self._vin.readyToSendVideoFrame.connect(self._pump_video)
        self._rec = QMediaRecorder(self)
        self._session.setRecorder(self._rec)
        self._rec.recorderStateChanged.connect(self._on_recorder_state)
        self._rec.errorOccurred.connect(lambda _e, texto: self._fail(texto or "the video encoder failed"))
        self._ain = None
        self._dec = None
        self._watch = QTimer(self)
        self._watch.setSingleShot(True)
        self._watch.setInterval(self.STALL_MS)
        self._watch.timeout.connect(lambda: self._fail("the video encoder stopped responding"))

    # --- lo que se usa desde fuera ---------------------------------------------
    def run(self, progress=None) -> tuple[bool, str]:
        """progress(ms, total) -> False cancela."""
        self._on_progress = progress
        self.start()
        if self._result is None:
            self._loop.exec()
        return self._result or (False, "cancelled")

    def start(self):
        try:
            if os.path.exists(self.destino):
                os.remove(self.destino)
        except OSError as e:
            self._fail(str(e))
            return
        self._watch.start()
        qt_call(self._player, "setSource", ("QUrl", QUrl.fromLocalFile(self.path)))

    def cancel(self):
        if self._result is None:
            self._cancelled = True
            self._finish(False, "cancelled")

    # --- por dentro ---------------------------------------------------------------
    def _on_status(self, estado):
        S = QMediaPlayer.MediaStatus
        if estado in (S.LoadedMedia, S.BufferedMedia) and not self._loaded:
            self._loaded = True
            self._configure()
            qt_call(self._player, "setPlaybackRate", ("qreal", float(self.RATE)))
            qt_call(self._player, "play")
        elif estado == S.EndOfMedia and self._loaded:
            if not self._started:
                self._fail("the video has no frames")
                return
            self._v_eos = True
            self._pump_video()
        elif estado == S.InvalidMedia:
            self._fail("cannot read the video")

    def _configure(self):
        try:
            fps = float(self._player.metaData().value(QMediaMetaData.Key.VideoFrameRate))
        except (TypeError, ValueError):
            fps = 0.0
        if fps > 0:
            self._frame_ms = 1000.0 / fps
        self._total_ms = self._player.duration()
        fmt = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
        modo = QMediaFormat.ConversionMode.Encode
        if QMediaFormat.VideoCodec.H264 in fmt.supportedVideoCodecs(modo):
            fmt.setVideoCodec(QMediaFormat.VideoCodec.H264)
        self.has_audio = bool(self.audio and self._player.audioTracks())
        if self.has_audio:
            if QMediaFormat.AudioCodec.AAC in fmt.supportedAudioCodecs(modo):
                fmt.setAudioCodec(QMediaFormat.AudioCodec.AAC)
            self._ain = QAudioBufferInput(self)
            self._session.setAudioBufferInput(self._ain)
            self._ain.readyToSendAudioBuffer.connect(self._pump_audio)
            self._dec = QAudioDecoder(self)
            self._dec.setSource(QUrl.fromLocalFile(self.path))
            self._dec.bufferReady.connect(self._read_audio)
            self._dec.finished.connect(self._on_audio_end)
            self._dec.error.connect(lambda *_: self._on_audio_end())   # sin sonido, pero con video
            self._a_eos = self._a_done = False
        self._rec.setMediaFormat(fmt)
        self._rec.setQuality(QMediaRecorder.Quality.VeryHighQuality)
        if fps > 0:
            self._rec.setVideoFrameRate(fps)
        self._rec.setOutputLocation(QUrl.fromLocalFile(self.destino))
        self._rec.setAutoStop(True)             # se para solo cuando acaban video y sonido

    def _on_frame(self, frame):
        if self._result is not None or not self._loaded or not frame.isValid() \
                or frame.startTime() < 0:
            return
        img = frame.toImage()
        if img.isNull():
            return
        ms = frame.startTime() / 1000.0
        i = review_shown(self.lista, ms, self._frame_ms, self._total_ms)
        img = review_frame_image(img, self.lista[i] if i is not None else None, self.captions)
        if img.width() % 2 or img.height() % 2:     # H.264 quiere medidas pares
            img = img.copy(0, 0, img.width() - img.width() % 2, img.height() - img.height() % 2)
        nuevo = QVideoFrame(img)
        fin = frame.endTime() if frame.endTime() > frame.startTime() \
            else frame.startTime() + int(self._frame_ms * 1000)
        nuevo.setStartTime(frame.startTime())
        nuevo.setEndTime(fin)
        self._vq.append((nuevo, ms))
        if not self._started:
            self._started = True
            self._rec.setVideoResolution(img.size())
            qt_call(self._rec, "record")
            if self._dec is not None:
                qt_call(self._dec, "start")
        self._pump_video()
        if len(self._vq) > self.QUEUE:
            qt_call(self._player, "pause")                # el codificador va mas despacio: se le espera

    def _pump_video(self):
        if self._result is not None:
            return
        while self._vq:
            if not self._vin.sendVideoFrame(self._vq[0][0]):
                return
            _f, ms = self._vq.popleft()
            self.frames += 1
            self._watch.start()
            self.progressed.emit(int(ms), int(self._total_ms))
            if self._on_progress is not None and \
                    self._on_progress(int(ms), int(self._total_ms)) is False:
                self.cancel()
                return
        if self._v_eos:
            if not self._v_done and self._vin.sendVideoFrame(QVideoFrame()):
                self._v_done = True             # un fotograma vacio: no hay mas
        elif self._started and self._player.playbackState() == \
                QMediaPlayer.PlaybackState.PausedState:
            qt_call(self._player, "play")

    def _read_audio(self):
        while self._dec is not None and self._dec.bufferAvailable() \
                and len(self._aq) < self.AUDIO_QUEUE:
            self._aq.append(self._dec.read())
        self._pump_audio()

    def _on_audio_end(self):
        self._a_eos = True
        self._pump_audio()

    def _pump_audio(self):
        if self._result is not None or self._ain is None:
            return
        while self._aq:
            if not self._ain.sendAudioBuffer(self._aq[0]):
                return
            self._aq.popleft()
            self._watch.start()
        if self._dec is not None and self._dec.bufferAvailable():
            QTimer.singleShot(0, self._read_audio)
        elif self._a_eos and not self._a_done and self._ain.sendAudioBuffer(QAudioBuffer()):
            self._a_done = True

    def _on_recorder_state(self, estado):
        if estado == QMediaRecorder.RecorderState.StoppedState and self._started \
                and self._result is None:
            if self._v_done:
                self._finish(True, "")
            else:
                self._fail("the recording stopped before the end")

    def _fail(self, texto: str):
        if self._result is None:
            self._finish(False, texto)

    def _finish(self, bien: bool, texto: str):
        self._result = (bien, texto)
        self._watch.stop()
        self._vq.clear()
        self._aq.clear()
        if self._dec is not None:
            qt_call(self._dec, "stop")
        qt_call(self._player, "stop")
        qt_call(self._player, "setSource", ("QUrl", QUrl()))          # suelta el archivo: en Windows lo bloquea
        if not bien:
            if self._rec.recorderState() != QMediaRecorder.RecorderState.StoppedState:
                qt_call(self._rec, "stop")
            QTimer.singleShot(300, self._drop_partial)
        self.finished.emit(bien, texto)
        if self._loop.isRunning():
            # un respiro para que el grabador cierre el archivo antes de volver
            QTimer.singleShot(350 if not bien else 0, self._loop.quit)

    def _drop_partial(self):
        try:
            if os.path.exists(self.destino):
                os.remove(self.destino)
        except OSError:
            pass


# --------------------------------------------------------------------------- #
#  Fotogramas en memoria
#
#  QMediaPlayer solo sabe saltar a un milisegundo, y cada salto decodifica
#  desde el fotograma completo anterior: arrastrando la barra de tiempo el
#  video iba a tirones, y hacia atras peor. Aqui un segundo reproductor, sin
#  sonido y a varias veces la velocidad normal, recorre el video y guarda cada
#  fotograma reducido y comprimido (JPEG, unas decenas de KB). Con eso, mover
#  la barra o pasar fotogramas es ensenar una imagen que ya esta en memoria, y
#  el papel cebolla tiene a mano los fotogramas vecinos. El reproductor de
#  verdad solo salta cuando te paras, para dejar el fotograma a su resolucion.
# --------------------------------------------------------------------------- #
PROXY_SIDE = 1024                    # lado mayor de los fotogramas guardados
PROXY_QUALITY = 85
FRAME_CACHE_MB = 400                 # memoria para ellos, por visor
FRAME_CACHE_DELAY_MS = 350           # un video que se pasa de largo no se guarda
FRAME_CACHE_ON = True                # False: sin memoria de fotogramas (pruebas, equipos justos)
FRAME_CACHE_SHARE = 0.4              # parte del hilo grafico que puede gastar guardando
FRAME_CACHE_DECODED = 24             # fotogramas ya descomprimidos a mano


class _ProxySignals(QObject):
    done = Signal(int, int, QByteArray)             # ficha, fotograma, JPEG


class _ProxyTask(QRunnable):
    """Reduce y comprime un fotograma fuera del hilo grafico."""

    def __init__(self, token: int, index: int, img: QImage, signals: _ProxySignals):
        super().__init__()
        self.token, self.index, self.img, self.signals = token, index, img, signals
        self.setAutoDelete(True)

    @Slot()
    def run(self):
        img = self.img
        if max(img.width(), img.height()) > PROXY_SIDE:
            img = img.scaled(PROXY_SIDE, PROXY_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        datos = QByteArray()
        buf = QBuffer(datos)
        buf.open(QBuffer.OpenModeFlag.WriteOnly)
        img.save(buf, "JPG", PROXY_QUALITY)
        buf.close()
        self.signals.done.emit(self.token, self.index, datos)


def frame_runs(indices) -> list[tuple[int, int]]:
    """[1, 2, 3, 7, 8] -> [(1, 3), (7, 8)]: los tramos seguidos."""
    tramos = []
    for i in sorted(indices):
        if tramos and i == tramos[-1][1] + 1:
            tramos[-1] = (tramos[-1][0], i)
        else:
            tramos.append((i, i))
    return tramos


class FrameCache(QObject):
    """Los fotogramas de un video, guardados en memoria segun se van leyendo.

    open() lo arranca (con un pequeno retraso, por si el video solo se pasa de
    largo); focus() le dice por donde se anda, para leer primero lo de cerca y,
    si el video no cabe entero, soltar lo de lejos; hold() lo para mientras el
    visor reproduce. image(i) da el fotograma i, o None si aun no esta."""
    changed = Signal()                      # hay fotogramas nuevos

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path: str | None = None
        self.frame_us = 40000.0
        self.count = 0
        self._token = 0
        self._data: dict[int, QByteArray] = {}
        self._bytes = 0
        self._flying: set[int] = set()      # comprimiendose
        self._tried: set[int] = set()       # pedidos que no existen (fps variable, final)
        self._decoded: OrderedDict[int, QImage] = OrderedDict()
        self._runs = None
        self._focus = 0
        self._hold = False
        self._running = False
        self._loaded = False
        self._choked = False
        self._goal = 0
        self._expect = None
        self._idle = 0
        self._fails = 0
        self._cost = 0.004                  # segundos de hilo grafico por fotograma
        self._player = None
        self._sink = None
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._signals = _ProxySignals()
        self._signals.done.connect(self._on_proxy, Qt.ConnectionType.QueuedConnection)
        self._start = QTimer(self)
        self._start.setSingleShot(True)
        self._start.setInterval(FRAME_CACHE_DELAY_MS)
        self._start.timeout.connect(self._begin)
        self._refocus = QTimer(self)
        self._refocus.setSingleShot(True)
        self._refocus.setInterval(250)
        self._refocus.timeout.connect(self._on_refocus)
        self._notify = QTimer(self)
        self._notify.setSingleShot(True)
        self._notify.setInterval(120)
        self._notify.timeout.connect(self.changed.emit)
        self._watch = QTimer(self)          # un salto que no da fotograma no lo para todo
        self._watch.setSingleShot(True)
        self._watch.setInterval(3000)
        self._watch.timeout.connect(self._on_stalled)

    # --- lo que usa el visor --------------------------------------------------
    def open(self, path: str, frame_us: float, duration_ms: int):
        self.close()
        if not (FRAME_CACHE_ON and HAS_VIDEO) or duration_ms <= 0 or frame_us <= 0:
            return
        self.path = path
        self.frame_us = float(frame_us)
        self.count = max(1, int(round(duration_ms * 1000 / frame_us)))
        self._start.start()

    def close(self):
        """Lo suelta todo, tambien el archivo (en Windows, abierto no se puede mover)."""
        for t in (self._start, self._refocus, self._notify, self._watch):
            t.stop()
        self._token += 1
        self._running = self._loaded = self._choked = False
        if self._player is not None:
            qt_call(self._player, "stop")
            qt_call(self._player, "setSource", ("QUrl", QUrl()))
        vacio = not self._data
        self.path = None
        self.count = 0
        self._data.clear()
        self._decoded.clear()
        self._flying.clear()
        self._tried.clear()
        self._bytes = 0
        self._runs = None
        self._focus = 0
        self._fails = 0
        if not vacio:
            self.changed.emit()

    def has(self, i: int) -> bool:
        return i in self._data

    def image(self, i: int) -> QImage | None:
        img = self._decoded.get(i)
        if img is not None:
            self._decoded.move_to_end(i)
            return img
        datos = self._data.get(i)
        if datos is None:
            return None
        img = QImage.fromData(datos)
        if img.isNull():
            return None
        self._decoded[i] = img
        while len(self._decoded) > FRAME_CACHE_DECODED:
            self._decoded.popitem(last=False)
        return img

    def runs(self) -> list[tuple[int, int]]:
        """Los tramos de fotogramas que ya estan, para pintarlos en la barra."""
        if self._runs is None:
            self._runs = frame_runs(self._data)
        return self._runs

    def complete(self) -> bool:
        return self.count > 0 and len(self._data) + len(self._tried) >= self.count

    def megabytes(self) -> float:
        return self._bytes / (1024 * 1024)

    def focus(self, i: int):
        """Por donde va el visor: lo siguiente que se lea, cerca de aqui."""
        i = max(0, int(i))
        if i == self._focus:
            return
        self._focus = i
        if self.path is not None and not self._hold and not self._refocus.isActive():
            self._refocus.start()

    def hold(self, on: bool):
        """El visor reproduce: se deja de leer, que el video vaya fino."""
        on = bool(on)
        if on == self._hold:
            return
        self._hold = on
        if self.path is None or not self._loaded:
            return
        if on:
            self._watch.stop()
            if self._running:
                qt_call(self._player, "pause")
        elif self._running and not self._choked:
            qt_call(self._player, "play")
            self._watch.start()
        elif not self._running:
            self._plan()

    # --- por dentro ---------------------------------------------------------
    def _ensure_player(self):
        if self._player is not None:
            return
        self._player = QMediaPlayer(self)
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)       # sin salida de sonido: va tan rapido como pueda
        self._sink.videoFrameChanged.connect(self._on_frame)
        self._player.mediaStatusChanged.connect(self._on_status)
        self._player.errorOccurred.connect(self._on_error)

    def _begin(self):
        if self.path is None:
            return
        self._ensure_player()
        self._loaded = False
        qt_call(self._player, "setSource", ("QUrl", QUrl.fromLocalFile(self.path)))
        self._watch.start()

    def _on_status(self, estado):
        if self.path is None:
            return
        S = QMediaPlayer.MediaStatus
        if estado in (S.LoadedMedia, S.BufferedMedia) and not self._loaded:
            self._loaded = True
            self._plan()
        elif estado == S.EndOfMedia and self._running:
            # lo que faltaba hasta el final no existe: que no se vuelva a pedir
            desde = self._expect if self._expect is not None else self._goal
            self._tried.update(i for i in range(max(0, desde), self.count)
                               if i not in self._data and i not in self._flying)
            self._running = False
            QTimer.singleShot(0, self._plan)
        elif estado == S.InvalidMedia:
            self._give_up()

    def _on_error(self, *_):
        self._give_up()

    def _give_up(self):
        self._watch.stop()
        self._running = False
        if self._player is not None:
            qt_call(self._player, "stop")
            qt_call(self._player, "setSource", ("QUrl", QUrl()))
        self._loaded = False
        self.path = None if not self._data else self.path

    def _on_stalled(self):
        """Ni un fotograma en un rato: ese punto se da por perdido y se sigue."""
        if self.path is None or self._hold or self._choked:
            return
        self._fails += 1
        if not self._loaded or self._fails > 3:
            self._give_up()
            return
        self._tried.add(self._goal)
        self._running = False
        self._plan()

    def _window(self) -> tuple[int, int]:
        """El tramo de fotogramas que cabe en memoria, alrededor de donde se esta."""
        medio = self._bytes / len(self._data) if self._data else 150_000
        caben = max(60, int(0.9 * FRAME_CACHE_MB * 1024 * 1024 / max(1.0, medio)))
        if caben >= self.count:
            return 0, self.count - 1
        a = max(0, self._focus - caben // 4)
        b = min(self.count - 1, a + caben - 1)
        return max(0, b - caben + 1), b

    def _missing(self, i: int) -> bool:
        return i not in self._data and i not in self._flying and i not in self._tried

    def _next_gap(self) -> int | None:
        """El primer fotograma que falta: de donde se esta en adelante y, si no,
        el tramo de justo antes (unos segundos cada vez)."""
        a, b = self._window()
        foco = max(a, min(b, self._focus))
        for i in range(foco, b + 1):
            if self._missing(i):
                return i
        for i in range(foco - 1, a - 1, -1):
            if self._missing(i):
                tope = max(a, i - int(4_000_000 / self.frame_us))
                while i > tope and self._missing(i - 1):
                    i -= 1
                return i
        return None

    def _rate(self) -> float:
        fps = 1_000_000 / self.frame_us
        return max(1.0, min(16.0, FRAME_CACHE_SHARE / (max(0.0015, self._cost) * fps)))

    def _plan(self):
        if self.path is None or self._hold or not self._loaded:
            return
        i = self._next_gap()
        if i is None:
            self._watch.stop()
            self._running = False
            qt_call(self._player, "stop")
            self._release_if_done()
            return
        self._goal = i
        self._expect = i
        self._idle = 0
        self._running = True
        self._choked = False
        qt_call(self._player, "setPlaybackRate", ("qreal", float(self._rate())))
        qt_call(self._player, "setPosition", ("qint64", (int(round((i * self.frame_us + self.frame_us / 4) / 1000)))))
        qt_call(self._player, "play")
        self._watch.start()

    def _release_if_done(self):
        """Leido entero: se suelta el archivo (en Windows, abierto no se puede mover)."""
        if self._loaded and not self._running and not self._flying and self.complete():
            qt_call(self._player, "setSource", ("QUrl", QUrl()))
            self._loaded = False

    def _on_refocus(self):
        if self.path is None or self._hold:
            return
        if not self._loaded:
            if self._player is not None and self._player.source().isEmpty() \
                    and not self.complete() and self._next_gap() is not None:
                self._begin()               # se habia soltado el archivo y vuelve a hacer falta
            return
        a, b = self._window()
        lejos = self._running and not (a <= self._goal <= b
                                       and abs((self._expect or self._goal) - self._focus)
                                       < 20_000_000 / self.frame_us)
        if not self._running or (lejos and self._missing(self._focus)):
            self._plan()

    def _on_frame(self, frame):
        if self.path is None or not self._running or not frame.isValid() \
                or frame.startTime() < 0:
            return
        self._watch.start()
        self._fails = 0
        i = int(round(frame.startTime() / self.frame_us))
        if self._expect is not None and self._expect < i <= self._expect + 600:
            # se salto alguno: en un video de fps variable no todos existen
            self._tried.update(k for k in range(self._expect, i)
                               if k not in self._data and k not in self._flying)
        self._expect = i + 1
        if i not in self._data and i not in self._flying:
            t0 = time.perf_counter()
            img = frame.toImage()
            self._cost += (time.perf_counter() - t0 - self._cost) * 0.2
            if not img.isNull():
                self._flying.add(i)
                self._pool.start(_ProxyTask(self._token, i, img, self._signals))
            self._idle = 0
        else:
            self._idle += 1
        _a, b = self._window()
        if i >= b or self._idle >= 12:
            # fuera de lo que cabe, o un rato largo por lo que ya estaba: al siguiente hueco
            self._running = False
            qt_call(self._player, "pause")
            QTimer.singleShot(0, self._plan)
        elif len(self._flying) > 16 and not self._choked:
            self._choked = True             # se comprime mas despacio de lo que se lee
            qt_call(self._player, "pause")

    @Slot(int, int, QByteArray)
    def _on_proxy(self, token: int, i: int, datos: QByteArray):
        if token != self._token:
            return
        self._flying.discard(i)
        if datos.isEmpty():
            self._tried.add(i)
        elif i not in self._data:
            self._data[i] = datos
            self._bytes += datos.size()
            self._runs = None
            self._trim()
            if not self._notify.isActive():
                self._notify.start()
        if self._choked and len(self._flying) < 4:
            self._choked = False
            if self._running and not self._hold:
                qt_call(self._player, "play")
        self._release_if_done()

    def _trim(self):
        """Por encima del tope de memoria se sueltan los mas lejanos de donde se esta."""
        tope = FRAME_CACHE_MB * 1024 * 1024
        while self._bytes > tope and len(self._data) > 60:
            lo, hi = min(self._data), max(self._data)
            lejos = lo if self._focus - lo >= hi - self._focus else hi
            self._bytes -= self._data.pop(lejos).size()
            self._decoded.pop(lejos, None)


# --------------------------------------------------------------------------- #
#  Videos grabados en vertical
#
#  Un movil en vertical guarda el video tumbado (1024 x 576, por ejemplo) y
#  apunta en el archivo que se ensena girado un cuarto de vuelta. Qt lo pinta
#  girado, pero la medida que da del video (nativeSize) es la de sin girar: la
#  caja del visor quedaba apaisada, con el video pequeno en el centro, y los
#  fotogramas de memoria, que si vienen ya girados, se estiraban a esa caja.
# --------------------------------------------------------------------------- #
def frame_turn(frame) -> int:
    """Los grados (0, 90, 180 o 270) que se gira un fotograma al ensenarlo."""
    for sacar in (lambda: frame.surfaceFormat().rotation(),
                  lambda: frame.rotation(),
                  lambda: frame.rotationAngle()):       # segun la version de Qt
        try:
            v = sacar()
            grados = int(getattr(v, "value", v)) % 360
        except Exception:
            continue
        if grados:
            return grados
    return 0


def shown_video_size(nativo: QSizeF, ancho: int, alto: int, giro: int) -> QSizeF:
    """La medida con que se ve un video: la que da Qt (nativo), de pie si el
    fotograma (ancho x alto, sin girar) se ensena girado un cuarto de vuelta y
    Qt la da tumbada como el. Si un Qt posterior la da ya girada, no se toca."""
    if giro % 180 == 90 and ancho != alto and nativo.width() != nativo.height() \
            and (nativo.width() > nativo.height()) == (ancho > alto):
        return nativo.transposed()
    return nativo


def review_needs_turn(a: dict, w: float, h: float) -> bool:
    """Una anotacion hecha cuando el visor ensenaba los videos verticales en
    una caja tumbada: su caja es la del video (w x h) con ancho y alto cambiados."""
    aw, ah = a.get("w") or 0, a.get("h") or 0
    if aw <= 0 or ah <= 0 or w <= 0 or h <= 0 or aw == ah:
        return False
    return (aw > ah) != (w > h) and abs(aw * w - ah * h) <= 0.02 * aw * w


def turned_review(a: dict) -> dict:
    """Esa anotacion llevada a la caja de pie: el video se veia entero y
    centrado dentro de la tumbada, y lo dibujado se queda sobre lo mismo."""
    ow, oh = float(a["w"]), float(a["h"])
    k = min(ow / oh, oh / ow)               # a cuanto se veia el video en la caja tumbada
    x0, y0 = (ow - oh * k) / 2, (oh - ow * k) / 2
    dibujo = [dict(f, puntos=[[round((x - x0) / k, 1), round((y - y0) / k, 1)]
                              for x, y in f.get("puntos", [])],
                   grosor=round(f.get("grosor", 4.0) / k, 2))
              for f in a.get("draw") or []]
    return dict(a, w=int(round(oh)), h=int(round(ow)), draw=dibujo)


def review_page_image(frame: QImage, a: dict) -> QImage:
    """El fotograma con los dibujos de la anotacion encima, a la medida en que
    se dibujaron (un video con pixeles no cuadrados se ve de otro tamano)."""
    if frame.isNull():
        base = QImage(a.get("w") or 640, a.get("h") or 360, QImage.Format.Format_RGB32)
        base.fill(QColor("#9a9ca1"))
        return base
    img = frame.convertToFormat(QImage.Format.Format_RGB32)
    if review_needs_turn(a, img.width(), img.height()):
        a = turned_review(a)
    w, h = a.get("w") or img.width(), a.get("h") or img.height()
    if (img.width(), img.height()) != (w, h):
        img = img.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    return draw_annotations(img, dict(empty_edit(), draw=a.get("draw") or []), w, h)


def write_review_pdf(path: str, lista: list[dict], frames: list[QImage], destino: str,
                     titulo: str | None = None):
    """Una pagina por anotacion. 'frames' trae el fotograma de cada una (sin
    dibujo); asi las pruebas no dependen de un video."""
    imagenes = [review_page_image(f, a) for f, a in zip(frames, lista)]
    items = [{"path": path, "name": shown_name(path), "grade": None,
              "comment": review_text(a)} for a in lista]
    write_selection_pdf(items, destino, titulo or "DriloBoard \u2014 %s" % (shown_name(path) or "video"),
                        show_grade=False, images=imagenes)


VIDEO_ENDS = ("First frame", "Last frame")


def video_pdf_marks(lista: list[dict]) -> list[dict]:
    """Los fotogramas de un video que van al PDF: los anotados y, si no hay
    ninguno, el primero y el ultimo (su ms se sabe al abrir el video)."""
    if lista:
        return [dict(a) for a in lista]
    return [{"ms": ms, "frame": 0, "w": 0, "h": 0, "comment": texto, "draw": [], "auto": True}
            for ms, texto in zip((0, FrameGrabber.LAST), VIDEO_ENDS)]


def settle_video_marks(lista: list[dict], frames: list[QImage], tiempos: list[int],
                       frame_us: float) -> tuple[list[dict], list[QImage]]:
    """Pone a los fotogramas automaticos su ms y su numero, ya leido el video.
    Un video de un solo fotograma no repite pagina."""
    out_l, out_f = [], []
    for a, f, ms in zip(lista, frames, tiempos):
        if a.get("auto"):
            a = {k: v for k, v in a.items() if k != "auto"}
            a["ms"] = int(ms)
            a["frame"] = int(round(ms * 1000 / (frame_us or 40000)))
            if out_l and out_l[-1]["ms"] == a["ms"]:
                continue
        out_l.append(a)
        out_f.append(f)
    return out_l, out_f


def safe_file_name(nombre: str, otro: str = "DriloBoard") -> str:
    """Un nombre que vale como archivo en cualquier sistema."""
    return re.sub(r'[\\/:*?"<>|]+', "-", nombre).strip(" .") or otro


def folder_groups(paths: list[str], raices: list[str]) -> list[tuple[str, list[str]]]:
    """Agrupa los archivos por alumno: la carpeta que cuelga de la elegida.

    Si eliges la carpeta de la clase, cada subcarpeta es un alumno (aunque sus
    entregas esten mas adentro); si eliges la de un alumno, es ella misma.
    Devuelve [(carpeta, [archivos])] en el orden en que aparecen."""
    norm = sorted({os.path.normpath(r) for r in raices}, key=len, reverse=True)
    grupos: dict[str, list[str]] = {}
    for p in paths:
        d = os.path.normpath(os.path.dirname(p))
        clave = d
        for r in norm:
            if d == r:
                break
            if d.startswith(r.rstrip(os.sep) + os.sep):
                primera = os.path.relpath(d, r).split(os.sep)[0]
                clave = os.path.join(r, primera)
                break
        grupos.setdefault(clave, []).append(p)
    return list(grupos.items())


def folder_pdf_names(carpetas: list[str], prefijo: str = "", sufijo: str = "") -> list[str]:
    """El nombre de cada PDF: prefijo + el de la carpeta + sufijo, sin repetir."""
    usados: dict[str, int] = {}
    out = []
    for c in carpetas:
        base = safe_file_name(prefijo + os.path.basename(os.path.normpath(c)) + sufijo)
        n = usados.get(base.lower(), 0) + 1
        usados[base.lower()] = n
        out.append(base if n == 1 else "%s (%d)" % (base, n))
    return out


# --------------------------------------------------------------------------- #
#  Importar y exportar la biblioteca
#
#  El archivo guarda las rutas RELATIVAS a una carpeta raiz comun. Asi el
#  export sirve en otro ordenador, o despues de mover las imagenes de sitio:
#  al importar solo hay que decir donde estan ahora.
# --------------------------------------------------------------------------- #
LIB_EXT = ".driloboard"


def common_root(paths: list[str]) -> str:
    """La carpeta que contiene a todas. Cadena vacia si no hay una comun."""
    dirs = [os.path.dirname(p) if os.path.splitext(p)[1] else p
            for p in paths if p]
    dirs = [d for d in dirs if d]
    if not dirs:
        return ""
    try:
        raiz = os.path.commonpath([os.path.normpath(d) for d in dirs])
    except ValueError:              # unidades distintas: no hay raiz comun
        return ""
    return raiz if os.path.dirname(raiz) != raiz else ""     # ni "C:\\" ni "/"


def to_portable(path: str, raiz: str) -> str:
    if not raiz or (is_abs_anywhere(path) and not os.path.isabs(path)):
        return path
    try:
        rel = os.path.relpath(path, raiz)
    except ValueError:
        return path
    return path if rel.startswith("..") else rel.replace(os.sep, "/")


def is_abs_anywhere(ruta: str) -> bool:
    """Absoluta en este sistema o en otro: una biblioteca exportada en Windows
    puede traer C:\\... y abrirse en un Mac, y al reves."""
    return os.path.isabs(ruta) or ntpath.isabs(ruta) or ruta.startswith("/")


def from_portable(guardada: str, raiz: str) -> str:
    if is_abs_anywhere(guardada) or not raiz:
        return canon_path(os.path.normpath(guardada))
    return canon_path(os.path.normpath(os.path.join(raiz, guardada.replace("/", os.sep))))


def clean_video_marks(crudo) -> dict[str, list[int]]:
    """Fotogramas clave leidos de un json: ms enteros, ordenados y sin repetir."""
    limpio = {}
    if isinstance(crudo, dict):
        for p, marcas in crudo.items():
            if isinstance(p, str) and isinstance(marcas, list):
                ms = sorted({int(m) for m in marcas
                             if isinstance(m, (int, float)) and m >= 0})
                if ms:
                    limpio[p] = ms
    return limpio


# --- anotaciones sobre un video (como en SyncSketch): en un fotograma, un
# comentario y/o un dibujo. Cada una es {ms, frame, w, h, comment, draw}; los
# puntos del dibujo estan en pixeles del video (w x h, tal como se veia).
REVIEW_TOOLS = ("trazo", "linea", "flecha", "rect", "elipse", "texto")
REVIEW_COLORS = ("#e6542f", "#f0a500", "#3fa34d", "#2d8fd5", "#ffffff")
REVIEW_PEN_LEVELS = 5                # grosores de la barra: 1 a 5


def snap_45(a: QPointF, b: QPointF) -> QPointF:
    """El final de una recta desde a, girado al multiplo de 45 grados mas cercano."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    largo = math.hypot(dx, dy)
    ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
    return QPointF(a.x() + math.cos(ang) * largo, a.y() + math.sin(ang) * largo)


def review_pen(nivel: int, alto: float) -> float:
    """Grosor en pixeles del video: igual de visible en un video pequeno que en uno 4K."""
    return round(max(1, min(REVIEW_PEN_LEVELS, nivel)) * max(1.0, alto / 270), 1)


def clean_review_shape(d) -> dict | None:
    """Un dibujo leido de un json, o None si no vale."""
    if not isinstance(d, dict) or d.get("tipo") not in REVIEW_TOOLS:
        return None
    pts = []
    for p in d.get("puntos") or []:
        if (isinstance(p, (list, tuple)) and len(p) == 2
                and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                        and math.isfinite(v) for v in p)):
            pts.append([round(float(p[0]), 1), round(float(p[1]), 1)])
    if not pts:
        return None
    f = {"tipo": d["tipo"], "puntos": pts[:20000]}
    color = d.get("color")
    f["color"] = color if isinstance(color, str) and QColor(color).isValid() else REVIEW_COLORS[0]
    g = d.get("grosor")
    f["grosor"] = (float(g) if isinstance(g, (int, float)) and not isinstance(g, bool)
                   and 0 < g < 1000 else 4.0)
    if d["tipo"] == "texto":
        texto = d.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            return None
        f["texto"] = texto
    return f


# Cuanto aguanta en pantalla una anotacion: su fotograma nada mas (1, lo de
# siempre, y entonces no se guarda la clave), un numero de fotogramas, o
# HOLD_NEXT: hasta la siguiente anotacion (o hasta el final del video). En
# cualquier caso deja de verse cuando empieza la siguiente.
HOLD_NEXT = "next"
HOLD_MAX = 100000
HOLD_BAR_MAX = 240                   # hasta donde llega la barra Hold (mas, tecleando)


def clean_hold(v) -> int | str:
    """El aguante leido de un json o de la barra: 1, un numero de fotogramas o HOLD_NEXT."""
    if v == HOLD_NEXT:
        return HOLD_NEXT
    if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
        return int(max(1, min(HOLD_MAX, v)))
    return 1


def review_hold(a: dict) -> int | str:
    return clean_hold(a.get("hold"))


def hold_text(h) -> str:
    return "until the next one" if h == HOLD_NEXT else "%d frame%s" % (h, "" if h == 1 else "s")


def review_spans(lista: list[dict], frame_ms: float, total_ms: float) -> list[tuple[float, float]]:
    """Desde cuando y hasta cuando (sin incluirlo) se ve cada anotacion de una
    lista ordenada: lo que aguante, y nunca mas alla de donde empieza la siguiente."""
    frame_ms = frame_ms if frame_ms > 0 else 40.0
    tramos = []
    for i, a in enumerate(lista):
        ini = float(a["ms"])
        tope = float(lista[i + 1]["ms"]) if i + 1 < len(lista) else max(float(total_ms),
                                                                        ini + frame_ms)
        h = review_hold(a)
        fin = tope if h == HOLD_NEXT else min(ini + h * frame_ms, tope)
        tramos.append((ini, max(fin, min(ini + frame_ms, tope))))
    return tramos


def review_shown(lista: list[dict], ms: float, frame_ms: float, total_ms: float) -> int | None:
    """La anotacion que se ve en ese tiempo: la suya o una anterior que aun aguanta."""
    margen = (frame_ms if frame_ms > 0 else 40.0) / 2
    visto = None
    for i, (ini, fin) in enumerate(review_spans(lista, frame_ms, total_ms)):
        if ini - margen <= ms < fin - margen:
            visto = i
    return visto


def paint_review_caption(p: QPainter, W: float, H: float, texto: str):
    """El comentario en una franja oscura abajo, de un tamano que depende del
    video (no de lo que se haya reducido en pantalla)."""
    f = QFont()
    f.setPixelSize(max(10, int(H / 24)))
    p.setFont(f)
    margen = H / 60
    ancho = W - 2 * margen
    flags = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
                | Qt.TextFlag.TextWordWrap)
    alto = p.boundingRect(QRectF(0, 0, ancho, H), flags, texto).height()
    alto = min(alto, H * 0.4)
    franja = QRectF(0, H - alto - 2 * margen, W, alto + 2 * margen)
    p.fillRect(franja, QColor(0, 0, 0, 170))
    p.setPen(QColor("white"))
    p.drawText(franja.adjusted(margen, margen, -margen, -margen), flags, texto)


def review_frame_image(frame: QImage, a: dict | None, caption: bool = True) -> QImage:
    """Un fotograma del video con la anotacion que le toca encima (dibujo y,
    si caption, el comentario abajo), tal como se ve en el visor. Sin
    anotacion, el fotograma tal cual. Lo dibujado va en las medidas en que se
    dibujo (a['w'] x a['h']) y se lleva a las del fotograma."""
    img = frame.convertToFormat(QImage.Format.Format_RGB32)
    if a is None or img.isNull():
        return img
    if review_needs_turn(a, img.width(), img.height()):
        a = turned_review(a)
    texto = review_text(a) if caption and (a.get("comment") or "").strip() else ""
    if not a.get("draw") and not texto:
        return img
    w, h = a.get("w") or img.width(), a.get("h") or img.height()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(img.width() / w, img.height() / h)
    for f in a.get("draw") or []:
        paint_shape(p, f)
    if texto:
        paint_review_caption(p, w, h, texto)
    p.end()
    return img


def clean_reviews(crudo) -> dict[str, list[dict]]:
    """Las anotaciones de los videos leidas de un json: {ruta: [anotacion]},
    ordenadas por tiempo y con una sola por fotograma. Sin comentario ni
    dibujo no se guarda."""
    limpio = {}
    if not isinstance(crudo, dict):
        return limpio
    for p, lista in crudo.items():
        if not isinstance(p, str) or not isinstance(lista, list):
            continue
        por_ms = {}
        for a in lista:
            if not isinstance(a, dict):
                continue
            ms = a.get("ms")
            if not isinstance(ms, (int, float)) or isinstance(ms, bool) or ms < 0:
                continue
            comentario = a.get("comment")
            comentario = comentario.rstrip() if isinstance(comentario, str) else ""
            dibujo = [f for f in map(clean_review_shape, a.get("draw") or []) if f]
            if not comentario.strip() and not dibujo:
                continue
            item = {"ms": int(ms), "comment": comentario, "draw": dibujo}
            for k in ("frame", "w", "h"):
                v = a.get(k)
                item[k] = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) \
                    and 0 <= v < 10 ** 7 else 0
            if clean_hold(a.get("hold")) != 1:
                item["hold"] = clean_hold(a.get("hold"))
            por_ms[item["ms"]] = item
        if por_ms:
            limpio[p] = [por_ms[k] for k in sorted(por_ms)]
    return limpio


def review_stamp(ms: float, frame: int = 0) -> str:
    """La marca de tiempo que va delante del comentario: '0:03.0 · frame 75'."""
    decimas = int(ms // 100)                 # hacia abajo, como un reloj
    h, resto = divmod(decimas, 36000)
    m, resto = divmod(resto, 600)
    marca = ("%d:%02d:%04.1f" % (h, m, resto / 10)) if h else "%d:%04.1f" % (m, resto / 10)
    return "%s · frame %d" % (marca, frame) if frame else marca


def review_text(a: dict) -> str:
    """El comentario con su marca delante: '[0:03 · frame 75] texto'."""
    texto = " ".join((a.get("comment") or "").split())
    marca = "[%s]" % review_stamp(a["ms"], a.get("frame", 0))
    return "%s %s" % (marca, texto) if texto else marca


def review_index(lista: list[dict], ms: float, margen_ms: float) -> int | None:
    """La anotacion que cae en ese tiempo (a menos de margen_ms), o None."""
    mejor = None
    for i, a in enumerate(lista):
        d = abs(a["ms"] - ms)
        if d <= margen_ms and (mejor is None or d < mejor[0]):
            mejor = (d, i)
    return mejor[1] if mejor else None


def merge_reviews(mias: list[dict], nuevas: list[dict]) -> list[dict]:
    """Funde dos listas: en un mismo fotograma gana la que ya estaba."""
    por_ms = {a["ms"]: a for a in nuevas}
    por_ms.update({a["ms"]: a for a in mias})
    return [por_ms[k] for k in sorted(por_ms)]


def clean_notes(crudo) -> dict[str, dict]:
    """Notas y comentarios leidos de un json: {ruta: {grade, comment}}.

    La nota va de 0 a GRADE_MAX con dos decimales como mucho; lo que no
    cuadra se ignora, y un archivo sin nota ni comentario no se guarda."""
    limpio = {}
    if isinstance(crudo, dict):
        for p, n in crudo.items():
            if not isinstance(p, str) or not isinstance(n, dict):
                continue
            d = {}
            g = n.get("grade")
            if isinstance(g, (int, float)) and not isinstance(g, bool) \
                    and 0 <= g <= GRADE_MAX:
                d["grade"] = round(float(g), 2)
            c = n.get("comment")
            if isinstance(c, str) and c.strip():
                d["comment"] = c.rstrip()
            if d:
                limpio[p] = d
    return limpio


def format_grade(g: float) -> str:
    """8.0 -> 8, 7.5 -> 7.5, 6.25 -> 6.25."""
    return ("%.2f" % g).rstrip("0").rstrip(".")


def grade_stats(paths, notes: dict) -> dict:
    """Media, minima y maxima de las notas de esos archivos (los sin nota no cuentan)."""
    notas = [notes[p]["grade"] for p in paths
             if isinstance(notes.get(p), dict) and notes[p].get("grade") is not None]
    if not notas:
        return {"n": len(paths), "graded": 0, "avg": None, "min": None, "max": None}
    return {"n": len(paths), "graded": len(notas), "avg": sum(notas) / len(notas),
            "min": min(notas), "max": max(notas)}


def grade_color(g: float) -> str:
    """Rojo si no llega a la mitad, ambar hasta el 7 de 10, verde de ahi arriba."""
    k = g / GRADE_MAX
    return "#d64541" if k < 0.5 else "#e09400" if k < 0.7 else "#3fa34d"


def build_export(folders: list, categories: list, edits: dict,
                 extras: dict | None = None,
                 video_marks: dict | None = None,
                 notes: dict | None = None,
                 video_reviews: dict | None = None) -> dict:
    video_marks = video_marks or {}
    notes = notes or {}
    video_reviews = video_reviews or {}
    todas = list(folders)
    for c, _ in iter_cats(categories):
        todas.extend(c["images"])
    todas.extend(edits)
    todas.extend(video_marks)
    todas.extend(notes)
    todas.extend(video_reviews)
    raiz = common_root(todas)

    def cats(lista):
        return [{"name": c["name"], "color": c["color"],
                 "images": [to_portable(p, raiz) for p in c["images"]],
                 "children": cats(c["children"])} for c in lista]

    d = {"driloboard": VERSION, "formato": 1, "raiz": raiz,
         "folders": [to_portable(f, raiz) for f in folders],
         "categories": cats(copy.deepcopy(categories)),
         "edits": {to_portable(p, raiz): e for p, e in edits.items()}}
    if video_marks:
        d["video_marks"] = {to_portable(p, raiz): m for p, m in video_marks.items()}
    if notes:
        d["notes"] = {to_portable(p, raiz): n for p, n in notes.items()}
    if video_reviews:
        d["video_reviews"] = {to_portable(p, raiz): a for p, a in video_reviews.items()}
    d.update(extras or {})
    return d


def read_export_marks(data: dict, raiz: str) -> dict[str, list[int]]:
    """Los fotogramas clave de un archivo exportado, con rutas de este equipo."""
    return {from_portable(p, raiz): m
            for p, m in clean_video_marks(data.get("video_marks")).items()}


def read_export_notes(data: dict, raiz: str) -> dict[str, dict]:
    """Las notas y comentarios de un archivo exportado, con rutas de este equipo."""
    return {from_portable(p, raiz): n
            for p, n in clean_notes(data.get("notes")).items()}


def read_export_reviews(data: dict, raiz: str) -> dict[str, list[dict]]:
    """Las anotaciones de video de un archivo exportado, con rutas de este equipo."""
    return {from_portable(p, raiz): a
            for p, a in clean_reviews(data.get("video_reviews")).items()}


def read_export(data: dict, raiz: str):
    """Devuelve (carpetas, categorias, ediciones) ya con rutas de este equipo."""
    def cats(lista):
        out = []
        for c in lista:
            if not isinstance(c, dict) or not c.get("name"):
                continue
            out.append({"name": c["name"],
                        "color": c.get("color") or PALETTE[0],
                        "images": [from_portable(p, raiz)
                                   for p in c.get("images", [])],
                        "children": cats(c.get("children", []))})
        return out

    folders = [from_portable(f, raiz) for f in data.get("folders", [])]
    edits = {from_portable(p, raiz): dict(empty_edit(), **e)
             for p, e in (data.get("edits") or {}).items() if isinstance(e, dict)}
    return folders, normalize_cats(cats(data.get("categories", []))), edits


def merge_categories(destino: list, nuevas: list) -> int:
    """Funde por nombre: a la que ya existe se le anaden sus imagenes."""
    anadidas = 0
    for n in nuevas:
        igual = None
        for c in destino:
            if c["name"] == n["name"]:
                igual = c
                break
        if igual is None:
            destino.append(n)
            anadidas += 1 + len(list(iter_cats(n["children"])))
            continue
        tiene = set(igual["images"])
        igual["images"].extend(p for p in n["images"] if p not in tiene)
        anadidas += merge_categories(igual["children"], n["children"])
    return anadidas


def reveal_in_file_manager(path: str):
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])
    except Exception:
        pass


def open_folder_in_file_manager(folder: str):
    """Abre la carpeta misma (no su contenedor) en Finder / Explorer."""
    try:
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
    except Exception:
        pass


# --------------------------------------------------------------------------- #
#  Miniaturas en segundo plano, con cache en disco
# --------------------------------------------------------------------------- #
def thumb_cache_file(path: str, sig: str) -> Path:
    """El archivo de cache de una imagen con una receta concreta.

    La firma entra en la clave: cada edicion tiene su propia miniatura, y por
    eso hay que borrar a mano la de la receta anterior cuando cambia.
    """
    try:
        st = os.stat(path)
        clave = "%s|%d|%d|%d" % (path, int(st.st_mtime), st.st_size, THUMB_BOX)
    except OSError:
        clave = path
    clave += "|" + sig
    return CACHE_DIR / (hashlib.sha1(clave.encode("utf-8", "replace")).hexdigest()
                        + ".png")


def drop_thumb_cache(path: str, edit: dict | None):
    """Tira la miniatura cacheada de una receta que ya no vale."""
    try:
        thumb_cache_file(path, edit_signature(edit)).unlink(missing_ok=True)
    except OSError:
        pass


def prune_cache(max_mb: int = CACHE_MAX_MB):
    """Recorta la cache al tope, empezando por lo mas viejo.

    Lo borrado se regenera solo cuando haga falta, asi que no se pierde nada:
    solo se paga volver a crearlo.
    """
    try:
        archivos = [(f, f.stat()) for f in CACHE_DIR.glob("*.png")]
    except OSError:
        return 0, 0
    total = sum(st.st_size for _, st in archivos)
    tope = max_mb * 1024 * 1024
    if total <= tope:
        return 0, 0
    archivos.sort(key=lambda par: par[1].st_mtime)          # lo mas viejo primero
    borrados = liberado = 0
    for f, st in archivos:
        if total - liberado <= tope * 0.9:                  # se deja holgura
            break
        try:
            f.unlink()
            liberado += st.st_size
            borrados += 1
        except OSError:
            pass
    return borrados, liberado


class PruneSignals(QObject):
    done = Signal(int, int)


class PruneTask(QRunnable):
    """La poda va en segundo plano: al arrancar no se nota."""

    def __init__(self, signals: PruneSignals):
        super().__init__()
        self.signals = signals
        self.setAutoDelete(True)

    @Slot()
    def run(self):
        self.signals.done.emit(*prune_cache())


class ThumbSignals(QObject):
    done = Signal(str, str, QImage)         # ruta, firma de la edicion, imagen
    needVideo = Signal(str, str)            # un video sin miniatura en la cache


class ThumbTask(QRunnable):
    def __init__(self, path: str, signals: ThumbSignals, edit: dict | None = None):
        super().__init__()
        self.path = path
        self.signals = signals
        self.edit = edit
        self.sig = edit_signature(edit)
        self.setAutoDelete(True)

    def _cache_file(self) -> Path:
        return thumb_cache_file(self.path, self.sig)

    @Slot()
    def run(self):
        cache = self._cache_file()
        img = QImage()
        if cache.exists():
            img.load(str(cache))
        if img.isNull() and is_video(self.path):
            # un video no se decodifica aqui: el reproductor de Qt necesita el
            # hilo grafico. Se le pasa al VideoThumbnailer, que la cachea igual
            self.signals.needVideo.emit(self.path, self.sig)
            return
        if img.isNull():
            reader = QImageReader(self.path)
            reader.setAutoTransform(True)          # respeta la orientacion EXIF
            size = reader.size()
            k = 1.0
            if size.isValid() and (size.width() > THUMB_BOX or size.height() > THUMB_BOX):
                # decodifica ya reducido: mucho mas rapido con fotos grandes
                menor = size.scaled(QSize(THUMB_BOX, THUMB_BOX),
                                    Qt.AspectRatioMode.KeepAspectRatio)
                reader.setScaledSize(menor)
                k = menor.width() / size.width()
            img = reader.read()
            if img.isNull():
                self.signals.done.emit(self.path, self.sig, QImage())
                return
            img = apply_edit(img, scaled_edit(self.edit, k))
            if img.width() > THUMB_BOX or img.height() > THUMB_BOX:
                img = img.scaled(THUMB_BOX, THUMB_BOX,
                                 Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            try:
                img.save(str(cache), "PNG")
            except Exception:
                pass
        self.signals.done.emit(self.path, self.sig, img)


class VideoThumbnailer(QObject):
    """Saca la miniatura de un video: un fotograma de hacia el 10 % (tope 2 s).

    El primer fotograma suele ser negro, por eso se adelanta un poco. Va de
    uno en uno, sin sonido, y atiende primero lo ultimo pedido, como la cola
    de las imagenes. La duracion viaja dentro del PNG de la cache, como texto,
    para no tener que abrir el video otra vez.
    """
    done = Signal(str, str, QImage)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue: deque = deque()
        self._actual = None                 # (ruta, firma) en marcha
        self._player = None
        self._sink = None
        self._objetivo = None
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.setInterval(VIDEO_THUMB_TIMEOUT_MS)
        self._timeout.timeout.connect(lambda: self._terminar(QImage()))

    def request(self, path: str, sig: str):
        pedido = (path, sig)
        if pedido == self._actual:
            return
        try:
            self._queue.remove(pedido)
        except ValueError:
            pass
        self._queue.appendleft(pedido)
        self._siguiente()

    def clear(self):
        self._queue.clear()

    def busy(self) -> bool:
        return self._actual is not None or bool(self._queue)

    def _siguiente(self):
        if self._actual is not None or not self._queue:
            return
        self._actual = self._queue.popleft()
        self._objetivo = None
        player = self._player = QMediaPlayer(self)
        sink = self._sink = QVideoSink(self)
        player.setVideoSink(sink)
        # cada aviso comprueba que viene del video EN MARCHA: un fotograma o un
        # error rezagado del anterior (llegan en cola) no puede cerrar este ni
        # quedar guardado en la cache como su miniatura
        player.mediaStatusChanged.connect(
            lambda st, pl=player: self._on_status(st) if pl is self._player else None)
        player.errorOccurred.connect(
            lambda *_, pl=player: self._terminar(QImage()) if pl is self._player else None)
        sink.videoFrameChanged.connect(
            lambda fr, sk=sink: self._on_frame(fr) if sk is self._sink else None)
        self._timeout.start()
        qt_call(player, "setSource", ("QUrl", QUrl.fromLocalFile(self._actual[0])))

    def _on_status(self, estado):
        if self._player is None:
            return
        if estado == QMediaPlayer.MediaStatus.LoadedMedia and self._objetivo is None:
            dur = self._player.duration()
            self._objetivo = min(2000, dur // 10) if dur > 1000 else 0
            if self._objetivo:
                qt_call(self._player, "setPosition", ("qint64", int(self._objetivo)))
            qt_call(self._player, "play")
        elif estado == QMediaPlayer.MediaStatus.InvalidMedia:
            self._terminar(QImage())

    def _on_frame(self, frame):
        if self._player is None or self._objetivo is None or not frame.isValid():
            return
        inicio = frame.startTime()          # microsegundos; -1 si no lo sabe
        if 0 <= inicio < self._objetivo * 1000 - 60000:
            return                          # aun es de antes del salto
        img = frame.toImage()
        if img.isNull():
            return
        if img.width() > THUMB_BOX or img.height() > THUMB_BOX:
            img = img.scaled(THUMB_BOX, THUMB_BOX, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        img = img.convertToFormat(QImage.Format.Format_RGB32)
        img.setText("drilo_duration", str(self._player.duration()))
        self._terminar(img)

    def _terminar(self, img: QImage):
        if self._actual is None:
            return
        path, sig = self._actual
        self._timeout.stop()
        player, sink = self._player, self._sink
        self._player = self._sink = None
        self._actual = None
        if player is not None:
            qt_call(player, "stop")
            qt_call(player, "setSource", ("QUrl", QUrl()))        # suelta el archivo: en Windows lo bloquea
            player.deleteLater()
            sink.deleteLater()
        if not img.isNull():
            try:
                img.save(str(thumb_cache_file(path, sig)), "PNG")
            except Exception:
                pass
        self.done.emit(path, sig, img)
        QTimer.singleShot(0, self._siguiente)


# --------------------------------------------------------------------------- #
#  Modelo de la rejilla central
# --------------------------------------------------------------------------- #
class ThumbModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._paths: list[str] = []
        self._row: dict[str, int] = {}          # ruta -> fila, para no buscar en la lista
        # OrderedDict como cache LRU: la ultima usada al final, se tira por
        # delante. Sin tope, recorrer una biblioteca grande se comia gigas.
        self._pix: "OrderedDict[str, QPixmap]" = OrderedDict()
        self._bytes = 0
        self.max_bytes = THUMB_RAM_MB * 1024 * 1024
        self._ph: dict[int, QPixmap] = {}       # marcos vacios, aparte del LRU
        self._queue: deque = deque()            # pedidas; la ultima, la primera
        self._pending: set[str] = set()         # en cola o en vuelo
        self._inflight = 0
        self._failed: set[str] = set()
        self.icon = 160
        self.show_names = True
        self.edit_for = lambda path: None       # lo rellena la ventana principal
        self.note_for = lambda path: None
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(max(2, (os.cpu_count() or 4) - 1))
        self.signals = ThumbSignals()
        self.signals.done.connect(self._on_thumb, Qt.ConnectionType.QueuedConnection)
        self.signals.needVideo.connect(self._on_need_video,
                                       Qt.ConnectionType.QueuedConnection)
        self.durations: dict[str, int] = {}     # ruta de video -> ms
        self.videos = VideoThumbnailer(self) if HAS_VIDEO else None
        if self.videos is not None:
            self.videos.done.connect(self._on_video_thumb)

    # --- cache en memoria, con tope --------------------------------------
    @staticmethod
    def _peso(pm: QPixmap) -> int:
        return pm.width() * pm.height() * 4

    def _guardar(self, path: str, pm: QPixmap):
        self._soltar(path)
        self._pix[path] = pm
        self._bytes += self._peso(pm)
        self._recortar()

    def _soltar(self, path: str):
        pm = self._pix.pop(path, None)
        if pm is not None:
            self._bytes -= self._peso(pm)

    def _recortar(self):
        """Tira las menos usadas hasta volver bajo el tope.

        Nunca se baja de THUMB_KEEP_MIN: si el tope fuera menor que lo que
        cabe en pantalla, se estarian regenerando en bucle.
        """
        while self._bytes > self.max_bytes and len(self._pix) > THUMB_KEEP_MIN:
            viejo, pm = self._pix.popitem(last=False)
            self._bytes -= self._peso(pm)

    def ram_bytes(self) -> int:
        return self._bytes

    def _vaciar_cache(self):
        self._pix.clear()
        self._bytes = 0

    def set_paths(self, paths: list[str]):
        self.beginResetModel()
        self._paths = paths
        self._row = {p: i for i, p in enumerate(paths)}
        self._queue.clear()
        self._pending.clear()
        if self.videos is not None:
            self.videos.clear()             # lo que quedaba en cola ya no se mira
        self.endResetModel()

    def paths(self) -> list[str]:
        return self._paths

    def set_icon_size(self, px: int):
        """Otro tamano. Las que ya estan en memoria no se tiran: se reescalan
        al pintarlas (ver data()), asi al cambiar el ancho de la ventana no
        parpadean vacias mientras se releen de la cache de disco."""
        if px == self.icon:
            return
        self.icon = px
        self._queue.clear()
        self._pending.clear()
        if self._paths:
            self.dataChanged.emit(self.index(0), self.index(len(self._paths) - 1))

    @property
    def names_visible(self) -> bool:
        return self.show_names and not _blind

    def set_show_names(self, on: bool):
        self.show_names = on
        self.names_changed()

    def names_changed(self):
        """Los nombres de las miniaturas, y los avisos con ruta, se rehacen."""
        if self._paths:
            self.dataChanged.emit(self.index(0), self.index(len(self._paths) - 1),
                                  [Qt.ItemDataRole.DisplayRole,
                                   Qt.ItemDataRole.ToolTipRole])

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._paths)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        path = self._paths[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return os.path.basename(path) if self.names_visible else ""
        if role == Qt.ItemDataRole.ToolTipRole:
            nota = self.note_for(path)
            if not nota:
                return None if _blind else path     # la ruta lleva el nombre
            # texto enriquecido: asi Qt parte las lineas largas del comentario
            partes = [] if _blind else [html.escape(path)]
            if "grade" in nota:
                partes.append("<b>Grade %s</b>" % format_grade(nota["grade"]))
            if "comment" in nota:
                partes.append(html.escape(nota["comment"]).replace("\n", "<br>"))
            return "<p style='white-space:pre-wrap'>%s</p>" % "<br>".join(partes)
        if role == PATH_ROLE:
            return path
        if role == DURATION_ROLE:
            return self.durations.get(path)
        if role == Qt.ItemDataRole.DecorationRole:
            pm = self._pix.get(path)
            if pm is not None:
                self._pix.move_to_end(path)     # recien usada: la ultima en caer
                lado = max(pm.width(), pm.height())
                if lado != self.icon:
                    # de otro tamano: se ajusta ya con lo que hay; si hay que
                    # agrandarla se pide tambien la nitida a la cache de disco
                    pm = pm.scaled(self.icon, self.icon, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
                    self._guardar(path, pm)
                    if lado < self.icon:
                        self._request(path)
                return pm
            self._request(path)
            return self._placeholder()
        return None

    def flags(self, index):
        f = super().flags(index)
        if index.isValid():
            f |= Qt.ItemFlag.ItemIsDragEnabled
        return f

    def mimeTypes(self):
        return [MIME_IMAGES]

    def mimeData(self, indexes):
        md = QMimeData()
        paths = [self._paths[i.row()] for i in indexes if i.isValid()]
        md.setData(MIME_IMAGES, QByteArray("\n".join(paths).encode("utf-8")))
        return md

    def _placeholder(self) -> QPixmap:
        pm = self._ph.get(self.icon)
        if pm is None:
            pm = QPixmap(self.icon, self.icon)
            pm.fill(QColor(0, 0, 0, 0))
            p = QPainter(pm)
            p.setPen(QPen(QColor(130, 130, 130, 110), 1))
            p.drawRect(2, 2, self.icon - 5, self.icon - 5)
            p.end()
            self._ph[self.icon] = pm
        return pm

    def invalidate(self, paths):
        """Una imagen editada tiene que volver a generar su miniatura."""
        filas = []
        for p in paths:
            self._soltar(p)
            self._pending.discard(p)
            self._failed.discard(p)
            try:
                self._queue.remove(p)
            except ValueError:
                pass
            if p in self._row:
                filas.append(self._row[p])
        for f in filas:
            self.dataChanged.emit(self.index(f), self.index(f),
                                  [Qt.ItemDataRole.DecorationRole])

    # --- cola de peticiones ----------------------------------------------
    def _request(self, path: str):
        """La ultima pedida va la primera: lo que miras ahora manda.

        Antes se volcaba todo a la piscina de hilos, que atiende por orden de
        llegada; al saltar al final de una carpeta grande, tus miniaturas
        esperaban detras de cientos que ya no estabas mirando.
        """
        if path in self._pending or path in self._failed:
            return
        self._pending.add(path)
        self._queue.appendleft(path)
        while len(self._queue) > THUMB_QUEUE_MAX:
            olvidada = self._queue.pop()        # la mas vieja: ya no se mira
            self._pending.discard(olvidada)
        self._pump()

    def _pump(self):
        while self._inflight < self.pool.maxThreadCount() and self._queue:
            path = self._queue.popleft()
            self._inflight += 1
            self.pool.start(ThumbTask(path, self.signals, self.edit_for(path)))

    @Slot(str, str)
    def _on_need_video(self, path: str, sig: str):
        # el hilo queda libre para otras miniaturas; el video sigue pendiente
        self._inflight = max(0, self._inflight - 1)
        self._pump()
        if self.videos is None:
            self._pending.discard(path)
            self._failed.add(path)
        else:
            self.videos.request(path, sig)

    @Slot(str, str, QImage)
    def _on_video_thumb(self, path: str, sig: str, img: QImage):
        self._pending.discard(path)
        self._accept(path, sig, img)

    @Slot(str, str, QImage)
    def _on_thumb(self, path: str, sig: str, img: QImage):
        self._inflight = max(0, self._inflight - 1)
        self._pending.discard(path)
        self._pump()
        self._accept(path, sig, img)

    def _accept(self, path: str, sig: str, img: QImage):
        if sig != edit_signature(self.edit_for(path)):
            return                          # la edicion cambio mientras cargaba
        if img.isNull():
            self._failed.add(path)
            return
        duracion = img.text("drilo_duration")
        if duracion.isdigit():
            self.durations[path] = int(duracion)
        self._guardar(path, QPixmap.fromImage(
            img.scaled(self.icon, self.icon, Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)))
        row = self._row.get(path)
        if row is None:
            return
        idx = self.index(row)
        self.dataChanged.emit(idx, idx, [Qt.ItemDataRole.DecorationRole])


MARK_COLORS = {"A": "#2d8fd5", "B": "#e6542f"}


class ThumbDelegate(QStyledItemDelegate):
    """Anade a la miniatura los puntos de sus categorias y la marca A o B."""

    def __init__(self, colors_for, mark_of, is_edited, parent=None,
                 note_of=lambda path: None, removed_of=lambda path: False):
        super().__init__(parent)
        self.removed_of = removed_of
        self.colors_for = colors_for
        self.mark_of = mark_of
        self.is_edited = is_edited
        self.note_of = note_of

    PAD = 6             # aire para los marcos: el azul por fuera, el verde dentro

    @staticmethod
    def _picture_rect(opt, index) -> QRectF:
        """Donde cae la miniatura dentro de la celda."""
        pm = index.data(Qt.ItemDataRole.DecorationRole)
        ancho = pm.width() if isinstance(pm, QPixmap) and not pm.isNull() else 0
        alto = pm.height() if ancho else opt.decorationSize.height()
        ancho = ancho or opt.decorationSize.width()
        # el fotograma va centrado en horizontal y pegado arriba de la celda
        x0 = opt.rect.left() + (opt.rect.width() - ancho) / 2
        return QRectF(x0, opt.rect.top() + 3, ancho, alto)

    @staticmethod
    def _gif_badge(painter, opt, index):
        """Un rotulo GIF abajo a la izquierda, como el ▶ de los videos."""
        r = ThumbDelegate._picture_rect(opt, index)
        f = painter.font()
        f.setPixelSize(10)
        f.setBold(True)
        painter.setFont(f)
        caja = QRectF(r.left() + 5, r.bottom() - 21, 30, 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 170))
        painter.drawRoundedRect(caja, 4, 4)
        painter.setPen(QColor("white"))
        painter.drawText(caja, Qt.AlignmentFlag.AlignCenter, "GIF")

    @staticmethod
    def _note_badge(painter, opt, index, nota: dict):
        """La nota abajo a la derecha, en su color; un bocadillo si hay comentario."""
        r = ThumbDelegate._picture_rect(opt, index)
        x = r.right() - 5
        if "grade" in nota:
            texto = format_grade(nota["grade"])
            f = painter.font()
            f.setPixelSize(12)
            f.setBold(True)
            painter.setFont(f)
            w = max(22, painter.fontMetrics().horizontalAdvance(texto) + 10)
            caja = QRectF(x - w, r.bottom() - 24, w, 19)
            painter.setPen(QPen(QColor(255, 255, 255, 220), 1))
            painter.setBrush(QColor(grade_color(nota["grade"])))
            painter.drawRoundedRect(caja, 5, 5)
            painter.setPen(QColor("white"))
            painter.drawText(caja, Qt.AlignmentFlag.AlignCenter, texto)
            x = caja.left() - 4
        if "comment" in nota:
            caja = QRectF(x - 20, r.bottom() - 24, 20, 19)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 170))
            painter.drawRoundedRect(caja, 4, 4)
            # bocadillo blanco con su piquito y tres lineas de texto
            globo = QRectF(caja.left() + 4, caja.top() + 3, 12, 9)
            painter.setBrush(QColor("white"))
            painter.drawRoundedRect(globo, 2, 2)
            painter.drawPolygon([QPointF(globo.left() + 2.5, globo.bottom() - 0.5),
                                 QPointF(globo.left() + 6.5, globo.bottom() - 0.5),
                                 QPointF(globo.left() + 2.5, globo.bottom() + 3.5)])
            painter.setPen(QPen(QColor(0, 0, 0, 170), 1))
            for dy in (2.5, 4.5, 6.5):
                painter.drawLine(QPointF(globo.left() + 2.5, globo.top() + dy),
                                 QPointF(globo.right() - 2.5, globo.top() + dy))

    @staticmethod
    def _video_badge(painter, opt, index):
        """Triangulo de play y duracion, abajo a la izquierda del fotograma."""
        r = ThumbDelegate._picture_rect(opt, index)
        x0, y1 = r.left(), r.bottom()
        texto = format_duration(index.data(DURATION_ROLE)) \
            if index.data(DURATION_ROLE) is not None else ""
        f = painter.font()
        f.setPixelSize(11)
        f.setBold(True)
        painter.setFont(f)
        w = 22 + (painter.fontMetrics().horizontalAdvance(texto) + 6 if texto else 0)
        caja = QRectF(x0 + 5, y1 - 24, w, 19)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 170))
        painter.drawRoundedRect(caja, 4, 4)
        painter.setBrush(QColor("white"))
        cy = caja.center().y()
        painter.drawPolygon([QPointF(caja.left() + 7, cy - 5), QPointF(caja.left() + 7, cy + 5),
                             QPointF(caja.left() + 16, cy)])
        if texto:
            painter.setPen(QColor("white"))
            painter.drawText(QRectF(caja.left() + 21, caja.top(), w - 23, caja.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, texto)

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width() + 2 * self.PAD, s.height() + 2 * self.PAD)

    def _removed_badge(self, painter, opt, index):
        """Una X roja abajo a la derecha de la miniatura, y la miniatura apagada."""
        r = self._picture_rect(opt, index)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 90))
        painter.drawRect(r)
        d = 20
        c = QRectF(r.right() - d - 4, r.bottom() - d - 4, d, d)
        painter.setPen(QPen(QColor(255, 255, 255, 230), 1.5))
        painter.setBrush(QColor("#dc2626"))
        painter.drawEllipse(c)
        painter.setPen(QPen(QColor("white"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        m = 6
        painter.drawLine(QPointF(c.left() + m, c.top() + m), QPointF(c.right() - m, c.bottom() - m))
        painter.drawLine(QPointF(c.right() - m, c.top() + m), QPointF(c.left() + m, c.bottom() - m))

    def paint(self, painter, option, index):
        seleccionada = bool(option.state & QStyle.StateFlag.State_Selected)
        azul = QColor(theme_color("select"))
        opt = QStyleOptionViewItem(option)
        opt.rect = option.rect.adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD)
        if seleccionada:
            # el resaltado del sistema es gris sobre gris y apenas se ve: se
            # quita y se pinta uno propio, un fondo azulado y un marco azul
            opt.state &= ~QStyle.StateFlag.State_Selected
            fondo = QColor(azul)
            fondo.setAlpha(55)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fondo)
            painter.drawRoundedRect(QRectF(option.rect), 5, 5)
            painter.restore()
        super().paint(painter, opt, index)
        path = index.data(PATH_ROLE)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self.is_edited(path):
            # marco fino: la miniatura ya ensena el resultado, esto avisa de
            # que lo que ves no es lo que hay en el archivo. Si esta
            # seleccionada va por dentro, para que no lo tape el azul
            painter.setPen(QPen(QColor("#3fa34d"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            hueco = 4 if seleccionada else 1
            painter.drawRoundedRect(option.rect.adjusted(hueco, hueco, -hueco - 1,
                                                         -hueco - 1), 4, 4)

        if seleccionada:
            painter.setPen(QPen(azul, 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(option.rect).adjusted(1.5, 1.5, -1.5, -1.5),
                                    5, 5)

        y = option.rect.top() + 6
        for c in self.colors_for(path)[:4]:
            painter.setPen(QPen(QColor(255, 255, 255, 200), 1))
            painter.setBrush(QColor(c))
            painter.drawEllipse(option.rect.right() - 16, y, 10, 10)
            y += 13

        if is_video(path):
            self._video_badge(painter, opt, index)
        elif is_gif(path):
            self._gif_badge(painter, opt, index)
        nota = self.note_of(path)
        if nota:
            self._note_badge(painter, opt, index, nota)
        if self.removed_of(path):
            self._removed_badge(painter, opt, index)

        mark = self.mark_of(path)
        if mark:
            r = option.rect.adjusted(5, 5, 0, 0)
            r.setSize(QSize(20, 20))
            painter.setPen(QPen(QColor(255, 255, 255, 230), 1))
            painter.setBrush(QColor(MARK_COLORS[mark]))
            painter.drawRoundedRect(r, 4, 4)
            f = painter.font()
            f.setBold(True)
            painter.setFont(f)
            painter.setPen(QColor("white"))
            painter.drawText(r, Qt.AlignmentFlag.AlignCenter, mark)
        painter.restore()


# --------------------------------------------------------------------------- #
#  Paneles laterales
# --------------------------------------------------------------------------- #
class EmptyHint:
    """Mezcla para listas: con la lista vacia pinta un titulo y una explicacion
    centrados en vez de dejar una caja en blanco. `placeholder` = (titulo, texto)."""
    placeholder: tuple | None = None

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.placeholder or self.topLevelItemCount():
            return
        titulo, texto = self.placeholder
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        r = QRectF(self.viewport().rect()).adjusted(18, 0, -18, 0)
        f = p.font()
        f.setBold(True)
        f.setPointSizeF(f.pointSizeF() + 1)
        p.setFont(f)
        p.setPen(QColor(theme_color("caption")))
        caja_t = p.boundingRect(r, Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap, titulo)
        f.setBold(False)
        f.setPointSizeF(f.pointSizeF() - 1.5)
        p.setFont(f)
        caja_x = p.boundingRect(QRectF(r.left(), 0, r.width(), 400),
                                Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap, texto)
        y = max(10.0, (r.height() - caja_t.height() - 8 - caja_x.height()) / 2 - 20)
        f.setBold(True)
        f.setPointSizeF(f.pointSizeF() + 1.5)
        p.setFont(f)
        p.setPen(QColor(theme_color("caption")))
        p.drawText(QRectF(r.left(), y, r.width(), caja_t.height() + 2),
                   Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap, titulo)
        f.setBold(False)
        f.setPointSizeF(f.pointSizeF() - 1.5)
        p.setFont(f)
        p.setPen(QColor(theme_color("dim")))
        p.drawText(QRectF(r.left(), y + caja_t.height() + 8, r.width(), caja_x.height() + 4),
                   Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap, texto)
        p.end()


class FolderDelegate(QStyledItemDelegate):
    """Pinta el nombre de la carpeta y, a continuacion, su nota media con el
    color de la nota (rojo, ambar o verde)."""

    def paint(self, painter, option, index):
        media = index.data(AVG_ROLE)
        super().paint(painter, option, index)
        if media is None:
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        widget = opt.widget
        style = widget.style() if widget else QApplication.style()
        r = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, widget)
        f = QFont(opt.font)
        f.setBold(True)
        x = int(r.left() + QFontMetricsF(opt.font).horizontalAdvance(opt.text) + 10)
        painter.save()
        painter.setClipRect(option.rect)
        painter.setFont(f)
        painter.setPen(QColor(grade_color(media)))
        painter.drawText(QRect(x, r.top(), max(0, r.right() - x + 1), r.height()),
                         int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                         format_grade(media))
        painter.restore()


class FolderTree(EmptyHint, QTreeWidget):
    """Columna izquierda: carpetas soltadas desde el explorador.

    Con 'incluir subcarpetas' marcado, cada carpeta se despliega mostrando
    las subcarpetas que contienen imagenes. Las carpetas principales se
    reordenan arrastrandolas; las subcarpetas no (su orden lo pone el disco).
    """
    foldersDropped = Signal(list)
    reorderRequested = Signal(list, object, bool)   # movidas, destino, debajo

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDropIndicatorShown(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setUniformRowHeights(True)
        self._dragging: list[str] = []

    # --- arrastrar para reordenar -----------------------------------------
    def startDrag(self, actions):
        roots = [it for it in self.selectedItems() if it.parent() is None]
        self._dragging = self.paths_of(roots)
        if self._dragging:
            super().startDrag(Qt.DropAction.MoveAction)

    def _root_at(self, pos) -> str | None:
        it = self.itemAt(pos)
        while it is not None and it.parent() is not None:
            it = it.parent()
        return it.data(0, Qt.ItemDataRole.UserRole) if it else None

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or self._dragging:
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        elif self._dragging:
            super().dragMoveEvent(e)        # dibuja la linea de insercion
            e.accept()

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            folders = []
            for url in e.mimeData().urls():
                p = url.toLocalFile()
                if not p:
                    continue
                if os.path.isdir(p):
                    folders.append(os.path.normpath(p))
                elif os.path.isfile(p):
                    folders.append(os.path.normpath(os.path.dirname(p)))
            if folders:
                self.foldersDropped.emit(folders)
                e.acceptProposedAction()
            return
        if self._dragging:
            below = (self.dropIndicatorPosition() ==
                     QAbstractItemView.DropIndicatorPosition.BelowItem)
            self.reorderRequested.emit(self._dragging,
                                       self._root_at(e.position().toPoint()), below)
            self._dragging = []
            e.acceptProposedAction()

    # --- utilidades sobre los items ---------------------------------------
    def all_items(self, parent=None):
        parent = parent or self.invisibleRootItem()
        for i in range(parent.childCount()):
            child = parent.child(i)
            yield child
            yield from self.all_items(child)

    def paths_of(self, items) -> list[str]:
        return [it.data(0, Qt.ItemDataRole.UserRole) for it in items]

    def expanded_paths(self) -> set[str]:
        return {it.data(0, Qt.ItemDataRole.UserRole)
                for it in self.all_items() if it.isExpanded()}

    def root_paths(self) -> list[str]:
        r = self.invisibleRootItem()
        return [r.child(i).data(0, Qt.ItemDataRole.UserRole)
                for i in range(r.childCount())]


class CategoryTree(EmptyHint, QTreeWidget):
    """Columna derecha: acepta imagenes soltadas desde el centro.

    Ademas, las propias categorias se arrastran entre si: soltar una ENCIMA de
    otra la mete dentro (subcategoria); soltarla entre dos, cambia el orden.
    Se distingue por el contenido: si trae imagenes, se asignan; si no, es
    un movimiento de categorias.
    """
    imagesDropped = Signal(str, list)                # categoria, rutas
    reorderRequested = Signal(list, object, str)     # movidas, destino, posicion

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDropIndicatorShown(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setUniformRowHeights(True)
        self._dragging: list[str] = []

    def all_items(self, parent=None):
        parent = parent or self.invisibleRootItem()
        for i in range(parent.childCount()):
            child = parent.child(i)
            yield child
            yield from self.all_items(child)

    def name_of(self, item) -> str | None:
        return item.data(0, Qt.ItemDataRole.UserRole) if item else None

    def expanded_names(self) -> set[str]:
        return {self.name_of(it) for it in self.all_items() if it.isExpanded()}

    def all_names(self) -> set[str]:
        return {self.name_of(it) for it in self.all_items()}

    def startDrag(self, actions):
        self._dragging = [self.name_of(it) for it in self.selectedItems()]
        if self._dragging:
            super().startDrag(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME_IMAGES) or self._dragging:
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat(MIME_IMAGES):
            item = self.itemAt(e.position().toPoint())
            if item is not None:
                self.setCurrentItem(item)
            e.acceptProposedAction()
        elif self._dragging:
            super().dragMoveEvent(e)        # dibuja la linea o resalta el destino
            e.accept()

    def dropEvent(self, e):
        if e.mimeData().hasFormat(MIME_IMAGES):
            item = self.itemAt(e.position().toPoint())
            if item is None:
                return
            raw = bytes(e.mimeData().data(MIME_IMAGES)).decode("utf-8")
            paths = [p for p in raw.split("\n") if p]
            if paths:
                self.imagesDropped.emit(self.name_of(item), paths)
                e.acceptProposedAction()
            return
        if self._dragging:
            pos = {QAbstractItemView.DropIndicatorPosition.OnItem: "on",
                   QAbstractItemView.DropIndicatorPosition.AboveItem: "above",
                   QAbstractItemView.DropIndicatorPosition.BelowItem: "below",
                   }.get(self.dropIndicatorPosition(), "below")
            item = self.itemAt(e.position().toPoint())
            self.reorderRequested.emit(self._dragging, self.name_of(item), pos)
            self._dragging = []
            e.acceptProposedAction()


# --------------------------------------------------------------------------- #
#  Visor a pantalla grande
# --------------------------------------------------------------------------- #
def _pan_press(view, e) -> bool:
    """Boton central: se arrastra la imagen, con cualquier herramienta."""
    if e.button() != Qt.MouseButton.MiddleButton:
        return False
    view._pan = e.position()
    view._pan_cursor = view.viewport().cursor()
    view.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
    e.accept()
    return True


def _pan_move(view, e) -> bool:
    if getattr(view, "_pan", None) is None:
        return False
    d = e.position() - view._pan
    view._pan = e.position()
    h, v = view.horizontalScrollBar(), view.verticalScrollBar()
    h.setValue(h.value() - int(round(d.x())))
    v.setValue(v.value() - int(round(d.y())))
    e.accept()
    return True


def _pan_release(view, e) -> bool:
    if getattr(view, "_pan", None) is None or e.button() != Qt.MouseButton.MiddleButton:
        return False
    view._pan = None
    view.viewport().setCursor(view._pan_cursor)
    e.accept()
    return True


class ZoomView(QGraphicsView):
    """QGraphicsView con zoom de rueda; el boton central arrastra."""
    zoomed = Signal()
    resized = Signal()
    clicked = Signal()          # clic izquierdo suelto (sin arrastrar)

    def mousePressEvent(self, e):
        self._click_pos = (e.position().toPoint()
                           if e.button() == Qt.MouseButton.LeftButton else None)
        if not _pan_press(self, e):
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if not _pan_move(self, e):
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if not _pan_release(self, e):
            super().mouseReleaseEvent(e)
            ini = getattr(self, "_click_pos", None)
            self._click_pos = None
            if (ini is not None and e.button() == Qt.MouseButton.LeftButton
                    and (e.position().toPoint() - ini).manhattanLength() <= 4):
                self.clicked.emit()

    def wheelEvent(self, e):
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        self.scale(f, f)
        self.zoomed.emit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.resized.emit()


MAX_PIXELS = 80_000_000     # tope de seguridad: evita quedarse sin memoria


class PreviewSignals(QObject):
    done = Signal(int, int, str, QImage, QSize, bool)   # hueco, ficha, ...


class PreviewTask(QRunnable):
    """Decodifica la imagen fuera del hilo grafico, para que no se congele."""

    def __init__(self, slot: int, token: int, path: str, max_side: int,
                 signals: PreviewSignals, edit: dict | None = None):
        super().__init__()
        self.slot = slot
        self.token = token
        self.path = path
        self.max_side = max_side
        self.signals = signals
        self.edit = edit
        self.setAutoDelete(True)

    @Slot()
    def run(self):
        reader = QImageReader(self.path)
        reader.setAutoTransform(True)
        full = reader.size()
        reduced = False
        k = 1.0
        if full.isValid():
            if self.max_side and max(full.width(), full.height()) > self.max_side:
                menor = full.scaled(QSize(self.max_side, self.max_side),
                                    Qt.AspectRatioMode.KeepAspectRatio)
                reader.setScaledSize(menor)
                k = menor.width() / full.width()
                reduced = True
            elif full.width() * full.height() > MAX_PIXELS:
                k = (MAX_PIXELS / (full.width() * full.height())) ** 0.5
                reader.setScaledSize(QSize(max(1, int(full.width() * k)),
                                           max(1, int(full.height() * k))))
                reduced = True
        img = apply_edit(reader.read(), scaled_edit(self.edit, k))
        size = full if full.isValid() else img.size()
        if not is_empty_edit(self.edit):
            w, h = edited_size(self.edit, size.width(), size.height())
            size = QSize(w, h)
        self.signals.done.emit(self.slot, self.token, self.path, img, size, reduced)


TIMELINE_H = 30                      # alto de la barra de tiempo
FINE_SCRUB_PX = 8                    # con Mayus: un fotograma cada tantos pixeles
CACHE_COLOR = "#3fa34d"              # los fotogramas que ya estan en memoria
RULER_STEPS = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 50000, 100000)


class MarkSlider(QSlider):
    """Barra de tiempo con regla de fotogramas. Ensena encima los fotogramas
    clave, los comentarios, el tramo en bucle y lo que ya esta en memoria.

    Un clic en cualquier punto va alli y avisa con jumped al soltar; arrastrar
    recorre el video fotograma a fotograma (el valor siempre cae en el
    principio de uno). Con Mayus el arrastre es fino: un fotograma cada
    FINE_SCRUB_PX pixeles, dure lo que dure el video. La rueda avisa con
    stepped para avanzar o retroceder de uno en uno."""
    jumped = Signal()
    stepped = Signal(int)

    PAD = 8                                 # margen a cada lado del surco

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._jump = False
        self._moved = False
        self._press_x = 0.0
        self._fine = None                   # (x, fotograma) donde empezo el arrastre fino
        self._hover = None                  # x del puntero sobre la barra, o None
        self._wheel = 0
        self.marks: list[int] = []          # ms
        self.review_marks: list[int] = []   # ms de los comentarios y dibujos
        self.loop_range = None              # (desde, hasta) en ms, o None
        self.frame_len = 0.0                # lo que dura un fotograma, en unidades de la barra
        self.cells = True                   # cada fotograma ocupa un tramo (video); False: un punto (GIF)
        self.first_label = 0                # el numero del primer fotograma en la regla
        self.cached: list[tuple[float, float]] = []    # tramos ya en memoria
        self.setMinimumHeight(TIMELINE_H)
        self.setMouseTracking(True)

    def sizeHint(self) -> QSize:
        return QSize(240, TIMELINE_H)

    def minimumSizeHint(self) -> QSize:
        return QSize(60, TIMELINE_H)

    def set_marks(self, marks: list[int]):
        self.marks = list(marks)
        self.update()

    def set_review_marks(self, marks: list[int]):
        if list(marks) != self.review_marks:
            self.review_marks = list(marks)
            self.update()

    def set_loop_range(self, rango):
        self.loop_range = rango
        self.update()

    def set_frames(self, frame_len: float, cells: bool = True, first_label: int = 0):
        """Cuanto dura un fotograma: con eso la barra se ajusta a ellos y pinta la regla."""
        frame_len = max(0.0, float(frame_len))
        if (frame_len, cells, first_label) != (self.frame_len, self.cells, self.first_label):
            self.frame_len, self.cells, self.first_label = frame_len, cells, first_label
            self.update()

    def set_cached(self, tramos):
        tramos = list(tramos)
        if tramos != self.cached:
            self.cached = tramos
            self.update()

    # --- fotogramas ---------------------------------------------------------
    def frame_count(self) -> int:
        if self.frame_len <= 0:
            return 0
        n = int(round((self.maximum() - self.minimum()) / self.frame_len))
        return max(1, n if self.cells else n + 1)

    def frame_of(self, valor: float) -> int:
        """El fotograma de un valor de la barra (que va redondeado a entero)."""
        if self.frame_len <= 0:
            return 0
        v = valor - self.minimum()
        i = int(math.floor((v + 0.501) / self.frame_len)) if self.cells \
            else int(round(v / self.frame_len))
        return max(0, min(self.frame_count() - 1, i))

    def frame_value(self, i: int) -> int:
        """El valor de la barra en que empieza el fotograma i."""
        i = max(0, min(self.frame_count() - 1, int(i)))
        return int(max(self.minimum(), min(self.maximum(),
                                           round(self.minimum() + i * self.frame_len))))

    def _span(self) -> float:
        return max(1.0, self.width() - 2.0 * self.PAD)

    def _value_at(self, x: float) -> int:
        lo, hi = self.minimum(), max(self.minimum(), self.maximum())
        crudo = lo + max(0.0, min(1.0, (x - self.PAD) / self._span())) * (hi - lo)
        if self.frame_len > 0:
            if self.cells:
                i = int(math.floor((crudo - lo) / self.frame_len + 1e-6))
            else:
                i = int(round((crudo - lo) / self.frame_len))
            return self.frame_value(i)
        return int(round(crudo))

    def mark_x(self, ms: float) -> float:
        """Donde cae un valor, en pixeles."""
        lo, hi = self.minimum(), max(self.minimum(), self.maximum())
        if hi <= lo:
            return float(self.PAD)
        f = max(0.0, min(1.0, (ms - lo) / (hi - lo)))
        return self.PAD + f * self._span()

    # --- raton ---------------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self.maximum() <= self.minimum():
            e.ignore()
            return
        x = e.position().x()
        self._press_x = x
        self._moved = False
        self._fine = None
        self._hover = None
        # sobre el tirador no salta: solo se agarra
        self._jump = abs(x - self.mark_x(self.sliderPosition())) > 6
        self.setSliderDown(True)
        if e.modifiers() & Qt.KeyboardModifier.ShiftModifier and self.frame_len > 0:
            self._fine = (x, self.frame_of(self.sliderPosition()))
        elif self._jump:
            self.setSliderPosition(self._value_at(x))
        self.update()
        e.accept()

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if not self.isSliderDown():
            if e.buttons() == Qt.MouseButton.NoButton and self._hover != x:
                self._hover = x
                self.update()
            return
        if abs(x - self._press_x) > 3:
            self._moved = True
        if e.modifiers() & Qt.KeyboardModifier.ShiftModifier and self.frame_len > 0:
            if self._fine is None:
                self._fine = (x, self.frame_of(self.sliderPosition()))
            x0, f0 = self._fine
            self.setSliderPosition(self.frame_value(f0 + int((x - x0) / FINE_SCRUB_PX)))
        else:
            self._fine = None
            if self._moved or self._jump:
                self.setSliderPosition(self._value_at(x))
        e.accept()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.isSliderDown():
            e.ignore()
            return
        clic = self._jump and not self._moved
        self._jump = False
        self._fine = None
        self.setSliderDown(False)
        self._hover = e.position().x()
        self.update()
        e.accept()
        if clic:
            self.jumped.emit()

    def leaveEvent(self, e):
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(e)

    def wheelEvent(self, e):
        d = e.angleDelta()
        paso = d.y() if abs(d.y()) >= abs(d.x()) else d.x()
        umbral = 40 if not e.pixelDelta().isNull() else 120    # un trackpad manda poco a poco
        self._wheel += paso
        n = int(self._wheel / umbral)
        if n:
            self._wheel -= n * umbral
            self.stepped.emit(-n)               # rueda hacia abajo: adelante
        e.accept()

    # --- pintar --------------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        H = self.height()
        lo, hi = self.minimum(), self.maximum()
        x0, x1 = float(self.PAD), float(self.width() - self.PAD)
        arriba, abajo = 9.0, H - 7.0            # el surco: encima las claves, debajo los comentarios
        surco = QRectF(x0, arriba, max(1.0, x1 - x0), abajo - arriba)
        p.setPen(QPen(QColor(theme_color("border")), 1))
        p.setBrush(QColor(theme_color("raised")))
        p.drawRoundedRect(surco, 3, 3)
        if hi <= lo:
            p.end()
            return
        acento = QColor(theme_color("accent"))
        if not self.isEnabled():
            acento.setAlpha(110)
        xv = self.mark_x(self.sliderPosition())
        px = self._span() * self.frame_len / (hi - lo) if self.frame_len > 0 else 0.0
        if self.cells and px > 0:
            xv = self.mark_x(self.frame_value(self.frame_of(self.sliderPosition()))) \
                if not self._playing_smooth() else xv
        hecho = QColor(acento)
        hecho.setAlpha(40)
        p.fillRect(QRectF(x0 + 1, arriba + 1, max(0.0, xv - x0 - 1), abajo - arriba - 2), hecho)
        if self.cached:
            # lo que ya esta en memoria: por ahi el arrastre es inmediato
            verde = QColor(CACHE_COLOR)
            verde.setAlpha(200)
            for a, b in self.cached:
                xa, xb = self.mark_x(a), self.mark_x(b)
                p.fillRect(QRectF(xa, abajo - 2.5, max(1.0, xb - xa), 2.0), verde)
        if px > 0:
            self._paint_ruler(p, x0, x1, arriba, abajo, px)
        if self.loop_range:
            # el tramo en bucle: una banda azul con sus corchetes
            xa, xb = (self.mark_x(ms) for ms in self.loop_range)
            azul = QColor(LOOP_COLOR)
            banda = QColor(azul)
            banda.setAlpha(70)
            p.fillRect(QRectF(xa, 3, max(1.0, xb - xa), H - 6), banda)
            p.setPen(QPen(azul, 2))
            for x, d in ((xa, 3), (xb, -3)):
                p.drawPolyline([QPointF(x + d, 3), QPointF(x, 3),
                                QPointF(x, H - 3), QPointF(x + d, H - 3)])
        ambar = QColor(KEYFRAME_COLOR)
        p.setPen(QPen(ambar.darker(140), 1))
        p.setBrush(ambar)
        tope = 1.5
        for ms in self.marks:
            x = self.mark_x(ms)
            p.drawPolygon([QPointF(x, tope + 7), QPointF(x - 4, tope + 3),
                           QPointF(x, tope - 1), QPointF(x + 4, tope + 3)])
            p.drawLine(QPointF(x, tope + 7), QPointF(x, H - 3))
        # los comentarios: un globito rosa abajo, para no pisar los fotogramas clave
        rosa = QColor(REVIEW_MARK_COLOR)
        p.setPen(QPen(rosa.darker(140), 1))
        p.setBrush(rosa)
        suelo = H - 2.5
        for ms in self.review_marks:
            x = self.mark_x(ms)
            p.drawRoundedRect(QRectF(x - 4, suelo - 7, 8, 7), 2, 2)
            p.drawPolygon([QPointF(x - 2, suelo - 0.5), QPointF(x - 2, suelo + 2.5),
                           QPointF(x + 1.5, suelo - 0.5)])
        if self._hover is not None and not self.isSliderDown() and self.isEnabled():
            self._paint_hover(p, arriba, abajo)
        # donde se esta: con sitio, el fotograma entero; siempre, la aguja
        if self.cells and px >= 5:
            celda = QColor(acento)
            celda.setAlpha(95)
            p.fillRect(QRectF(xv, arriba + 1, px, abajo - arriba - 2), celda)
        p.setPen(QPen(acento, 2))
        p.drawLine(QPointF(xv, 2), QPointF(xv, H - 2))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(acento)
        p.drawPolygon([QPointF(xv - 5, 0), QPointF(xv + 5, 0), QPointF(xv, 7)])
        p.end()

    def _playing_smooth(self) -> bool:
        """Reproduciendo, la aguja corre con el tiempo; en pausa, se clava en su fotograma."""
        return bool(self.property("playing"))

    def _paint_ruler(self, p: QPainter, x0: float, x1: float, arriba: float, abajo: float,
                     px: float):
        n = self.frame_count()
        tinta = QColor(theme_color("dim"))
        fuente = QFont(self.font())
        fuente.setPixelSize(9)
        p.setFont(fuente)
        fm = QFontMetricsF(fuente)
        paso = next((k for k in RULER_STEPS if k * px >= 46), RULER_STEPS[-1])
        ultimo = n if self.cells else n - 1
        if px >= 4:
            tenue = QColor(tinta)
            tenue.setAlpha(120)
            p.setPen(QPen(tenue, 1))
            for i in range(ultimo + 1):
                x = round(x0 + i * px) + 0.5
                p.drawLine(QPointF(x, abajo - 4), QPointF(x, abajo - 1))
        p.setPen(QPen(tinta, 1))
        i = 0
        while i <= ultimo:
            x = round(x0 + i * px) + 0.5
            p.drawLine(QPointF(x, abajo - 7), QPointF(x, abajo - 1))
            rotulo = str(i + self.first_label)
            if x + 3 + fm.horizontalAdvance(rotulo) < x1:
                p.drawText(QPointF(x + 3, arriba + 9), rotulo)
            i += paso

    def _paint_hover(self, p: QPainter, arriba: float, abajo: float):
        """Bajo el puntero: a que fotograma se iria con un clic."""
        v = self._value_at(self._hover)
        x = self.mark_x(v)
        tinta = QColor(theme_color("text"))
        tinta.setAlpha(150)
        p.setPen(QPen(tinta, 1))
        p.drawLine(QPointF(x + 0.5, arriba), QPointF(x + 0.5, abajo))
        if self.frame_len > 0:
            rotulo = str(self.frame_of(v) + self.first_label)
            fuente = QFont(self.font())
            fuente.setPixelSize(9)
            fuente.setBold(True)
            p.setFont(fuente)
            ancho = QFontMetricsF(fuente).horizontalAdvance(rotulo) + 6
            caja = QRectF(min(max(x - ancho / 2, 0.0), self.width() - ancho), 0, ancho, 9.5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme_color("text")))
            p.drawRoundedRect(caja, 2, 2)
            p.setPen(QColor(theme_color("bg")))
            p.drawText(caja, int(Qt.AlignmentFlag.AlignCenter), rotulo)


TRACK_H = 14                         # alto de la pista de anotaciones


class ReviewTrack(QWidget):
    """La pista de anotaciones, encima de la barra de tiempo: una franja por
    anotacion, tan larga como lo que aguanta en pantalla. Un clic en una va a
    su fotograma; arrastrando su borde derecho se elige cuantos fotogramas
    dura (llevarlo hasta la siguiente, o hasta el final, es "hasta la
    siguiente"). Mide lo mismo que la barra de tiempo y usa sus cuentas."""
    jumpTo = Signal(int)                    # ms de la anotacion pinchada
    holdEdited = Signal(int, object)        # ms de la anotacion y su aguante nuevo

    EDGE = 5                                # cuanto se puede fallar al coger el borde

    def __init__(self, slider, parent=None):
        super().__init__(parent)
        self.slider = slider
        self.lista: list[dict] = []
        self.spans: list[tuple[float, float]] = []
        self.shown = None                   # la que se ve en el fotograma actual
        self._frame_ms = 40.0
        self._total = 0.0
        self._drag = None                   # (cual, aguante provisional)
        self._press = None                  # cual se pincho sin coger el borde
        self.setFixedHeight(TRACK_H)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Drawings and comments of this video, each as long as it stays on "
                        "screen. Click one to go to its frame; drag its right edge to choose "
                        "how many frames it lasts (all the way to the next one: until then).")

    def set_items(self, lista: list[dict], frame_ms: float, total_ms: float, shown):
        clave = ([(a["ms"], review_hold(a)) for a in lista], frame_ms, total_ms, shown)
        if clave == getattr(self, "_clave", None):
            return
        self._clave = clave
        self.lista = list(lista)
        self._frame_ms, self._total, self.shown = frame_ms, total_ms, shown
        if self._drag is not None and self._drag[0] >= len(self.lista):
            self._drag = None
        self._respan()

    def _respan(self):
        lista = self.lista
        if self._drag is not None:
            i, h = self._drag
            lista = list(lista)
            lista[i] = dict(lista[i], hold=h)
        self.spans = review_spans(lista, self._frame_ms, self._total)
        self.update()

    def _box(self, i: int) -> QRectF:
        ini, fin = self.spans[i]
        x0, x1 = self.slider.mark_x(ini), self.slider.mark_x(fin)
        return QRectF(x0, 2.0, max(5.0, x1 - x0), self.height() - 4.0)

    def _edge_at(self, x: float):
        """La anotacion cuyo borde derecho esta bajo el puntero (la de mas a la derecha)."""
        for i in range(len(self.spans) - 1, -1, -1):
            if abs(x - self._box(i).right()) <= self.EDGE:
                return i
        return None

    def _bar_at(self, x: float):
        for i in range(len(self.spans) - 1, -1, -1):
            caja = self._box(i)
            if caja.left() - 1 <= x <= caja.right() + 1:
                return i
        return None

    def _hold_for(self, i: int, x: float):
        """El aguante que deja el borde derecho de la anotacion i en x."""
        sl = self.slider
        f_ini = sl.frame_of(self.lista[i]["ms"])
        f_x = sl.frame_of(sl._value_at(x))
        tope = sl.frame_of(self.lista[i + 1]["ms"]) if i + 1 < len(self.lista) \
            else sl.frame_count()
        if f_x + 1 >= tope and tope - f_ini > 1:
            return HOLD_NEXT
        return max(1, min(HOLD_MAX, f_x - f_ini + 1))

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.spans:
            e.ignore()
            return
        x = e.position().x()
        i = self._edge_at(x)
        if i is not None:
            self._drag = (i, review_hold(self.lista[i]))
        else:
            self._press = self._bar_at(x)
        e.accept()

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self._drag is not None:
            i = self._drag[0]
            h = self._hold_for(i, x)
            if h != self._drag[1]:
                self._drag = (i, h)
                self._respan()
            e.accept()
            return
        self.setCursor(Qt.CursorShape.SizeHorCursor if self._edge_at(x) is not None
                       else Qt.CursorShape.PointingHandCursor if self._bar_at(x) is not None
                       else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if self._drag is not None:
            i, h = self._drag
            self._drag = None
            ms = self.lista[i]["ms"]
            cambia = h != review_hold(self.lista[i])
            self._respan()
            if cambia:
                self.holdEdited.emit(ms, h)
        elif self._press is not None:
            i, self._press = self._press, None
            if i < len(self.lista) and self._bar_at(e.position().x()) == i:
                self.jumpTo.emit(self.lista[i]["ms"])
        e.accept()

    def paintEvent(self, e):
        if not self.spans:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rosa = QColor(REVIEW_MARK_COLOR)
        fuente = QFont(self.font())
        fuente.setPixelSize(9)
        fuente.setBold(True)
        p.setFont(fuente)
        for i, a in enumerate(self.lista):
            caja = self._box(i)
            fondo = QColor(rosa)
            fondo.setAlpha(215 if i == self.shown else 120)
            p.setPen(QPen(rosa.darker(130), 1))
            p.setBrush(fondo)
            p.drawRoundedRect(caja, 2.5, 2.5)
            h = self._drag[1] if self._drag is not None and self._drag[0] == i else review_hold(a)
            if caja.width() >= 12:
                # el borde que se arrastra
                p.setPen(QPen(QColor(255, 255, 255, 220), 1.4))
                x = caja.right() - 3
                p.drawLine(QPointF(x, caja.top() + 2.5), QPointF(x, caja.bottom() - 2.5))
            rotulo = "\u2192" if h == HOLD_NEXT else (str(h) if h > 1 else "")
            if rotulo and caja.width() >= 26:
                p.setPen(QColor("white"))
                p.drawText(caja.adjusted(4, 0, -7, 0),
                           int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), rotulo)
        p.end()


SMOOTH_DEFAULT = 35                  # estabilizacion del trazo al empezar (0 a 100)


class StrokeStabilizer:
    """Estabiliza un trazo a mano alzada: el pincel no va donde el raton sino
    detras de el, como tirado por un hilo, y asi el temblor de la mano no llega
    a la linea. Con nivel 0 no hace nada; con 100 el pincel va muy por detras y
    la linea sale muy lisa. Al soltar, la linea llega hasta donde se solto."""

    def __init__(self, nivel: int = 0):
        self.nivel = max(0, min(100, int(nivel or 0)))
        self._pos = None                    # donde va el pincel
        self._raw = None                    # donde va el raton

    def pull(self) -> float:
        """La parte del camino hasta el raton que el pincel recorre en cada paso."""
        return 1.0 - 0.94 * (self.nivel / 100.0) ** 0.75

    def start(self, x: float, y: float) -> tuple[float, float]:
        self._pos = self._raw = (float(x), float(y))
        return self._pos

    def move(self, x: float, y: float) -> tuple[float, float]:
        if self._pos is None:
            return self.start(x, y)
        self._raw = (float(x), float(y))
        k = self.pull()
        self._pos = (self._pos[0] + (x - self._pos[0]) * k,
                     self._pos[1] + (y - self._pos[1]) * k)
        return self._pos

    def finish(self) -> list[tuple[float, float]]:
        """Lo que falta hasta donde se solto el raton (nada, si ya estaba alli)."""
        if self._pos is None or self._raw is None:
            return []
        (px, py), (rx, ry) = self._pos, self._raw
        self._pos = self._raw
        return [] if math.hypot(rx - px, ry - py) < 0.05 else [(rx, ry)]

    def lag(self) -> float:
        """Lo que le falta al pincel para alcanzar al raton, en las mismas unidades."""
        if self._pos is None or self._raw is None:
            return 0.0
        return math.hypot(self._raw[0] - self._pos[0], self._raw[1] - self._pos[1])


# --------------------------------------------------------------------------- #
#  Papel cebolla
# --------------------------------------------------------------------------- #
ONION_BEFORE = "#ff4b33"             # los fotogramas de antes, en rojo
ONION_AFTER = "#1fbf6b"              # los de despues, en verde
ONION_MAX = 5                        # fotogramas a cada lado, como mucho
ONION_SIDE = 640                     # lado mayor de los fantasmas: van difuminados igualmente
ONION_DEFAULTS = {"on": False, "n": 2, "opacity": 55}


def clean_onion(crudo) -> dict:
    """Los ajustes del papel cebolla leidos de un json."""
    d = dict(ONION_DEFAULTS)
    if isinstance(crudo, dict):
        d["on"] = bool(crudo.get("on", False))
        for clave, lo, hi in (("n", 1, ONION_MAX), ("opacity", 5, 100)):
            v = crudo.get(clave)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                d[clave] = int(max(lo, min(hi, v)))
    return d


def onion_offsets(n: int) -> list[int]:
    """Que fotogramas vecinos se ensenan, los mas lejanos primero (quedan debajo)."""
    n = max(1, min(ONION_MAX, int(n)))
    fuera = []
    for k in range(n, 0, -1):
        fuera += [-k, k]
    return fuera


def onion_strength(k: int, n: int, opacity: int) -> float:
    """La fuerza del fantasma a k fotogramas: el de al lado, la opacidad puesta;
    los demas, cada vez menos."""
    n = max(1, n)
    return max(0.0, min(1.0, opacity / 100.0)) * (1.0 - 0.65 * (abs(k) - 1) / n)


def _onion_fit(img: QImage, w: int = 0, h: int = 0) -> QImage:
    """La imagen a la medida de los fantasmas (o a w x h), en RGB32."""
    if w and h:
        if (img.width(), img.height()) != (w, h):
            img = img.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    elif max(img.width(), img.height()) > ONION_SIDE:
        img = img.scaled(ONION_SIDE, ONION_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    return img.convertToFormat(QImage.Format.Format_RGB32)


def _onion_array(img: QImage):
    """Los pixeles de una imagen RGB32 como alto x ancho x 3 (B, G, R), con signo."""
    w, h = img.width(), img.height()
    return np.frombuffer(bytes(img.constBits()), np.uint8).reshape(h, -1, 4)[:, :w, :3] \
        .astype(np.int16)


def _onion_mask(a, b):
    """De 0 a 255, cuanto se aparta a de b en cada pixel: por debajo de 12 es
    ruido de la compresion; desde 48, del todo."""
    return np.clip((np.abs(a - b).max(axis=2) - 12) * (255.0 / 36.0), 0, 255)


def _onion_paint(vecino, fondo, color: str, fuerza: float, hueco=None) -> QImage:
    """El fantasma: el vecino tenido de color, opaco solo donde se aparta del
    fondo. hueco (0 a 1 por pixel) lo aclara donde esta el personaje de ahora."""
    tinte = QColor(color)
    h, w = vecino.shape[:2]
    alfa = _onion_mask(vecino, fondo) * max(0.0, min(1.0, fuerza))
    if hueco is not None:
        alfa = alfa * hueco
    luz = vecino[..., 2] * 0.299 + vecino[..., 1] * 0.587 + vecino[..., 0] * 0.114
    out = np.empty((h, w, 4), np.uint8)
    for canal, valor in ((0, tinte.blue()), (1, tinte.green()), (2, tinte.red())):
        out[..., canal] = np.clip(luz * 0.4 + valor * 0.6, 0, 255)
    out[..., 3] = alfa
    return QImage(out.tobytes(), w, h, w * 4, QImage.Format.Format_ARGB32).copy()


def _onion_veil(vecino: QImage, color: str, fuerza: float) -> QImage:
    """Sin numpy, o sin nada con que comparar: el vecino entero, tenue y tenido."""
    out = QImage(vecino.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    q = QPainter(out)
    q.setOpacity(max(0.0, min(1.0, fuerza)) * 0.45)
    q.drawImage(0, 0, vecino)
    velo = QColor(color)
    velo.setAlpha(110)
    q.fillRect(out.rect(), velo)
    q.end()
    return out


def onion_ghost(actual: QImage | None, vecino: QImage, color: str, fuerza: float) -> QImage:
    """Un fotograma vecino listo para pintarse encima del actual: tenido de
    color y, con numpy y el actual a mano, transparente alli donde los dos son
    iguales. Asi el fondo no se ensucia y solo se ve, en rojo o en verde, lo
    que se mueve. Sin numpy (o sin el actual) va entero, mas tenue."""
    v = _onion_fit(vecino)
    if np is None or actual is None or actual.isNull() or v.width() < 1 or v.height() < 1:
        return _onion_veil(v, color, fuerza)
    return _onion_paint(_onion_array(v), _onion_array(_onion_fit(actual, v.width(), v.height())),
                        color, fuerza)


def _median3(a, b, c):
    return a + b + c - np.maximum(np.maximum(a, b), c) - np.minimum(np.minimum(a, b), c)


def onion_background(frames: list):
    """El fondo de un plano, sacado de 3 o 5 fotogramas separados en el tiempo:
    en cada pixel, el valor de en medio. Lo que se mueve esta en un sitio
    distinto en cada uno y no llega a ser el de en medio; lo quieto (el
    decorado, o un personaje que aguanta la pose) si. Devuelve los pixeles (a
    la medida de los fantasmas), o None sin numpy o con menos de 3."""
    frames = [f for f in frames if f is not None and not f.isNull()]
    if np is None or len(frames) < 3:
        return None
    if len(frames) == 4:
        frames = frames[:2] + frames[3:]
    base = _onion_fit(frames[0])
    w, h = base.width(), base.height()
    arrs = [_onion_array(base)] + [_onion_array(_onion_fit(f, w, h)) for f in frames[1:5]]
    if len(arrs) == 3:
        return _median3(*arrs)
    a, b, c, d, e = arrs
    # el de en medio de cinco: fuera el menor y el mayor de cuatro, y el de en medio de tres
    return _median3(e, np.maximum(np.minimum(a, b), np.minimum(c, d)),
                    np.minimum(np.maximum(a, b), np.maximum(c, d)))


def onion_ghosts(actual: QImage | None, vecinos: list, n: int, opacity: int,
                 fondo=None) -> list[QImage]:
    """Los fantasmas de varios vecinos [(k, imagen)], en el orden en que vienen.

    Comparar cada vecino con el fotograma actual tiene una pega: donde esta
    AHORA el personaje, el vecino ensena el fondo, que tambien es distinto, y
    el fantasma le pasaria por encima. Por eso cada vecino se compara con el
    fondo del plano (onion_background; si no se da, el valor de en medio del
    actual y los dos vecinos mas lejanos): su fantasma solo sale donde estaba
    (o estara) el personaje, y el de ahora se ve limpio."""
    def color(k):
        return ONION_BEFORE if k < 0 else ONION_AFTER
    vecinos = [(k, img) for k, img in vecinos if img is not None and not img.isNull()]
    if not vecinos:
        return []
    if np is None or actual is None or actual.isNull():
        return [_onion_veil(_onion_fit(img), color(k), onion_strength(k, n, opacity))
                for k, img in vecinos]
    ref_img = _onion_fit(actual)
    w, h = ref_img.width(), ref_img.height()
    ref = _onion_array(ref_img)
    arrs = {k: _onion_array(_onion_fit(img, w, h)) for k, img in vecinos}
    antes = [k for k in arrs if k < 0]
    despues = [k for k in arrs if k > 0]
    if antes and despues:
        lejos = (arrs[min(antes)], arrs[max(despues)])
    elif len(arrs) >= 2:
        lejos = tuple(arrs[k] for k in sorted(arrs, key=abs)[-2:])
    else:
        lejos = None
    hueco = None
    if fondo is not None and getattr(fondo, "shape", None) != ref.shape:
        fondo = None
    if fondo is None and lejos is not None:
        fondo = _median3(lejos[0], ref, lejos[1])
    if fondo is not None:
        # el personaje de ahora manda: los fantasmas que le caen encima, casi fuera
        hueco = 1.0 - 0.8 * _onion_mask(ref, fondo) / 255.0
    else:
        fondo = ref                         # un solo vecino: lo que cambia respecto al actual
    return [_onion_paint(arrs[k], fondo, color(k), onion_strength(k, n, opacity), hueco)
            for k, _img in vecinos]


class OnionItem(QGraphicsItem):
    """El papel cebolla sobre el video: los fotogramas vecinos como fantasmas
    y, tenido igual, lo dibujado en ellos. No recoge el raton."""

    def __init__(self):
        super().__init__()
        self.setZValue(2)
        self.box = QRectF()
        self.ghosts: list[QImage] = []
        self.drawings: list[tuple[list, str, float]] = []    # (formas, color, opacidad)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def boundingRect(self) -> QRectF:
        return self.box

    def set_box(self, caja: QRectF):
        self.prepareGeometryChange()
        self.box = QRectF(caja)
        self.update()

    def set_content(self, ghosts: list, drawings: list):
        if not ghosts and not drawings and not self.ghosts and not self.drawings:
            return
        self.ghosts, self.drawings = ghosts, drawings
        self.update()

    def paint(self, p, option, widget=None):
        if self.box.isEmpty():
            return
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for img in self.ghosts:
            p.drawImage(self.box, img)
        for formas, color, opacidad in self.drawings:
            p.setOpacity(opacidad)
            for f in formas:
                paint_shape(p, dict(f, color=color))
        p.setOpacity(1.0)


class ReviewOverlay(QGraphicsItem):
    """Lo dibujado sobre el fotograma de un video. Siempre pinta los dibujos
    de la anotacion que toca (y, fuera del modo anotar, su comentario en una
    franja abajo); con una herramienta puesta, ademas recoge el raton y crea
    dibujos nuevos. Los puntos estan en pixeles del video."""

    def __init__(self):
        super().__init__()
        self.setZValue(5)
        self.box = QRectF()
        self.shapes: list[dict] = []
        self.caption = ""                    # el comentario del fotograma, o ""
        self.tool: str | None = None         # None: no dibuja
        self.color = REVIEW_COLORS[0]
        self.level = 2
        self.live: dict | None = None        # el dibujo que se esta haciendo
        self.smooth = SMOOTH_DEFAULT         # estabilizacion del lapiz, de 0 a 100
        self._stab: StrokeStabilizer | None = None
        self._cursor: QPointF | None = None  # el raton, por delante del lapiz estabilizado
        self.can_draw = lambda: True         # False: solo se pausa (el video suena)
        self.on_press = lambda: None         # se pincho sobre el video con una herramienta
        self.on_shape = lambda forma: None
        self.on_text = lambda punto: None
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def boundingRect(self) -> QRectF:
        return self.box

    def set_box(self, caja: QRectF):
        self.prepareGeometryChange()
        self.box = QRectF(caja)
        self.update()

    def set_tool(self, tool: str | None):
        self.tool = tool
        self.live = None
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton if tool
                                     else Qt.MouseButton.NoButton)
        self.setCursor(Qt.CursorShape.CrossCursor if tool else Qt.CursorShape.ArrowCursor)
        self.update()

    def set_content(self, shapes: list[dict], caption: str):
        self.shapes = shapes
        self.caption = caption
        self.update()

    def pen(self) -> float:
        return review_pen(self.level, self.box.height())

    def _clamp(self, p: QPointF) -> QPointF:
        return QPointF(min(max(p.x(), 0.0), self.box.width()),
                       min(max(p.y(), 0.0), self.box.height()))

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.tool:
            e.ignore()
            return
        e.accept()
        self.on_press()
        if not self.can_draw():
            return
        p = self._clamp(e.pos())
        if self.tool == "texto":
            self.on_text(p)
            return
        self.live = {"tipo": self.tool, "puntos": [[p.x(), p.y()]],
                     "color": self.color, "grosor": self.pen()}
        self._stab = StrokeStabilizer(self.smooth) if self.tool == "trazo" else None
        if self._stab is not None:
            self._stab.start(p.x(), p.y())
        self._cursor = None
        self.update()

    def mouseMoveEvent(self, e):
        if self.live is None:
            return
        p = self._clamp(e.pos())
        pts = self.live["puntos"]
        if self.live["tipo"] == "trazo":
            if self._stab is not None and self._stab.nivel:
                # el lapiz va detras del raton: el temblor no llega a la linea
                self._cursor = p
                p = QPointF(*self._stab.move(p.x(), p.y()))
            if math.hypot(p.x() - pts[-1][0], p.y() - pts[-1][1]) >= max(1.0, self.pen() / 3):
                pts.append([p.x(), p.y()])
        else:
            if (self.live["tipo"] in ("linea", "flecha")
                    and e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                p = self._clamp(snap_45(QPointF(*pts[0]), p))
            self.live["puntos"] = [pts[0], [p.x(), p.y()]]
        self.update()

    def mouseReleaseEvent(self, e):
        forma, self.live = self.live, None
        stab, self._stab, self._cursor = self._stab, None, None
        self.update()
        if forma is None:
            return
        pts = forma["puntos"]
        if stab is not None and stab.nivel:
            # al soltar, la linea llega hasta donde se solto
            for x, y in stab.finish():
                if math.hypot(x - pts[-1][0], y - pts[-1][1]) >= 0.5:
                    pts.append([x, y])
        if forma["tipo"] in ("flecha", "rect", "elipse", "linea"):
            if len(pts) < 2 or math.hypot(pts[-1][0] - pts[0][0],
                                          pts[-1][1] - pts[0][1]) < 3:
                return                       # un clic suelto no es una flecha
        forma["puntos"] = [[round(x, 1), round(y, 1)] for x, y in pts]
        self.on_shape(forma)

    def paint(self, p, option, widget=None):
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for f in self.shapes + ([self.live] if self.live else []):
            paint_shape(p, f)
        if self.live and self._cursor is not None:
            # el hilo: del lapiz al raton, para ver cuanto va por detras
            fin = self.live["puntos"][-1]
            hilo = QPen(QColor(255, 255, 255, 170), 0, Qt.PenStyle.DashLine)
            p.setPen(hilo)
            p.drawLine(QPointF(fin[0], fin[1]), self._cursor)
        if self.caption and self.box.height() > 0:
            self._paint_caption(p)

    def _paint_caption(self, p: QPainter):
        paint_review_caption(p, self.box.width(), self.box.height(), self.caption)


class ReviewText(QPlainTextEdit):
    """El comentario de un fotograma: Intro lo guarda, Mayus+Intro es otra linea.
    Ocupa una linea y crece con lo que se escribe, hasta cuatro: asi no le
    quita sitio al video mientras esta vacio."""
    submitted = Signal()
    LINES = (1, 4)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.textChanged.connect(self._fit)
        self._fit()

    def _fit(self):
        lineas, b = 0, self.document().begin()
        while b.isValid():
            lay = b.layout()
            lineas += max(1, lay.lineCount() if lay is not None else 1)
            b = b.next()
        lineas = max(self.LINES[0], min(self.LINES[1], lineas))
        alto = int(math.ceil(lineas * self.fontMetrics().lineSpacing()
                             + 2 * self.document().documentMargin()
                             + 2 * self.frameWidth() + 4))
        if self.minimumHeight() != alto or self.maximumHeight() != alto:
            self.setFixedHeight(alto)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def keyPressEvent(self, e):
        if (e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submitted.emit()
            # el comentario esta dicho: fuera de la caja, Espacio vuelve a ser
            # reproducir / pausar y no una letra mas
            self.clearFocus()
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        self.submitted.emit()
        super().focusOutEvent(e)


class ReviewBar(QWidget):
    """La barra del modo anotar: herramientas de dibujo, color, grosor y
    estabilizacion; y la marca de tiempo del fotograma con su comentario. Todo
    en una fila si cabe (asi el video se queda con el alto); si no, las
    herramientas arriba y el comentario debajo. No sabe de videos: avisa de lo
    que se hace y PreviewPane lo guarda."""
    toolChanged = Signal(object)            # herramienta, o None para la mano
    colorChanged = Signal(str)
    levelChanged = Signal(int)
    smoothChanged = Signal(int)             # estabilizacion del lapiz, de 0 a 100
    holdChanged = Signal(object)            # cuanto aguanta: fotogramas, o HOLD_NEXT
    exportVideo = Signal()
    undoShape = Signal()
    clearDrawing = Signal()
    commentTyped = Signal()                 # cada tecla; PreviewPane lo guarda con calma
    commentSubmitted = Signal()             # Intro o salir de la caja
    deleteHere = Signal()
    exportPdf = Signal()
    jumpTo = Signal(int)                    # ms de un comentario de la lista

    TOOLS = (("move", None, "Hand: no drawing, just look and pan"),
             ("pencil", "trazo", "Pencil: draw freehand"),
             ("line", "linea", "Straight line (hold Shift for 45\u00b0 steps)"),
             ("arrow", "flecha", "Arrow"),
             ("rect", "rect", "Rectangle"),
             ("ellipse", "elipse", "Ellipse"),
             ("text", "texto", "Text on the frame"))
    COMMENT_MIN = 680                       # lo que necesita el comentario para ir en la misma fila

    def __init__(self, parent=None):
        super().__init__(parent)
        self.caja = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.caja.setContentsMargins(6, 3, 6, 3)
        self.caja.setSpacing(4)
        self.g_tools = QWidget()
        fila = QHBoxLayout(self.g_tools)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(2)
        self.tool_group = QButtonGroup(self)
        self.tool_buttons = {}
        for icono, tool, tip in self.TOOLS:
            b = QToolButton()
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setToolTip(tip)
            themed(b, icon=icono)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.tool_group.addButton(b)
            self.tool_buttons[tool] = b
            b.clicked.connect(lambda _=False, t=tool: self.toolChanged.emit(t))
            fila.addWidget(b)
        self.tool_buttons["trazo"].setChecked(True)
        fila.addSpacing(6)
        self.color_group = QButtonGroup(self)
        self.color_buttons = {}
        for c in REVIEW_COLORS:
            b = QToolButton()
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setIcon(swatch_icon(c))
            b.setToolTip("Colour %s" % c)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.color_group.addButton(b)
            self.color_buttons[c] = b
            b.clicked.connect(lambda _=False, col=c: self.colorChanged.emit(col))
            fila.addWidget(b)
        self.color_buttons[REVIEW_COLORS[0]].setChecked(True)
        fila.addSpacing(6)
        # grosor y estabilizacion: barras con el valor dentro, como en el editor
        self.sld_level = BarSlider("Size", "%d", ancho=78)
        self.sld_level.setRange(1, REVIEW_PEN_LEVELS)
        self.sld_level.setValue(2)
        self.sld_level.setToolTip("Line thickness (and text size)")
        self.sld_level.valueChanged.connect(self.levelChanged.emit)
        fila.addWidget(self.sld_level)
        self.sld_smooth = BarSlider("Smooth", "%d", ancho=102)
        self.sld_smooth.setRange(0, 100)
        self.sld_smooth.setValue(SMOOTH_DEFAULT)
        self.sld_smooth.setToolTip("Stroke stabiliser of the pencil. 0 follows your hand exactly; "
                                   "higher, the pencil trails behind the pointer as if pulled by "
                                   "a string, so a shaky hand still draws a clean line")
        self.sld_smooth.valueChanged.connect(self.smoothChanged.emit)
        fila.addWidget(self.sld_smooth)
        # cuanto aguanta en pantalla lo anotado en un fotograma
        self.sld_hold = BarSlider("Hold", "%d f", curva=2.0, ancho=84)
        self.sld_hold.setRange(1, HOLD_BAR_MAX)
        self.sld_hold.setValue(1)
        self.sld_hold.setToolTip("How many frames the drawing and comment of this frame stay on "
                                 "screen (1: only its own frame). Drag, or double-click to type "
                                 "a number. New drawings start with what you leave here. The "
                                 "strip above the time bar shows it: drag its right edge too")
        self.sld_hold.valueChanged.connect(lambda _v: self.holdChanged.emit(self.hold()))
        fila.addWidget(self.sld_hold)
        self.b_hold_next = QToolButton()
        self.b_hold_next.setCheckable(True)
        self.b_hold_next.setAutoRaise(True)
        themed(self.b_hold_next, icon="hold_next")
        self.b_hold_next.setToolTip("Hold until the next drawing or comment (or the end of the "
                                    "video), however far it is")
        self.b_hold_next.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_hold_next.toggled.connect(self._on_hold_next)
        fila.addWidget(self.b_hold_next)
        for s in (self.sld_level, self.sld_smooth, self.sld_hold):
            s.setFixedHeight(24)
            s.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        fila.addSpacing(6)
        self.b_undo = QToolButton()
        self.b_undo.setAutoRaise(True)
        self.b_undo.setToolTip("Remove the last stroke of this frame")
        themed(self.b_undo, icon="undo")
        self.b_undo.clicked.connect(self.undoShape.emit)
        fila.addWidget(self.b_undo)
        self.b_clear = QToolButton()
        self.b_clear.setAutoRaise(True)
        self.b_clear.setToolTip("Erase the whole drawing of this frame (the comment stays)")
        themed(self.b_clear, icon="eraser")
        self.b_clear.clicked.connect(self.clearDrawing.emit)
        fila.addWidget(self.b_clear)
        for b in (self.b_undo, self.b_clear):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.g_tools.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self.g_comment = QWidget()
        fila2 = QHBoxLayout(self.g_comment)
        fila2.setContentsMargins(0, 0, 0, 0)
        fila2.setSpacing(4)
        self.lbl_stamp = QLabel("")
        self.lbl_stamp.setStyleSheet("color:%s; font-weight:bold;" % REVIEW_MARK_COLOR)
        self.lbl_stamp.setMinimumWidth(110)
        fila2.addWidget(self.lbl_stamp)
        self.txt = ReviewText()
        self.txt.setPlaceholderText("Comment on this frame…")
        self.txt.setToolTip("The comment of this frame. Enter saves it; Shift+Enter is a new line")
        self.txt.setTabChangesFocus(True)
        self.txt.textChanged.connect(self.commentTyped.emit)
        self.txt.submitted.connect(self.commentSubmitted.emit)
        fila2.addWidget(self.txt, 1)
        self.b_delete = QPushButton()
        themed(self.b_delete, icon="trash")
        self.b_delete.setToolTip("Delete: remove the comment and the drawing of this frame")
        self.b_delete.clicked.connect(self.deleteHere.emit)
        self.b_delete.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        fila2.addWidget(self.b_delete)
        self.b_pdf = QPushButton("  PDF")
        themed(self.b_pdf, icon="save")
        self.b_pdf.setToolTip("Export PDF: a picture of every frame you drew on or commented, "
                              "with its time stamp and comment (with none, the first and "
                              "last frame)")
        self.b_pdf.clicked.connect(self.exportPdf.emit)
        self.b_pdf.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        fila2.addWidget(self.b_pdf)
        self.b_video = QPushButton("  Video")
        themed(self.b_video, icon="film")
        self.b_video.setToolTip("Export video: a copy of the video with your drawings and "
                                "comments on it, each for as long as it is held, with its sound")
        self.b_video.clicked.connect(self.exportVideo.emit)
        self.b_video.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if not HAS_VIDEO_EXPORT:
            self.b_video.setEnabled(False)
            self.b_video.setToolTip("Exporting video needs Qt 6.8 or later")
        fila2.addWidget(self.b_video)
        self.b_list = QToolButton()
        self.b_list.setText("Comments")
        self.b_list.setToolTip("Every comment of this video: pick one to go to its frame")
        self.b_list.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.menu_list = QMenu(self.b_list)
        self.b_list.setMenu(self.menu_list)
        fila2.addWidget(self.b_list)
        self.caja.addWidget(self.g_tools, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.caja.addWidget(self.g_comment, 1)
        self._ajustar()

    def one_row(self) -> bool:
        return self.caja.direction() == QBoxLayout.Direction.LeftToRight

    def hold(self):
        return HOLD_NEXT if self.b_hold_next.isChecked() else self.sld_hold.value()

    def _on_hold_next(self, on: bool):
        self.sld_hold.setEnabled(not on)
        self.holdChanged.emit(self.hold())

    def set_hold(self, h):
        """Sin avisar: lo que se ve cambia porque cambia el fotograma."""
        h = clean_hold(h)
        for w in (self.sld_hold, self.b_hold_next):
            w.blockSignals(True)
        self.b_hold_next.setChecked(h == HOLD_NEXT)
        self.sld_hold.setEnabled(h != HOLD_NEXT)
        if h != HOLD_NEXT:
            if h > self.sld_hold.maximum():
                self.sld_hold.setRange(1, h)        # uno tecleado, mas largo que la barra
            self.sld_hold.setValue(h)
        for w in (self.sld_hold, self.b_hold_next):
            w.blockSignals(False)
        self.sld_hold.update()

    def _ajustar(self):
        """Una fila si cabe todo; si no, las herramientas arriba y el comentario debajo."""
        herramientas = self.g_tools.sizeHint().width()
        m = self.caja.contentsMargins()
        # el minimo es el del grupo mas ancho, no la suma: asi la ventana puede
        # estrecharse y la barra pasa a dos filas
        minimo = max(herramientas, 320) + m.left() + m.right()
        if self.minimumWidth() != minimo:
            self.setMinimumWidth(minimo)
        cabe = self.width() >= herramientas + self.COMMENT_MIN + m.left() + m.right()
        destino = (QBoxLayout.Direction.LeftToRight if cabe
                   else QBoxLayout.Direction.TopToBottom)
        if self.caja.direction() != destino:
            self.caja.setDirection(destino)
        self.caja.setSpacing(10 if cabe else 3)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._ajustar()

    def set_comment(self, texto: str):
        """Sin avisar: lo que se ve cambia porque cambia el fotograma, no porque se escriba."""
        if self.txt.toPlainText() != texto:
            self.txt.blockSignals(True)
            self.txt.setPlainText(texto)
            self.txt.blockSignals(False)

    def comment(self) -> str:
        return self.txt.toPlainText()

    def set_state(self, stamp: str, has_drawing: bool, exists: bool, n_total: int,
                  widest: str | None = None):
        self.lbl_stamp.setText(stamp)
        steady_width(self.lbl_stamp, widest or stamp, 110)
        self.b_undo.setEnabled(has_drawing)
        self.b_clear.setEnabled(has_drawing)
        self.b_delete.setEnabled(exists or bool(self.txt.toPlainText().strip()))
        self.b_pdf.setEnabled(True)              # sin anotaciones: primer y ultimo fotograma
        self.b_video.setEnabled(HAS_VIDEO_EXPORT and n_total > 0)
        self.b_list.setText("Comments (%d)" % n_total if n_total else "Comments")
        self.b_list.setEnabled(n_total > 0)

    def set_list(self, lista: list[dict]):
        self.menu_list.clear()
        for a in lista:
            texto = review_text(a)
            if len(texto) > 90:
                texto = texto[:89].rstrip() + "…"
            act = self.menu_list.addAction(texto)
            act.triggered.connect(lambda _=False, ms=a["ms"]: self.jumpTo.emit(ms))

    def set_tool(self, tool):
        b = self.tool_buttons.get(tool)
        if b is not None:
            b.setChecked(True)


def shortcut_tip(accion: str) -> str:
    """Bocadillo de un boton con su atajo de teclado debajo, en negrita."""
    titulo = VIDEO_KEYS[accion][1]
    # nobr: si no, Qt parte en dos lineas los bocadillos con formato
    return "<nobr>%s&nbsp;&nbsp;<b>%s</b></nobr>" % (titulo, SK.text(accion))


class GifPlayer(QObject):
    """Los fotogramas de un GIF animado, a demanda y ya con la edicion puesta.

    QMovie no sirve: al saltar a un fotograma ya visto devolvia otro. Aqui se
    leen en orden con QImageReader (que ya los da compuestos, a tamano
    completo) y se guardan hasta GIF_CACHE_MB; si no caben todos, volver
    atras relee desde el principio, que en un GIF es rapido.
    """
    frameShown = Signal(int)
    finished = Signal()                 # sin bucle, llego al final y se paro

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path: str | None = None
        self.count = 0
        self.size = QSize()                 # tamano original del GIF
        self.reduced = False
        self.index = -1
        self.image = QImage()               # el fotograma que se ve
        self.playing = False
        self._reader = None
        self._next = 0                      # el que daria el lector ahora
        self._frames: dict[int, QImage] = {}
        self._delays: dict[int, int] = {}
        self._bytes = 0
        self._edit = None
        self._k = 1.0
        self._scaled = QSize()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._advance)
        # bucle: el GIF entero (lo normal, como en un navegador) o un tramo de
        # fotogramas, ambos incluidos. Sin bucle se para en el ultimo
        self.loop = True
        self.range: tuple[int, int] | None = None

    def open(self, path: str, max_side: int, edit: dict | None) -> bool:
        """False si no es un GIF animado: entonces se ensena como imagen fija."""
        self.close()
        r = QImageReader(path)
        if not r.supportsAnimation() or r.imageCount() < 2:
            return False
        full = r.size()
        self._k, self._scaled, self.reduced = 1.0, QSize(), False
        if full.isValid():
            if max_side and max(full.width(), full.height()) > max_side:
                self._scaled = full.scaled(QSize(max_side, max_side),
                                           Qt.AspectRatioMode.KeepAspectRatio)
            elif full.width() * full.height() > MAX_PIXELS:
                k = (MAX_PIXELS / (full.width() * full.height())) ** 0.5
                self._scaled = QSize(max(1, int(full.width() * k)),
                                     max(1, int(full.height() * k)))
            if self._scaled.isValid():
                self._k = self._scaled.width() / full.width()
                self.reduced = True
        self.path, self.count, self.size, self._edit = path, r.imageCount(), full, edit
        self._rewind()
        return self.go(0)

    def close(self):
        self._timer.stop()
        self.playing = False
        self.path, self._reader = None, None
        self.count, self.index = 0, -1
        self.image = QImage()
        self._drop_cache()

    def set_edit(self, edit: dict | None):
        """Otra edicion: lo guardado ya no vale; se sigue en el mismo fotograma."""
        if self.path is None:
            return
        self._edit = edit
        self._drop_cache()
        self._rewind()
        self.go(max(0, self.index), reprogramar=False)

    def _drop_cache(self):
        self._frames.clear()
        self._bytes = 0

    def _rewind(self):
        self._reader = QImageReader(self.path)
        if self._scaled.isValid():
            self._reader.setScaledSize(self._scaled)
        self._next = 0

    def _frame(self, i: int) -> QImage:
        if i in self._frames:
            return self._frames[i]
        if i < self._next:
            self._rewind()                  # no estaba guardado: se relee
        img = QImage()
        while self._next <= i:
            crudo = self._reader.read()
            if crudo.isNull():
                break
            n = self._next
            self._next += 1
            self._delays[n] = self._reader.nextImageDelay()
            cabe = self._bytes + crudo.sizeInBytes() <= GIF_CACHE_MB * 1024 * 1024
            if n == i or (cabe and n not in self._frames):
                hecho = apply_edit(crudo, scaled_edit(self._edit, self._k))
                if cabe:
                    self._frames[n] = hecho
                    self._bytes += hecho.sizeInBytes()
                if n == i:
                    img = hecho
        return img

    def peek(self, i: int) -> QImage | None:
        """Un fotograma vecino, para el papel cebolla, sin mover el que se ve."""
        if not 0 <= i < self.count:
            return None
        img = self._frame(i)
        return None if img.isNull() else img

    def delay(self, i: int) -> int:
        # como los navegadores: un retardo de 0 o 10 ms se toma como 100
        d = self._delays.get(i, 100)
        return d if d > 10 else 100

    def go(self, i: int, reprogramar: bool = True) -> bool:
        if not self.count:
            return False
        i %= self.count                     # al pasar del ultimo vuelve al primero
        img = self._frame(i)
        if img.isNull():
            self.pause()
            return False
        self.index, self.image = i, img
        self.frameShown.emit(i)
        if self.playing and reprogramar:
            self._timer.start(self.delay(i))
        return True

    def bounds(self) -> tuple[int, int]:
        """Primer y ultimo fotograma de lo que se reproduce."""
        return self.range if self.range else (0, max(0, self.count - 1))

    def _next_index(self) -> int | None:
        """El fotograma que viene al reproducir; None si toca pararse."""
        desde, hasta = self.bounds()
        if self.index == hasta or self.index >= self.count - 1:
            return desde if self.loop else None
        return self.index + 1

    def _advance(self):
        siguiente = self._next_index()
        if siguiente is None:
            self.pause()
            self.finished.emit()
        else:
            self.go(siguiente)

    def play(self):
        if self.count and not self.playing:
            desde, hasta = self.bounds()
            # en el final sin bucle, o fuera del tramo: se empieza por el principio
            if (not self.loop and self.index >= hasta) or \
                    (self.range and not desde <= self.index <= hasta):
                self.go(desde, reprogramar=False)
            self.playing = True
            self._timer.start(self.delay(self.index))

    def pause(self):
        self.playing = False
        self._timer.stop()

    def toggle(self):
        self.pause() if self.playing else self.play()

    def step(self, delta: int):
        self.pause()
        self.go(self.index + delta)


NOTE_FONT_RANGE = (8, 40)             # tamano de la letra de la caja del comentario (pt)
NOTE_HEIGHTS = {False: 180, True: 80}   # alto de la caja del comentario (columna / visor)
NOTE_HEIGHT_RANGE = (40, 900)


class GripBar(QWidget):
    """Tirador bajo una caja de texto: arrastrarlo cambia su alto."""
    moved = Signal(int)                     # el alto nuevo, mientras se arrastra
    released = Signal(int)

    def __init__(self, target: QWidget, parent=None):
        super().__init__(parent)
        self.target = target
        self.setFixedHeight(9)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setToolTip("Drag to make the comment box taller or shorter")
        self._inicio = None

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        c = QColor(theme_color("dim"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        cx, cy = self.width() / 2, self.height() / 2
        for dx in (-8, -3, 2, 7):           # cuatro puntitos, como un asa
            p.drawEllipse(QPointF(cx + dx, cy), 1.3, 1.3)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._inicio = (e.globalPosition().y(), self.target.height())

    def mouseMoveEvent(self, e):
        if self._inicio is not None:
            y0, h0 = self._inicio
            lo, hi = NOTE_HEIGHT_RANGE
            self.moved.emit(int(max(lo, min(hi, h0 + e.globalPosition().y() - y0))))

    def mouseReleaseEvent(self, e):
        if self._inicio is not None:
            self._inicio = None
            self.released.emit(self.target.height())

    def mouseDoubleClickEvent(self, _e):
        self.released.emit(-1)              # doble clic: vuelve al alto de siempre


# --------------------------------------------------------------------------- #
#  Layout que fluye y paneles laterales plegables
# --------------------------------------------------------------------------- #
class FlowLayout(QLayout):
    """Widgets en fila que bajan a otra linea cuando no caben.

    Su ancho minimo es el del widget mas ancho, no la suma: asi una barra de
    casillas o de botones no obliga a una ventana grande. llenar reparte lo que
    sobra de cada linea entre sus widgets (filas de botones de una columna);
    derecha las pega al borde derecho. Con add(w, hueco) el widget lleva un
    hueco extra delante, que se pierde si cae al principio de una linea.
    """

    def __init__(self, parent=None, hspace: int = 6, vspace: int = 4,
                 llenar: bool = False, derecha: bool = False):
        super().__init__(parent)
        self._items: list[list] = []                # [item, hueco]
        self.hspace, self.vspace = hspace, vspace
        self.llenar, self.derecha = llenar, derecha
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append([item, 0])

    def add(self, widget: QWidget, hueco: int = 0):
        self.addWidget(widget)
        self._items[-1][1] = hueco

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i][0] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i)[0] if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, ancho):
        return self._colocar(QRect(0, 0, ancho, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._colocar(rect, True)

    def _visibles(self):
        return [(it, hueco) for it, hueco in self._items if not it.isEmpty()]

    def sizeHint(self):
        m = self.contentsMargins()
        visibles = self._visibles()
        ancho = sum(it.sizeHint().width() + (hueco if n else 0) + (self.hspace if n else 0)
                    for n, (it, hueco) in enumerate(visibles))
        alto = max((it.sizeHint().height() for it, _ in visibles), default=0)
        return QSize(ancho + m.left() + m.right(), alto + m.top() + m.bottom())

    def minimumSize(self):
        m = self.contentsMargins()
        visibles = self._visibles()
        ancho = max((it.minimumSize().width() for it, _ in visibles), default=0)
        alto = max((it.minimumSize().height() for it, _ in visibles), default=0)
        return QSize(ancho + m.left() + m.right(), alto + m.top() + m.bottom())

    def _colocar(self, rect: QRect, mover: bool) -> int:
        m = self.contentsMargins()
        zona = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        lineas, actual, x = [], [], 0
        for it, hueco in self._visibles():
            w = it.sizeHint().width()
            ant = (hueco + self.hspace) if actual else 0
            if actual and x + ant + w > zona.width():
                lineas.append(actual)
                actual, x, ant = [], 0, 0
            actual.append([it, x + ant, w])
            x += ant + w
        if actual:
            lineas.append(actual)
        y = zona.y()
        for n, linea in enumerate(lineas):
            alto = max(it.sizeHint().height() for it, _, _ in linea)
            usado = linea[-1][1] + linea[-1][2]
            sobra = max(0, zona.width() - usado)
            if mover:
                extra = sobra // len(linea) if self.llenar else 0
                for k, (it, x0, w) in enumerate(linea):
                    dx = extra * k + (0 if self.llenar else (sobra if self.derecha else 0))
                    h = it.sizeHint().height()
                    it.setGeometry(QRect(zona.x() + x0 + dx, y + (alto - h) // 2,
                                         w + extra, h))
            y += alto + (self.vspace if n < len(lineas) - 1 else 0)
        return y - rect.y() + m.bottom()


class RailButton(QWidget):
    """El riel de un panel lateral: una flecha para plegarlo y, ya plegado, el
    nombre del panel escrito en vertical. Todo el riel se puede pulsar."""
    clicked = Signal()
    RAIL = 22

    def __init__(self, titulo: str, hacia_fuera: str, parent=None):
        super().__init__(parent)
        self.titulo = titulo
        self.lado = hacia_fuera                 # "left" o "right": donde esta el borde de la ventana
        self.abierto = True
        self._encima = False
        self.setFixedWidth(self.RAIL)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_open(self, abierto: bool):
        self.abierto = abierto
        self.update()

    def enterEvent(self, _e):
        self._encima = True
        self.update()

    def leaveEvent(self, _e):
        self._encima = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._encima or not self.abierto:
            fondo = QColor(theme_color("border"))
            fondo.setAlpha(110 if self._encima else 50)
            p.fillRect(self.rect(), fondo)
        color = QColor(theme_color("text") if self._encima else theme_color("dim"))
        # la flecha apunta hacia donde se va a plegar el panel (hacia su borde),
        # o hacia el centro si esta plegado
        punta = (-1 if self.lado == "left" else 1) * (1 if self.abierto else -1)
        cx, cy, s = self.width() / 2, 16.0, 4.0
        d = -punta
        flecha = QPolygonF([QPointF(cx + d * s * 0.6, cy - s), QPointF(cx - d * s * 0.6, cy),
                            QPointF(cx + d * s * 0.6, cy + s)])
        p.setPen(QPen(color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(flecha)
        if not self.abierto:
            f = QFont(self.font())
            f.setPixelSize(11)
            f.setBold(True)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
            p.setFont(f)
            p.setPen(color)
            p.translate(self.width() / 2, 34)
            p.rotate(90)                        # se lee de arriba abajo
            p.drawText(QRectF(0, -self.width() / 2, max(0, self.height() - 40), self.width()),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       self.titulo)
        p.end()


class SidePanel(QWidget):
    """Un panel lateral que se pliega a un riel estrecho. El contenido se queda
    vivo, solo oculto, asi que lo que tuviera seleccionado o escrito no se pierde."""
    toggled = Signal(bool)                      # True: abierto
    requested = Signal(bool)                    # se pulso el riel: True, abrir

    def __init__(self, contenido: QWidget, titulo: str, lado: str, parent=None):
        super().__init__(parent)
        # el contenido va en un area con scroll: si la ventana es mas baja de lo
        # que pide (los botones bajan de linea al estrecharse), se desplaza en
        # vez de cortarse
        body = QScrollArea()
        body.setWidgetResizable(True)
        body.setFrameShape(QFrame.Shape.NoFrame)
        body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.setWidget(contenido)
        body.setMinimumWidth(contenido.minimumSizeHint().width() + 4)
        self.body, self.lado, self.titulo = body, lado, titulo
        self.rail = RailButton(titulo, lado)
        self.rail.clicked.connect(lambda: self.requested.emit(not self.abierto))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        if lado == "left":
            lay.addWidget(self.rail)
            lay.addWidget(body, 1)
        else:
            lay.addWidget(body, 1)
            lay.addWidget(self.rail)
        self.abierto = True
        self.ancho = 0                          # el ancho que tenia abierto
        self._sync_tip()

    def _sync_tip(self):
        self.rail.setToolTip(("Hide %s" if self.abierto else "Show %s") % self.titulo.lower())

    def set_open(self, abierto: bool):
        if abierto == self.abierto:
            return
        if not abierto:
            self.ancho = self.width()
        self.abierto = abierto
        self.body.setVisible(abierto)
        self.rail.set_open(abierto)
        self.setMaximumWidth(16777215 if abierto else RailButton.RAIL)
        self._sync_tip()
        self.toggled.emit(abierto)


# --------------------------------------------------------------------------- #
#  Traducir el comentario (espanol -> ingles) con DeepL API Free
#
#  Es lo unico de DriloBoard que sale a internet, y solo cuando pulsas el boton:
#  el texto del comentario viaja a DeepL. La clave es un secreto de este
#  ordenador: va en traduccion.json, junto a biblioteca.json pero aparte y fuera
#  de git, y nunca en la biblioteca (que se exporta y se comparte).
# --------------------------------------------------------------------------- #
TRANSLATE_FILE = DATA_DIR / "traduccion.json"
DEEPL_URL = "https://api-free.deepl.com/v2/translate"
DEEPL_KEYS_URL = "https://www.deepl.com/pro-api"
DEEPL_TIMEOUT_MS = 30000
DEEPL_ERRORS = {
    403: "DeepL rejected the key. Free keys end in \":fx\". Click Translate again to enter it again.",
    429: "DeepL says there are too many requests. Wait a moment and try again.",
    456: "The DeepL Free quota of this month (500,000 characters) is used up.",
}


def load_translate_settings() -> dict:
    try:
        crudo = json.loads(TRANSLATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return crudo if isinstance(crudo, dict) else {}


def save_translate_settings(ajustes: dict) -> bool:
    try:
        tmp = TRANSLATE_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(ajustes, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(TRANSLATE_FILE)
        return True
    except OSError:
        return False


class DeepL(QObject):
    """Una traduccion es->en a la vez; la respuesta llega por senal, sin bloquear."""
    translated = Signal(str)
    failed = Signal(str, int)                   # el aviso y el codigo HTTP (0: sin respuesta)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.net = QNetworkAccessManager(self)

    def translate(self, texto: str, clave: str):
        req = QNetworkRequest(QUrl(DEEPL_URL))
        req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        req.setRawHeader(b"Authorization", b"DeepL-Auth-Key " + clave.encode("utf-8"))
        req.setTransferTimeout(DEEPL_TIMEOUT_MS)
        cuerpo = json.dumps({"text": [texto], "source_lang": "ES", "target_lang": "EN-US",
                             "preserve_formatting": True}).encode("utf-8")
        reply = self.net.post(req, cuerpo)
        reply.finished.connect(lambda r=reply: self._reply(r))

    def _reply(self, reply: QNetworkReply):
        codigo = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) or 0
        datos = bytes(reply.readAll())
        error = reply.errorString()
        reply.deleteLater()
        if codigo == 200:
            try:
                self.translated.emit(json.loads(datos)["translations"][0]["text"])
                return
            except (ValueError, KeyError, IndexError, TypeError):
                self.failed.emit("DeepL answered with something unexpected.", codigo)
                return
        if codigo in DEEPL_ERRORS:
            self.failed.emit(DEEPL_ERRORS[codigo], codigo)
        elif codigo:
            self.failed.emit("DeepL error %d." % codigo, codigo)
        else:
            self.failed.emit("Could not reach DeepL: %s" % error, 0)


# --------------------------------------------------------------------------- #
#  Redactar el comentario (lo dictado -> texto formal) con Claude
#
#  Como el boton de traducir, pero lo hace Claude Code (el programa `claude`
#  de la terminal) con la suscripcion de Claude que ya tiene iniciada este
#  ordenador: DriloBoard no guarda ninguna clave. Se le pasa por la entrada
#  estandar el comentario, las instrucciones, el banco de frases elegido y,
#  si lo hay, un ejemplo de tu estilo; devuelve el texto redactado. Sale solo
#  texto (nada de imagenes, dibujos ni notas), y solo cuando pulsas el boton.
#  Las preferencias van en redaccion.json, junto a biblioteca.json pero aparte:
#  son de este ordenador, no de una clase.
# --------------------------------------------------------------------------- #
REWRITE_FILE = DATA_DIR / "redaccion.json"
REWRITE_TIMEOUT_MS = 180000                 # Claude suele tardar 10-20 s
REWRITE_MODELS = (("sonnet", "Sonnet (recommended)"), ("opus", "Opus (slower, finer)"),
                  ("haiku", "Haiku (fastest)"))
CLAUDE_INSTALL_URL = "https://claude.com/product/claude-code"
REWRITE_SYSTEM = ("You rewrite a teacher's dictated feedback for a student, following the "
                  "teacher's instructions in the message. Reply with the rewritten text only.")
REWRITE_DEFAULT_INSTRUCTIONS = (
    "Eres el ayudante de un profesor. El comentario que te paso lo ha dictado en voz alta "
    "para un alumno, así que trae muletillas, frases sin terminar y errores del dictado. "
    "Redáctalo de nuevo para el alumno con el mismo estilo que las frases de la tabla de "
    "comentarios: frases cortas y directas, de tú, una idea por frase, con su vocabulario "
    "técnico y sin saludos ni despedidas.\n\n"
    "Reglas:\n"
    "- Conserva exactamente el contenido y la intención: no añadas correcciones, elogios "
    "ni consejos que no estén, y no elimines ninguno.\n"
    "- No suavices ni endurezcas las críticas. Nunca cambies el sentido: lo que está mal "
    "sigue estando mal. Si una frase es ambigua, mantén su sentido más literal.\n"
    "- Cuando un punto coincida con una frase de la tabla, usa esa frase casi literal. "
    "Si no coincide con ninguna, escríbelo como si fuera una frase más de la tabla.\n"
    "- Si hay un ejemplo de estilo, imita también su tono y su extensión.\n"
    "- Corrige la ortografía y la puntuación, también la de las frases de la tabla que "
    "uses.\n"
    "- Respeta los párrafos. Devuelve solo el comentario redactado, sin comillas, "
    "títulos ni explicaciones.")


def load_rewrite_settings() -> dict:
    try:
        crudo = json.loads(REWRITE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return crudo if isinstance(crudo, dict) else {}


def save_rewrite_settings(ajustes: dict) -> bool:
    try:
        tmp = REWRITE_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(ajustes, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(REWRITE_FILE)
        return True
    except OSError:
        return False


def rewrite_instructions(ajustes: dict) -> str:
    t = ajustes.get("instructions")
    return t if isinstance(t, str) and t.strip() else REWRITE_DEFAULT_INSTRUCTIONS


def rewrite_model(ajustes: dict) -> str:
    m = ajustes.get("model")
    return m if m in dict(REWRITE_MODELS) else REWRITE_MODELS[0][0]


def rewrite_prompt(comentario: str, instrucciones: str, frases: list[dict] | None = None,
                   banco: str = "", ejemplo: str = "") -> str:
    """Lo que se le manda a Claude: instrucciones, tabla, ejemplo y comentario,
    cada cosa en su etiqueta para que no se confundan."""
    partes = ["<instrucciones>\n%s\n</instrucciones>" % instrucciones.strip()]
    filas = []
    for f in frases or []:
        titulo = (f.get("plano") or "").strip()
        texto = " ".join((f.get("texto") or "").split())
        if not texto and not titulo:
            continue
        filas.append("- %s: %s" % (titulo, texto) if titulo and texto and titulo != texto
                     else "- %s" % (texto or titulo))
    if filas:
        partes.append("<tabla_de_comentarios nombre=\"%s\">\n%s\n</tabla_de_comentarios>"
                      % (html.escape(banco or "Phrases"), "\n".join(filas)))
    if ejemplo.strip():
        partes.append("<ejemplo_de_estilo>\n%s\n</ejemplo_de_estilo>" % ejemplo.strip())
    partes.append("<comentario_dictado>\n%s\n</comentario_dictado>" % comentario.strip())
    partes.append("Devuelve solo el comentario redactado.")
    return "\n\n".join(partes)


def clean_rewrite(salida: str) -> str:
    """La respuesta sin lo que a veces la envuelve: comillas, un bloque de
    codigo o la etiqueta del comentario."""
    t = (salida or "").strip()
    m = re.fullmatch(r"```[\w-]*\n(.*?)\n?```", t, re.S)
    if m:
        t = m.group(1).strip()
    m = re.fullmatch(r"<(comentario[\w_]*)>\s*(.*?)\s*</\1>", t, re.S)
    if m:
        t = m.group(2).strip()
    if len(t) > 1 and t[0] + t[-1] in ('""', "“”", "«»"):
        t = t[1:-1].strip()
    return t


def find_claude() -> str | None:
    """Donde esta el programa `claude`. Abierta desde el Dock o el Finder, la app
    no tiene el PATH de la terminal: se miran tambien los sitios de siempre."""
    elegido = load_rewrite_settings().get("claude_path")
    if isinstance(elegido, str) and elegido and os.path.isfile(elegido):
        return elegido
    hallado = shutil.which("claude")
    if hallado:
        return hallado
    casa = Path.home()
    if sys.platform.startswith("win"):
        appdata = Path(os.environ.get("APPDATA", casa / "AppData/Roaming"))
        sitios = [casa / ".local/bin/claude.exe", appdata / "npm/claude.cmd",
                  casa / ".claude/local/claude.exe"]
    else:
        sitios = [casa / ".local/bin/claude", casa / ".claude/local/claude",
                  Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude"),
                  casa / ".npm-global/bin/claude"]
    for s in sitios:
        if s.is_file():
            return str(s)
    return None


def claude_command(programa: str, modelo: str) -> tuple[str, list[str]]:
    """La orden y sus argumentos: sin herramientas, sin MCP, sin guardar la
    sesion. Todo el texto va por la entrada estandar, nada por la linea de
    ordenes (en Windows las comillas de cmd.exe lo romperian)."""
    args = ["-p", "--output-format", "text", "--model", modelo, "--tools", "",
            "--strict-mcp-config", "--no-session-persistence",
            "--system-prompt", REWRITE_SYSTEM]
    if sys.platform.startswith("win") and programa.lower().endswith((".cmd", ".bat")):
        return "cmd.exe", ["/c", programa] + args
    return programa, args


class ClaudeRewriter(QObject):
    """Una redaccion a la vez; la respuesta llega por senal, sin bloquear."""
    rewritten = Signal(str)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc: QProcess | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._timeout)
        self._timed_out = False

    def busy(self) -> bool:
        return self.proc is not None

    def rewrite(self, prompt: str, modelo: str, programa: str | None = None):
        programa = programa or find_claude()
        if not programa:
            self.failed.emit("Claude Code is not installed on this computer, or DriloBoard "
                             "cannot find it. Install it from %s, open a terminal, run "
                             "'claude' once and sign in with your Claude account. Then "
                             "click Rewrite again." % CLAUDE_INSTALL_URL)
            return
        orden, args = claude_command(programa, modelo)
        p = QProcess(self)
        entorno = QProcessEnvironment.systemEnvironment()
        # su carpeta en el PATH (lo necesita si es el de npm, que tira de node)
        extra = [os.path.dirname(programa)]
        if not sys.platform.startswith("win"):
            extra += ["/opt/homebrew/bin", "/usr/local/bin"]
        entorno.insert("PATH", os.pathsep.join(extra + [entorno.value("PATH", "")]))
        # sin USER, Claude Code no encuentra su sesion en el Llavero de macOS
        if not sys.platform.startswith("win"):
            try:
                quien = getpass.getuser()
            except (KeyError, OSError):
                quien = ""
            for clave in ("USER", "LOGNAME"):
                if quien and not entorno.value(clave, ""):
                    entorno.insert(clave, quien)
        p.setProcessEnvironment(entorno)
        # en una carpeta neutra: que no lea el CLAUDE.md de ningun proyecto
        p.setWorkingDirectory(tempfile.gettempdir())
        p.finished.connect(self._finished)
        p.errorOccurred.connect(self._error)
        self.proc = p
        self._timed_out = False
        p.start(orden, args)
        if not p.waitForStarted(5000):
            return                              # _error ya aviso
        p.write(prompt.encode("utf-8"))
        p.closeWriteChannel()
        self._timer.start(REWRITE_TIMEOUT_MS)

    def _timeout(self):
        if self.proc is not None:
            self._timed_out = True
            self.proc.kill()

    def _take(self) -> QProcess | None:
        p, self.proc = self.proc, None
        self._timer.stop()
        if p is not None:
            p.deleteLater()
        return p

    def _error(self, err):
        if err == QProcess.ProcessError.FailedToStart and self.proc is not None:
            self._take()
            self.failed.emit("Could not start Claude Code. Check that 'claude' works in a "
                             "terminal.")

    def _finished(self, codigo: int, estado):
        p = self._take()
        if p is None:
            return
        salida = bytes(p.readAllStandardOutput()).decode("utf-8", "replace")
        errores = bytes(p.readAllStandardError()).decode("utf-8", "replace").strip()
        if self._timed_out:
            self.failed.emit("Claude did not answer in %d seconds. Try again."
                             % (REWRITE_TIMEOUT_MS // 1000))
            return
        texto = clean_rewrite(salida)
        if codigo == 0 and texto:
            self.rewritten.emit(texto)
            return
        motivo = (errores or salida).strip().splitlines()
        motivo = motivo[-1] if motivo else "no answer"
        if re.search(r"log ?in|auth|credential|api key|401", motivo, re.I):
            motivo += ("\n\nOpen a terminal, run 'claude' and sign in with your Claude "
                       "account (the subscription), then try again.")
        self.failed.emit("Claude could not rewrite the comment: %s" % motivo[:600])


class RewriteSettingsDialog(QDialog):
    """Instrucciones, ejemplo de estilo, banco de frases y modelo de Redactar."""

    def __init__(self, ajustes: dict, banco: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Rewrite with Claude — settings")
        self.resize(640, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("<b>Instructions</b> for Claude (what to do with the comment):"))
        self.txt_instr = QPlainTextEdit(rewrite_instructions(ajustes))
        lay.addWidget(self.txt_instr, 3)
        b_reset = QPushButton("Restore the default instructions")
        b_reset.clicked.connect(
            lambda: self.txt_instr.setPlainText(REWRITE_DEFAULT_INSTRUCTIONS))
        fila = QHBoxLayout()
        fila.addStretch(1)
        fila.addWidget(b_reset)
        lay.addLayout(fila)
        lay.addWidget(QLabel("<b>Style example</b>: paste a comment you wrote formally "
                             "yourself (for instance the first student's). Claude copies "
                             "its tone and length, never its content. Optional."))
        self.txt_example = QPlainTextEdit(str(ajustes.get("example") or ""))
        self.txt_example.setPlaceholderText("Optional")
        lay.addWidget(self.txt_example, 2)
        self.chk_bank = QCheckBox("Use the phrase bank chosen now (“%s”) as the table "
                                  "of comments of this exercise" % banco)
        self.chk_bank.setChecked(ajustes.get("use_bank", True) is not False)
        lay.addWidget(self.chk_bank)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Model"))
        self.cmb_model = QComboBox()
        for clave, nombre in REWRITE_MODELS:
            self.cmb_model.addItem(nombre, clave)
        self.cmb_model.setCurrentIndex(
            [k for k, _n in REWRITE_MODELS].index(rewrite_model(ajustes)))
        fila.addWidget(self.cmb_model)
        fila.addStretch(1)
        lay.addLayout(fila)
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        b_help = botones.addButton("How it works", QDialogButtonBox.ButtonRole.HelpRole)
        b_help.clicked.connect(lambda: show_help_at(self.parent(), "rewrite"))
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        lay.addWidget(botones)

    def values(self) -> dict:
        instr = self.txt_instr.toPlainText().strip()
        return {"instructions": "" if instr == REWRITE_DEFAULT_INSTRUCTIONS.strip() else instr,
                "example": self.txt_example.toPlainText().strip(),
                "use_bank": self.chk_bank.isChecked(),
                "model": self.cmb_model.currentData()}


CORNER_BUTTON = 22                      # el boton de copiar, en la esquina de la caja


def corner_copy_button(caja: QPlainTextEdit, ayuda: str) -> QToolButton:
    """Un boton pequeno de copiar dentro de la caja, arriba a la derecha. Se le
    deja su franja a la derecha para que el texto no se meta debajo."""
    b = QToolButton(caja)
    themed(b, icon="copy")
    b.setToolTip(ayuda)
    b.setAutoRaise(True)
    b.setCursor(Qt.CursorShape.ArrowCursor)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)            # la caja no pierde el cursor
    b.setFixedSize(CORNER_BUTTON, CORNER_BUTTON)
    caja.setViewportMargins(0, 0, CORNER_BUTTON + 2, 0)
    b.hide()
    return b


def place_corner_button(caja: QPlainTextEdit, b: QToolButton):
    g = caja.viewport().geometry()
    b.move(g.right() + 2, g.top() + 1)
    b.raise_()


class NoteEditor(QWidget):
    """Nota (0-10) y comentario de un archivo.

    Hay uno en la columna derecha y otro debajo de cada visor (la vista previa
    y la ventana grande). Todos guardan a traves de la ventana principal
    (host.store_note), que lleva el deshacer y avisa a los demas editores que
    ensenen el mismo archivo. compact: una sola fila, para debajo de un visor.
    """

    def __init__(self, host, compact: bool = False, parent=None):
        super().__init__(parent)
        self.host = host
        self.compact = compact
        self.path: str | None = None
        self._loading = False
        self.say = lambda texto: host.statusBar().showMessage(texto, 3000)

        self.spn = QDoubleSpinBox()
        # un paso por debajo de 0 es "sin nota": se ve como una raya
        self.spn.setRange(-0.5, GRADE_MAX)
        self.spn.setDecimals(2)
        self.spn.setSingleStep(0.5)
        self.spn.setSpecialValueText("—")
        self.spn.setValue(-0.5)
        self.spn.setToolTip("From 0 to %s, decimals allowed. Arrow down "
                            "below 0 (or Clear) for no grade." % format_grade(GRADE_MAX))
        self.spn.valueChanged.connect(self._typed)
        self.spn.editingFinished.connect(self.commit)

        self.txt = QPlainTextEdit()
        self.txt.setPlaceholderText("Comment…")
        self.txt.setTabChangesFocus(True)
        self.txt.textChanged.connect(self._typed)
        self.txt.textChanged.connect(self._sync_copy)
        self.txt.textChanged.connect(self._sync_translate)
        self.txt.textChanged.connect(self._sync_rewrite)

        self.b_reset = QPushButton("" if compact else "  Reset grade")
        themed(self.b_reset, icon="reset")
        if compact:
            self.b_reset.setFixedWidth(30)
        self.b_reset.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_reset.clicked.connect(self.reset_grade)
        self.spn.valueChanged.connect(self._sync_reset)
        self.b_clear = QPushButton("Clear")
        self.b_clear.setToolTip("Remove the grade and the comment of this file")
        self.b_clear.clicked.connect(self.clear)
        # copiar va dentro de cada caja, en la esquina: deja su sitio a Redactar
        self.b_copy = corner_copy_button(self.txt, "Copy the comment to the clipboard")
        self.b_copy.clicked.connect(self.copy)
        self.b_translate = QPushButton("" if compact else "  Translate to EN")
        themed(self.b_translate, icon="translate")
        self.b_translate.setToolTip("Translate the comment (or the selected text) from Spanish "
                                    "to English with DeepL. The text is sent to DeepL.\n"
                                    "Right-click to change or forget the DeepL key.")
        self.b_translate.clicked.connect(self.translate_comment)
        self.b_translate.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.b_translate.customContextMenuRequested.connect(self._key_menu)
        self.deepl = DeepL(self)
        self.deepl.translated.connect(self._translated)
        self.deepl.failed.connect(self._translate_failed)
        self._translating = None            # (archivo, texto, seleccion o None) mientras espera
        self.b_rewrite = QPushButton("" if compact else "  Rewrite formally")
        themed(self.b_rewrite, icon="rewrite")
        self.b_rewrite.setToolTip("Rewrite the dictated comment (or the selected text) as formal "
                                  "feedback with Claude, using the phrase bank and your style "
                                  "example. The text is sent to Anthropic through Claude Code "
                                  "and your Claude subscription.\n"
                                  "Right-click for the instructions, the example and the model.")
        self.b_rewrite.clicked.connect(self.rewrite_comment)
        self.b_rewrite.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.b_rewrite.customContextMenuRequested.connect(self._rewrite_menu)
        self.rewriter = ClaudeRewriter(self)
        self.rewriter.rewritten.connect(self._rewritten)
        self.rewriter.failed.connect(self._rewrite_failed)
        self._rewriting = None              # como _translating, mientras Claude redacta
        self.b_font_up = QPushButton("A+")
        self.b_font_down = QPushButton("A\u2212")
        self.b_para = QPushButton("\u00b6" if compact else "\u00b6  Paragraph")
        self.b_font_up.setToolTip("Bigger text in the comment boxes (Ctrl + mouse wheel too)")
        self.b_font_down.setToolTip("Smaller text in the comment boxes")
        self.b_para.setToolTip("Start a new line where the cursor is")
        self.b_font_up.clicked.connect(lambda: host.bump_note_font(1))
        self.b_font_down.clicked.connect(lambda: host.bump_note_font(-1))
        self.b_para.clicked.connect(self.add_paragraph)
        for b in (self.b_font_up, self.b_font_down, self.b_para):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)    # la caja no pierde el cursor
        for b in (self.b_font_up, self.b_font_down):
            b.setMinimumWidth(32)
        self.txt.viewport().installEventFilter(self)
        self.b_bank = QPushButton("" if compact else "  Phrases")
        themed(self.b_bank, icon="bank")
        self.b_bank.setToolTip("Comment bank: ready-made phrases to add to the comment (%s)"
                               % SK.text("bank"))
        self.b_bank.clicked.connect(lambda: host.toggle_bank(self))
        for w in (self.txt, self.spn):          # el banco escribe en el ultimo que tocaste
            w.installEventFilter(self)

        # el comentario general del alumno: de su carpeta, no de un archivo
        self.gen_folder: str | None = None
        self._gen_loading = False
        self.gen = QPlainTextEdit()
        self.gen.setTabChangesFocus(True)
        self.gen.setToolTip("General comment for the whole student (the folder), not for "
                            "one file. Click a folder without choosing a file to write only here.")
        self.gen.textChanged.connect(self._gen_typed)
        self.gen.textChanged.connect(self._sync_copy)
        self.b_copy_gen = corner_copy_button(self.gen,
                                             "Copy the general comment to the clipboard")
        self.b_copy_gen.clicked.connect(self.copy_general)
        self.gen.installEventFilter(self)
        self.gen.viewport().installEventFilter(self)
        self.lbl_gen = QLabel("General comment")
        self.lbl_gen.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        themed(self.lbl_gen, css="color:%(dim)s; font-size:11px;")
        self._box = self.txt                    # la caja que tocaste ultimo: ahi escribe el banco

        self.lbl_file = QLabel("")
        # un nombre largo no debe ensanchar la columna: se recorta (el
        # nombre entero va en el tooltip)
        self.lbl_file.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        themed(self.lbl_file, css="color:%(dim)s; font-size:11px;")
        # el alto de la caja lo elige el usuario con el tirador, y vale para
        # todos los editores del mismo tipo
        self.grip = GripBar(self.txt)
        self.grip.moved.connect(lambda h: host.set_note_height(compact, h, guardar=False))
        self.grip.released.connect(lambda h: host.set_note_height(compact, h))
        self.txt.setFixedHeight(host.note_height(compact))
        self.size_general(host.note_height(compact))
        general = QVBoxLayout()
        general.setSpacing(1)
        general.addWidget(self.lbl_gen)
        general.addWidget(self.gen)
        if compact:
            # debajo de un visor: todo en una fila, el comentario en dos lineas
            lay = QHBoxLayout(self)
            lay.setContentsMargins(6, 3, 6, 3)
            lay.addWidget(QLabel("Grade"))
            lay.addWidget(self.spn)
            lay.addWidget(QLabel("/ %s" % format_grade(GRADE_MAX)))
            lay.addWidget(self.b_reset)
            lay.addSpacing(6)
            caja = QVBoxLayout()
            caja.setSpacing(0)
            caja.addWidget(self.txt)
            caja.addWidget(self.grip)
            lay.addLayout(caja, 1)
            lay.addSpacing(4)
            lay.addLayout(general, 1)
            col = QGridLayout()             # 2 x 2: cuatro en columna harian la fila mas alta
            col.setSpacing(2)
            col.addWidget(self.b_bank, 0, 0)
            col.addWidget(self.b_translate, 0, 1)
            col.addWidget(self.b_rewrite, 1, 0)
            col.addWidget(self.b_clear, 1, 1)
            lay.addLayout(col)
            col3 = QGridLayout()
            col3.setSpacing(2)
            col3.addWidget(self.b_font_up, 0, 0)
            col3.addWidget(self.b_font_down, 0, 1)
            col3.addWidget(self.b_para, 1, 0, 1, 2)
            lay.addLayout(col3)
            self.lbl_file.hide()
        else:
            lay = QVBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(self.lbl_file)
            row = QHBoxLayout()
            row.addWidget(QLabel("Grade"))
            row.addWidget(self.spn)
            row.addWidget(QLabel("/ %s" % format_grade(GRADE_MAX)))
            row.addStretch(1)
            row.addWidget(self.b_clear)
            lay.addLayout(row)
            lay.addWidget(self.txt)
            lay.addWidget(self.grip)
            lay.addLayout(general)
            fila = FlowLayout(llenar=True)
            fila.addWidget(self.b_bank)
            fila.addWidget(self.b_translate)
            fila.addWidget(self.b_rewrite)
            fila.addWidget(self.b_reset)     # junto a la nota no cabe sin ensanchar la columna
            fila.addWidget(self.b_para)
            fila.addWidget(self.b_font_down)
            fila.addWidget(self.b_font_up)
            lay.addLayout(fila)

        # se guarda al dejar de escribir un momento: un paso de deshacer por
        # pausa, no uno por letra
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(800)
        self.timer.timeout.connect(self.commit)
        self.gen_timer = QTimer(self)
        self.gen_timer.setSingleShot(True)
        self.gen_timer.setInterval(800)
        self.gen_timer.timeout.connect(self.commit_general)
        host.note_editors.append(self)
        self.apply_font(host.note_font_pt())
        self.load(None)

    def apply_font(self, pt: int):
        if pt > 0:
            for caja in (self.txt, self.gen):
                f = QFont(caja.font())
                f.setPointSize(pt)
                caja.setFont(f)

    def size_general(self, h: int):
        """La caja general, a la altura de la del archivo (menos su rotulo)."""
        self.gen.setFixedHeight(max(28, h - self.lbl_gen.sizeHint().height() + 6))

    def active_box(self) -> QPlainTextEdit:
        """Donde escriben el banco y el boton de parrafo: la caja que tocaste
        ultimo, o la que se puede usar si la otra esta apagada."""
        if self._box is self.gen and self.gen.isEnabled():
            return self.gen
        if not self.txt.isEnabled() and self.gen.isEnabled():
            return self.gen
        return self.txt

    def can_write(self) -> bool:
        return self.active_box().isEnabled()

    def add_paragraph(self):
        """Un parrafo nuevo: un salto de linea donde esta el cursor."""
        caja = self.active_box()
        if not caja.isEnabled():
            return
        c = caja.textCursor()
        c.insertText("\n")
        caja.setTextCursor(c)
        caja.setFocus()

    # --- el comentario general (de la carpeta del alumno) --------------------
    def load_general(self):
        """Ensena el comentario general del alumno que toca, sin guardar nada."""
        self.gen_timer.stop()
        destino = getattr(self.host, "general_target", lambda p: None)(self.path)
        self.gen_folder = destino
        self._gen_loading = True
        self.gen.setPlainText(self.host.folder_comment_of(destino) if destino else "")
        self.gen.moveCursor(QTextCursor.MoveOperation.End)
        self._gen_loading = False
        self.gen.setEnabled(destino is not None)
        self._sync_copy()
        if destino is None:
            self.lbl_gen.setText("General comment")
            self.gen.setPlaceholderText("Choose one student folder…")
            self.lbl_gen.setToolTip("")
        else:
            nombre = "this student" if _blind else os.path.basename(os.path.normpath(destino))
            self.lbl_gen.setText("General comment \u00b7 %s" % nombre)
            self.gen.setPlaceholderText("General comment for %s…" % nombre)
            self.lbl_gen.setToolTip("" if _blind else destino)

    def sync_general(self):
        """Si el alumno ha cambiado (otra carpeta elegida), guarda y cambia."""
        destino = getattr(self.host, "general_target", lambda p: None)(self.path)
        if destino != self.gen_folder:
            self.commit_general()
            self.load_general()

    def _gen_typed(self, *_):
        if not self._gen_loading:
            self.gen_timer.start()

    def commit_general(self):
        self.gen_timer.stop()
        if self.gen_folder:
            self.host.store_folder_comment(self.gen_folder,
                                           self.gen.toPlainText().rstrip(), self)

    def load(self, path: str | None):
        """Ensena lo guardado de 'path', sin guardar nada."""
        self.timer.stop()
        self.path = path
        n = self.host.note_of(path) or {}
        self._loading = True
        self.spn.setValue(n.get("grade", -0.5))
        self.txt.setPlainText(n.get("comment", ""))
        self.txt.moveCursor(QTextCursor.MoveOperation.End)   # para seguir escribiendo
        self._loading = False
        for wd in (self.spn, self.txt, self.b_clear):
            wd.setEnabled(path is not None)
        self._sync_reset()
        self.load_general()
        self._sync_copy()
        self._sync_translate()
        self._sync_rewrite()
        self.show_file_label()

    def show_file_label(self):
        """El rotulo del archivo; en modo ciego no dice cual es."""
        path = self.path
        self.lbl_file.setText(
            "Choose a file to grade or comment on it" if not path
            else shown_name(path) or "Blind marking: name hidden")
        self.lbl_file.setToolTip("" if _blind else path or "")

    def set_path(self, path: str | None):
        """Pasa a otro archivo, guardando antes lo escrito en el anterior."""
        if path != self.path:
            self.commit()
            self.load(path)

    def detach(self):
        """Se suelta sin guardar (deshacer, importar): lo que ensena ya no vale."""
        self.timer.stop()
        self.gen_timer.stop()
        self.path = None
        self.gen_folder = None

    def _typed(self, *_):
        if not self._loading:
            self.timer.start()

    def value(self) -> dict:
        nueva = {}
        g = self.spn.value()
        if g >= 0:
            nueva["grade"] = round(g, 2)
        comentario = self.txt.toPlainText().rstrip()
        if comentario.strip():
            nueva["comment"] = comentario
        return nueva

    def commit(self):
        """Pasa a la biblioteca lo escrito, si ha cambiado."""
        self.timer.stop()
        if self.path:
            self.host.store_note(self.path, self.value(), self)
        self.commit_general()

    def clear(self):
        self._loading = True
        self.spn.setValue(-0.5)
        self.txt.clear()
        self._loading = False
        self.commit()

    def _sync_reset(self, *_):
        self.b_reset.setEnabled(self.path is not None and self.spn.value() >= 0)
        self.b_reset.setToolTip("Reset the grade of this file; the comment stays (%s)"
                                % SK.text("grade_reset"))

    def reset_grade(self) -> bool:
        """Quita la nota del archivo y deja el comentario. Un paso de deshacer."""
        if self.path is None or self.spn.value() < 0:
            return False
        self._loading = True
        self.spn.setValue(-0.5)
        self._loading = False
        self.commit()
        self._sync_reset()
        self.say("Grade reset (Ctrl+Z to undo).")
        return True

    def _sync_copy(self):
        for b, caja, hay in ((self.b_copy, self.txt, self.path is not None),
                             (self.b_copy_gen, self.gen, self.gen.isEnabled())):
            si = hay and bool(caja.toPlainText().strip())
            b.setEnabled(si)
            b.setVisible(si)                # vacia, la esquina no ensena nada
            place_corner_button(caja, b)

    def copy_general(self):
        texto = self.gen.toPlainText().strip()
        if texto:
            QApplication.clipboard().setText(texto)
            self.say("General comment copied to the clipboard.")

    def copy(self):
        """El comentario tal cual se ve, aunque aun no se haya guardado."""
        texto = self.txt.toPlainText().strip()
        if texto:
            QApplication.clipboard().setText(texto)
            self.say("Comment copied to the clipboard.")

    def _sync_translate(self):
        self.b_translate.setEnabled(self.path is not None and self._translating is None
                                    and bool(self.txt.toPlainText().strip()))

    # Los tres dialogos van aparte para poder sustituirlos en las pruebas
    def _ask_notice(self) -> bool:
        return QMessageBox.question(
            self, APP_NAME,
            "Translating sends the text of the comment to DeepL (deepl.com). The Free "
            "plan does not promise that DeepL will not keep it, so do not use it with "
            "anything you should not share.\n\nSend it?") == QMessageBox.StandardButton.Yes

    def _ask_key(self) -> str:
        clave, ok = QInputDialog.getText(
            self, APP_NAME,
            "Your DeepL API Free key (it ends in \":fx\").\nGet one at %s\n"
            "It is kept only on this computer." % DEEPL_KEYS_URL,
            QLineEdit.EchoMode.Password)
        return clave.strip() if ok else ""

    def _warn(self, texto: str):
        QMessageBox.warning(self, APP_NAME, texto)

    def _build_key_menu(self) -> QMenu:
        menu = QMenu(self.b_translate)
        menu.addAction("Change DeepL key…", self.change_key)
        olvidar = menu.addAction("Forget DeepL key", self.forget_key)
        olvidar.setEnabled(bool(load_translate_settings().get("deepl_key")))
        return menu

    def _key_menu(self, pos):
        self._build_key_menu().exec(self.b_translate.mapToGlobal(pos))

    def change_key(self):
        """Pide una clave nueva y sustituye la guardada (si cancelas, no cambia nada)."""
        clave = self._ask_key()
        if not clave:
            return
        ajustes = load_translate_settings()
        ajustes["deepl_key"] = clave
        if save_translate_settings(ajustes):
            self.say("DeepL key saved.")
        else:
            self._warn("Could not save the DeepL key.")

    def forget_key(self):
        ajustes = load_translate_settings()
        if ajustes.pop("deepl_key", None) is None:
            return
        if save_translate_settings(ajustes):
            self.say("DeepL key forgotten. Translate will ask for a new one.")
        else:
            self._warn("Could not forget the DeepL key.")

    def translate_comment(self):
        """Traduce la seleccion, o todo el comentario, del espanol al ingles."""
        if not self.path or self._translating is not None:
            return
        cur = self.txt.textCursor()
        parcial = cur.hasSelection()
        texto = cur.selectedText().replace(" ", "\n") if parcial \
            else self.txt.toPlainText()
        if not texto.strip():
            return
        ajustes = load_translate_settings()
        if not ajustes.get("notice_accepted"):
            if not self._ask_notice():
                return
            ajustes["notice_accepted"] = True
            save_translate_settings(ajustes)
        clave = str(ajustes.get("deepl_key") or "")
        if not clave:
            clave = self._ask_key()
            if not clave:
                return
            ajustes["deepl_key"] = clave
            save_translate_settings(ajustes)
        # lo escrito entre tanto no se pisa: se compara al volver
        self._translating = (self.path, self.txt.toPlainText(),
                             (cur.selectionStart(), cur.selectionEnd()) if parcial else None)
        self.b_translate.setText("" if self.compact else "  Translating…")
        self._sync_translate()
        self.say("Translating…")
        self.deepl.translate(texto, clave)

    def _translate_done(self):
        """Vuelve el boton a su estado; devuelve lo que esperaba (o None)."""
        espera, self._translating = self._translating, None
        self.b_translate.setText("" if self.compact else "  Translate to EN")
        self._sync_translate()
        return espera

    def _translated(self, ingles: str):
        espera = self._translate_done()
        if espera is None:
            return
        path, antes, parcial = espera
        if path != self.path or self.txt.toPlainText() != antes:
            self.say("The comment changed while translating: translation discarded.")
            return
        # el texto no ha cambiado, asi que la seleccion de entonces sigue valiendo
        c = self.txt.textCursor()
        if parcial:
            c.setPosition(parcial[0])
            c.setPosition(parcial[1], QTextCursor.MoveMode.KeepAnchor)
        else:
            c.select(QTextCursor.SelectionType.Document)
        c.insertText(ingles)
        self.txt.setTextCursor(c)
        self.say("Translated to English (Ctrl+Z to undo).")

    def _translate_failed(self, aviso: str, codigo: int):
        if self._translate_done() is None:
            return
        if codigo == 403:                       # una clave mala no se queda guardada
            ajustes = load_translate_settings()
            ajustes.pop("deepl_key", None)
            save_translate_settings(ajustes)
        self.say("Translation failed.")
        self._warn(aviso)

    # ---------------- redactar con Claude --------------------------------- #
    def _sync_rewrite(self):
        self.b_rewrite.setEnabled(self.path is not None and self._rewriting is None
                                  and bool(self.txt.toPlainText().strip()))

    def _ask_rewrite_notice(self) -> bool:
        return QMessageBox.question(
            self, APP_NAME,
            "Rewrite sends the text of the comment, your instructions, your style example "
            "and the phrases of the chosen bank to Anthropic, through Claude Code and your "
            "Claude subscription. Images, drawings and grades are not sent. Do not put "
            "students' names in the comment if you do not want them to leave this "
            "computer.\n\nSend it?") == QMessageBox.StandardButton.Yes

    def _rewrite_settings_dialog(self, ajustes: dict) -> dict | None:
        banco = getattr(self.host, "bank_store", None)
        d = RewriteSettingsDialog(ajustes, banco.name if banco else "Phrases", self)
        return d.values() if d.exec() == QDialog.DialogCode.Accepted else None

    def _build_rewrite_menu(self) -> QMenu:
        menu = QMenu(self.b_rewrite)
        menu.addAction("Instructions, style example and model…", self.rewrite_settings)
        menu.addAction("How it works", lambda: show_help_at(self.window(), "rewrite"))
        return menu

    def _rewrite_menu(self, pos):
        self._build_rewrite_menu().exec(self.b_rewrite.mapToGlobal(pos))

    def rewrite_settings(self):
        ajustes = load_rewrite_settings()
        nuevos = self._rewrite_settings_dialog(ajustes)
        if nuevos is None:
            return
        ajustes.update(nuevos)
        if save_rewrite_settings(ajustes):
            self.say("Rewrite settings saved.")
        else:
            self._warn("Could not save the rewrite settings.")

    def rewrite_prompt_now(self, texto: str) -> tuple[str, str]:
        """El mensaje para Claude y el modelo, con las preferencias de ahora."""
        ajustes = load_rewrite_settings()
        banco = getattr(self.host, "bank_store", None)
        usar = banco is not None and ajustes.get("use_bank", True) is not False
        return (rewrite_prompt(texto, rewrite_instructions(ajustes),
                               banco.phrases if usar else None,
                               banco.name if usar else "",
                               str(ajustes.get("example") or "")),
                rewrite_model(ajustes))

    def rewrite_comment(self):
        """Redacta en formal la seleccion, o todo el comentario."""
        if not self.path or self._rewriting is not None:
            return
        cur = self.txt.textCursor()
        parcial = cur.hasSelection()
        texto = cur.selectedText().replace("\u2029", "\n") if parcial \
            else self.txt.toPlainText()
        if not texto.strip():
            return
        ajustes = load_rewrite_settings()
        if not ajustes.get("notice_accepted"):
            if not self._ask_rewrite_notice():
                return
            ajustes["notice_accepted"] = True
            save_rewrite_settings(ajustes)
        prompt, modelo = self.rewrite_prompt_now(texto)
        self._rewriting = (self.path, self.txt.toPlainText(),
                           (cur.selectionStart(), cur.selectionEnd()) if parcial else None)
        self.b_rewrite.setText("" if self.compact else "  Rewriting…")
        self._sync_rewrite()
        self.say("Claude is rewriting the comment…")
        self.rewriter.rewrite(prompt, modelo)

    def _rewrite_done(self):
        espera, self._rewriting = self._rewriting, None
        self.b_rewrite.setText("" if self.compact else "  Rewrite formally")
        self._sync_rewrite()
        return espera

    def _rewritten(self, formal: str):
        espera = self._rewrite_done()
        if espera is None:
            return
        path, antes, parcial = espera
        if path != self.path or self.txt.toPlainText() != antes:
            self.say("The comment changed while Claude was rewriting it: rewrite discarded.")
            return
        c = self.txt.textCursor()
        if parcial:
            c.setPosition(parcial[0])
            c.setPosition(parcial[1], QTextCursor.MoveMode.KeepAnchor)
        else:
            c.select(QTextCursor.SelectionType.Document)
        c.insertText(formal)
        self.txt.setTextCursor(c)
        self.say("Rewritten by Claude (Ctrl+Z gives back what you dictated).")

    def _rewrite_failed(self, aviso: str):
        if self._rewrite_done() is None:
            return
        self.say("Rewrite failed.")
        self._warn(aviso)

    def focus_grade(self):
        self.spn.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.spn.selectAll()

    def eventFilter(self, obj, e):
        if (obj is self.spn and e.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and QKeySequence(e.keyCombination()) == QKeySequence(SK.seq("grade_reset"))):
            # en la caja de la nota la tecla no se escribe: borra la nota
            if e.type() == QEvent.Type.KeyPress:
                self.reset_grade()
            e.accept()
            return True
        if e.type() == QEvent.Type.Resize and obj in (self.txt, self.gen):
            place_corner_button(obj, self.b_copy if obj is self.txt else self.b_copy_gen)
        if e.type() == QEvent.Type.FocusIn:
            if obj is self.gen:
                self._box = self.gen
            elif obj is self.txt:
                self._box = self.txt
        if e.type() == QEvent.Type.FocusIn and hasattr(self.host, "note_focused"):
            self.host.note_focused(self)
        if (e.type() == QEvent.Type.Wheel and obj is self.txt.viewport()
                and e.modifiers() & Qt.KeyboardModifier.ControlModifier
                and hasattr(self.host, "bump_note_font")):
            self.host.bump_note_font(1 if e.angleDelta().y() > 0 else -1)
            return True
        return False

    def insert_text(self, texto: str) -> bool:
        """Mete una frase donde esta el cursor y salta a la linea siguiente,
        para que la proxima frase empiece debajo."""
        texto = (texto or "").rstrip(" \t\n")
        caja = self.active_box()
        if not caja.isEnabled() or not texto:
            return False
        c = caja.textCursor()
        doc = caja.toPlainText()
        antes = doc[c.position() - 1] if c.position() > 0 else ""
        despues = doc[c.position()] if c.position() < len(doc) else ""
        if antes and not antes.isspace() and not texto[:1].isspace():
            texto = " " + texto
        c.insertText(texto if despues == "\n" else texto + "\n")
        if despues == "\n":                    # ya habia un salto: se pasa por encima
            c.movePosition(QTextCursor.MoveOperation.NextCharacter)
        caja.setTextCursor(c)
        caja.ensureCursorVisible()
        return True

    def insert_paragraph(self) -> bool:
        caja = self.active_box()
        if not caja.isEnabled():
            return False
        c = caja.textCursor()
        while c.position() > 0 and caja.toPlainText()[c.position() - 1] == " ":
            c.deletePreviousChar()              # sin espacios colgando al final de la linea
        c.insertText("\n")
        caja.setTextCursor(c)
        caja.ensureCursorVisible()
        return True


# --------------------------------------------------------------------------- #
#  Banco de frases para los comentarios (lo de Feedback 3000)
#
#  Frases hechas en dos columnas, con titulo, categoria y color. Un clic y van
#  al comentario del archivo; los {} piden el dato al insertarlas. Se guardan
#  en frases.json, junto a biblioteca.json pero aparte: son tuyas, no de una
#  clase. El formato de cada frase es el de Feedback 3000, asi que sus
#  exportaciones (feedback3000_*.json) se importan tal cual y al reves.
# --------------------------------------------------------------------------- #
BANK_FILE = DATA_DIR / "frases.json"
# clave, nombre, fondo, borde (los de Feedback 3000)
BANK_COLORS = (("white", "White", "#ffffff", "#e2e8f0"),
               ("info", "Blue", "#e0f2fe", "#7dd3fc"),
               ("success", "Green", "#dcfce7", "#86efac"),
               ("warning", "Yellow", "#fef9c3", "#fde047"),
               ("error", "Red", "#fee2e2", "#fca5a5"),
               ("purple", "Purple", "#f3e8ff", "#d8b4fe"),
               ("pink", "Pink", "#fce7f3", "#f9a8d4"),
               ("orange", "Orange", "#ffedd5", "#fdba74"),
               ("gray", "Grey", "#f1f5f9", "#cbd5e1"))
BANK_COLOR = {k: (bg, borde) for k, _n, bg, borde in BANK_COLORS}
PHRASE_INK = "#1e293b"                  # las tarjetas son claras en los dos temas
PHRASE_ROLE = Qt.ItemDataRole.UserRole + 11
BLANK = "___"                           # lo que queda de un {} sin rellenar


def clean_phrase(d) -> dict | None:
    """Una frase valida, o None. Tolera exportaciones con huecos o erratas."""
    if not isinstance(d, dict):
        return None
    plano = str(d.get("plano") or "").strip()
    texto = d.get("texto")
    if not isinstance(texto, str):
        texto = ""
    if not plano and not texto.strip():
        return None
    color = d.get("color")
    return {"plano": plano, "texto": texto, "tag": str(d.get("tag") or "").strip(),
            "col": 2 if d.get("col") in (2, "2") else 1,
            "color": color if color in BANK_COLOR else "white"}


def clean_phrases(crudo) -> list[dict]:
    return [f for f in (clean_phrase(x) for x in (crudo if isinstance(crudo, list) else []))
            if f is not None]


def bank_name_from_file(path: str) -> str:
    """feedback3000_ESP.json -> ESP."""
    stem = Path(path).stem
    nombre = re.sub(r"^feedback\s*3000[\s_-]*", "", stem, flags=re.I).strip(" _-")
    return nombre or stem or "Phrases"


def fill_blanks(texto: str, ask) -> str | None:
    """Rellena cada {} con lo que devuelva ask(n, total); None la cancela."""
    partes = texto.split("{}")
    out = partes[0]
    for n, resto in enumerate(partes[1:], 1):
        valor = ask(n, len(partes) - 1)
        if valor is None:
            return None
        out += (valor.strip() or BLANK) + resto
    return out


def phrase_html(f: dict) -> str:
    tag = ('<span style="background-color:rgba(0,0,0,0.09); font-size:8pt; '
           'font-weight:bold;">&nbsp;%s&nbsp;</span>&nbsp; ' % html.escape(f["tag"])
           if f.get("tag") else "")
    titulo = "<b>%s</b>" % html.escape(f["plano"]) if f.get("plano") else ""
    texto = html.escape(f.get("texto", "").replace("{}", BLANK)).replace("\n", "<br>")
    raya = ' <span style="color:#94a3b8;">—</span> ' if titulo and texto.strip() else ""
    return '<div style="color:%s;">%s%s%s%s</div>' % (PHRASE_INK, tag, titulo, raya, texto)


class PhraseBank(QObject):
    """Los bancos de frases (uno por idioma, por asignatura...) y el elegido."""
    changed = Signal()

    def __init__(self, path: Path | None = None):
        super().__init__()
        self.path = Path(path) if path else BANK_FILE
        self.banks: list[dict] = []
        self.current = 0
        self.load()

    def load(self):
        crudo = None
        try:
            if self.path.exists():
                crudo = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            crudo = None
        if isinstance(crudo, list):             # un banco suelto, como Feedback 3000
            crudo = {"banks": [{"name": "Phrases", "phrases": crudo}]}
        bancos = []
        for b in (crudo or {}).get("banks", []) if isinstance(crudo, dict) else []:
            if isinstance(b, dict):
                bancos.append({"name": str(b.get("name") or "Phrases").strip() or "Phrases",
                               "phrases": clean_phrases(b.get("phrases"))})
        self.banks = bancos or [{"name": "Phrases", "phrases": []}]
        cur = (crudo or {}).get("current", 0) if isinstance(crudo, dict) else 0
        self.current = cur if isinstance(cur, int) and 0 <= cur < len(self.banks) else 0

    def save(self):
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"current": self.current, "banks": self.banks},
                                      indent=1, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def _done(self):
        self.save()
        self.changed.emit()

    @property
    def name(self) -> str:
        return self.banks[self.current]["name"]

    @property
    def phrases(self) -> list[dict]:
        return self.banks[self.current]["phrases"]

    def set_phrases(self, frases: list[dict]):
        self.banks[self.current]["phrases"] = [dict(f) for f in frases]
        self._done()

    def tags(self) -> list[str]:
        return sorted({f["tag"] for f in self.phrases if f.get("tag")}, key=str.lower)

    def names(self) -> list[str]:
        return [b["name"] for b in self.banks]

    def unique_name(self, nombre: str) -> str:
        usados = {n.lower() for n in self.names()}
        nombre = nombre.strip() or "Phrases"
        if nombre.lower() not in usados:
            return nombre
        n = 2
        while ("%s (%d)" % (nombre, n)).lower() in usados:
            n += 1
        return "%s (%d)" % (nombre, n)

    def select(self, i: int):
        if 0 <= i < len(self.banks) and i != self.current:
            self.current = i
            self._done()

    def add_bank(self, nombre: str, frases: list | None = None) -> int:
        self.banks.append({"name": self.unique_name(nombre), "phrases": clean_phrases(frases)})
        self.current = len(self.banks) - 1
        self._done()
        return self.current

    def rename(self, nombre: str):
        nombre = nombre.strip()
        if nombre and nombre != self.name:
            self.banks[self.current]["name"] = nombre
            self._done()

    def delete_bank(self):
        del self.banks[self.current]
        if not self.banks:
            self.banks = [{"name": "Phrases", "phrases": []}]
        self.current = min(self.current, len(self.banks) - 1)
        self._done()

    def index_of(self, nombre: str) -> int | None:
        for i, n in enumerate(self.names()):
            if n.lower() == nombre.strip().lower():
                return i
        return None


def tinted_icon(kind: str, color: str, size: int = 16) -> QPixmap:
    """Un icono de tool_icon pintado de un color fijo (sobre las tarjetas claras)."""
    pm = tool_icon(kind, size).pixmap(size, size)
    p = QPainter(pm)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(pm.rect(), QColor(color))
    p.end()
    return pm


class PhraseDelegate(QStyledItemDelegate):
    """Cada frase como una tarjeta de color: casilla, texto, lapiz y papelera."""
    PAD = 8
    ICON = 16

    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def _rect(self, rect: QRect) -> QRect:
        return rect.adjusted(2, 2, -4, -3)

    def zones(self, rect: QRect) -> dict:
        r = self._rect(rect)
        P, I = self.PAD, self.ICON
        check = QRect(r.left() + P, r.top() + (r.height() - 16) // 2, 16, 16)
        borrar = QRect(r.right() - I - 5, r.top() + 5, I, I)
        editar = QRect(borrar.left() - I - 4, r.top() + 5, I, I)
        x0 = check.right() + 9
        texto = QRect(x0, r.top() + P, max(20, editar.left() - 6 - x0), r.height() - 2 * P)
        return {"check": check, "edit": editar, "delete": borrar, "text": texto}

    def zone_at(self, rect: QRect, pos) -> str | None:
        for clave in ("check", "edit", "delete"):
            if self.zones(rect)[clave].adjusted(-3, -3, 3, 3).contains(pos):
                return clave
        return None

    def _doc(self, f: dict, ancho: int) -> QTextDocument:
        doc = QTextDocument()
        doc.setDefaultFont(self.view.font())
        doc.setDocumentMargin(0)
        doc.setHtml(phrase_html(f))
        doc.setTextWidth(ancho)
        return doc

    def sizeHint(self, option, index):
        f = index.data(PHRASE_ROLE + 1) or {}
        ancho = max(120, self.view.viewport().width())
        z = self.zones(QRect(0, 0, ancho, 40))
        alto = self._doc(f, z["text"].width()).size().height()
        return QSize(ancho, int(max(40, alto + 2 * self.PAD)) + 5)

    def paint(self, p: QPainter, option, index):
        f = index.data(PHRASE_ROLE + 1) or {}
        r = self._rect(option.rect)
        z = self.zones(option.rect)
        bg, borde = BANK_COLOR.get(f.get("color"), BANK_COLOR["white"])
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        elegida = bool(option.state & QStyle.StateFlag.State_Selected)
        p.setPen(QPen(QColor(theme_color("accent") if elegida else borde), 2 if elegida else 1))
        p.setBrush(QColor(bg))
        p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        # la casilla de la seleccion multiple
        marcada = bool(index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked)
        c = QRectF(z["check"]).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor("#64748b"), 1.2))
        p.setBrush(QColor(theme_color("accent")) if marcada else QColor(255, 255, 255, 200))
        p.drawRoundedRect(c, 3, 3)
        if marcada:
            pen = QPen(QColor("white"), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawPolyline([QPointF(c.left() + 3.5, c.center().y()),
                            QPointF(c.left() + 6.5, c.bottom() - 4),
                            QPointF(c.right() - 3, c.top() + 4)])
        # el texto
        doc = self._doc(f, z["text"].width())
        p.translate(z["text"].topLeft())
        doc.drawContents(p, QRectF(0, 0, z["text"].width(), z["text"].height() + 2))
        p.translate(-z["text"].topLeft())
        # lapiz y papelera: se encienden al pasar por encima
        p.setOpacity(1.0 if option.state & QStyle.StateFlag.State_MouseOver else 0.3)
        p.drawPixmap(z["edit"].topLeft(), tinted_icon("pencil", "#334155", self.ICON))
        p.drawPixmap(z["delete"].topLeft(), tinted_icon("trash", "#dc2626", self.ICON))
        p.restore()


class BankList(QListWidget):
    """Una columna de frases. Arrastrar reordena, y tambien a la otra columna."""
    insert_requested = Signal(int)
    edit_requested = Signal(int)
    delete_requested = Signal(int)
    check_toggled = Signal(int)
    reordered = Signal()

    def __init__(self, col: int, parent=None):
        super().__init__(parent)
        self.col = col
        self.setObjectName("bank%d" % col)
        self.setMouseTracking(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setUniformItemSizes(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.delegate = PhraseDelegate(self)
        self.setItemDelegate(self.delegate)
        self._press = None
        self._zone = None

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.doItemsLayout()                    # el alto de cada tarjeta depende del ancho

    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        self._press = pos
        self._zone = None
        idx = self.indexAt(pos)
        if idx.isValid() and e.button() == Qt.MouseButton.LeftButton:
            zona = self.delegate.zone_at(self.visualRect(idx), pos)
            if zona:                            # la casilla y los botones no arrastran
                self._zone = (idx.row(), zona)
                e.accept()
                return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        """En la casilla o el lapiz, el segundo clic seguido cuenta como clic
        (si no, se perdia). En la frase, doble clic la pone una sola vez."""
        pos = e.position().toPoint()
        idx = self.indexAt(pos)
        if idx.isValid() and self.delegate.zone_at(self.visualRect(idx), pos):
            self.mousePressEvent(e)
            return
        self._press = None                  # el soltar de este clic no inserta otra vez
        self._zone = None
        e.accept()

    def mouseReleaseEvent(self, e):
        pos = e.position().toPoint()
        if self._zone is not None:
            fila, zona = self._zone
            self._zone = None
            idx = self.indexAt(pos)
            if idx.isValid() and idx.row() == fila and \
                    self.delegate.zone_at(self.visualRect(idx), pos) == zona:
                n = self.item(fila).data(PHRASE_ROLE)
                {"check": self.check_toggled, "edit": self.edit_requested,
                 "delete": self.delete_requested}[zona].emit(n)
            return
        quieto = self._press is not None and \
            (pos - self._press).manhattanLength() < QApplication.startDragDistance()
        super().mouseReleaseEvent(e)
        idx = self.indexAt(pos)
        if quieto and idx.isValid() and e.button() == Qt.MouseButton.LeftButton:
            self.insert_requested.emit(self.item(idx.row()).data(PHRASE_ROLE))

    def dropEvent(self, e):
        if not isinstance(e.source(), BankList):
            e.ignore()
            return
        super().dropEvent(e)
        # la fila de origen se quita despues, al volver del arrastre
        QTimer.singleShot(0, self.reordered.emit)


class CommentBank(QWidget):
    """El banco de frases: dos columnas de tarjetas y el formulario de alta.

    target() da el editor de nota en el que se escribe. Puede haber varios
    bancos a la vez (la ventana suelta y el de la ventana grande): comparten
    el PhraseBank y se repintan cuando cambia."""

    def __init__(self, store: PhraseBank, host, target, parent=None):
        super().__init__(parent)
        self.store = store
        self.host = host
        self.target = target
        self.checked: set[int] = set()
        self.edit_idx: int | None = None
        self.say = self.tell

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(8, 8, 8, 8)
        raiz.setSpacing(6)

        # --- el banco elegido y sus botones
        arriba = QHBoxLayout()
        arriba.addWidget(QLabel("Bank"))
        self.cmb_bank = QComboBox()
        self.cmb_bank.setToolTip("Your phrase banks: one per language, per subject…")
        self.cmb_bank.activated.connect(lambda i: self.store.select(i))
        arriba.addWidget(self.cmb_bank, 1)
        self.b_menu = QToolButton()
        self.b_menu.setText("⋯")
        self.b_menu.setToolTip("New, rename or delete a bank")
        self.b_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.b_menu)
        menu.addAction("New bank…", self.new_bank)
        menu.addAction("Rename this bank…", self.rename_bank)
        menu.addSeparator()
        menu.addAction("Delete this bank…", self.delete_bank)
        self.b_menu.setMenu(menu)
        arriba.addWidget(self.b_menu)
        b_imp = QPushButton("  Import…")
        themed(b_imp, std="SP_DialogOpenButton")
        b_imp.setToolTip("Load a bank exported from Feedback 3000 or from DriloBoard (.json)")
        b_imp.clicked.connect(self.import_bank)
        b_exp = QPushButton("  Export…")
        themed(b_exp, std="SP_DialogSaveButton")
        b_exp.setToolTip("Save this bank as .json (Feedback 3000 opens it too)")
        b_exp.clicked.connect(self.export_bank)
        arriba.addWidget(b_imp)
        arriba.addWidget(b_exp)
        raiz.addLayout(arriba)

        # --- las dos columnas
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.lists: dict[int, BankList] = {}
        self.lbl_col: dict[int, QLabel] = {}
        self.cmb_tag: dict[int, QComboBox] = {}
        self.txt_find: dict[int, QLineEdit] = {}
        for col in (1, 2):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(4)
            cab = QHBoxLayout()
            et = QLabel()
            themed(et, css="color:%(dim)s; font-size:11px; font-weight:600;")
            self.lbl_col[col] = et
            cab.addWidget(et)
            cab.addStretch(1)
            b_all = QToolButton()
            b_all.setText("Select all")
            b_all.setAutoRaise(True)
            b_all.setToolTip("Tick every phrase shown in this column")
            b_all.clicked.connect(lambda _c, c=col: self.select_all(c))
            cab.addWidget(b_all)
            v.addLayout(cab)
            cmb = QComboBox()
            cmb.setToolTip("Show only one category")
            cmb.currentIndexChanged.connect(lambda _i, c=col: self.apply_filter(c))
            self.cmb_tag[col] = cmb
            v.addWidget(cmb)
            busca = QLineEdit()
            busca.setPlaceholderText("Search…")
            busca.setClearButtonEnabled(True)
            busca.textChanged.connect(lambda _t, c=col: self.apply_filter(c))
            self.txt_find[col] = busca
            v.addWidget(busca)
            lst = BankList(col)
            lst.insert_requested.connect(self.insert_phrase)
            lst.edit_requested.connect(self.start_edit)
            lst.delete_requested.connect(self.delete_phrase)
            lst.check_toggled.connect(self.toggle_check)
            lst.reordered.connect(self.on_reordered)
            self.lists[col] = lst
            v.addWidget(lst, 1)
            self.split.addWidget(w)
            self.split.setCollapsible(col - 1, False)
        raiz.addWidget(self.split, 1)

        # --- acciones sobre las marcadas
        self.bulk = QFrame()
        self.bulk.setFrameShape(QFrame.Shape.StyledPanel)
        b = QHBoxLayout(self.bulk)
        b.setContentsMargins(8, 4, 8, 4)
        self.lbl_bulk = QLabel()
        b.addWidget(self.lbl_bulk)
        self.cmb_bulk_color = self._color_combo("Colour…")
        self.cmb_bulk_color.activated.connect(self.bulk_color)
        b.addWidget(self.cmb_bulk_color)
        for txt, fn, tip in (("Category…", self.bulk_tag, "Give them all the same category"),
                             ("To A", lambda: self.bulk_column(1), "Move them to column A"),
                             ("To B", lambda: self.bulk_column(2), "Move them to column B")):
            bb = QPushButton(txt)
            bb.setToolTip(tip)
            bb.clicked.connect(fn)
            b.addWidget(bb)
        b_del = QPushButton()
        themed(b_del, icon="trash")
        b_del.setToolTip("Delete the ticked phrases")
        b_del.clicked.connect(self.bulk_delete)
        b.addWidget(b_del)
        b.addStretch(1)
        b_x = QToolButton()
        b_x.setText("✕")
        b_x.setAutoRaise(True)
        b_x.setToolTip("Untick them all")
        b_x.clicked.connect(self.clear_checks)
        b.addWidget(b_x)
        raiz.addWidget(self.bulk)

        # --- alta y edicion
        caja = QFrame()
        caja.setFrameShape(QFrame.Shape.StyledPanel)
        f = QVBoxLayout(caja)
        f.setContentsMargins(8, 6, 8, 8)
        f.setSpacing(5)
        self.lbl_form = QLabel("New phrase")
        themed(self.lbl_form, css="font-weight:600;")
        f.addWidget(self.lbl_form)
        fila = QHBoxLayout()
        self.in_title = QLineEdit()
        self.in_title.setPlaceholderText("Title")
        self.in_tag = QComboBox()
        self.in_tag.setEditable(True)
        self.in_tag.lineEdit().setPlaceholderText("Category")
        self.in_tag.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        fila.addWidget(self.in_title, 1)
        fila.addWidget(self.in_tag, 1)
        f.addLayout(fila)
        self.in_text = QPlainTextEdit()
        self.in_text.setPlaceholderText("Text…  Write {} where a piece of data goes "
                                        "(a shot number, a name): you are asked for it "
                                        "when you use the phrase.")
        self.in_text.setTabChangesFocus(True)
        self.in_text.setFixedHeight(64)
        f.addWidget(self.in_text)
        fila2 = QHBoxLayout()
        self.in_color = self._color_combo()
        fila2.addWidget(self.in_color, 1)
        self.b_add_a = QPushButton("+ A")
        self.b_add_b = QPushButton("+ B")
        self.b_add_a.setToolTip("Add it to column A")
        self.b_add_b.setToolTip("Add it to column B")
        self.b_add_a.clicked.connect(lambda: self.add_phrase(1))
        self.b_add_b.clicked.connect(lambda: self.add_phrase(2))
        self.b_update = QPushButton("Update")
        self.b_update.setProperty("primary", True)
        self.b_update.clicked.connect(self.confirm_edit)
        self.b_cancel = QPushButton("Cancel")
        self.b_cancel.clicked.connect(self.cancel_edit)
        for w in (self.b_add_a, self.b_add_b, self.b_update, self.b_cancel):
            fila2.addWidget(w)
        f.addLayout(fila2)
        raiz.addWidget(caja)

        # --- donde se escribe
        abajo = QHBoxLayout()
        self.b_par = QPushButton("⏎  Paragraph")
        self.b_par.setToolTip("Start a new paragraph in the comment")
        self.b_par.clicked.connect(self.insert_paragraph)
        abajo.addWidget(self.b_par)
        self.lbl_target = QLabel()
        self.lbl_target.setWordWrap(True)
        themed(self.lbl_target, css="color:%(dim)s; font-size:11px;")
        abajo.addWidget(self.lbl_target, 1)
        raiz.addLayout(abajo)
        # lo que acaba de pasar, aqui mismo: la ventana del banco tapa la barra
        # de estado de la principal, y alli no se veia
        self.lbl_msg = QLabel()
        self.lbl_msg.setWordWrap(True)
        self.lbl_msg.hide()
        raiz.addWidget(self.lbl_msg)
        self._msg_timer = QTimer(self)
        self._msg_timer.setSingleShot(True)
        self._msg_timer.timeout.connect(self.lbl_msg.hide)

        self._mostrando_edicion(False)
        self.store.changed.connect(self.rebuild)
        self._tick = QTimer(self)                # el rotulo sigue al editor activo
        self._tick.setInterval(400)
        self._tick.timeout.connect(self.refresh_target)
        self._tick.start()
        self.rebuild()
        self.refresh_target()

    # --- utilidades ---------------------------------------------------------
    def _color_combo(self, primero: str | None = None) -> QComboBox:
        c = QComboBox()
        if primero:
            c.addItem(primero, None)
        for clave, nombre, bg, _b in BANK_COLORS:
            c.addItem(swatch_icon(bg), nombre, clave)
        return c

    def tell(self, texto: str, ok: bool = False):
        """Un aviso en el propio banco: verde si salio bien, ambar si no."""
        color = "#16a34a" if ok else "#d97706"
        self.lbl_msg.setStyleSheet("QLabel{color:white; background:%s; border-radius:6px; "
                                   "padding:5px 8px; font-weight:600;}" % color)
        self.lbl_msg.setText(texto)
        self.lbl_msg.show()
        self._msg_timer.start(4000 if ok else 7000)

    def _mostrando_edicion(self, si: bool):
        self.b_update.setVisible(si)
        self.b_cancel.setVisible(si)
        self.b_add_a.setVisible(not si)
        self.b_add_b.setVisible(not si)
        self.lbl_form.setText("Edit phrase" if si else "New phrase")

    def _editor(self):
        ed = self.target() if self.target else None
        try:
            if ed is not None:
                ed.isVisible()
        except RuntimeError:
            ed = None
        return ed

    def refresh_target(self):
        ed = self._editor()
        if ed is None or not ed.can_write():
            self.lbl_target.setText("Choose a file: the phrases go into its comment.")
            return
        caja = ed.active_box()
        nombre = self._target_name(ed)
        n = len(caja.toPlainText())
        texto = "Writing into the %s  ·  %d character%s" % (
            nombre, n, "" if n == 1 else "s")
        if self.lbl_target.text() != texto:
            self.lbl_target.setText(texto)

    # --- dibujar ------------------------------------------------------------
    def rebuild(self):
        frases = self.store.phrases
        self.checked = {i for i in self.checked if i < len(frases)}
        self.cmb_bank.blockSignals(True)
        self.cmb_bank.clear()
        self.cmb_bank.addItems(self.store.names())
        self.cmb_bank.setCurrentIndex(self.store.current)
        self.cmb_bank.blockSignals(False)
        tags = self.store.tags()
        for col in (1, 2):
            cmb = self.cmb_tag[col]
            antes = cmb.currentData()
            cmb.blockSignals(True)
            cmb.clear()
            cmb.addItem("All categories", "")
            for t in tags:
                cmb.addItem(t, t)
            cmb.setCurrentIndex(max(0, cmb.findData(antes)))
            cmb.blockSignals(False)
        actual = self.in_tag.currentText()
        self.in_tag.blockSignals(True)
        self.in_tag.clear()
        self.in_tag.addItems(tags)
        self.in_tag.setEditText(actual)
        self.in_tag.blockSignals(False)
        for col, lst in self.lists.items():
            pos = lst.verticalScrollBar().value()
            lst.clear()
            for i, f in enumerate(frases):
                if f["col"] != col:
                    continue
                it = QListWidgetItem()
                it.setData(PHRASE_ROLE, i)
                it.setData(PHRASE_ROLE + 1, f)
                it.setData(Qt.ItemDataRole.CheckStateRole,
                           Qt.CheckState.Checked if i in self.checked else Qt.CheckState.Unchecked)
                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                            | Qt.ItemFlag.ItemIsDragEnabled)
                it.setToolTip(f["texto"] or f["plano"])
                lst.addItem(it)
            self.apply_filter(col)
            lst.verticalScrollBar().setValue(pos)
        if self.edit_idx is not None and self.edit_idx >= len(frases):
            self.cancel_edit()
        self.update_bulk()

    def apply_filter(self, col: int):
        tag = self.cmb_tag[col].currentData() or ""
        q = self.txt_find[col].text().strip().lower()
        lst = self.lists[col]
        vistas = 0
        for r in range(lst.count()):
            f = lst.item(r).data(PHRASE_ROLE + 1)
            ok = (not tag or f["tag"] == tag) and (
                not q or q in ("%s %s %s" % (f["tag"], f["plano"], f["texto"])).lower())
            lst.item(r).setHidden(not ok)
            vistas += ok
        total = lst.count()
        self.lbl_col[col].setText("COLUMN %s  (%s)" % (
            "AB"[col - 1], total if vistas == total else "%d / %d" % (vistas, total)))

    # --- usar una frase -----------------------------------------------------
    @staticmethod
    def _target_name(ed) -> str:
        """'comment of e0.png' o 'general comment of Ana', segun la caja."""
        if ed.active_box() is ed.gen:
            return "general comment of %s" % (
                "this student" if _blind else os.path.basename(os.path.normpath(ed.gen_folder)))
        return "comment of %s" % (shown_name(ed.path) or "this file")

    def _target_ready(self):
        ed = self._editor()
        if ed is None or not ed.can_write():
            self.tell("Choose a file first (click its thumbnail): the phrase goes into its "
                      "comment.")
            return None
        if not getattr(self.host, "show_notes", True):
            self.tell("Grades and comments are hidden: tick Grades (or %s) to see them."
                      % SK.text("show_notes"))
            return None
        pane = getattr(ed, "pane", None)
        if ed.isHidden() and pane is not None and hasattr(pane, "b_notes"):
            pane.b_notes.setChecked(True)          # la barra de nota del visor, a la vista
        return ed

    def insert_phrase(self, i: int):
        if not 0 <= i < len(self.store.phrases):
            return
        ed = self._target_ready()
        if ed is None:
            return
        f = self.store.phrases[i]
        titulo = f["plano"] or "Phrase"

        def pedir(n, total):
            txt, ok = QInputDialog.getText(
                self, titulo, "Value %d of %d for:\n%s" % (n, total, f["texto"])
                if total > 1 else "Value for:\n%s" % f["texto"])
            return txt if ok else None
        texto = fill_blanks(f["texto"] or f["plano"], pedir)
        if texto is None:
            return
        if ed.insert_text(texto):
            self.tell("\u2713 Added to the %s" % self._target_name(ed),
                      ok=True)
        else:
            self.tell("Could not add it: choose a file first.")
        self.refresh_target()

    def insert_paragraph(self):
        ed = self._target_ready()
        if ed is not None and ed.insert_paragraph():
            self.tell("\u2713 New paragraph", ok=True)

    # --- editar el banco ----------------------------------------------------
    def _form(self) -> dict | None:
        titulo = self.in_title.text().strip()
        texto = self.in_text.toPlainText().strip()
        if not titulo and not texto:
            self.say("Write a title and a text first.")
            return None
        return {"plano": titulo or texto[:30], "texto": texto or titulo,
                "tag": self.in_tag.currentText().strip(),
                "color": self.in_color.currentData() or "white"}

    def _clear_form(self):
        self.in_title.clear()
        self.in_text.clear()

    def add_phrase(self, col: int):
        datos = self._form()
        if datos is None:
            return
        self.store.set_phrases(self.store.phrases + [dict(datos, col=col)])
        self._clear_form()
        self.in_title.setFocus()

    def start_edit(self, i: int):
        f = self.store.phrases[i]
        self.edit_idx = i
        self.in_title.setText(f["plano"])
        self.in_tag.setEditText(f["tag"])
        self.in_text.setPlainText(f["texto"])
        self.in_color.setCurrentIndex(max(0, self.in_color.findData(f["color"])))
        self._mostrando_edicion(True)
        self.in_text.setFocus()

    def confirm_edit(self):
        if self.edit_idx is None:
            return
        datos = self._form()
        if datos is None:
            return
        frases = [dict(f) for f in self.store.phrases]
        frases[self.edit_idx].update(datos)
        self.edit_idx = None
        self._mostrando_edicion(False)
        self._clear_form()
        self.store.set_phrases(frases)

    def cancel_edit(self):
        self.edit_idx = None
        self._mostrando_edicion(False)
        self._clear_form()

    def delete_phrase(self, i: int):
        f = self.store.phrases[i]
        if QMessageBox.question(self, APP_NAME, "Delete the phrase “%s”?"
                                % (f["plano"] or f["texto"][:40])) \
                != QMessageBox.StandardButton.Yes:
            return
        frases = [x for n, x in enumerate(self.store.phrases) if n != i]
        self.checked = {n - (n > i) for n in self.checked if n != i}
        if self.edit_idx is not None:
            self.cancel_edit()
        self.store.set_phrases(frases)

    def on_reordered(self):
        """Tras arrastrar: el orden de las dos columnas pasa al banco."""
        viejas = self.store.phrases
        nuevas, vistas = [], set()
        for col, lst in self.lists.items():
            for r in range(lst.count()):
                n = lst.item(r).data(PHRASE_ROLE)
                if isinstance(n, int) and 0 <= n < len(viejas) and n not in vistas:
                    vistas.add(n)
                    nuevas.append(dict(viejas[n], col=col))
        if len(nuevas) != len(viejas):          # algo raro: se vuelve a lo guardado
            self.rebuild()
            return
        self.checked.clear()
        if self.edit_idx is not None:
            self.cancel_edit()
        if nuevas != viejas:
            self.store.set_phrases(nuevas)
        else:
            self.rebuild()

    # --- varias a la vez ----------------------------------------------------
    def toggle_check(self, i: int):
        self.checked ^= {i}
        for lst in self.lists.values():
            for r in range(lst.count()):
                it = lst.item(r)
                if it.data(PHRASE_ROLE) == i:
                    it.setData(Qt.ItemDataRole.CheckStateRole,
                               Qt.CheckState.Checked if i in self.checked
                               else Qt.CheckState.Unchecked)
        self.update_bulk()

    def select_all(self, col: int):
        lst = self.lists[col]
        for r in range(lst.count()):
            if not lst.item(r).isHidden():
                self.checked.add(lst.item(r).data(PHRASE_ROLE))
        self.rebuild()

    def clear_checks(self):
        self.checked.clear()
        self.rebuild()

    def update_bulk(self):
        n = len(self.checked)
        self.bulk.setVisible(n > 0)
        self.lbl_bulk.setText("%d ticked" % n)

    def _bulk_apply(self, fn):
        frases = [dict(f) for f in self.store.phrases]
        for i in self.checked:
            if 0 <= i < len(frases):
                fn(frases[i])
        self.checked.clear()
        self.store.set_phrases(frases)

    def bulk_color(self, _i=None):
        clave = self.cmb_bulk_color.currentData()
        self.cmb_bulk_color.setCurrentIndex(0)
        if clave:
            self._bulk_apply(lambda f: f.update(color=clave))

    def bulk_tag(self):
        tag, ok = QInputDialog.getItem(self, "Category", "Category for the %d ticked phrases:"
                                       % len(self.checked), [""] + self.store.tags(), 0, True)
        if ok:
            self._bulk_apply(lambda f: f.update(tag=tag.strip()))

    def bulk_column(self, col: int):
        frases = self.store.phrases
        movidas = [dict(frases[i], col=col) for i in sorted(self.checked) if i < len(frases)]
        quedan = [f for i, f in enumerate(frases) if i not in self.checked]
        self.checked.clear()
        self.store.set_phrases(quedan + movidas)        # al final de su columna nueva

    def bulk_delete(self):
        n = len(self.checked)
        if QMessageBox.question(self, APP_NAME, "Delete %d phrase%s?" % (n, "" if n == 1 else "s")) \
                != QMessageBox.StandardButton.Yes:
            return
        frases = [f for i, f in enumerate(self.store.phrases) if i not in self.checked]
        self.checked.clear()
        if self.edit_idx is not None:
            self.cancel_edit()
        self.store.set_phrases(frases)

    # --- bancos -------------------------------------------------------------
    def new_bank(self):
        nombre, ok = QInputDialog.getText(self, "New bank", "Name of the new bank:")
        if ok and nombre.strip():
            self.checked.clear()
            self.store.add_bank(nombre)

    def rename_bank(self):
        nombre, ok = QInputDialog.getText(self, "Rename bank", "New name:",
                                          QLineEdit.EchoMode.Normal, self.store.name)
        if ok:
            self.store.rename(nombre)

    def delete_bank(self):
        n = len(self.store.phrases)
        if QMessageBox.question(
                self, APP_NAME, "Delete the bank “%s” and its %d phrase%s?\n"
                "Export it first if you may want it back." % (self.store.name, n, "" if n == 1 else "s")) \
                != QMessageBox.StandardButton.Yes:
            return
        self.checked.clear()
        self.store.delete_bank()

    def import_bank(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Import phrases",
                                              getattr(self.host, "export_dir", "") or str(Path.home()),
                                              "Phrases (*.json)")
        if ruta:
            self.import_file(ruta)

    def import_file(self, ruta: str, reemplazar: bool | None = None) -> bool:
        """reemplazar: None pregunta si ya hay un banco con ese nombre."""
        try:
            crudo = json.loads(Path(ruta).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, APP_NAME, "Could not read that file:\n%s" % e)
            return False
        if isinstance(crudo, dict) and "banks" in crudo:      # una exportacion de DriloBoard
            crudo = (crudo["banks"] or [{}])[0].get("phrases")
        elif isinstance(crudo, dict):
            crudo = crudo.get("phrases")
        frases = clean_phrases(crudo)
        if not frases:
            QMessageBox.warning(self, APP_NAME, "There are no phrases in that file.")
            return False
        nombre = bank_name_from_file(ruta)
        ya = self.store.index_of(nombre)
        if ya is not None and reemplazar is None:
            caja = QMessageBox(self)
            caja.setWindowTitle(APP_NAME)
            caja.setText("You already have a bank called “%s”." % self.store.names()[ya])
            b_rep = caja.addButton("Replace it", QMessageBox.ButtonRole.DestructiveRole)
            b_new = caja.addButton("Keep both", QMessageBox.ButtonRole.AcceptRole)
            caja.addButton(QMessageBox.StandardButton.Cancel)
            caja.exec()
            if caja.clickedButton() not in (b_rep, b_new):
                return False
            reemplazar = caja.clickedButton() is b_rep
        self.checked.clear()
        if ya is not None and reemplazar:
            self.store.current = ya
            self.store.set_phrases(frases)
        else:
            self.store.add_bank(nombre, frases)
        self.tell("✓ %d phrases in the bank “%s”." % (len(frases), self.store.name), ok=True)
        return True

    def export_bank(self):
        nombre = safe_file_name("feedback3000_%s" % self.store.name)
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Export phrases", os.path.join(getattr(self.host, "export_dir", "")
                                                 or str(Path.home()), nombre + ".json"),
            "Phrases (*.json)")
        if not ruta:
            return
        if not ruta.lower().endswith(".json"):
            ruta += ".json"
        try:
            Path(ruta).write_text(json.dumps(self.store.phrases, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, "Could not save:\n%s" % e)
            return
        self.say("Bank saved to %s" % ruta)


class BankWindow(QWidget):
    """El banco en su propia ventana, para dejarla al lado (o en otra pantalla)."""

    def __init__(self, host):
        super().__init__(None, Qt.WindowType.Window)
        self.host = host
        self.setWindowTitle("Comment bank — %s" % APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(640, 760)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.bank = CommentBank(host.bank_store, host, host.active_note_editor, self)
        lay.addWidget(self.bank, 1)
        fila = QHBoxLayout()
        fila.setContentsMargins(8, 0, 8, 8)
        self.chk_top = QCheckBox("Keep on top")
        self.chk_top.setToolTip("Keep this window above DriloBoard and other windows")
        self.chk_top.toggled.connect(self.set_on_top)
        fila.addWidget(self.chk_top)
        fila.addStretch(1)
        lay.addLayout(fila)
        SK.bind(self, "bank", self.close)

    def set_on_top(self, si: bool):
        if bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) == si:
            return
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, si)
        if visible:
            self.show()
        self.host.touch()

    def closeEvent(self, e):
        if not getattr(self.host, "_closing", False):
            self.host.touch()
        super().closeEvent(e)


# --------------------------------------------------------------------------- #
#  Tiempo de correccion
#
#  Al hacer clic (o doble clic) en un archivo empieza a contar para el; si
#  pasas a otro, el tiempo pasa a ese. Tras IDLE_SECONDS sin tocar nada se
#  para, y lo que cuenta es hasta lo ultimo que tocaste. Se guarda por archivo
#  (en biblioteca.json, "times": ruta -> [[inicio, segundos], ...]); el alumno
#  es la carpeta, la misma que usa el PDF por alumno.
# --------------------------------------------------------------------------- #
IDLE_SECONDS = 120
TIME_MERGE_GAP = 5                      # dos tramos seguidos se juntan en uno
TIME_FLUSH = 60                         # cada tanto se guarda lo que va contando


def format_clock(s: float) -> str:
    s = max(0, int(round(s)))
    h, resto = divmod(s, 3600)
    m, seg = divmod(resto, 60)
    return "%d:%02d:%02d" % (h, m, seg) if h else "%02d:%02d" % (m, seg)


def format_hours(s: float) -> str:
    s = max(0, int(round(s)))
    h, resto = divmod(s, 3600)
    m = resto // 60
    if h:
        return "%d h %02d min" % (h, m)
    return "%d min" % m if m else "%d s" % s


def clean_times(crudo) -> dict[str, list[list[int]]]:
    out = {}
    for p, tramos in (crudo.items() if isinstance(crudo, dict) else []):
        buenos = []
        for t in tramos if isinstance(tramos, list) else []:
            if isinstance(t, (list, tuple)) and len(t) in (2, 3) and \
                    all(isinstance(x, (int, float)) for x in t[:2]):
                # un tercer "m": minutos puestos o quitados a mano
                buenos.append([int(t[0]), int(t[1])] + (["m"] if t[2:] == ["m"] else []))
        if buenos:
            out[p] = buenos
    return out


def time_total(tramos) -> int:
    return max(0, sum(t[1] for t in tramos or []))


def add_time(times: dict, path: str, inicio: float, segundos: float):
    """Apunta un tramo; si empieza donde acabo el anterior, lo alarga."""
    tramos = times.setdefault(path, [])
    if segundos > 0 and tramos and tramos[-1][1] > 0 and len(tramos[-1]) == 2 and \
            abs(tramos[-1][0] + tramos[-1][1] - inicio) <= TIME_MERGE_GAP:
        tramos[-1][1] = int(round(inicio + segundos - tramos[-1][0]))
    else:
        tramos.append([int(inicio), int(round(segundos))])


# --- el registro de tiempos, para analizarlo fuera (hoja de calculo, Claude, Nexus)
def fecha(ts: float) -> str:
    """DD-MM-AAAA, como el resto de Cerebro."""
    return datetime.datetime.fromtimestamp(ts).strftime("%d-%m-%Y") if ts else ""


def hora(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).strftime("%H:%M") if ts else ""


def median(valores: list) -> float:
    v = sorted(valores)
    if not v:
        return 0.0
    m = len(v) // 2
    return float(v[m]) if len(v) % 2 else (v[m - 1] + v[m]) / 2


def time_dataset(grupos, times: dict, notes: dict) -> list[dict]:
    """Alumno -> archivo -> sesiones, con la nota: de aqui salen todos los formatos."""
    out = []
    for carpeta, ps in grupos:
        archivos = []
        for p in ps:
            tramos = times.get(p) or []
            nota = notes.get(p) if isinstance(notes.get(p), dict) else {}
            archivos.append({
                "name": os.path.basename(p), "path": p, "grade": nota.get("grade"),
                "seconds": time_total(tramos),
                "sessions": [{"start": int(t[0]), "seconds": int(t[1]),
                              "manual": len(t) > 2 and t[2] == "m"} for t in tramos]})
        out.append({"name": os.path.basename(os.path.normpath(carpeta)), "folder": carpeta,
                    "files": archivos, "seconds": sum(a["seconds"] for a in archivos),
                    "sessions": sum(len(a["sessions"]) for a in archivos)})
    return out


def time_days(datos: list[dict]) -> list[dict]:
    """Por dia: tiempo cronometrado (los ajustes a mano no tienen dia de trabajo)."""
    dias: dict[str, dict] = {}
    for al in datos:
        for a in al["files"]:
            for s in a["sessions"]:
                if s["manual"] or s["seconds"] <= 0:
                    continue
                d = datetime.date.fromtimestamp(s["start"])
                x = dias.setdefault(d.isoformat(), {"date": d, "seconds": 0, "sessions": 0,
                                                    "students": set()})
                x["seconds"] += s["seconds"]
                x["sessions"] += 1
                x["students"].add(al["name"])
    return [dias[k] for k in sorted(dias)]


def _h(s: float) -> str:
    return "%.2f" % (s / 3600)


def write_time_sessions_csv(datos: list[dict], destino: str):
    """Una fila por sesion: lo mas comodo para tablas dinamicas."""
    coma = QLocale().decimalPoint() == ","
    with open(destino, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";" if coma else ",")
        w.writerow(["Student", "File", "Date", "Start", "End", "Minutes", "Seconds", "Kind",
                    "Grade", "Path"])
        for al in datos:
            for a in al["files"]:
                g = "" if a["grade"] is None else format_grade(a["grade"])
                for s in a["sessions"]:
                    mins = "%.2f" % (s["seconds"] / 60)
                    w.writerow([al["name"], a["name"], fecha(s["start"]), hora(s["start"]),
                                "" if s["manual"] else hora(s["start"] + s["seconds"]),
                                mins.replace(".", ",") if coma else mins, s["seconds"],
                                "manual" if s["manual"] else "timed",
                                g.replace(".", ",") if coma else g, a["path"]])


def write_time_json(datos: list[dict], destino: str):
    salida = {"app": APP_NAME, "version": VERSION,
              "exported": datetime.datetime.now().isoformat(timespec="seconds"),
              "idle_stop_seconds": IDLE_SECONDS,
              "note": "seconds per session; 'manual' = minutes added or taken off by hand",
              "students": [dict(al, files=[dict(a, sessions=[
                  dict(s, start_iso=datetime.datetime.fromtimestamp(s["start"])
                       .isoformat(timespec="minutes")) for s in a["sessions"]])
                  for a in al["files"]]) for al in datos]}
    Path(destino).write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")


def time_markdown(datos: list[dict], titulo: str) -> str:
    """Un informe que se lee bien y que Claude o Nexus pueden analizar: con
    propiedades para Obsidian (fechas DD-MM-AAAA) y tablas."""
    ahora = datetime.datetime.now()
    total = sum(al["seconds"] for al in datos)
    por_alumno = [al["seconds"] for al in datos]
    archivos = [a for al in datos for a in al["files"]]
    n_ses = sum(al["sessions"] for al in datos)
    dias = time_days(datos)
    notas = [a["grade"] for a in archivos if a["grade"] is not None]
    inicios = [s["start"] for a in archivos for s in a["sessions"] if not s["manual"]]
    esc = lambda t: str(t).replace("|", "\\|")
    L = ["---",
         "type: marking-time",
         "title: \"%s\"" % titulo.replace('"', "'"),
         "exported: %s" % ahora.strftime("%d-%m-%Y"),
         "from: %s" % fecha(min(inicios)) if inicios else "from: ",
         "to: %s" % fecha(max(inicios)) if inicios else "to: ",
         "students: %d" % len(datos),
         "files: %d" % len(archivos),
         "total_hours: %s" % _h(total),
         "average_minutes_per_student: %.1f" % (total / len(datos) / 60 if datos else 0),
         "app: DriloBoard %s" % VERSION,
         "---", "",
         "# Marking time \u2014 %s" % titulo, "",
         "Exported on %s at %s from DriloBoard %s. The timer starts when a file is clicked and "
         "stops after %d minutes without touching anything; *manual* means minutes added or "
         "taken off by hand. Times in minutes unless said otherwise." % (
             ahora.strftime("%d-%m-%Y"), ahora.strftime("%H:%M"), VERSION, IDLE_SECONDS // 60),
         "", "## Summary", ""]
    if datos:
        mas = max(datos, key=lambda al: al["seconds"])
        menos = min(datos, key=lambda al: al["seconds"])
        L += ["- Students: %d \u00b7 files: %d \u00b7 sessions: %d" % (len(datos), len(archivos), n_ses),
              "- Total: %s (%s h)" % (format_hours(total), _h(total)),
              "- Per student: average %.1f min \u00b7 median %.1f min \u00b7 least %.1f min (%s) "
              "\u00b7 most %.1f min (%s)" % (
                  total / len(datos) / 60, median(por_alumno) / 60, menos["seconds"] / 60,
                  menos["name"], mas["seconds"] / 60, mas["name"]),
              "- Per file: average %.1f min" % (total / len(archivos) / 60 if archivos else 0)]
        if dias:
            L.append("- Days with marking: %d (%s \u2013 %s), %.1f min per day on average" % (
                len(dias), dias[0]["date"].strftime("%d-%m-%Y"),
                dias[-1]["date"].strftime("%d-%m-%Y"),
                sum(d["seconds"] for d in dias) / len(dias) / 60))
        if notas:
            L.append("- Grades: average %s over %d graded files" % (
                format_grade(round(sum(notas) / len(notas), 2)), len(notas)))
    else:
        L.append("- No time recorded.")
    L += ["", "## Per student", "",
          "| Student | Minutes | Hours | Files | Sessions | Min per file | Average grade | First day | Last day |",
          "|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for al in sorted(datos, key=lambda x: -x["seconds"]):
        ns = [a["grade"] for a in al["files"] if a["grade"] is not None]
        ts = [s["start"] for a in al["files"] for s in a["sessions"] if not s["manual"]]
        L.append("| %s | %.1f | %s | %d | %d | %.1f | %s | %s | %s |" % (
            esc(al["name"]), al["seconds"] / 60, _h(al["seconds"]), len(al["files"]),
            al["sessions"], al["seconds"] / len(al["files"]) / 60 if al["files"] else 0,
            format_grade(round(sum(ns) / len(ns), 2)) if ns else "",
            fecha(min(ts)) if ts else "", fecha(max(ts)) if ts else ""))
    if dias:
        L += ["", "## Per day", "", "| Date | Minutes | Students | Sessions |", "|---|---:|---:|---:|"]
        for d in dias:
            L.append("| %s | %.1f | %d | %d |" % (d["date"].strftime("%d-%m-%Y"), d["seconds"] / 60,
                                                 len(d["students"]), d["sessions"]))
    L += ["", "## Per file", "", "| Student | File | Minutes | Sessions | Grade |",
          "|---|---|---:|---:|---:|"]
    for al in datos:
        for a in al["files"]:
            L.append("| %s | %s | %.1f | %d | %s |" % (
                esc(al["name"]), esc(a["name"]), a["seconds"] / 60, len(a["sessions"]),
                "" if a["grade"] is None else format_grade(a["grade"])))
    return "\n".join(L) + "\n"


class TimeTracker(QObject):
    """El cronometro: sabe que archivo se esta corrigiendo y desde cuando."""
    changed = Signal()

    def __init__(self, host, clock=None):
        super().__init__(host)
        self.host = host
        self.clock = clock or time.time
        self.enabled = False
        self.path: str | None = None        # el archivo al que va el tiempo
        self.start: float | None = None     # desde cuando cuenta (None: parado)
        self.last = 0.0                     # lo ultimo que tocaste
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)

    @property
    def counting(self) -> bool:
        return self.start is not None

    def set_enabled(self, on: bool):
        if not on:
            self.stop()
        self.enabled = bool(on)
        self.timer.start() if on else self.timer.stop()
        self.changed.emit()

    def file_clicked(self, path: str | None):
        """Clic o doble clic en un archivo: empieza (o sigue) a contar para el."""
        if not self.enabled or not path:
            return
        ahora = self.clock()
        if path != self.path:
            self._close(ahora)
            self.path = path
        if self.start is None:
            self.start = ahora
        self.last = ahora
        self.changed.emit()

    def follow(self, path: str | None):
        """Otro archivo sin clic (flechas, ventana grande): solo si ya se cuenta."""
        if self.enabled and self.path is not None and path and path != self.path:
            self.file_clicked(path)

    def activity(self):
        """Tocaste algo: si estaba parado por inactividad, vuelve a contar."""
        if not self.enabled or self.path is None:
            return
        ahora = self.clock()
        if self.start is None:
            self.start = ahora
            self.changed.emit()
        self.last = ahora

    def tick(self):
        if self.start is not None:
            ahora = self.clock()
            if ahora - self.last > IDLE_SECONDS:
                self._close(self.last)          # lo que pasaste sin tocar nada, fuera
            elif ahora - self.start >= TIME_FLUSH:
                self._close(ahora)              # se guarda a ratos, por si se cierra mal
                self.start = ahora
        self.changed.emit()

    def _close(self, fin: float):
        if self.start is None or self.path is None:
            self.start = None
            return
        segundos = fin - self.start
        self.start = None
        if segundos >= 1:
            add_time(self.host.times, self.path, fin - segundos, segundos)
            self.host.touch()

    def stop(self):
        """Pausa: no vuelve a contar hasta el siguiente clic en un archivo."""
        self._close(self.clock())
        self.path = None
        self.changed.emit()

    def flush(self):
        if self.start is not None:
            ahora = self.clock()
            self._close(min(ahora, self.last + IDLE_SECONDS))
            self.start = ahora

    def live(self) -> float:
        return (self.clock() - self.start) if self.start is not None else 0.0

    def seconds(self, path: str) -> float:
        extra = self.live() if path == self.path else 0.0
        return time_total(self.host.times.get(path)) + extra


class ActivityFilter(QObject):
    """Cualquier clic, tecla o rueda en DriloBoard cuenta como 'sigo aqui'."""
    TIPOS = {QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
             QEvent.Type.KeyPress, QEvent.Type.Wheel, QEvent.Type.MouseMove}

    def __init__(self, tracker: TimeTracker):
        super().__init__(tracker)
        self.tracker = tracker
        self._ultimo = 0.0

    def eventFilter(self, obj, e):
        if e.type() in self.TIPOS:
            ahora = self.tracker.clock()
            if ahora - self._ultimo > 0.5:      # mover el raton no lo llama mil veces
                self._ultimo = ahora
                self.tracker.activity()
        return False


class TimerChip(QWidget):
    """El reloj: alumno, este archivo y el total del alumno. Se puede plegar
    a un icono (sigue contando) para que no distraiga."""

    def __init__(self, host, parent=None):
        super().__init__(parent)
        self.host = host
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(4)
        self.b_show = QToolButton()
        self.b_show.setAutoRaise(True)
        self.b_show.clicked.connect(lambda: host.set_show_timer(not host.show_timer))
        lay.addWidget(self.b_show)
        self.lbl = QLabel()
        self.lbl.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.lbl)
        self.b_stop = QToolButton()
        self.b_stop.setAutoRaise(True)
        self.b_stop.setText("⏸")
        self.b_stop.setToolTip("Pause: it starts again when you click a file")
        self.b_stop.clicked.connect(host.tracker.stop)
        lay.addWidget(self.b_stop)
        host.tracker.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        try:
            self.isVisible()
        except RuntimeError:
            return
        t = self.host.tracker
        self.setVisible(t.enabled)
        if not t.enabled:
            return
        punto = "#e5484d" if t.counting else theme_color("dim")
        self.b_show.setText("⏱")
        self.b_show.setToolTip(("Counting" if t.counting else "Paused")
                               + " — click to %s the timer (%s)"
                               % ("hide" if self.host.show_timer else "show",
                                  SK.text("timer")))
        self.b_show.setStyleSheet("QToolButton{color:%s; font-size:14px;}" % punto)
        abierto = self.host.show_timer
        self.lbl.setVisible(abierto)
        self.b_stop.setVisible(abierto and t.counting)
        if not abierto:
            return
        if t.path is None:
            self.lbl.setText("<span style='color:%s'>Paused — click a file to start</span>"
                             % theme_color("dim"))
            return
        carpeta = self.host.student_of(t.path)
        alumno = "Student" if _blind else os.path.basename(carpeta)
        estado = "" if t.counting else " <span style='color:%s'>(paused)</span>" % theme_color("dim")
        self.lbl.setText("<b>%s</b> &nbsp;·&nbsp; file %s &nbsp;·&nbsp; student %s%s" % (
            html.escape(alumno), format_clock(t.seconds(t.path)),
            format_clock(self.host.student_seconds(carpeta)), estado))


class TimeReport(QDialog):
    """El registro: tiempo por alumno y por archivo, para revisarlo y llevarlo
    a una hoja de calculo."""
    COLS = ("Student / file", "Time", "Sessions", "Last")

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("Marking time")
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        arriba = QHBoxLayout()
        self.chk_view = QCheckBox("Only the files in the grid")
        self.chk_view.setToolTip("Leave it unticked to see every file you have timed")
        self.chk_view.toggled.connect(self.rebuild)
        arriba.addWidget(self.chk_view)
        arriba.addStretch(1)
        self.lbl_sum = QLabel()
        arriba.addWidget(self.lbl_sum)
        lay.addLayout(arriba)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(self.COLS))
        self.tree.setHeaderLabels(list(self.COLS))
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.tree, 1)
        botones = QHBoxLayout()
        b_add = QPushButton("Add / take off time…")
        b_add.setToolTip("Correct the time of the selected file: minutes to add "
                         "(negative to take off), for example marking done on paper")
        b_add.clicked.connect(self.adjust)
        b_del = QPushButton("Clear the time…")
        themed(b_del, icon="trash")
        b_del.setToolTip("Forget the time of the selected files or students")
        b_del.clicked.connect(self.clear_selected)
        b_csv = QPushButton("  Export…")
        themed(b_csv, std="SP_DialogSaveButton")
        b_csv.setToolTip("Save the record to analyse it later: in a spreadsheet, or "
                         "handing it to Claude / Nexus")
        menu = QMenu(b_csv)
        for txt, clave in self.FORMATS:
            menu.addAction(txt, lambda c=clave: self.export_as(c))
        b_csv.setMenu(menu)
        b_close = QPushButton("Close")
        b_close.clicked.connect(self.accept)
        for b in (b_add, b_del):
            botones.addWidget(b)
        botones.addStretch(1)
        botones.addWidget(b_csv)
        botones.addWidget(b_close)
        lay.addLayout(botones)
        self.rebuild()

    def groups(self) -> list[tuple[str, list[str]]]:
        self.host.tracker.flush()
        paths = [p for p, t in self.host.times.items() if time_total(t) > 0]
        if self.chk_view.isChecked():
            vistos = set(self.host.model.paths())
            paths = [p for p in paths if p in vistos]
        paths.sort(key=lambda p: natural_key(p))
        grupos = folder_groups(paths, self.host.folders or [])
        return sorted(grupos, key=lambda g: natural_key(os.path.basename(g[0])))

    def rebuild(self, *_):
        self.tree.clear()
        grupos = self.groups()
        total = 0
        hoy = datetime.date.today()
        hoy_s = 0
        for carpeta, ps in grupos:
            alumno = QTreeWidgetItem([os.path.basename(carpeta)])
            alumno.setData(0, Qt.ItemDataRole.UserRole, ("student", carpeta, ps))
            f = alumno.font(0)
            f.setBold(True)
            alumno.setFont(0, f)
            s_alumno, n_alumno, ultimo = 0, 0, 0
            for p in ps:
                tramos = self.host.times.get(p) or []
                s = time_total(tramos)
                fin = max((t[0] + max(0, t[1]) for t in tramos), default=0)
                hoy_s += sum(max(0, t[1]) for t in tramos
                             if datetime.date.fromtimestamp(t[0]) == hoy)
                hijo = QTreeWidgetItem([shown_name(p) or "(name hidden)", format_clock(s),
                                        str(len(tramos)), self._when(fin)])
                hijo.setData(0, Qt.ItemDataRole.UserRole, ("file", p, [p]))
                hijo.setToolTip(0, "" if _blind else p)
                alumno.addChild(hijo)
                s_alumno += s
                n_alumno += len(tramos)
                ultimo = max(ultimo, fin)
            alumno.setText(1, format_clock(s_alumno))
            alumno.setText(2, str(n_alumno))
            alumno.setText(3, self._when(ultimo))
            for c in (1, 2, 3):
                alumno.setFont(c, f)
            self.tree.addTopLevelItem(alumno)
            total += s_alumno
        self.tree.expandAll()
        for c in (1, 2, 3):
            self.tree.resizeColumnToContents(c)
        n = len(grupos)
        self.lbl_sum.setText("%d student%s  ·  total %s  ·  average %s  ·  today %s"
                             % (n, "" if n == 1 else "s", format_hours(total),
                                format_hours(total / n if n else 0), format_hours(hoy_s)))

    @staticmethod
    def _when(ts: float) -> str:
        if not ts:
            return ""
        return datetime.datetime.fromtimestamp(ts).strftime("%d-%m-%Y %H:%M")

    def _selected(self) -> list[str]:
        out = []
        for it in self.tree.selectedItems():
            _k, _c, ps = it.data(0, Qt.ItemDataRole.UserRole)
            out += [p for p in ps if p not in out]
        return out

    def adjust(self):
        sel = [it for it in self.tree.selectedItems()
               if it.data(0, Qt.ItemDataRole.UserRole)[0] == "file"]
        if len(sel) != 1:
            QMessageBox.information(self, APP_NAME, "Select one file (not a student) first.")
            return
        p = sel[0].data(0, Qt.ItemDataRole.UserRole)[1]
        minutos, ok = QInputDialog.getInt(
            self, "Add / take off time", "Minutes to add to %s\n(negative to take off):"
            % (shown_name(p) or "this file"), 10, -6000, 6000)
        if ok and minutos:
            self.host.adjust_time(p, minutos * 60)
            self.rebuild()

    def clear_selected(self):
        ps = self._selected()
        if not ps:
            return
        if QMessageBox.question(self, APP_NAME, "Forget the time of %d file%s?"
                                % (len(ps), "" if len(ps) == 1 else "s")) \
                != QMessageBox.StandardButton.Yes:
            return
        self.host.clear_times(ps)
        self.rebuild()

    FORMATS = (("Summary per student and file (CSV)…", "csv"),
               ("Every session (CSV)…", "sessions"),
               ("Report for Claude / Nexus (Markdown)…", "md"),
               ("All the data (JSON)…", "json"))
    EXTS = {"csv": ".csv", "sessions": ".csv", "md": ".md", "json": ".json"}

    def dataset(self) -> list[dict]:
        return time_dataset(self.groups(), self.host.times, self.host.notes)

    def title(self) -> str:
        if self.chk_view.isChecked():
            return self.host.view_title()
        nombres = [os.path.basename(os.path.normpath(f)) for f in self.host.folders]
        return ", ".join(nombres[:3]) + (" +%d" % (len(nombres) - 3) if len(nombres) > 3 else "") \
            or APP_NAME

    def rows(self) -> list[list]:
        """Una fila por archivo, y despues el total de cada alumno."""
        filas, totales = [], []
        for al in self.dataset():
            for a in al["files"]:
                inicios = [s["start"] for s in a["sessions"]]
                filas.append([al["name"], a["name"], a["seconds"], a["grade"], len(a["sessions"]),
                              self._when(min(inicios, default=0)),
                              self._when(max((s["start"] + max(0, s["seconds"])
                                              for s in a["sessions"]), default=0)), a["path"]])
            ns = [a["grade"] for a in al["files"] if a["grade"] is not None]
            totales.append([al["name"], "TOTAL", al["seconds"],
                            sum(ns) / len(ns) if ns else None, al["sessions"], "", "", al["folder"]])
        return filas + totales

    def write_csv(self, destino: str):
        coma = QLocale().decimalPoint() == ","
        dec = lambda t: t.replace(".", ",") if coma else t
        with open(destino, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";" if coma else ",")
            w.writerow(["Student", "File", "Time", "Hours", "Grade", "Sessions", "First", "Last",
                        "Path"])
            for alumno, archivo, s, nota, n, primero, ultimo, ruta in self.rows():
                w.writerow([alumno, archivo, format_clock(s), dec(_h(s)),
                            "" if nota is None else dec(format_grade(round(nota, 2))),
                            n, primero, ultimo, ruta])

    def write(self, clave: str, destino: str):
        """Sin dialogos, para que las pruebas usen este mismo camino."""
        if clave == "csv":
            self.write_csv(destino)
        elif clave == "sessions":
            write_time_sessions_csv(self.dataset(), destino)
        elif clave == "json":
            write_time_json(self.dataset(), destino)
        else:
            Path(destino).write_text(time_markdown(self.dataset(), self.title()),
                                     encoding="utf-8")

    def export_as(self, clave: str):
        ext = self.EXTS[clave]
        nombre = safe_file_name("Marking time - %s - %s" % (
            self.title(), datetime.date.today().strftime("%d-%m-%Y")))
        if clave == "sessions":
            nombre += " - sessions"
        filtro = {".csv": "CSV (*.csv)", ".md": "Markdown (*.md)", ".json": "JSON (*.json)"}[ext]
        destino, _ = QFileDialog.getSaveFileName(
            self, "Export marking time", os.path.join(self.host.export_dir or str(Path.home()),
                                                      nombre + ext), filtro)
        if not destino:
            return
        if not destino.lower().endswith(ext):
            destino += ext
        try:
            self.write(clave, destino)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, "Could not save:\n%s" % e)
            return
        self.host.export_dir = os.path.dirname(destino)
        self.host.touch()
        caja = QMessageBox(self)
        caja.setWindowTitle(APP_NAME)
        caja.setText("Saved to:\n%s" % destino)
        b_ver = caja.addButton("Show in folder", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton(QMessageBox.StandardButton.Close)
        caja.exec()
        if caja.clickedButton() is b_ver:
            reveal_in_file_manager(destino)

    def export_csv(self):
        self.export_as("csv")


class PreviewPane(QWidget):
    """Visor de una imagen. Se usa incrustado (abajo del centro) y en ventana.

    Carga a resolucion completa y en segundo plano, asi que la ventana sigue
    respondiendo mientras se abre una foto grande. max_side=0 es sin limite;
    un valor mayor que 0 decodifica reducido (mas rapido, menos detalle).
    """
    openBig = Signal()
    autoplay = False            # casilla Autoplay: los videos arrancan solos al abrirlos
    # preferencias que comparten la vista previa y la ventana grande, y que la
    # ventana principal guarda en la biblioteca
    onion_prefs = dict(ONION_DEFAULTS)      # papel cebolla: encendido, fotogramas y opacidad
    review_smooth = SMOOTH_DEFAULT          # estabilizacion del lapiz al anotar
    review_hold = 1                         # cuanto aguanta una anotacion nueva (o HOLD_NEXT)
    loop_default = True                     # los videos se repiten, salvo que se apague el bucle
    _panes = weakref.WeakSet()              # los visores vivos: lo que cambia uno lo ven todos

    def __init__(self, parent=None, max_side: int = 0, with_button: bool = True):
        super().__init__(parent)
        self.max_side = max_side
        self.path: str | None = None
        self.loaded_path: str | None = None
        self.path_b: str | None = None
        self.loaded_path_b: str | None = None
        self.comparing = False
        self.prefix = ""
        self.edit_for = lambda path: None     # lo rellena la ventana principal
        self.note_for = lambda path: None     # nota y comentario, tambien
        self._caption_base = ""
        self._caption_args: tuple = ()          # (ruta, *partes) del pie en pantalla
        self._rebuild = None                    # rehace el pie si cambia el modo ciego
        self._fitted = True
        self._tokens = [0, 0]                   # una ficha por hueco (A y B)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)         # A y B pueden ir a la vez
        self._signals = PreviewSignals()
        self._signals.done.connect(self._on_loaded, Qt.ConnectionType.QueuedConnection)

        self.scene = QGraphicsScene(self)
        self.item = QGraphicsPixmapItem()
        self.item_b = QGraphicsPixmapItem()     # la de encima, al comparar
        # sin esto, una foto grande encajada en el panel se ve dentada
        for it in (self.item, self.item_b):
            it.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
            it.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
            self.scene.addItem(it)
        self.item_b.setZValue(1)
        self.item_b.hide()
        self.view = ZoomView(self.scene, self)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.view.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform)
        themed(self.view, canvas=True)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # las flechas son de la rejilla
        self.view.zoomed.connect(self._on_zoom)
        self.view.clicked.connect(self._on_view_clicked)
        # al salir o irse la barra del GIF la vista cambia de alto sin que
        # cambie el panel: se reencaja igual. Con un video no: reencajar en
        # mitad de un salto de fotograma llegaba a colgar el reproductor
        self.view.resized.connect(
            lambda: self._fitted and not self.showing_video and self.fit())

        self.caption = QLabel("")
        themed(self.caption, css="color:%(caption)s; padding:2px 6px;")
        # un comentario largo en el pie no debe ensanchar la ventana: se corta
        self.caption.setSizePolicy(QSizePolicy.Policy.Ignored,
                                   QSizePolicy.Policy.Preferred)

        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.addWidget(self.caption, 1)
        self.bar = bar
        # nota y comentario de lo que se ve: la barra la pone attach_notes
        self.notes_box = None
        self.on_notes_toggled = lambda visible: None
        self.b_notes = QPushButton("  Grade")
        themed(self.b_notes, icon="rename")
        self.b_notes.setCheckable(True)
        self.b_notes.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_notes.toggled.connect(self._on_notes_button)
        self.b_notes.hide()
        bar.addWidget(self.b_notes)
        b_fit = QPushButton("Fit")
        themed(b_fit, icon="fit")
        b_fit.setToolTip("Fit the image in the panel (key 0)")
        b_fit.clicked.connect(self.fit)
        bar.addWidget(b_fit)
        if with_button:
            b_big = QPushButton("Open large")
            themed(b_big, std="SP_TitleBarMaxButton")
            b_big.clicked.connect(self.openBig.emit)
            bar.addWidget(b_big)

        # barra de comparacion: solo aparece al comparar dos imagenes
        self.cmp_bar = QWidget()
        cmp_lay = QHBoxLayout(self.cmp_bar)
        cmp_lay.setContentsMargins(6, 2, 6, 2)
        self.lbl_cmp = QLabel("")
        themed(self.lbl_cmp, css="color:%(caption)s;")
        cmp_lay.addWidget(self.lbl_cmp, 1)
        self.sld_opacity = QSlider(Qt.Orientation.Horizontal)
        self.sld_opacity.setRange(0, 100)
        self.sld_opacity.setValue(50)
        self.sld_opacity.setFixedWidth(220)
        self.sld_opacity.setToolTip("Opacity of the second image")
        self.sld_opacity.valueChanged.connect(self._on_opacity)
        cmp_lay.addWidget(self.sld_opacity)
        self.lbl_pct = QLabel("50 %")
        themed(self.lbl_pct, css="color:%(caption)s;")
        self.lbl_pct.setFixedWidth(42)
        cmp_lay.addWidget(self.lbl_pct)
        b_swap = QPushButton("Swap")
        themed(b_swap, icon="swap")
        b_swap.clicked.connect(self.swap_compare)
        cmp_lay.addWidget(b_swap)
        b_stop = QPushButton("Exit compare")
        themed(b_stop, std="SP_DialogCloseButton")
        b_stop.clicked.connect(self.stop_compare)
        cmp_lay.addWidget(b_stop)
        self.cmp_bar.hide()

        # barra de video: solo aparece con un video puesto. El reproductor se
        # crea la primera vez que hace falta, no al abrir el panel
        self.player = None
        self.audio = None
        self.video_item = None
        self.showing_video = False
        self.video_bar = QWidget()
        # dos filas: la barra de tiempo a todo el ancho y, debajo, los botones.
        # En una sola fila, con el bucle, a la barra no le quedaba sitio
        vid_col = QVBoxLayout(self.video_bar)
        vid_col.setContentsMargins(6, 2, 6, 2)
        vid_col.setSpacing(0)
        # los botones se reparten en dos grupos (WrapRow, mas abajo): en una
        # fila si caben y, si no, uno encima de otro, sin ensanchar la ventana
        vid_izq, vid_der = [], []

        class _Fila:
            """Lo justo de un layout para ir apuntando piezas a un grupo."""
            def __init__(self, piezas):
                self.piezas = piezas

            def addWidget(self, w):
                self.piezas.append(w)

            def addSpacing(self, px):
                self.piezas.append(int(px))

        vid_lay = _Fila(vid_izq)
        # fotograma a fotograma y fotogramas clave: estado del paso en curso
        self.marks_for = lambda path: []            # los rellena la ventana principal
        self.on_marks_changed = lambda path, marks, desc: None
        # anotar: comentarios y dibujos sobre un fotograma, que van a la biblioteca
        self.reviews_for = lambda path: []
        self.on_reviews_changed = lambda path, items, desc: None
        self.on_export_review = lambda path: None
        self.on_export_review_video = lambda path: None
        self.overlay = None                         # se crea con el reproductor
        self.review_on = False                      # el modo anotar, que se mantiene de video a video
        self._review_tool = "trazo"
        self._rv_key = None                         # (video, ms) de lo que ensena la barra
        self._rv_dirty = False                      # comentario escrito y sin guardar
        self._rv_list_sig = None
        self._frame_start_us = 0                    # inicio del fotograma que se ve
        self._frame_us = 40000                      # duracion de un fotograma
        self._want_us = None                        # fotograma al que se va
        self._tries = 0
        self._fps_known = False
        # moverse sin esperar al decodificador: los fotogramas ya leidos estan
        # en memoria (FrameCache) y se ensenan encima del video mientras se
        # arrastra la barra o se pasan fotogramas; al pararse, el reproductor
        # salta de verdad y deja el fotograma a su resolucion
        self.cache = FrameCache(self)
        self.cache.changed.connect(self._on_cache_changed)
        self._cache_key = None
        self.scrub_item = QGraphicsPixmapItem()     # el fotograma de memoria, encima del video
        self.scrub_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.scrub_item.setZValue(1)
        self.scrub_item.hide()
        self.scene.addItem(self.scrub_item)
        self._scrub_us = None                       # fotograma que se ensena desde memoria
        self._settle_tries = 0
        self._settling_us = None                    # ... y al que ya va el reproductor
        self._scrub_resume = False                  # se estaba reproduciendo al agarrar la barra
        self._seek_busy = False                     # un salto pedido y aun sin fotograma
        self._seek_next = None                      # el siguiente salto (solo el ultimo cuenta)
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.timeout.connect(self._settle_now)
        self._seek_guard = QTimer(self)             # un salto sin respuesta no bloquea los demas
        self._seek_guard.setSingleShot(True)
        self._seek_guard.setInterval(350)
        self._seek_guard.timeout.connect(self._seek_done)
        self.rate = 1.0                             # velocidad, que se mantiene de video a video
        # papel cebolla: los fotogramas vecinos como fantasmas sobre el que se ve
        self.onion = OnionItem()
        self.onion.hide()
        self.scene.addItem(self.onion)
        self._onion_key = None
        self._onion_bg = (None, None)               # (de que fotogramas, el fondo del plano)
        self._onion_ui = []                         # (boton, barra de fotogramas, barra de opacidad)
        self._onion_timer = QTimer(self)
        self._onion_timer.setSingleShot(True)
        self._onion_timer.setInterval(30)
        self._onion_timer.timeout.connect(self._build_onion)
        self.on_prefs_changed = lambda: None        # la ventana principal las guarda
        PreviewPane._panes.add(self)
        # Espacio reproduce y pausa siempre que haya un video o un GIF puesto
        # (escribiendo en una caja de texto sigue siendo un espacio). La
        # ventana grande ya tiene su Espacio, y dos atajos con la misma tecla
        # se anulan: alli own_space va a False y este se queda apagado
        self.own_space = True
        self.space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self, self.toggle_play)
        self.space_shortcut.setEnabled(False)

        self._video_tips = []                       # (accion, boton)
        SK.listeners.append(lambda: [b.setToolTip(shortcut_tip(a))
                                     for a, b in self._video_tips])

        def boton(accion, fn, barra=None):
            b = QToolButton()
            b.setAutoRaise(True)
            b.setToolTip(shortcut_tip(accion))
            self._video_tips.append((accion, b))
            themed(b, icon=accion)
            b.clicked.connect(fn)
            (barra or vid_lay).addWidget(b)     # vid_lay: el grupo que toque en ese momento
            return b

        self.b_key_prev = boton("key_prev", lambda: self.jump_keyframe(-1))
        self.b_frame_prev = boton("frame_prev", lambda: self.step_frame(-1))
        self.b_play = QToolButton()
        self.b_play.setAutoRaise(True)
        self.b_play.setToolTip("Play / pause")
        themed(self.b_play, icon="play")
        self.b_play.clicked.connect(self.toggle_play)
        vid_lay.addWidget(self.b_play)
        self.b_frame_next = boton("frame_next", lambda: self.step_frame(1))
        self.b_key_next = boton("key_next", lambda: self.jump_keyframe(1))
        self.sld_pos = MarkSlider()
        self.sld_pos.setToolTip("Drag to move through the video frame by frame; hold Shift while "
                                "dragging for fine steps, or roll the wheel to go one frame at a "
                                "time. A click plays from there. The green line is what is "
                                "already in memory; keyframes are marked above the bar.")
        self.sld_pos.sliderMoved.connect(self._on_seek)
        self.sld_pos.valueChanged.connect(self._on_seek_click)
        self.sld_pos.jumped.connect(self._on_seek_jumped)
        self.sld_pos.sliderPressed.connect(self._on_scrub_start)
        self.sld_pos.sliderReleased.connect(self._on_scrub_end)
        self.sld_pos.stepped.connect(self.step_frame)
        # encima, la pista de anotaciones: cuanto aguanta cada una en pantalla
        self.rv_track = ReviewTrack(self.sld_pos)
        self.rv_track.jumpTo.connect(self._on_review_jump)
        self.rv_track.holdEdited.connect(self._on_track_hold)
        self.rv_track.hide()
        vid_col.addWidget(self.rv_track)
        vid_col.addWidget(self.sld_pos)
        self.lbl_time = QLabel("0:00 / 0:00")
        themed(self.lbl_time, css="color:%(caption)s;")
        vid_lay.addSpacing(4)
        vid_lay.addWidget(self.lbl_time)
        # velocidad: el boton dice la que hay y, al pulsarlo, deja elegir otra
        self.b_rate = QToolButton()
        self.b_rate.setAutoRaise(True)
        self.b_rate.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_rate.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        menu_rate = QMenu(self.b_rate)
        for r in PLAY_RATES:
            menu_rate.addAction(self._rate_text(r), lambda r=r: self.set_rate(r))
        self.b_rate.setMenu(menu_rate)
        vid_lay.addWidget(self.b_rate)
        self._refresh_rate_ui()
        SK.listeners.append(self._refresh_rate_ui)
        vid_lay = _Fila(vid_der)
        self.lbl_key = QLabel("")
        self.lbl_key.setStyleSheet("color:%s; font-weight:bold;" % KEYFRAME_COLOR)
        steady_width(self.lbl_key, "◆ Keyframe", 78)    # aparece y desaparece al reproducir
        vid_lay.addWidget(self.lbl_key)
        self.b_key_add = boton("key_add", self.set_keyframe)
        self.b_key_del = boton("key_del", self.delete_keyframe)
        vid_lay.addSpacing(4)
        # bucle: el video entero o, con un tramo marcado, solo ese tramo. El
        # boton de bucle se mantiene al pasar de video; el tramo, no
        self.loop_on = PreviewPane.loop_default
        self.loop_in = None                         # ms, o None
        self.loop_out = None
        self.b_loop = boton("loop", lambda: None)
        self.b_loop.setCheckable(True)
        self.b_loop.setChecked(self.loop_on)
        self.b_loop.toggled.connect(self.set_loop)
        self.b_loop_in = boton("loop_in", self.set_loop_in)
        self.b_loop_out = boton("loop_out", self.set_loop_out)
        self.b_loop_clear = boton("loop_clear", self.clear_loop_range)
        self.lbl_loop = QLabel("")
        self.lbl_loop.setStyleSheet("color:%s; font-weight:bold;" % LOOP_COLOR)
        vid_lay.addWidget(self.lbl_loop)
        vid_lay.addSpacing(4)
        self._onion_controls(vid_lay)
        vid_lay.addSpacing(4)

        # los atajos, activos solo mientras hay un video (o un GIF) puesto
        self._video_shortcuts = []
        self._shortcut_ids = []
        for accion, fn in (("frame_prev", lambda: self.step_frame(-1)),
                           ("frame_next", lambda: self.step_frame(1)),
                           ("key_add", self.set_keyframe),
                           ("key_prev", lambda: self.jump_keyframe(-1)),
                           ("key_next", lambda: self.jump_keyframe(1)),
                           ("key_del", self.delete_keyframe),
                           ("loop", self.toggle_loop),
                           ("loop_in", self.set_loop_in),
                           ("loop_out", self.set_loop_out),
                           ("loop_clear", self.clear_loop_range),
                           ("onion", self.toggle_onion),
                           ("speed_down", lambda: self.bump_rate(-1)),
                           ("speed_up", lambda: self.bump_rate(1))):
            atajo = SK.bind(self, accion, fn)
            atajo.setEnabled(False)
            self._video_shortcuts.append(atajo)
            self._shortcut_ids.append(accion)
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.setInterval(2500)
        self._flash_timer.timeout.connect(
            lambda: self._caption_video() if self.showing_video else self.refresh_note())

        # anotar: dibujar sobre el fotograma y comentarlo; y, para ver lo
        # anotado, ir de un comentario al siguiente
        self.b_rv_prev = QToolButton()
        self.b_rv_prev.setAutoRaise(True)
        self.b_rv_prev.setText("\u25c0")
        self.b_rv_prev.setToolTip("Go to the previous comment")
        self.b_rv_prev.clicked.connect(lambda: self.jump_review(-1))
        self.b_rv_next = QToolButton()
        self.b_rv_next.setAutoRaise(True)
        self.b_rv_next.setText("\u25b6")
        self.b_rv_next.setToolTip("Go to the next comment")
        self.b_rv_next.clicked.connect(lambda: self.jump_review(1))
        self.b_annotate = QToolButton()
        self.b_annotate.setAutoRaise(True)
        self.b_annotate.setCheckable(True)
        self.b_annotate.setText(" Annotate")
        self.b_annotate.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.b_annotate.setToolTip("Draw on the video and comment on frames, like SyncSketch. "
                                   "Pause on a frame, draw or write; the time stamp is kept "
                                   "with the comment, and the PDF has a picture of each frame.")
        themed(self.b_annotate, icon="pencil")
        self.b_annotate.toggled.connect(self.set_review_mode)
        vid_lay.addWidget(self.b_rv_prev)
        vid_lay.addWidget(self.b_annotate)
        vid_lay.addWidget(self.b_rv_next)
        vid_lay.addSpacing(4)

        self.b_mute = QToolButton()
        self.b_mute.setAutoRaise(True)
        self.b_mute.setCheckable(True)
        self.b_mute.setToolTip("Mute")
        themed(self.b_mute, icon="volume")
        self.b_mute.toggled.connect(self._on_mute)
        vid_lay.addWidget(self.b_mute)
        self.sld_vol = QSlider(Qt.Orientation.Horizontal)
        self.sld_vol.setRange(0, 100)
        self.sld_vol.setValue(80)
        self.sld_vol.setFixedWidth(52)
        self.sld_vol.setToolTip("Volume")
        self.sld_vol.valueChanged.connect(self._on_volume)
        # el volumen va pegado a su boton: son una sola pieza al repartir la fila
        g_vol = QWidget()
        l_vol = QHBoxLayout(g_vol)
        l_vol.setContentsMargins(0, 0, 0, 0)
        l_vol.setSpacing(2)
        l_vol.addWidget(self.b_mute)
        l_vol.addWidget(self.sld_vol)
        vid_der[vid_der.index(self.b_mute)] = g_vol
        self.video_row = WrapRow(vid_izq, vid_der)
        for g in self.video_row.grupos:
            g.layout().hspace = 2
        vid_col.addWidget(self.video_row)
        # sin foco: las flechas y el espacio siguen siendo de la rejilla y del visor
        for w in (self.b_play, self.sld_pos, self.b_mute, self.sld_vol, self.b_key_prev,
                  self.b_frame_prev, self.b_frame_next, self.b_key_next, self.b_key_add,
                  self.b_key_del, self.b_loop, self.b_loop_in, self.b_loop_out,
                  self.b_loop_clear, self.b_annotate, self.b_rv_prev, self.b_rv_next):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.video_bar.hide()

        # la barra del modo anotar, encima de la del video
        self.review_bar = ReviewBar()
        self._rv_timer = QTimer(self)               # guarda el comentario al dejar de escribir
        self._rv_timer.setSingleShot(True)
        self._rv_timer.setInterval(700)
        self._rv_timer.timeout.connect(self.flush_review)
        rb = self.review_bar
        rb.toolChanged.connect(self._on_review_tool)
        rb.colorChanged.connect(self._on_review_color)
        rb.levelChanged.connect(self._on_review_level)
        rb.smoothChanged.connect(self._on_review_smooth)
        rb.sld_smooth.setValue(PreviewPane.review_smooth)
        rb.undoShape.connect(self.undo_review_shape)
        rb.clearDrawing.connect(self.clear_review_drawing)
        rb.commentTyped.connect(self._on_review_typed)
        rb.commentSubmitted.connect(self.flush_review)
        rb.deleteHere.connect(self.delete_review)
        rb.exportPdf.connect(self._on_review_export)
        rb.exportVideo.connect(self._on_review_export_video)
        rb.holdChanged.connect(self._on_review_hold)
        rb.jumpTo.connect(self._on_review_jump)
        self.review_bar.hide()

        # barra de GIF: solo con un GIF animado puesto. Arranca solo (no suena)
        # y se mueve fotograma a fotograma con las mismas teclas que un video
        self.gif = GifPlayer(self)
        self.gif.frameShown.connect(self._on_gif_frame)
        self.showing_gif = False
        self._gif_new = False
        self._gif_resume = False
        self.gif_bar = QWidget()
        gif_lay = QHBoxLayout(self.gif_bar)
        gif_lay.setContentsMargins(6, 2, 6, 2)
        self.b_gif_prev = boton("frame_prev", lambda: self.step_frame(-1), gif_lay)
        self.b_gif_play = QToolButton()
        self.b_gif_play.setAutoRaise(True)
        self.b_gif_play.setToolTip("Play / pause")
        themed(self.b_gif_play, icon="pause")
        self.b_gif_play.clicked.connect(self.toggle_play)
        gif_lay.addWidget(self.b_gif_play)
        self.b_gif_next = boton("frame_next", lambda: self.step_frame(1), gif_lay)
        self.sld_gif = MarkSlider()
        self.sld_gif.setToolTip("Drag to move through the frames of the GIF (hold Shift for fine "
                                "steps, or roll the wheel to go one frame at a time)")
        self.sld_gif.valueChanged.connect(self._on_gif_seek)
        self.sld_gif.stepped.connect(self.step_frame)
        gif_lay.addWidget(self.sld_gif, 1)
        self.lbl_gif = QLabel("")
        themed(self.lbl_gif, css="color:%(caption)s;")
        gif_lay.addWidget(self.lbl_gif)
        gif_lay.addSpacing(8)
        # bucle, como en los videos: encendido de entrada, como en un navegador
        self.gif_loop_on = True
        self.b_gif_loop = boton("loop", lambda: None, gif_lay)
        self.b_gif_loop.setCheckable(True)
        self.b_gif_loop.setChecked(True)
        self.b_gif_loop.toggled.connect(self.set_gif_loop)
        self.b_gif_loop_in = boton("loop_in", self.set_loop_in, gif_lay)
        self.b_gif_loop_out = boton("loop_out", self.set_loop_out, gif_lay)
        self.b_gif_loop_clear = boton("loop_clear", self.clear_loop_range, gif_lay)
        self.lbl_gif_loop = QLabel("")
        self.lbl_gif_loop.setStyleSheet("color:%s; font-weight:bold;" % LOOP_COLOR)
        gif_lay.addWidget(self.lbl_gif_loop)
        gif_lay.addSpacing(8)
        self._onion_controls(gif_lay)
        self.gif.finished.connect(self._gif_state)
        for w in (self.b_gif_prev, self.b_gif_play, self.b_gif_next, self.sld_gif,
                  self.b_gif_loop, self.b_gif_loop_in, self.b_gif_loop_out,
                  self.b_gif_loop_clear):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.gif_bar.hide()

        # el sitio de la imagen: el visor, o el editor que pone la ventana principal
        self.area = QStackedWidget()
        self.area.addWidget(self.view)
        self.editor = None
        self.on_mode_changed = lambda: None     # empieza o acaba una comparacion
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.area, 1)
        lay.addWidget(self.review_bar)
        lay.addWidget(self.video_bar)
        lay.addWidget(self.gif_bar)
        lay.addWidget(self.cmp_bar)
        lay.addLayout(bar)
        self._lay = lay

        self._timer = QTimer(self)          # evita cargar cada imagen al pasar
        self._timer.setSingleShot(True)     # rapido con las flechas
        self._timer.setInterval(110)
        self._timer.timeout.connect(self._load)

    def _on_zoom(self):
        self._fitted = False

    # --- el editor en el sitio de la imagen ---------------------------------
    def set_editor(self, ed):
        """Se dibuja directamente aqui: el editor ocupa el sitio de la imagen y
        su zona de abajo va justo debajo, en una fila propia a todo el ancho.
        (Metida en la barra del pie, entre el nombre y los botones, le quedaba
        tan poco ancho que se partia en cinco filas y las ultimas no se veian.)"""
        self.clear_editor()
        self.editor = ed
        self.area.addWidget(ed)
        ed.zona_abajo.setContentsMargins(6, 3, 6, 1)
        self._lay.insertWidget(self._lay.indexOf(self.area) + 1, ed.zona_abajo)
        self.show_editor(True)

    def show_editor(self, si: bool):
        """El editor o el visor en el sitio de la imagen. Un video o un GIF
        necesitan el visor a la vista ya: oculto no recibe fotogramas."""
        if self.editor is None:
            si = False
        self.area.setCurrentWidget(self.editor if si else self.view)
        if self.editor is not None:
            self.editor.zona_abajo.setVisible(si)

    def clear_editor(self):
        ed = self.editor
        if ed is None:
            return
        self.editor = None
        self.area.setCurrentWidget(self.view)
        self.area.removeWidget(ed)
        self._lay.removeWidget(ed.zona_abajo)

    def editing(self) -> bool:
        return self.editor is not None and self.area.currentWidget() is self.editor

    # --- nota y comentario -------------------------------------------------
    def attach_notes(self, host, visible: bool):
        """Pone debajo del visor la barra de nota y comentario de lo que se ve."""
        self.notes_box = NoteEditor(host, compact=True, parent=self)
        self.notes_box.pane = self
        self.notes_box.say = self.flash
        self._lay.insertWidget(self._lay.count() - 1, self.notes_box)
        self.b_notes.setToolTip("Show or hide the grade and comment of this file (%s)"
                                % SK.text("note"))
        self.b_notes.blockSignals(True)
        self.b_notes.setChecked(visible)
        self.b_notes.blockSignals(False)
        self.notes_box.load(self.note_path())
        self.sync_notes_ui()

    def note_path(self) -> str | None:
        """El archivo de la barra de notas: el que se ve (al comparar, ninguno)."""
        return None if self.comparing else self.path

    def sync_notes_ui(self):
        """Barra y boton segun esten ocultas o no las notas en la ventana principal."""
        if self.notes_box is None:
            return
        todas = self.notes_box.host.show_notes
        self.b_notes.setVisible(todas)
        visible = todas and self.b_notes.isChecked()
        if not visible:
            foco = QApplication.focusWidget()
            if foco is not None and self.notes_box.isAncestorOf(foco):
                self.notes_box.commit()
                self.view.setFocus()
        self.notes_box.setVisible(visible)

    def _on_notes_button(self, visible: bool):
        self.sync_notes_ui()
        self.on_notes_toggled(visible)

    def open_notes(self):
        """Tecla N en un visor: abre la barra si estaba cerrada y va a la nota."""
        if self.notes_box is None:
            return
        if not self.notes_box.host.show_notes:
            self.flash("Grades and comments are hidden (%s)" % SK.text("show_notes"))
            return
        if self.note_path() is None:
            return
        self.b_notes.setChecked(True)
        self.notes_box.focus_grade()

    def reset_grade(self):
        """La tecla de borrar la nota en un visor: la del archivo que ensena."""
        if self.notes_box is None or not self.notes_box.host.show_notes \
                or self.note_path() is None:
            return
        if not self.notes_box.reset_grade():
            self.flash("This file has no grade")

    def _cap(self, path: str | None, *partes: str) -> str:
        """El pie sin nota: 'n / total  ·  nombre  ·  partes'. En modo ciego, sin nombre."""
        cuerpo = "   ·   ".join(p for p in (shown_name(path),) + partes if p)
        return self.prefix + cuerpo if cuerpo else self.prefix.rstrip(" \u00b7")

    def say_caption(self, fn):
        """Un texto suelto en el pie. fn lo rehace cuando cambia el modo ciego."""
        self._rebuild = lambda: self.caption.setText(fn())
        self._rebuild()

    def refresh_names(self):
        """Tras activar o quitar el modo ciego: rehace los textos que llevan nombre."""
        if self._rebuild is not None:
            self._rebuild()
        if self.comparing and self.path and self.path_b:
            self._set_compare_label(self.path, self.path_b)
        if self.notes_box is not None:
            self.notes_box.show_file_label()

    def _set_compare_label(self, path_a: str, path_b: str):
        self.lbl_cmp.setText("A  vs  B" if _blind else
                             "A: %s     B: %s" % (os.path.basename(path_a),
                                                  os.path.basename(path_b)))

    def _compare_caption(self) -> str:
        if _blind or not (self.loaded_path and self.loaded_path_b):
            return "Comparing"
        return "Comparing   ·   %s  /  %s" % (os.path.basename(self.loaded_path),
                                               os.path.basename(self.loaded_path_b))

    def _show_caption(self, path: str | None, *partes: str):
        """El pie de un archivo ya abierto, con su nota y su comentario detras."""
        self._caption_args = (path, *partes)
        self._paint_caption()

    def _paint_caption(self):
        path, *partes = self._caption_args
        texto = self._cap(path, *partes)
        self._caption_base = texto
        self._rebuild = self._paint_caption
        nota = self.note_for(self.loaded_path) or {}
        extra = []
        if "grade" in nota:
            extra.append("Grade %s" % format_grade(nota["grade"]))
        comentario = nota.get("comment", "")
        if comentario:
            linea = " ".join(comentario.split())
            extra.append("\u201c%s\u201d" % (linea if len(linea) <= 70
                                               else linea[:69].rstrip() + "\u2026"))
        self.caption.setText("   ·   ".join([texto] + extra))
        self.caption.setToolTip(comentario)

    def refresh_note(self):
        """Tras cambiar la nota del archivo que se esta viendo."""
        if self._caption_base and not self.comparing:
            self._paint_caption()

    def show_path(self, path: str | None, immediate: bool = False):
        if (not immediate and path is not None and self.showing_video and not self.comparing
                and path == self.path == self.loaded_path):
            # el mismo video otra vez (deshacer vuelve a elegir la fila): sin
            # recargarlo, que si no se perdia el fotograma en que estabas
            return
        self.flush_review()                 # lo escrito, al video de antes
        if self.comparing:
            self.stop_compare(refit=False)
        self.path = path
        if self.editor is not None and path != self.editor.path:
            self.show_editor(False)         # lo que llega no es del editor
        self._tokens[0] += 1                # invalida lo que estuviera cargando
        self._timer.stop()
        if self.notes_box is not None:
            self.notes_box.set_path(path)
        self._caption_base = ""
        self._rebuild = None
        self.caption.setToolTip("")
        if path is None:
            self.stop_video()
            self.stop_gif()
            self.loaded_path = None
            self.item.setPixmap(QPixmap())
            self.caption.setText("")
            return
        # se anuncia ya el nombre y se deja la imagen anterior hasta que llegue
        self.say_caption(lambda: self._cap(path, "opening…"))
        self._load() if immediate else self._timer.start()

    def _load(self):
        if not self.path:
            return
        if is_video(self.path) and HAS_VIDEO:
            self._load_video(self.path)
            return
        self.stop_video()
        if is_gif(self.path):
            if self.showing_gif and self.gif.path == self.path:
                # el mismo GIF (otra edicion, o Z de antes/despues): sin
                # volver al primer fotograma
                self.gif.set_edit(self.edit_for(self.path))
                self._caption_gif()
                return
            if self._load_gif(self.path):
                return
        self.stop_gif()                     # un GIF quieto va como cualquier imagen
        self._pool.start(PreviewTask(0, self._tokens[0], self.path,
                                     self.max_side, self._signals,
                                     self.edit_for(self.path)))

    # --- GIF animado -------------------------------------------------------
    def _load_gif(self, path: str) -> bool:
        self.showing_gif = True             # antes de abrir: el primer fotograma
        self._gif_new = True                # llega ya dentro de open()
        self.loaded_path = path
        if not self.gif.open(path, self.max_side, self.edit_for(path)):
            self.showing_gif = False
            return False
        self.sld_gif.blockSignals(True)
        self.sld_gif.setRange(0, self.gif.count - 1)
        self.sld_gif.setValue(0)
        self.sld_gif.blockSignals(False)
        self.sld_gif.set_frames(1, cells=False, first_label=1)
        self.gif_bar.show()
        self.gif.loop = self.gif_loop_on
        self.gif.range = None                       # el tramo es de cada GIF
        self._refresh_gif_loop_ui()
        self._enable_shortcuts()
        self.gif.play()
        self._gif_state()
        return True

    def stop_gif(self):
        if not self.showing_gif:
            return
        self.gif.close()
        self.showing_gif = False
        self._gif_resume = False
        self._hide_onion()
        self.gif_bar.hide()
        self._enable_shortcuts()

    def _on_gif_frame(self, i: int):
        if not self.showing_gif:
            return
        self.item.setPixmap(QPixmap.fromImage(self.gif.image))
        if self._gif_new:
            self._gif_new = False
            self.scene.setSceneRect(self.item.boundingRect())
            self.fit()
            self._caption_gif()
        self.sld_gif.blockSignals(True)
        self.sld_gif.setValue(i)
        self.sld_gif.blockSignals(False)
        self.lbl_gif.setText("frame %d / %d" % (i + 1, self.gif.count))
        steady_width(self.lbl_gif, "frame %d / %d" % (self.gif.count, self.gif.count))
        self._schedule_onion()

    def _on_gif_seek(self, i: int):
        if self.showing_gif and i != self.gif.index:
            self.gif.pause()
            self.gif.go(i)
            self._gif_state()

    def _gif_state(self):
        themed(self.b_gif_play, icon="pause" if self.gif.playing else "play")
        self._onion_key = None
        self._build_onion() if self.showing_gif and not self.gif.playing else self._hide_onion()

    def _hide_onion(self):
        self._onion_key = None
        if self.onion.isVisible():
            self.onion.set_content([], [])
            self.onion.hide()

    def _caption_gif(self):
        w, h = self.gif.size.width(), self.gif.size.height()
        e = self.edit_for(self.gif.path)
        if not is_empty_edit(e):
            w, h = edited_size(e, w, h)
        self._show_caption(self.gif.path, "%d x %d" % (w, h),
                           "GIF, %d frames%s"
                           % (self.gif.count, "   (scaled down to be able to show it)"
                              if self.gif.reduced else ""))

    # --- video -------------------------------------------------------------
    def _ensure_player(self):
        if self.player is not None:
            return
        self.video_item = QGraphicsVideoItem()
        # la caja se le da ya con la proporcion del video (_set_video_box), y
        # la llena entera: si se le deja a el cuadrarlo, en un video grabado en
        # vertical se queda con la franja de en medio (ver shown_video_size)
        self.video_item.setAspectRatioMode(Qt.AspectRatioMode.IgnoreAspectRatio)
        self.video_item.hide()
        self.scene.addItem(self.video_item)
        self.video_item.nativeSizeChanged.connect(self._on_native_size)
        self.overlay = ReviewOverlay()
        self.overlay.hide()
        self.overlay.smooth = PreviewPane.review_smooth
        self.overlay.on_press = self._leave_text
        self.overlay.can_draw = self._review_can_draw
        self.overlay.on_shape = self._on_review_shape
        self.overlay.on_text = self._on_review_text
        self.scene.addItem(self.overlay)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video_item)
        self.player.durationChanged.connect(self._on_duration)
        self.player.positionChanged.connect(self._on_position)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(self._on_video_error)
        self.player.metaDataChanged.connect(self._on_metadata)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.video_item.videoSink().videoFrameChanged.connect(self._on_video_frame)
        self._on_volume(self.sld_vol.value())

    def _load_video(self, path: str):
        """Abre en pausa (se ve el primer fotograma y no suena nada al pasar),
        o reproduciendo si la casilla Autoplay esta puesta."""
        self.stop_gif()
        self._ensure_player()
        self.flush_review()
        self._rv_key = None
        self._rv_list_sig = None
        qt_call(self.player, "stop")
        self.item.setPixmap(QPixmap())
        self.item.hide()
        self.video_item.show()
        self.showing_video = True
        self.loaded_path = path
        self.video_bar.show()
        self.sld_pos.blockSignals(True)
        self.sld_pos.setRange(0, 0)
        self.sld_pos.blockSignals(False)
        self._frame_start_us, self._frame_us = 0, 40000
        self._fps_known = False
        self._want_us = None
        self._reset_scrub()
        self.cache.close()
        self._cache_key = None
        self.sld_pos.set_cached([])
        self.sld_pos.set_frames(0)
        self.lbl_time.setText("0:00 / 0:00")
        self._enable_shortcuts()
        self.refresh_marks()
        self.loop_in = self.loop_out = None
        qt_call(self.player, "setSource", ("QUrl", QUrl.fromLocalFile(path)))
        qt_call(self.player, "setPlaybackRate", ("qreal", float(self.rate)))
        self._apply_loop()
        if PreviewPane.autoplay:
            qt_call(self.player, "play")
        else:
            qt_call(self.player, "pause")
        self._apply_review_ui()
        self._caption_video()

    def stop_video(self):
        """Para y suelta el archivo (en Windows, si no, no se podria mover)."""
        self.flush_review()
        self.cache.close()
        self._cache_key = None
        self._reset_scrub()
        if self.player is not None:
            qt_call(self.player, "stop")
            qt_call(self.player, "setSource", ("QUrl", QUrl()))
        if self.showing_video:
            self.showing_video = False
            self._want_us = None
            self._build_onion()
            self.video_item.hide()
            self.item.show()
            self.video_bar.hide()
            self.rv_track.hide()
            self._rv_key = None
            self._apply_review_ui()
        self._enable_shortcuts()

    # --- fotograma a fotograma ---------------------------------------------
    #  QMediaPlayer no sabe avanzar un fotograma: solo saltar a un milisegundo.
    #  Se salta al primer cuarto del fotograma que toca (al centro, en algunos
    #  AVI cerca de un fotograma completo, el decodificador se pasaba al
    #  siguiente) y, al llegar, se comprueba cual ha salido; si no es, se
    #  reintenta un poco antes o despues.
    def _on_metadata(self):
        fps = self.player.metaData().value(QMediaMetaData.Key.VideoFrameRate)
        try:
            fps = float(fps)
        except (TypeError, ValueError):
            fps = 0.0
        self._fps_known = fps > 0
        if fps > 0:
            self._frame_us = 1_000_000 / fps
        self._sync_timeline()

    def _on_video_frame(self, frame):
        if not self.showing_video or not frame.isValid() or frame.startTime() < 0:
            return
        inicio, fin = frame.startTime(), frame.endTime()
        if fin > inicio and not self._fps_known and abs((fin - inicio) - self._frame_us) > 1:
            self._frame_us = fin - inicio        # sin fps en el archivo: el fotograma lo dice
            self._sync_timeline()
        self._frame_start_us = inicio
        # dos videos seguidos de la misma medida y distinto giro: Qt no avisa
        caja = self._video_box(frame)
        if caja.isValid() and not caja.isEmpty() and caja != self.video_item.size():
            self._set_video_box(caja)
        if self._loop_jump(inicio):
            return
        if self._want_us is not None:
            error = inicio - self._want_us
            if abs(error) <= self._frame_us * 0.3 or self._tries >= 3:
                self._want_us = None
            else:
                self._tries += 1
                # se paso: justo al empezar el fotograma; se quedo corto: mas adentro
                destino = self._want_us + (1000 if error > 0 else self._frame_us * 0.6)
                self._seek_ms(int(math.ceil(destino / 1000)))
                self._seek_guard.start()
        if self._want_us is None:
            self._seek_done()
        self._refresh_frame_ui()

    def current_frame_us(self) -> float:
        """El fotograma actual: el que se ensena desde memoria; si no, aquel al
        que se esta yendo (pulsaciones seguidas); si no, el del reproductor."""
        if self._scrub_us is not None:
            return self._scrub_us
        return self._want_us if self._want_us is not None else self._frame_start_us

    def _sync_timeline(self):
        """La barra sabe cuanto dura un fotograma (regla y ajuste) y la memoria
        de fotogramas se pone a leer en cuanto se conocen los fps y la duracion."""
        if not self.showing_video or self.player is None:
            return
        self.sld_pos.set_frames(self._frame_us / 1000.0)
        dur = self.player.duration()
        clave = (self.loaded_path, round(self._frame_us, 1), dur)
        if dur > 0 and clave != self._cache_key:
            self._cache_key = clave
            self.sld_pos.set_cached([])
            self.cache.open(self.loaded_path, self._frame_us, dur)
            self.cache.hold(self.is_playing())
            self.cache.focus(self.frame_index())

    # --- moverse sin esperar: fotogramas de memoria -------------------------
    def _reset_scrub(self):
        self._settle.stop()
        self._seek_guard.stop()
        self._scrub_us = self._settling_us = self._seek_next = None
        self._seek_busy = False
        self._scrub_resume = False
        self.scrub_item.hide()
        self.scrub_item.setPixmap(QPixmap())

    def _show_proxy(self, img: QImage):
        """El fotograma de memoria encima del video, a su mismo tamano."""
        self.scrub_item.setPixmap(QPixmap.fromImage(img))
        tam = self.video_item.size() if self.video_item is not None else QSizeF()
        if not tam.isEmpty() and img.width() > 0 and img.height() > 0:
            self.scrub_item.setTransform(QTransform.fromScale(tam.width() / img.width(),
                                                              tam.height() / img.height()))
        self.scrub_item.show()

    def _hide_proxy(self):
        self._settle.stop()
        self._scrub_us = self._settling_us = None
        if self.scrub_item.isVisible():
            self.scrub_item.hide()

    def _settle_now(self):
        """Parado sobre un fotograma de memoria: el reproductor va a ese mismo,
        y cuando llega el de verdad se quita el de memoria."""
        self._settle.stop()
        if self._scrub_us is None or self.player is None or not self.showing_video:
            return
        if self._settling_us != self._scrub_us:
            self._settling_us = self._scrub_us
            self._seek_frame_us(self._scrub_us)

    def _seek_done(self):
        """Llego el fotograma del ultimo salto: se quita el de memoria si era ese
        y, si mientras tanto se pidio otro, se va a el (solo al ultimo)."""
        self._seek_guard.stop()
        self._seek_busy = False
        if self._settling_us is not None:
            llegado, self._settling_us = self._settling_us, None
            if self._scrub_us == llegado:
                if abs(self._frame_start_us - llegado) <= self._frame_us * 0.5:
                    self._scrub_us = None
                    self.scrub_item.hide()
                elif self._settle_tries < 2:
                    self._settle_tries += 1     # salio otro fotograma: se vuelve a pedir
                    self._settle.start(120)
        if self._seek_next is not None:
            us, self._seek_next = self._seek_next, None
            self._seek_frame_us(us)

    def _on_scrub_start(self):
        """Se agarra la barra: en pausa mientras se arrastra."""
        if not self.showing_video or self.player is None:
            return
        self._scrub_resume = self.is_playing()
        if self._scrub_resume:
            qt_call(self.player, "pause")

    def _on_scrub_end(self):
        if not self.showing_video or self.player is None:
            return
        self._settle_now()
        if self._scrub_resume:
            self._scrub_resume = False
            self._play_from_here()

    def _play_from_here(self):
        salto = self._scrub_us is not None or self._seek_busy     # hay un salto en cola
        if self._scrub_us is not None:
            self._settle_now()                  # el reproductor, a donde se estaba viendo
        self._want_us = None
        self._seek_next = None
        self._play_after_seek() if salto else qt_call(self.player, "play")

    def frame_index(self, us: float | None = None) -> int:
        us = self.current_frame_us() if us is None else us
        return int(round(us / (self._frame_us or 40000)))

    def _go_to_frame_us(self, inicio_us: float, settle_ms: int = STEP_SETTLE_MS):
        """Va al fotograma que empieza en inicio_us. Si esta en memoria se ve
        al momento y el reproductor salta cuando uno se para (settle_ms); si
        no, salta ya, pero nunca con mas de un salto en curso: de los que se
        pidan mientras tanto solo se hace el ultimo."""
        if self.player is None:
            return
        if self.is_playing():
            qt_call(self.player, "pause")
        ultimo = max(0.0, self.player.duration() * 1000 - self._frame_us)
        inicio_us = max(0.0, min(inicio_us, ultimo))
        # redondeado a un fotograma entero: los tiempos guardados son en ms
        inicio_us = round(inicio_us / self._frame_us) * self._frame_us
        img = self.cache.image(int(round(inicio_us / self._frame_us)))
        if img is not None:
            self._want_us = None
            self._seek_next = None
            if self._scrub_us != inicio_us:
                self._settle_tries = 0
            self._scrub_us = inicio_us
            self._show_proxy(img)
            if self._settling_us != inicio_us:
                self._settle.start(max(0, int(settle_ms)))
            self._refresh_frame_ui()
            return
        self._hide_proxy()
        self._want_us = inicio_us               # ya cuenta como el actual (pulsaciones seguidas)
        if self._seek_busy:
            self._seek_next = inicio_us
        else:
            self._seek_frame_us(inicio_us)
        self._refresh_frame_ui()

    def _seek_frame_us(self, inicio_us: float):
        """El salto de verdad del reproductor, con su comprobacion al llegar."""
        self._want_us = inicio_us
        self._tries = 0
        self._seek_busy = True
        self._seek_guard.start()
        self._seek_ms(int(round((inicio_us + self._frame_us / 4) / 1000)))

    def _seek_ms(self, ms: int):
        """El salto de verdad (ver qt_call: nunca player.setPosition a pelo)."""
        qt_call(self.player, "setPosition", ("qint64", int(ms)))

    def _play_after_seek(self):
        qt_call(self.player, "play")

    def step_frame(self, delta: int):
        if self.showing_gif:
            self.gif.step(delta)
            self._gif_state()
            return
        if not self.showing_video:
            return
        self._go_to_frame_us(self.current_frame_us() + delta * self._frame_us)

    # --- fotogramas clave --------------------------------------------------
    def marks(self) -> list[int]:
        return sorted(self.marks_for(self.loaded_path)) if self.loaded_path else []

    def _mark_here(self) -> int | None:
        actual = self.current_frame_us()
        for ms in self.marks():
            if abs(ms * 1000 - actual) < self._frame_us / 2:
                return ms
        return None

    def refresh_marks(self):
        """Tras cambiar las marcas desde fuera (deshacer, importar)."""
        self.sld_pos.set_marks(self.marks())
        self._rv_list_sig = None
        self._refresh_frame_ui()
        self._sync_review(force=True)

    def set_keyframe(self):
        if not self.showing_video:
            return
        if self.is_playing():
            qt_call(self.player, "pause")
        if self._mark_here() is not None:
            self.flash("This frame is already a keyframe")
            return
        ms = int(round(self.current_frame_us() / 1000))
        marcas = sorted(self.marks() + [ms])
        self.on_marks_changed(self.loaded_path, marcas,
                              "set keyframe at frame %d" % self.frame_index())
        self.refresh_marks()
        self.flash("Keyframe set at frame %d" % self.frame_index())

    def delete_keyframe(self):
        if not self.showing_video:
            return
        ms = self._mark_here()
        if ms is None:
            self.flash("No keyframe on this frame")
            return
        marcas = [m for m in self.marks() if m != ms]
        self.on_marks_changed(self.loaded_path, marcas,
                              "delete keyframe at frame %d" % self.frame_index())
        self.refresh_marks()
        self.flash("Keyframe deleted")

    def jump_keyframe(self, sentido: int):
        if not self.showing_video:
            return
        actual = self.current_frame_us()
        margen = self._frame_us / 2
        if sentido < 0:
            antes = [ms for ms in self.marks() if ms * 1000 < actual - margen]
            destino = antes[-1] if antes else None
        else:
            despues = [ms for ms in self.marks() if ms * 1000 > actual + margen]
            destino = despues[0] if despues else None
        if destino is None:
            self.flash("No %s keyframe" % ("earlier" if sentido < 0 else "later"))
            return
        self._go_to_frame_us(destino * 1000)

    def flash(self, texto: str):
        """Un aviso corto en el pie, que se va solo."""
        self.say_caption(lambda: self._cap(self.loaded_path, texto))
        self._flash_timer.start()

    def _refresh_frame_ui(self):
        if not self.showing_video or self.player is None:
            return
        marcas = self.marks()
        aqui = self._mark_here() is not None
        total = int(round(self.player.duration() * 1000 / (self._frame_us or 40000)))
        formato = "%s / %s   frame %d%s"
        dur = format_duration(self.player.duration())
        self.lbl_time.setText(formato % (format_duration(self.current_frame_us() / 1000), dur,
                                         self.frame_index(), " / %d" % total if total else ""))
        # el ancho, el del texto mas largo de este video: asi no tiembla la ventana
        steady_width(self.lbl_time, formato % (dur, dur, max(total, self.frame_index()),
                                               " / %d" % total if total else ""))
        self.lbl_key.setText("◆ Keyframe" if aqui else "")
        self.b_key_del.setEnabled(aqui)
        antes = any(ms * 1000 < self.current_frame_us() - self._frame_us / 2 for ms in marcas)
        despues = any(ms * 1000 > self.current_frame_us() + self._frame_us / 2 for ms in marcas)
        self.b_key_prev.setEnabled(antes)
        self.b_key_next.setEnabled(despues)
        if not self.is_playing() and not self.sld_pos.isSliderDown():
            # en pausa la aguja se clava en el principio de su fotograma
            ms = int(round(self.current_frame_us() / 1000))
            if self.sld_pos.value() != ms:
                self.sld_pos.blockSignals(True)
                self.sld_pos.setValue(ms)
                self.sld_pos.blockSignals(False)
        self.cache.focus(self.frame_index())
        self._sync_review()
        self._schedule_onion()

    GIF_SHORTCUTS = {"frame_prev", "frame_next", "loop", "loop_in", "loop_out", "loop_clear",
                     "onion"}

    def _enable_shortcuts(self):
        """Los atajos del reproductor: todos con un video; con un GIF, los de
        fotograma y los de bucle (los fotogramas clave son solo de video)."""
        for id, atajo in zip(self._shortcut_ids, self._video_shortcuts):
            atajo.setEnabled(self.showing_video
                             or (self.showing_gif and id in self.GIF_SHORTCUTS))
        self.space_shortcut.setEnabled(bool(self.own_space
                                            and (self.showing_video or self.showing_gif)))

    # --- anotar: comentarios y dibujos sobre un fotograma --------------------
    #  Cada anotacion es del fotograma en que se hizo (su ms, como un fotograma
    #  clave). Se guarda en la biblioteca, con su deshacer; aqui solo se ensena.
    def reviews(self) -> list[dict]:
        return list(self.reviews_for(self.loaded_path)) if self.loaded_path else []

    def _review_tol(self) -> float:
        return max(1.0, self._frame_us / 2000)

    def _review_ms_now(self) -> int:
        return int(round(self.current_frame_us() / 1000))

    def _review_here(self, lista: list[dict] | None = None):
        lista = self.reviews() if lista is None else lista
        i = review_index(lista, self._review_ms_now(), self._review_tol())
        return lista[i] if i is not None else None

    def set_review_mode(self, on: bool):
        self.review_on = bool(on)
        if self.b_annotate.isChecked() != self.review_on:
            self.b_annotate.blockSignals(True)
            self.b_annotate.setChecked(self.review_on)
            self.b_annotate.blockSignals(False)
        if self.review_on and self.is_playing():
            qt_call(self.player, "pause")                 # se anota sobre un fotograma quieto
        if not self.review_on:
            self.flush_review()
        self._apply_review_ui()
        self._sync_review(force=True)
        if self.showing_video and self._fitted:
            QTimer.singleShot(80, self.fit)     # la barra cambia el alto de la vista

    def _apply_review_ui(self):
        activo = self.showing_video and self.review_on
        self.review_bar.setVisible(activo)
        if self.overlay is not None:
            self.overlay.setVisible(self.showing_video)
            self.overlay.set_tool(self._review_tool if activo else None)

    def _sync_review(self, force: bool = False):
        """Pone al dia lo que depende del fotograma: el dibujo encima, el
        comentario (en la barra, o abajo en el video), las marcas de la barra
        de tiempo y la barra de anotar. Barato: solo rehace si cambio de fotograma."""
        if not self.showing_video or self.overlay is None:
            return
        a = self._review_here()
        ms = a["ms"] if a else self._review_ms_now()
        if (self.loaded_path, ms) != self._rv_key:
            self.flush_review()                 # lo escrito, al fotograma que se deja
            a = self._review_here()
            ms = a["ms"] if a else self._review_ms_now()
            force = True
        elif not force:
            return
        self._rv_key = (self.loaded_path, ms)
        lista = self.reviews()
        self.sld_pos.set_review_marks([x["ms"] for x in lista])
        # lo que se ve: la anotacion de este fotograma o una anterior que aun aguanta
        f_ms = self._frame_us / 1000.0
        total = self.player.duration() if self.player is not None else 0
        visto = review_shown(lista, self.current_frame_us() / 1000.0, f_ms, total)
        s = lista[visto] if visto is not None else None
        self.rv_track.set_items(lista, f_ms, total, visto)
        self._show_track(bool(lista) or self.review_on)
        tiene_texto = bool(s and s["comment"].strip())
        self.overlay.set_content(list(s["draw"]) if s else [],
                                 review_text(s) if tiene_texto and not self.review_on else "")
        margen = self._frame_us / 2
        antes = any(x["ms"] * 1000 < self.current_frame_us() - margen for x in lista)
        despues = any(x["ms"] * 1000 > self.current_frame_us() + margen for x in lista)
        self.b_rv_prev.setEnabled(antes)
        self.b_rv_next.setEnabled(despues)
        self.b_rv_prev.setVisible(bool(lista))
        self.b_rv_next.setVisible(bool(lista))
        if self.review_on:
            if not self._rv_dirty:
                self.review_bar.set_comment(a["comment"] if a else "")
            dur = self.player.duration() if self.player is not None else 0
            n_total = self.frame_index(dur * 1000) or 1
            marca = review_stamp(ms, self.frame_index(ms * 1000))
            if s is not None and a is None:
                # el dibujo que se ve viene de antes: de que fotograma
                marca += "  \u21e4%d" % self.frame_index(s["ms"] * 1000)
            self.review_bar.set_state(marca, bool(a and a["draw"]), a is not None, len(lista),
                                      review_stamp(dur, n_total) + "  \u21e4%d" % n_total)
            self.review_bar.lbl_stamp.setToolTip(
                "The drawing on screen is held from frame %d. Drawing here starts a new one."
                % self.frame_index(s["ms"] * 1000) if s is not None and a is None else "")
            self.review_bar.set_hold(review_hold(a) if a is not None
                                     else PreviewPane.review_hold)
            sig = [(x["ms"], x["comment"], x.get("frame", 0)) for x in lista]
            if sig != self._rv_list_sig:
                self._rv_list_sig = sig
                self.review_bar.set_list(lista)

    def _store_review(self, ms: int, comment: str | None = None,
                      draw: list | None = None, desc: str = "", hold=None):
        """Cambia el comentario, el dibujo y/o el aguante del fotograma ms. Sin
        comentario ni dibujo, la anotacion se borra."""
        if not self.loaded_path:
            return
        lista = [dict(x) for x in self.reviews()]
        i = review_index(lista, ms, self._review_tol())
        if i is None:
            tam = self.video_item.size()
            a = {"ms": int(ms), "frame": self.frame_index(ms * 1000),
                 "w": int(tam.width()), "h": int(tam.height()), "comment": "", "draw": []}
            if PreviewPane.review_hold != 1:
                a["hold"] = PreviewPane.review_hold     # las nuevas, con lo que diga la barra
        else:
            a = lista.pop(i)
        if comment is not None:
            a["comment"] = comment.rstrip()
        if draw is not None:
            a["draw"] = draw
        if hold is not None:
            a.pop("hold", None)
            if clean_hold(hold) != 1:
                a["hold"] = clean_hold(hold)
        if a["comment"].strip() or a["draw"]:
            lista.append(a)
            lista.sort(key=lambda x: x["ms"])
        if lista != self.reviews():
            self.on_reviews_changed(self.loaded_path, lista, desc)

    def _review_ms(self) -> int:
        a = self._review_here()
        return a["ms"] if a else self._review_ms_now()

    def _review_desc(self, que: str, ms: int) -> str:
        return "%s on frame %d" % (que, self.frame_index(ms * 1000))

    def flush_review(self):
        """Guarda el comentario escrito y aun no guardado, en el fotograma en que se escribio."""
        self._rv_timer.stop()
        if not self._rv_dirty:
            return
        self._rv_dirty = False
        if self._rv_key is None or self._rv_key[0] != self.loaded_path:
            return
        ms = self._rv_key[1]
        self._store_review(ms, comment=self.review_bar.comment(),
                           desc=self._review_desc("comment", ms))
        self._rv_list_sig = None
        if self.showing_video:
            self._sync_review(force=True)

    def _on_review_typed(self):
        self._rv_dirty = True
        self._rv_timer.start()

    def _review_can_draw(self) -> bool:
        if self.is_playing():
            qt_call(self.player, "pause")                 # el clic para; el siguiente dibuja
            return False
        return True

    def _on_review_shape(self, forma: dict):
        self.flush_review()
        a = self._review_here()
        ms = self._review_ms()
        self._store_review(ms, draw=(list(a["draw"]) if a else []) + [forma],
                           desc=self._review_desc("draw", ms))
        self._sync_review(force=True)

    def _on_review_text(self, punto):
        texto, ok = QInputDialog.getText(self, APP_NAME, "Text on the frame:")
        if not ok or not texto.strip():
            return
        forma = {"tipo": "texto", "texto": texto.strip(), "color": self.overlay.color,
                 "grosor": self.overlay.pen(), "puntos": [[round(punto.x(), 1), round(punto.y(), 1)]]}
        self._on_review_shape(forma)

    def undo_review_shape(self):
        a = self._review_here()
        if not self.showing_video or not a or not a["draw"]:
            return
        self.flush_review()
        self._store_review(a["ms"], draw=list(a["draw"][:-1]),
                           desc=self._review_desc("remove stroke", a["ms"]))
        self._sync_review(force=True)

    def clear_review_drawing(self):
        a = self._review_here()
        if not self.showing_video or not a or not a["draw"]:
            return
        self.flush_review()
        self._store_review(a["ms"], draw=[], desc=self._review_desc("erase drawing", a["ms"]))
        self._sync_review(force=True)

    def delete_review(self):
        if not self.showing_video:
            return
        self._rv_dirty = False
        self._rv_timer.stop()
        ms = self._review_ms()
        self._store_review(ms, comment="", draw=[], desc=self._review_desc("delete comment", ms))
        self.review_bar.set_comment("")
        self._rv_list_sig = None
        self._sync_review(force=True)

    def jump_review(self, sentido: int):
        if not self.showing_video:
            return
        self.flush_review()
        actual = self.current_frame_us()
        margen = self._frame_us / 2
        if sentido < 0:
            antes = [x["ms"] for x in self.reviews() if x["ms"] * 1000 < actual - margen]
            destino = antes[-1] if antes else None
        else:
            despues = [x["ms"] for x in self.reviews() if x["ms"] * 1000 > actual + margen]
            destino = despues[0] if despues else None
        if destino is None:
            self.flash("No %s comment" % ("earlier" if sentido < 0 else "later"))
            return
        self._go_to_frame_us(destino * 1000)

    def _on_review_jump(self, ms: int):
        self.flush_review()
        self._go_to_frame_us(ms * 1000)

    def _on_review_tool(self, tool):
        self._review_tool = tool
        if self.overlay is not None and self.review_on:
            self.overlay.set_tool(tool)

    def _on_review_color(self, color: str):
        if self.overlay is not None:
            self.overlay.color = color

    def _on_review_level(self, nivel: int):
        if self.overlay is not None:
            self.overlay.level = nivel

    def _on_review_smooth(self, nivel: int):
        nivel = max(0, min(100, int(nivel)))
        if self.overlay is not None:
            self.overlay.smooth = nivel
        if PreviewPane.review_smooth != nivel:
            PreviewPane.review_smooth = nivel
            self._share_prefs()
            self.on_prefs_changed()

    # --- velocidad -----------------------------------------------------------
    @staticmethod
    def _rate_text(r: float) -> str:
        return ("%g" % r) + "\u00d7"

    def _refresh_rate_ui(self):
        self.b_rate.setText(self._rate_text(self.rate))
        self.b_rate.setToolTip("<nobr>Playback speed&nbsp;&nbsp;<b>%s / %s</b></nobr>"
                               % (SK.text("speed_down"), SK.text("speed_up")))
        steady_width(self.b_rate, "0.25\u00d7", 44)

    def set_rate(self, r: float):
        self.rate = min(PLAY_RATES, key=lambda x: abs(x - r))
        if self.player is not None:
            qt_call(self.player, "setPlaybackRate", ("qreal", float(self.rate)))
        self._refresh_rate_ui()
        if self.showing_video:
            self.flash("Speed %s" % self._rate_text(self.rate))

    def bump_rate(self, sentido: int):
        i = PLAY_RATES.index(min(PLAY_RATES, key=lambda x: abs(x - self.rate)))
        self.set_rate(PLAY_RATES[max(0, min(len(PLAY_RATES) - 1, i + sentido))])

    # --- papel cebolla ---------------------------------------------------------
    def _onion_controls(self, barra):
        """El boton del papel cebolla y, a su lado, cuantos fotogramas y con que
        fuerza. Hay un juego en la barra del video y otro en la del GIF."""
        b = QToolButton()
        b.setAutoRaise(True)
        b.setCheckable(True)
        themed(b, icon="onion")
        b.setToolTip(shortcut_tip("onion"))
        self._video_tips.append(("onion", b))
        b.setChecked(bool(PreviewPane.onion_prefs["on"]))
        b.toggled.connect(self.set_onion)
        n = BarSlider("Frames", "%d", ancho=74)
        n.setRange(1, ONION_MAX)
        n.setValue(PreviewPane.onion_prefs["n"])
        n.setToolTip("Onion skin: how many frames before (red) and after (green) are ghosted")
        n.valueChanged.connect(lambda v: self._set_onion_pref("n", v))
        op = BarSlider("Ghost", "%d %%", ancho=92)
        op.setRange(5, 100)
        op.setValue(PreviewPane.onion_prefs["opacity"])
        op.setToolTip("Onion skin: how strong the ghost frames are")
        op.valueChanged.connect(lambda v: self._set_onion_pref("opacity", v))
        for w in (b, n, op):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for w in (n, op):
            w.setFixedHeight(24)
            w.setVisible(b.isChecked())
        g = QWidget()                       # una sola pieza: no se parte al repartir la fila
        lay = QHBoxLayout(g)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        for w in (b, n, op):
            lay.addWidget(w)
        barra.addWidget(g)
        self._onion_ui.append((b, n, op))

    def _share_prefs(self):
        """Una preferencia cambio aqui: los demas visores se ponen al dia."""
        for pane in list(PreviewPane._panes):
            try:
                pane._sync_prefs_ui()
                if pane is not self:
                    pane._onion_key = None
                    pane._build_onion()
            except RuntimeError:                # su ventana ya se cerro
                PreviewPane._panes.discard(pane)

    def _sync_prefs_ui(self):
        """Lo que se cambio en el otro visor (son preferencias compartidas)."""
        pr = PreviewPane.onion_prefs
        for b, n, op in self._onion_ui:
            for w, v in ((n, pr["n"]), (op, pr["opacity"])):
                w.blockSignals(True)
                w.setValue(v)
                w.blockSignals(False)
                w.setVisible(bool(pr["on"]))
            b.blockSignals(True)
            b.setChecked(bool(pr["on"]))
            b.blockSignals(False)
        s = self.review_bar.sld_smooth
        s.blockSignals(True)
        s.setValue(PreviewPane.review_smooth)
        s.blockSignals(False)
        if self.overlay is not None:
            self.overlay.smooth = PreviewPane.review_smooth

    def toggle_onion(self):
        self.set_onion(not PreviewPane.onion_prefs["on"])

    def set_onion(self, on: bool):
        on = bool(on)
        cambia = PreviewPane.onion_prefs["on"] != on
        PreviewPane.onion_prefs["on"] = on
        self._share_prefs()
        self._onion_key = None
        self._build_onion()
        if cambia:
            self.on_prefs_changed()
            if self.showing_video or self.showing_gif:
                self.flash("Onion skin on: red is before, green is after" if on
                           else "Onion skin off")

    def _set_onion_pref(self, clave: str, v: int):
        if PreviewPane.onion_prefs[clave] == int(v):
            return
        PreviewPane.onion_prefs[clave] = int(v)
        self._share_prefs()
        self._onion_key = None
        self._build_onion()
        self.on_prefs_changed()

    def _schedule_onion(self):
        if PreviewPane.onion_prefs["on"] or self.onion.isVisible():
            if not self._onion_timer.isActive():
                self._onion_timer.start()

    def _build_onion(self):
        """Rehace los fantasmas del fotograma que se ve (solo en pausa: en
        marcha no se distinguiria nada). Barato si no ha cambiado nada."""
        self._onion_timer.stop()
        pr = PreviewPane.onion_prefs
        n, op = pr["n"], pr["opacity"]
        fuera = [k for k in onion_offsets(n)]
        if pr["on"] and self.showing_gif and not self.gif.playing and self.gif.count > 1:
            i = self.gif.index
            vecinos = [(k, i + k) for k in fuera if 0 <= i + k < self.gif.count]
            clave = ("gif", self.gif.path, i, n, op)
            if clave == self._onion_key:
                return
            self._onion_key = clave
            ghosts = onion_ghosts(self.gif.image, [(k, self.gif.peek(j)) for k, j in vecinos],
                                  n, op)
            self.onion.set_box(self.item.boundingRect())
            self.onion.set_content(ghosts, [])
            self.onion.setVisible(bool(ghosts))
            return
        if not (pr["on"] and self.showing_video and self.player is not None
                and not self.is_playing()):
            self._onion_key = None
            if self.onion.isVisible():
                self.onion.set_content([], [])
                self.onion.hide()
            return
        i = self.frame_index()
        vecinos = [(k, i + k) for k in fuera if i + k >= 0]
        lista = self.reviews()
        dibujos = [(self.frame_index(a["ms"] * 1000) - i, a) for a in lista if a["draw"]]
        dibujos = [(d, a) for d, a in dibujos if d != 0 and abs(d) <= n]
        # el fondo del plano sale de cinco fotogramas repartidos en algo mas de
        # un segundo alrededor: solo se rehace cada tercio de segundo de video
        paso = max(3, int(round(1_000_000 / self._frame_us / 3)))
        ancla = (i // paso) * paso
        muestras = tuple(j for j in (ancla + d * paso for d in (-2, -1, 0, 1, 2))
                         if j >= 0 and self.cache.has(j))
        clave = ("video", self.loaded_path, i, n, op, self.cache.has(i),
                 tuple(self.cache.has(j) for _k, j in vecinos), muestras,
                 tuple((d, len(a["draw"]), id(a["draw"])) for d, a in dibujos))
        if clave == self._onion_key:
            return
        self._onion_key = clave
        caja = QRectF(QPointF(0, 0), self.video_item.size())
        if self.onion.box != caja:              # venia de un GIF de otro tamano
            self.onion.set_box(caja)
        if self._onion_bg[0] != (self.loaded_path, muestras):
            self._onion_bg = ((self.loaded_path, muestras),
                              onion_background([self.cache.image(j) for j in muestras]))
        ghosts = onion_ghosts(self.cache.image(i),
                              [(k, self.cache.image(j)) for k, j in vecinos], n, op,
                              self._onion_bg[1])
        # lo dibujado en los fotogramas vecinos, del mismo color que su fantasma
        trazos = [(list(a["draw"]), ONION_BEFORE if d < 0 else ONION_AFTER,
                   0.2 + 0.6 * onion_strength(d, n, op))
                  for d, a in sorted(dibujos, key=lambda x: -abs(x[0]))]
        self.onion.set_content(ghosts, trazos)
        self.onion.setVisible(bool(ghosts or trazos))

    def _on_cache_changed(self):
        """Hay mas fotogramas en memoria: la barra los ensena y el papel cebolla los usa."""
        f = self._frame_us / 1000.0
        self.sld_pos.set_cached([(a * f, (b + 1) * f) for a, b in self.cache.runs()]
                                if self.showing_video else [])
        self._schedule_onion()

    def _on_review_export(self):
        self.flush_review()
        if self.loaded_path:
            self.on_export_review(self.loaded_path)

    def _on_review_export_video(self):
        self.flush_review()
        if self.loaded_path:
            if self.is_playing():
                qt_call(self.player, "pause")
            self.on_export_review_video(self.loaded_path)

    # --- cuanto aguanta una anotacion en pantalla ------------------------------
    def _show_track(self, si: bool):
        """La pista de anotaciones solo ocupa sitio si hay algo que ensenar."""
        si = bool(si) and self.showing_video
        if self.rv_track.isVisibleTo(self.video_bar) != si:
            self.rv_track.setVisible(si)
            if self.showing_video and self._fitted:
                QTimer.singleShot(80, self.fit)     # la vista cambia de alto

    def _on_review_hold(self, h):
        """La barra Hold: cambia el aguante de la anotacion de este fotograma, si
        la hay, y en todo caso el de las que se hagan a partir de ahora."""
        h = clean_hold(h)
        if PreviewPane.review_hold != h:
            PreviewPane.review_hold = h
            self.on_prefs_changed()
        a = self._review_here()
        if self.showing_video and a is not None and review_hold(a) != h:
            self.flush_review()
            self._store_review(a["ms"], hold=h, desc=self._review_desc("hold", a["ms"]))
            self._sync_review(force=True)

    def _on_track_hold(self, ms: int, h):
        """Se arrastro el borde de una anotacion en la pista."""
        if not self.showing_video:
            return
        self.flush_review()
        self._store_review(ms, hold=h, desc=self._review_desc("hold", ms))
        self._sync_review(force=True)
        self.flash("Held %s" % hold_text(clean_hold(h)))

    # --- bucle ---------------------------------------------------------------
    def toggle_loop(self):
        if self.showing_gif:
            self.b_gif_loop.toggle()
        elif self.showing_video:
            self.b_loop.toggle()

    def set_gif_loop(self, on: bool):
        self.gif_loop_on = bool(on)
        if self.b_gif_loop.isChecked() != self.gif_loop_on:
            self.b_gif_loop.blockSignals(True)
            self.b_gif_loop.setChecked(self.gif_loop_on)
            self.b_gif_loop.blockSignals(False)
        self.gif.loop = self.gif_loop_on
        self._refresh_gif_loop_ui()
        if self.showing_gif:
            self.flash(("Loop on" + (" (range)" if self.gif.range else ""))
                       if self.gif_loop_on else "Loop off: the GIF stops at the end")

    def _gif_loop_point(self, extremo: str):
        """I u O sobre un GIF: el tramo en fotogramas, ambos incluidos."""
        i = max(0, self.gif.index)
        desde, hasta = self.gif.range or (None, None)
        if extremo == "in":
            desde = i
            if hasta is not None and hasta < i:
                hasta = None                        # un final antes del principio no vale
        else:
            hasta = i
            if desde is not None and desde > i:
                desde = None
        self.gif.range = (0 if desde is None else desde,
                          self.gif.count - 1 if hasta is None else hasta)
        self.set_gif_loop(True)
        self.flash("Loop %s frame %d" % ("from" if extremo == "in" else "up to", i + 1))

    def _refresh_gif_loop_ui(self):
        r = self.gif.range
        self.b_gif_loop_clear.setEnabled(r is not None)
        self.sld_gif.set_loop_range(r)
        if r:
            self.lbl_gif_loop.setText("⟲ %d–%d" % (r[0] + 1, r[1] + 1))
            self.lbl_gif_loop.setToolTip("Looping frames %d to %d; %s clears the range"
                                         % (r[0] + 1, r[1] + 1, SK.text("loop_clear")))
        else:
            self.lbl_gif_loop.setText("⟲" if self.gif_loop_on else "")
            self.lbl_gif_loop.setToolTip("Looping the whole GIF" if self.gif_loop_on else "")

    def has_loop_range(self) -> bool:
        return self.loop_in is not None or self.loop_out is not None

    def loop_bounds(self) -> tuple[int, int]:
        """El tramo en ms; sin marcar un extremo, el principio o el final."""
        fin = self.player.duration() if self.player is not None else 0
        return (self.loop_in or 0,
                self.loop_out if self.loop_out is not None else fin)

    def _apply_loop(self):
        """El bucle lo lleva DriloBoard, no QMediaPlayer.setLoops: cambiar el
        modo del reproductor y luego saltar de fotograma llegaba a colgarlo.
        Un tramo vuelve a su principio en _loop_jump; el final del video, en
        _on_media_status."""
        self._refresh_loop_ui()

    def set_loop(self, on: bool):
        self.loop_on = bool(on)
        if self.b_loop.isChecked() != self.loop_on:
            self.b_loop.blockSignals(True)
            self.b_loop.setChecked(self.loop_on)
            self.b_loop.blockSignals(False)
        if PreviewPane.loop_default != self.loop_on:
            # lo ultimo que se eligio es con lo que abren los demas visores, y se guarda
            PreviewPane.loop_default = self.loop_on
            self.on_prefs_changed()
        self._apply_loop()
        if self.showing_video:
            self.flash(("Loop on" + (" (range)" if self.has_loop_range() else ""))
                       if self.loop_on else "Loop off")

    def set_loop_in(self):
        if self.showing_gif:
            self._gif_loop_point("in")
            return
        if not self.showing_video:
            return
        ms = int(round(self.current_frame_us() / 1000))
        if self.loop_out is not None and ms >= self.loop_out:
            self.loop_out = None                    # un final antes del principio no vale
        self.loop_in = ms
        self.set_loop(True)
        self.flash("Loop from frame %d" % self.frame_index())

    def set_loop_out(self):
        if self.showing_gif:
            self._gif_loop_point("out")
            return
        if not self.showing_video:
            return
        # hasta el final de este fotograma, que se vea entero
        ms = int(round((self.current_frame_us() + self._frame_us) / 1000))
        if self.loop_in is not None and ms <= self.loop_in:
            self.loop_in = None
        self.loop_out = ms
        self.set_loop(True)
        self.flash("Loop up to frame %d" % self.frame_index())

    def clear_loop_range(self):
        if self.showing_gif:
            if self.gif.range:
                self.gif.range = None
                self._refresh_gif_loop_ui()
                self.flash("Loop range cleared" + (": looping the whole GIF"
                                                   if self.gif_loop_on else ""))
            return
        if not self.showing_video or not self.has_loop_range():
            return
        self.loop_in = self.loop_out = None
        self._apply_loop()
        self.flash("Loop range cleared" + (": looping the whole video" if self.loop_on else ""))

    def _loop_jump(self, inicio_us: float) -> bool:
        """Reproduciendo un tramo en bucle, al llegar a su final vuelve al principio."""
        if not (self.loop_on and self.has_loop_range() and self.is_playing()):
            return False
        desde, hasta = self.loop_bounds()
        if inicio_us + self._frame_us / 2 >= hasta * 1000:
            self._seek_ms(desde)
            return True
        return False

    def _on_media_status(self, estado):
        # al final del archivo: el video entero, o un tramo que acaba donde el video
        if (estado == QMediaPlayer.MediaStatus.EndOfMedia and self.loop_on
                and self.showing_video):
            self._seek_ms(self.loop_bounds()[0])
            self._play_after_seek()

    def _refresh_loop_ui(self):
        rango = self.has_loop_range()
        self.b_loop_clear.setEnabled(rango)
        if rango and self.player is not None and self.player.duration() > 0:
            desde, hasta = self.loop_bounds()
            self.sld_pos.set_loop_range((desde, hasta))
            f = self._frame_us or 40000
            self.lbl_loop.setText("⟲ %d–%d" % (int(round(desde * 1000 / f)),
                                               max(0, int(round(hasta * 1000 / f)) - 1)))
            self.lbl_loop.setToolTip("Looping frames %s; %s clears the range"
                                     % (self.lbl_loop.text()[2:], SK.text("loop_clear")))
        else:
            self.sld_pos.set_loop_range(None)
            self.lbl_loop.setText("⟲" if self.loop_on else "")
            self.lbl_loop.setToolTip("Looping the whole video" if self.loop_on else "")

    def is_playing(self) -> bool:
        return (self.player is not None and self.player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState)

    def _leave_text(self):
        """La ventana pasa a ser la activa y el foco sale de cualquier caja de
        texto, para que Espacio llegue al atajo de reproducir y no a la caja."""
        w = self.window()
        w.activateWindow()
        w.raise_()
        f = w.focusWidget()
        if isinstance(f, (QLineEdit, QPlainTextEdit, QAbstractSpinBox)):
            f.clearFocus()              # la rejilla conserva el foco: son sus flechas

    def _on_view_clicked(self):
        """Clic en el video: el foco sale de las cajas de texto y se reproduce
        / pausa. Con una herramienta de anotar puesta, el clic es de la
        herramienta (el overlay lo recoge antes, y tambien suelta el foco)."""
        if not (self.showing_video or self.showing_gif):
            return
        if self.showing_video and self.overlay is not None and self.overlay.tool:
            return
        self._leave_text()
        self.toggle_play()

    def toggle_play(self):
        if self.showing_gif:
            self.gif.toggle()
            self._gif_state()
            return
        if not self.showing_video or self.player is None:
            return
        if self.is_playing():
            qt_call(self.player, "pause")
            return
        aqui = self.current_frame_us() / 1000       # donde se esta viendo (quiza desde memoria)
        salto = self._scrub_us is not None or self._seek_busy     # hay un salto en cola
        if self._scrub_us is not None:
            self._settle_now()                  # el reproductor, a ese mismo fotograma
        self._want_us = None
        self._seek_next = None
        if self.loop_on and self.has_loop_range():
            desde, hasta = self.loop_bounds()
            if not desde <= aqui < hasta - self._frame_us / 1000:
                self._hide_proxy()
                self._seek_ms(desde)            # fuera del tramo: a su principio
                salto = True
        elif self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia \
                and self._scrub_us is None:
            self._seek_ms(0)                    # al final, vuelve a empezar
            salto = True
        # tras un salto, el play va detras de el en la cola: si no, arrancaria
        # desde donde estaba el reproductor y luego saltaria
        self._play_after_seek() if salto else qt_call(self.player, "play")

    def _caption_video(self):
        tam = self._video_box() if self.video_item is not None else QSizeF()
        partes = []
        if tam.isValid() and not tam.isEmpty():
            partes.append("%d x %d" % (tam.width(), tam.height()))
        if self.player is not None and self.player.duration() > 0:
            partes.append(format_duration(self.player.duration()))
        else:
            partes.append("opening…")
        self._show_caption(self.loaded_path, *partes)

    def _video_box(self, frame=None) -> QSizeF:
        """La medida con que se ve el video: la que da Qt, de pie si el video
        se grabo en vertical (ver shown_video_size)."""
        tam = self.video_item.nativeSize()
        if frame is None:
            frame = self.video_item.videoSink().videoFrame()
        if frame is not None and frame.isValid():
            tam = shown_video_size(tam, frame.width(), frame.height(), frame_turn(frame))
        return tam

    def _on_native_size(self, tam):
        if not self.showing_video or not tam.isValid() or tam.isEmpty():
            return
        self._set_video_box(self._video_box())

    def _set_video_box(self, tam: QSizeF):
        self.video_item.setSize(tam)
        self.overlay.set_box(QRectF(QPointF(0, 0), tam))
        self.onion.set_box(QRectF(QPointF(0, 0), tam))
        self.scene.setSceneRect(QRectF(QPointF(0, 0), tam))
        self._onion_key = None
        if self.scrub_item.isVisible() and not self.scrub_item.pixmap().isNull():
            self._show_proxy(self.scrub_item.pixmap().toImage())
        self._turn_old_reviews(tam)
        self.fit()
        self._caption_video()

    def _turn_old_reviews(self, tam: QSizeF):
        """Las anotaciones de este video hechas en la caja tumbada, a la de pie."""
        lista = self.reviews()
        if not any(review_needs_turn(a, tam.width(), tam.height()) for a in lista):
            return
        nueva = [turned_review(a) if review_needs_turn(a, tam.width(), tam.height()) else a
                 for a in lista]
        self.on_reviews_changed(self.loaded_path, nueva, "Annotations moved onto the upright video")
        self._rv_list_sig = None
        self._sync_review(force=True)

    def _on_duration(self, ms: int):
        self.sld_pos.blockSignals(True)
        self.sld_pos.setRange(0, max(0, ms))
        self.sld_pos.blockSignals(False)
        self._sync_timeline()
        self._refresh_loop_ui()
        self._on_position(self.player.position())
        if self.showing_video:
            self._caption_video()
            self._sync_review(force=True)       # "hasta el final" depende de la duracion

    def _on_position(self, ms: int):
        if self.is_playing() and not self.sld_pos.isSliderDown():
            # en marcha la aguja corre con el tiempo (en pausa la pone _refresh_frame_ui)
            self.sld_pos.blockSignals(True)
            self.sld_pos.setValue(ms)
            self.sld_pos.blockSignals(False)
        self._refresh_frame_ui()

    def _on_seek(self, ms: int):
        """La barra manda: en marcha salta sin mas; en pausa (o arrastrando) va
        al fotograma de ese punto, desde memoria si lo tiene."""
        if self.player is None or not self.showing_video:
            return
        if self.is_playing():
            self._want_us = None
            self._frame_start_us = ms * 1000    # provisional: el fotograma lo afina
            self._seek_ms(ms)
            return
        self._go_to_frame_us(self.sld_pos.frame_of(ms) * self._frame_us,
                             SCRUB_SETTLE_MS if self.sld_pos.isSliderDown() else STEP_SETTLE_MS)

    def _on_seek_jumped(self):
        """Clic en la barra, lejos del tirador: va alli y reproduce desde ese punto."""
        if self.showing_video and self.player is not None and not self.is_playing():
            self._play_from_here()

    def _on_seek_click(self, ms: int):
        if not self.sld_pos.isSliderDown():     # clic o flechas sobre la barra
            self._on_seek(ms)

    def _on_state(self, _estado):
        en_marcha = self.is_playing()
        themed(self.b_play, icon="pause" if en_marcha else "play")
        self.sld_pos.setProperty("playing", en_marcha)
        self.cache.hold(en_marcha)              # en marcha no se lee mas: que el video vaya fino
        if en_marcha:
            self._hide_proxy()                  # ya manda el video de verdad
        self._onion_key = None
        self._build_onion()
        if not en_marcha:
            self._refresh_frame_ui()

    def _on_mute(self, silencio: bool):
        if self.audio is not None:
            qt_call(self.audio, "setMuted", ("bool", bool(silencio)))
        themed(self.b_mute, icon="mute" if silencio else "volume")

    def _on_volume(self, v: int):
        if self.audio is not None:
            qt_call(self.audio, "setVolume", ("float", float(v / 100.0)))

    def _on_video_error(self, _error, texto: str):
        if self.showing_video:
            path = self.loaded_path
            self.say_caption(lambda: "%sCould not play %s: %s" % (
                self.prefix, shown_name(path) or "this file", scrub_name(texto, path)))

    def hideEvent(self, e):
        self.flush_review()
        self.cache.hold(True)                   # oculto no hace falta seguir leyendo
        if self.is_playing():
            qt_call(self.player, "pause")                 # oculto no deberia seguir sonando
        if self.showing_gif and self.gif.playing:
            self.gif.pause()                    # ni gastando en fotogramas que no se ven
            self._gif_resume = True
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self._sync_prefs_ui()                   # por si se cambiaron en el otro visor
        self.cache.hold(self.is_playing())
        if self.showing_gif and self._gif_resume:
            self._gif_resume = False
            self.gif.play()

    # --- comparar dos imagenes --------------------------------------------
    def compare(self, path_a: str, path_b: str, opacity: int | None = None):
        self._timer.stop()
        self.stop_video()
        self.stop_gif()                         # se compara su primer fotograma
        if self.notes_box is not None:
            self.notes_box.set_path(None)       # dos archivos: la nota no es de ninguno
        self.comparing = True
        self.show_editor(False)
        self.path, self.path_b = path_a, path_b
        self.loaded_path = self.loaded_path_b = None
        self._tokens[0] += 1
        self._tokens[1] += 1
        self.item.setPixmap(QPixmap())
        self.item_b.setPixmap(QPixmap())
        self.item_b.show()
        if opacity is not None:
            self.sld_opacity.setValue(int(opacity))
        self._on_opacity(self.sld_opacity.value())
        self.cmp_bar.show()
        self._set_compare_label(path_a, path_b)
        self.say_caption(lambda: "Comparing   ·   opening…")
        self._pool.start(PreviewTask(0, self._tokens[0], path_a,
                                     self.max_side, self._signals,
                                     self.edit_for(path_a)))
        self._pool.start(PreviewTask(1, self._tokens[1], path_b,
                                     self.max_side, self._signals,
                                     self.edit_for(path_b)))
        self.on_mode_changed()

    def stop_compare(self, refit: bool = True):
        if not self.comparing:
            return
        self.comparing = False
        self._tokens[1] += 1
        self.item_b.hide()
        self.item_b.setPixmap(QPixmap())
        self.path_b = self.loaded_path_b = None
        self.cmp_bar.hide()
        if refit and self.path:
            self.show_path(self.path, immediate=True)
        self.on_mode_changed()

    def swap_compare(self):
        if self.comparing and self.path and self.path_b:
            self.compare(self.path_b, self.path, self.sld_opacity.value())

    def _on_opacity(self, v: int):
        self.item_b.setOpacity(v / 100.0)
        self.lbl_pct.setText("%d %%" % v)

    def _place_overlay(self):
        """Encaja B dentro del rectangulo de A, centrada, sin deformarla."""
        a, b = self.item.pixmap(), self.item_b.pixmap()
        if a.isNull() or b.isNull():
            return
        k = min(a.width() / b.width(), a.height() / b.height())
        self.item_b.setTransform(QTransform().scale(k, k))
        self.item_b.setPos((a.width() - b.width() * k) / 2,
                           (a.height() - b.height() * k) / 2)

    @Slot(int, int, str, QImage, QSize, bool)
    def _on_loaded(self, slot: int, token: int, path: str, img: QImage,
                   size: QSize, reduced: bool):
        if token != self._tokens[slot]:
            return                          # llego tarde: ya se pidio otra
        item = self.item if slot == 0 else self.item_b
        if slot == 0:
            self.loaded_path = path
        else:
            self.loaded_path_b = path
        if img.isNull():
            item.setPixmap(QPixmap())
            self.say_caption(lambda: "%sCould not open %s"
                             % (self.prefix, shown_name(path) or "this file"))
            return
        item.setPixmap(QPixmap.fromImage(img))
        if self.comparing:
            self._place_overlay()
            if slot == 0:
                self.scene.setSceneRect(self.item.boundingRect())
                self.fit()
            if self.loaded_path and self.loaded_path_b:
                self.say_caption(self._compare_caption)
            return
        self.scene.setSceneRect(self.item.boundingRect())
        self.fit()
        self._show_caption(path, "%d x %d%s"
                           % (size.width(), size.height(),
                              "   (scaled down to be able to show it)" if reduced else ""))

    def fit(self):
        if self.editing():
            self.editor.fit()
            return
        if self.showing_video:
            if not self.video_item.size().isEmpty():
                self.view.resetTransform()
                self.view.fitInView(self.video_item, Qt.AspectRatioMode.KeepAspectRatio)
        elif not self.item.pixmap().isNull():
            self.view.resetTransform()
            self.view.fitInView(self.item, Qt.AspectRatioMode.KeepAspectRatio)
        self._fitted = True

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._fitted:
            self.fit()


class EditorSignals(QObject):
    sourceReady = Signal(QImage, float)     # original completo, y su escala
    rendered = Signal(int, QImage)          # ficha, imagen ya editada


class FullSourceTask(QRunnable):
    """Lee el archivo a resolucion completa sin bloquear la ventana."""

    def __init__(self, path: str, signals: EditorSignals):
        super().__init__()
        self.path = path
        self.signals = signals
        self.setAutoDelete(True)

    @Slot()
    def run(self):
        reader = QImageReader(self.path)
        reader.setAutoTransform(True)
        full = reader.size()
        k = 1.0
        if full.isValid() and full.width() * full.height() > MAX_PIXELS:
            k = (MAX_PIXELS / (full.width() * full.height())) ** 0.5
            reader.setScaledSize(QSize(max(1, int(full.width() * k)),
                                       max(1, int(full.height() * k))))
        img = reader.read()
        if not img.isNull():
            self.signals.sourceReady.emit(img, k)


class FullRenderTask(QRunnable):
    """Aplica la receta sobre el original completo, tambien fuera del hilo grafico."""

    def __init__(self, token: int, src: QImage, edit: dict, scale: float,
                 signals: EditorSignals):
        super().__init__()
        self.token = token
        self.src = src
        self.edit = dict(edit)
        self.scale = scale
        self.signals = signals
        self.setAutoDelete(True)

    @Slot()
    def run(self):
        self.signals.rendered.emit(
            self.token, apply_edit(self.src, scaled_edit(self.edit, self.scale)))


DRAW_TOOLS = ("trazo", "rotulador", "linea", "flecha", "rect", "elipse", "texto",
              "difuminar", "borrador")

# Los 8 del arco iris mas blanco y negro
DRAW_COLORS = [("Red", "#e81123"), ("Orange", "#f7630c"), ("Yellow", "#fcd116"),
               ("Green", "#16a34a"), ("Cyan", "#00b7c3"), ("Blue", "#0078d4"),
               ("Indigo", "#4b0082"), ("Violet", "#8e44ad"),
               ("White", "#ffffff"), ("Black", "#000000")]


_ICON_IMAGE: QImage | None = None


def icon_file() -> Path:
    """DriloBoard.png: junto al codigo, o dentro del paquete si va empaquetado."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "DriloBoard.png"


def app_pixmap(size: int = 256) -> QPixmap:
    """El icono de DriloBoard: la imagen DriloBoard.png a ese tamano.

    Si el archivo falta, se dibuja el icono de respaldo en codigo."""
    global _ICON_IMAGE
    if _ICON_IMAGE is None:
        _ICON_IMAGE = QImage(str(icon_file()))
    if _ICON_IMAGE.isNull():
        return _fallback_pixmap(size)
    return QPixmap.fromImage(_ICON_IMAGE.scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation))


def _fallback_pixmap(size: int) -> QPixmap:
    """Tres columnas y una marca de color encima."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    u = size / 32.0
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#1f6f4a"))
    p.drawRoundedRect(QRectF(u, u, 30 * u, 30 * u), 6 * u, 6 * u)
    p.setBrush(QColor("#f2f2f2"))                       # columna de carpetas
    p.drawRoundedRect(QRectF(4 * u, 6 * u, 5 * u, 20 * u), 1.2 * u, 1.2 * u)
    p.setBrush(QColor("#ffffff"))                       # rejilla central
    for fila in range(3):
        for col in range(2):
            p.drawRoundedRect(QRectF((11 + col * 6) * u, (6 + fila * 7) * u,
                                     5 * u, 5.5 * u), 1 * u, 1 * u)
    p.setBrush(QColor("#e6542f"))                       # categorias
    p.drawRoundedRect(QRectF(24 * u, 6 * u, 4 * u, 20 * u), 1.2 * u, 1.2 * u)
    trazo = QPen(QColor("#fcd116"), 2.6 * u)            # el rotulador encima
    trazo.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(trazo)
    p.drawLine(QPointF(12 * u, 24 * u), QPointF(22 * u, 9 * u))
    p.end()
    return pm


def app_icon() -> QIcon:
    ico = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        ico.addPixmap(app_pixmap(s))
    return ico


# Los iconos del sistema (a color, distintos en cada SO) se sustituyen por los
# dibujados en codigo: un solo estilo de linea en toda la aplicacion
STD_TO_OWN = {
    "SP_DirOpenIcon": "folder", "SP_DialogDiscardButton": "trash",
    "SP_TrashIcon": "trash", "SP_BrowserReload": "refresh",
    "SP_DialogSaveButton": "save", "SP_TitleBarMaxButton": "expand",
    "SP_DialogCloseButton": "close", "SP_ArrowBack": "undo",
    "SP_ArrowForward": "redo", "SP_DialogResetButton": "reset",
    "SP_DialogOkButton": "ok", "SP_DialogCancelButton": "close",
}


def std_icon(nombre: str) -> QIcon:
    """El icono de una accion estandar, en el estilo propio de la aplicacion."""
    if nombre in STD_TO_OWN:
        return tool_icon(STD_TO_OWN[nombre])
    estilo = QApplication.style()
    return estilo.standardIcon(getattr(QStyle.StandardPixmap, nombre))


def system_theme() -> str:
    """El tema que tiene puesto el sistema; oscuro si no lo dice."""
    if QApplication.styleHints().colorScheme() == Qt.ColorScheme.Light:
        return "light"
    return "dark"


def fusion_palette(nombre: str) -> QPalette:
    """Paleta completa de DriloBoard: la misma en macOS, Windows y Linux."""
    t = THEMES[nombre]
    oscuro = nombre == "dark"
    apagado = t["dim"]
    pal = QPalette()
    R, G = QPalette.ColorRole, QPalette.ColorGroup
    for rol, color in ((R.Window, t["bg"]), (R.WindowText, t["text"]),
                       (R.Base, t["panel"]), (R.AlternateBase, t["raised"]),
                       (R.Button, t["raised"]), (R.ButtonText, t["text"]),
                       (R.Text, t["text"]), (R.ToolTipBase, t["raised"]),
                       (R.ToolTipText, t["text"]), (R.PlaceholderText, apagado),
                       (R.Highlight, t["accent"]), (R.HighlightedText, t["on_accent"]),
                       (R.Link, t["accent"]),
                       (R.Light, "#3a3c42" if oscuro else "#ffffff"),
                       (R.Midlight, "#313338" if oscuro else "#eceef1"),
                       (R.Mid, t["border"]),
                       (R.Dark, "#101113" if oscuro else "#a8abb2"),
                       (R.Shadow, "#000000" if oscuro else "#707070")):
        pal.setColor(rol, QColor(color))
    for rol in (R.WindowText, R.ButtonText, R.Text):
        pal.setColor(G.Disabled, rol, QColor(apagado))
    return pal


def ui_assets(nombre: str) -> Path:
    """Marca de verificacion y flecha del desplegable, en el color del tema.

    El QSS solo sabe de imagenes en disco, asi que se dibujan una vez por tema
    en una carpeta temporal."""
    t = THEMES[nombre]
    carpeta = Path(tempfile.gettempdir()) / "driloboard-ui" / nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    for archivo, color, forma in (("check.png", t["on_accent"], "check"),
                                  ("chevron.png", t["dim"], "chevron")):
        pm = QPixmap(32, 32)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        lapiz = QPen(QColor(color), 4.2)
        lapiz.setCapStyle(Qt.PenCapStyle.RoundCap)
        lapiz.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(lapiz)
        if forma == "check":
            p.drawPolyline([QPointF(8, 17), QPointF(14, 23), QPointF(24, 10)])
        else:
            p.drawPolyline([QPointF(9, 13), QPointF(16, 20), QPointF(23, 13)])
        p.end()
        pm.save(str(carpeta / archivo))
    return carpeta


def build_qss(nombre: str) -> str:
    """La hoja de estilo de toda la aplicacion, a partir de los colores del tema."""
    t = dict(THEMES[nombre])
    t["assets"] = ui_assets(nombre).as_posix()
    return """
QToolTip { background:%(raised)s; color:%(text)s; border:1px solid %(border)s;
           padding:4px 6px; border-radius:4px; }
QStatusBar { color:%(dim)s; }
QStatusBar::item { border:none; }
QMenu { background:%(panel)s; border:1px solid %(border)s; border-radius:8px;
        padding:5px; }
QMenu::item { padding:6px 22px 6px 14px; border-radius:5px; color:%(text)s; }
QMenu::item:selected { background:%(accent_soft)s; color:%(text)s; }
QMenu::item:disabled { color:%(dim)s; }
QMenu::separator { height:1px; background:%(border)s; margin:5px 8px; }
QMenuBar { background:transparent; }
QMenuBar::item { padding:4px 9px; border-radius:5px; background:transparent; }
QMenuBar::item:selected { background:%(hover)s; }

QPushButton { background:%(raised)s; color:%(text)s; border:1px solid %(border)s;
              border-radius:6px; padding:5px 12px; min-height:18px; }
QPushButton:hover { background:%(hover)s; }
QPushButton:pressed { background:%(border)s; }
QPushButton:disabled { color:%(dim)s; background:transparent; }
QPushButton:default { border:1px solid %(accent)s; }
QPushButton[primary="true"] { background:%(accent)s; color:%(on_accent)s;
              border:1px solid %(accent)s; font-weight:600; }
QPushButton[primary="true"]:hover { background:%(accent_hover)s; }
QPushButton[primary="true"]:disabled { background:transparent; color:%(dim)s;
              border:1px solid %(border)s; }
QPushButton[flat="true"] { background:transparent; border:1px solid transparent; }
QPushButton[flat="true"]:hover { background:%(hover)s; }

QToolButton { background:transparent; border:1px solid transparent;
              border-radius:6px; padding:3px; color:%(text)s; }
QToolButton:hover { background:%(hover)s; }
QToolButton:checked { background:%(accent_soft)s; border:1px solid %(accent)s; }
QToolButton:disabled { color:%(dim)s; }

QCheckBox { spacing:8px; color:%(text)s; }
QCheckBox:disabled { color:%(dim)s; }
QCheckBox::indicator { width:16px; height:16px; border-radius:4px;
              border:1.5px solid %(dim)s; background:transparent; }
QCheckBox::indicator:hover { border-color:%(accent)s; }
QCheckBox::indicator:checked { background:%(accent)s; border-color:%(accent)s;
              image:url(%(assets)s/check.png); }
QCheckBox::indicator:disabled { border-color:%(border)s; }

QSlider::groove:horizontal { height:4px; background:%(border)s; border-radius:2px; }
QSlider::sub-page:horizontal { background:%(accent)s; border-radius:2px; }
QSlider::handle:horizontal { background:%(raised)s; border:2px solid %(accent)s;
              width:12px; height:12px; margin:-7px 0; border-radius:8px; }
QSlider::handle:horizontal:hover { background:%(accent)s; }

QScrollBar:vertical { background:transparent; width:12px; margin:2px; }
QScrollBar:horizontal { background:transparent; height:12px; margin:2px; }
QScrollBar::handle:vertical { background:%(border)s; border-radius:4px; min-height:30px; }
QScrollBar::handle:horizontal { background:%(border)s; border-radius:4px; min-width:30px; }
QScrollBar::handle:hover { background:%(dim)s; }
QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; background:none; }
QScrollBar::add-page, QScrollBar::sub-page { background:none; }

QComboBox { background:%(raised)s; color:%(text)s; border:1px solid %(border)s;
            border-radius:6px; padding:4px 10px; min-height:18px; }
QComboBox:hover { background:%(hover)s; }
QComboBox::drop-down { border:none; width:22px; }
QComboBox::down-arrow { image:url(%(assets)s/chevron.png); width:12px; height:12px; }
QComboBox QAbstractItemView { background:%(panel)s; color:%(text)s;
            border:1px solid %(border)s; border-radius:6px; padding:3px;
            selection-background-color:%(accent_soft)s; selection-color:%(text)s;
            outline:0; }

QLineEdit { background:%(panel)s; color:%(text)s; border:1px solid %(border)s;
            border-radius:6px; padding:4px 8px;
            selection-background-color:%(accent)s; selection-color:%(on_accent)s; }
QLineEdit:focus { border:1px solid %(accent)s; }

QTreeView, QTableView { background:%(panel)s; color:%(text)s;
            alternate-background-color:%(row_alt)s;
            border:1px solid %(border)s; border-radius:8px; outline:0; }
QTreeView::item { padding:3px 2px; border-radius:4px; }
QTreeView::item:hover { background:%(hover)s; }
QTreeView::item:selected { background:%(accent_soft)s; color:%(text)s; }
QListView { border:1px solid %(border)s; border-radius:8px; outline:0; }
QHeaderView::section { background:%(bg)s; color:%(dim)s; border:none;
            border-bottom:1px solid %(border)s; padding:6px 8px; }
QTableView { gridline-color:%(border)s; }

QSplitter::handle { background:transparent; }
QSplitter::handle:horizontal { width:7px; }
QSplitter::handle:vertical { height:7px; }
QSplitter::handle:hover { background:%(border)s; }

QLabel[role="section"] { color:%(dim)s; font-size:11px; font-weight:700;
            letter-spacing:1px; padding:4px 2px 2px 2px; }
QTextBrowser { background:%(panel)s; border:1px solid %(border)s;
            border-radius:8px; padding:6px; }
""" % t


_fusion_fallback = False


def apply_theme(nombre: str):
    """Pone el tema en toda la aplicacion, tambien en lo que ya esta abierto.

    Primero se le pide al estilo del sistema, que asi conserva su aspecto
    (en Windows 11 cambia entero). Si no hace caso (algunos escritorios de
    Linux, o sin pantalla) se pasa a Fusion con una paleta propia.
    """
    global _theme, _fusion_fallback
    _theme = nombre if nombre in THEMES else "dark"
    app = QApplication.instance()
    oscuro = _theme == "dark"
    if app.style().objectName().lower() != "fusion":
        app.setStyle("Fusion")             # mismo aspecto en todos los sistemas
    _fusion_fallback = True
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark if oscuro
                                    else Qt.ColorScheme.Light)
    app.setPalette(fusion_palette(_theme))
    app.setStyleSheet(build_qss(_theme))
    for w in app.allWidgets():
        retheme_widget(w)


def themed(widget, css: str | None = None, icon: str | None = None,
           std: str | None = None, canvas: bool = False):
    """Marca lo que depende del tema, para rehacerlo cuando cambie.

    css lleva huecos como %(dim)s que se rellenan con los colores del tema;
    icon es el nombre de un tool_icon y std el de un icono del sistema (vale
    tambien para acciones de menu); canvas, un visor con fondo de lienzo.
    """
    if css is not None:
        widget.setProperty("drilo_css", css)
    if icon is not None:
        widget.setProperty("drilo_icon", icon)
    if std is not None:
        widget.setProperty("drilo_std", std)
    if canvas:
        widget.setProperty("drilo_canvas", True)
    retheme_widget(widget)
    return widget


def retheme_widget(w):
    css = w.property("drilo_css")
    if css:
        w.setStyleSheet(css % THEMES[_theme])
    icono = w.property("drilo_icon")
    if icono:
        w.setIcon(tool_icon(icono))
    # los iconos del sistema tambien: en Windows 11 son blancos en oscuro y
    # negros en claro, y uno viejo desaparece sobre el fondo nuevo
    sistema = w.property("drilo_std")
    if sistema:
        w.setIcon(std_icon(sistema))
    if w.property("drilo_canvas"):
        w.setBackgroundBrush(QColor(theme_color("canvas")))
    if isinstance(w, QWidget):
        for accion in w.actions():
            if accion.property("drilo_std"):
                accion.setIcon(std_icon(accion.property("drilo_std")))
    if isinstance(w, QAbstractItemView):
        w.viewport().update()               # el delegado lee el tema al pintar


def swatch_icon(color: str, size: int = 18) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(QPen(QColor(128, 128, 128), 1))
    p.setBrush(QColor(color))
    p.drawRoundedRect(1, 1, size - 3, size - 3, 3, 3)
    p.end()
    return QIcon(pm)


def tool_icon(kind: str, size: int = 20) -> QIcon:
    """Iconos dibujados en codigo: sin archivos sueltos y valen en cualquier SO."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    tinta = QColor(theme_color("ink"))
    lapiz = QPen(tinta, 1.8)
    lapiz.setCapStyle(Qt.PenCapStyle.RoundCap)
    lapiz.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(lapiz)
    p.setBrush(Qt.BrushStyle.NoBrush)
    m, M = 3.5, size - 3.5                       # margenes

    if kind == "move":
        p.drawLine(size / 2, m, size / 2, M)
        p.drawLine(m, size / 2, M, size / 2)
        p.drawPolyline([QPointF(size / 2 - 2.5, m + 2.5), QPointF(size / 2, m),
                        QPointF(size / 2 + 2.5, m + 2.5)])
        p.drawPolyline([QPointF(size / 2 - 2.5, M - 2.5), QPointF(size / 2, M),
                        QPointF(size / 2 + 2.5, M - 2.5)])
    elif kind == "pencil":
        p.drawLine(m, M, m + 3, M - 3)
        p.drawLine(m + 3, M - 3, M - 2, m + 2)
        p.drawLine(m, M, m + 1.2, M - 4.2)
    elif kind == "marker":
        grueso = QPen(QColor(252, 209, 22, 190), 6)
        grueso.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(grueso)
        p.drawLine(m, M - 3, M, m + 3)
        p.setPen(lapiz)
        p.drawLine(m, M, M, M)
    elif kind == "line":
        p.drawLine(m, M, M, m)
    elif kind == "arrow":
        p.drawLine(m, M, M - 1, m + 1)
        p.drawPolyline([QPointF(M - 6, m + 1), QPointF(M - 1, m + 1),
                        QPointF(M - 1, m + 6)])
    elif kind == "rect":
        p.drawRect(QRectF(m, m + 1.5, M - m, M - m - 3))
    elif kind == "ellipse":
        p.drawEllipse(QRectF(m, m + 1.5, M - m, M - m - 3))
    elif kind == "folder":
        p.drawPolyline([QPointF(m, M - 1), QPointF(m, m + 2), QPointF(m + 5, m + 2),
                        QPointF(m + 7, m + 4.5), QPointF(M, m + 4.5), QPointF(M, M - 1),
                        QPointF(m, M - 1)])
    elif kind == "trash":
        p.drawLine(m, m + 3, M, m + 3)
        p.drawLine(size / 2 - 2, m + 3, size / 2 - 2, m + 0.5)
        p.drawLine(size / 2 - 2, m + 0.5, size / 2 + 2, m + 0.5)
        p.drawLine(size / 2 + 2, m + 0.5, size / 2 + 2, m + 3)
        p.drawPolyline([QPointF(m + 2, m + 3), QPointF(m + 3, M), QPointF(M - 3, M),
                        QPointF(M - 2, m + 3)])
        p.drawLine(size / 2, m + 6, size / 2, M - 3)
    elif kind == "refresh":
        r = QRectF(m + 1, m + 1, M - m - 2, M - m - 2)
        p.drawArc(r, 40 * 16, 270 * 16)
        p.drawPolyline([QPointF(M - 1, m - 0.5), QPointF(M - 1.5, m + 4),
                        QPointF(M - 6, m + 3.5)])
    elif kind == "save":
        p.drawRoundedRect(QRectF(m, m, M - m, M - m), 2, 2)
        p.drawRect(QRectF(m + 3, m, M - m - 6, 4.5))
        p.drawRect(QRectF(m + 3, M - 6.5, M - m - 6, 6.5))
    elif kind == "expand":
        p.drawPolyline([QPointF(m, m + 5), QPointF(m, m), QPointF(m + 5, m)])
        p.drawPolyline([QPointF(M - 5, M), QPointF(M, M), QPointF(M, M - 5)])
        p.drawLine(m, m, m + 5, m + 5)
        p.drawLine(M, M, M - 5, M - 5)
    elif kind == "close":
        p.drawLine(m + 1, m + 1, M - 1, M - 1)
        p.drawLine(M - 1, m + 1, m + 1, M - 1)
    elif kind == "ok":
        p.drawPolyline([QPointF(m, size / 2 + 1), QPointF(size / 2 - 1.5, M - 1),
                        QPointF(M, m + 1)])
    elif kind in ("undo", "redo"):
        sgn = -1 if kind == "redo" else 1
        cx = lambda x: size / 2 + sgn * x
        p.drawArc(QRectF(m + 1, m + 2, M - m - 2, M - m - 2),
                  (30 if kind == "undo" else 150) * 16, (200 if kind == "undo" else -200) * 16)
        p.drawPolyline([QPointF(cx(-7), m + 2), QPointF(cx(-7), m + 7), QPointF(cx(-2), m + 7)])
    elif kind == "reset":
        p.drawArc(QRectF(m + 1, m + 1, M - m - 2, M - m - 2), 60 * 16, 300 * 16)
        p.drawPolyline([QPointF(m + 1, m - 0.5), QPointF(m + 1.5, m + 4),
                        QPointF(m + 6, m + 3.5)])
    elif kind == "blurarea":
        p.setPen(QPen(tinta, 1.4, Qt.PenStyle.DashLine))
        p.drawRect(QRectF(m, m, M - m, M - m))
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            for j in range(3):
                c = QColor(tinta)
                c.setAlpha(60 + 60 * ((i + j) % 3))
                p.setBrush(c)
                p.drawRect(QRectF(m + 2 + i * 3.6, m + 2 + j * 3.6, 3.6, 3.6))
    elif kind == "text":
        p.drawLine(m + 1, m + 1, M - 1, m + 1)
        p.drawLine(size / 2, m + 1, size / 2, M)
        p.drawLine(size / 2 - 3, M, size / 2 + 3, M)
    elif kind == "eraser":
        p.drawPolygon([QPointF(m, M - 2), QPointF(m + 5, m + 1),
                       QPointF(M, m + 6), QPointF(M - 5, M - 2)])
        p.drawLine(m + 2.5, M - 2, M - 5, M - 2)
    elif kind == "crop":
        p.drawLine(m + 3, m, m + 3, M - 2)
        p.drawLine(m, m + 3, M - 2, m + 3)
        p.drawLine(M - 3, m + 2, M - 3, M)
        p.drawLine(m + 2, M - 3, M, M - 3)
    elif kind in ("rotate_left", "rotate_right"):
        rect = QRectF(m, m + 1, M - m, M - m - 2)
        if kind == "rotate_right":
            p.drawArc(rect, 300 * 16, -240 * 16)
            p.drawPolyline([QPointF(M - 4, m + 4), QPointF(M - 1.5, m + 0.5),
                            QPointF(M - 5.5, m - 0.5)])
        else:
            p.drawArc(rect, 240 * 16, 240 * 16)
            p.drawPolyline([QPointF(m + 4, m + 4), QPointF(m + 1.5, m + 0.5),
                            QPointF(m + 5.5, m - 0.5)])
    elif kind in ("flip_h", "flip_v"):
        if kind == "flip_h":
            p.drawLine(size / 2, m - 1, size / 2, M + 1)
            p.drawPolygon([QPointF(m, m + 3), QPointF(size / 2 - 2.5, m + 3),
                           QPointF(size / 2 - 2.5, M - 3), QPointF(m, M - 3)])
            p.drawPolyline([QPointF(M, m + 3), QPointF(size / 2 + 2.5, m + 3),
                            QPointF(size / 2 + 2.5, M - 3), QPointF(M, M - 3)])
        else:
            p.drawLine(m - 1, size / 2, M + 1, size / 2)
            p.drawPolygon([QPointF(m + 3, m), QPointF(m + 3, size / 2 - 2.5),
                           QPointF(M - 3, size / 2 - 2.5), QPointF(M - 3, m)])
            p.drawPolyline([QPointF(m + 3, M), QPointF(m + 3, size / 2 + 2.5),
                            QPointF(M - 3, size / 2 + 2.5), QPointF(M - 3, M)])
    elif kind in ("zoom_in", "zoom_out", "fit"):
        if kind == "fit":
            p.drawRect(QRectF(m, m + 1, M - m, M - m - 2))
            p.drawLine(m + 3, size / 2, M - 3, size / 2)
            p.drawLine(size / 2, m + 4, size / 2, M - 4)
        else:
            r = QRectF(m, m, M - m - 3, M - m - 3)
            p.drawEllipse(r)
            p.drawLine(r.right() - 1, r.bottom() - 1, M, M)
            c = r.center()
            p.drawLine(c.x() - 3, c.y(), c.x() + 3, c.y())
            if kind == "zoom_in":
                p.drawLine(c.x(), c.y() - 3, c.x(), c.y() + 3)
    elif kind in ("mark_a", "mark_b"):
        p.setPen(QPen(QColor(MARK_COLORS["A" if kind == "mark_a" else "B"]), 1))
        p.setBrush(QColor(MARK_COLORS["A" if kind == "mark_a" else "B"]))
        p.drawRoundedRect(QRectF(m - 1, m - 1, M - m + 2, M - m + 2), 4, 4)
        f = p.font()
        f.setBold(True)
        f.setPixelSize(int(size * 0.7))
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter,
                   "A" if kind == "mark_a" else "B")
    elif kind == "compare":
        p.drawRect(QRectF(m, m + 2, (M - m) * 0.62, M - m - 4))
        p.setBrush(QColor(200, 200, 200, 70))
        p.drawRect(QRectF(m + (M - m) * 0.38, m + 2, (M - m) * 0.62, M - m - 4))
    elif kind == "swap":
        p.drawLine(m, m + 4, M - 3, m + 4)
        p.drawPolyline([QPointF(M - 6, m + 1), QPointF(M - 3, m + 4),
                        QPointF(M - 6, m + 7)])
        p.drawLine(M, M - 4, m + 3, M - 4)
        p.drawPolyline([QPointF(m + 6, M - 7), QPointF(m + 3, M - 4),
                        QPointF(m + 6, M - 1)])
    elif kind == "category":
        p.drawPolygon([QPointF(m, M - 1), QPointF(m, m + 2), QPointF(m + 5, m + 2),
                       QPointF(m + 7, m + 4), QPointF(M, m + 4), QPointF(M, M - 1)])
    elif kind == "subcategory":
        p.drawLine(m + 2, m, m + 2, size / 2)
        p.drawLine(m + 2, size / 2, m + 6, size / 2)
        p.drawRect(QRectF(m + 6, size / 2 - 3, M - m - 6, 6))
    elif kind == "rename":
        p.drawLine(m, M - 2, M, M - 2)
        p.drawLine(m + 2, M - 5, M - 4, m + 1)
        p.drawLine(M - 4, m + 1, M - 1, m + 4)
    elif kind == "copy":
        # dos hojas: la de detras asoma arriba a la izquierda
        p.drawPolyline([QPointF(m + 3, M - 6), QPointF(m, M - 6), QPointF(m, m),
                        QPointF(M - 6, m), QPointF(M - 6, m + 3)])
        p.drawRoundedRect(QRectF(m + 5, m + 5, M - m - 5, M - m - 5), 1.5, 1.5)
    elif kind == "select_all":
        p.setPen(QPen(tinta, 1.4, Qt.PenStyle.DashLine))
        p.drawRect(QRectF(m, m + 1, M - m, M - m - 2))
    elif kind == "select_none":
        p.setPen(QPen(tinta, 1.4, Qt.PenStyle.DashLine))
        p.drawRect(QRectF(m, m + 1, M - m, M - m - 2))
        p.setPen(lapiz)
        p.drawLine(m, M - 1, M, m + 1)
    elif kind == "assign":
        p.drawLine(m, size / 2, M - 4, size / 2)
        p.drawPolyline([QPointF(M - 7, size / 2 - 3), QPointF(M - 4, size / 2),
                        QPointF(M - 7, size / 2 + 3)])
    elif kind == "sun":
        c = QPointF(size / 2, size / 2)
        p.drawEllipse(c, size * 0.19, size * 0.19)
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(c.x() + math.cos(a) * size * 0.32,
                               c.y() + math.sin(a) * size * 0.32),
                       QPointF(c.x() + math.cos(a) * size * 0.44,
                               c.y() + math.sin(a) * size * 0.44))
    elif kind == "moon":
        luna = QPainterPath()
        luna.addEllipse(QRectF(m, m, M - m, M - m))
        mordisco = QPainterPath()
        mordisco.addEllipse(QRectF(m + size * 0.28, m - size * 0.12, M - m, M - m))
        p.setBrush(tinta)
        p.drawPath(luna.subtracted(mordisco))
    elif kind == "play":
        p.setBrush(tinta)
        p.drawPolygon([QPointF(m + 2, m), QPointF(m + 2, M), QPointF(M - 1, size / 2)])
    elif kind == "pause":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(tinta)
        p.drawRoundedRect(QRectF(m + 1.5, m, 4.5, M - m), 1, 1)
        p.drawRoundedRect(QRectF(M - 6, m, 4.5, M - m), 1, 1)
    elif kind in ("frame_prev", "frame_next"):
        # |◀  y  ▶| : un fotograma
        p.setBrush(tinta)
        if kind == "frame_prev":
            p.drawLine(QPointF(m + 1, m + 1), QPointF(m + 1, M - 1))
            p.drawPolygon([QPointF(M - 1, m + 1), QPointF(M - 1, M - 1),
                           QPointF(m + 4, size / 2)])
        else:
            p.drawLine(QPointF(M - 1, m + 1), QPointF(M - 1, M - 1))
            p.drawPolygon([QPointF(m + 1, m + 1), QPointF(m + 1, M - 1),
                           QPointF(M - 4, size / 2)])
    elif kind in ("key_prev", "key_next", "key_add", "key_del"):
        ambar = QColor(KEYFRAME_COLOR)
        def rombo(cx, r):
            return [QPointF(cx, size / 2 - r), QPointF(cx + r, size / 2),
                    QPointF(cx, size / 2 + r), QPointF(cx - r, size / 2)]
        if kind in ("key_prev", "key_next"):
            cx = M - 4.5 if kind == "key_next" else m + 4.5
            p.setPen(QPen(ambar.darker(130), 1))
            p.setBrush(ambar)
            p.drawPolygon(rombo(cx, 4.5))
            p.setPen(lapiz)
            p.setBrush(tinta)
            if kind == "key_next":          # flecha hacia el rombo
                p.drawPolygon([QPointF(m, m + 3), QPointF(m, M - 3),
                               QPointF(m + 6, size / 2)])
            else:
                p.drawPolygon([QPointF(M, m + 3), QPointF(M, M - 3),
                               QPointF(M - 6, size / 2)])
        else:
            p.setPen(QPen(ambar.darker(130), 1))
            p.setBrush(ambar)
            p.drawPolygon(rombo(size / 2 - 2, 6))
            p.setPen(QPen(tinta, 2.0))
            cx, cy = M - 2.5, M - 2.5
            if kind == "key_add":
                p.drawLine(QPointF(cx - 3.5, cy), QPointF(cx + 2, cy))
                p.drawLine(QPointF(cx - 0.75, cy - 3), QPointF(cx - 0.75, cy + 2.5))
            else:
                p.drawLine(QPointF(cx - 3.5, cy - 3), QPointF(cx + 1.5, cy + 2))
                p.drawLine(QPointF(cx + 1.5, cy - 3), QPointF(cx - 3.5, cy + 2))
    elif kind in ("volume", "mute"):
        altavoz = [QPointF(m, size / 2 - 3), QPointF(m + 4, size / 2 - 3),
                   QPointF(m + 9, m + 1), QPointF(m + 9, M - 1),
                   QPointF(m + 4, size / 2 + 3), QPointF(m, size / 2 + 3)]
        p.setBrush(tinta)
        p.drawPolygon(altavoz)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "volume":
            p.drawArc(QRectF(M - 9, size / 2 - 4, 6, 8), -60 * 16, 120 * 16)
            p.drawArc(QRectF(M - 11, size / 2 - 7, 10, 14), -60 * 16, 120 * 16)
        else:
            p.drawLine(QPointF(M - 6, size / 2 - 3), QPointF(M, size / 2 + 3))
            p.drawLine(QPointF(M, size / 2 - 3), QPointF(M - 6, size / 2 + 3))
    elif kind == "hold_next":
        # una flecha hasta un tope: aguanta hasta la siguiente
        c = size / 2
        p.drawLine(QPointF(m, c), QPointF(M - 4, c))
        p.drawPolyline([QPointF(M - 8, c - 3.5), QPointF(M - 4, c), QPointF(M - 8, c + 3.5)])
        p.drawLine(QPointF(M - 0.5, m + 1), QPointF(M - 0.5, M - 1))
    elif kind == "onion":
        # tres siluetas: la de antes (roja), la de despues (verde) y la actual
        r = (M - m) / 2 - 2.2
        cy = size / 2
        for color, cx in ((QColor(ONION_BEFORE), m + r + 0.5), (QColor(ONION_AFTER), M - r - 0.5)):
            p.setPen(QPen(color, 1.6))
            p.drawEllipse(QPointF(cx, cy), r, r)
        p.setPen(lapiz)
        p.drawEllipse(QPointF(size / 2, cy), r, r)
    elif kind == "loop":
        # flecha en circulo
        c = size / 2
        r = (M - m) / 2 - 0.5
        p.drawArc(QRectF(c - r, c - r, 2 * r, 2 * r), 100 * 16, 290 * 16)
        p.setBrush(tinta)
        p.setPen(Qt.PenStyle.NoPen)
        x, y = c - r * math.cos(math.radians(80)) + 1.5, c - r * math.sin(math.radians(80))
        p.drawPolygon([QPointF(x - 1, y - 4), QPointF(x + 4.5, y), QPointF(x - 1, y + 4)])
    elif kind in ("loop_in", "loop_out", "loop_clear"):
        azul = QColor(LOOP_COLOR)
        p.setPen(QPen(azul, 2.0))
        izq, der = m + 2, M - 2
        if kind in ("loop_in", "loop_clear"):          # [
            p.drawPolyline([QPointF(izq + 3, m + 1), QPointF(izq, m + 1),
                            QPointF(izq, M - 1), QPointF(izq + 3, M - 1)])
        if kind in ("loop_out", "loop_clear"):         # ]
            p.drawPolyline([QPointF(der - 3, m + 1), QPointF(der, m + 1),
                            QPointF(der, M - 1), QPointF(der - 3, M - 1)])
        p.setPen(lapiz)
        p.setBrush(tinta)
        c = size / 2
        if kind == "loop_in":                          # [ ▶
            p.drawPolygon([QPointF(c - 1, c - 4), QPointF(c - 1, c + 4), QPointF(c + 5, c)])
        elif kind == "loop_out":                       # ◀ ]
            p.drawPolygon([QPointF(c + 1, c - 4), QPointF(c + 1, c + 4), QPointF(c - 5, c)])
        else:                                          # [ x ]
            p.drawLine(QPointF(c - 3, c - 3), QPointF(c + 3, c + 3))
            p.drawLine(QPointF(c + 3, c - 3), QPointF(c - 3, c + 3))
    elif kind == "angle":
        p.drawLine(m, M, M, M)
        p.drawLine(m, M, M - 2, m + 1)
        p.drawArc(QRectF(m - 7, M - 7, 14, 14), 0, 60 * 16)
    elif kind == "merge":                       # dos capas que se juntan en una
        c = size / 2
        p.drawLine(QPointF(m + 1, m + 2), QPointF(M - 1, m + 2))
        p.drawLine(QPointF(m + 1, M - 2), QPointF(M - 1, M - 2))
        p.drawPolyline([QPointF(c - 3, m + 5), QPointF(c, c - 0.5), QPointF(c + 3, m + 5)])
        p.drawPolyline([QPointF(c - 3, M - 5), QPointF(c, c + 0.5), QPointF(c + 3, M - 5)])
    elif kind == "guides":                      # tercios y una diagonal
        p.drawRect(QRectF(m, m, M - m, M - m))
        for f in (1 / 3, 2 / 3):
            p.drawLine(QPointF(m + (M - m) * f, m), QPointF(m + (M - m) * f, M))
            p.drawLine(QPointF(m, m + (M - m) * f), QPointF(M, m + (M - m) * f))
    elif kind == "fill":                        # una capa de color entera
        relleno = QColor(tinta)
        relleno.setAlpha(110)
        p.setBrush(relleno)
        p.drawRoundedRect(QRectF(m, m + 2, M - m, M - m - 4), 2.5, 2.5)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(m + 3, M - 5), QPointF(M - 3, m + 5))
    elif kind == "bank":                        # un mazo de tarjetas con texto
        p.drawRoundedRect(QRectF(m + 3, m, M - m - 3, M - m - 5), 2, 2)
        p.drawPolyline([QPointF(m, m + 3), QPointF(m, M), QPointF(M - 3, M)])
        p.drawLine(QPointF(m + 6, m + 4), QPointF(M - 3, m + 4))
        p.drawLine(QPointF(m + 6, m + 7.5), QPointF(M - 5, m + 7.5))
    elif kind == "rewrite":                     # un lapiz escribiendo sobre dos renglones
        p.drawLine(QPointF(m, m + 2), QPointF(m + 6, m + 2))
        p.drawLine(QPointF(m, m + 6), QPointF(m + 4, m + 6))
        p.drawPolygon([QPointF(M - 3.5, m), QPointF(M, m + 3.5), QPointF(m + 5.5, M - 2),
                       QPointF(m + 2, M), QPointF(m + 4, M - 5.5)])
    elif kind == "translate":                   # una A y una flecha hacia el otro idioma
        p.drawPolyline([QPointF(m, m + 8), QPointF(m + 4, m), QPointF(m + 8, m + 8)])
        p.drawLine(QPointF(m + 1.7, m + 5.2), QPointF(m + 6.3, m + 5.2))
        p.drawLine(QPointF(m, M), QPointF(M, M))
        p.drawPolyline([QPointF(M - 3, M - 3), QPointF(M, M), QPointF(M - 3, M + 3)])
    elif kind == "select":                      # el puntero del raton
        p.setBrush(tinta)
        p.drawPolygon([QPointF(m + 2, m), QPointF(m + 2, M - 2), QPointF(m + 6, M - 6),
                       QPointF(m + 9, M), QPointF(m + 11, M - 1), QPointF(m + 8, M - 7),
                       QPointF(M - 2, M - 7)])
    elif kind in ("raise", "lower"):            # una capa sube o baja
        c = size / 2
        sube = kind == "raise"
        y0 = m + 2 if sube else M - 2
        p.drawPolyline([QPointF(c - 4.5, y0 + (4.5 if sube else -4.5)), QPointF(c, y0),
                        QPointF(c + 4.5, y0 + (4.5 if sube else -4.5))])
        p.drawLine(QPointF(c, y0), QPointF(c, y0 + (8 if sube else -8)))
        for i in range(2):
            y = (M - 3 - i * 3.5) if sube else (m + 3 + i * 3.5)
            p.drawLine(QPointF(m + 1, y), QPointF(M - 1, y))
    elif kind == "subfolders":                  # una carpeta y otra colgando debajo
        p.drawPolyline([QPointF(m, m + 7), QPointF(m, m), QPointF(m + 4, m),
                        QPointF(m + 5.5, m + 1.8), QPointF(M - 3, m + 1.8),
                        QPointF(M - 3, m + 7), QPointF(m, m + 7)])
        p.drawPolyline([QPointF(m + 2, m + 7), QPointF(m + 2, M - 2.5),
                        QPointF(m + 5, M - 2.5)])
        p.drawRect(QRectF(m + 5, M - 5, M - m - 5, 5))
    elif kind == "preview":                     # una ventana con un paisaje
        p.drawRoundedRect(QRectF(m, m + 1, M - m, M - m - 2), 2, 2)
        p.drawPolyline([QPointF(m + 1.5, M - 3), QPointF(m + 5.5, size / 2),
                        QPointF(m + 8.5, M - 5), QPointF(m + 10.5, M - 7),
                        QPointF(M - 1.5, M - 3)])
        p.setBrush(tinta)
        p.drawEllipse(QPointF(M - 4, m + 4.5), 1.3, 1.3)
    elif kind == "untagged":                    # una etiqueta vacia
        et = QPainterPath()
        et.moveTo(m, m + 6)
        et.lineTo(m + 6, m)
        et.lineTo(M, m)
        et.lineTo(M, m + 6)
        et.lineTo(m + 6, M)
        et.closeSubpath()
        p.drawPath(et)
        p.drawEllipse(QPointF(M - 4, m + 4), 1.4, 1.4)
    elif kind == "removed":                     # un circulo con una X
        p.drawEllipse(QRectF(m, m, M - m, M - m))
        p.drawLine(QPointF(m + 4, m + 4), QPointF(M - 4, M - 4))
        p.drawLine(QPointF(M - 4, m + 4), QPointF(m + 4, M - 4))
    elif kind == "film":                        # un fotograma de pelicula
        p.drawRoundedRect(QRectF(m, m + 1, M - m, M - m - 2), 1.5, 1.5)
        p.drawLine(QPointF(m + 3.5, m + 1), QPointF(m + 3.5, M - 1))
        p.drawLine(QPointF(M - 3.5, m + 1), QPointF(M - 3.5, M - 1))
        p.setPen(QPen(tinta, 1.2))
        for y in (m + 3.5, size / 2, M - 3.5):
            p.drawLine(QPointF(m + 0.8, y), QPointF(m + 2.4, y))
            p.drawLine(QPointF(M - 2.4, y), QPointF(M - 0.8, y))
    elif kind == "grade":                       # una estrella
        estrella = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = (M - m) / 2 * (1 if i % 2 == 0 else 0.45)
            estrella.append(QPointF(size / 2 + math.cos(a) * r,
                                    size / 2 + 0.6 + math.sin(a) * r))
        p.drawPolygon(estrella)
    elif kind == "clock":
        c = size / 2
        p.drawEllipse(QPointF(c, c), (M - m) / 2, (M - m) / 2)
        p.drawPolyline([QPointF(c, m + 3), QPointF(c, c), QPointF(c + 3.5, c + 2)])
    elif kind == "autoplay":                    # un play dentro de un circulo
        c = size / 2
        p.drawEllipse(QPointF(c, c), (M - m) / 2, (M - m) / 2)
        p.setBrush(tinta)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon([QPointF(c - 2.2, c - 3.8), QPointF(c - 2.2, c + 3.8),
                       QPointF(c + 4, c)])
    elif kind in ("eye", "eye_off"):
        c = size / 2
        ojo = QPainterPath()
        ojo.moveTo(m - 0.5, c)
        ojo.quadTo(c, m - 1, M + 0.5, c)
        ojo.quadTo(c, M + 1, m - 0.5, c)
        if kind == "eye_off":
            apagado = QColor(tinta)
            apagado.setAlpha(110)
            p.setPen(QPen(apagado, 1.6))
            p.drawPath(ojo)
            p.setPen(lapiz)
            p.drawLine(QPointF(m + 1, M - 1), QPointF(M - 1, m + 1))
        else:
            p.drawPath(ojo)
            p.setBrush(tinta)
            p.drawEllipse(QPointF(c, c), 2.4, 2.4)
    p.end()
    return QIcon(pm)


# --------------------------------------------------------------------------- #
#  Capas del editor: cada dibujo es una, la ultima de la lista queda encima
# --------------------------------------------------------------------------- #
LAYER_NAMES = {"trazo": "Pen", "rotulador": "Highlighter", "linea": "Line",
               "flecha": "Arrow", "rect": "Rectangle", "elipse": "Ellipse",
               "texto": "Text", "difuminar": "Blur area", "solido": "Colour layer",
               "guia": "Guide"}
LAYER_ICONS = {"trazo": "pencil", "rotulador": "marker", "linea": "line", "flecha": "arrow",
               "rect": "rect", "elipse": "ellipse", "texto": "text", "difuminar": "blurarea",
               "solido": "fill", "guia": "guides"}
LAYER_ROLE = Qt.ItemDataRole.UserRole + 7
EYE_WIDTH = 22                      # el ojo de cada capa: un clic ahi la oculta o muestra


def shape_label(forma: dict) -> str:
    nombre = LAYER_NAMES.get(forma.get("tipo"), "Drawing")
    if forma.get("tipo") == "guia":
        nombre = GUIDE_NAMES.get(forma.get("regla"), "Guide")
    if forma.get("tipo") == "texto":
        linea = (forma.get("texto") or "").split("\n")[0].strip()
        if len(linea) > 22:
            linea = linea[:21] + "\u2026"
        nombre = "%s \u201c%s\u201d" % (nombre, linea)
    op = shape_opacity(forma)
    du = shape_hardness(forma)
    return nombre + ("  \u00b7  %d %%" % op if op < 100 else "") + \
        ("  \u00b7  soft %d" % (100 - du) if du < 100 and forma.get("tipo") not in ("solido", "guia")
         else "")


def text_font(forma: dict) -> QFont:
    f = QFont()
    f.setPixelSize(max(4, int(forma.get("grosor", 4) * 5)))
    f.setBold(True)
    return f


def shape_box(forma: dict) -> QRectF:
    """La caja que ocupa el dibujo en sus propias coordenadas, con el grosor."""
    pts = forma.get("puntos") or [[0, 0]]
    if forma.get("tipo") == "texto":
        fm = QFontMetricsF(text_font(forma))
        x, y = pts[0]
        return QRectF(x, y - fm.ascent(), fm.horizontalAdvance(forma.get("texto", "")),
                      fm.height())
    g = float(forma.get("grosor", 4)) / 2
    return shape_path(forma).boundingRect().adjusted(-g, -g, g, g)


def moved_shape(forma: dict, dx: float, dy: float) -> dict:
    """Una copia movida: la original no se toca (el deshacer la guarda)."""
    return dict(forma, puntos=[[x + dx, y + dy] for x, y in forma.get("puntos", [])])


def layer_icon(forma: dict) -> QIcon:
    """El ojo (visible u oculta), la herramienta con que se hizo y su color."""
    pm = QPixmap(EYE_WIDTH + 44, 20)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.drawPixmap(0, 0, tool_icon("eye_off" if forma.get("oculto") else "eye").pixmap(20, 20))
    p.drawPixmap(EYE_WIDTH, 0, tool_icon(LAYER_ICONS.get(forma.get("tipo"), "pencil"))
                 .pixmap(20, 20))
    if forma.get("tipo") != "difuminar":
        p.setPen(QPen(QColor(128, 128, 128), 1))
        p.setBrush(QColor(forma.get("color", "#e6542f")))
        p.drawRoundedRect(QRectF(EYE_WIDTH + 26, 4, 12, 12), 3, 3)
    p.end()
    return QIcon(pm)


class LayerList(QListWidget):
    """Las capas: la de arriba de la lista es la que queda encima.

    Clic en el ojo la oculta o muestra; arrastrar reordena; Supr borra."""
    reordered = Signal()
    delete_pressed = Signal()
    eye_clicked = Signal(object)                # id de la capa

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIconSize(QSize(EYE_WIDTH + 44, 20))
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(True)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    def mousePressEvent(self, e):
        item = self.itemAt(e.position().toPoint())
        if item is not None and e.button() == Qt.MouseButton.LeftButton:
            x = e.position().x() - self.visualItemRect(item).left()
            if x < EYE_WIDTH + 4:               # el ojo no selecciona ni arrastra
                self.eye_clicked.emit(item.data(LAYER_ROLE))
                return
        super().mousePressEvent(e)

    def dropEvent(self, e):
        if e.source() is not self:
            e.ignore()
            return
        super().dropEvent(e)
        self.reordered.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_pressed.emit()
            return
        super().keyPressEvent(e)


PAD_CHOICES = (("Transparent", None), ("White", "#ffffff"), ("Black", "#000000"))
CROP_MARGIN = 0.5                   # cuanto se puede ampliar el encuadre, por cada lado
EXTEND_MAX = 10000                  # pixeles que se pueden anadir de una vez con "Extend canvas"
# El editor dentro de la vista previa: que controles van en cada zona. Clic
# derecho en una zona cambia esto, y se guarda en biblioteca.json
EDIT_ZONES = {"left": "the left side", "right": "the right side", "bottom": "the bottom bar"}
EDIT_ZONES_DEFAULT = {
    "left": ["tools", "colours", "size", "opacity", "hardness", "smoothing"],
    "right": ["layers", "colour_layer", "composition"],
    "bottom": ["rotate", "flip", "extend", "margin", "brightness", "contrast",
               "zoom", "mirror"],
}
EDIT_ZONE_WIDTHS = (128, 250)       # ancho de los laterales al empezar
# Piezas que llegaron despues: (revision, pieza, detras de cual va). Una
# biblioteca guardada antes de esa revision no la tiene en ninguna zona, y sin
# esto se quedaria escondida; se mete una vez, al lado de su companera
EDIT_ZONES_REV = 2
EDIT_ZONES_ADDED = ((2, "smoothing", ("hardness", "opacity", "size", "tools")),)


def clean_smooth(crudo) -> int:
    """La estabilizacion del trazo leida de un json: de 0 a 100."""
    if isinstance(crudo, (int, float)) and not isinstance(crudo, bool):
        return int(max(0, min(100, crudo)))
    return SMOOTH_DEFAULT


def clean_edit_zones(crudo, rev=EDIT_ZONES_REV) -> dict:
    """Las zonas leidas de un json: listas de nombres, sin repetir ninguno.
    rev es la revision con que se guardaron (None: de antes de que hubiera)."""
    if not isinstance(crudo, dict) or not any(isinstance(crudo.get(n), list)
                                              for n in EDIT_ZONES):
        return {n: list(ids) for n, ids in EDIT_ZONES_DEFAULT.items()}
    vistos, out = set(), {}
    for n in EDIT_ZONES:
        out[n] = []
        for i in crudo.get(n) or []:
            if isinstance(i, str) and i not in vistos:
                vistos.add(i)
                out[n].append(i)
    rev = rev if isinstance(rev, int) and not isinstance(rev, bool) else 1
    for desde, pieza, companeras in EDIT_ZONES_ADDED:
        if rev >= desde or pieza in vistos:
            continue
        for c in companeras:
            zona = next((n for n in EDIT_ZONES if c in out[n]), None)
            if zona is not None:
                out[zona].insert(out[zona].index(c) + 1, pieza)
                break
        else:
            out["left"].append(pieza)
    return out


class ChecklistMenu(QMenu):
    """Un menu de casillas que no se cierra al marcar: se eligen varias seguidas."""

    def mouseReleaseEvent(self, e):
        a = self.activeAction()
        if a is not None and a.isEnabled() and a.isCheckable():
            a.trigger()
            e.accept()
            return
        super().mouseReleaseEvent(e)
EXTEND_MAX_SIDE = 20000             # y el lado mas grande que puede quedar


class _BarEdit(QLineEdit):
    """El cuadro para teclear el valor de una BarSlider: Esc lo deja como estaba."""

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.setText(self.property("antes"))
            self.clearFocus()
            e.accept()
            return
        super().keyPressEvent(e)


class BarSlider(QSlider):
    """Barra de valor al estilo Krita y Photoshop: el nombre y el valor van
    DENTRO de la barra, que se llena hasta donde vale. Se arrastra o se hace
    clic donde quieras; doble clic para teclear el numero; la rueda sube y
    baja de uno en uno (con Mayus, de diez en diez).

    Sigue siendo un QSlider (valueChanged, setValue, setRange...). Con
    curva > 1 el principio de la barra es mas fino: para el tamano del
    pincel, donde importa distinguir 3 de 4 pero casi no 150 de 151.
    """

    def __init__(self, titulo: str, fmt: str = "%d", curva: float = 1.0, ancho: int = 150,
                 parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.titulo = titulo
        self.fmt = fmt
        self.curva = max(1.0, curva)
        self.setFixedSize(ancho, 26)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setSingleStep(1)
        self._editor = None

    def texto(self) -> str:
        return "%s  %s" % (self.titulo, self.fmt % self.value())

    def _fraccion(self) -> float:
        lo, hi = self.minimum(), self.maximum()
        f = (self.value() - lo) / max(1, hi - lo)
        return max(0.0, min(1.0, f)) ** (1.0 / self.curva)

    def _valor_en(self, x: float) -> int:
        f = max(0.0, min(1.0, x / max(1, self.width() - 1))) ** self.curva
        return int(round(self.minimum() + f * (self.maximum() - self.minimum())))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        trazo = QPainterPath()
        trazo.addRoundedRect(r, 5, 5)
        p.fillPath(trazo, QColor(theme_color("panel")))
        p.setClipPath(trazo)
        relleno = QColor(theme_color("accent"))
        relleno.setAlpha(125 if self.isEnabled() else 50)
        p.fillRect(QRectF(r.left(), r.top(), r.width() * self._fraccion(), r.height()), relleno)
        p.setClipping(False)
        p.setPen(QPen(QColor(theme_color("accent" if self.hasFocus() else "border")), 1))
        p.drawPath(trazo)
        p.setPen(QColor(theme_color("text")))
        f = QFont(self.font())
        f.setPointSizeF(max(8.0, f.pointSizeF() - 0.5))
        p.setFont(f)
        p.drawText(self.rect().adjusted(8, 0, -8, 0),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter,
                   self.texto())
        p.end()

    def setValue(self, v):
        super().setValue(v)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.setSliderDown(True)
            self.setValue(self._valor_en(e.position().x()))
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.isSliderDown():
            self.setValue(self._valor_en(e.position().x()))
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.isSliderDown() and e.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(False)
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.editar()
            e.accept()
            return
        super().mouseDoubleClickEvent(e)

    def wheelEvent(self, e):
        paso = 10 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
        self.setValue(self.value() + (paso if e.angleDelta().y() > 0 else -paso))
        e.accept()

    def editar(self):
        """Teclear el numero exacto, encima de la barra."""
        if self._editor is not None:
            return
        ed = _BarEdit(str(self.value()), self)
        ed.setProperty("antes", str(self.value()))
        ed.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ed.setGeometry(self.rect())
        self._editor = ed

        def fin():
            if self._editor is not ed:
                return
            self._editor = None
            try:
                v = int(ed.text().strip().split()[0])
            except (ValueError, IndexError):
                v = None
            ed.hide()
            ed.deleteLater()
            if v is not None:
                self.setValue(max(self.minimum(), min(self.maximum(), v)))
        ed.editingFinished.connect(fin)
        ed.show()
        ed.setFocus()
        ed.selectAll()


class CropView(QGraphicsView):
    """Lienzo del editor: mover, recortar o dibujar, segun la herramienta."""
    cropped = Signal(object)                # QRectF en coordenadas de la escena
    drawn = Signal(object)                  # forma, en pixeles de lo que se ve
    erased = Signal(object)                 # QPointF donde se pincho la goma
    picked = Signal(object)                 # seleccionar: QPointF donde se pincho
    dragged = Signal(object)                # seleccionar: QPointF al arrastrar
    drag_done = Signal()
    double_clicked = Signal(object)
    delete_pressed = Signal()
    zoomed = Signal(float)

    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.tool = None                    # None = mover y hacer zoom
        self.color = QColor(DRAW_COLORS[0][1])
        self.width = 6
        self.opacity = 100                  # opacidad y dureza del siguiente trazo
        self.hardness = 100
        self.smooth = 0                     # estabilizacion del trazo a mano alzada, de 0 a 100
        self._stab: StrokeStabilizer | None = None
        self._hilo = None                   # (pincel, raton): el hilo del trazo estabilizado
        self.show_grid = False              # rejilla de guia al girar
        self.frame_rect: QRectF | None = None   # contorno de la imagen al ampliar el encuadre
        self._puntos: list = []
        self._preview = None
        self._arrastre = False
        self._aro: QPointF | None = None    # donde esta el puntero, para el aro del pincel
        self.setMouseTracking(True)

    def _radio_aro(self) -> float:
        """Radio del pincel en la escena, o 0 si la herramienta no lleva aro."""
        if self.tool not in ("trazo", "rotulador", "borrador"):
            return 0.0
        return max(0.5, self.width * (4 if self.tool == "rotulador" else 1)) / 2

    def _repintar_aro(self, centro: QPointF | None):
        """Repinta solo lo que cubria el aro y lo que va a cubrir."""
        r = self._radio_aro() + 3 / max(self.transform().m11(), 1e-6)
        for c in (self._aro, centro):
            if c is not None:
                self.viewport().update(self.mapFromScene(
                    QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)).boundingRect().adjusted(-2, -2, 2, 2))
        self._aro = centro

    def refrescar_aro(self):
        """El tamano o la herramienta cambiaron: que el aro se repinte."""
        self.viewport().update()

    def leaveEvent(self, e):
        self._repintar_aro(None)
        super().leaveEvent(e)

    def drawForeground(self, painter, rect):
        """Rejilla de cuadros sobre la imagen, para enderezar a ojo, y el aro
        del pincel (su tamano real, y por dentro hasta donde llega lo duro)."""
        radio = self._radio_aro()
        if self._hilo is not None:
            # el hilo: del pincel al raton, para ver cuanto va por detras
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            for color, estilo in ((QColor(0, 0, 0, 150), Qt.PenStyle.SolidLine),
                                  (QColor(255, 255, 255, 220), Qt.PenStyle.DashLine)):
                painter.setPen(QPen(color, 0, estilo))
                painter.drawLine(self._hilo[0], self._hilo[1])
            painter.restore()
        if radio and self._aro is not None:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            dureza = max(0, min(100, self.hardness)) / 100
            for color, dx in ((QColor(0, 0, 0, 170), 1), (QColor(255, 255, 255, 230), 0)):
                pen = QPen(color, 0)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                d = dx / max(self.transform().m11(), 1e-6)
                c = self._aro + QPointF(d, 0)
                painter.drawEllipse(c, radio, radio)
                if dureza < 1 and self.tool != "rotulador":
                    pen.setStyle(Qt.PenStyle.DotLine)
                    painter.setPen(pen)
                    painter.drawEllipse(c, radio * dureza, radio * dureza)
            painter.restore()
        if self.frame_rect is not None and self.tool == "recortar":
            painter.save()
            for color, dx in ((QColor(0, 0, 0, 160), 1), (QColor(255, 255, 255, 220), 0)):
                pen = QPen(color, 0, Qt.PenStyle.DashLine)
                painter.setPen(pen)
                painter.drawRect(self.frame_rect.translated(
                    dx / max(self.transform().m11(), 1e-6), 0))
            painter.restore()
        area = self.sceneRect()
        if not self.show_grid or area.isEmpty():
            return
        painter.save()
        paso = max(area.width(), area.height()) / 12
        for color, dx in ((QColor(0, 0, 0, 90), 1), (QColor(255, 255, 255, 150), 0)):
            pen = QPen(color, 0)            # 0 = un pixel de pantalla, con zoom o sin el
            painter.setPen(pen)
            desvio = dx / max(self.transform().m11(), 1e-6)
            x = area.left() + paso
            while x < area.right():
                painter.drawLine(QPointF(x + desvio, area.top()),
                                 QPointF(x + desvio, area.bottom()))
                x += paso
            y = area.top() + paso
            while y < area.bottom():
                painter.drawLine(QPointF(area.left(), y + desvio),
                                 QPointF(area.right(), y + desvio))
                y += paso
        painter.restore()

    def set_tool(self, tool: str | None):
        self.tool = tool
        if tool == "recortar":
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        elif tool is None:
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        else:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setCursor(Qt.CursorShape.CrossCursor if tool and tool != "seleccionar"
                       else Qt.CursorShape.ArrowCursor)
        self._arrastre = False
        self._clear_preview()

    def _clear_preview(self):
        if self._preview is not None and self._preview.scene() is not None:
            self.scene().removeItem(self._preview)
        self._preview = None
        self._puntos = []
        self._stab = None
        self._poner_hilo(None)

    def _poner_hilo(self, hilo):
        """Cambia el hilo y repinta solo lo que cubria y lo que cubre."""
        for h in (self._hilo, hilo):
            if h is not None:
                self.viewport().update(self.mapFromScene(
                    QRectF(h[0], h[1]).normalized()).boundingRect().adjusted(-3, -3, 3, 3))
        self._hilo = hilo

    def _forma(self) -> dict:
        alpha = 90 if self.tool == "rotulador" else 255
        grosor = self.width * 4 if self.tool == "rotulador" else self.width
        tipo = "borrar" if self.tool == "borrador" else self.tool    # la goma de pincel
        forma = {"tipo": tipo, "puntos": [[p.x(), p.y()] for p in self._puntos],
                 "color": self.color.name(), "grosor": grosor, "alpha": alpha}
        if self.tool != "difuminar":
            if self.opacity < 100:
                forma["opacidad"] = int(self.opacity)
            if self.hardness < 100:
                forma["dureza"] = int(self.hardness)
        return forma

    def _pintar_preview(self):
        if self._preview is None:
            self._preview = QGraphicsPathItem()
            self._preview.setZValue(10)
            self.scene().addItem(self._preview)
        forma = self._forma()
        c = QColor(self.color)
        c.setAlpha(shape_alpha(forma))
        if forma["tipo"] == "borrar":           # la goma se ve como un rastro claro
            c = QColor(255, 255, 255, 110)
        pen = QPen(c, max(0.5, forma["grosor"]))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        self._preview.setPen(pen)
        self._preview.setPath(shape_path(forma))

    def wheelEvent(self, e):
        self.zoomed.emit(1.2 if e.angleDelta().y() > 0 else 1 / 1.2)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_pressed.emit()
            return
        super().keyPressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self.tool == "seleccionar" and e.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self.mapToScene(e.position().toPoint()))
            return
        super().mouseDoubleClickEvent(e)

    def mousePressEvent(self, e):
        if _pan_press(self, e):
            return
        if self.tool == "seleccionar" and e.button() == Qt.MouseButton.LeftButton:
            self._arrastre = True
            self.setFocus(Qt.FocusReason.MouseFocusReason)   # para que Supr le llegue
            self.picked.emit(self.mapToScene(e.position().toPoint()))
            return
        if self.tool == "goma" and e.button() == Qt.MouseButton.LeftButton:
            self.erased.emit(self.mapToScene(e.position().toPoint()))
            return
        if self.tool in DRAW_TOOLS and e.button() == Qt.MouseButton.LeftButton:
            self._puntos = [self.mapToScene(e.position().toPoint())]
            self._stab = None
            if self.smooth and self.tool in ("trazo", "rotulador", "borrador"):
                self._stab = StrokeStabilizer(self.smooth)
                self._stab.start(self._puntos[0].x(), self._puntos[0].y())
            if self.tool == "texto":        # el texto se pone de un solo clic
                self.drawn.emit(self._forma())
                self._clear_preview()
                return
            self._pintar_preview()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._radio_aro():
            self._repintar_aro(self.mapToScene(e.position().toPoint()))
        if _pan_move(self, e):
            return
        if self.tool == "seleccionar" and self._arrastre:
            self.dragged.emit(self.mapToScene(e.position().toPoint()))
            return
        if self.tool in DRAW_TOOLS and self._puntos:
            p = self.mapToScene(e.position().toPoint())
            if self.tool in ("trazo", "rotulador", "borrador"):
                if self._stab is not None:
                    # el pincel va detras del raton: el temblor no llega a la linea
                    raton = p
                    p = QPointF(*self._stab.move(p.x(), p.y()))
                    self._poner_hilo((p, raton))
                self._puntos.append(p)
            else:
                self._puntos = [self._puntos[0], p]
            self._pintar_preview()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if _pan_release(self, e):
            return
        if self.tool == "seleccionar" and self._arrastre:
            self._arrastre = False
            self.drag_done.emit()
            return
        if self.tool in DRAW_TOOLS and self._puntos:
            if self._stab is not None:
                # al soltar, la linea llega hasta donde se solto
                self._puntos += [QPointF(x, y) for x, y in self._stab.finish()]
            forma = self._forma()
            self._clear_preview()
            if len(forma["puntos"]) > 1 or forma["tipo"] in ("trazo", "rotulador", "borrar"):
                self.drawn.emit(forma)
            return
        band = self.rubberBandRect()
        super().mouseReleaseEvent(e)
        if (self.dragMode() == QGraphicsView.DragMode.RubberBandDrag
                and band is not None and band.width() > 4 and band.height() > 4):
            self.cropped.emit(self.mapToScene(band).boundingRect())


class ResetLabel(QLabel):
    """Rotulo de un slider: un clic lo devuelve a su posicion inicial."""
    clicked = Signal()

    def __init__(self, texto: str, parent=None):
        super().__init__(texto, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to reset")

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(ev)


class ShortcutsDialog(QDialog):
    """Guia de atajos, con las teclas editables.

    Se edita en una tabla y se guarda de golpe con Save: asi se pueden
    intercambiar dos teclas sin que una colision a medias lo impida."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Keyboard shortcuts")
        self.resize(560, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Click a shortcut and press the new keys. "
                             "Backspace clears it."))
        self.tabla = QTableWidget(len(SHORTCUT_DEFS) + len(SHORTCUT_FIXED), 3)
        self.tabla.setHorizontalHeaderLabels(["Action", "Shortcut", ""])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabla.horizontalHeader().setStretchLastSection(False)
        self.tabla.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch)
        self.tabla.setColumnWidth(1, 170)
        self.tabla.setColumnWidth(2, 70)
        self.edits: dict[str, QKeySequenceEdit] = {}
        for fila, (id, titulo, _k) in enumerate(SHORTCUT_DEFS):
            self.tabla.setItem(fila, 0, QTableWidgetItem(titulo))
            ed = QKeySequenceEdit(QKeySequence(SK.seq(id)))
            ed.setMaximumSequenceLength(1)
            self.edits[id] = ed
            self.tabla.setCellWidget(fila, 1, ed)
            b = QPushButton("Reset")
            b.setToolTip("Back to %s" % (QKeySequence(SK.defaults[id]).toString(
                QKeySequence.SequenceFormat.NativeText) or "none"))
            b.clicked.connect(lambda _c, i=id: self.edits[i].setKeySequence(
                QKeySequence(SK.defaults[i])))
            self.tabla.setCellWidget(fila, 2, b)
        base = len(SHORTCUT_DEFS)
        for j, (titulo, tecla) in enumerate(SHORTCUT_FIXED):
            a, b = QTableWidgetItem(titulo), QTableWidgetItem(keys_text(tecla))
            for it in (a, b):
                it.setFlags(Qt.ItemFlag.NoItemFlags)    # fijos: gris, sin editar
            self.tabla.setItem(base + j, 0, a)
            self.tabla.setItem(base + j, 1, b)
        lay.addWidget(self.tabla, 1)
        lay.addWidget(QLabel("The greyed-out ones are fixed."))
        fila = QHBoxLayout()
        b_todo = QPushButton("Reset all")
        b_todo.clicked.connect(self.reset_all)
        b_ok = QPushButton("Save")
        b_ok.setDefault(True)
        b_ok.clicked.connect(self.save)
        b_no = QPushButton("Cancel")
        b_no.clicked.connect(self.reject)
        fila.addWidget(b_todo)
        fila.addStretch(1)
        fila.addWidget(b_no)
        fila.addWidget(b_ok)
        lay.addLayout(fila)

    def reset_all(self):
        for id, ed in self.edits.items():
            ed.setKeySequence(QKeySequence(SK.defaults[id]))

    def values(self) -> dict[str, str]:
        return {i: ed.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
                for i, ed in self.edits.items()}

    def save(self):
        nuevos = self.values()
        usadas: dict[str, str] = {}
        choques = []
        for id, seq in nuevos.items():
            if not seq:
                continue
            if seq in usadas:
                choques.append("%s  =  %s  /  %s" % (
                    QKeySequence(seq).toString(QKeySequence.SequenceFormat.NativeText),
                    SK.labels[usadas[seq]], SK.labels[id]))
            else:
                usadas[seq] = id
        if choques:
            QMessageBox.warning(self, "Shortcuts clash",
                                "The same keys are used twice:\n\n" + "\n".join(choques))
            return
        SK.set_all(nuevos)
        self.accept()


class MirrorWindow(QWidget):
    """El dibujo del editor, solo para mirar, en otra pantalla (monitor externo
    o proyector) mientras dibujas en el iPad.

    Comparte la escena del editor: lo que se dibuja, el trazo a medio hacer y
    cada cambio de imagen salen aqui al instante, siempre la imagen entera
    ajustada a la ventana. Doble clic o Esc la cierran.
    """
    closed = Signal()

    def __init__(self, scene, item, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("%s - mirror" % APP_NAME)
        self.item = item
        self.view = QGraphicsView(scene, self)
        self.view.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform
                                 | QPainter.RenderHint.Antialiasing)
        themed(self.view, canvas=True)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setInteractive(False)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setCursor(Qt.CursorShape.BlankCursor)
        self.view.viewport().installEventFilter(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.view)
        self.resize(960, 600)

    @staticmethod
    def otra_pantalla(actual):
        """Otra pantalla distinta de la del editor, o None si solo hay una."""
        for scr in QGuiApplication.screens():
            if scr is not actual:
                return scr
        return None

    def mostrar_en(self, pantalla):
        """Pantalla completa en esa pantalla; sin otra, una ventana normal que
        se puede arrastrar donde se quiera."""
        if pantalla is not None:
            self.setScreen(pantalla)
            self.setGeometry(pantalla.geometry())
            self.showFullScreen()
        else:
            self.show()
        self.refit()

    def refit(self):
        area = self.item.boundingRect()
        if not area.isEmpty():
            self.view.resetTransform()
            self.view.fitInView(area, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.refit()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.refit)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def eventFilter(self, obj, e):
        if obj is self.view.viewport() and e.type() == QEvent.Type.MouseButtonDblClick:
            self.close()
            return True
        return super().eventFilter(obj, e)

    def closeEvent(self, e):
        self.closed.emit()
        super().closeEvent(e)


class HoldKey(QObject):
    """Una tecla que vale mientras se mantiene pulsada (antes / despues).

    Filtro a nivel de aplicacion: si no, una lista que busca por letra o un
    visor que ya usa la tecla se la quedarian. No actua si se esta escribiendo
    ni si la ventana no esta activa, y suelta sola si la ventana pierde el
    foco con la tecla pulsada."""

    def __init__(self, id: str, ventana: QWidget, callback):
        super().__init__(ventana)
        self.ventana, self.callback = ventana, callback
        self.activa = False
        self._top = None            # la ventana que la contenia al pulsar (modo editar)
        self.set_sequence(SK.seq(id))
        SK.items.append((id, self))
        QApplication.instance().installEventFilter(self)

    def set_sequence(self, texto: str):
        combo = QKeySequence(texto)[0] if QKeySequence(texto).count() else None
        self.key = combo.key().value if combo is not None else 0
        self.mods = combo.keyboardModifiers() if combo is not None \
            else Qt.KeyboardModifier.NoModifier

    def _set(self, valor: bool):
        if valor != self.activa:
            self.activa = valor
            self._top = self.ventana.window() if valor else None
            self.callback(valor)

    def eventFilter(self, obj, ev):
        t = ev.type()
        # window(): un editor metido en la ventana principal (modo editar) no es
        # una ventana; vale cuando la que lo contiene esta activa y el se ve.
        # Al desactivarse no se pregunta a Qt: al cerrar el programa llegan
        # avisos de ventanas a medio destruir y llamarlas lo hacia reventar
        if t == QEvent.Type.WindowDeactivate and (obj is self.ventana or
                                                  (self._top is not None and obj is self._top)):
            self._set(False)
        elif (t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease)
                and self.key and ev.key() == self.key and ev.modifiers() == self.mods
                and (self.activa or (QApplication.activeWindow() is self.ventana.window()
                                     and self.ventana.isVisible()))):
            if isinstance(QApplication.focusWidget(),
                          (QLineEdit, QPlainTextEdit, QAbstractSpinBox)):
                return False
            if not ev.isAutoRepeat():
                self._set(t == QEvent.Type.KeyPress)
            return True
        return False


class EditorDialog(QDialog):
    """Editor no destructivo: monta una receta, no toca el archivo."""

    pop_out = Signal()                         # desde la vista previa: a ventana propia
    zones_changed = Signal(dict)               # se movio una pieza de zona (clic derecho)
    # la estabilizacion del trazo es una preferencia: vale para todos los
    # editores y la ventana principal la guarda en la biblioteca
    smooth = SMOOTH_DEFAULT
    on_smooth_changed = None

    def __init__(self, path: str, edit: dict, parent=None, independiente: bool = False,
                 incrustado: bool = False, zonas: dict | None = None,
                 anchos: list | None = None):
        # independiente: ventana propia, sin padre. Asi se minimiza sola y la
        # principal puede quedarse minimizada o cerrarse de vista (el padre
        # arrastraria al editor con ella)
        # incrustado: no es ventana; va dentro de la principal, en el sitio de
        # la vista previa (el modo editar). Quien lo mete alli le pone el padre
        super().__init__(None if (independiente or incrustado) else parent)
        self.incrustado = incrustado
        # cada control con nombre: en la vista previa se reparten por zonas
        self._piezas: "OrderedDict[str, tuple[str, QWidget]]" = OrderedDict()
        self._anchos_fijos: dict = {}           # slider -> ancho en una fila
        self.path = path
        self.edit = normalize_layers(dict(empty_edit(), **(edit or {})))
        self._sig_inicial = edit_signature(self.edit)   # para saber si hay cambios
        self._undo: list = []
        self._redo: list = []
        self._before = False                   # Z mantenida: se ve el original
        self.src_full: QImage | None = None    # el original entero, cuando llegue
        self.full_scale = 1.0
        self.render_scale = 1.0                # escala de lo que se ve ahora
        self._render_token = 0
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = EditorSignals()
        self._signals.sourceReady.connect(self.on_source_ready,
                                          Qt.ConnectionType.QueuedConnection)
        self._signals.rendered.connect(self.on_rendered,
                                       Qt.ConnectionType.QueuedConnection)
        self._full_timer = QTimer(self)        # espera a que pares de tocar
        self._full_timer.setSingleShot(True)
        self._full_timer.setInterval(300)
        self._full_timer.timeout.connect(self.render_full)
        self.src = QImage()
        self.setWindowTitle(self._title())
        # la ventana se puede escalar como se quiera (iPad por Sidecar, pantallas
        # pequenas): barra maximizar, tirador de esquina y filas que fluyen
        if incrustado:
            self.setWindowFlags(Qt.WindowType.Widget)
        else:
            self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowTitleHint
                                | Qt.WindowType.WindowSystemMenuHint
                                | Qt.WindowType.WindowMinMaxButtonsHint
                                | Qt.WindowType.WindowCloseButtonHint)
            self.setSizeGripEnabled(True)
            pantalla = (parent.screen() if parent is not None else None) \
                or QApplication.primaryScreen()
            zona = pantalla.availableGeometry() if pantalla else QRect(0, 0, 1920, 1080)
            self.resize(*fit_to_screen(1200, 780, (zona.width(), zona.height())))

        def fila():
            return FlowLayout(hspace=8, vspace=4)

        def pieza(fila_, id_, titulo, w, hueco=0):
            """Un control con nombre. En la ventana va a su fila; en la vista
            previa (incrustado) lo coloca luego la zona que le toque."""
            self._piezas[id_] = (titulo, w)
            for sld in w.findChildren(QSlider) + ([w] if isinstance(w, QSlider) else []):
                if sld.minimumWidth() == sld.maximumWidth():
                    self._anchos_fijos[sld] = sld.minimumWidth()
            if incrustado:
                return
            if hueco:
                fila_.add(w, hueco)
            else:
                fila_.addWidget(w)

        def caja_que_fluye():
            """Botones que bajan de linea: en un lateral estrecho, columnas."""
            g = QWidget()
            return g, FlowLayout(g, hspace=0, vspace=0)

        def grupo(*piezas, hueco: int = 0):
            """Piezas que van siempre juntas (etiqueta + control): el flujo las
            baja a otra linea de una vez. Devuelve (widget, layout)."""
            g = QWidget()
            h = QHBoxLayout(g)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            for q in piezas:
                h.addWidget(q)
            return g, h

        self.scene = QGraphicsScene(self)
        self.item = QGraphicsPixmapItem()
        self.item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.scene.addItem(self.item)
        self.view = CropView(self.scene, self)
        self.view.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform)
        themed(self.view, canvas=True)
        self.view.setMinimumSize(160, 200)     # las barras al partirse no se lo comen
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.view.cropped.connect(self.on_crop)
        self.view.drawn.connect(self.on_drawn)
        self.view.erased.connect(self.on_erase)
        self.view.picked.connect(self.on_pick)
        self.view.dragged.connect(self.on_drag)
        self.view.drag_done.connect(self.on_drag_done)
        self.view.double_clicked.connect(self.on_double_click)
        self.view.delete_pressed.connect(self.delete_shape)
        self.sel: int | None = None            # capa elegida (indice en edit["draw"])
        self._move = None                      # arrastre en curso con Seleccionar
        self._pending_select = None            # capas a elegir tras el proximo repintado
        self._drag_timer = QTimer(self)        # al arrastrar, repinta a ratos
        self._drag_timer.setSingleShot(True)
        self._drag_timer.setInterval(30)
        self._drag_timer.timeout.connect(lambda: self.render_preview(reajustar=False))
        self.sel_item = QGraphicsPathItem()    # el recuadro de la capa elegida
        self.sel_item.setZValue(20)
        pen_sel = QPen(QColor(theme_color("accent")), 0, Qt.PenStyle.DashLine)
        pen_sel.setCosmetic(True)
        self.sel_item.setPen(pen_sel)
        self.sel_item.hide()
        self.scene.addItem(self.sel_item)

        geo = fila()
        g_rot, l_rot = grupo()
        g_flip, l_flip = grupo()
        for txt, icono, fn, tip, destino in (
                ("  Rotate left", "rotate_left", lambda: self.rotate(-90),
                 "Turn 90 degrees anticlockwise", l_rot),
                ("  Rotate right", "rotate_right", lambda: self.rotate(90),
                 "Turn 90 degrees clockwise", l_rot),
                ("  Flip H", "flip_h", lambda: self.flip("flip_h"),
                 "Mirror horizontally", l_flip),
                ("  Flip V", "flip_v", lambda: self.flip("flip_v"),
                 "Mirror vertically", l_flip)):
            b = QPushButton(txt)
            themed(b, icon=icono)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            destino.addWidget(b)
        pieza(geo, "rotate", "Rotate 90°", g_rot)
        pieza(geo, "flip", "Flip", g_flip)
        et_angle = ResetLabel("Angle")
        self.sld_angle = QSlider(Qt.Orientation.Horizontal)
        self.sld_angle.setRange(-1800, 1800)            # en decimas de grado
        self.sld_angle.setSingleStep(5)
        self.sld_angle.setPageStep(50)
        self.sld_angle.setFixedWidth(200)
        self.sld_angle.setToolTip("Rotate by any angle, to straighten a photo "
                                  "or tilt a drawing. A grid appears while you turn.")
        self.spin_angle = QDoubleSpinBox()
        self.spin_angle.setRange(-180.0, 180.0)
        self.spin_angle.setDecimals(1)
        self.spin_angle.setSingleStep(0.5)
        self.spin_angle.setSuffix(" °")
        self.spin_angle.setKeyboardTracking(False)      # 45 no pasa antes por 4
        self.spin_angle.setFixedWidth(100)
        self.spin_angle.setToolTip("Exact angle in degrees; positive turns clockwise")
        self.b_angle0 = QPushButton("0 °")
        self.b_angle0.setToolTip("Back to 0 degrees")
        self.b_angle0.setFixedWidth(44)
        g_angle, _ = grupo(et_angle, self.sld_angle, self.spin_angle, self.b_angle0)
        pieza(geo, "angle", "Angle", g_angle, 12)
        self.b_uncrop = QPushButton("  Remove crop")
        themed(self.b_uncrop, icon="crop")
        self.b_uncrop.clicked.connect(self.uncrop)
        pieza(geo, "uncrop", "Remove crop", self.b_uncrop, 12)
        self.cmb_pad = QComboBox()
        for txt, val in PAD_CHOICES:
            self.cmb_pad.addItem(txt, val)
        self.cmb_pad.setToolTip("Colour of the area a crop adds outside the image")
        self.cmb_pad.setCurrentIndex(max(0, self.cmb_pad.findData(self.edit.get("pad"))))
        self.cmb_pad.activated.connect(self.on_pad)
        g_pad, _ = grupo(QLabel("Margin"), self.cmb_pad)
        pieza(geo, "margin", "Margin colour", g_pad)
        # ampliar el lienzo: pixeles nuevos por un lado, del color de "Margin"
        self.cmb_side = QComboBox()
        for txt, val in (("Right", "right"), ("Left", "left"), ("Top", "top"),
                         ("Bottom", "bottom"), ("All sides", "all")):
            self.cmb_side.addItem(txt, val)
        self.cmb_side.setToolTip("Side of the image (as you see it) that gets the new pixels")
        self.spin_extend = QSpinBox()
        self.spin_extend.setRange(1, EXTEND_MAX)
        self.spin_extend.setValue(200)
        self.spin_extend.setSuffix(" px")
        self.spin_extend.setToolTip("How many pixels to add, at the image's full resolution")
        self.b_extend = QPushButton("Add")
        self.b_extend.setToolTip("Make the image bigger by adding pixels on that side. The new "
                                 "area takes the Margin colour and you can draw on it. "
                                 "Remove crop takes it away again.")
        self.b_extend.clicked.connect(
            lambda: self.extend_canvas(self.cmb_side.currentData(), self.spin_extend.value()))
        g_ext, _ = grupo(QLabel("Extend canvas"), self.cmb_side, self.spin_extend,
                         self.b_extend)
        pieza(geo, "extend", "Extend canvas", g_ext, 12)

        dibujo = fila()
        self.grupo = QButtonGroup(self)
        self.grupo.setExclusive(True)
        self._tool_buttons: dict = {}
        if incrustado:
            g_tools, l_tools = caja_que_fluye()
        else:
            g_tools, l_tools = grupo()
            l_tools.setSpacing(0)
        for tool, icono, titulo, tip in (
                (None, "move", "Move and zoom", "Drag the image around and zoom"),
                ("seleccionar", "select", "Select and move",
                 "Click a drawing to select it and drag it to move it. "
                 "Double-click a text to change it"),
                ("trazo", "pencil", "Pen", "Freehand stroke"),
                ("rotulador", "marker", "Highlighter",
                 "Thick, see-through stroke"),
                ("linea", "line", "Line", "Straight line"),
                ("flecha", "arrow", "Arrow", "Arrow to point at something"),
                ("rect", "rect", "Rectangle", "Rectangle"),
                ("elipse", "ellipse", "Ellipse", "Ellipse"),
                ("texto", "text", "Text", "Click and type"),
                ("difuminar", "blurarea", "Blur area",
                 "Drag a rectangle to blur what is inside (names, faces\u2026)"),
                ("borrador", "eraser", "Eraser",
                 "Rub out part of what is drawn on the selected layer, with the brush size "
                 "and hardness (the image underneath is never touched)"),
                ("goma", "trash", "Remove stroke", "Remove the whole stroke you click on"),
                ("recortar", "crop", "Crop",
                 "Drag a rectangle over the image. Drag it past the edges "
                 "to enlarge the frame with a margin")):
            b = QToolButton()
            themed(b, icon=icono)
            b.setIconSize(QSize(20, 20))
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setToolTip("%s — %s" % (titulo, tip))
            b.clicked.connect(lambda _c, t=tool: self.set_tool(t))
            self.grupo.addButton(b)
            l_tools.addWidget(b)
            self._tool_buttons[tool] = b
            if tool is None:
                b.setChecked(True)
            if tool == "recortar":
                self.b_crop = b
        pieza(dibujo, "tools", "Drawing tools", g_tools)
        # un solo cuadro con el color actual: al pulsarlo se abre la paleta
        self.b_color = QToolButton()
        self.b_color.setAutoRaise(True)
        self.b_color.setIconSize(QSize(30, 20))
        self.b_color.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_color.setToolTip("Drawing colour: click to choose another")
        self.b_color.setMenu(self._menu_colores())
        pieza(dibujo, "colours", "Colour", self.b_color)
        # tamano, opacidad y dureza: barras con el valor dentro, como Krita.
        # Valen para lo siguiente que dibujes (la capa elegida se cambia en
        # el panel de capas)
        self.sld_width = BarSlider("Size", "%d px", curva=2.0)
        self.sld_width.setRange(1, 200)
        self.sld_width.setValue(6)
        self.sld_width.setToolTip("Brush size, from 1 to 200 px. Drag, or double-click to type "
                                  "a number. Keys [ and ] make it smaller and bigger")
        self.sld_width.valueChanged.connect(self.set_width)
        pieza(dibujo, "size", "Brush size", self.sld_width)
        self.sld_tool_op = BarSlider("Opacity", "%d %%")
        self.sld_tool_op.setRange(1, 100)
        self.sld_tool_op.setValue(100)
        self.sld_tool_op.setToolTip("Opacity of the next stroke (1 = almost invisible, 100 = "
                                    "solid). Drag, or double-click to type a number")
        pieza(dibujo, "opacity", "Stroke opacity", self.sld_tool_op)
        self.sld_tool_op.valueChanged.connect(lambda v: setattr(self.view, "opacity", v))
        self.sld_tool_hard = BarSlider("Hardness", "%d %%")
        self.sld_tool_hard.setRange(0, 100)
        self.sld_tool_hard.setValue(100)
        self.sld_tool_hard.setToolTip("Edge of the next stroke: 100 = sharp, lower = softer, "
                                      "like an airbrush. Drag, or double-click to type a number. "
                                      "Keys { and } change it")
        pieza(dibujo, "hardness", "Stroke hardness", self.sld_tool_hard)
        self.sld_tool_hard.valueChanged.connect(self._set_hardness)
        self.sld_tool_smooth = BarSlider("Smoothing", "%d %%")
        self.sld_tool_smooth.setRange(0, 100)
        self.sld_tool_smooth.setValue(EditorDialog.smooth)
        self.sld_tool_smooth.setToolTip("Stroke stabiliser for the pen, the highlighter and the "
                                        "eraser. 0 follows your hand exactly; higher, the brush "
                                        "trails behind the pointer as if pulled by a string, so "
                                        "a shaky hand still draws a clean line. Drag, or "
                                        "double-click to type a number")
        pieza(dibujo, "smoothing", "Stroke smoothing", self.sld_tool_smooth)
        self.sld_tool_smooth.valueChanged.connect(self._set_smooth)
        self.view.smooth = EditorDialog.smooth
        self.b_fill = QPushButton("  Colour layer")
        themed(self.b_fill, icon="fill")
        self.b_fill.setToolTip("Cover the image with a see-through layer of the chosen colour, "
                               "to draw on top of it. Change its opacity in Layers")
        self.b_fill.clicked.connect(self.add_colour_layer)
        pieza(dibujo, "colour_layer", "Colour layer", self.b_fill)
        self.b_guides = QToolButton()
        self.b_guides.setText("  Composition")
        themed(self.b_guides, icon="guides")
        self.b_guides.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.b_guides.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_guides.setToolTip("Add a composition guide over the frame, as a layer: hide it, "
                                 "recolour it or change its opacity in Layers. It goes into "
                                 "exports and PDFs while it is visible")
        menu = QMenu(self.b_guides)
        for clave, nombre in GUIDES:
            if clave == "espiral":
                sub = menu.addMenu(nombre)
                for giro, txt in ((0, "Ends bottom right \u2198"), (1, "Ends bottom left \u2199"),
                                  (2, "Ends top right \u2197"), (3, "Ends top left \u2196")):
                    sub.addAction(txt, lambda c=clave, g=giro: self.add_guide(c, g))
            elif clave == "triangulos":
                sub = menu.addMenu(nombre)
                sub.addAction("Diagonal \u2198", lambda c=clave: self.add_guide(c, 0))
                sub.addAction("Diagonal \u2199", lambda c=clave: self.add_guide(c, 1))
            else:
                menu.addAction(nombre, lambda c=clave: self.add_guide(c))
        self.b_guides.setMenu(menu)
        pieza(dibujo, "composition", "Composition guides", self.b_guides)
        self.b_undraw = QPushButton("  Clear drawings")
        themed(self.b_undraw, icon="eraser")
        self.b_undraw.clicked.connect(self.clear_drawings)
        pieza(dibujo, "clear", "Clear drawings", self.b_undraw)

        ajustes = fila()
        et_bright = ResetLabel("Brightness")
        self.sld_bright = QSlider(Qt.Orientation.Horizontal)
        self.sld_bright.setRange(-100, 100)
        self.sld_bright.setFixedWidth(150)
        g_bright, _ = grupo(et_bright, self.sld_bright)
        pieza(ajustes, "brightness", "Brightness", g_bright)
        et_contrast = ResetLabel("Contrast")
        self.sld_contrast = QSlider(Qt.Orientation.Horizontal)
        self.sld_contrast.setRange(-100, 100)
        self.sld_contrast.setFixedWidth(150)
        g_contrast, _ = grupo(et_contrast, self.sld_contrast)
        pieza(ajustes, "contrast", "Contrast", g_contrast)
        self.chk_gray = QCheckBox("Black and white")
        pieza(ajustes, "gray", "Black and white", self.chk_gray)

        color = fila()
        self.sld_color = {}
        for clave, nombre, lo, hi in ADJUST_SLIDERS[2:]:
            et = ResetLabel(nombre)
            sld = QSlider(Qt.Orientation.Horizontal)
            sld.setRange(lo, hi)
            sld.setFixedWidth(120)
            et.clicked.connect(lambda s_=sld, n=nombre: self.reset_slider(s_, n))
            g_c, _ = grupo(et, sld)
            pieza(color, clave, nombre, g_c)
            self.sld_color[clave] = sld
        self.sld_blur = self.sld_color["blur"]
        et_bright.clicked.connect(lambda: self.reset_slider(self.sld_bright, "brightness"))
        et_contrast.clicked.connect(lambda: self.reset_slider(self.sld_contrast, "contrast"))
        et_angle.clicked.connect(lambda: self.sld_angle.setValue(0))

        tam = fila()
        self.spin_w = QSpinBox()
        self.spin_h = QSpinBox()
        for s in (self.spin_w, self.spin_h):
            s.setRange(1, 30000)
            s.setFixedWidth(90)
        g_tam, _ = grupo(QLabel("Output size:"), self.spin_w, QLabel("x"), self.spin_h)
        self.chk_ratio = QCheckBox("Keep aspect ratio")
        self.chk_ratio.setChecked(True)
        b_apply_size = QPushButton("Apply size")
        b_apply_size.clicked.connect(self.apply_resize)
        b_orig_size = QPushButton("Original size")
        b_orig_size.clicked.connect(self.clear_resize)
        self.lbl_info = QLabel("")
        themed(self.lbl_info, css="color:%(dim)s;")
        if incrustado:
            g_out, _ = grupo(g_tam, self.chk_ratio, b_apply_size, b_orig_size, self.lbl_info)
            pieza(tam, "output_size", "Output size", g_out)
        else:
            for w_ in (g_tam, self.chk_ratio, b_apply_size, b_orig_size, self.lbl_info):
                tam.addWidget(w_)

        zoom = fila()
        b_menos = QPushButton()
        themed(b_menos, icon="zoom_out")
        b_menos.setToolTip(keys_text("Zoom out (Ctrl+-)"))
        b_menos.setFixedWidth(34)
        b_menos.clicked.connect(lambda: self.zoom_by(1 / 1.2))
        self.sld_zoom = QSlider(Qt.Orientation.Horizontal)
        self.sld_zoom.setRange(ZOOM_MIN, ZOOM_MAX)
        self.sld_zoom.setValue(100)
        self.sld_zoom.setFixedWidth(240)
        self.sld_zoom.valueChanged.connect(self.on_zoom_slider)
        b_mas = QPushButton()
        themed(b_mas, icon="zoom_in")
        b_mas.setToolTip(keys_text("Zoom in (Ctrl++)"))
        b_mas.setFixedWidth(34)
        b_mas.clicked.connect(lambda: self.zoom_by(1.2))
        self.lbl_zoom = QLabel("100 %")
        self.lbl_zoom.setFixedWidth(56)
        g_zoom, _ = grupo(QLabel("Zoom:"), b_menos, self.sld_zoom, b_mas, self.lbl_zoom)
        pieza(zoom, "zoom", "Zoom", g_zoom)
        b_fit = QPushButton("  Fit")
        themed(b_fit, icon="fit")
        b_fit.setToolTip("Fit the image in the window (key 0)")
        b_fit.clicked.connect(self.fit)
        pieza(zoom, "fit", "Fit", b_fit)
        b_100 = QPushButton("100 %")
        b_100.clicked.connect(lambda: self.sld_zoom.setValue(100))
        pieza(zoom, "zoom100", "Zoom 100 %", b_100)
        self.b_mirror = QPushButton("  Mirror")
        themed(self.b_mirror, std="SP_ComputerIcon")
        self.b_mirror.setCheckable(True)
        self.b_mirror.setToolTip(
            "Show this drawing, live, on another screen (an external monitor or a "
            "projector) while you draw here, for example on the iPad. It opens full "
            "screen on the other screen; with only one screen it is a window you can "
            "drag there. Esc or double-click closes it")
        self.b_mirror.toggled.connect(self.toggle_mirror)
        pieza(zoom, "mirror", "Mirror", self.b_mirror, 12)

        self.b_undo = QPushButton("  Undo")
        themed(self.b_undo, std="SP_ArrowBack")
        self.b_undo.setToolTip(keys_text("Ctrl+Z"))
        self.b_undo.clicked.connect(self.undo)
        self.b_redo = QPushButton("  Redo")
        themed(self.b_redo, std="SP_ArrowForward")
        self.b_redo.setToolTip(keys_text("Ctrl+Y"))
        self.b_redo.clicked.connect(self.redo)
        b_reset = QPushButton("  Reset all")
        themed(b_reset, std="SP_DialogResetButton")
        b_reset.clicked.connect(self.reset_all)
        b_export = QPushButton("  Export a copy…")
        themed(b_export, std="SP_DialogSaveButton")
        b_export.clicked.connect(self.export_one)
        b_ok = QPushButton("OK")
        themed(b_ok, std="SP_DialogOkButton")
        b_ok.setDefault(True)
        b_ok.clicked.connect(self.accept)
        b_cancel = QPushButton("Cancel")
        themed(b_cancel, std="SP_DialogCancelButton")
        b_cancel.clicked.connect(self.reject)
        self.lienzo = QSplitter(Qt.Orientation.Horizontal)
        if incrustado:
            # en la vista previa no hay OK ni Cancel: lo hecho se guarda solo
            g_undo, _ = grupo(self.b_undo, self.b_redo)
            pieza(None, "undo", "Undo / Redo", g_undo)
            pieza(None, "reset", "Reset all", b_reset)
            pieza(None, "export", "Export a copy", b_export)
            b_win = QPushButton("  Own window")
            themed(b_win, std="SP_TitleBarMaxButton")
            b_win.setToolTip("Edit this image in a window of its own (another screen, iPad)")
            b_win.clicked.connect(self.pop_out.emit)
            pieza(None, "own_window", "Own window", b_win)
            b_ok.deleteLater()
            b_cancel.deleteLater()
            pieza(None, "layers", "Layers", self._build_layers_panel())
            self._build_zones(zonas, anchos)
            lay = QVBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(self.lienzo, 1)
        else:
            final = WrapRow([self.b_undo, self.b_redo, 12, b_reset, b_export],
                            [b_cancel, b_ok])
            self.lienzo.addWidget(self.view)
            self.lienzo.addWidget(self._build_layers_panel())
            self.lienzo.setStretchFactor(0, 1)
            self.lienzo.setCollapsible(0, False)
            self.lienzo.setCollapsible(1, True)      # en una ventana estrecha, capas fuera
            self.lienzo.setSizes([800, 210])
            lay = QVBoxLayout(self)
            lay.addWidget(self.lienzo, 1)
            lay.addLayout(geo)
            lay.addLayout(dibujo)
            lay.addLayout(ajustes)
            lay.addLayout(color)
            lay.addLayout(tam)
            lay.addLayout(zoom)
            lay.addWidget(final)

        SK.bind(self, "fit", self.fit)
        for tecla, que, delta in (("[", "size", -1), ("]", "size", 1),
                                  ("{", "hard", -1), ("}", "hard", 1)):
            QShortcut(QKeySequence(tecla), self, lambda q=que, d=delta: self.nudge(q, d))
        QShortcut(QKeySequence("Ctrl+]"), self, lambda: self.restack(1))
        QShortcut(QKeySequence("Ctrl+["), self, lambda: self.restack(-1))
        HoldKey("before", self, self.set_before)
        QShortcut(QKeySequence.StandardKey.Undo, self, self.undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, self.redo)
        extra_redo_shortcut(self, self.redo)
        QShortcut(QKeySequence.StandardKey.ZoomIn, self, lambda: self.zoom_by(1.2))
        QShortcut(QKeySequence.StandardKey.ZoomOut, self, lambda: self.zoom_by(1 / 1.2))
        self.view.zoomed.connect(self.zoom_by)

        self.set_color(QColor(DRAW_COLORS[0][1]))
        self.load_source()
        self.sld_bright.setValue(self.edit["bright"])
        self.sld_contrast.setValue(self.edit["contrast"])
        self.chk_gray.setChecked(self.edit["gray"])
        for clave, sld in self.sld_color.items():
            sld.setValue(self.edit[clave])
            sld.sliderPressed.connect(lambda c=clave: self.push(c))
            sld.valueChanged.connect(self.on_adjust)
        self.sld_bright.sliderPressed.connect(lambda: self.push("brightness"))
        self.sld_contrast.sliderPressed.connect(lambda: self.push("contrast"))
        self.sld_bright.valueChanged.connect(self.on_adjust)
        self.sld_contrast.valueChanged.connect(self.on_adjust)
        self.chk_gray.toggled.connect(self.on_gray)
        self.spin_w.valueChanged.connect(lambda v: self.on_spin(v, self.spin_h, True))
        self.spin_h.valueChanged.connect(lambda v: self.on_spin(v, self.spin_w, False))
        # un gesto de girar (arrastrar, rueda, flechas) es un solo paso de
        # deshacer, y la rejilla se va un rato despues de soltar
        self._angle_timer = QTimer(self)
        self._angle_timer.setSingleShot(True)
        self._angle_timer.setInterval(900)
        self._angle_timer.timeout.connect(self._end_angle_gesture)
        self._sync_angle_widgets(edit_angle(self.edit))
        self.sld_angle.valueChanged.connect(lambda v: self.set_angle(v / 10.0))
        self.sld_angle.sliderPressed.connect(lambda: self._show_grid(True))
        self.sld_angle.sliderReleased.connect(self._angle_timer.start)
        self.spin_angle.valueChanged.connect(self.set_angle)
        self.b_angle0.clicked.connect(lambda: self.set_angle(0.0))
        self.render_preview()
        self.update_undo_buttons()

    # --- carga -------------------------------------------------------------
    def load_source(self):
        """Copia reducida al instante; la completa llega despues, por detras.

        Asi el editor abre sin espera y, en cuanto esta el original entero,
        lo que se ve pasa a ser nitido aunque amplies mucho.
        """
        reader = QImageReader(self.path)
        reader.setAutoTransform(True)
        full = reader.size()
        self.full_size = (full.width(), full.height()) if full.isValid() else (0, 0)
        self.scale = 1.0
        if full.isValid() and max(full.width(), full.height()) > EDIT_PREVIEW_MAX:
            menor = full.scaled(QSize(EDIT_PREVIEW_MAX, EDIT_PREVIEW_MAX),
                                Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(menor)
            self.scale = menor.width() / full.width()
        self.src = reader.read()
        if not self.full_size[0]:
            self.full_size = (self.src.width(), self.src.height())
        if self.scale < 1.0:
            self._pool.start(FullSourceTask(self.path, self._signals))

    @Slot(QImage, float)
    def on_source_ready(self, img: QImage, escala: float):
        self.src_full = img
        self.full_scale = escala
        self.schedule_full_render()

    def schedule_full_render(self):
        if self.src_full is not None and self.scale < 1.0:
            self._full_timer.start()

    def render_full(self):
        if self.src_full is None:
            return
        self._pool.start(FullRenderTask(self._render_token, self.src_full,
                                        self.view_edit(), self.full_scale,
                                        self._signals))

    @Slot(int, QImage)
    def on_rendered(self, token: int, img: QImage):
        if token != self._render_token or img.isNull():
            return                      # la receta cambio mientras se renderizaba
        self.set_pixmap(img, mantener_vista=True)
        self.lbl_info.setText(self.info_text())

    def set_pixmap(self, img: QImage, mantener_vista: bool = False):
        """Cambia la imagen mostrada sin que salte el zoom ni el encuadre."""
        antes_pct = self.zoom_pct() if mantener_vista else None
        centro = None
        vieja = self.item.pixmap()
        if mantener_vista and not vieja.isNull():
            p = self.view.mapToScene(self.view.viewport().rect().center())
            centro = (p.x() / vieja.width(), p.y() / vieja.height())

        self.item.setPixmap(QPixmap.fromImage(img))
        self.sync_scene_rect()
        if self._mirror is not None:
            self._mirror.refit()
        ancho_final = edited_size(self.view_edit(), *self.full_size)[0] or 1
        self.render_scale = (img.width() or 1) / ancho_final

        if antes_pct is not None:
            self.set_zoom(antes_pct)
            self.show_zoom()
            if centro:
                self.view.centerOn(centro[0] * img.width(), centro[1] * img.height())

    def info_text(self) -> str:
        w, h = edited_size(self.edit, *self.full_size)
        pm = self.item.pixmap()
        completa = pm.width() >= w - 1
        aviso = "" if completa else "   ·   sharpening\u2026 (%d x %d)" % (pm.width(),
                                                                     pm.height())
        return "%d x %d  (original %d x %d)%s" % (w, h, self.full_size[0],
                                                  self.full_size[1], aviso)

    # --- deshacer y rehacer ------------------------------------------------
    def push(self, descripcion: str):
        self._undo.append((descripcion, dict(self.edit)))
        del self._undo[:-UNDO_LIMIT]
        self._redo.clear()
        self.update_undo_buttons()

    def undo(self):
        if not self._undo:
            return
        desc, receta = self._undo.pop()
        self._redo.append((desc, dict(self.edit)))
        self._swap_edit(receta)

    def redo(self):
        if not self._redo:
            return
        desc, receta = self._redo.pop()
        self._undo.append((desc, dict(self.edit)))
        self._swap_edit(receta)

    def _swap_edit(self, receta: dict):
        """Pone otra receta (deshacer, rehacer) sin mover el zoom ni el encuadre,
        salvo que cambie el tamano de lo que se ve (un recorte, un giro)."""
        antes = edited_size(self.view_edit(), *self.full_size)
        self.edit = receta
        self.sync_widgets()
        self.render_preview(reajustar=edited_size(self.view_edit(), *self.full_size) != antes)
        self.update_undo_buttons()

    def update_undo_buttons(self):
        self.b_undo.setEnabled(bool(self._undo))
        self.b_redo.setEnabled(bool(self._redo))

    def sync_widgets(self):
        """Pone los controles al dia sin volver a disparar el render."""
        for wgt, val in ((self.sld_bright, self.edit["bright"]),
                         (self.sld_contrast, self.edit["contrast"]),
                         *((sld, self.edit[c]) for c, sld in self.sld_color.items())):
            wgt.blockSignals(True)
            wgt.setValue(val)
            wgt.blockSignals(False)
        self.chk_gray.blockSignals(True)
        self.chk_gray.setChecked(self.edit["gray"])
        self.chk_gray.blockSignals(False)
        self._sync_angle_widgets(edit_angle(self.edit))
        self.cmb_pad.setCurrentIndex(max(0, self.cmb_pad.findData(self.edit.get("pad"))))
        self._angle_gesture = False         # tras deshacer, girar es un paso nuevo

    # --- zoom --------------------------------------------------------------
    def zoom_pct(self) -> float:
        """Aumento real: 100 % es un pixel de la imagen final en pantalla.

        Se mide sobre lo que hay puesto ahora mismo (copia reducida o ya la
        completa), asi el numero no cambia al llegar la nitida.
        """
        return self.view.transform().m11() * (self.render_scale or 1.0) * 100

    def zoom_by(self, factor: float):
        # se parte del valor del deslizador, no de la transformacion: si esta
        # aun no es valida (ventana sin dibujar), la rueda se quedaba muerta
        self.sld_zoom.setValue(int(round(
            max(ZOOM_MIN, min(ZOOM_MAX, self.sld_zoom.value() * factor)))))

    def on_zoom_slider(self, pct: int):
        self._auto_fit = False              # a partir de aqui manda el usuario
        self.set_zoom(pct)

    def set_zoom(self, pct: float):
        k = (pct / 100.0) / (self.render_scale or 1.0)
        self.view.resetTransform()
        self.view.scale(k, k)
        self.lbl_zoom.setText("%d %%" % round(pct))

    def show_zoom(self):
        """Refleja en el deslizador el zoom que haya puesto el ajuste."""
        pct = int(round(max(ZOOM_MIN, min(ZOOM_MAX, self.zoom_pct()))))
        self.sld_zoom.blockSignals(True)
        self.sld_zoom.setValue(pct)
        self.sld_zoom.blockSignals(False)
        self.lbl_zoom.setText("%d %%" % pct)

    # --- acciones ----------------------------------------------------------
    def rotate(self, d: int):
        self.push("rotate")
        self.edit["rot"] = (self.edit["rot"] + d) % 360
        self.render_preview()

    def flip(self, key: str):
        self.push("flip")
        self.edit[key] = not self.edit[key]
        self.render_preview()

    def set_angle(self, grados: float):
        """Giro libre. El recorte y los dibujos siguen a la imagen."""
        grados = round(max(-180.0, min(180.0, float(grados))), 1)
        viejo = edit_angle(self.edit)
        self._sync_angle_widgets(grados)
        if abs(grados - viejo) < 1e-6:
            return
        if not self._angle_gesture:
            self.push("rotate by angle")
            self._angle_gesture = True
        self._show_grid(True)
        if not self.sld_angle.isSliderDown():
            self._angle_timer.start()
        crop = self.edit.get("crop")
        if crop:
            self.edit["crop"] = self._crop_after_angle(crop, viejo, grados)
        else:
            # el tamano de salida era para el lienzo de antes, que ya no mide igual
            self.edit["resize"] = None
        self.edit["angle"] = grados
        # sin reencuadrar: al enderezar interesa que la imagen no cambie de escala
        self.render_preview(reajustar=False)

    def _crop_after_angle(self, crop: list, viejo: float, nuevo: float) -> list:
        """El mismo encuadre, centrado en el mismo punto de la imagen.

        El recorte vive en el lienzo girado; al cambiar el angulo, su centro
        se lleva al original y de vuelta con el giro nuevo.
        """
        w0, h0 = self.full_size
        x, y, cw, ch = crop
        ida, ok = angle_transform(w0, h0, viejo).inverted()
        if not ok:
            return crop
        centro = angle_transform(w0, h0, nuevo).map(
            ida.map(QPointF(x + cw / 2, y + ch / 2)))
        W, H = rotated_size(w0, h0, nuevo) if nuevo else (w0, h0)
        nx = int(round(centro.x() - cw / 2))
        ny = int(round(centro.y() - ch / 2))
        Wv, Hv = rotated_size(w0, h0, viejo) if viejo else (w0, h0)
        if x >= 0 and y >= 0 and x + cw <= Wv and y + ch <= Hv:
            # un encuadre dentro de la imagen no debe salirse al girar; uno
            # ampliado a proposito, si
            nx = max(0, min(nx, W - cw))
            ny = max(0, min(ny, H - ch))
        return [nx, ny, cw, ch]

    def _sync_angle_widgets(self, grados: float):
        for wgt, val in ((self.sld_angle, int(round(grados * 10))),
                         (self.spin_angle, grados)):
            wgt.blockSignals(True)
            wgt.setValue(val)
            wgt.blockSignals(False)
        self.b_angle0.setEnabled(abs(grados) > 1e-6)

    def _show_grid(self, visible: bool):
        if self.view.show_grid != visible:
            self.view.show_grid = visible
            self.view.viewport().update()

    def _end_angle_gesture(self):
        self._angle_gesture = False
        if not self.sld_angle.isSliderDown():
            self._show_grid(False)

    def on_crop(self, rect):
        vista = self.item.mapFromScene(rect).boundingRect()
        w, h = self.item.pixmap().width(), self.item.pixmap().height()
        # el rectangulo puede salirse de la imagen hasta el borde de la escena:
        # lo que sobre es lienzo nuevo
        mx, my = w * CROP_MARGIN, h * CROP_MARGIN
        x0 = max(-mx, min(vista.x(), w + mx))
        y0 = max(-my, min(vista.y(), h + my))
        x1 = max(-mx, min(vista.x() + vista.width(), w + mx))
        y1 = max(-my, min(vista.y() + vista.height(), h + my))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        if x1 <= 0 or y1 <= 0 or x0 >= w or y0 >= h:
            return                          # un encuadre sin nada de la imagen
        self.push("crop")
        # el rectangulo se dibuja sobre lo que hay en pantalla, que puede ser
        # la copia reducida o la completa: se lleva a la escala de la salida
        k = 1 / (self.render_scale or 1.0)
        self.edit["crop"] = display_to_source_rect(
            [x0 * k, y0 * k, (x1 - x0) * k, (y1 - y0) * k],
            self.edit, *self.full_size)
        # el tamano de salida que hubiera era para el encuadre anterior
        self.edit["resize"] = None
        self.set_tool(None)
        self.render_preview()

    def on_pad(self, _i=None):
        self.push("margin colour")
        self.edit["pad"] = self.cmb_pad.currentData()
        self.render_preview(reajustar=False)

    # --- dibujar -----------------------------------------------------------
    def set_tool(self, tool: str | None):
        antes = self.view.tool
        self.view.set_tool(tool)
        if tool != "seleccionar" and getattr(self, "sel", None) is not None:
            self.sel = None                     # dibujando ya no hay trazo elegido
            self._sync_layer_controls()
        b = self._tool_buttons.get(tool)     # tambien al volver solo a "Mover"
        if b is not None and not b.isChecked():
            b.setChecked(True)
        if (tool == "recortar") != (antes == "recortar"):
            self.sync_scene_rect()
            if tool == "recortar":
                self.view.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
                self.show_zoom()
                self._auto_fit = False
            else:
                self.fit()

    def sync_scene_rect(self):
        """Con el recorte activo la escena es mas ancha que la imagen: asi el
        rectangulo se puede sacar de ella y el lienzo crece."""
        area = self.item.boundingRect()
        if self.view.tool == "recortar" and not area.isEmpty():
            mx, my = area.width() * CROP_MARGIN, area.height() * CROP_MARGIN
            self.view.frame_rect = QRectF(area)
            self.scene.setSceneRect(area.adjusted(-mx, -my, mx, my))
        else:
            self.view.frame_rect = None
            self.scene.setSceneRect(area)

    _recientes: list = []                   # colores usados, el ultimo primero (todos los editores)

    def _menu_colores(self) -> QMenu:
        """La paleta que se abre desde el cuadro de color: los colores de
        siempre, los ultimos que usaste y 'More colours...'."""
        menu = QMenu(self.b_color)
        cont = QWidget()
        lay = QVBoxLayout(cont)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        self._rejilla = QGridLayout()
        self._rejilla.setSpacing(2)
        lay.addLayout(self._rejilla)
        lay.addWidget(QLabel("Recent"))
        self._rejilla_rec = QGridLayout()
        self._rejilla_rec.setSpacing(2)
        lay.addLayout(self._rejilla_rec)
        mas = QPushButton("More colours...")
        mas.clicked.connect(lambda: (menu.close(), QTimer.singleShot(0, self.pick_color)))
        lay.addWidget(mas)
        for i, (nombre, hexa) in enumerate(DRAW_COLORS):
            self._rejilla.addWidget(self._boton_color(hexa, nombre, menu), i // 5, i % 5)
        self._menu_col = menu
        self._cont_recientes = lay
        self._pintar_recientes()
        accion = QWidgetAction(menu)
        accion.setDefaultWidget(cont)
        menu.addAction(accion)
        return menu

    def _boton_color(self, hexa: str, nombre: str, menu: QMenu) -> QToolButton:
        b = QToolButton()
        b.setIcon(swatch_icon(hexa, 26))
        b.setIconSize(QSize(26, 26))
        b.setAutoRaise(True)
        b.setToolTip("%s  %s" % (nombre, hexa))
        b.clicked.connect(lambda _c, h=hexa: (menu.close(), self.on_color(QColor(h))))
        return b

    def _pintar_recientes(self):
        g = self._rejilla_rec
        while g.count():
            w = g.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        for i, hexa in enumerate(EditorDialog._recientes[:10]):
            g.addWidget(self._boton_color(hexa, "Recent", self._menu_col), i // 5, i % 5)

    def set_color(self, c: QColor):
        self.view.color = c
        self.b_color.setIcon(swatch_icon(c.name(), 30))
        self.b_color.setToolTip("Drawing colour %s: click to choose another" % c.name())
        self.view.refrescar_aro()

    def _recordar_color(self, c: QColor):
        hexa = c.name().lower()
        if hexa in [h.lower() for _n, h in DRAW_COLORS]:
            return
        rec = EditorDialog._recientes
        if hexa in rec:
            rec.remove(hexa)
        rec.insert(0, hexa)
        del rec[10:]
        self._pintar_recientes()

    def pick_color(self):
        c = QColorDialog.getColor(self.view.color, self, "Drawing colour")
        if c.isValid():
            self.on_color(c)

    def set_width(self, v: int):
        self.view.width = v
        self.view.refrescar_aro()

    def _set_hardness(self, v: int):
        self.view.hardness = v
        self.view.refrescar_aro()

    def _set_smooth(self, v: int):
        self.view.smooth = int(v)
        if EditorDialog.smooth != int(v):
            EditorDialog.smooth = int(v)
            if EditorDialog.on_smooth_changed is not None:
                try:
                    EditorDialog.on_smooth_changed()
                except RuntimeError:            # la ventana que lo guardaba ya no esta
                    EditorDialog.on_smooth_changed = None

    def nudge(self, que: str, delta: int):
        """Teclas [ ] (tamano) y { } (dureza), como en Photoshop. El tamano
        sube a saltos proporcionales: de 3 en 3 pequeno, de 20 en 20 grande."""
        if que == "size":
            v = self.sld_width.value()
            paso = max(1, int(round(v * 0.1)))
            self.sld_width.setValue(v + delta * paso)
        else:
            self.sld_tool_hard.setValue(self.sld_tool_hard.value() + delta * 10)

    # --- capas (contenedores de trazos) -------------------------------------
    #
    # self.edit["capas"]: de abajo arriba, {id, nombre, oculto?, opacidad?}.
    # Cada dibujo lleva "capa". Lo que dibujas va a la capa activa; la lista
    # admite varias elegidas a la vez (ocultar, opacidad, subir, fusionar,
    # borrar). self.sel es un TRAZO concreto (el que elige Select and move).
    def capas(self) -> list:
        return [dict(c) for c in self.edit.get("capas") or []]

    def capa(self, cid):
        for c in self.edit.get("capas") or []:
            if c.get("id") == cid:
                return c
        return None

    def selected_layer_ids(self) -> list:
        """Las capas elegidas en la lista, de abajo arriba."""
        elegidas = {it.data(LAYER_ROLE) for it in self.layers.selectedItems()}
        return [c["id"] for c in self.edit.get("capas") or [] if c["id"] in elegidas]

    def active_layer(self, o_la_de_arriba: bool = False):
        """La capa en la que se dibuja: la actual de la lista. Sin ninguna
        elegida, None (se dibuja en una nueva) o, si se pide, la de arriba."""
        it = self.layers.currentItem()
        if it is not None and it.isSelected() and self.capa(it.data(LAYER_ROLE)):
            return it.data(LAYER_ROLE)
        sel = self.selected_layer_ids()
        if sel:
            return sel[-1]
        capas = self.edit.get("capas") or []
        return capas[-1]["id"] if capas and o_la_de_arriba else None

    def _next_name(self, base: str = "Layer") -> str:
        usados = {c.get("nombre") for c in self.edit.get("capas") or []}
        n = 1
        while "%s %d" % (base, n) in usados:
            n += 1
        return "%s %d" % (base, n)

    def _commit(self, formas=None, capas=None, descripcion=None, elegir=None):
        """Cambia trazos y/o capas (listas nuevas: el deshacer guarda las viejas)."""
        if descripcion:
            self.push(descripcion)
        if formas is not None:
            self.edit["draw"] = formas
        if capas is not None:
            self.edit["capas"] = capas
        if elegir is not None:
            self._pending_select = list(elegir)
        self.render_preview(reajustar=False)

    def new_layer(self, nombre: str | None = None, contenido=None, descripcion="add a layer"):
        """Una capa nueva encima de la activa (o arriba del todo), y elegida."""
        capa = {"id": new_layer_id(), "nombre": nombre or self._next_name()}
        capas = self.capas()
        activa = self.active_layer()
        pos = next((i + 1 for i, c in enumerate(capas) if c["id"] == activa), len(capas))
        if contenido is not None:               # las capas especiales van arriba del todo
            pos = len(capas)
        capas.insert(pos, capa)
        formas = self.formas() + [dict(f, capa=capa["id"]) for f in contenido or []]
        self.sel = None
        self._commit(formas, capas, descripcion, elegir=[capa["id"]])
        return capa["id"]

    def add_guide(self, regla: str, giro: int = 0):
        """Una guia de composicion, en su propia capa, del color y grosor elegidos."""
        guia = {"tipo": "guia", "regla": regla, "giro": int(giro),
                "color": self.view.color.name(), "grosor": min(12, self.sld_width.value()),
                "alpha": 255, "puntos": []}
        op = self.sld_tool_op.value()
        if op < 100:
            guia["opacidad"] = op
        self.new_layer(GUIDE_NAMES.get(regla, "Guide"), [guia], "add a composition guide")

    def add_colour_layer(self):
        """Una capa de color sobre todo, transparente, para dibujar encima."""
        op = self.sld_tool_op.value()
        capa = {"tipo": "solido", "color": self.view.color.name(), "alpha": 255,
                "opacidad": op if op < 100 else 50, "puntos": []}
        self.new_layer(self._next_name("Colour layer"), [capa], "add a colour layer")

    def to_source(self, forma: dict) -> dict:
        """Pasa la forma de lo que se ve a coordenadas del archivo original."""
        t = source_to_display_transform(self.edit, *self.full_size)
        inv, ok = t.inverted()
        if not ok:
            return forma
        k = 1.0 / (self.render_scale or 1.0)
        puntos = []
        for x, y in forma["puntos"]:
            p = inv.map(QPointF(x * k, y * k))
            # una decima de pixel del original sobra, y el raton repite el mismo
            # punto muchas veces: con 17 decimales y repetidos, los trazos eran
            # el 90 % de biblioteca.json y lo que hacia lento guardar y deshacer
            q = [round(p.x(), 1), round(p.y(), 1)]
            if not puntos or q != puntos[-1]:
                puntos.append(q)
        if len(puntos) == 1 and len(forma["puntos"]) > 1:
            puntos.append(list(puntos[0]))     # un clic sin mover sigue siendo un punto
        estira = math.sqrt(abs(inv.determinant())) or 1.0
        return dict(forma, puntos=puntos,
                    grosor=max(0.1, forma.get("grosor", 4) * k * estira))

    @Slot(object)
    def on_drawn(self, forma: dict):
        """Lo que se acaba de dibujar va a la capa activa (si no hay, se crea)."""
        if forma["tipo"] == "texto":
            txt, ok = QInputDialog.getText(self, "Text", "What do you want to write?")
            if not ok or not txt.strip():
                return
            forma = dict(forma, texto=txt.strip())
        self.push("erase" if forma["tipo"] == "borrar" else "draw")
        capas = self.capas()
        activa = self.active_layer(o_la_de_arriba=forma["tipo"] == "borrar")
        dentro = [f for f in self.formas() if f.get("capa") == activa]
        if activa is not None and forma["tipo"] != "borrar" and dentro and \
                all(f.get("tipo") in ("solido", "guia") for f in dentro):
            # sobre una capa de color o una guia se dibuja en una capa nueva encima
            nueva = {"id": new_layer_id(), "nombre": self._next_name()}
            capas.insert(next(i + 1 for i, c in enumerate(capas) if c["id"] == activa), nueva)
            activa = nueva["id"]
        if activa is None:
            if forma["tipo"] == "borrar":       # una goma sin nada que borrar
                self._undo.pop()
                self.update_undo_buttons()
                return
            activa = new_layer_id()
            capas.append({"id": activa, "nombre": self._next_name()})
        formas = self.formas() + [dict(self.to_source(forma), capa=activa)]
        self._commit(formas, capas, elegir=[activa])

    @Slot(object)
    def on_erase(self, punto):
        """Remove stroke: quita el trazo visible de mas arriba bajo el puntero."""
        i = self.shape_at(punto)
        if i is None:
            return
        self.push("remove a stroke")
        self._remove_shape(i)

    def _build_layers_panel(self) -> QWidget:
        der = QWidget()
        der.setObjectName("capas")              # ya es vertical: las zonas no lo giran
        ld = QVBoxLayout(der)
        ld.setContentsMargins(6, 0, 0, 0)
        ld.setSpacing(4)
        cab = QHBoxLayout()
        et = QLabel("LAYERS")
        themed(et, css="color:%(dim)s; font-size:11px; font-weight:600;")
        et.setToolTip("Top of the list = in front. What you draw goes into the selected layer.")
        cab.addWidget(et)
        cab.addStretch(1)
        self.b_new_layer = QToolButton()
        self.b_new_layer.setText("+")
        self.b_new_layer.setAutoRaise(True)
        self.b_new_layer.setToolTip("New layer (%s): what you draw next goes into it"
                                    % keys_text("Ctrl+Shift+N"))
        self.b_new_layer.clicked.connect(lambda: self.new_layer())
        cab.addWidget(self.b_new_layer)
        ld.addLayout(cab)
        self.layers = LayerList()
        self.layers.setToolTip("What you draw goes into the selected layer. Cmd/Shift-click to "
                               "select several. Drag to reorder; click the eye to hide (hidden "
                               "layers are left out of exports and PDFs); double-click to rename.")
        self.layers.itemSelectionChanged.connect(self._on_layer_selected)
        self.layers.eye_clicked.connect(self.toggle_visibility)
        self.layers.itemDoubleClicked.connect(lambda it: self.rename_layer(it.data(LAYER_ROLE)))
        self.layers.reordered.connect(self._on_layers_reordered)
        self.layers.delete_pressed.connect(self.delete_layers)
        ld.addWidget(self.layers, 1)
        self.lbl_no_layers = QLabel("No layers yet. The first thing you draw creates one; "
                                    "+ adds more.")
        self.lbl_no_layers.setWordWrap(True)
        themed(self.lbl_no_layers, css="color:%(dim)s;")
        ld.addWidget(self.lbl_no_layers)
        ld.addStretch(0)
        fila_op = QHBoxLayout()
        fila_op.setSpacing(6)
        self.lbl_op_title = QLabel("Opacity")
        fila_op.addWidget(self.lbl_op_title)
        self.sld_opacity = QSlider(Qt.Orientation.Horizontal)
        self.sld_opacity.setRange(0, 100)
        self.sld_opacity.setSingleStep(5)
        self.sld_opacity.setPageStep(10)
        self.sld_opacity.setValue(100)
        self.sld_opacity.setToolTip("Opacity of the selected layers (it shows in exports too)")
        self.sld_opacity.sliderPressed.connect(lambda: self._drag_start("op"))
        self.sld_opacity.valueChanged.connect(self._on_opacity)
        self.sld_opacity.sliderReleased.connect(lambda: self._drag_end("op", "layer opacity"))
        fila_op.addWidget(self.sld_opacity, 1)
        self.lbl_opacity = QLabel("100 %")
        self.lbl_opacity.setMinimumWidth(42)
        self.lbl_opacity.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        fila_op.addWidget(self.lbl_opacity)
        ld.addLayout(fila_op)
        fila_du = QHBoxLayout()
        fila_du.setSpacing(6)
        self.lbl_hard_title = QLabel("Hardness")
        fila_du.addWidget(self.lbl_hard_title)
        self.sld_hard = QSlider(Qt.Orientation.Horizontal)
        self.sld_hard.setRange(0, 100)
        self.sld_hard.setSingleStep(5)
        self.sld_hard.setPageStep(10)
        self.sld_hard.setValue(100)
        self.sld_hard.setToolTip("Edge of every stroke in the selected layers: 100 = sharp, "
                                 "lower = softer")
        self.sld_hard.sliderPressed.connect(lambda: self._drag_start("hard"))
        self.sld_hard.valueChanged.connect(self._on_hard)
        self.sld_hard.sliderReleased.connect(lambda: self._drag_end("hard", "layer hardness"))
        fila_du.addWidget(self.sld_hard, 1)
        self.lbl_hard = QLabel("100")
        self.lbl_hard.setMinimumWidth(42)
        self.lbl_hard.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        fila_du.addWidget(self.lbl_hard)
        ld.addLayout(fila_du)
        self._drag = {}
        botones = QHBoxLayout()
        botones.setSpacing(2)
        self.b_raise = QToolButton()
        self.b_lower = QToolButton()
        self.b_merge = QToolButton()
        self.b_recolour = QToolButton()
        self.b_del_layer = QToolButton()
        for b, icono, tip, fn in (
                (self.b_raise, "raise", "Bring forward (%s)" % keys_text("Ctrl+]"),
                 lambda: self.restack(1)),
                (self.b_lower, "lower", "Send backward (%s)" % keys_text("Ctrl+["),
                 lambda: self.restack(-1)),
                (self.b_merge, "merge", "Merge the selected layers into one (%s)"
                 % keys_text("Ctrl+E"), self.merge_layers),
                (self.b_recolour, "fill", "Paint everything in the selected layers with the "
                 "chosen colour (a colour layer, a guide or strokes)", self.recolour_layers),
                (self.b_del_layer, "trash", "Delete the selected layers (Delete)",
                 self.delete_layers)):
            themed(b, icon=icono)
            b.setIconSize(QSize(20, 20))
            b.setAutoRaise(True)
            b.setToolTip(tip)
            b.clicked.connect(fn)
        botones.addWidget(self.b_raise)
        botones.addWidget(self.b_lower)
        botones.addWidget(self.b_merge)
        botones.addWidget(self.b_recolour)
        botones.addStretch(1)
        botones.addWidget(self.b_del_layer)
        ld.addLayout(botones)
        der.setMinimumWidth(150)
        QShortcut(QKeySequence("Ctrl+Shift+N"), self, lambda: self.new_layer())
        QShortcut(QKeySequence("Ctrl+E"), self, self.merge_layers)
        return der

    def formas(self) -> list:
        return list(self.edit.get("draw") or [])

    def screen_transform(self) -> QTransform:
        """De las coordenadas del original a los pixeles de lo que se ve."""
        k = self.render_scale or 1.0
        return (source_to_display_transform(self.edit, *self.full_size)
                * QTransform.fromScale(k, k))

    def _hidden_layers(self) -> set:
        return {c["id"] for c in self.edit.get("capas") or [] if c.get("oculto")}

    def shape_at(self, punto, interior: bool = False):
        """El indice del trazo visible de mas arriba bajo el punto, o None.

        interior=True vale tambien el hueco de rectangulos y elipses: es lo
        comodo para elegirlos, pero Remove stroke solo quita si tocas el trazo.
        Las gomas, las capas de color y las guias no se pinchan."""
        formas = self.formas()
        if not formas:
            return None
        ocultas = self._hidden_layers()
        orden = {c["id"]: n for n, c in enumerate(self.edit.get("capas") or [])}
        T = self.screen_transform()
        estira = math.sqrt(abs(T.determinant())) or 1.0
        tol = max(5.0, 6.0 / max(self.view.transform().m11(), 1e-6))
        # de la capa de arriba a la de abajo, y dentro, del ultimo al primero
        candidatos = sorted(range(len(formas)), reverse=True,
                            key=lambda i: (orden.get(formas[i].get("capa"), -1), i))
        for i in candidatos:
            f = formas[i]
            if f.get("oculto") or not f.get("puntos") or f.get("capa") in ocultas \
                    or f.get("tipo") == "borrar":
                continue
            tipo = f.get("tipo")
            if tipo in ("texto", "difuminar"):
                zona = QPainterPath()
                zona.addRect(shape_box(f) if tipo == "texto"
                             else shape_path(f).boundingRect())
                toca = T.map(zona).contains(punto)
            elif interior and tipo in ("rect", "elipse") and \
                    T.map(shape_path(f)).contains(punto):
                toca = True
            else:
                stroker = QPainterPathStroker()
                stroker.setWidth(max(10.0, f.get("grosor", 4) * estira + 2 * tol))
                toca = stroker.createStroke(T.map(shape_path(f))).contains(punto)
            if toca:
                return i
        return None

    def select_layers(self, ids: list, actual=None):
        """Elige esas capas en la lista (la actual, la ultima)."""
        ids = [i for i in ids if self.capa(i)]
        self.layers.blockSignals(True)
        self.layers.clearSelection()
        actual = actual if actual in ids else (ids[-1] if ids else None)
        for fila in range(self.layers.count()):
            it = self.layers.item(fila)
            if it.data(LAYER_ROLE) in ids:
                it.setSelected(True)
            if it.data(LAYER_ROLE) == actual:
                self.layers.setCurrentItem(it, QItemSelectionModel.SelectionFlag.Select)
                self.layers.scrollToItem(it)
        self.layers.blockSignals(False)
        self._sync_layer_controls()

    def select_shape(self, i):
        """Elige un trazo (y su capa)."""
        formas = self.formas()
        self.sel = i if i is not None and 0 <= i < len(formas) else None
        if self.sel is not None and formas[self.sel].get("capa"):
            self.select_layers([formas[self.sel]["capa"]])
        else:
            self._sync_layer_controls()

    def selected_shape(self):
        formas = self.formas()
        return formas[self.sel] if self.sel is not None and self.sel < len(formas) else None

    def _strokes_in(self, ids) -> list:
        """Indices de los trazos de esas capas a los que se les puede ablandar el borde."""
        ids = set(ids)
        return [i for i, f in enumerate(self.formas()) if f.get("capa") in ids
                and f.get("tipo") not in ("solido", "difuminar", "guia")]

    def _sync_layer_controls(self):
        sel = self.selected_layer_ids()
        hay = bool(sel)
        op = layer_opacity(self.capa(sel[-1])) if hay else 100
        self.sld_opacity.blockSignals(True)
        self.sld_opacity.setValue(op)
        self.sld_opacity.blockSignals(False)
        self.lbl_opacity.setText("%d %%" % op)
        trazos = self._strokes_in(sel)
        formas = self.formas()
        du = shape_hardness(formas[trazos[-1]]) if trazos else 100
        self.sld_hard.blockSignals(True)
        self.sld_hard.setValue(du)
        self.sld_hard.blockSignals(False)
        self.lbl_hard.setText("%d" % du)
        for w in (self.sld_opacity, self.lbl_op_title, self.lbl_opacity, self.b_del_layer):
            w.setEnabled(hay)
        for w in (self.sld_hard, self.lbl_hard_title, self.lbl_hard):
            w.setEnabled(bool(trazos))
        ids = [c["id"] for c in self.edit.get("capas") or []]
        self.b_raise.setEnabled(hay and ids[-1] not in sel)
        self.b_lower.setEnabled(hay and ids[0] not in sel)
        self.b_merge.setEnabled(len(sel) > 1)
        self.b_recolour.setEnabled(hay)
        self._update_sel_overlay()

    def _update_sel_overlay(self):
        """Un recuadro discontinuo alrededor del trazo elegido con Select and move."""
        f = self.selected_shape()
        if f is None or self._before or f.get("oculto") or not f.get("puntos") \
                or f.get("capa") in self._hidden_layers():
            self.sel_item.hide()
            return
        caja = QPainterPath()
        caja.addRect(shape_box(f).adjusted(-3, -3, 3, 3))
        self.sel_item.setPath(self.screen_transform().map(caja))
        self.sel_item.show()

    def _layer_label(self, capa: dict, fs: list) -> str:
        op = layer_opacity(capa)
        n = len([f for f in fs if f.get("tipo") != "borrar"])
        extra = ("  ·  %d %%" % op if op < 100 else "")
        if n > 1:
            extra += "  ·  %d" % n
        return (capa.get("nombre") or "Layer") + extra

    def _rebuild_layers(self):
        formas = self.formas()
        if self.sel is not None and self.sel >= len(formas):
            self.sel = None
        antes = getattr(self, "_pending_select", None)
        self._pending_select = None
        if antes is None:
            antes = self.selected_layer_ids()
            actual = self.layers.currentItem().data(LAYER_ROLE) \
                if self.layers.currentItem() is not None else None
        else:
            actual = antes[-1] if antes else None
        grupos = layer_groups(formas, self.edit.get("capas"))
        self.layers.blockSignals(True)
        self.layers.clear()
        for capa, fs in reversed(grupos):               # arriba de la lista = encima
            if capa.get("id") is None:
                continue
            visibles = [f for f in fs if f.get("tipo") != "borrar"]
            icono = layer_icon(dict(visibles[-1] if visibles else {"tipo": "trazo",
                                                                    "color": "#00000000"},
                                    oculto=capa.get("oculto", False)))
            it = QListWidgetItem(icono, self._layer_label(capa, fs))
            it.setData(LAYER_ROLE, capa["id"])
            it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            if capa.get("oculto"):
                it.setForeground(QColor(theme_color("dim")))
                it.setToolTip("Hidden: left out of exports and PDFs. Click the eye to show it.")
            else:
                it.setToolTip("Click the eye to hide it; double-click to rename it")
            self.layers.addItem(it)
        self.layers.blockSignals(False)
        hay = bool(self.edit.get("capas"))
        self.layers.setVisible(hay)
        self.lbl_no_layers.setVisible(not hay)
        self.select_layers(antes, actual)

    def _on_layer_selected(self):
        sel = self.selected_layer_ids()
        f = self.selected_shape()
        if f is not None and f.get("capa") not in sel:
            self.sel = None                     # el trazo elegido era de otra capa
        self._sync_layer_controls()

    def _replace_shape(self, i: int, nueva: dict, descripcion: str):
        formas = self.formas()
        formas[i] = nueva
        self._commit(formas, descripcion=descripcion)

    def _remove_shape(self, i: int):
        formas = self.formas()
        del formas[i]
        if self.sel is not None:
            self.sel = None if self.sel == i else (self.sel - 1 if self.sel > i else self.sel)
        self._commit(formas)

    def delete_shape(self):
        """Supr en el lienzo: el trazo elegido, o si no hay, las capas elegidas."""
        if self.selected_shape() is None:
            self.delete_layers()
            return
        self.push("delete a stroke")
        self._remove_shape(self.sel)

    def delete_layers(self):
        sel = set(self.selected_layer_ids())
        if not sel:
            return
        capas = [c for c in self.capas() if c["id"] not in sel]
        formas = [f for f in self.formas() if f.get("capa") not in sel]
        self.sel = None
        resto = [c["id"] for c in capas]
        self._commit(formas, capas, "delete %d layer%s" % (len(sel), "" if len(sel) == 1 else "s"),
                     elegir=resto[-1:])

    def rename_layer(self, cid=None):
        cid = cid or self.active_layer()
        capa = self.capa(cid)
        if capa is None:
            return
        nombre, ok = QInputDialog.getText(self, "Rename layer", "Name:", QLineEdit.EchoMode.Normal,
                                          capa.get("nombre", ""))
        if ok and nombre.strip() and nombre.strip() != capa.get("nombre"):
            capas = [dict(c, nombre=nombre.strip()) if c["id"] == cid else c for c in self.capas()]
            self._commit(capas=capas, descripcion="rename a layer", elegir=[cid])

    def toggle_visibility(self, cid=None):
        """El ojo: oculta o muestra esa capa (o las elegidas, si es una de ellas)."""
        sel = self.selected_layer_ids()
        cid = cid if cid is not None else (sel[-1] if sel else None)
        capa = self.capa(cid)
        if capa is None:
            return
        ids = set(sel) if cid in sel else {cid}
        ocultar = not capa.get("oculto")
        capas = []
        for c in self.capas():
            if c["id"] in ids:
                c = dict(c, oculto=True) if ocultar else {k: v for k, v in c.items() if k != "oculto"}
            capas.append(c)
        # fuera del clic: rehacer la lista borra el elemento que lo recibio
        QTimer.singleShot(0, lambda: self._commit(
            capas=capas, descripcion="hide a layer" if ocultar else "show a layer",
            elegir=sel or [cid]))

    def restack(self, delta: int):
        """Sube (delta > 0) o baja las capas elegidas un puesto, juntas."""
        sel = set(self.selected_layer_ids())
        capas = self.capas()
        if not sel:
            return
        orden = list(range(len(capas)))
        rango = range(len(capas) - 2, -1, -1) if delta > 0 else range(1, len(capas))
        cambio = False
        for i in rango:
            j = i + (1 if delta > 0 else -1)
            if capas[orden[i]]["id"] in sel and capas[orden[j]]["id"] not in sel:
                orden[i], orden[j] = orden[j], orden[i]
                cambio = True
        if cambio:
            self._commit(capas=[capas[k] for k in orden], descripcion="move layers",
                         elegir=self.selected_layer_ids())

    def merge_layers(self):
        """Funde las elegidas en la de mas abajo, sin que cambie como se ven:
        la opacidad de cada capa pasa a sus trazos."""
        sel = self.selected_layer_ids()
        if len(sel) < 2:
            return
        destino = sel[0]
        con_goma = [c for c in sel[1:] if any(f.get("capa") == c and f.get("tipo") == "borrar"
                                              for f in self.formas())]
        if con_goma and QMessageBox.question(
                self, APP_NAME, "Some of these layers have eraser strokes. Merged, they would "
                "also rub out what is underneath them in the layers below.\n\nMerge anyway?") \
                != QMessageBox.StandardButton.Yes:
            return
        opac = {c["id"]: layer_opacity(c) for c in self.capas()}
        orden = {c["id"]: n for n, c in enumerate(self.capas())}
        formas = []
        movidas = []
        for f in self.formas():
            if f.get("capa") in sel:
                # la goma no se aclara: borra lo mismo que antes
                op = shape_opacity(f) if f.get("tipo") == "borrar" else \
                    opac[f["capa"]] * shape_opacity(f) // 100
                g = dict(f, capa=destino)
                g.pop("opacidad", None)
                if op < 100:
                    g["opacidad"] = op
                movidas.append((orden[f["capa"]], len(movidas), g))
            else:
                formas.append(f)
        # dentro de la capa fundida, en el orden en que se veian
        formas += [g for _o, _n, g in sorted(movidas, key=lambda x: (x[0], x[1]))]
        capas = [({k: v for k, v in c.items() if k not in ("opacidad", "oculto")}
                  if c["id"] == destino else c)
                 for c in self.capas() if c["id"] == destino or c["id"] not in sel]
        self.sel = None
        self._commit(formas, capas, "merge %d layers" % len(sel), elegir=[destino])

    def _on_layers_reordered(self):
        orden = [self.layers.item(r).data(LAYER_ROLE) for r in range(self.layers.count())]
        nuevo = list(reversed(orden))                   # de abajo arriba
        capas = self.capas()
        por_id = {c["id"]: c for c in capas}
        if sorted(nuevo) != sorted(por_id) or nuevo == [c["id"] for c in capas]:
            QTimer.singleShot(0, self._rebuild_layers)
            return
        sel = self.selected_layer_ids()
        QTimer.singleShot(0, lambda: self._commit(capas=[por_id[i] for i in nuevo],
                                                  descripcion="reorder the layers", elegir=sel))

    # --- opacidad (de la capa) y dureza (de sus trazos), con un paso de deshacer
    def _drag_start(self, clave: str):
        self._drag[clave] = dict(self.edit)

    def _drag_end(self, clave: str, descripcion: str):
        antes = self._drag.pop(clave, None)
        if antes is not None and (antes.get("capas") != self.edit.get("capas")
                                  or antes.get("draw") != self.edit.get("draw")):
            self._undo.append((descripcion, antes))     # el arrastre, un solo paso
            del self._undo[:-UNDO_LIMIT]
            self._redo.clear()
            self.update_undo_buttons()

    def _on_opacity(self, v: int):
        self.lbl_opacity.setText("%d %%" % v)
        sel = set(self.selected_layer_ids())
        if not sel:
            return
        capas = [({k: x for k, x in c.items() if k != "opacidad"} if v >= 100
                  else dict(c, opacidad=int(v))) if c["id"] in sel else c for c in self.capas()]
        if capas == self.capas():
            return
        arrastrando = self.sld_opacity.isSliderDown()
        self._commit(capas=capas, descripcion=None if arrastrando else "layer opacity",
                     elegir=self.selected_layer_ids())

    def _on_hard(self, v: int):
        self.lbl_hard.setText("%d" % v)
        trazos = set(self._strokes_in(self.selected_layer_ids()))
        if not trazos:
            return
        formas = [(({k: x for k, x in f.items() if k != "dureza"} if v >= 100
                    else dict(f, dureza=int(v))) if i in trazos else f)
                  for i, f in enumerate(self.formas())]
        if formas == self.formas():
            return
        arrastrando = self.sld_hard.isSliderDown()
        self._commit(formas, descripcion=None if arrastrando else "layer hardness",
                     elegir=self.selected_layer_ids())

    def on_color(self, c: QColor):
        """Elige el color de lo siguiente que dibujes. Solo si has elegido un
        trazo con Select and move, tambien se lo pone a el. Para repintar una
        capa entera esta el boton del panel de capas."""
        self.set_color(c)
        self._recordar_color(c)
        f = self.selected_shape()
        if f is not None and f.get("tipo") not in ("difuminar", "borrar") \
                and f.get("color", "").lower() != c.name().lower():
            self._replace_shape(self.sel, dict(f, color=c.name()), "recolour a stroke")

    def recolour_layers(self):
        """El color elegido para todo lo de las capas elegidas."""
        sel = set(self.selected_layer_ids())
        color = self.view.color.name()
        formas = self.formas()
        nuevas = [dict(f, color=color) if f.get("capa") in sel
                  and f.get("tipo") not in ("difuminar", "borrar") else f for f in formas]
        if nuevas != formas:
            self._commit(nuevas, descripcion="recolour layers", elegir=self.selected_layer_ids())

    def edit_text(self, i=None):
        i = self.sel if i is None else i
        formas = self.formas()
        if i is None or not 0 <= i < len(formas) or formas[i].get("tipo") != "texto":
            return
        f = formas[i]
        txt, ok = QInputDialog.getText(self, "Text", "Change the text:",
                                       QLineEdit.EchoMode.Normal, f.get("texto", ""))
        if ok and txt.strip() and txt.strip() != f.get("texto"):
            self._replace_shape(i, dict(f, texto=txt.strip()), "change a text")

    @Slot(object)
    def on_pick(self, punto):
        """Seleccionar: elige el trazo de encima (y su capa) y lo prepara para moverlo."""
        i = self.shape_at(punto, interior=True)
        self.select_shape(i)
        f = self.selected_shape()
        self._move = None if f is None else {
            "i": i, "desde": QPointF(punto), "original": f, "antes": dict(self.edit),
            "movido": False}

    @Slot(object)
    def on_drag(self, punto):
        m = self._move
        if m is None:
            return
        inv, ok = self.screen_transform().inverted()
        if not ok:
            return
        a, b = inv.map(m["desde"]), inv.map(QPointF(punto))
        formas = self.formas()
        # siempre desde el original: el arrastre entero es un paso de deshacer
        formas[m["i"]] = moved_shape(m["original"], b.x() - a.x(), b.y() - a.y())
        self.edit["draw"] = formas
        m["movido"] = True
        self._update_sel_overlay()
        if not self._drag_timer.isActive():
            self._drag_timer.start()

    @Slot()
    def on_drag_done(self):
        m, self._move = self._move, None
        if m is None or not m["movido"]:
            return
        self._drag_timer.stop()
        self._undo.append(("move a stroke", m["antes"]))
        del self._undo[:-UNDO_LIMIT]
        self._redo.clear()
        self.update_undo_buttons()
        self.render_preview(reajustar=False)

    @Slot(object)
    def on_double_click(self, punto):
        i = self.shape_at(punto, interior=True)
        if i is not None:
            self.select_shape(i)
            self.edit_text(i)

    def clear_drawings(self):
        if self.edit.get("draw") or self.edit.get("capas"):
            self.push("clear all drawings")
            self.edit["draw"] = []
            self.edit["capas"] = []
            self.sel = None
            self.render_preview(reajustar=False)

    def extend_canvas(self, lado: str, px: int) -> bool:
        """Anade 'px' pixeles de lienzo por un lado de lo que se ve, o por los
        cuatro. En la receta es un recorte que se sale de la imagen, como cuando
        se arrastra el recorte hacia fuera: lo nuevo toma el color de 'Margin'.
        El lado es el que se ve, con el giro y los volteos ya puestos."""
        if px <= 0:
            return False
        e = dict(self.edit, resize=None)
        _cx, _cy, cw, ch = e.get("crop") or (0, 0, *straightened_size(e, *self.full_size))
        W, H = (ch, cw) if e.get("rot", 0) % 360 in (90, 270) else (cw, ch)
        x, y, w, h = 0, 0, W, H
        for l in (("left", "right", "top", "bottom") if lado == "all" else (lado,)):
            if l == "left":
                x, w = x - px, w + px
            elif l == "right":
                w += px
            elif l == "top":
                y, h = y - px, h + px
            elif l == "bottom":
                h += px
        if max(w, h) > EXTEND_MAX_SIDE:
            QMessageBox.information(
                self, APP_NAME, "That would make the image %d x %d pixels. The limit is "
                "%d on each side." % (w, h, EXTEND_MAX_SIDE))
            return False
        self.push("extend canvas")
        self.edit["crop"] = display_to_source_rect([x, y, w, h], e, *self.full_size)
        self.edit["resize"] = None          # el tamano de salida era para el encuadre de antes
        self.render_preview()
        return True

    def uncrop(self):
        self.push("remove crop")
        self.edit["crop"] = None
        self.render_preview()

    def reset_slider(self, sld: QSlider, nombre: str):
        """Clic en el rotulo: el slider vuelve a 0, con un paso de deshacer."""
        if sld.value() == 0:
            return
        self.push("reset " + nombre.lower())
        sld.setValue(0)

    def on_adjust(self, *_):
        self.edit["bright"] = self.sld_bright.value()
        self.edit["contrast"] = self.sld_contrast.value()
        self.edit["gray"] = self.chk_gray.isChecked()
        for clave, sld in self.sld_color.items():
            self.edit[clave] = sld.value()
        self.render_preview(reajustar=False)      # no mover el zoom por un slider

    def on_spin(self, v: int, otro: QSpinBox, es_ancho: bool):
        if not self.chk_ratio.isChecked() or self._sin_recursion:
            return
        base = edited_size(dict(self.edit, resize=None), *self.full_size)
        if not base[0] or not base[1]:
            return
        self._sin_recursion = True
        otro.setValue(max(1, round(v * (base[1] / base[0] if es_ancho
                                        else base[0] / base[1]))))
        self._sin_recursion = False

    def on_gray(self, _on):
        self.push("black and white")
        self.on_adjust()

    def apply_resize(self):
        self.push("output size")
        self.edit["resize"] = [self.spin_w.value(), self.spin_h.value()]
        self.render_preview()

    def clear_resize(self):
        self.push("original size")
        self.edit["resize"] = None
        self.render_preview()

    def reset_all(self):
        self.push("reset")
        self.edit = empty_edit()
        self.sync_widgets()
        self.render_preview()

    # --- pintado -----------------------------------------------------------
    def view_edit(self) -> dict:
        """Lo que se ve: la receta, o la imagen original mientras se mantiene Z."""
        return empty_edit() if self._before else self.edit

    def _title(self) -> str:
        return ("  \u00b7  ".join(p for p in ("Edit", shown_name(self.path)) if p)
                + ("   \u00b7   BEFORE (original)" if self._before else ""))

    def set_before(self, activo: bool):
        if activo == self._before or self.item.pixmap().isNull():
            return
        antes = edited_size(self.view_edit(), *self.full_size)
        self._before = activo
        cambia = antes != edited_size(self.view_edit(), *self.full_size)
        self.render_preview(reajustar=cambia)
        self.setWindowTitle(self._title())

    def render_preview(self, reajustar: bool = True):
        """reajustar=False al mover brillo o contraste: no toca el zoom.

        Pinta ya con la copia reducida, que es instantanea, y encarga por
        detras la version a resolucion completa.
        """
        self._render_token += 1         # invalida cualquier render en marcha
        primera = self.item.pixmap().isNull()
        img = apply_edit(self.src, scaled_edit(self.view_edit(), self.scale))
        self.set_pixmap(img, mantener_vista=not (primera or reajustar))
        if primera or reajustar:
            self.fit()          # al abrir y al cambiar el encuadre
        self.schedule_full_render()
        self.lbl_info.setText(self.info_text())
        w, h = edited_size(self.edit, *self.full_size)
        self._sin_recursion = True
        self.spin_w.setValue(w)
        self.spin_h.setValue(h)
        self._sin_recursion = False
        self.b_uncrop.setEnabled(self.edit["crop"] is not None)
        self.b_undraw.setEnabled(bool(self.edit.get("draw")))
        self._rebuild_layers()

    def fit(self):
        if not self.item.pixmap().isNull():
            self.view.resetTransform()
            self.view.fitInView(self.item, Qt.AspectRatioMode.KeepAspectRatio)
            if self.zoom_pct() > 100:
                self.set_zoom(100)      # una imagen chica no se hincha borrosa
            self.show_zoom()
        self._auto_fit = True

    def showEvent(self, e):
        super().showEvent(e)
        if not self._mostrado:
            self._mostrado = True
            # el ajuste del constructor no vale: la ventana aun no tiene tamano.
            # se rehace cuando el layout ya ha colocado el visor.
            QTimer.singleShot(0, self.fit)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._auto_fit:
            self.fit()

    def toggle_mirror(self, on: bool):
        if not on:
            if self._mirror is not None:
                self._mirror.close()
            return
        if self._mirror is None:
            self._mirror = MirrorWindow(self.scene, self.item, self)
            self._mirror.closed.connect(self._mirror_closed)
        self._mirror.mostrar_en(MirrorWindow.otra_pantalla(self.screen()))

    def _mirror_closed(self):
        if self.b_mirror.isChecked():
            self.b_mirror.setChecked(False)

    def export_one(self):
        destino, _ = QFileDialog.getSaveFileName(
            self, "Export an edited copy", suggested_export_name(self.path))
        if not destino:
            return
        ok, err = export_edited(self.path, self.edit, destino)
        QMessageBox.information(self, APP_NAME,
                                "Saved to:\n%s" % destino if ok
                                else "Could not save:\n%s" % err)

    # --- zonas (el editor dentro de la vista previa) ------------------------
    def _build_zones(self, zonas: dict | None, anchos: list | None):
        """Izquierda (herramientas) y derecha (capas) a los lados del lienzo;
        la de abajo la coloca la vista previa en su barra. Con clic derecho en
        cualquiera, una lista con checks decide que va en ella."""
        self.zonas: dict = {}
        for nombre in EDIT_ZONES:
            caja = QWidget()
            caja.setObjectName("zona_" + nombre)
            if nombre == "bottom":
                lay = FlowLayout(caja, hspace=10, vspace=4)
            else:
                lay = QVBoxLayout(caja)
                lay.setContentsMargins(6, 6, 6, 6)
                lay.setSpacing(10)
                lay.addStretch(1)
            vacia = QLabel("Right-click to add tools")
            vacia.setWordWrap(True)
            themed(vacia, css="color:%(dim)s; font-size:11px;")
            caja.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            caja.customContextMenuRequested.connect(
                lambda pos, n=nombre, c=caja: self.zone_menu(n, c.mapToGlobal(pos)))
            self.zonas[nombre] = {"caja": caja, "lay": lay, "vacia": vacia, "ids": []}
        for nombre in ("left", "right"):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(self.zonas[nombre]["caja"])
            scroll.setMinimumWidth(40)
            self.zonas[nombre]["marco"] = scroll
        self.zona_abajo = self.zonas["bottom"]["caja"]      # vive en la barra de la previa
        self.zona_abajo.setMinimumHeight(24)
        self.lienzo.addWidget(self.zonas["left"]["marco"])
        self.lienzo.addWidget(self.view)
        self.lienzo.addWidget(self.zonas["right"]["marco"])
        self.lienzo.setStretchFactor(1, 1)
        self.lienzo.setCollapsible(1, False)
        a_izq, a_der = (anchos or [])[:2] if anchos and len(anchos) >= 2 else EDIT_ZONE_WIDTHS
        self.lienzo.setSizes([int(a_izq), 800, int(a_der)])
        self.apply_zones(zonas)

    def zone_layout(self) -> dict:
        """Lo que hay en cada zona, en orden: lo que se guarda."""
        return {n: list(z["ids"]) for n, z in self.zonas.items()}

    def zone_widths(self) -> list:
        t = self.lienzo.sizes()
        return [t[0], t[2]] if len(t) == 3 else list(EDIT_ZONE_WIDTHS)

    def apply_zones(self, zonas: dict | None):
        """Coloca cada pieza en su zona; las que no estan en ninguna se esconden."""
        zonas = clean_edit_zones(zonas)
        for z in self.zonas.values():
            for i in list(z["ids"]):
                self._sacar(i)
        for nombre, ids in zonas.items():
            for i in ids:
                if i in self._piezas:
                    self._meter(i, nombre)
        for i, (_t, w) in self._piezas.items():
            if not any(i in z["ids"] for z in self.zonas.values()):
                w.hide()
                w.setParent(self)               # aparcada: sigue viva y conectada
                w.hide()
        self._sync_vacias()

    def _sacar(self, i: str):
        w = self._piezas[i][1]
        for z in self.zonas.values():
            if i in z["ids"]:
                z["lay"].removeWidget(w)
                z["ids"].remove(i)

    def _meter(self, i: str, nombre: str):
        z = self.zonas[nombre]
        w = self._piezas[i][1]
        vertical = nombre != "bottom"
        self._orientar(w, vertical)
        if vertical:
            z["lay"].insertWidget(z["lay"].count() - 1, w)     # antes del muelle
        else:
            z["lay"].addWidget(w)
        z["ids"].append(i)
        w.show()

    def _orientar(self, w: QWidget, vertical: bool):
        """En un lateral, lo que iba en fila va de arriba abajo y las barras
        se estiran al ancho del lateral; abajo, como en la ventana."""
        lay = w.layout()
        if isinstance(lay, QBoxLayout) and w.objectName() != "capas":
            lay.setDirection(QBoxLayout.Direction.TopToBottom if vertical
                             else QBoxLayout.Direction.LeftToRight)
        for sld in w.findChildren(QSlider) + ([w] if isinstance(w, QSlider) else []):
            ancho = self._anchos_fijos.get(sld)
            if ancho is None:
                continue
            if vertical:
                sld.setMinimumWidth(50)
                sld.setMaximumWidth(16777215)
            else:
                sld.setFixedWidth(ancho)

    def _sync_vacias(self):
        """Una zona vacia dice como llenarla (y asi tiene donde hacer clic derecho)."""
        for z in self.zonas.values():
            vacia = z["vacia"]
            dentro = z["lay"].indexOf(vacia) >= 0
            if z["ids"]:
                if dentro:
                    z["lay"].removeWidget(vacia)
                vacia.hide()
                continue
            if not dentro:
                if isinstance(z["lay"], QVBoxLayout):
                    z["lay"].insertWidget(0, vacia)
                else:
                    z["lay"].addWidget(vacia)
            vacia.show()

    def move_piece(self, i: str, nombre: str | None):
        """Lleva una pieza a una zona (al final), o la quita de todas."""
        if i not in self._piezas:
            return
        self._sacar(i)
        if nombre is None:
            w = self._piezas[i][1]
            w.hide()
            w.setParent(self)
            w.hide()
        else:
            self._meter(i, nombre)
        self._sync_vacias()
        self.zones_changed.emit(self.zone_layout())

    def zone_menu(self, nombre: str, donde: QPoint):
        """Clic derecho en una zona: todas las piezas, con check en las suyas.
        Marcar una la trae aqui (aunque estuviera en otra zona)."""
        m = ChecklistMenu(self)
        cab = m.addAction("Show in %s" % EDIT_ZONES[nombre])
        cab.setEnabled(False)
        m.addSeparator()
        for i, (titulo, _w) in self._piezas.items():
            otra = next((n for n, z in self.zonas.items() if i in z["ids"]), None)
            texto = titulo if otra in (None, nombre) else \
                "%s   (now in %s)" % (titulo, EDIT_ZONES[otra])
            a = m.addAction(texto)
            a.setCheckable(True)
            a.setChecked(otra == nombre)
            a.toggled.connect(lambda on, i=i: self.move_piece(i, nombre if on else None))
        m.addSeparator()
        m.addAction("Back to the default layout",
                    lambda: (self.apply_zones(None),
                             self.zones_changed.emit(self.zone_layout())))
        m.exec(donde)

    def dispose(self):
        """Se retira el editor de la vista previa: suelta hilos y espejo, y la
        zona de abajo, que vive fuera de el (en la barra de la previa)."""
        if self._mirror is not None:
            self._mirror.close()
        self._full_timer.stop()
        self._pool.clear()
        self._pool.waitForDone(3000)
        # sus atajos, fuera ya: hasta que Qt lo borre seguiria colgando de la
        # ventana principal y sus Ctrl+Z se mezclarian con los del siguiente
        for sc in self.findChildren(QShortcut):
            sc.setEnabled(False)
        abajo = getattr(self, "zona_abajo", None)
        if abajo is not None:
            for sc in abajo.findChildren(QShortcut):
                sc.setEnabled(False)
            abajo.hide()
            abajo.setParent(None)
            abajo.deleteLater()
        self.hide()
        self.setParent(None)
        self.deleteLater()

    def is_dirty(self) -> bool:
        """Hay algo hecho en esta ventana que aun no se ha guardado."""
        return edit_signature(self.edit) != self._sig_inicial

    def ask_keep(self) -> str:
        """'save', 'discard' o 'cancel'. Sin pantalla (las pruebas) no hay a
        quien preguntar: se descarta, como hacia antes."""
        if QGuiApplication.platformName() == "offscreen":
            return "discard"
        B = QMessageBox.StandardButton
        r = QMessageBox.question(
            self, APP_NAME, "This image has changes that are not saved yet.\n\n"
            "Keep them?", B.Save | B.Discard | B.Cancel, B.Save)
        return {B.Save: "save", B.Discard: "discard"}.get(r, "cancel")

    def reject(self):
        """Esc, la X de la ventana y Cancel pasan por aqui. Antes tiraban sin
        avisar todo lo dibujado; ahora, si hay cambios, se pregunta."""
        if self.incrustado:
            return                  # en la vista previa no hay que cerrar: Esc no hace nada
        if not self.is_dirty():
            super().reject()
            return
        eleccion = self.ask_keep()
        if eleccion == "save":
            self.accept()
        elif eleccion == "discard":
            super().reject()
        # 'cancel': la ventana sigue abierta, con todo

    def done(self, r):
        if self._mirror is not None:
            self._mirror.close()
        self._full_timer.stop()
        self._pool.clear()
        self._pool.waitForDone(3000)      # que no emita sobre un objeto muerto
        super().done(r)

    _sin_recursion = False
    _mirror = None
    _auto_fit = True
    _mostrado = False
    _angle_gesture = False


HELP_HTML = """
<h2>DriloBoard — how it works</h2>

<p><b>DriloBoard never modifies your image files.</b> Categories, crops,
rotations and drawings are stored as instructions in
<code>biblioteca.json</code> and applied on the fly. Anything can be undone
months later. When you need real edited files, use <i>Export…</i>, which
writes copies and leaves the originals alone.</p>

<h3>1 · Folders (left column)</h3>
<ul>
<li>Drag folders from the file manager onto the column, or use <i>Add…</i>.
Dropping a file adds the folder it lives in.</li>
<li>The number in brackets is how many images each one holds.</li>
<li>Select several with Ctrl or Shift to see their images together. With
nothing selected you see them all.</li>
<li><b>Include subfolders</b> turns each folder into a tree. Choosing a folder
includes everything below it; choose a subfolder to see only that topic.
Empty and hidden subfolders are left out.</li>
<li><b>Sort</b>: drag the top-level folders to order them by hand, or pick
A → Z / Z → A. This order decides the order of the thumbnails too.</li>
<li>Under the list, a counter shows how far you are in the selected folders (all
of them if none is selected): <b>files graded</b> out of the total, and
<b>students done</b>. Each folder is a student, done when every file in it has a
grade; in a class folder, its subfolders are the students.</li>
<li><i>Refresh</i> (<b>[[refresh]]</b>) re-reads the disk if you add images while working.</li>
</ul>

<h3>2 · Thumbnails and preview (centre)</h3>
<ul>
<li>The <b>Size</b> slider goes from 64 to 420 px. The thumbnails then grow or
shrink a little so the columns fill the whole width, also when you resize the
window or fold a side panel. Files are sorted naturally:
<i>plate2</i> comes before <i>plate10</i>.</li>
<li><b>Preview below</b> (key <b>V</b>) splits the column and shows the selected
image large underneath, at full resolution. Move through the thumbnails with
the arrow keys and the preview follows.</li>
<li>Wheel zooms, drag (or the middle mouse button) pans, <i>Fit</i> (key <b>0</b>)
reframes.</li>
<li><b>Double-click an image to open the editor</b> (videos and GIFs open in the
large window). <i>Open large</i>, under the preview, opens the large window: ← → change
image, <b>F11</b> is fullscreen, <b>Esc</b> closes.</li>
<li>Selected thumbnails get a <b>blue frame</b>. Coloured dots mean the image
belongs to those categories. A green frame means it has edits or drawings.</li>
<li><b>Uncategorised only</b> leaves just what you have not classified yet —
handy to see what is left to do.</li>
<li><b>Animated GIFs</b> carry a <b>GIF</b> badge and play in the preview and the
large window. The bar under them pauses, steps one frame back or forward
(<b>[[frame_prev]]</b> / <b>[[frame_next]]</b>, as with videos) and moves through
the frames. A GIF <b>loops</b> by default; the loop button (<b>[[loop]]</b>) turns
that off so it stops on its last frame, and <b>[[loop_in]]</b> /
<b>[[loop_out]]</b> loop just a fragment of frames, as with videos. Edits apply to every frame; the editor and the A/B comparison
use the first one. <i>Export…</i> copies an unedited GIF as it is; an edited
one comes out as a PNG of its first frame.</li>
</ul>

<h3>Grades and comments</h3>
<ul>
<li>Under the categories, <b>Grade &amp; comment</b> belongs to the thumbnail
you have chosen: a grade from 0 to 10 (decimals allowed) and a free comment,
for images, GIFs and videos alike.</li>
<li>Next to it, the <b>General comment</b> belongs to the student, not to a file: each
folder is a student (in a class folder, its subfolders). Click a folder without
choosing a file and you can only write there. It shows the same under the preview and
in the large window, it is saved in the library and it can be undone. The comment bank
writes into whichever of the two boxes you clicked last.</li>
<li>Select one or more files and press a number from <b>1</b> to <b>9</b>: that becomes
their grade (one undo step).</li>
<li><b>Delete</b> (or right-click ▸ <i>Remove from DriloBoard</i>) takes the selected
files out of DriloBoard — <b>they stay on the disk</b>, they just stop showing. Undo brings
them back, and <b>Library ▸ Removed files…</b> lists them to bring back any time.</li>
<li>Press <b>[[note]]</b> (or right-click ▸ <i>Grade / comment…</i>) to jump to the
grade box; <b>Tab</b> goes on to the comment. They are saved as you type.
The copy icon in the top right corner of the box (and of the general comment) puts its text on the clipboard. Drag the little handle under
the comment box to make it taller or shorter (double-click it for the usual size).</li>
<li><b>Comment bank</b> (<i>Phrases</i> under the comment, <b>[[bank]]</b>, or
<i>View ▸ Comment bank</i>): your ready-made phrases, as in Feedback 3000, in two
columns of coloured cards with a title and a category. <b>Click a card</b> and its text
goes into the comment where the cursor is, followed by a line break so the next phrase
starts below (a double click puts it in once; the bank says where it went); a <b>{}</b> in a phrase asks you for that piece
of data (a shot number, a date) when you use it. <i>Paragraph</i> starts a new line.
Filter each column by category or search it; drag cards to reorder them or to move them
to the other column; the pencil edits a card, the bin deletes it, and ticking several
lets you recolour, recategorise, move or delete them at once. Keep several banks (one per
language, per subject) and <b>Import</b> / <b>Export</b> them as .json — the files of
Feedback 3000 open as they are. The bank opens in its own window (tick <i>Keep on
top</i> to keep it in sight); in the large viewer it opens at the right of the image.
It writes into the comment you clicked last.</li>
<li><b>Marking time</b> (tick <b>Time</b> at the top, or <i>View ▸ Track marking time</i>; off until you turn it on):
it starts counting when you <b>click or double-click a file</b>, follows you when you move
to another one (arrows, the large viewer) and <b>stops after 2 minutes without touching
anything</b> — what counts is up to the last thing you touched. The timer at the bottom
shows the student (the folder), this file and the student's total; ⏸ pauses it until
your next click on a file, and clicking ⏱ (or <b>[[timer]]</b>) folds it into a small
icon that keeps counting (red dot while it counts). <b>Library ▸ Marking time…</b>
lists the time per student and per file, with the total, the average per student and
today's time; add or take off minutes or clear it. <b>Export…</b> saves it to analyse
later: a summary per student and file (CSV), every session (CSV), a <b>report for Claude /
Nexus</b> (Markdown with Obsidian properties: totals, average and median per student, per
day, per file, with the grades) or all the data (JSON).</li>
<li>Select two or more files and the <b>average grade</b> of the selection appears next to
the buttons under the grid, with how many of them are graded (hover it for the lowest and
the highest).</li>
<li>The grade shows on the thumbnail, red below 5, amber up to 7, green from
there; a speech bubble means there is a comment. Hover over the thumbnail to
read it. The preview and the large window show both under the image.</li>
<li><b>Grade while you watch</b>: the preview and the large window have the same
grade and comment bar under the image, which follows the file you are on —
also when you change image with ← → in the large window. The <i>Grade</i>
button next to <i>Fit</i> shows or hides it; in the large window
<b>[[note]]</b> opens it and goes to the grade.</li>
<li><b>Library ▸ Export grades and comments…</b> (or <i>Export to a
document…</i> under the panel) writes the files <b>you see in the grid</b>, in
the same order, that have a grade or a comment: a <b>PDF</b> with thumbnails,
a <b>spreadsheet</b> (CSV, for Excel or Numbers) or a <b>Word</b> document. The
PDF and Word list the average grade at the top.</li>
<li><b>Reset the grade</b> with the round-arrow button (next to the grade under a viewer, <i>Reset grade</i> in
the right column), or the key <b>[[grade_reset]]</b>: the
grade goes and the comment stays. Arrowing down below 0 does the same, and <i>Clear</i>
removes grade and comment. Ctrl+Z undoes
grades and comments, and they travel with <b>Export library…</b>.</li>
<li>Untick <b>Grades</b> above the thumbnails (or <b>View ▸ Show grades and
comments</b>, <b>[[show_notes]]</b>) to hide them everywhere — thumbnails,
preview, large window and the panel — for instance before projecting in class.
Nothing is deleted; tick it again to bring them back.</li>
<li><b>Blind marking</b>: tick <b>Blind</b> above the thumbnails (or
<b>View ▸ Blind marking</b>, <b>[[blind]]</b>) and no file name shows anywhere —
thumbnails, captions, the grade panel, the large window, editor titles,
tooltips and messages — so a student's name does not sway the grade. Folder
names and the exported documents are not changed, and nothing is renamed. It is
remembered between sessions.</li>
</ul>

<a name="rewrite"></a><h3>Rewrite formally with Claude</h3>
<p>Dictate the comment as you would say it, then press <b>Rewrite formally</b>
under the comment box. Claude turns it into clean feedback for the student,
written like the phrases of your bank (short, direct, one idea per sentence), and puts it in the box in place of what you dictated. Select part of
the text first to rewrite only that part. <b>Ctrl+Z</b> gives back what you
dictated. Only the text of the comment leaves the computer; images, drawings and
grades never do.</p>
<ol>
<li><b>Once</b>: install Claude Code (claude.com/product/claude-code), open a
terminal, run <code>claude</code> and sign in with your Claude account. DriloBoard
uses that subscription; it keeps no key.</li>
<li><b>Choose the phrase bank</b> of the exercise in <i>Phrases</i>. Its phrases
go to Claude as the table of comments for that exercise: where a point matches a
phrase, Claude uses it almost word for word, and the rest is written in the same
style.</li>
<li><b>Give it your style</b>: right-click the button, <i>Instructions, style
example and model…</i>, and paste a comment you wrote formally yourself, for
instance the first student's. Claude copies its tone and length, never its
content. Here you can also change the instructions and the model.</li>
<li>For each student, dictate, press <b>Rewrite formally</b> (it takes about ten
seconds), read the result and correct it if needed. Then export the PDF as
always.</li>
</ol>
<p>The instructions tell Claude not to add, soften or remove anything, but read
every result before sending it: a dictated sentence can be ambiguous. If you
change the comment while Claude is working, its answer is discarded.</p>

<h3>3 · Comparing two images</h3>
<ul>
<li>Pick one thumbnail and press <b>Mark A</b> (key <b>A</b>), pick another and
press <b>Mark B</b> (key <b>B</b>). The comparison starts on its own.</li>
<li>The <b>opacity</b> slider cross-fades: 0 % shows only A, 100 % only B.</li>
<li>Marked images carry a blue <b>A</b> or an orange <b>B</b> badge, and
<b>the marks stay put</b> while you browse — so you can mark A in one folder,
go and find B in another, and compare them.</li>
<li><i>Swap</i> changes which one is on top. <i>Compare A/B</i> (key <b>C</b>)
brings the comparison back after browsing away.</li>
<li>Good for before/after restorations, two versions of a painting, or a sketch
over the finished work.</li>
</ul>

<h3>4 · Categories (right column)</h3>
<ul>
<li><b>Search files</b> (top of the column, <b>[[search]]</b>): type part of a file
or folder name and the grid shows the matches. Several words work in any order;
capitals and accents do not matter. <i>In all the folders</i> looks in everything you
added; untick it to filter only what the grid shows now. <i>Enter</i> jumps to the
first result. Off in blind marking, since the name is what it hides.</li>
<li><i>New</i> creates one at the top level, <i>Subcategory</i> inside the
selected one. Deleting never removes an image from disk.</li>
<li><b>They nest</b>: drag a category <i>onto</i> another to put it inside, or
<i>between</i> two to place it at that level.</li>
<li>To assign: drag the selected thumbnails onto a category, use the
<i>Assign</i> button, or press <b>[[assign_1]] … [[assign_9]]</b> for the first nine.</li>
<li>A parent's count includes its children, without counting an image twice.</li>
<li><b>Show this category only</b> turns the centre into that category and
everything nested inside it, whatever folder the images come from.</li>
</ul>

<h3>5 · Editing and drawing</h3>
<ul>
<li><i>Edit…</i> (key <b>[[edit]]</b>) opens the editor: rotate, flip, crop,
brightness, contrast, hue, saturation, lightness, blur, black and white, and
output size.</li>
<li><b>Draw straight on the preview</b>: with <i>Preview below</i> on, the chosen
image can be edited right there. The drawing tools sit on its left, the layers on
its right and the image adjustments, zoom and Mirror in the bar underneath.
<b>Right-click</b> any of those three areas for a list with checkboxes: tick what
you want there (it moves from wherever it was), untick what you do not use. What
you do is saved when you move to another file, as one step of Ctrl+Z.
<b>Ctrl+Z</b> undoes in the editor while you are working in it, and in the
library when you are in the thumbnails. Videos, GIFs and comparisons show as
before. <b>[[edit]]</b>, a double-click or <i>Edit…</i> still open the editor in a
window of its own.</li>
<li><b>Extend canvas</b> adds pixels on one side of the image as you see it
(right, left, top, bottom or all sides), in the <i>Margin</i> colour. You can
draw on the new area; <i>Remove crop</i> takes it away.</li>
<li><b>Crop</b> can also <b>enlarge the frame</b>: drag the rectangle past the
edges of the image and the canvas grows, with a margin you colour with
<i>Margin</i> (transparent, white or black).</li>
<li><b>Angle</b> turns the image by any number of degrees (slider, or type
the exact value). A grid appears while you turn, to straighten a photo by
eye. The uncovered corners stay transparent, and turn white when you export
to JPG. Crop afterwards to trim them.</li>
<li><b>Drawing tools</b> like a snipping tool: pen, highlighter, line, arrow,
rectangle, ellipse and text, in ten colours, with a brush up to 200 wide. The
<b>Eraser</b> rubs out what you drew on the selected layer, with the brush size and
hardness (the image underneath is never touched); <b>Remove stroke</b> takes away the
whole stroke you click on. Hold the <b>middle mouse button</b> to move around the image
with any tool. Undo and redo keep your zoom.</li>
<li><b>Layers</b> (the panel at the right of the editor), the top of the list in front.
What you draw goes into the <b>selected layer</b>; with none selected, the first stroke
makes a new one. <b>+</b> adds an empty layer; double-click one to rename it.
Cmd/Shift-click to select <b>several</b>: the eye, <b>Opacity</b>, <b>Hardness</b>, the
arrows (bring forward / send back), <b>merge</b> and the bin (or Delete) act on all of
them; the paint button gives them the chosen colour. Hidden layers stay out of exports
and PDFs. With <b>Select and move</b> click a stroke to pick it (and its layer) and drag
it; click a colour to recolour it, double-click a text to change it.</li>
<li><b>Size</b>, <b>Opacity</b> and <b>Hardness</b> are bars with the value inside, as in
Krita: drag, click anywhere on one, or double-click to type the number (the wheel moves it
by one, with Shift by ten). They set the next stroke; a lower hardness softens its edge
like an airbrush (the centre stays solid). The brush shows as a ring over the image, with
a dotted ring inside where the hardness starts. The keys <b>[</b> and <b>]</b> change the
size and <b>{</b> and <b>}</b> the hardness. The Layers panel changes opacity and hardness
for the selected drawing. <b>Smoothing</b> steadies the pen, the highlighter and the
eraser: at 0 the stroke follows your hand exactly; higher, the brush trails behind the
pointer as if pulled by a string (you see the string while you draw) and the line comes
out clean. It is remembered.</li>
<li>The <b>colour</b> is a single square: click it to choose from the palette, the colours
you used last or <i>More colours...</i>.</li>
<li><b>Composition</b> adds a guide over the final frame — rule of thirds, centre,
diagonals, golden ratio grid, dynamic symmetry, golden triangles or the golden spiral
(four ways round) — fitted to its proportions. It is a layer: hide it, recolour it,
change its opacity or delete it in Layers; while visible it also goes into exports and
PDFs, so the student sees it.</li>
<li><b>Colour layer</b> covers the image with the chosen colour, half see-through, as a
layer: draw on top of it to make your marks stand out, and set its opacity (or hide it)
in Layers.</li>
<li><b>Blur area</b> (in the drawing tools) blurs whatever is inside the
rectangle you drag: names, faces, anything you must hide before sharing.
Arrows and text drawn on top stay sharp, and the eraser removes the blur.</li>
<li>Right-click ▸ Edit ▸ <i>Adjust</i> opens <b>live sliders</b> for the
selected images.</li>
<li><b>Hold [[before]]</b> to see the image <b>before</b> your edits (in the preview and
in the editor); release to see it after.</li>
<li>Drawings and crops <b>follow the image</b>: rotate afterwards and they
rotate with it.</li>
<li>Right-click ▸ <i>Edit</i> rotates or flips <b>every selected image at
once</b>, without opening the editor.</li>
<li><b>Ctrl+Z undoes anything</b>, not just edits: assignments, categories and
folders too. The status bar says what was undone.</li>
</ul>

<h3>6 · Export and backup</h3>
<ul>
<li><i>Export…</i> ▸ <i>Images with the edits applied</i> writes copies at full
resolution into the folder you choose. Existing files are never overwritten.</li>
<li><i>Export…</i> ▸ <i>PDF, one image per page</i> (also in the right-click menu)
puts the selected images, edits applied, in a PDF. Tick what goes under each
image: the <b>file name</b>, the <b>grade</b> and the <b>comments</b>. Tick <b>The original
next to the edited one</b> and every edited file shows both, with a label above each
(<i>Original</i> / <i>Edited</i>, or write your own), so the student sees the change.
Selected <b>videos</b> add a page per frame you drew on or commented, or their first and
last frame if they have no annotations.</li>
<li><i>Export…</i> ▸ <i>One PDF per folder</i> (also in the right-click menu and in
<b>Library</b>) makes <b>one PDF for each student</b>: choose the class folder, with a
subfolder per student, and every subfolder becomes <i>Name of the folder.pdf</i> (add a
<b>prefix</b> and a <b>suffix</b> in the dialog, e.g. <i>Composition - Ana - Exercise 1.pdf</i>), with
everything inside it (submissions in deeper folders included). With several images
selected, only those go in.</li>
<li><b>Library ▸ Export library…</b> saves the whole classification —
folders, categories, assignments, edits and drawings — into one file.
Paths are stored relative to a common root, so the file also works on
another computer or after moving the images. On import DriloBoard asks
where they are now and repoints everything.</li>
<li>Importing offers <i>Replace</i> or <i>Merge</i>. Merging joins categories
with the same name instead of duplicating them, and keeps your own edits.</li>
</ul>

<h3>Keyboard</h3>
<table cellpadding="4">
<tr><td><b>[[preview]]</b></td><td>show / hide the preview below</td></tr>
<tr><td><b>[[mark_a]]</b> / <b>[[mark_b]]</b></td><td>mark the chosen image as A or B</td></tr>
<tr><td><b>[[compare]]</b></td><td>compare A and B</td></tr>
<tr><td><b>[[edit]]</b></td><td>open the editor</td></tr>
<tr><td><b>[[note]]</b></td><td>grade / comment the chosen file</td></tr>
<tr><td><b>[[show_notes]]</b></td><td>show / hide grades and comments</td></tr>
<tr><td><b>[[blind]]</b></td><td>blind marking: hide / show file names</td></tr>
<tr><td><b>[[before]]</b> (hold)</td><td>before / after: show the original</td></tr>
<tr><td><b>[[fit]]</b></td><td>fit the image in view</td></tr>
<tr><td><b>[[assign_1]]…[[assign_9]]</b></td><td>assign to the first nine categories</td></tr>
<tr><td><b>Ctrl+Z</b> / <b>Ctrl+Y</b></td><td>undo / redo</td></tr>
<tr><td><b>[[refresh]]</b></td><td>re-read the folders from disk</td></tr>
<tr><td><b>[[theme]]</b></td><td>switch between the dark and light theme</td></tr>
<tr><td><b>[[frame_prev]]</b> / <b>[[frame_next]]</b></td><td>video: previous / next frame</td></tr>
<tr><td><b>[[key_add]]</b> / <b>[[key_del]]</b></td><td>video: set / delete a keyframe</td></tr>
<tr><td><b>[[key_prev]]</b> / <b>[[key_next]]</b></td><td>video: previous / next keyframe</td></tr>
<tr><td><b>[[loop]]</b></td><td>video or GIF: loop on / off</td></tr>
<tr><td><b>[[loop_in]]</b> / <b>[[loop_out]]</b> / <b>[[loop_clear]]</b></td><td>video or GIF: loop from / up to this frame, clear the fragment</td></tr>
<tr><td><b>[[onion]]</b></td><td>video or GIF: onion skin on / off</td></tr>
<tr><td><b>[[speed_down]]</b> / <b>[[speed_up]]</b></td><td>video: play slower / faster</td></tr>
<tr><td><b>[[help]]</b></td><td>this help</td></tr>
<tr><td><b>[[shortcuts]]</b></td><td>keyboard shortcuts: see and <b>change</b> them (Help menu)</td></tr>
</table>

<h3>Where your things live</h3>
<p>Everything is inside the program's own folder: <code>biblioteca.json</code>
holds the classification, <code>cache\\</code> holds the thumbnails already
generated (safe to delete — it rebuilds itself). Copy the folder to a USB
stick and your classification travels with it.</p>

<h3>Dark or light</h3>
<p>The <b>Light / Dark</b> button at the top right, <b>View ▸ theme</b> or
<b>[[theme]]</b> switch the whole window, editor included. DriloBoard remembers
your choice; the first time it follows the system.</p>

<h3>Side panels and window size</h3>
<p>The thin strip at the edge of the <b>Folders</b> column and of the
<b>Search &amp; categories</b> column folds it away, and clicking it again brings
it back with the width it had. <b>View</b> and <b>[[panel_left]]</b> /
<b>[[panel_right]]</b> do the same. Folding deletes nothing, and DriloBoard
remembers which ones were folded. The window can be made much smaller: the
buttons wrap onto another line, and the side columns scroll if they do not fit.</p>

<h3>Interface size</h3>
<p><b>View ▸ Interface size</b> scales the window, the menus and the dialogs
(75 % to 200 %), for small laptops or big monitors. DriloBoard restarts to apply
it, after saving your library, and remembers the size. The window never opens
larger than your screen.</p>

<h3>Videos</h3>
<ul>
<li>Tick <b>Videos</b> above the thumbnails to also list video files (mp4,
mov, webm, mkv, avi…). It is off by default, and remembered.</li>
<li>Video thumbnails show a ▶ badge with the duration.</li>
<li>A video <b>shot with the phone upright</b> shows upright and fills the height of the
view, also while you drag the time bar.</li>
<li>In the preview and the large window a video opens <b>paused</b>, so
browsing stays silent; tick <b>Autoplay</b> to have a video start playing as soon
as you click it. Use the play button and the bar under it, or press <b>Space</b>:
it plays and pauses the video (or GIF) in the preview and in the large window.
<b>Click the video</b> to play or pause it too: the window becomes the active one
and <b>Space</b> keeps working right after the click. Click <b>anywhere on the time bar</b> (not only on its
handle) to play from that point.</li>
<li><b>The time bar</b> is a frame ruler. <b>Drag</b> along it to move through the video:
it always lands on a whole frame, the frame under the pointer shows as you go, and when
you let go you stay paused on it (if the video was playing, it carries on from there).
Hold <b>Shift</b> while dragging for <b>fine steps</b> — one frame every few pixels, however
long the video is — or roll the <b>wheel</b> over the bar to go one frame at a time. A
few seconds after opening a video its frames are in memory (the <b>green line</b> under
the bar shows how far): from then on dragging and stepping are instant, forwards and
backwards.</li>
<li><b>Speed</b>: the button next to the time (1&times;) plays at 0.25&times;, 0.5&times;,
1.5&times; or 2&times;; <b>[[speed_down]]</b> and <b>[[speed_up]]</b> go down and up.</li>
<li><b>Onion skin</b> (<b>[[onion]]</b>, the button with three circles): while paused, the
frames <b>before</b> show through in <b>red</b> and the frames <b>after</b> in <b>green</b>,
only where something moves, so you can read the spacing and the arcs. <i>Frames</i> sets
how many on each side and <i>Ghost</i> how strong; drawings made on those frames show
too, in the same colours. It works on GIFs as well.</li>
<li>Videos go into categories like images, and <i>Export…</i> copies them as
they are. The editor and the A/B comparison are for images only.</li>
<li><b>Frame by frame</b>: the buttons either side of play, or <b>[[frame_prev]]</b> and
<b>[[frame_next]]</b>, step one frame back or forward (playback pauses). The bar shows the
frame number.</li>
<li><b>Keyframes</b> mark the frames you care about, saved with the library:
<b>[[key_add]]</b> sets one on the current frame, <b>[[key_prev]]</b> and
<b>[[key_next]]</b> jump to the previous or next one, <b>[[key_del]]</b> deletes it. They appear as amber
diamonds above the time bar, and <b>Ctrl+Z</b> undoes them. Hover over any
button to see its shortcut.</li>
<li><b>Loop</b>: a video <b>repeats by default</b>; the loop button
(<b>[[loop]]</b>) turns that off, so it stops at the end, and your choice is remembered.
To loop just a <b>fragment</b>, go to its first frame and press
<b>[[loop_in]]</b>, then to its last and press <b>[[loop_out]]</b>: the
fragment turns blue on the time bar and playback goes round it.
<b>[[loop_clear]]</b> clears the fragment. The fragment belongs to the video you set
it on.</li>
<li><b>Annotate</b> (button next to the volume) works like SyncSketch: pause on a frame,
draw on it (pencil, straight line — Shift keeps it at 45° steps —, arrow, rectangle,
ellipse, text; five colours and thicknesses) and
write a comment. <b>Smooth</b> steadies the pencil: at 0 it follows your hand exactly;
higher, the line trails behind the pointer on a string and a shaky hand still draws a
clean curve. <b>Hold</b> says how long the drawing and comment of a frame stay on screen:
only that frame (1), a number of frames, or &mdash; with the arrow button next to it &mdash;
<b>until the next drawing</b> (or the end of the video). They also stay while the video
plays. New drawings start with whatever Hold says. The pink <b>strip above the time bar</b>
shows each annotation as long as it lasts: click one to go to its frame, and drag its
right edge to choose how many frames it lasts (all the way to the next one means
&ldquo;until then&rdquo;). A new drawing always ends the one before it. The time stamp and frame number stay in front of the comment:
<i>[0:03.3 &middot; frame 50] Check the arc</i>. A pink bubble on the time bar marks each
commented frame; the &#9664; and &#9654; buttons jump between them, and when you stop on
one the drawing and the comment show up over the video, so a student can follow them
without annotating. <b>Enter</b> saves the comment (<b>Shift+Enter</b> is a new line); it
is also saved when you change frame. <b>Space</b> plays and pauses while you annotate, in
the large window and in the preview: while you are typing a comment it is a space, and
Enter or a click on the video gives it back to the player. Everything lives in the library and
<b>Ctrl+Z</b> undoes it. <b>PDF</b> writes one page per commented frame, with a
picture of the frame, your drawing on top and the comment below; a video with no
annotations gives its first and last frame. <b>Video</b> writes an MP4 copy of the video
with your drawings and comments on it, each for as long as it is held, and with its
sound; the original file is never touched.</li>
</ul>

<h3>An AI assistant at the wheel (MCP)</h3>
<p>DriloBoard can be driven by an AI assistant: Claude, Cursor, VS Code, Codex,
Gemini CLI… anything that speaks <b>MCP</b>. <b>Help ▸ Connect an AI (MCP)…</b>
gives the lines to paste into the assistant's configuration, and the switch.</p>
<ul>
<li>It works on <b>this window</b>: you see the folders it picks, the grades it
sets and the drawings it makes, and DriloBoard opens by itself if it was closed.</li>
<li>It can <b>look at the work</b> (an image with its edits, or the frames of a
video), set grades and comments (many files at once), write a student's general
comment, sort files into categories, edit and draw on images, comment and draw
on video frames, compare two images and export the documents.</li>
<li>Every change it makes is <b>one step of Ctrl+Z</b>, like yours. Your files
are never modified; exporting never replaces a file unless you tell the
assistant to.</li>
<li>Nothing is opened to the network: the assistant talks to DriloBoard through
a local channel that only your user on this computer can use. Untick <i>Let AI
assistants control DriloBoard</i> and they are told it is switched off.</li>
</ul>
"""


def help_html() -> str:
    """La guia con los atajos y las carpetas de este sistema."""
    # [[id]] se cambia por la tecla que tenga ahora ese atajo
    html = re.sub(r"\[\[(\w+)\]\]", lambda m: SK.text(m.group(1)), HELP_HTML)
    html = keys_text(html)
    if MAC:
        html = (html.replace("the file manager", "the Finder")
                .replace("Everything is inside the program's own folder",
                         "Everything is in the folder that holds DriloBoard.app")
                .replace("cache\\", "cache/")
                .replace("button at the top right", "button at the bottom right"))
    elif not sys.platform.startswith("win"):
        html = html.replace("cache\\", "cache/")
    return html


class AdjustPanel(QDialog):
    """Sliders en tiempo real sobre las imagenes seleccionadas.

    No es modal: se queda abierto mientras miras la vista previa y las
    miniaturas. Cada slider escribe solo su propio valor en la receta de cada
    imagen (las demas ediciones de cada una se respetan), con un breve retardo
    para no repintar miniaturas a cada pixel del arrastre."""

    def __init__(self, win, paths: list[str]):
        super().__init__(win)
        self.setWindowTitle("Adjust %d image(s)" % len(paths))
        self.setWindowFlag(Qt.WindowType.Tool, True)
        self.win, self.paths = win, paths
        self._pendientes: dict[str, int] = {}
        self._undo_hecho = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self.flush)
        base = dict(empty_edit(), **(win.edits.get(paths[0]) or {}))
        lay = QVBoxLayout(self)
        self.sliders: dict[str, QSlider] = {}
        self.valores: dict[str, QLabel] = {}
        for clave, nombre, lo, hi in ADJUST_SLIDERS:
            fila = QHBoxLayout()
            et = ResetLabel(nombre)
            et.setFixedWidth(80)
            sld = QSlider(Qt.Orientation.Horizontal)
            sld.setRange(lo, hi)
            sld.setValue(base[clave])
            sld.setMinimumWidth(220)
            val = QLabel(str(base[clave]))
            val.setFixedWidth(36)
            sld.valueChanged.connect(lambda v, c=clave: self.changed(c, v))
            et.clicked.connect(lambda c=clave: self.sliders[c].setValue(0))
            fila.addWidget(et)
            fila.addWidget(sld, 1)
            fila.addWidget(val)
            lay.addLayout(fila)
            self.sliders[clave], self.valores[clave] = sld, val
        if np is None:
            aviso = QLabel("Hue, saturation and lightness need numpy installed.")
            lay.addWidget(aviso)
        botones = QHBoxLayout()
        b_reset = QPushButton("Reset")
        b_reset.clicked.connect(self.reset)
        b_cerrar = QPushButton("Close")
        b_cerrar.clicked.connect(self.close)
        botones.addStretch(1)
        botones.addWidget(b_reset)
        botones.addWidget(b_cerrar)
        lay.addLayout(botones)

    def changed(self, clave: str, valor: int):
        self.valores[clave].setText(str(valor))
        self._pendientes[clave] = valor
        self._timer.start()

    def reset(self):
        for sld in self.sliders.values():
            sld.setValue(0)
        self.flush()

    def flush(self):
        if not self._pendientes:
            return
        if not self._undo_hecho:             # toda la sesion es un paso de deshacer
            self.win.push_undo("adjust (%d images)" % len(self.paths))
            self._undo_hecho = True
        cambios, self._pendientes = self._pendientes, {}
        self.win.apply_adjust(self.paths, cambios)

    def closeEvent(self, ev):
        self.flush()
        super().closeEvent(ev)


class HelpDialog(QDialog):
    """La guia, en una ventana que se queda abierta mientras trabajas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("%s %s — Help" % (APP_NAME, VERSION))
        self.resize(760, 720)
        texto = QTextBrowser(self)
        texto.setOpenExternalLinks(False)
        texto.setHtml(help_html())
        self.texto = texto
        cerrar = QPushButton("Close")
        cerrar.clicked.connect(self.close)
        fila = QHBoxLayout()
        fila.addStretch(1)
        fila.addWidget(cerrar)
        lay = QVBoxLayout(self)
        lay.addWidget(texto, 1)
        lay.addLayout(fila)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.close)

    def go_to(self, section: str):
        """Salta a una seccion de la guia (su <a name>)."""
        self.texto.scrollToAnchor(section)


def show_help_at(widget, section: str):
    """La guia abierta por una seccion, desde cualquier dialogo o panel."""
    w = widget
    while w is not None and not hasattr(w, "show_help"):
        w = w.parent() if hasattr(w, "parent") else None
    if w is not None:
        w.show_help(section)
        return
    d = HelpDialog(widget)
    d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    d.show()
    d.go_to(section)


class ImageViewer(QDialog):
    """Ventana grande, a resolucion completa."""

    def __init__(self, paths: list[str], start: int, parent=None,
                 compare_pair=None, opacity: int | None = None):
        super().__init__(parent)
        self.paths = paths
        self.i = start
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 780)

        self.pane = PreviewPane(self, max_side=0, with_button=False)
        self.pane.own_space = False             # el Espacio de esta ventana ya reproduce
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        # el banco de frases va dentro: esta ventana no deja usar las demas
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.addWidget(self.pane)
        self.split.setCollapsible(0, False)
        lay.addWidget(self.split)
        self.bank: CommentBank | None = None
        self.host = parent
        # las ediciones tambien: sin esto la ventana grande ensenaba el archivo
        # tal cual, sin recortes, giros ni dibujos, al contrario que la vista previa
        if hasattr(parent, "edit_of"):
            self.pane.edit_for = parent.edit_of
        if hasattr(parent, "visible_note_of"):
            self.pane.note_for = parent.visible_note_of
        if hasattr(parent, "note_editors"):
            # nota y comentario tambien aqui, en la barra de debajo
            self.pane.attach_notes(parent, parent.viewer_notes)

            def recordar(visible):
                parent.viewer_notes = visible
                parent.touch()
            self.pane.on_notes_toggled = recordar
            SK.bind(self, "note", self.pane.open_notes)
            SK.bind(self, "grade_reset", self.pane.reset_grade)
            if hasattr(parent, "bank_store"):
                SK.bind(self, "bank", self.toggle_bank)
        if hasattr(parent, "tracker"):
            # el reloj tambien aqui (la ventana tapa la principal), y pasar de
            # imagen pasa el tiempo a la nueva
            self.timer_chip = TimerChip(parent, self)
            self.pane.bar.insertWidget(1, self.timer_chip)
            SK.bind(self, "timer", lambda: parent.set_show_timer(not parent.show_timer))
        # los fotogramas clave son de la biblioteca: se leen y se guardan en la
        # ventana principal, y Ctrl+Z los deshace tambien desde aqui
        if hasattr(parent, "marks_of"):
            self.pane.marks_for = parent.marks_of
            self.pane.on_marks_changed = parent.set_video_marks
            self.pane.reviews_for = parent.reviews_of
            self.pane.on_reviews_changed = parent.set_video_reviews
            self.pane.on_export_review = parent.export_video_review
            if hasattr(parent, "export_video_annotated"):
                self.pane.on_export_review_video = parent.export_video_annotated
            if hasattr(parent, "touch"):
                self.pane.on_prefs_changed = parent.touch
            QShortcut(QKeySequence.StandardKey.Undo, self, lambda: self._history(parent.undo))
            QShortcut(QKeySequence.StandardKey.Redo, self, lambda: self._history(parent.redo))

        QShortcut(QKeySequence(Qt.Key.Key_Right), self, lambda: self.step(1))
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, lambda: self.step(-1))
        # con un video o un GIF, espacio es reproducir / pausar; con una imagen, pasar
        QShortcut(QKeySequence(Qt.Key.Key_Space), self,
                  lambda: self.pane.toggle_play()
                  if self.pane.showing_video or self.pane.showing_gif
                  else self.step(1))
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.close)
        QShortcut(QKeySequence("F"), self, self._toggle_full)
        QShortcut(QKeySequence("F11"), self, self._toggle_full)
        SK.bind(self, "fit", self.pane.fit)
        if compare_pair:
            self.pane.compare(compare_pair[0], compare_pair[1], opacity)
        else:
            self.load()

    def toggle_bank(self):
        """Muestra u oculta el banco de frases a la derecha de la imagen."""
        if self.bank is None:
            if not hasattr(self.host, "bank_store"):
                return
            self.bank = CommentBank(self.host.bank_store, self.host,
                                    lambda: self.pane.notes_box, self)
            self.split.addWidget(self.bank)
            ancho = self.width()
            if ancho < 1300 and not self.isFullScreen() and not self.isMaximized():
                self.resize(ancho + 520, self.height())
                ancho += 520
            self.split.setSizes([max(400, ancho - 540), 540])
            QTimer.singleShot(60, self.pane.fit)
            return
        self.bank.setVisible(not self.bank.isVisible())
        QTimer.singleShot(60, self.pane.fit)

    def _toggle_full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()
        QTimer.singleShot(60, self.pane.fit)

    def _history(self, fn):
        self.pane.flush_review()
        fn()
        if self.pane.showing_video:
            self.pane.refresh_marks()

    def done(self, r):
        self.pane.stop_video()                  # que no siga sonando al cerrar
        self.pane.stop_gif()
        if self.pane.notes_box is not None:     # lo escrito se guarda, y el editor se va
            self.pane.notes_box.commit()
            self.pane.notes_box.detach()
            host = self.pane.notes_box.host
            host.note_editors = [e for e in host.note_editors if e is not self.pane.notes_box]
        if hasattr(self.host, "tracker"):          # de vuelta, el tiempo al de la rejilla
            self.host.tracker.follow(self.host.note_target())
        super().done(r)

    def step(self, d: int):
        if self.paths and not self.pane.comparing:
            self.i = (self.i + d) % len(self.paths)
            self.load()

    def load(self):
        if not self.paths:
            return
        self.pane.prefix = "%d / %d   ·   " % (self.i + 1, len(self.paths))
        self.pane.show_path(self.paths[self.i], immediate=True)
        if hasattr(self.host, "tracker"):
            self.host.tracker.follow(self.paths[self.i])


# --------------------------------------------------------------------------- #
#  Fila de botones que se parte en dos si no cabe
# --------------------------------------------------------------------------- #
class WrapRow(QWidget):
    """Dos grupos de botones: en una fila si caben, y si no, uno encima de otro.

    Asi los botones no obligan a una ventana mas ancha que la pantalla: en
    macOS los botones son bastante mas anchos que en Windows, y en una fila no
    caben en un portatil. Y si ni asi caben, cada grupo baja a otra linea
    (FlowLayout). Con partible=False es siempre una fila de dos grupos. En la
    lista, un numero es un hueco en pixeles.
    """

    def __init__(self, izquierda: list, derecha: list, partible: bool = True):
        super().__init__()
        self.partible = partible
        self.grupos = []
        for piezas, a_la_derecha in ((izquierda, False), (derecha, True)):
            g = QWidget()
            # cada grupo fluye: si ni solo no cabe, baja a otra linea
            fila = FlowLayout(g, derecha=a_la_derecha)
            hueco = 0
            for pieza in piezas:
                if isinstance(pieza, int):
                    hueco = pieza
                else:
                    fila.add(pieza, hueco)
                    hueco = 0
            self.grupos.append(g)
        self.caja = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.caja.setContentsMargins(0, 0, 0, 0)
        for g in self.grupos:
            self.caja.addWidget(g)
        self._ajustar()

    def partida(self) -> bool:
        return self.caja.direction() == QBoxLayout.Direction.TopToBottom

    def _ajustar(self):
        if not self.partible:
            return
        minimos = [g.minimumSizeHint().width() for g in self.grupos]
        naturales = [g.sizeHint().width() for g in self.grupos]
        # el minimo es el del widget mas ancho: por debajo de la suma de los
        # grupos se parten en dos filas y, si aun no caben, cada grupo fluye
        if self.minimumWidth() != max(minimos):
            self.setMinimumWidth(max(minimos))
        cabe = self.width() >= sum(naturales) + self.caja.spacing()
        destino = (QBoxLayout.Direction.LeftToRight if cabe
                   else QBoxLayout.Direction.TopToBottom)
        if self.caja.direction() != destino:
            self.caja.setDirection(destino)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._ajustar()

    def event(self, e):
        # un boton que cambia de ancho (el texto de las marcas A y B) avisa asi
        if e.type() == QEvent.Type.LayoutRequest:
            self._ajustar()
        return super().event(e)


# --------------------------------------------------------------------------- #
#  Ventana principal
# --------------------------------------------------------------------------- #
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self._editors: dict = {}               # ruta -> editor abierto (ventana propia)
        self._panel = None                     # el editor de la vista previa (siempre a mano)
        self._closing = False
        self._committing = False               # guardando lo del editor: sin repetir
        self._muted: list = []                 # atajos callados mientras hay editor
        self._routers: list = []               # y los que reparten segun el foco
        self.edit_zones = clean_edit_zones(None)    # que va en cada zona del editor
        EditorDialog.on_smooth_changed = self.touch  # la estabilizacion del trazo se guarda
        self.edit_zone_widths = list(EDIT_ZONE_WIDTHS)
        self.setWindowTitle("%s %s" % (APP_NAME, VERSION))
        self.resize(1500, 900)
        self.image_exts = supported_exts()
        self.show_videos = False                     # la casilla "Videos", apagada
        self.exts = set(self.image_exts)

        self.folders: list[str] = []
        self.categories: list[dict] = []     # {name, color, images:[...]}
        self._index: dict[str, list[str]] = {}   # path -> colores (ver rebuild_index)
        self._tree_cache: dict[str, dict] = {}       # carpeta -> arbol
        self._files_cache: dict[tuple, list] = {}    # (carpeta, recursivo) -> rutas
        self.mark_a: str | None = None               # imagenes marcadas para
        self.mark_b: str | None = None               # comparar
        self.edits: dict[str, dict] = {}             # ruta -> receta de edicion
        self.video_marks: dict[str, list[int]] = {}  # ruta de video -> ms clave
        self.notes: dict[str, dict] = {}             # ruta -> {grade, comment}
        self.folders_done: set[str] = set()          # carpetas marcadas como corregidas
        self.folder_comments: dict[str, str] = {}    # comentario general de cada alumno
        self.folders_auto: set[str] = set()          # carpetas que ya se marcaron solas una vez
        self.video_reviews: dict[str, list[dict]] = {}   # ruta de video -> anotaciones
        self.note_editors: list = []                 # los editores de notas abiertos
        self.note_font = 0                           # pt de la letra del comentario; 0: la de siempre
        self.note_heights = dict(NOTE_HEIGHTS)       # alto de la caja del comentario
        self.pdf_before_after = {"on": False, "labels": list(BEFORE_AFTER_LABELS)}
        self.pdf_affixes = ["", ""]                  # prefijo y sufijo de los PDF por alumno
        self.removed: set[str] = set()               # quitados de DriloBoard (no del disco)
        self.bank_store = PhraseBank(BANK_FILE)      # frases hechas para comentar
        self.bank_window: BankWindow | None = None
        self._bank_state: dict = {}
        self._active_note = None                     # el editor de nota que tocaste ultimo
        self.ai_control = True                       # dejar que una IA la maneje (MCP)
        self.mcp: McpServer | None = None            # lo pone main(): las pruebas no escuchan
        self._mcp_dialog = None
        self.times: dict[str, list] = {}             # ruta -> tramos de correccion
        self.tracker = TimeTracker(self)             # el cronometro (apagado al empezar)
        self.show_timer = True                       # el reloj abierto o plegado
        self._activity = ActivityFilter(self.tracker)
        QApplication.instance().installEventFilter(self._activity)
        self.show_notes = True                       # verlas u ocultarlas (Ctrl+G)
        self.preview_notes = True                    # barra de nota bajo la vista previa
        self.viewer_notes = True                     # y en la ventana grande
        self.export_dir = ""
        self._undo: list = []
        self._redo: list = []
        self.recursive = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(700)
        self._save_timer.timeout.connect(self.save_state)

        # la cache de disco no puede crecer para siempre: se poda al arrancar,
        # en segundo plano para que no retrase la apertura
        self._prune_signals = PruneSignals()
        self._prune_signals.done.connect(self.on_pruned,
                                         Qt.ConnectionType.QueuedConnection)
        # piscina propia: al cerrar hay que esperarla, o emitiria sobre una
        # ventana ya destruida
        self._prune_pool = QThreadPool(self)
        self._prune_pool.setMaxThreadCount(1)
        self._prune_pool.start(PruneTask(self._prune_signals))

        # el tema va antes de montar nada, para que los iconos nazcan ya bien
        apply_theme(self._saved_theme() or system_theme())
        self._build_ui()
        self._build_menu()
        self._missing_at_start: list[str] = []
        self._damaged_copy: str | None = None
        self._backed_up = False                 # biblioteca.json.bak, una vez por sesion
        self.load_state()
        self.fit_to_screen()
        self.refresh_folders(expand_roots=True)
        self.refresh_categories()
        self.refresh_images()
        if self._missing_at_start:
            n = len(self._missing_at_start)
            self.statusBar().showMessage(
                "%d folder(s) not found (unplugged drive or cloud folder not synced). "
                "They stay in the library: connect them and press Refresh." % n, 15000)

    def _library_damaged(self, error: Exception):
        """biblioteca.json no se puede leer. No se pisa: se aparta una copia
        con otro nombre antes de que el primer guardado la sobrescriba."""
        # biblioteca.json.damaged-<fecha>: el .gitignore ya cubre biblioteca.json.*
        destino = STATE_FILE.with_name(
            "%s.damaged-%s" % (STATE_FILE.name, time.strftime("%Y%m%d-%H%M%S")))
        try:
            shutil.copy2(STATE_FILE, destino)
            self._damaged_copy = str(destino)
        except OSError:
            self._damaged_copy = None
        texto = ("The library file could not be read:\n%s\n\n%s" % (
            error, "A copy of it was kept as:\n%s\n\nDriloBoard starts empty; the copy "
            "is not touched." % destino if self._damaged_copy else
            "DriloBoard starts empty."))
        caja = QMessageBox(QMessageBox.Icon.Warning, APP_NAME, texto,
                           QMessageBox.StandardButton.Ok, self)
        caja.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        QTimer.singleShot(0, caja.open)         # sin bloquear el arranque

    # ---------------- interfaz -------------------------------------------- #
    def _build_ui(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.side_left = SidePanel(self._build_left(), "FOLDERS", "left")
        self.side_right = SidePanel(self._build_right(), "SEARCH & CATEGORIES", "right")
        splitter.addWidget(self.side_left)
        splitter.addWidget(self._build_center())
        splitter.addWidget(self.side_right)
        splitter.setSizes([260, 940, 300])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        # el centro nunca se cierra del todo, y los laterales se pliegan con su
        # riel, no arrastrando hasta que desaparecen
        for i in range(3):
            splitter.setCollapsible(i, False)
        self.splitter = splitter
        for panel in (self.side_left, self.side_right):
            panel.toggled.connect(self._on_side_toggled)
            # el riel pasa por la ventana, que es quien reparte el ancho
            panel.requested.connect(lambda on, p=panel: self.set_side_open(p, on))
        self.setCentralWidget(splitter)
        self.statusBar().showMessage("Drop folders on the left-hand column to begin")

        for n in range(1, 10):
            SK.bind(self, "assign_%d" % n, lambda i=n - 1: self.assign_to_index(i))

    @staticmethod
    def section(texto: str) -> QLabel:
        et = QLabel(texto)
        et.setProperty("role", "section")
        return et

    def _build_left(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 3, 6)
        lay.addWidget(self.section("FOLDERS"))

        row = FlowLayout(llenar=True)
        b_add = QPushButton("  Add…")
        themed(b_add, std="SP_DirOpenIcon")
        b_add.clicked.connect(self.pick_folders)
        b_del = QPushButton("  Remove")
        themed(b_del, std="SP_DialogDiscardButton")
        b_del.clicked.connect(self.remove_folders)
        b_upd = QPushButton("  Refresh")
        themed(b_upd, std="SP_BrowserReload")
        b_upd.setToolTip("Re-read the folders from disk (%s)" % SK.text("refresh"))
        b_upd.clicked.connect(self.rescan)
        row.addWidget(b_add)
        row.addWidget(b_del)
        row.addWidget(b_upd)
        lay.addLayout(row)
        SK.bind(self, "refresh", self.rescan)
        SK.listeners.append(lambda: b_upd.setToolTip(keys_text(
            "Re-read the folders from disk (%s)" % SK.text("refresh"))))

        orden = QHBoxLayout()
        orden.addWidget(QLabel("Sort:"))
        self.cmb_folder_order = self._order_combo(self.on_folder_order)
        orden.addWidget(self.cmb_folder_order, 1)
        lay.addLayout(orden)

        self.chk_recursive = QCheckBox("Include subfolders")
        themed(self.chk_recursive, icon="subfolders")
        self.chk_recursive.toggled.connect(self.on_recursive)
        lay.addWidget(self.chk_recursive)

        self.folder_tree = FolderTree()
        self.folder_tree.setItemDelegate(FolderDelegate(self.folder_tree))
        self.folder_tree.foldersDropped.connect(self.add_folders)
        self.folder_tree.reorderRequested.connect(self.reorder_folders)
        self.folder_tree.itemSelectionChanged.connect(self.refresh_images)
        self.folder_tree.itemChanged.connect(self.on_folder_checked)
        self.folder_tree.setAlternatingRowColors(True)
        lay.addWidget(self.folder_tree, 1)

        # lo corregido de la carpeta elegida: archivos con nota y alumnos completos
        self.lbl_progress = QLabel()
        self.lbl_progress.setWordWrap(True)
        self.lbl_progress.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.lbl_progress)

        self.folder_tree.placeholder = ("Drop folders here",
            "With none selected you see them all. Picking a folder includes its "
            "subfolders. Drag folders onto each other to reorder.")
        return w

    def _build_center(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(3, 6, 3, 6)

        # las casillas bajan a otra linea si la ventana se estrecha
        top = QHBoxLayout()
        self.lbl_count = QLabel("0 images")
        top.addWidget(self.lbl_count, 0, Qt.AlignmentFlag.AlignTop)
        bar = FlowLayout(hspace=14, derecha=True)
        top.addLayout(bar, 1)

        self.chk_preview = QCheckBox("Preview below")
        themed(self.chk_preview, icon="preview")
        self.chk_preview.setToolTip("Show the selected image under the thumbnails (V)")
        self.chk_preview.toggled.connect(self.on_preview_toggled)
        bar.addWidget(self.chk_preview)

        self.chk_unassigned = QCheckBox("Uncategorised only")
        themed(self.chk_unassigned, icon="untagged")
        self.chk_unassigned.toggled.connect(self.refresh_images)
        bar.addWidget(self.chk_unassigned)

        self.chk_removed = QCheckBox("Show removed")
        themed(self.chk_removed, icon="removed")
        self.chk_removed.setToolTip("Also show the files you removed from DriloBoard, marked "
                                    "with a red X. Right-click one to recover it")
        self.chk_removed.toggled.connect(self.refresh_images)
        bar.addWidget(self.chk_removed)

        self.chk_videos = QCheckBox("Videos")
        themed(self.chk_videos, icon="film")
        if HAS_VIDEO:
            self.chk_videos.setToolTip("Also look for video files (mp4, mov, webm, mkv, "
                                       "avi…) and play them in the preview")
        else:
            self.chk_videos.setEnabled(False)
            self.chk_videos.setToolTip("Video needs Qt's multimedia module:\n"
                                       "pip install PySide6-Addons")
        self.chk_videos.toggled.connect(self.on_videos)
        bar.addWidget(self.chk_videos)

        self.chk_autoplay = QCheckBox("Autoplay")
        themed(self.chk_autoplay, icon="autoplay")
        self.chk_autoplay.setToolTip("Play a video as soon as you click it")
        self.chk_autoplay.setEnabled(HAS_VIDEO)
        self.chk_autoplay.toggled.connect(self.set_autoplay)
        bar.addWidget(self.chk_autoplay)

        self.chk_names = QCheckBox("Names")
        themed(self.chk_names, icon="text")
        self.chk_names.setChecked(True)
        self.chk_names.toggled.connect(self.on_names)
        bar.addWidget(self.chk_names)

        self.chk_blind = QCheckBox("Blind")
        themed(self.chk_blind, icon="eye_off")
        self.chk_blind.toggled.connect(self.set_blind)
        bar.addWidget(self.chk_blind)

        self.chk_notes = QCheckBox("Grades")
        themed(self.chk_notes, icon="grade")
        self.chk_notes.setChecked(True)
        self.chk_notes.toggled.connect(self.set_show_notes)
        bar.addWidget(self.chk_notes)

        self.chk_time = QCheckBox("Time")
        themed(self.chk_time, icon="clock")
        self.chk_time.setToolTip("Count the marking time of each file and student: it starts "
                                 "when you click a file and stops after %d minutes without "
                                 "touching anything. Library \u25b8 Marking time\u2026 shows the "
                                 "record." % (IDLE_SECONDS // 60))
        self.chk_time.toggled.connect(self.set_track_time)
        bar.addWidget(self.chk_time)

        tam = QWidget()                 # "Size" y su barra van juntas
        tam_lay = QHBoxLayout(tam)
        tam_lay.setContentsMargins(0, 0, 0, 0)
        tam_lay.addWidget(QLabel("Size"))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(64, 420)
        self.slider.setValue(160)
        self.slider.setFixedWidth(180)
        self.slider.valueChanged.connect(self.on_icon_size)
        tam_lay.addWidget(self.slider)
        bar.addWidget(tam)
        lay.addLayout(top)

        self.model = ThumbModel(self)
        self.model.edit_for = self.edit_of
        self.model.note_for = self.visible_note_of
        self.view = QListView()
        self.view.setModel(self.model)
        self.view.setItemDelegate(
            ThumbDelegate(self.colors_for_path, self.mark_of, self.is_edited,
                          self.view, note_of=self.visible_note_of,
                          removed_of=lambda p: p in self.removed))
        self.view.setViewMode(QListView.ViewMode.IconMode)
        self.view.setResizeMode(QListView.ResizeMode.Adjust)
        self.view.setMovement(QListView.Movement.Static)
        self.view.setUniformItemSizes(True)
        self.view.setWordWrap(True)
        self.view.setSpacing(6)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.image_menu)
        self.folder_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.folder_tree.customContextMenuRequested.connect(self.folder_menu)
        self.view.doubleClicked.connect(self.on_grid_double_click)
        self.view.installEventFilter(self)          # 1-9: la nota de lo elegido
        # al cambiar el ancho, las miniaturas se reajustan para llenarlo
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(60)
        self._fit_timer.timeout.connect(self._refit_thumbs)
        self.view.viewport().installEventFilter(self)
        # el cronometro empieza con un clic o un doble clic en un archivo
        self.view.clicked.connect(lambda i: self.tracker.file_clicked(i.data(PATH_ROLE)))
        self.view.doubleClicked.connect(lambda i: self.tracker.file_clicked(i.data(PATH_ROLE)))
        themed(self.view, css="QListView{background:%(grid)s;} "
                           "QListView::item{color:%(grid_text)s;}")
        self.view.selectionModel().currentChanged.connect(self.on_current_image)
        # la imagen elegida se puede dibujar ya en la vista previa
        self._panel_timer = QTimer(self)
        self._panel_timer.setSingleShot(True)
        self._panel_timer.setInterval(150)      # pasando rapido con las flechas, no
        self._panel_timer.timeout.connect(self._sync_panel)
        self.view.selectionModel().currentChanged.connect(lambda *_: self._panel_timer.start())
        self.view.selectionModel().currentChanged.connect(self.sync_note_panel)
        self.view.selectionModel().currentChanged.connect(
            lambda i, _a: self.tracker.follow(i.data(PATH_ROLE) if i.isValid() else None))
        self.view.selectionModel().selectionChanged.connect(self.on_selection_changed)

        self.preview = PreviewPane()
        self.preview.edit_for = self.preview_edit_of
        self.preview.note_for = self.visible_note_of
        self.preview.attach_notes(self, self.preview_notes)
        self.preview.on_notes_toggled = self._remember_preview_notes
        self._before = False
        HoldKey("before", self, self.set_before)
        self.preview.marks_for = self.marks_of
        self.preview.on_marks_changed = self.set_video_marks
        self.preview.reviews_for = self.reviews_of
        self.preview.on_reviews_changed = self.set_video_reviews
        self.preview.on_export_review = self.export_video_review
        self.preview.on_export_review_video = self.export_video_annotated
        self.preview.on_prefs_changed = self.touch
        self.preview.openBig.connect(self.open_viewer_current)
        self.preview.on_mode_changed = self._sync_panel
        self.preview.hide()

        self.center_split = QSplitter(Qt.Orientation.Vertical)
        self.center_split.addWidget(self.view)
        self.center_split.addWidget(self.preview)
        self.center_split.setStretchFactor(0, 3)
        self.center_split.setStretchFactor(1, 4)
        self.center_split.setCollapsible(0, False)
        lay.addWidget(self.center_split, 1)
        self.apply_icon_size(160)
        SK.bind(self, "preview", self.chk_preview.toggle)
        SK.bind(self, "fit", self.preview.fit)
        SK.bind(self, "compare", self.compare_selected)
        SK.bind(self, "mark_a", lambda: self.mark_image("A"))
        SK.bind(self, "mark_b", lambda: self.mark_image("B"))
        SK.bind(self, "edit", self.edit_current)
        SK.bind(self, "note", self.focus_note)
        SK.bind(self, "grade_reset", self.reset_grade)
        SK.bind(self, "search", self.focus_search)
        QShortcut(QKeySequence.StandardKey.Undo, self, self.undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, self.redo)
        extra_redo_shortcut(self, self.redo)

        b_all = QPushButton("  All")
        themed(b_all, icon="select_all")
        b_all.clicked.connect(self.view.selectAll)
        b_none = QPushButton("  None")
        themed(b_none, icon="select_none")
        b_none.clicked.connect(self.view.clearSelection)
        self.b_mark_a = QPushButton("  Mark A")
        themed(self.b_mark_a, icon="mark_a")
        self.b_mark_a.setToolTip("Mark the chosen image as A (key A)")
        self.b_mark_a.clicked.connect(lambda: self.mark_image("A"))
        self.b_mark_b = QPushButton("  Mark B")
        themed(self.b_mark_b, icon="mark_b")
        self.b_mark_b.setToolTip("Mark the chosen image as B (key B)")
        self.b_mark_b.clicked.connect(lambda: self.mark_image("B"))
        self.lbl_marks = QLabel("")
        themed(self.lbl_marks, css="color:%(dim)s; font-size:11px;")
        # la nota media de lo seleccionado (con dos o mas)
        self.lbl_avg = QLabel("")
        self.lbl_avg.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_avg.hide()
        self.b_compare = QPushButton("  Compare A/B")
        themed(self.b_compare, icon="compare")
        self.b_compare.setToolTip("Overlay A and B with an opacity slider (C)")
        self.b_compare.setEnabled(False)
        self.b_compare.clicked.connect(self.compare_selected)
        self.b_edit = QPushButton("  Edit…")
        themed(self.b_edit, icon="pencil")
        self.b_edit.setToolTip("Crop, flip, rotate, draw, adjust (E)")
        self.b_edit.clicked.connect(self.edit_current)
        self.b_export = QPushButton("  Export…")
        themed(self.b_export, std="SP_DialogSaveButton")
        self.b_export.setToolTip("Save the selected images with their edits applied, "
                                 "as image files or as a PDF")
        menu_export = QMenu(self.b_export)
        menu_export.addAction("Images with the edits applied\u2026", self.export_selected)
        menu_export.addAction("PDF, one image per page\u2026", self.export_selected_pdf)
        menu_export.addAction("One PDF per folder (per student)\u2026", self.export_folders_pdf)
        self.b_export.setMenu(menu_export)
        self.b_assign = QPushButton("  Assign to selected category")
        themed(self.b_assign, icon="assign")
        self.b_assign.setProperty("primary", True)
        self.b_assign.clicked.connect(self.assign_selected)
        self.button_row = WrapRow(
            [b_all, b_none, 12, self.b_mark_a, self.b_mark_b, self.b_compare,
             self.lbl_marks, 8, self.lbl_avg],
            [self.b_edit, self.b_export, 12, self.b_assign])
        lay.addWidget(self.button_row)
        self.update_marks()
        return w

    def _build_right(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(3, 6, 6, 6)
        lay.addWidget(self.section("SEARCH FILES"))
        self.search_box = QLineEdit()
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setPlaceholderText("File or folder name…")
        self.search_box.textChanged.connect(lambda _t: self._search_timer.start())
        self.search_box.returnPressed.connect(self.search_enter)
        lay.addWidget(self.search_box)
        self.chk_search_all = QCheckBox("In all the folders")
        themed(self.chk_search_all, icon="folder")
        self.chk_search_all.setChecked(True)
        self.chk_search_all.setToolTip(
            "On: looks in every folder you added, whatever is selected.\n"
            "Off: only filters what the grid shows now.")
        self.chk_search_all.toggled.connect(lambda _on: self.refresh_images())
        lay.addWidget(self.chk_search_all)
        self._search_timer = QTimer(self)               # espera a que pares de escribir
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(self.refresh_images)
        self.sync_search_ui()
        lay.addSpacing(6)
        lay.addWidget(self.section("CATEGORIES"))

        row = FlowLayout(llenar=True)
        b_new = QPushButton("  New")
        themed(b_new, icon="category")
        b_new.clicked.connect(self.new_category)
        b_sub = QPushButton("  Subcategory")
        themed(b_sub, icon="subcategory")
        b_sub.setToolTip("Create inside the selected category")
        b_sub.clicked.connect(self.new_subcategory)
        row.addWidget(b_new)
        row.addWidget(b_sub)
        lay.addLayout(row)

        row = FlowLayout(llenar=True)
        b_ren = QPushButton("  Rename")
        themed(b_ren, icon="rename")
        b_ren.clicked.connect(self.rename_category)
        b_del = QPushButton("  Delete")
        themed(b_del, std="SP_TrashIcon")
        b_del.clicked.connect(self.delete_category)
        row.addWidget(b_ren)
        row.addWidget(b_del)
        lay.addLayout(row)

        orden = QHBoxLayout()
        orden.addWidget(QLabel("Sort:"))
        self.cmb_cat_order = self._order_combo(self.on_category_order)
        orden.addWidget(self.cmb_cat_order, 1)
        lay.addLayout(orden)

        self.chk_only_cat = QCheckBox("Show this category only")
        themed(self.chk_only_cat, icon="category")
        self.chk_only_cat.toggled.connect(self.refresh_images)
        lay.addWidget(self.chk_only_cat)

        self.cat_tree = CategoryTree()
        self.cat_tree.imagesDropped.connect(self.assign_paths)
        self.cat_tree.reorderRequested.connect(self.reorder_categories)
        self.cat_tree.itemSelectionChanged.connect(self.on_category_selected)
        self.cat_tree.itemDoubleClicked.connect(lambda *_: self.chk_only_cat.setChecked(True))
        lay.addWidget(self.cat_tree, 1)
        self.note_panel = self._build_note_panel()
        lay.addSpacing(6)
        lay.addWidget(self.note_panel)

        def pista():
            self.cat_tree.placeholder = ("No categories yet",
                "Create one with New, then drag thumbnails onto it or press "
                "%s ... %s. Drag a category onto another to nest it."
                % (SK.text("assign_1"), SK.text("assign_9")))
            self.cat_tree.viewport().update()
        pista()
        SK.listeners.append(pista)
        return w

    def _build_note_panel(self) -> QWidget:
        """Nota (0-10) y comentario del archivo elegido en la rejilla."""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.section("GRADE & COMMENT"))
        self.note_editor = NoteEditor(self)
        lay.addWidget(self.note_editor)
        self.b_export_notes = QPushButton("  Export to a document…")
        themed(self.b_export_notes, std="SP_DialogSaveButton")
        self.b_export_notes.setToolTip("PDF, spreadsheet or Word with the grades and comments "
                                       "of the files in view")
        self.b_export_notes.clicked.connect(self.export_notes)
        lay.addWidget(self.b_export_notes)
        # nombres cortos, de cuando el panel era parte de la ventana
        ed = self.note_editor
        self.spn_grade, self.txt_comment = ed.spn, ed.txt
        self.b_note_clear, self.b_copy_comment = ed.b_clear, ed.b_copy
        self.lbl_note_file, self._note_timer = ed.lbl_file, ed.timer
        return w

    # ---------------- nota y comentario ----------------------------------- #
    def note_of(self, path: str | None) -> dict | None:
        return self.notes.get(path) if path else None

    def visible_note_of(self, path: str | None) -> dict | None:
        """Lo que se pinta: nada si estan ocultas (para proyectar en clase)."""
        return self.note_of(path) if self.show_notes else None

    def set_show_notes(self, on: bool):
        """Ensena u oculta notas y comentarios en todas partes, panel incluido.
        Ocultar no borra nada: solo deja de verse."""
        on = bool(on)
        self.commit_note()
        self.show_notes = on
        self.update_folder_labels()
        for w in (self.chk_notes, self.act_notes):
            if w.isChecked() != on:
                w.blockSignals(True)
                w.setChecked(on)
                w.blockSignals(False)
        self.note_panel.setVisible(on)
        self.update_average()
        foco = QApplication.focusWidget()
        if not on and foco is not None and self.note_panel.isAncestorOf(foco):
            self.view.setFocus()                # que no se quede escribiendo a ciegas
        for e in self.live_note_editors():
            pane = getattr(e, "pane", None)
            if pane is not None:
                pane.sync_notes_ui()
        self.view.viewport().update()
        self.preview.refresh_note()
        self.touch()

    def _remember_preview_notes(self, visible: bool):
        self.preview_notes = visible
        self.touch()

    def _sync_notes_tip(self):
        self.chk_notes.setToolTip("Show or hide grades and comments everywhere (%s). "
                                  "Hiding them deletes nothing." % SK.text("show_notes"))

    def set_blind(self, on: bool):
        """Modo ciego: ningun nombre de archivo a la vista, para corregir sin saber
        de quien es cada trabajo. No cambia nada guardado; solo deja de verse."""
        on = bool(on)
        apply_blind(on)
        for w in (self.chk_blind, self.act_blind):
            if w.isChecked() != on:
                w.blockSignals(True)
                w.setChecked(on)
                w.blockSignals(False)
        self.chk_names.setEnabled(not on)       # sus nombres no salen, esten como esten
        if hasattr(self, "search_box"):
            self.sync_search_ui()
            if self.search_box.text().strip():
                self.refresh_images()           # una busqueda en marcha se aparta
        self.model.names_changed()
        self.apply_icon_size(self.slider.value())   # la rejilla no deja hueco al nombre
        self.update_marks()
        self.preview.refresh_names()
        for e in self.live_note_editors():
            e.show_file_label()
            pane = getattr(e, "pane", None)
            if pane is not None:
                pane.refresh_names()
        self.view.viewport().update()
        self.touch()

    def _sync_blind_tip(self):
        self.chk_blind.setToolTip(
            "Blind marking (%s): no file name shows anywhere, so you grade the "
            "work without knowing whose it is. Nothing is renamed; exports and "
            "folder names are not changed." % SK.text("blind"))

    @property
    def _note_path(self) -> str | None:
        return self.note_editor.path

    def load_note_panel(self, path: str | None):
        """Ensena en el panel de la derecha lo guardado de 'path'."""
        self.note_editor.load(path)

    def note_target(self) -> str | None:
        """El archivo del panel: el que tiene el foco en la rejilla."""
        idx = self.view.currentIndex()
        return idx.data(PATH_ROLE) if idx.isValid() else None

    def sync_note_panel(self, *_):
        """El panel sigue al archivo elegido en la rejilla; y la caja general de
        cada editor, a la carpeta elegida cuando no hay archivo."""
        self.note_editor.set_path(self.note_target())
        for e in self.live_note_editors():
            e.sync_general()

    # ---------------- comentario general de cada alumno ------------------- #
    def student_of_folder(self, carpeta: str) -> str:
        """El alumno de una carpeta: ella misma, o la de la clase de la que cuelga."""
        return folder_groups([os.path.join(carpeta, "_")], self.folders or [])[0][0]

    def general_target(self, path: str | None) -> str | None:
        """De quien es el comentario general: el alumno del archivo o, sin
        archivo, el de la unica carpeta elegida en la columna."""
        if path:
            return self.student_of(path)
        tree = getattr(self, "folder_tree", None)
        if tree is None:
            return None
        sel = [it.data(0, Qt.ItemDataRole.UserRole)
               for it in tree.all_items() if it.isSelected()]
        return self.student_of_folder(sel[0]) if len(sel) == 1 else None

    def folder_comment_of(self, carpeta: str | None) -> str:
        return self.folder_comments.get(carpeta, "") if carpeta else ""

    def store_folder_comment(self, carpeta: str, texto: str, origen=None):
        if texto == self.folder_comment_of(carpeta):
            return
        self.push_undo("general comment" if _blind else
                       "general comment of %s" % os.path.basename(os.path.normpath(carpeta)))
        if texto.strip():
            self.folder_comments[carpeta] = texto
        else:
            self.folder_comments.pop(carpeta, None)
        for e in self.live_note_editors():
            if e is not origen and e.gen_folder == carpeta:
                e.load_general()
        self.touch()

    # ---------------- tiempo de correccion -------------------------------- #
    def set_track_time(self, on: bool):
        on = bool(on)
        if on != self.tracker.enabled:
            self.tracker.set_enabled(on)
            if on:
                self.statusBar().showMessage(
                    "Marking time on: click a file to start. It stops after %d minutes "
                    "without touching anything." % (IDLE_SECONDS // 60), 6000)
            self.touch()
        for w in (getattr(self, "act_track", None), getattr(self, "chk_time", None)):
            if w is not None and w.isChecked() != on:
                w.setChecked(on)

    def set_show_timer(self, on: bool):
        self.show_timer = bool(on)
        if hasattr(self, "act_timer") and self.act_timer.isChecked() != self.show_timer:
            self.act_timer.setChecked(self.show_timer)
        self.tracker.changed.emit()
        self.touch()

    def student_of(self, path: str) -> str:
        """La carpeta del alumno de un archivo (la que cuelga de la de la clase)."""
        return folder_groups([path], self.folders or [])[0][0]

    def student_seconds(self, carpeta: str) -> float:
        rutas = set(self.times) | ({self.tracker.path} if self.tracker.path else set())
        return sum(self.tracker.seconds(p) for p in rutas if self.student_of(p) == carpeta)

    def adjust_time(self, path: str, segundos: int):
        """Suma (o quita) tiempo a mano; nunca deja el total por debajo de 0."""
        actual = time_total(self.times.get(path))
        segundos = max(-actual, int(segundos))
        if segundos:
            self.times.setdefault(path, []).append([int(time.time()), segundos, "m"])
            self.touch()
            self.tracker.changed.emit()

    def clear_times(self, paths):
        for p in paths:
            self.times.pop(p, None)
        self.touch()
        self.tracker.changed.emit()

    def show_time_report(self):
        TimeReport(self).exec()

    def note_focused(self, editor):
        self._active_note = editor

    def active_note_editor(self):
        """Donde escribe el banco: el editor de nota que tocaste ultimo."""
        ed = self._active_note
        if ed is not None and ed in self.live_note_editors() \
                and not isinstance(ed.window(), ImageViewer):
            return ed
        return self.note_editor

    def toggle_bank(self, editor=None):
        """El boton Phrases: en la ventana grande abre su panel; si no, la ventana."""
        ventana = editor.window() if editor is not None else QApplication.activeWindow()
        if isinstance(ventana, ImageViewer):
            ventana.toggle_bank()
            return
        if editor is not None:
            self._active_note = editor
        if self.bank_window is not None and self.bank_window.isVisible():
            self.bank_window.close()
        else:
            self.show_bank()

    def show_bank(self):
        if self.bank_window is None:
            self.bank_window = BankWindow(self)
            st = self._bank_state
            g = st.get("geometry")
            if isinstance(g, list) and len(g) == 4:
                self.bank_window.setGeometry(*g)
            else:                                    # al lado de la ventana principal
                geo = self.frameGeometry()
                self.bank_window.move(max(0, geo.right() - self.bank_window.width() - 40),
                                      geo.top() + 60)
            self.bank_window.chk_top.setChecked(bool(st.get("on_top")))
        self.bank_window.show()
        self.bank_window.raise_()
        self.bank_window.activateWindow()
        self.touch()

    def bank_state(self) -> dict:
        w = self.bank_window
        if w is None:
            return dict(self._bank_state, visible=False) if self._bank_state else {}
        g = w.geometry()
        return {"visible": w.isVisible(), "geometry": [g.x(), g.y(), g.width(), g.height()],
                "on_top": w.chk_top.isChecked()}

    def note_font_pt(self) -> int:
        return getattr(self, "note_font", 0)

    def set_note_font(self, pt: int, guardar: bool = True):
        lo, hi = NOTE_FONT_RANGE
        self.note_font = max(lo, min(hi, int(pt)))
        for e in self.live_note_editors():
            e.apply_font(self.note_font)
        if guardar:
            self.touch()

    def bump_note_font(self, paso: int):
        """Mas grande o mas pequena, en todas las cajas de comentario."""
        actual = self.note_font or int(round(QApplication.font().pointSizeF())) or 13
        self.set_note_font(actual + paso)

    def note_height(self, compact: bool) -> int:
        return getattr(self, "note_heights", NOTE_HEIGHTS)[bool(compact)]

    def set_note_height(self, compact: bool, h: int, guardar: bool = True):
        """El tirador de cualquier caja cambia todas las del mismo tipo.
        h < 0: el alto de siempre."""
        compact = bool(compact)
        lo, hi = NOTE_HEIGHT_RANGE
        h = NOTE_HEIGHTS[compact] if h < 0 else max(lo, min(hi, int(h)))
        self.note_heights[compact] = h
        for e in self.live_note_editors():
            if e.compact == compact:
                e.txt.setFixedHeight(h)
                e.size_general(h)
        if guardar:
            self.touch()

    def live_note_editors(self) -> list:
        vivos = []
        for e in self.note_editors:
            try:
                e.isVisible()               # el de una ventana grande ya cerrada, fuera
                vivos.append(e)
            except RuntimeError:
                pass
        self.note_editors = vivos
        return vivos

    def commit_note(self):
        """Guarda lo escrito y aun pendiente en cualquier editor de notas."""
        for e in self.live_note_editors():
            e.commit()
        self.preview.flush_review()         # y el comentario de un fotograma, si lo hay

    def detach_note_editors(self):
        for e in self.live_note_editors():
            e.detach()

    def reload_note_editors(self):
        """Tras deshacer o importar: cada editor vuelve a ensenar su archivo."""
        for e in self.live_note_editors():
            pane = getattr(e, "pane", None)
            e.load(pane.note_path() if pane is not None else self.note_target())

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.Resize and getattr(self, "view", None) is not None \
                and obj is self.view.viewport():
            self._fit_timer.start()
        if obj is getattr(self, "view", None) and e.type() == QEvent.Type.KeyPress:
            mods = e.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            if mods == Qt.KeyboardModifier.NoModifier and \
                    Qt.Key.Key_1 <= e.key() <= Qt.Key.Key_9:
                self.grade_selected(e.key() - Qt.Key.Key_0)
                return True
            if mods == Qt.KeyboardModifier.NoModifier and \
                    e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self.remove_selected()
                return True
        return super().eventFilter(obj, e)

    def remove_selected(self, paths=None):
        """Quita archivos de DriloBoard: dejan de verse, pero siguen en su
        carpeta. Se deshace con Ctrl+Z y se recuperan en Library."""
        self.commit_note()
        paths = [p for p in (paths if paths is not None else self.selected_images())
                 if p not in self.removed]
        if not paths:
            return
        self.push_undo(with_name("remove", paths[0]) if len(paths) == 1
                       else "remove %d files" % len(paths))
        for p in (self.mark_a, self.mark_b):
            if p in paths:
                self.clear_marks()
                break
        self.removed |= set(paths)
        fila = self.view.currentIndex().row()
        self.refresh_folders()
        self.refresh_images()
        if self.model.rowCount():               # sigues por donde ibas
            self.view.setCurrentIndex(self.model.index(min(max(fila, 0),
                                                           self.model.rowCount() - 1)))
        self.touch()
        self.statusBar().showMessage(
            "%s removed from DriloBoard (not from the disk). %s undoes it; Library \u25b8 "
            "Removed files brings them back." % (
                shown_name(paths[0]) if len(paths) == 1 else "%d files" % len(paths),
                keys_text("Ctrl+Z")), 8000)

    def restore_removed(self, paths):
        paths = [p for p in paths if p in self.removed]
        if not paths:
            return
        self.push_undo("bring back %d file%s" % (len(paths), "" if len(paths) == 1 else "s"))
        self.removed -= set(paths)
        self.refresh_folders()
        self.refresh_images()
        self.touch()

    def show_removed(self):
        """Los quitados de DriloBoard, para traerlos de vuelta."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Removed files")
        dlg.resize(560, 420)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Files removed from DriloBoard. They are still on the disk; "
                             "bring back the ones you want to see again."))
        lista = QListWidget()
        lista.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for p in sorted(self.removed, key=natural_key):
            it = QListWidgetItem("%s   \u2014   %s" % (
                shown_name(p) or "(name hidden)", os.path.basename(os.path.dirname(p))))
            it.setData(Qt.ItemDataRole.UserRole, p)
            if not os.path.exists(p):
                it.setForeground(QColor(theme_color("dim")))
                it.setToolTip("This file is no longer on the disk")
            elif not _blind:
                it.setToolTip(p)
            lista.addItem(it)
        lay.addWidget(lista, 1)
        if not self.removed:
            lay.addWidget(QLabel("<i>Nothing removed.</i>"))
        fila = QHBoxLayout()
        b_sel = QPushButton("Bring back the selected")
        b_todos = QPushButton("Bring back all")
        b_cerrar = QPushButton("Close")
        b_sel.clicked.connect(lambda: (self.restore_removed(
            [it.data(Qt.ItemDataRole.UserRole) for it in lista.selectedItems()]),
            [lista.takeItem(lista.row(it)) for it in lista.selectedItems()]))
        b_todos.clicked.connect(lambda: (self.restore_removed(list(self.removed)), lista.clear()))
        b_cerrar.clicked.connect(dlg.accept)
        for b in (b_sel, b_todos):
            b.setEnabled(bool(self.removed))
            fila.addWidget(b)
        fila.addStretch(1)
        fila.addWidget(b_cerrar)
        lay.addLayout(fila)
        dlg.exec()

    def grade_selected(self, nota: float):
        """Pone esa nota a los archivos elegidos (un solo paso de deshacer)."""
        if not self.show_notes:
            self.statusBar().showMessage("Grades are hidden: %s shows them."
                                         % SK.text("show_notes"), 5000)
            return
        self.commit_note()
        sel = self.selected_images() or ([self.note_target()] if self.note_target() else [])
        cambian = [p for p in sel if (self.notes.get(p) or {}).get("grade") != nota]
        if not cambian:
            return
        self.push_undo(with_name("grade", cambian[0]) if len(cambian) == 1
                       else "grade of %d files" % len(cambian))
        for p in cambian:
            self.notes[p] = dict(self.notes.get(p) or {}, grade=nota)
            for ed in self.live_note_editors():
                if ed.path == p:
                    ed.load(p)
        self.refresh_note_views()
        self.statusBar().showMessage("Grade %s \u2192 %s" % (
            format_grade(nota), shown_name(cambian[0]) if len(cambian) == 1
            else "%d files" % len(cambian)), 4000)

    def store_note(self, path: str, nueva: dict, origen=None):
        """Lo que guarda un editor: un paso de deshacer, y los demas se enteran."""
        vieja = self.notes.get(path) or {}
        if nueva == vieja:
            return
        que = "grade" if nueva.get("grade") != vieja.get("grade") else "comment"
        self.push_undo(with_name(que, path))
        if nueva:
            self.notes[path] = nueva
        else:
            self.notes.pop(path, None)
        for e in self.live_note_editors():
            if e is not origen and e.path == path:
                e.load(path)
        self.refresh_note_views()

    def copy_comment(self):
        self.note_editor.copy()

    def view_title(self) -> str:
        """Lo que hay en la rejilla, en pocas palabras: para el documento."""
        if self.chk_only_cat.isChecked() and self.current_category():
            return self.current_category()["name"]
        nombres = [os.path.basename(os.path.normpath(f)) for f in self.selected_folders()]
        if not nombres:
            return "DriloBoard"
        return ", ".join(nombres[:3]) + (" +%d" % (len(nombres) - 3) if len(nombres) > 3 else "")

    NOTES_FORMATS = (("PDF with thumbnails (*.pdf)", ".pdf"),
                     ("Spreadsheet, CSV (*.csv)", ".csv"),
                     ("Word document (*.docx)", ".docx"))

    def export_notes(self):
        """Nota y comentario de lo que se ve en la rejilla, a un documento."""
        self.commit_note()
        filas = notes_rows([p for p in self.model.paths() if p not in self.removed], self.notes)
        if not filas:
            QMessageBox.information(
                self, APP_NAME, "None of the files in view has a grade or a comment.\n\n"
                "The document lists the files you see in the grid, in the same order: "
                "choose the folder or the category first.")
            return
        nombre = re.sub(r'[\\/:*?"<>|]+', "-", "Grades - %s" % self.view_title()).strip()
        destino, filtro = QFileDialog.getSaveFileName(
            self, "Export grades and comments",
            os.path.join(self.export_dir or str(Path.home()), nombre + ".pdf"),
            ";;".join(f for f, _ in self.NOTES_FORMATS))
        if not destino:
            return
        ext = os.path.splitext(destino)[1].lower()
        if ext not in (e for _, e in self.NOTES_FORMATS):
            ext = dict(self.NOTES_FORMATS).get(filtro, ".pdf")
            destino += ext
        try:
            self.write_notes(filas, destino)
        except (OSError, zipfile.BadZipFile) as e:
            QMessageBox.warning(self, APP_NAME, "Could not write the document:\n%s" % e)
            return
        self.export_dir = os.path.dirname(destino)
        self.touch()
        caja = QMessageBox(self)
        caja.setWindowTitle(APP_NAME)
        caja.setText("Grades and comments of %s saved to:\n%s"
                     % (notes_summary(filas), destino))
        b_abrir = caja.addButton("Open", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton(QMessageBox.StandardButton.Close)
        caja.exec()
        if caja.clickedButton() is b_abrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(destino))

    def write_notes(self, filas: list[dict], destino: str):
        """Sin dialogos, para que las pruebas usen este mismo camino."""
        ext = os.path.splitext(destino)[1].lower()
        if ext == ".csv":
            write_notes_csv(filas, destino)
            return
        titulo = "Grades and comments"
        subtitulo = "%s   ·   %s   ·   %s" % (self.view_title(),
                                              datetime.date.today().isoformat(),
                                              notes_summary(filas))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            thumbs = [report_thumb(f["path"], self.edits.get(f["path"])) for f in filas]
            if ext == ".docx":
                write_notes_docx(filas, destino, titulo, subtitulo, thumbs)
            else:
                write_notes_pdf(filas, destino, titulo, subtitulo, thumbs)
        finally:
            QApplication.restoreOverrideCursor()

    def selection_pdf_items(self, paths: list[str], edicion: bool = True) -> list[dict]:
        out = []
        for p in paths:
            n = self.notes.get(p) or {}
            out.append({"path": p, "name": shown_name(p), "grade": n.get("grade"),
                        "comment": n.get("comment", ""),
                        "edit": self.edits.get(p) if edicion else None})
        return out

    def selection_pdf_pages(self, paths: list[str], before_after: bool = False,
                            labels=BEFORE_AFTER_LABELS, con_progreso: bool = False):
        """(items, images) para write_selection_pdf: cada video se abre en sus
        fotogramas anotados (o el primero y el ultimo), con el dibujo encima;
        las imagenes dejan un hueco (None) y salen con su edicion. None si se
        cancelo la lectura de los videos."""
        videos = [p for p in dict.fromkeys(paths) if is_video(p)]
        leidos = self.video_pdf_frames(videos, con_progreso) if videos else {}
        if leidos is None:
            return None
        items, images = [], []
        for it in self.selection_pdf_items(paths):
            if it["path"] not in leidos:
                items.append(it)
                images.append(None)
                continue
            lista, frames = leidos[it["path"]]
            for k, (a, f) in enumerate(zip(lista, frames)):
                texto = review_text(a)
                if k == 0 and (it.get("comment") or "").strip():
                    texto = it["comment"].strip() + "\n" + texto   # el del video, en la primera
                items.append(dict(it, comment=texto, edit=None,
                                  grade=it.get("grade") if k == 0 else None))
                img = review_page_image(f, a)
                if before_after and a.get("draw"):
                    img = before_after_image(review_page_image(f, dict(a, draw=[])), img, labels)
                images.append(img)
        return items, images

    def write_selection_pdf(self, paths: list[str], destino: str, con_progreso: bool = False,
                            **opciones) -> bool:
        """Sin dialogos (salvo, si se pide, la barra de progreso de los videos),
        para que las pruebas usen este mismo camino. False si se cancelo."""
        paginas = self.selection_pdf_pages(paths, opciones.get("before_after", False),
                                           opciones.get("labels", BEFORE_AFTER_LABELS),
                                           con_progreso)
        if paginas is None:
            return False
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            write_selection_pdf(paginas[0], destino,
                                "DriloBoard \u2014 %s" % self.view_title(),
                                images=paginas[1], **opciones)
        finally:
            QApplication.restoreOverrideCursor()
        return True

    def pdf_options(self, titulo: str, texto: str, paths: list[str], ejemplo: str | None = None):
        """Que va debajo de cada imagen. None si se cancela. Con 'ejemplo' (el
        nombre de un alumno) pide tambien prefijo y sufijo para los nombres."""
        dlg = QDialog(self)
        dlg.setWindowTitle(titulo)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(texto))
        txt_pre = txt_suf = None
        if ejemplo is not None:
            caja = QFrame()
            caja.setFrameShape(QFrame.Shape.StyledPanel)
            cl = QVBoxLayout(caja)
            cl.addWidget(QLabel("<b>Name of each PDF</b>"))
            fila_n = QHBoxLayout()
            txt_pre = QLineEdit(self.pdf_affixes[0])
            txt_suf = QLineEdit(self.pdf_affixes[1])
            txt_pre.setPlaceholderText("Prefix")
            txt_suf.setPlaceholderText("Suffix")
            txt_pre.setToolTip("Goes before the student's name, e.g. \u201cComposition - \u201d")
            txt_suf.setToolTip("Goes after the student's name, e.g. \u201c - Exercise 1\u201d")
            fila_n.addWidget(txt_pre, 1)
            fila_n.addWidget(QLabel("+  <i>student</i>  +"))
            fila_n.addWidget(txt_suf, 1)
            cl.addLayout(fila_n)
            vista = QLabel()
            themed(vista, css="color:%(dim)s;")
            vista.setTextFormat(Qt.TextFormat.PlainText)
            cl.addWidget(vista)

            def ver(*_):
                vista.setText("e.g.  " + folder_pdf_names(
                    [ejemplo], txt_pre.text(), txt_suf.text())[0] + ".pdf")
            txt_pre.textChanged.connect(ver)
            txt_suf.textChanged.connect(ver)
            ver()
            lay.addWidget(caja)
        chk_name = QCheckBox("File name")
        chk_grade = QCheckBox("Grade")
        chk_comment = QCheckBox("Comments")
        chk_name.setChecked(not _blind)
        chk_name.setEnabled(not _blind)
        if _blind:
            chk_name.setToolTip("Blind mode hides the file names")
        chk_grade.setChecked(self.show_notes)
        chk_comment.setChecked(self.show_notes)
        for c in (chk_name, chk_grade, chk_comment):
            lay.addWidget(c)
        if not any(self.notes.get(p) for p in paths):
            lay.addWidget(QLabel("<i>None of these files has a grade or a comment.</i>"))
        # la original junto a la editada, para que el alumno vea el cambio
        chk_ba = QCheckBox("The original next to the edited one")
        editadas = sum(1 for p in paths if not is_empty_edit(self.edits.get(p))
                       or any(a.get("draw") for a in self.reviews_of(p)))
        chk_ba.setToolTip("Files with edits or drawings show both, side by side or one above "
                          "the other; the others, as they are")
        chk_ba.setChecked(bool(self.pdf_before_after.get("on")) and editadas > 0)
        chk_ba.setEnabled(editadas > 0)
        lay.addWidget(chk_ba)
        fila = QHBoxLayout()
        fila.setContentsMargins(22, 0, 0, 0)
        rot = list(self.pdf_before_after.get("labels") or BEFORE_AFTER_LABELS)
        txt_a, txt_b = QLineEdit(rot[0]), QLineEdit(rot[1])
        for et, txt in (("Labels:", None), (None, txt_a), (None, txt_b)):
            fila.addWidget(QLabel(et) if et else txt)
        txt_a.setToolTip("Written above the original")
        txt_b.setToolTip("Written above the edited one")
        lay.addLayout(fila)
        for w in (txt_a, txt_b):
            w.setEnabled(chk_ba.isChecked())
            chk_ba.toggled.connect(w.setEnabled)
        if not editadas:
            lay.addWidget(QLabel("<i>None of these files has edits or drawings.</i>"))
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(dlg.accept)
        botones.rejected.connect(dlg.reject)
        lay.addWidget(botones)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        rotulos = (txt_a.text().strip() or BEFORE_AFTER_LABELS[0],
                   txt_b.text().strip() or BEFORE_AFTER_LABELS[1])
        if editadas:                            # se recuerda para la proxima vez
            self.pdf_before_after = {"on": chk_ba.isChecked(), "labels": list(rotulos)}
            self.touch()
        opciones = {"show_name": chk_name.isChecked(), "show_grade": chk_grade.isChecked(),
                    "show_comment": chk_comment.isChecked(),
                    "before_after": chk_ba.isChecked(), "labels": rotulos}
        if txt_pre is not None:                 # el nombre de los PDF, y se recuerda
            self.pdf_affixes = [txt_pre.text(), txt_suf.text()]
            self.touch()
            opciones["prefix"], opciones["suffix"] = self.pdf_affixes
        return opciones

    def export_selected_pdf(self):
        """Las imagenes elegidas, con su edicion, a un PDF de una por pagina."""
        self.commit_note()
        sel = self.selected_images()
        if not sel:
            self.statusBar().showMessage("Select the images to export first.", 5000)
            return
        texto = "%d file%s, one image per page, with their edits applied." % (
            len(sel), "" if len(sel) == 1 else "s")
        if any(is_video(p) for p in sel):
            texto += ("\nEach video adds a page per frame you drew on or commented,\n"
                      "or its first and last frame if it has none.")
        opciones = self.pdf_options("Export to PDF", texto, sel)
        if opciones is None:
            return
        nombre = safe_file_name(self.view_title())
        destino, _ = QFileDialog.getSaveFileName(
            self, "Export to PDF", os.path.join(self.export_dir or str(Path.home()),
                                                nombre + ".pdf"), "PDF (*.pdf)")
        if not destino:
            return
        if not destino.lower().endswith(".pdf"):
            destino += ".pdf"
        try:
            if not self.write_selection_pdf(sel, destino, con_progreso=True, **opciones):
                return
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, "Could not write the PDF:\n%s" % e)
            return
        self.export_dir = os.path.dirname(destino)
        self.touch()
        caja = QMessageBox(self)
        caja.setWindowTitle(APP_NAME)
        caja.setText("%d file%s saved to:\n%s" % (len(sel), "" if len(sel) == 1 else "s", destino))
        b_abrir = caja.addButton("Open", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton(QMessageBox.StandardButton.Close)
        caja.exec()
        if caja.clickedButton() is b_abrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(destino))

    def folder_pdf_plan(self, paths: list[str] | None = None, prefijo: str = "",
                        sufijo: str = "") -> list[tuple[str, str, list[str]]]:
        """[(nombre del PDF, carpeta, imagenes)]: un PDF por alumno.

        Sin 'paths', todo lo que se ve en la rejilla (los videos, con sus
        fotogramas anotados o el primero y el ultimo)."""
        if paths is None:
            paths = list(self.model.paths())
        paths = [p for p in paths if p not in self.removed]
        grupos = folder_groups(paths, self.selected_folders())
        nombres = folder_pdf_names([c for c, _ in grupos], prefijo, sufijo)
        return [(n, c, ps) for n, (c, ps) in zip(nombres, grupos)]

    def write_folder_pdfs(self, plan, carpeta: str, **opciones) -> list[str]:
        """Sin dialogos, para que las pruebas usen este mismo camino."""
        hechos = []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for i, (nombre, _c, ps) in enumerate(plan):
                self.statusBar().showMessage("PDF %d of %d: %s" % (i + 1, len(plan), nombre))
                QApplication.processEvents()
                destino = os.path.join(carpeta, nombre + ".pdf")
                items, images = self.selection_pdf_pages(
                    ps, opciones.get("before_after", False),
                    opciones.get("labels", BEFORE_AFTER_LABELS))
                write_selection_pdf(items, destino, nombre, images=images, **opciones)
                hechos.append(destino)
        finally:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
        return hechos

    def export_folders_pdf(self):
        """Un PDF por carpeta (por alumno), con el nombre de la carpeta."""
        self.commit_note()
        sel = self.selected_images()
        plan = self.folder_pdf_plan(sel if len(sel) > 1 else None)
        if not plan:
            QMessageBox.information(
                self, APP_NAME, "There are no files in view.\n\nChoose the class "
                "folder (with one subfolder per student) or the students' folders first.")
            return
        n_img = sum(len(ps) for _n, _c, ps in plan)
        muestra = ", ".join(n for n, _c, _p in plan[:4]) + (u", \u2026" if len(plan) > 4 else "")
        opciones = self.pdf_options(
            "One PDF per folder",
            "%d PDF%s (%s), %d file%s in all.\nEach PDF takes the name of its folder, "
            "with the prefix and suffix you write below."
            % (len(plan), "" if len(plan) == 1 else "s", muestra, n_img,
               "" if n_img == 1 else "s")
            + ("\nOnly the selected images." if len(sel) > 1 else ""),
            [p for _n, _c, ps in plan for p in ps],
            ejemplo=os.path.basename(os.path.normpath(plan[0][1])))
        if opciones is None:
            return
        prefijo, sufijo = opciones.pop("prefix", ""), opciones.pop("suffix", "")
        plan = self.folder_pdf_plan(sel if len(sel) > 1 else None, prefijo, sufijo)
        carpeta = QFileDialog.getExistingDirectory(
            self, "Where to save the PDFs", self.export_dir or str(Path.home()))
        if not carpeta:
            return
        ya = [n for n, _c, _p in plan if os.path.exists(os.path.join(carpeta, n + ".pdf"))]
        if ya and QMessageBox.question(
                self, APP_NAME, "%d of these PDFs already exist in that folder (%s).\n"
                "Replace them?" % (len(ya), ", ".join(ya[:3]) + (u"\u2026" if len(ya) > 3 else ""))
                ) != QMessageBox.StandardButton.Yes:
            return
        try:
            hechos = self.write_folder_pdfs(plan, carpeta, **opciones)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, "Could not write the PDFs:\n%s" % e)
            return
        self.export_dir = carpeta
        self.touch()
        caja = QMessageBox(self)
        caja.setWindowTitle(APP_NAME)
        caja.setText("%d PDF%s saved to:\n%s" % (len(hechos), "" if len(hechos) == 1 else "s",
                                                carpeta))
        b_abrir = caja.addButton("Show folder", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton(QMessageBox.StandardButton.Close)
        caja.exec()
        if caja.clickedButton() is b_abrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(carpeta))

    def clear_note(self):
        self.note_editor.clear()

    def refresh_note_views(self):
        if self.auto_check_folders():
            self.refresh_folders()
        else:
            self.update_folder_labels()
        self.update_average()
        self.update_progress()
        self.view.viewport().update()
        self.preview.refresh_note()
        self.touch()

    def reset_grade(self):
        """La tecla de borrar la nota: la del archivo que se esta corrigiendo."""
        if not self.show_notes or self._note_path is None:
            self.statusBar().showMessage("Choose a file first.", 4000)
            return
        if not self.note_editor.reset_grade():
            self.statusBar().showMessage("This file has no grade.", 3000)

    def focus_note(self):
        if not self.show_notes:
            self.statusBar().showMessage("Grades and comments are hidden: %s shows them."
                                         % SK.text("show_notes"), 5000)
            return
        if self._note_path is None:
            self.statusBar().showMessage("Choose a file first.", 4000)
            return
        self.note_editor.focus_grade()

    # ---------------- orden ----------------------------------------------- #
    def _order_combo(self, on_change) -> QComboBox:
        c = QComboBox()
        c.addItem("Manual", "manual")
        c.addItem("A → Z", "asc")
        c.addItem("Z → A", "desc")
        c.setToolTip("Manual: drag them yourself. A-Z / Z-A: alphabetical.")
        c.currentIndexChanged.connect(on_change)
        return c

    @staticmethod
    def _set_mode(combo: QComboBox, mode: str):
        i = combo.findData(mode)
        if i >= 0 and combo.currentIndex() != i:
            combo.blockSignals(True)
            combo.setCurrentIndex(i)
            combo.blockSignals(False)

    def apply_folder_sort(self):
        mode = self.cmb_folder_order.currentData()
        if mode in ("asc", "desc"):
            self.folders.sort(key=lambda f: natural_key(os.path.basename(f) or f),
                              reverse=(mode == "desc"))

    def apply_category_sort(self):
        mode = self.cmb_cat_order.currentData()
        if mode in ("asc", "desc"):
            sort_cats(self.categories, mode == "desc")   # cada nivel por dentro

    def on_folder_order(self):
        self.refresh_folders()
        self.refresh_images()          # el orden de las miniaturas lo sigue
        self.touch()

    def on_category_order(self):
        self.refresh_categories()
        self.touch()

    @Slot(list, object, bool)
    def reorder_folders(self, moved: list, target, below: bool):
        self.push_undo("reorder folders")
        self._set_mode(self.cmb_folder_order, "manual")   # arrastrar es manual
        self.folders = reordered(self.folders, moved, target, below)
        self.refresh_folders()
        self.refresh_images()
        self.touch()

    @Slot(list, object, str)
    def reorder_categories(self, moved: list, target, position: str):
        """position: 'on' la mete dentro del destino; 'above'/'below', al lado."""
        self._set_mode(self.cmb_cat_order, "manual")
        cats = [c for c in (self.cat_by_name(n) for n in moved) if c]
        if not cats:
            return
        for c in cats:
            # una categoria no puede acabar dentro de si misma ni de una hija suya
            if target is not None and find_cat([c], target):
                self.statusBar().showMessage(
                    "Cannot put '%s' inside itself." % c["name"], 5000)
                return
        self.push_undo("move categories")
        for c in cats:
            loc = locate_cat(self.categories, c["name"])
            if loc:
                loc[0].pop(loc[1])
        if target is None:                      # soltada en el hueco de abajo
            self.categories.extend(cats)
        elif position == "on":
            find_cat(self.categories, target)["children"].extend(cats)
        else:
            lst, i = locate_cat(self.categories, target)
            j = i + (1 if position == "below" else 0)
            lst[j:j] = cats
        self.refresh_categories()
        self.refresh_images()
        self.touch()

    # ---------------- carpetas -------------------------------------------- #
    def pick_folders(self):
        d = QFileDialog.getExistingDirectory(self, "Add folder")
        if d:
            self.add_folders([os.path.normpath(d)])

    @Slot(list)
    def add_folders(self, folders: list[str]):
        folders = list(dict.fromkeys(canon_path(f) for f in folders))
        nuevas = [f for f in folders if f not in self.folders]
        if nuevas:
            self.push_undo("add %d folder(s)" % len(nuevas))
        added = 0
        for f in folders:
            if f not in self.folders:
                self.folders.append(f)
                added += 1
        if added:
            self.refresh_folders()
            self.refresh_images()
            self.touch()
            self.statusBar().showMessage("%d folder(s) added" % added, 4000)

    def remove_folders(self):
        sel = set(self.folder_tree.paths_of(self.folder_tree.selectedItems()))
        gone = [f for f in self.folders if f in sel]
        if not gone:
            self.statusBar().showMessage(
                "Only top-level folders can be removed, not subfolders.",
                5000)
            return
        self.push_undo("remove %d folder(s)" % len(gone))
        for f in gone:
            self.folders.remove(f)
            self._tree_cache.pop(f, None)
        self.refresh_folders()
        self.refresh_images()
        self.touch()

    def on_recursive(self, on: bool):
        self.recursive = on
        self.refresh_folders(expand_roots=on)
        self.refresh_images()
        self.touch()

    @Slot(int, int)
    def on_pruned(self, archivos: int, liberado: int):
        if archivos:
            self.statusBar().showMessage(
                "Thumbnail cache trimmed: %d files, %.0f MB freed"
                % (archivos, liberado / 1024 / 1024), 6000)

    def rescan(self):
        """Relee el disco: util si has anadido imagenes con el visor abierto."""
        self._tree_cache.clear()
        self._files_cache.clear()
        self.refresh_folders()
        self.refresh_images()
        self.statusBar().showMessage("Folders re-read from disk", 3000)

    def tree_of(self, folder: str) -> dict:
        node = self._tree_cache.get(folder)
        if node is None:
            node = build_tree(folder, self.exts)
            self._tree_cache[folder] = node
        return node

    def students_of(self, folder: str) -> list[str]:
        """Cada carpeta es un alumno. Una carpeta sin archivos propios y con
        subcarpetas es la de la clase: sus subcarpetas son los alumnos."""
        if self.recursive:
            node = self.tree_of(folder)
            if not node.get("own") and node.get("children"):
                return [k["path"] for k in node["children"]]
        return [folder]

    def marking_progress(self) -> dict:
        """Cuanto llevas corregido de lo elegido en la columna de carpetas."""
        archivos, con_nota, alumnos, hechos = set(), 0, [], 0
        for f in self.selected_folders():
            for al in self.students_of(f):
                if al in alumnos:
                    continue
                alumnos.append(al)
                suyos = [p for p in self.files_of(al) if p not in self.removed]
                notas = [p for p in suyos
                         if (self.notes.get(p) or {}).get("grade") is not None]
                if suyos and len(notas) == len(suyos):
                    hechos += 1
                for p in suyos:
                    if p not in archivos:
                        archivos.add(p)
                        con_nota += p in notas
        return {"files": len(archivos), "graded": con_nota,
                "students": len(alumnos), "done": hechos}

    def update_progress(self):
        if not hasattr(self, "lbl_progress"):
            return
        if not self.folders:
            self.lbl_progress.hide()
            return
        st = self.marking_progress()
        dim = theme_color("dim")
        self.lbl_progress.setText(
            "<span style='color:%s'>Graded</span> <b>%d</b><span style='color:%s'> of %d "
            "files</span><br><span style='color:%s'>Students done</span> <b>%d</b>"
            "<span style='color:%s'> of %d</span>"
            % (dim, st["graded"], dim, st["files"], dim, st["done"], dim, st["students"]))
        self.lbl_progress.setToolTip(
            "In the selected folders (all of them if none is selected). Each folder is a "
            "student, done when every file in it has a grade; removed files do not count.")
        self.lbl_progress.show()

    def folder_fully_graded(self, folder: str) -> bool:
        """Todos los archivos de la carpeta (los quitados no cuentan) tienen nota."""
        files = [p for p in self.files_of(folder) if p not in self.removed]
        return bool(files) and all(
            (self.notes.get(p) or {}).get("grade") is not None for p in files)

    def auto_check_folders(self) -> bool:
        """Marca sola cada carpeta la PRIMERA vez que todos sus archivos tienen
        nota. Despues manda el usuario: si la desmarca, no se vuelve a marcar."""
        cambio = False

        def visita(node):
            nonlocal cambio
            f = node["path"]
            if f not in self.folders_auto and self.folder_fully_graded(f):
                self.folders_auto.add(f)
                self.folders_done.add(f)
                cambio = True
            if self.recursive:
                for kid in node["children"]:
                    visita(kid)
        for f in self.folders:
            visita(self.tree_of(f))
        return cambio

    def on_folder_checked(self, item, col):
        f = item.data(0, Qt.ItemDataRole.UserRole)
        on = item.checkState(0) == Qt.CheckState.Checked
        if on == (f in self.folders_done):
            return
        # lo que el usuario decide a mano es definitivo: ya no se marca sola
        self.folders_auto.add(f)
        (self.folders_done.add if on else self.folders_done.discard)(f)
        self.touch()

    def refresh_folders(self, expand_roots: bool = False):
        self.auto_check_folders()
        self.apply_folder_sort()
        tree = self.folder_tree
        keep = set(tree.paths_of(tree.selectedItems()))
        expanded = tree.expanded_paths()
        known = set(tree.root_paths())

        tree.blockSignals(True)
        tree.clear()
        for f in self.folders:
            node = self.tree_of(f)
            item = self._make_item(node, root=True)
            tree.addTopLevelItem(item)
            if self.recursive:
                self._add_children(item, node)
                # se despliegan solas: al marcar la casilla y al anadir carpeta
                item.setExpanded(expand_roots or f in expanded or f not in known)
                for sub in tree.all_items(item):
                    sub.setExpanded(sub.data(0, Qt.ItemDataRole.UserRole) in expanded)
        for it in tree.all_items():
            if it.data(0, Qt.ItemDataRole.UserRole) in keep:
                it.setSelected(True)
        tree.blockSignals(False)

    def _folder_label(self, node: dict) -> str:
        if not node["total"] and not os.path.isdir(node["path"]):
            return "%s   (not found)" % node["name"]
        count = node["total"] if self.recursive else node["own"]
        if self.removed:
            raiz = os.path.normpath(node["path"])
            dentro = (lambda d: d == raiz or d.startswith(raiz + os.sep)) if self.recursive \
                else (lambda d: d == raiz)
            count -= sum(1 for p in self.removed if dentro(os.path.normpath(os.path.dirname(p))))
        return "%s   (%d)" % (node["name"], count)

    def _folder_avg(self, node: dict) -> float | None:
        if not self.show_notes:
            return None
        files = [p for p in self.files_of(node["path"]) if p not in self.removed]
        media = grade_stats(files, self.notes)["avg"]
        return None if media is None else round(media, 2)

    def update_folder_labels(self):
        """Pone al dia contadores y medias sin reconstruir el arbol."""
        for it in self.folder_tree.all_items():
            node = it.data(0, NODE_ROLE)
            if node:
                it.setText(0, self._folder_label(node))
                it.setData(0, AVG_ROLE, self._folder_avg(node))

    def _make_item(self, node: dict, root: bool = False) -> QTreeWidgetItem:
        it = QTreeWidgetItem([self._folder_label(node)])
        it.setData(0, NODE_ROLE, node)
        it.setData(0, AVG_ROLE, self._folder_avg(node))
        it.setData(0, Qt.ItemDataRole.UserRole, node["path"])
        it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        it.setCheckState(0, Qt.CheckState.Checked if node["path"] in self.folders_done
                         else Qt.CheckState.Unchecked)
        if self.recursive and node["children"]:
            it.setToolTip(0, "%s\n%d here, %d including subfolders"
                          % (node["path"], node["own"], node["total"]))
        else:
            it.setToolTip(0, node["path"])
        # solo las principales se arrastran; nada acepta que le suelten encima
        flags = it.flags() & ~Qt.ItemFlag.ItemIsDropEnabled
        it.setFlags(flags | Qt.ItemFlag.ItemIsDragEnabled if root
                    else flags & ~Qt.ItemFlag.ItemIsDragEnabled)
        if root:
            f = it.font(0)
            f.setBold(True)
            if not os.path.isdir(node["path"]):
                # no esta ahora (USB, OneDrive): se ve, apagada, y conserva todo
                f.setItalic(True)
                it.setForeground(0, QColor(140, 140, 140))
                it.setToolTip(0, "%s\n\nNot found right now: the drive may be unplugged "
                              "or the cloud folder not synced. Its categories, edits and "
                              "grades are kept. Connect it and press Refresh."
                              % node["path"])
            it.setFont(0, f)
        return it

    def _add_children(self, item: QTreeWidgetItem, node: dict):
        kids = node["children"]
        if self.cmb_folder_order.currentData() == "desc":
            kids = list(reversed(kids))     # las subcarpetas siguen el mismo orden
        for kid in kids:
            child = self._make_item(kid)
            item.addChild(child)
            self._add_children(child, kid)

    def selected_folders(self) -> list[str]:
        # en el orden en que se ven, no en el que se fueron seleccionando
        sel = [it.data(0, Qt.ItemDataRole.UserRole)
               for it in self.folder_tree.all_items() if it.isSelected()]
        return sel or list(self.folders)

    # ---------------- categorias ------------------------------------------ #
    def cat_by_name(self, name: str) -> dict | None:
        return find_cat(self.categories, name)

    def flat_cats(self) -> list[dict]:
        """Todas, en el orden en que se ven. Es el que usan Ctrl+1 ... Ctrl+9."""
        return [c for c, _ in iter_cats(self.categories)]

    def current_category(self) -> dict | None:
        it = self.cat_tree.currentItem()
        if it is None or not it.isSelected():
            return None
        return self.cat_by_name(self.cat_tree.name_of(it))

    def _ask_new_category(self, parent: dict | None):
        titulo = ("New subcategory of '%s'" % parent["name"]) if parent \
            else "New category"
        name, ok = QInputDialog.getText(self, titulo, "Name:")
        name = name.strip()
        if not ok or not name:
            return
        if self.cat_by_name(name):
            QMessageBox.information(
                self, APP_NAME,
                "A category with that name already exists.\n"
                "Names are unique across the whole tree.")
            return
        self.push_undo("create category '%s'" % name)
        total = len(self.flat_cats())
        nueva = {"name": name, "color": PALETTE[total % len(PALETTE)],
                 "images": [], "children": []}
        (parent["children"] if parent else self.categories).append(nueva)
        self.refresh_categories()
        self.touch()

    def new_category(self):
        self._ask_new_category(None)

    def new_subcategory(self):
        c = self.current_category()
        if not c:
            QMessageBox.information(self, APP_NAME,
                                    "Select the category it should go inside first.")
            return
        self._ask_new_category(c)

    def rename_category(self):
        c = self.current_category()
        if not c:
            return
        name, ok = QInputDialog.getText(self, "Rename", "Name:", text=c["name"])
        name = name.strip()
        if ok and name and name != c["name"] and not self.cat_by_name(name):
            self.push_undo("rename '%s'" % c["name"])
            c["name"] = name
            self.refresh_categories()
            self.touch()

    def delete_category(self):
        c = self.current_category()
        if not c:
            return
        hijas = len(list(iter_cats(c["children"])))
        aviso = "Delete the category '%s'?" % c["name"]
        if hijas:
            aviso += "\nIts %d subcategory/ies go with it." % hijas
        aviso += "\nNo image is deleted from disk."
        if QMessageBox.question(self, APP_NAME, aviso) != QMessageBox.StandardButton.Yes:
            return
        self.push_undo("delete category '%s'" % c["name"])
        loc = locate_cat(self.categories, c["name"])
        if loc:
            loc[0].pop(loc[1])
        self.refresh_categories()
        self.refresh_images()
        self.touch()

    def rebuild_index(self):
        """path -> colores de sus categorias. Evita recorrer listas al pintar."""
        idx: dict[str, list[str]] = {}
        for c, _ in iter_cats(self.categories):
            for p in c["images"]:
                idx.setdefault(p, []).append(c["color"])
        self._index = idx

    def refresh_categories(self):
        self.apply_category_sort()
        self.rebuild_index()
        tree = self.cat_tree
        keep = tree.name_of(tree.currentItem())
        expanded = tree.expanded_names()
        known = tree.all_names()
        atajos = {c["name"]: i + 1 for i, c in enumerate(self.flat_cats()[:9])}
        seleccionado = [None]

        def add(parent, cats):
            for c in cats:
                propias, todas = len(c["images"]), len(subtree_images(c))
                it = QTreeWidgetItem(["%s   (%d)" % (c["name"], todas)])
                it.setData(0, Qt.ItemDataRole.UserRole, c["name"])
                pm = QPixmap(12, 12)
                pm.fill(QColor(c["color"]))
                it.setIcon(0, pm)
                pistas = []
                if c["children"]:
                    pistas.append("%d here, %d including subcategories"
                                  % (propias, todas))
                if c["name"] in atajos:
                    pistas.append(SK.text("assign_%d" % atajos[c["name"]]))
                if pistas:
                    it.setToolTip(0, "\n".join(pistas))
                if parent is None:
                    tree.addTopLevelItem(it)
                else:
                    parent.addChild(it)
                add(it, c["children"])
                # las nuevas nacen desplegadas; las demas, como las dejaste
                it.setExpanded(c["name"] in expanded or c["name"] not in known)
                if c["name"] == keep:
                    seleccionado[0] = it

        tree.blockSignals(True)
        tree.clear()
        add(None, self.categories)
        if seleccionado[0] is not None:
            tree.setCurrentItem(seleccionado[0])
        tree.blockSignals(False)

    def on_category_selected(self):
        if self.chk_only_cat.isChecked():
            self.refresh_images()
        else:
            self.view.viewport().update()

    def colors_for_path(self, path: str | None) -> list[str]:
        return self._index.get(path, []) if path else []

    def cats_for_path(self, path: str) -> list[dict]:
        return [c for c, _ in iter_cats(self.categories) if path in c["images"]]

    # ---------------- asignaciones ---------------------------------------- #
    def selected_images(self) -> list[str]:
        # en el orden en que se ven: al comparar, decide cual es A y cual B
        return [i.data(PATH_ROLE)
                for i in sorted(self.view.selectedIndexes(), key=lambda i: i.row())]

    def assign_selected(self):
        c = self.current_category()
        if not c:
            QMessageBox.information(self, APP_NAME,
                                    "Select a category on the right first.")
            return
        self.assign_paths(c["name"], self.selected_images())

    def assign_to_index(self, i: int):
        flat = self.flat_cats()
        if 0 <= i < len(flat):
            self.assign_paths(flat[i]["name"], self.selected_images())

    @Slot(str, list)
    def assign_paths(self, cat_name: str, paths: list[str]):
        c = self.cat_by_name(cat_name)
        if not c or not paths:
            return
        have = set(c["images"])
        added = [p for p in paths if p not in have]
        if added:
            self.push_undo("assign %d image(s) to '%s'" % (len(added), cat_name))
        c["images"].extend(added)
        self.refresh_categories()
        self.touch()
        self.statusBar().showMessage(
            "%d image(s) added to '%s'" % (len(added), cat_name), 4000)
        if self.chk_unassigned.isChecked() or self.chk_only_cat.isChecked():
            self.refresh_images()
        else:
            self.view.viewport().update()

    def unassign_paths(self, cat_name: str, paths: list[str]):
        c = self.cat_by_name(cat_name)
        if not c:
            return
        self.push_undo("remove images from '%s'" % cat_name)
        s = set(paths)
        c["images"] = [p for p in c["images"] if p not in s]
        self.refresh_categories()
        self.touch()
        if self.chk_only_cat.isChecked() or self.chk_unassigned.isChecked():
            self.refresh_images()
        else:
            self.view.viewport().update()

    # ---------------- rejilla central ------------------------------------- #
    def files_of(self, folder: str) -> list[str]:
        key = (folder, self.recursive)
        files = self._files_cache.get(key)
        if files is None:
            files = scan_folder(folder, self.recursive, self.exts)
            self._files_cache[key] = files
        return files

    def refresh_images(self):
        if self.chk_only_cat.isChecked():
            c = self.current_category()
            # una categoria ensena tambien lo que hay en sus subcategorias
            paths = [p for p in subtree_images(c) if os.path.exists(p)] if c else []
        else:
            seen, paths = set(), []
            for f in self.selected_folders():
                for p in self.files_of(f):
                    if p not in seen:
                        seen.add(p)
                        paths.append(p)
        if not self.show_videos:
            # un video clasificado cuando la casilla estaba puesta no asoma
            # por una categoria al quitarla
            paths = [p for p in paths if not is_video(p)]
        if self.removed and not self.chk_removed.isChecked():   # lo quitado no se ve
            paths = [p for p in paths if p not in self.removed]
        if self.chk_unassigned.isChecked():
            paths = [p for p in paths if p not in self._index]
        terms = self.search_terms_now()
        if terms:
            if self.chk_search_all.isChecked():
                todo, vistos = [], set()
                for f in self.folders:
                    for p in self.files_of(f):
                        if p not in vistos:
                            vistos.add(p)
                            todo.append(p)
                paths = [p for p in todo if (self.show_videos or not is_video(p))
                         and (p not in self.removed or self.chk_removed.isChecked())]
            paths = [p for p in paths if matches_search(p, terms)]
        self.model.set_paths(paths)
        if self.preview.path and self.preview.path not in self.model._row:
            # otra carpeta: lo que ensenaba ya no esta en la rejilla, y su barra
            # de nota escribiria en el alumno de antes
            self.preview.show_path(None)
        self.sync_note_panel()
        videos = sum(1 for p in paths if is_video(p))
        texto = "%d images" % (len(paths) - videos)
        quitados = sum(1 for p in paths if p in self.removed)
        if quitados:
            texto += "  \u00b7  %d removed" % quitados
        if videos:
            texto += "  ·  %d video%s" % (videos, "" if videos == 1 else "s")
        if terms:
            texto += "  ·  search"
        self.lbl_count.setText(texto)
        self.update_progress()
        if hasattr(self, "_panel_timer"):
            self._panel_timer.start()

    def set_ui_scale(self, esc: float):
        """Guarda el tamano y reinicia para aplicarlo."""
        global _restart_requested
        if abs(esc - load_ui_scale()) < 1e-6:
            return
        caja = QMessageBox(self)
        caja.setWindowTitle(APP_NAME)
        caja.setText("Set the interface size to %s?\n\nDriloBoard will restart to apply it. "
                     "Your library is saved first." % scale_label(esc))
        ok = caja.addButton("Restart now", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        caja.exec()
        if caja.clickedButton() is not ok:
            actual = load_ui_scale()
            for e, a in self.act_scales.items():        # el tic vuelve a donde estaba
                a.setChecked(abs(e - actual) < 1e-6)
            return
        try:
            save_ui_scale(esc)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, "Could not save the setting:\n%s" % e)
            return
        _restart_requested = True
        self.close()

    def search_terms_now(self) -> list[str]:
        """Las palabras buscadas; en modo ciego no se busca, porque el nombre
        es justo lo que no debe condicionar."""
        box = getattr(self, "search_box", None)
        if box is None or _blind:
            return []
        return search_terms(box.text())

    def sync_search_ui(self):
        if not hasattr(self, "search_box"):
            return
        box = self.search_box
        box.setEnabled(not _blind)
        self.chk_search_all.setEnabled(not _blind)
        box.setToolTip("Blind marking hides the file names, so the search is off"
                       if _blind else
                       "Type part of a file or folder name (%s). Words can come in "
                       "any order; accents and capitals do not matter."
                       % SK.text("search"))

    def focus_search(self):
        if _blind:
            self.statusBar().showMessage("Blind marking is on: the search is off.", 4000)
            return
        self.search_box.setFocus()
        self.search_box.selectAll()

    def search_enter(self):
        """Intro: salta al primer resultado."""
        self._search_timer.stop()
        self.refresh_images()
        if self.model.rowCount():
            self.view.setCurrentIndex(self.model.index(0, 0))
            self.view.selectionModel().select(
                self.model.index(0, 0),
                self.view.selectionModel().SelectionFlag.ClearAndSelect)
            self.view.setFocus()

    def set_autoplay(self, on: bool):
        PreviewPane.autoplay = bool(on) and HAS_VIDEO
        self.touch()

    def on_videos(self, on: bool):
        self.set_show_videos(on)
        self.refresh_folders()
        self.refresh_images()
        self.touch()

    def set_show_videos(self, on: bool):
        """Cambia lo que se busca en disco; los recuentos se rehacen."""
        self.show_videos = bool(on) and HAS_VIDEO
        self.exts = set(self.image_exts) | (VIDEO_EXTS if self.show_videos else set())
        self._tree_cache.clear()
        self._files_cache.clear()
        if not self.show_videos and is_video(self.preview.path):
            self.preview.show_path(None)

    def on_icon_size(self, px: int):
        self.apply_icon_size(px)
        self.touch()

    THUMB_CELL_EXTRA = 22           # lo que la celda tiene de ancho ademas de la miniatura

    def fitted_icon_size(self, px: int) -> int:
        """El tamano que llena el ancho de la rejilla sin dejar hueco a la derecha.

        'px' (la barra Size) es el tamano aproximado: con el cabe un numero de
        columnas, y la miniatura crece o mengua un poco hasta que esas columnas
        ocupan todo el ancho. El ancho no depende de si hay barra de scroll (se
        le reserva siempre su sitio): si no, al aparecer y desaparecer la barra
        las miniaturas cambiarian de tamano sin parar.
        """
        v = self.view
        if v.style().styleHint(QStyle.StyleHint.SH_ScrollBar_Transient, None, v):
            ancho = v.viewport().width()        # la barra flota encima: no quita sitio
        else:
            ancho = v.width() - 2 * v.frameWidth() - \
                v.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent, None, v)
        ancho -= 2 * v.spacing()
        celda = px + self.THUMB_CELL_EXTRA
        if ancho < celda:
            return px
        # las columnas mas cercanas a lo pedido: asi crece o mengua lo menos posible
        columnas = max(1, round(ancho / celda))
        return max(32, ancho // columnas - self.THUMB_CELL_EXTRA)

    def apply_icon_size(self, px: int):
        px = self.fitted_icon_size(px)
        extra = 34 if self.model.names_visible else 10
        extra += 2 * ThumbDelegate.PAD              # el aire del marco de seleccion
        rejilla = QSize(px + self.THUMB_CELL_EXTRA, px + extra)
        if px == self.model.icon and rejilla == self.view.gridSize():
            return
        self.model.set_icon_size(px)
        self.view.setIconSize(QSize(px, px))
        self.view.setGridSize(rejilla)

    def _refit_thumbs(self):
        self.apply_icon_size(self.slider.value())

    def on_names(self, on: bool):
        self.model.set_show_names(on)
        self.apply_icon_size(self.slider.value())
        self.touch()

    def on_preview_toggled(self, on: bool):
        self.preview.setVisible(on)
        self._sync_panel()                      # sin vista previa no hay donde dibujar
        if on:
            sizes = self.center_split.sizes()
            if sizes[1] == 0:                       # primera vez o panel plegado
                total = sum(sizes) or self.center_split.height() or 700
                self.center_split.setSizes([int(total * 0.45), int(total * 0.55)])
            idx = self.view.currentIndex()
            if not idx.isValid() and self.model.rowCount():
                idx = self.model.index(0)
                self.view.setCurrentIndex(idx)      # algo que ensenar de entrada
            self.on_current_image(idx, None)
        else:
            self.preview.show_path(None)
        self.touch()

    def on_current_image(self, current, _previous=None):
        if not self.chk_preview.isChecked():
            return
        path = current.data(PATH_ROLE) if current is not None and current.isValid() else None
        self.preview.show_path(path)

    # ---------------- importar y exportar --------------------------------- #
    def _build_menu(self):
        barra = self.menuBar()
        m = barra.addMenu("&Library")
        a = m.addAction("Export library…", self.export_library)
        themed(a, std="SP_DialogSaveButton")
        a.setToolTip("Save folders, categories, edits and drawings to a file")
        a = m.addAction("Import library…", self.import_library)
        themed(a, std="SP_DirOpenIcon")
        m.addSeparator()
        a = m.addAction("Export grades and comments…", self.export_notes)
        a.setToolTip("PDF, spreadsheet or Word with the grades and comments of the files in view")
        a = m.addAction("Removed files…", self.show_removed)
        a.setToolTip("Files you removed from DriloBoard (they stay on the disk): bring them back")
        a = m.addAction("Marking time…", self.show_time_report)
        a.setToolTip("The time spent on each student and file, to review it or export it")
        a = m.addAction("One PDF per folder (per student)…", self.export_folders_pdf)
        a.setToolTip("A PDF for each student folder in view, named after the folder, "
                     "with the edits applied")
        m.addSeparator()
        a = m.addAction("Refresh folders", self.rescan)
        themed(a, std="SP_BrowserReload")
        SK.bind_action(a, "refresh")
        m.addSeparator()
        m.addAction("Quit", self.close)

        v = barra.addMenu("&View")
        grupo = QActionGroup(self)
        grupo.setExclusive(True)
        self.act_dark = v.addAction("Dark theme", lambda: self.set_theme("dark"))
        self.act_light = v.addAction("Light theme", lambda: self.set_theme("light"))
        for a in (self.act_dark, self.act_light):
            a.setCheckable(True)
            grupo.addAction(a)
        v.addSeparator()
        a = v.addAction("Switch theme", self.toggle_theme)
        SK.bind_action(a, "theme")
        tam = v.addMenu("Interface size")
        tam.setToolTip("Scales the window, the menus and the dialogs. "
                       "DriloBoard restarts to apply it.")
        grupo_tam = QActionGroup(self)
        grupo_tam.setExclusive(True)
        actual = load_ui_scale()
        self.act_scales = {}
        for esc in UI_SCALES:
            a = tam.addAction(scale_label(esc) + ("  (default)" if esc == 1.0 else ""),
                              lambda esc=esc: self.set_ui_scale(esc))
            a.setCheckable(True)
            a.setChecked(abs(esc - actual) < 1e-6)
            grupo_tam.addAction(a)
            self.act_scales[esc] = a
        v.addSeparator()
        self.act_panel_left = v.addAction("Folders panel")
        self.act_panel_right = v.addAction("Search and categories panel")
        for a, panel, clave in ((self.act_panel_left, self.side_left, "panel_left"),
                                (self.act_panel_right, self.side_right, "panel_right")):
            a.setCheckable(True)
            a.setChecked(panel.abierto)
            a.toggled.connect(lambda on, p=panel: self.set_side_open(p, on))
            SK.bind_action(a, clave)
        v.addSeparator()
        self.act_notes = v.addAction("Show grades and comments")
        self.act_notes.setCheckable(True)
        self.act_notes.setChecked(self.show_notes)
        self.act_notes.toggled.connect(self.set_show_notes)
        SK.bind_action(self.act_notes, "show_notes")
        self._sync_notes_tip()
        SK.listeners.append(self._sync_notes_tip)
        v.addSeparator()
        self.act_track = v.addAction("Track marking time")
        self.act_track.setCheckable(True)
        self.act_track.setToolTip("Count the time you spend on each file and student: it "
                                  "starts when you click a file and stops after %d minutes "
                                  "without touching anything" % (IDLE_SECONDS // 60))
        self.act_track.toggled.connect(self.set_track_time)
        self.act_timer = v.addAction("Show the timer")
        self.act_timer.setCheckable(True)
        self.act_timer.setChecked(True)
        self.act_timer.toggled.connect(self.set_show_timer)
        SK.bind_action(self.act_timer, "timer")
        v.addSeparator()
        a = v.addAction("Comment bank (phrases)…", self.toggle_bank)
        SK.bind_action(a, "bank")
        self.act_blind = v.addAction("Blind marking (hide file names)")
        self.act_blind.setCheckable(True)
        self.act_blind.setChecked(_blind)
        self.act_blind.toggled.connect(self.set_blind)
        SK.bind_action(self.act_blind, "blind")
        self._sync_blind_tip()
        SK.listeners.append(self._sync_blind_tip)

        h = barra.addMenu("&Help")
        a = h.addAction("How DriloBoard works…", self.show_help)
        SK.bind_action(a, "help")
        a = h.addAction("Keyboard shortcuts\u2026", self.show_shortcuts)
        SK.bind_action(a, "shortcuts")
        a = h.addAction("Connect an AI (MCP)\u2026", self.show_mcp)
        a.setToolTip("Let an AI assistant drive DriloBoard: how to connect it, and the switch")
        h.addSeparator()
        h.addAction("About DriloBoard…", self.about)

        # y arriba a la derecha, siempre a la vista, el cambio de tema y la
        # ayuda. Hay que guardar las referencias: si no, Python se las lleva y
        # la esquina queda vacia
        self.b_theme = QPushButton()
        self.b_theme.setFlat(True)
        self.b_theme.clicked.connect(self.toggle_theme)
        self.b_help = QPushButton("  ?  Help  ")
        self.b_help.setToolTip("How DriloBoard works (F1)")
        self.b_help.setFlat(True)
        self.b_help.clicked.connect(self.show_help)
        self.timer_chip = TimerChip(self)
        self.statusBar().addPermanentWidget(self.timer_chip)
        self.corner = QWidget()
        fila = QHBoxLayout(self.corner)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(2)
        fila.addWidget(self.b_theme)
        fila.addWidget(self.b_help)
        if MAC and barra.isNativeMenuBar():
            # en macOS el menu va en la barra de arriba de la pantalla, que no
            # tiene esquina para botones: van abajo a la derecha, a la vista
            self.statusBar().addPermanentWidget(self.corner)
        else:
            barra.setCornerWidget(self.corner, Qt.Corner.TopRightCorner)
        self._sync_theme_ui()
        SK.listeners.append(self._sync_theme_ui)

    # ---------------- tema claro u oscuro --------------------------------- #
    @staticmethod
    def _saved_theme() -> str | None:
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8")).get("theme")
        except Exception:
            return None

    def set_theme(self, nombre: str):
        apply_theme(nombre)
        self._sync_theme_ui()
        self.touch()

    def toggle_theme(self):
        self.set_theme("light" if _theme == "dark" else "dark")

    def _sync_theme_ui(self):
        oscuro = _theme == "dark"
        self.act_dark.setChecked(oscuro)
        self.act_light.setChecked(not oscuro)
        # el boton ensena a donde se va, no donde se esta
        themed(self.b_theme, icon="sun" if oscuro else "moon")
        self.b_theme.setText("  Light  " if oscuro else "  Dark  ")
        self.b_theme.setToolTip("Switch to the %s theme (%s)"
                                % ("light" if oscuro else "dark", SK.text("theme")))
        self.update_progress()              # sus colores son los del tema

    def show_shortcuts(self):
        ShortcutsDialog(self).exec()

    def show_help(self, section: str | None = None):
        if getattr(self, "_help", None) is None:
            self._help = HelpDialog(self)      # no modal: se lee mientras usas
        self._help.show()
        self._help.raise_()
        self._help.activateWindow()
        if section:
            self._help.go_to(section)

    def show_mcp(self):
        """Como conectar una IA, y el interruptor. No es modal: se deja abierta."""
        if self._mcp_dialog is None:
            self._mcp_dialog = McpDialog(self)
        self._mcp_dialog.refresh()
        self._mcp_dialog.show()
        self._mcp_dialog.raise_()
        self._mcp_dialog.activateWindow()

    def set_ai_control(self, on: bool):
        """Con esto apagado la app sigue escuchando, pero a todo dice que no:
        asi el puente no abre otra copia creyendo que esta cerrada."""
        self.ai_control = bool(on)
        if self._mcp_dialog is not None:
            self._mcp_dialog.refresh()
        self.touch()

    def about(self):
        QMessageBox.about(
            self, APP_NAME,
            "<b>%s %s</b><br><br>"
            "Image board for teaching: folders, categories, A/B comparison and "
            "non-destructive editing.<br><br>"
            "Your image files are never modified. Crops, rotations and drawings "
            "are stored as instructions in <code>biblioteca.json</code> and "
            "applied on the fly; use <i>Export</i> to write edited copies."
            "<br><br>Library file: <code>%s</code>" % (APP_NAME, VERSION, STATE_FILE))

    def export_library(self):
        sugerido = os.path.join(
            self.export_dir or str(DATA_DIR),
            "driloboard-library" + LIB_EXT)
        destino, _ = QFileDialog.getSaveFileName(
            self, "Export library", sugerido,
            "DriloBoard library (*%s);;All files (*)" % LIB_EXT)
        if not destino:
            return
        if not os.path.splitext(destino)[1]:
            destino += LIB_EXT
        datos = build_export(
            self.folders, self.categories, self.edits,
            {"recursive": self.recursive,
             "folder_order": self.cmb_folder_order.currentData(),
             "category_order": self.cmb_cat_order.currentData()},
            video_marks=self.video_marks, notes=self.notes,
            video_reviews=self.video_reviews)
        try:
            with open(destino, "w", encoding="utf-8") as f:
                json.dump(datos, f, indent=1, ensure_ascii=False)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, "Could not write the file:\n%s" % e)
            return
        n_cats = len(list(iter_cats(self.categories)))
        n_imgs = len({p for c, _ in iter_cats(self.categories) for p in c["images"]})
        QMessageBox.information(
            self, APP_NAME,
            "Library exported to:\n%s\n\n"
            "%d folder(s), %d categor(ies), %d classified image(s), %d edited, "
            "%d graded or commented.\n\n"
            "Paths are stored relative to:\n%s\n"
            "so this file also works on another computer, or after moving the "
            "images elsewhere."
            % (destino, len(self.folders), n_cats, n_imgs, len(self.edits),
               len(self.notes), datos["raiz"] or "(no common folder — absolute paths used)"))

    def import_library(self):
        self.commit_note()
        origen, _ = QFileDialog.getOpenFileName(
            self, "Import library", self.export_dir or str(DATA_DIR),
            "DriloBoard library (*%s);;JSON (*.json);;All files (*)" % LIB_EXT)
        if not origen:
            return
        try:
            with open(origen, "r", encoding="utf-8") as f:
                datos = json.load(f)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, APP_NAME, "Could not read the file:\n%s" % e)
            return
        if not isinstance(datos, dict) or "categories" not in datos:
            QMessageBox.warning(self, APP_NAME,
                                "That does not look like a DriloBoard library.")
            return

        raiz = datos.get("raiz") or ""
        if raiz and not os.path.isdir(raiz):
            r = QMessageBox.question(
                self, APP_NAME,
                "The images were in:\n%s\n\nThat folder does not exist here.\n"
                "Do you want to point to where they are now?" % raiz,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if r == QMessageBox.StandardButton.Yes:
                nueva = QFileDialog.getExistingDirectory(
                    self, "Where are the images now?")
                if nueva:
                    raiz = nueva
        folders, cats_prev, edits_prev = read_export(datos, raiz)

        faltan = sum(1 for f in folders if not os.path.isdir(f))
        n_cats = len(list(iter_cats(cats_prev)))
        caja = QMessageBox(self)
        caja.setWindowTitle(APP_NAME)
        caja.setText("This file has %d folder(s), %d categor(ies) and %d edited "
                     "image(s)." % (len(folders), n_cats, len(edits_prev)))
        detalle = ("%d of the folders do not exist on this computer.\n\n" % faltan
                   if faltan else "")
        caja.setInformativeText(
            detalle + "Replace what you have now, or merge both?")
        b_rep = caja.addButton("Replace", QMessageBox.ButtonRole.DestructiveRole)
        b_mez = caja.addButton("Merge", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        caja.setDefaultButton(b_mez)
        caja.exec()
        pulsado = caja.clickedButton()
        if pulsado not in (b_rep, b_mez):
            return

        r = self.apply_import(datos, raiz, reemplazar=(pulsado is b_rep))

        aviso = ("Imported: %d folder(s), %d categor(ies), %d edit(s), "
                 "%d grade(s)/comment(s)." % (r["folders"], r["categories"],
                                               r["edits"], r["notes"]))
        if r["saltadas"]:
            aviso += ("\n%d edit(s) were skipped: those images already had your "
                      "own edits, which were kept." % r["saltadas"])
        if r["perdidas"]:
            aviso += ("\n\n%d classified image(s) are not where the file says. "
                      "They stay in their categories in case you plug the drive "
                      "back in." % r["perdidas"])
        aviso += keys_text("\n\nCtrl+Z undoes the import.")
        QMessageBox.information(self, APP_NAME, aviso)

    def apply_import(self, datos: dict, raiz: str, reemplazar: bool) -> dict:
        """Mete en la biblioteca lo que trae el archivo. Sin dialogos, para
        que las pruebas puedan usar exactamente este mismo camino."""
        folders, cats, edits = read_export(datos, raiz)
        marcas = read_export_marks(datos, raiz)
        notas = read_export_notes(datos, raiz)
        revisiones = read_export_reviews(datos, raiz)
        self.commit_note()                   # lo escrito, antes; y los editores se sueltan
        self.detach_note_editors()
        self.push_undo("import library")     # se puede deshacer con Ctrl+Z
        saltadas = 0
        if reemplazar:
            self.folders = folders
            self.categories = cats
            self.edits = edits
            self.video_marks = marcas
            self.video_reviews = revisiones
            self.notes = notas
            nuevas_cats = len(list(iter_cats(cats)))
            nuevas_edits = len(edits)
            nuevas_notas = len(notas)
        else:
            antes_f = set(self.folders)
            self.folders.extend(f for f in folders if f not in antes_f)
            nuevas_cats = merge_categories(self.categories, cats)
            nuevas_edits = 0
            for p, e in edits.items():
                if is_empty_edit(self.edits.get(p)):   # lo tuyo no se pisa
                    self.edits[p] = e
                    nuevas_edits += 1
                else:
                    saltadas += 1
            for p, ms in marcas.items():        # fundir: se suman los fotogramas clave
                self.video_marks[p] = sorted(set(self.video_marks.get(p, [])) | set(ms))
            for p, a in revisiones.items():     # y las anotaciones; en un fotograma, la tuya
                self.video_reviews[p] = merge_reviews(self.video_reviews.get(p, []), a)
            nuevas_notas = 0
            for p, n in notas.items():          # la nota o el comentario tuyos no se pisan
                mia = self.notes.get(p, {})
                junta = dict(n, **mia)
                if junta != mia:
                    self.notes[p] = junta
                    nuevas_notas += 1
        self._set_mode(self.cmb_folder_order,
                       datos.get("folder_order", self.cmb_folder_order.currentData()))
        self._set_mode(self.cmb_cat_order,
                       datos.get("category_order", self.cmb_cat_order.currentData()))
        if "recursive" in datos:
            self.chk_recursive.setChecked(bool(datos["recursive"]))
        self._tree_cache.clear()
        self._files_cache.clear()
        self.refresh_folders(expand_roots=True)
        self.refresh_categories()
        self.refresh_images()
        self.reload_note_editors()
        self.model.invalidate(self.model.paths())
        self.touch()
        perdidas = sum(1 for c, _ in iter_cats(self.categories)
                       for p in c["images"] if not os.path.exists(p))
        return {"folders": len(folders), "categories": nuevas_cats,
                "edits": nuevas_edits, "saltadas": saltadas, "perdidas": perdidas,
                "notes": nuevas_notas}

    # ---------------- deshacer y rehacer ---------------------------------- #
    def snapshot(self) -> dict:
        """Foto de lo que se puede deshacer. Las marcas A/B quedan fuera:
        deshacer una categoria no deberia moverte las marcas."""
        return {
            "folders": list(self.folders),
            "categories": copy.deepcopy(self.categories),
            "edits": copy.deepcopy(self.edits),
            "video_marks": copy.deepcopy(self.video_marks),
            "video_reviews": copy.deepcopy(self.video_reviews),
            "notes": copy.deepcopy(self.notes),
            "folder_comments": dict(self.folder_comments),
            "removed": set(self.removed),
            "folder_order": self.cmb_folder_order.currentData(),
            "category_order": self.cmb_cat_order.currentData(),
        }

    def push_undo(self, descripcion: str):
        # lo dibujado en la vista previa va antes, como su propio paso: si no,
        # deshacer lo siguiente se lo llevaria por delante
        self._commit_panel()
        self._undo.append((descripcion, self.snapshot()))
        del self._undo[:-UNDO_LIMIT]
        self._redo.clear()

    def restore(self, snap: dict):
        # el panel se suelta antes: lo que ensena es de antes de restaurar y
        # al cambiar de imagen se guardaria encima
        self.detach_note_editors()
        visibles = list(self.model.paths())
        # tras deshacer sueles querer repetir sobre lo mismo: no se pierde
        antes = set(self.selected_images())
        actual = self.current_image_path()
        self.folders = snap["folders"]
        self.categories = snap["categories"]
        self.edits = snap["edits"]
        self.video_marks = snap.get("video_marks", {})
        self.video_reviews = snap.get("video_reviews", {})
        self.notes = snap.get("notes", {})
        self.folder_comments = dict(snap.get("folder_comments", {}))
        self.removed = set(snap.get("removed", set()))
        self._set_mode(self.cmb_folder_order, snap["folder_order"])
        self._set_mode(self.cmb_cat_order, snap["category_order"])
        self.refresh_folders()
        self.refresh_categories()
        self.refresh_images()
        self.model.invalidate(set(visibles) | set(self.model.paths()))
        self.reselect(antes, actual)
        self.reload_note_editors()
        self.view.viewport().update()
        if self.preview.comparing:
            self.preview.compare(self.preview.path, self.preview.path_b,
                                 self.preview.sld_opacity.value())
        elif (self.preview.showing_video and self.preview.loaded_path == self.preview.path
              and self.preview.path in self.model.paths()):
            # el mismo video: se repintan las marcas sin recargarlo, que si no
            # deshacer un fotograma clave te devolveria al principio
            self.preview.refresh_marks()
        elif self.preview.path:
            self.preview.show_path(self.preview.path, immediate=True)
        self._reload_panel_if_stale()
        self.touch()

    def reselect(self, paths: set, actual: str | None):
        if not paths:
            return
        sm = self.view.selectionModel()
        primera = None
        for fila, p in enumerate(self.model.paths()):
            if p in paths:
                idx = self.model.index(fila)
                sm.select(idx, sm.SelectionFlag.Select)
                if primera is None or p == actual:
                    primera = idx
        if primera is not None:
            sm.setCurrentIndex(primera, sm.SelectionFlag.NoUpdate)

    def undo(self):
        self.commit_note()                  # lo recien escrito es lo primero que se deshace
        self._commit_panel()                # y lo recien dibujado en la vista previa
        if not self._undo:
            self.statusBar().showMessage("Nothing to undo.", 3000)
            return
        desc, snap = self._undo.pop()
        self._redo.append((desc, self.snapshot()))
        self.restore(snap)
        self.statusBar().showMessage("Undone: %s" % shown_text(desc), 5000)

    def redo(self):
        self.commit_note()
        self._commit_panel()
        if not self._redo:
            self.statusBar().showMessage("Nothing to redo.", 3000)
            return
        desc, snap = self._redo.pop()
        self._undo.append((desc, self.snapshot()))
        self.restore(snap)
        self.statusBar().showMessage("Redone: %s" % shown_text(desc), 5000)

    # ---------------- fotogramas clave de los videos ---------------------- #
    def marks_of(self, path: str | None) -> list[int]:
        return list(self.video_marks.get(path, [])) if path else []

    def set_video_marks(self, path: str, marks: list[int], descripcion: str):
        """Como las ediciones: se guarda en la biblioteca y se deshace."""
        self.push_undo(with_name(descripcion, path))
        limpias = sorted({int(m) for m in marks})
        if limpias:
            self.video_marks[path] = limpias
        else:
            self.video_marks.pop(path, None)
        self.touch()

    # ---------------- comentarios y dibujos sobre los videos --------------- #
    def reviews_of(self, path: str | None) -> list[dict]:
        return list(self.video_reviews.get(path, [])) if path else []

    def set_video_reviews(self, path: str, items: list[dict], descripcion: str):
        """Como los fotogramas clave: a la biblioteca, y se deshace."""
        self.push_undo(with_name(descripcion, path))
        if items:
            self.video_reviews[path] = list(items)
        else:
            self.video_reviews.pop(path, None)
        self.touch()

    def video_pdf_frames(self, paths: list[str], con_progreso: bool = True
                         ) -> dict[str, tuple[list[dict], list[QImage]]] | None:
        """{video: (anotaciones, fotogramas)} con lo que va al PDF de cada uno:
        sus fotogramas anotados o, sin ninguno, el primero y el ultimo. None si
        se cancelo. La barra de progreso es lo unico con ventana."""
        planes = {p: video_pdf_marks(self.reviews_of(p)) for p in paths}
        total = sum(len(v) for v in planes.values())
        progreso = None
        cancelado = [False]
        hechos = [0]
        if con_progreso:
            progreso = QProgressDialog("Taking the frames of the video\u2026", "Cancel",
                                       0, total, self)
            progreso.setWindowTitle(APP_NAME)
            progreso.setWindowModality(Qt.WindowModality.WindowModal)
            progreso.setMinimumDuration(0)
            progreso.setValue(0)

        def avanza(n: int, _total: int):
            if progreso is None:
                return True
            progreso.setValue(hechos[0] + n)
            if progreso.wasCanceled():
                cancelado[0] = True
                return False
            return True
        out = {}
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for p, lista in planes.items():
                g = FrameGrabber(p, self)
                frames = g.grab([a["ms"] for a in lista], avanza)
                tiempos, frame_us = list(g.times_ms), g.frame_us
                g.deleteLater()
                if cancelado[0]:
                    return None
                hechos[0] += len(lista)
                out[p] = settle_video_marks(lista, frames, tiempos, frame_us)
        finally:
            QApplication.restoreOverrideCursor()
            if progreso is not None:
                progreso.close()
        return out

    def write_video_review(self, path: str, destino: str, con_progreso: bool = True) -> int | None:
        """El PDF con un fotograma por anotacion (o el primero y el ultimo, si
        no tiene). Devuelve cuantos fotogramas no se pudieron leer, o None si
        se cancelo. Sin dialogos (salvo la barra de progreso), para que las
        pruebas usen este mismo camino."""
        leidos = self.video_pdf_frames([path], con_progreso)
        if leidos is None:
            return None
        lista, frames = leidos[path]
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            write_review_pdf(path, lista, frames, destino)
        finally:
            QApplication.restoreOverrideCursor()
        return sum(1 for f in frames if f.isNull())

    def export_video_review(self, path: str):
        """El boton Export PDF del modo anotar."""
        self.commit_note()
        lista = self.reviews_of(path)
        base = os.path.splitext(shown_name(path) or "video")[0]
        destino, _ = QFileDialog.getSaveFileName(
            self, "Export comments of the video to PDF",
            os.path.join(self.export_dir or str(Path.home()),
                         safe_file_name("Comments - %s" % base) + ".pdf"),
            "PDF (*.pdf)")
        if not destino:
            return
        if not os.path.splitext(destino)[1]:
            destino += ".pdf"
        try:
            falladas = self.write_video_review(path, destino)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, "Could not write the PDF:\n%s" % e)
            return
        if falladas is None:
            return
        self.export_dir = os.path.dirname(destino)
        self.touch()
        caja = QMessageBox(self)
        caja.setWindowTitle(APP_NAME)
        if lista:
            caja.setText("%d comment%s saved to:\n%s" % (
                len(lista), "" if len(lista) == 1 else "s", destino))
        else:
            caja.setText("The video has no comments or drawings: its first and last frame "
                         "saved to:\n%s" % destino)
        if falladas:
            caja.setInformativeText("%d frame%s could not be read from the video: its page has "
                                    "a grey picture with the drawing." % (
                                        falladas, "" if falladas == 1 else "s"))
        b_abrir = caja.addButton("Open", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton(QMessageBox.StandardButton.Close)
        caja.exec()
        if caja.clickedButton() is b_abrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(destino))

    def write_video_annotated(self, path: str, destino: str,
                              con_progreso: bool = True) -> tuple[bool, str]:
        """El video con sus anotaciones encima, en 'destino'. (bien, por que no)."""
        if not HAS_VIDEO_EXPORT:
            return False, "this build cannot write video"
        progreso = None
        if con_progreso:
            progreso = QProgressDialog("Writing the video with its annotations\u2026", "Cancel",
                                       0, 1000, self)
            progreso.setWindowTitle(APP_NAME)
            progreso.setWindowModality(Qt.WindowModality.WindowModal)
            progreso.setMinimumDuration(0)
            progreso.setValue(0)

        def avanza(ms: int, total: int):
            if progreso is None:
                return True
            progreso.setValue(min(999, int(ms * 1000 / total)) if total > 0 else 0)
            return not progreso.wasCanceled()
        escritor = AnnotatedVideoWriter(path, self.reviews_of(path), destino, self)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            return escritor.run(avanza)
        finally:
            QApplication.restoreOverrideCursor()
            if progreso is not None:
                progreso.close()
            escritor.deleteLater()

    def export_video_annotated(self, path: str):
        """El boton Video del modo anotar."""
        self.commit_note()
        if not HAS_VIDEO_EXPORT:
            QMessageBox.information(self, APP_NAME, "This build of DriloBoard cannot write "
                                    "video: it needs Qt 6.8 or later.")
            return
        lista = self.reviews_of(path)
        if not lista:
            QMessageBox.information(self, APP_NAME, "This video has no drawings or comments "
                                    "yet: there is nothing to put on it.")
            return
        base = os.path.splitext(shown_name(path) or "video")[0]
        destino, _ = QFileDialog.getSaveFileName(
            self, "Export the video with its annotations",
            os.path.join(self.export_dir or str(Path.home()),
                         safe_file_name("%s - annotated" % base) + ".mp4"),
            "MP4 video (*.mp4)")
        if not destino:
            return
        if os.path.splitext(destino)[1].lower() != ".mp4":
            destino += ".mp4"
        if canon_path(destino) == canon_path(path):
            QMessageBox.warning(self, APP_NAME, "Choose another name: that is the original "
                                "video, and DriloBoard never writes over your files.")
            return
        bien, error = self.write_video_annotated(path, destino)
        if not bien:
            if error != "cancelled":
                QMessageBox.warning(self, APP_NAME, "Could not write the video:\n%s" % error)
            return
        self.export_dir = os.path.dirname(destino)
        self.touch()
        caja = QMessageBox(self)
        caja.setWindowTitle(APP_NAME)
        caja.setText("Video with %d annotation%s saved to:\n%s" % (
            len(lista), "" if len(lista) == 1 else "s", destino))
        b_abrir = caja.addButton("Open", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton(QMessageBox.StandardButton.Close)
        caja.exec()
        if caja.clickedButton() is b_abrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(destino))

    # ---------------- edicion no destructiva ------------------------------ #
    def edit_of(self, path: str | None) -> dict | None:
        return self.edits.get(path) if path else None

    def preview_edit_of(self, path: str | None) -> dict | None:
        """Como edit_of, pero sin ediciones mientras se mantiene Z."""
        return None if self._before else self.edit_of(path)

    def set_before(self, activo: bool):
        """Antes / despues: con Z pulsada la vista previa ensena el original."""
        self._before = activo
        pv = self.preview
        if pv.comparing:
            pv.compare(pv.path, pv.path_b, pv.sld_opacity.value())
        elif pv.path and not is_video(pv.path):
            pv.show_path(pv.path, immediate=True)
        self.statusBar().showMessage("BEFORE \u2014 original, no edits (release Z)"
                                     if activo else "", 0)

    def is_edited(self, path: str | None) -> bool:
        return bool(path) and not is_empty_edit(self.edits.get(path))

    def set_edit(self, path: str, edit: dict | None):
        self.push_undo(with_name("edit", path))
        anterior = self.edits.get(path)
        if edit_signature(anterior) != edit_signature(edit):
            drop_thumb_cache(path, anterior)    # su miniatura ya no vale
        if is_empty_edit(edit):
            self.edits.pop(path, None)
        else:
            self.edits[path] = edit
        self.refresh_edited([path])

    def refresh_edited(self, paths: list[str]):
        self.model.invalidate(paths)
        self.view.viewport().update()
        if self.preview.comparing:
            self.preview.compare(self.preview.path, self.preview.path_b,
                                 self.preview.sld_opacity.value())
        elif self.preview.path in paths:
            self.preview.show_path(self.preview.path, immediate=True)
        self._reload_panel_if_stale(paths)
        self.touch()

    def edit_current(self):
        path = self.current_image_path()
        if not path:
            self.statusBar().showMessage("Pick an image first.", 4000)
            return
        if is_video(path):
            self.statusBar().showMessage(
                "Videos can be played, sorted and exported, but not edited.", 5000)
            return
        self.edit_somewhere(path)

    def edit_somewhere(self, path: str):
        """La ventana propia del editor. Lo que llevaba la vista previa se
        guarda antes, para que la ventana empiece desde ahi."""
        if self._panel is not None and self._panel.path == path:
            self._commit_panel()
        self.edit_path(path)
        self._sync_panel()                      # la misma imagen no se edita en dos sitios

    def edit_path(self, path: str, receta: dict | None = None):
        """Abre el editor en su propia ventana, sin bloquear la principal: se
        puede minimizar esta y trabajar solo en el editor (iPad, proyector).
        'receta': lo que ya se llevaba hecho sin guardar (viene del modo editar)."""
        abierto = self._editors.get(path)
        if abierto is not None:                 # ya esta abierto: se trae delante
            abierto.showNormal()
            abierto.raise_()
            abierto.activateWindow()
            return
        d = EditorDialog(path, receta if receta is not None else self.edits.get(path),
                         self, independiente=True)
        if receta is not None:                  # lo traido aun no esta guardado
            d._sig_inicial = edit_signature(
                normalize_layers(dict(empty_edit(), **(self.edits.get(path) or {}))))
        d.setScreen(self.screen())
        self._editors[path] = d
        d.finished.connect(lambda r, d=d, path=path: self._editor_closed(path, d, r))
        d.show()
        d.raise_()
        d.activateWindow()

    # ---------------- el editor en la vista previa ----------------------- #
    def _panel_target(self) -> str | None:
        """La imagen que se puede dibujar en la vista previa ahora, o None."""
        if not self.chk_preview.isChecked() or self.preview.comparing or self._closing:
            return None
        path = self.current_image_path()
        if not path or is_video(path) or is_gif(path) or path in self._editors:
            return None
        return path if os.path.isfile(path) else None

    def _sync_panel(self):
        """Pone en la vista previa el editor de la imagen elegida, o lo quita
        (un video, un GIF, al comparar, sin vista previa). Lo hecho en la
        imagen anterior se guarda al irse de ella."""
        self._panel_timer.stop()
        quiero = self._panel_target()
        d = self._panel
        if d is not None and d.path == quiero:
            self.preview.show_editor(True)      # se fue y volvio en menos de la espera
            self._reload_panel_if_stale()
            return
        self._drop_panel(guardar=True)
        if quiero:
            self._make_panel(quiero)

    def _make_panel(self, path: str):
        d = EditorDialog(path, self.edits.get(path), self, incrustado=True,
                         zonas=self.edit_zones, anchos=self.edit_zone_widths)
        d.zones_changed.connect(self._on_zones_changed)
        d.pop_out.connect(lambda p=path: self.edit_somewhere(p))
        d.lienzo.splitterMoved.connect(lambda *_: self._remember_zone_widths())
        d.view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._panel = d
        self.preview.set_editor(d)
        self._route_shortcuts(d)

    def _drop_panel(self, guardar: bool):
        d = self._panel
        if d is None:
            return
        if guardar:
            self._commit_panel()
        self._remember_zone_widths()
        self._panel = None
        self._unroute_shortcuts()
        foco = QApplication.focusWidget()
        if foco is not None and (foco is d or d.isAncestorOf(foco)
                                 or d.zona_abajo.isAncestorOf(foco)):
            self.view.setFocus()                # que el foco no se vaya con el editor
        self.preview.clear_editor()
        d.dispose()

    def _commit_panel(self):
        """Lo dibujado en la vista previa pasa a la biblioteca: un paso de deshacer."""
        d = self._panel
        if d is None or self._committing or not d.is_dirty():
            return
        self._committing = True
        try:
            d._sig_inicial = edit_signature(d.edit)     # lo de la biblioteca, desde ya
            self.set_edit(d.path, copy.deepcopy(d.edit))
        finally:
            self._committing = False

    def _reload_panel_if_stale(self, paths=None):
        """La receta de la imagen cambio por otro lado (deshacer, girar desde
        las miniaturas, importar): el editor vuelve a empezar desde ella."""
        d = self._panel
        if d is None or self._committing or (paths is not None and d.path not in paths):
            return
        # lo del editor ya estaba guardado: cualquier cambio en la biblioteca
        # pasa antes por push_undo, que lo guarda
        if edit_signature(self.edits.get(d.path)) != d._sig_inicial:
            self._drop_panel(guardar=False)
            self._sync_panel()

    def _on_zones_changed(self, zonas: dict):
        self.edit_zones = clean_edit_zones(zonas)
        self.touch()

    def _remember_zone_widths(self):
        d = self._panel
        if d is not None and d.isVisible():
            anchos = d.zone_widths()
            if all(a >= 0 for a in anchos):
                self.edit_zone_widths = anchos
                self.touch()

    def _route_shortcuts(self, ed):
        """El editor y la ventana tienen atajos iguales (Ctrl+Z, 0, Ctrl+E...) y
        dos iguales en la misma ventana se anulan. Se callan los dos y uno nuevo
        reparte: si estas en el editor, al editor; si no (miniaturas, carpetas),
        a la biblioteca, como siempre. Un atajo estandar lleva varias teclas
        (rehacer: Ctrl+Y y Cmd+Mayus+Z): cuentan todas."""
        self._unroute_shortcuts()

        def del_editor(obj) -> bool:
            p = obj.parent()
            return isinstance(p, QWidget) and (p is ed or ed.isAncestorOf(p)
                                               or ed.zona_abajo.isAncestorOf(p))

        def teclas(obj) -> set:
            lista = obj.keys() if isinstance(obj, QShortcut) else obj.shortcuts()
            return {k.toString() for k in lista if not k.isEmpty()}

        propios = [sc for sc in ed.findChildren(QShortcut) if sc.isEnabled()]
        mios = [sc for sc in self.findChildren(QShortcut)
                if sc.isEnabled() and not del_editor(sc)]
        acciones = [a for a in self.findChildren(QAction)
                    if a.shortcuts() and not del_editor(a)]
        de_ed = set().union(*(teclas(sc) for sc in propios)) if propios else set()
        de_ve = set().union(*(teclas(o) for o in mios + acciones)) if mios or acciones \
            else set()
        choque = de_ed & de_ve
        if not choque:
            return
        p_mudos = [sc for sc in propios if teclas(sc) & choque]
        m_mudos = [sc for sc in mios if teclas(sc) & choque]
        a_mudas = [a for a in acciones if teclas(a) & choque]
        # al callar un atajo se callan todas sus teclas: todas necesitan reparto
        todas = set().union(*(teclas(o) for o in p_mudos + m_mudos + a_mudas))
        for sc in p_mudos + m_mudos:
            sc.setEnabled(False)
            self._muted.append((sc, None))
        for a in a_mudas:
            self._muted.append((a, a.shortcuts()))
            a.setShortcuts([])
        for k in sorted(todas):
            r = QShortcut(QKeySequence(k), self)
            r.activated.connect(
                lambda e=ed, p=[sc for sc in p_mudos if k in teclas(sc)],
                m=[sc for sc in m_mudos if k in teclas(sc)],
                a=[x for x in a_mudas if k in teclas(x)]: self._dispatch(e, p, m, a))
            self._routers.append(r)

    def _dispatch(self, ed, propios, mios, acciones):
        foco = QApplication.focusWidget()
        en_editor = foco is not None and (foco is ed or ed.isAncestorOf(foco)
                                          or ed.zona_abajo.isAncestorOf(foco))
        if propios and (en_editor or not (mios or acciones)):
            for sc in propios:
                sc.activated.emit()
            return
        for sc in mios:
            sc.activated.emit()
        for a in acciones:
            a.trigger()

    def _unroute_shortcuts(self):
        for r in self._routers:
            r.setEnabled(False)
            r.deleteLater()
        self._routers = []
        for obj, atajos in self._muted:
            try:
                if atajos is None:
                    obj.setEnabled(True)
                else:
                    obj.setShortcuts(atajos)
            except RuntimeError:                # murio con su editor
                pass
        self._muted = []

    def _editor_closed(self, path: str, d, resultado: int):
        if self._editors.get(path) is d:
            del self._editors[path]
        if resultado == QDialog.DialogCode.Accepted:
            self.set_edit(path, d.edit)
            self.statusBar().showMessage(
                "Edit saved (the original file was not touched).", 6000)
        d.deleteLater()
        if not self._closing:
            self._sync_panel()

    def open_adjust(self):
        sel = [p for p in self.selected_images() if not is_video(p)]
        if not sel:
            self.statusBar().showMessage("Pick an image first.", 4000)
            return
        if getattr(self, "_adjust", None):
            self._adjust.close()
        self._adjust = AdjustPanel(self, sel)
        self._adjust.show()

    def apply_adjust(self, paths: list[str], cambios: dict):
        for p in paths:
            anterior = self.edits.get(p)
            e = dict(empty_edit(), **(anterior or {}))
            e.update(cambios)
            drop_thumb_cache(p, anterior)
            if is_empty_edit(e):
                self.edits.pop(p, None)
            else:
                self.edits[p] = e
        self.refresh_edited(paths)

    def quick_edit(self, cambio: str):
        """Rotar o voltear de golpe todo lo seleccionado, sin abrir el editor."""
        sel = [p for p in self.selected_images() if not is_video(p)]
        if not sel:
            if self.selected_images():
                self.statusBar().showMessage("Videos cannot be edited.", 4000)
            return
        nombres = {"izquierda": "rotate left", "derecha": "rotate right",
                   "flip_h": "flip horizontally", "flip_v": "flip vertically",
                   "reset": "remove edits"}
        self.push_undo("%s (%d images)" % (nombres.get(cambio, cambio), len(sel)))
        for p in sel:
            e = dict(empty_edit(), **(self.edits.get(p) or {}))
            drop_thumb_cache(p, self.edits.get(p))   # la miniatura vieja sobra
            if cambio == "izquierda":
                e["rot"] = (e["rot"] - 90) % 360
            elif cambio == "derecha":
                e["rot"] = (e["rot"] + 90) % 360
            elif cambio in ("flip_h", "flip_v"):
                e[cambio] = not e[cambio]
            elif cambio == "reset":
                e = empty_edit()
            if is_empty_edit(e):
                self.edits.pop(p, None)
            else:
                self.edits[p] = e
        self.refresh_edited(sel)
        self.statusBar().showMessage("%d image(s) changed" % len(sel), 4000)

    def export_selected(self):
        sel = self.selected_images()
        if not sel:
            self.statusBar().showMessage("Select the images to export first.",
                                         5000)
            return
        carpeta = QFileDialog.getExistingDirectory(
            self, "Folder to export the copies into", self.export_dir or "")
        if not carpeta:
            return
        self.export_dir = carpeta
        hechas, fallos = 0, []
        for n, p in enumerate(sel, 1):
            destino = unique_path(os.path.join(carpeta, os.path.basename(p)))
            if is_video(p) or (is_gif(p) and not self.is_edited(p)):
                # un video no tiene ediciones: se copia tal cual. Un GIF sin
                # editar, tambien: reescrito saldria un PNG sin la animacion
                try:
                    shutil.copy2(p, destino)
                    ok, err = True, destino
                except OSError as e:
                    ok, err = False, str(e)
            else:
                ok, err = export_edited(p, self.edits.get(p), destino)
            hechas += 1 if ok else 0
            if not ok:
                fallos.append("%s: %s" % (shown_name(p) or "file %d" % n,
                                          scrub_name(err, p)))
        self.touch()
        aviso = "%d copy/copies saved to:\n%s" % (hechas, carpeta)
        if fallos:
            aviso += "\n\nCould not be saved:\n" + "\n".join(fallos[:8])
        QMessageBox.information(self, APP_NAME, aviso)

    # ---------------- marcas A y B ---------------------------------------- #
    def mark_of(self, path: str | None) -> str | None:
        if path and path == self.mark_a:
            return "A"
        if path and path == self.mark_b:
            return "B"
        return None

    def current_image_path(self) -> str | None:
        """La imagen sobre la que actuar: la seleccionada, o la que tiene el foco."""
        sel = self.selected_images()
        if len(sel) == 1:
            return sel[0]
        idx = self.view.currentIndex()
        return idx.data(PATH_ROLE) if idx.isValid() else None

    def mark_image(self, slot: str, path: str | None = None):
        path = path or self.current_image_path()
        if not path:
            self.statusBar().showMessage("Pick an image first.", 4000)
            return
        if is_video(path):
            self.statusBar().showMessage("A/B comparison works with images only.", 5000)
            return
        otro = "B" if slot == "A" else "A"
        movida = False
        if self.mark_of(path) == otro:          # no puede ser A y B a la vez
            setattr(self, "mark_" + otro.lower(), None)
            movida = True
        setattr(self, "mark_" + slot.lower(), path)
        self.statusBar().showMessage(
            "%s marked as %s%s" % (shown_name(path) or "Image", slot,
                                   "  (no longer %s)" % otro if movida else ""), 5000)
        self.update_marks(compare=True)

    def clear_marks(self):
        self.mark_a = self.mark_b = None
        if self.preview.comparing:
            self.preview.stop_compare()
        self.update_marks()

    def update_marks(self, compare: bool = False):
        corto = lambda p: ((shown_name(p)[:22] or "\u2713") if p else "—")
        self.lbl_marks.setText("A: %s    B: %s" % (corto(self.mark_a),
                                                   corto(self.mark_b)))
        ambas = bool(self.mark_a and self.mark_b)
        self.b_compare.setEnabled(ambas or len(self.view.selectedIndexes()) == 2)
        self.view.viewport().update()               # repinta las insignias
        if compare and ambas:
            self.compare_selected()

    def on_selection_changed(self, *_):
        self.b_compare.setEnabled(bool(self.mark_a and self.mark_b)
                                  or len(self.view.selectedIndexes()) == 2)
        self.update_average()

    def update_average(self):
        """Nota media de los archivos seleccionados, junto a los botones."""
        if not hasattr(self, "lbl_avg"):
            return
        sel = [p for p in self.selected_images() if p not in self.removed] \
            if self.show_notes else []
        if len(sel) < 2:
            self.lbl_avg.hide()
            return
        st = grade_stats(sel, self.notes)
        if st["avg"] is None:
            self.lbl_avg.setText("<span style='color:%s'>\u00d8 \u2014  \u00b7  no grades in "
                                 "the %d selected</span>" % (theme_color("dim"), st["n"]))
            self.lbl_avg.setToolTip("")
        else:
            self.lbl_avg.setText(
                "<b style='color:%s'>\u00d8 %s</b> <span style='color:%s'>\u00b7 %d of %d graded"
                "</span>" % (grade_color(st["avg"]), format_grade(round(st["avg"], 2)),
                             theme_color("dim"), st["graded"], st["n"]))
            self.lbl_avg.setToolTip(
                "Average grade of the %d selected files (%d have a grade; the others do not "
                "count)\nLowest %s  \u00b7  highest %s" % (
                    st["n"], st["graded"], format_grade(st["min"]), format_grade(st["max"])))
        self.lbl_avg.show()

    def compare_selected(self):
        a, b = self.mark_a, self.mark_b
        if not (a and b):                    # sin marcas, valen las dos elegidas
            sel = self.selected_images()
            if len(sel) != 2:
                self.statusBar().showMessage(
                    "Mark one image as A and another as B, or select two.", 6000)
                return
            a, b = sel
        if is_video(a) or is_video(b):
            self.statusBar().showMessage("A/B comparison works with images only.", 5000)
            return
        if not self.chk_preview.isChecked():
            self.chk_preview.setChecked(True)      # hace falta donde ensenarlas
        self.preview.compare(a, b, self.preview.sld_opacity.value())
        self.statusBar().showMessage(
            "Comparing A and B: drag the opacity slider to cross-fade.", 6000)

    def open_viewer_current(self):
        if self.preview.comparing and self.preview.path and self.preview.path_b:
            # la comparacion se lleva tal cual a la ventana grande
            ImageViewer(self.model.paths(), 0, self,
                        compare_pair=(self.preview.path, self.preview.path_b),
                        opacity=self.preview.sld_opacity.value()).exec()
            return
        idx = self.view.currentIndex()
        self.open_viewer(idx if idx.isValid() else self.model.index(0))

    def on_grid_double_click(self, index):
        """Doble clic: una imagen se abre en el editor; un video o un GIF, que
        el editor no admite, en la ventana grande."""
        path = index.data(PATH_ROLE) if index.isValid() else None
        if not path or is_video(path) or is_gif(path):
            self.open_viewer(index)
            return
        self.edit_somewhere(path)

    def open_viewer(self, index):
        paths = self.model.paths()
        if paths:
            ImageViewer(paths, max(0, index.row()), self).exec()

    def removed_in(self, folder: str) -> list[str]:
        """Los quitados que cuelgan de esa carpeta (con sus subcarpetas)."""
        raiz = os.path.normpath(folder)
        return [p for p in self.removed
                if os.path.normpath(os.path.dirname(p)) == raiz
                or os.path.normpath(os.path.dirname(p)).startswith(raiz + os.sep)]

    def reset_folder(self, folder: str):
        self.restore_removed(self.removed_in(folder))

    def folder_menu(self, pos):
        it = self.folder_tree.itemAt(pos)
        if it is None:
            return
        folder = it.data(0, Qt.ItemDataRole.UserRole)
        m = QMenu(self)
        m.addAction("Show in Finder" if MAC else "Show in file manager",
                    lambda: open_folder_in_file_manager(folder))
        m.addAction("Copy path", lambda: QApplication.clipboard().setText(folder))
        m.addSeparator()
        n = len(self.removed_in(folder))
        a = m.addAction("Reset folder (%d removed)" % n if n else "Reset folder",
                        lambda: self.reset_folder(folder))
        a.setEnabled(n > 0)
        a.setToolTip("Show again every file of this folder that you removed from DriloBoard")
        m.exec(self.folder_tree.viewport().mapToGlobal(pos))

    def image_menu(self, pos):
        idx = self.view.indexAt(pos)
        if not idx.isValid():
            return
        sel = self.selected_images() or [idx.data(PATH_ROLE)]
        m = QMenu(self)
        m.addAction("Open", lambda: self.open_viewer(idx))
        m.addAction("Show in Finder" if MAC else "Show in file manager",
                    lambda: reveal_in_file_manager(idx.data(PATH_ROLE)))
        m.addAction("Copy path",
                    lambda: QApplication.clipboard().setText("\n".join(sel)))
        path = idx.data(PATH_ROLE)
        quitadas = [p for p in sel if p in self.removed]
        if quitadas:
            m.insertAction(m.actions()[0], QAction(
                "Recover (%d)" % len(quitadas) if len(quitadas) > 1 else "Recover", m,
                triggered=lambda: self.restore_removed(quitadas)))
            m.insertSeparator(m.actions()[1])
            if len(quitadas) == len(sel):       # lo quitado no se edita ni se califica
                m.exec(self.view.viewport().mapToGlobal(pos))
                return
            sel = [p for p in sel if p not in self.removed]
        # marcar, comparar y editar son cosa de imagenes
        solo_videos = all(is_video(p) for p in sel)
        m.addSeparator()
        if not is_video(path):
            m.addAction("Mark as image A", lambda: self.mark_image("A", path))
            m.addAction("Mark as image B", lambda: self.mark_image("B", path))
        if self.mark_a or self.mark_b:
            m.addAction("Clear the A/B marks", self.clear_marks)
        if self.mark_a and self.mark_b:
            m.addAction("Compare A and B (opacity)", self.compare_selected)
        elif len(sel) == 2 and not any(is_video(p) for p in sel):
            m.addAction("Compare the 2 selected (opacity)", self.compare_selected)
        m.addSeparator()
        if not solo_videos:
            ed = m.addMenu("Edit")
            if not is_video(path):
                ed.addAction("Open the editor\u2026", self.edit_current)
                ed.addSeparator()
            ed.addAction("Rotate 90 left", lambda: self.quick_edit("izquierda"))
            ed.addAction("Rotate 90 right", lambda: self.quick_edit("derecha"))
            ed.addAction("Flip horizontally", lambda: self.quick_edit("flip_h"))
            ed.addAction("Flip vertically", lambda: self.quick_edit("flip_v"))
            ed.addSeparator()
            ed.addAction("Adjust (live sliders)\u2026", self.open_adjust)
            if any(self.is_edited(p) for p in sel):
                ed.addSeparator()
                ed.addAction("Remove the edits", lambda: self.quick_edit("reset"))
        m.addAction("Remove from DriloBoard (%d)  \u2014  not from the disk" % len(sel)
                    if len(sel) > 1 else "Remove from DriloBoard  \u2014  not from the disk",
                    lambda: self.remove_selected(sel))
        m.addSeparator()
        m.addAction("Export images with the edits applied\u2026", self.export_selected)
        m.addAction("Export to PDF\u2026", self.export_selected_pdf)
        m.addAction("One PDF per folder (per student)\u2026", self.export_folders_pdf)
        if self.show_notes:
            m.addAction("Grade / comment\u2026", lambda: self.note_from_menu(idx))
        m.addSeparator()
        if self.categories:
            sub = m.addMenu("Assign to")
            for c, depth in iter_cats(self.categories):
                sub.addAction("    " * depth + c["name"],
                              lambda n=c["name"]: self.assign_paths(n, sel))
        current_cats = {c["name"] for p in sel for c in self.cats_for_path(p)}
        if current_cats:
            sub = m.addMenu("Remove from")
            for n in sorted(current_cats):
                sub.addAction(n, lambda n=n: self.unassign_paths(n, sel))
        m.exec(self.view.viewport().mapToGlobal(pos))

    def note_from_menu(self, idx):
        self.view.selectionModel().setCurrentIndex(
            idx, self.view.selectionModel().SelectionFlag.NoUpdate)
        self.sync_note_panel()
        self.focus_note()

    # ---------------- estado ---------------------------------------------- #
    def touch(self):
        self._save_timer.start()

    def save_state(self):
        data = {
            "folders": self.folders,
            "recursive": self.recursive,
            "icon": self.slider.value(),
            "show_names": self.chk_names.isChecked(),
            "blind": _blind,
            "categories": self.categories,
            "preview": self.chk_preview.isChecked(),
            "folder_order": self.cmb_folder_order.currentData(),
            "category_order": self.cmb_cat_order.currentData(),
            "edits": {p: e for p, e in self.edits.items() if not is_empty_edit(e)},
            "export_dir": self.export_dir,
            "splitter": self.side_widths(),
            "side_open": [self.side_left.abierto, self.side_right.abierto],
            "center_splitter": self.center_split.sizes(),
            "geometry": [self.x(), self.y(), self.width(), self.height()],
            "theme": _theme,
            "videos": self.show_videos,
            "autoplay": PreviewPane.autoplay,
            "video_marks": self.video_marks,
            "video_reviews": self.video_reviews,
            "notes": self.notes,
            "folder_comments": self.folder_comments,
            "show_notes": self.show_notes,
            "preview_notes": self.preview_notes,
            "viewer_notes": self.viewer_notes,
            "note_font": self.note_font,
            "note_height": self.note_heights[False],
            "note_height_compact": self.note_heights[True],
            "bank_window": self.bank_state(),
            "pdf_before_after": self.pdf_before_after,
            "pdf_name_affixes": self.pdf_affixes,
            "removed": sorted(self.removed),
            "folders_done": sorted(self.folders_done),
            "folders_auto": sorted(self.folders_auto),
            "track_time": self.tracker.enabled,
            "show_timer": self.show_timer,
            "times": self.times,
            "edit_zones": self.edit_zones,
            "edit_zones_rev": EDIT_ZONES_REV,
            "edit_zone_widths": self.edit_zone_widths,
            "onion": dict(PreviewPane.onion_prefs),
            "review_smooth": PreviewPane.review_smooth,
            "review_hold": PreviewPane.review_hold,
            "video_loop": PreviewPane.loop_default,
            "edit_smooth": EditorDialog.smooth,
            "ai_control": self.ai_control,
        }
        try:
            if not self._backed_up and STATE_FILE.exists():
                # la biblioteca tal como estaba al abrir: si algo sale mal en
                # esta sesion, se puede volver a ella
                shutil.copy2(STATE_FILE, STATE_FILE.with_name(STATE_FILE.name + ".bak"))
            self._backed_up = True
            tmp = STATE_FILE.with_suffix(".tmp")
            # sin sangria: con bibliotecas grandes ocupa menos de la mitad y se
            # escribe tres veces mas rapido (se guarda a cada cambio)
            tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                           encoding="utf-8")
            tmp.replace(STATE_FILE)
        except OSError as e:
            self.statusBar().showMessage("Could not save: %s" % e, 6000)

    def load_state(self):
        if not STATE_FILE.exists():
            return
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("it is not a DriloBoard library")
        except Exception as e:
            self._library_damaged(e)
            return
        # una carpeta que no esta (el USB sin enchufar, OneDrive sin abrir) se
        # queda en la lista: antes se tiraba y el siguiente guardado la perdia
        self.folders = list(dict.fromkeys(
            canon_path(f) for f in data.get("folders", []) if isinstance(f, str) and f))
        self._missing_at_start = [f for f in self.folders if not os.path.isdir(f)]
        # normalize_cats migra el formato plano de versiones anteriores
        self.categories = normalize_cats(data.get("categories", []))
        for c, _ in iter_cats(self.categories):
            c["images"] = list(dict.fromkeys(
                canon_path(p) for p in c["images"] if isinstance(p, str)))
        crudo = data.get("edits", {})
        crudo = crudo if isinstance(crudo, dict) else {}
        self.edits = canon_keys({p: dict(empty_edit(), **e)
                                 for p, e in crudo.items() if isinstance(e, dict)})
        self.edits = {p: e for p, e in self.edits.items() if not is_empty_edit(e)}
        self.video_marks = canon_keys(clean_video_marks(data.get("video_marks")),
                                      lambda a, b: sorted(set(a) | set(b)))
        self.video_reviews = canon_keys(clean_reviews(data.get("video_reviews")),
                                        merge_reviews)
        self.notes = canon_keys(clean_notes(data.get("notes")))
        crudo = data.get("folder_comments")
        self.folder_comments = {canon_path(f): t for f, t in crudo.items()
                                if isinstance(f, str) and isinstance(t, str) and t.strip()} \
            if isinstance(crudo, dict) else {}
        for clave, destino in (("folders_done", self.folders_done),
                               ("folders_auto", self.folders_auto)):
            crudo = data.get(clave)
            if isinstance(crudo, list):
                destino.update(canon_path(p) for p in crudo if isinstance(p, str))
        self.export_dir = data.get("export_dir", "")
        self._set_mode(self.cmb_folder_order, data.get("folder_order", "manual"))
        self._set_mode(self.cmb_cat_order, data.get("category_order", "manual"))
        self.recursive = bool(data.get("recursive", False))
        self.chk_recursive.setChecked(self.recursive)
        self.chk_videos.blockSignals(True)          # el refresco viene despues
        self.chk_videos.setChecked(bool(data.get("videos", False)) and HAS_VIDEO)
        self.chk_videos.blockSignals(False)
        self.set_show_videos(self.chk_videos.isChecked())
        self.chk_autoplay.setChecked(bool(data.get("autoplay", False)) and HAS_VIDEO)
        self.chk_names.setChecked(bool(data.get("show_names", True)))
        self.set_blind(bool(data.get("blind", False)))
        self.viewer_notes = bool(data.get("viewer_notes", True))
        af = data.get("pdf_name_affixes")
        if isinstance(af, list) and len(af) == 2 and all(isinstance(x, str) for x in af):
            self.pdf_affixes = list(af)
        quitados = data.get("removed")
        self.removed = {canon_path(p) for p in quitados if isinstance(p, str)} \
            if isinstance(quitados, list) else set()
        ba = data.get("pdf_before_after")
        if isinstance(ba, dict) and isinstance(ba.get("labels"), list) and len(ba["labels"]) == 2:
            rotulos = [str(x) for x in ba["labels"]]
            if rotulos == OLD_BEFORE_AFTER_LABELS:          # el de antes pasa al nuevo
                rotulos = list(BEFORE_AFTER_LABELS)
            self.pdf_before_after = {"on": bool(ba.get("on")), "labels": rotulos}
        self.times = canon_keys(clean_times(data.get("times")), lambda a, b: a + b)
        self.edit_zones = clean_edit_zones(data.get("edit_zones"), data.get("edit_zones_rev"))
        PreviewPane.onion_prefs.update(clean_onion(data.get("onion")))
        PreviewPane.review_smooth = clean_smooth(data.get("review_smooth"))
        PreviewPane.review_hold = clean_hold(data.get("review_hold"))
        PreviewPane.loop_default = bool(data.get("video_loop", True))
        self.preview.set_loop(PreviewPane.loop_default)
        EditorDialog.smooth = clean_smooth(data.get("edit_smooth"))
        self.ai_control = bool(data.get("ai_control", True))
        self.preview._sync_prefs_ui()
        anchos = data.get("edit_zone_widths")
        if isinstance(anchos, list) and len(anchos) == 2 and \
                all(isinstance(a, int) and 0 <= a <= 2000 for a in anchos):
            self.edit_zone_widths = anchos
        self.set_show_timer(bool(data.get("show_timer", True)))
        self.set_track_time(bool(data.get("track_time", False)))
        if isinstance(data.get("bank_window"), dict):
            self._bank_state = data["bank_window"]
            if self._bank_state.get("visible"):
                QTimer.singleShot(300, self.show_bank)
        if isinstance(data.get("note_font"), (int, float)) and data["note_font"] > 0:
            self.set_note_font(int(data["note_font"]), guardar=False)
        for compacta, clave in ((False, "note_height"), (True, "note_height_compact")):
            h = data.get(clave)
            if isinstance(h, (int, float)):
                self.set_note_height(compacta, int(h), guardar=False)
        self.preview_notes = bool(data.get("preview_notes", True))
        self.preview.b_notes.setChecked(self.preview_notes)
        self.set_show_notes(bool(data.get("show_notes", True)))
        self.slider.setValue(int(data.get("icon", 160)))
        if isinstance(data.get("splitter"), list) and len(data["splitter"]) == 3:
            self.splitter.setSizes(data["splitter"])
        abiertos = data.get("side_open")
        if isinstance(abiertos, list) and len(abiertos) == 2:
            anchos = data.get("splitter") if isinstance(data.get("splitter"), list) else [0, 0, 0]
            for panel, on, ancho in zip((self.side_left, self.side_right), abiertos,
                                        (anchos[0], anchos[2])):
                if not on:
                    self.set_side_open(panel, False)
                    if isinstance(ancho, int) and ancho > RailButton.RAIL:
                        panel.ancho = ancho         # sin pintar aun, el splitter no sabe
        self.chk_preview.setChecked(bool(data.get("preview", False)))
        sizes = data.get("center_splitter")
        if isinstance(sizes, list) and len(sizes) == 2 and all(sizes):
            self.center_split.setSizes(sizes)
        g = data.get("geometry")
        if isinstance(g, list) and len(g) == 4:
            self.setGeometry(*g)

    def set_side_open(self, panel: "SidePanel", abierto: bool):
        """Pliega o despliega un lateral. Al desplegar recupera el ancho que
        tenia, quitandoselo al centro."""
        if abierto == panel.abierto:
            return
        i = self.splitter.indexOf(panel)
        tam = self.splitter.sizes()
        panel.set_open(abierto)
        if abierto:
            tam[i] = max(panel.ancho, panel.minimumSizeHint().width(), 180)
        else:
            if tam[i] > RailButton.RAIL:
                panel.ancho = tam[i]            # el ancho de verdad, aunque aun no se haya pintado
            tam[i] = RailButton.RAIL
        tam[1] = max(1, self.splitter.width() - sum(t for k, t in enumerate(tam) if k != 1))
        self.splitter.setSizes(tam)

    def _on_side_toggled(self, _abierto):
        for a, panel in ((self.act_panel_left, self.side_left),
                         (self.act_panel_right, self.side_right)):
            if a.isChecked() != panel.abierto:
                a.blockSignals(True)
                a.setChecked(panel.abierto)
                a.blockSignals(False)
        self.touch()

    def side_widths(self) -> list[int]:
        """Los anchos del splitter; un lateral plegado cuenta con el que tenia
        abierto, para que al arrancar se pueda volver a desplegar."""
        tam = self.splitter.sizes()
        for i, panel in ((0, self.side_left), (2, self.side_right)):
            if not panel.abierto:
                tam[i] = panel.ancho or tam[i]
        return tam

    def fit_to_screen(self):
        """Que la ventana quepa en la pantalla. La biblioteca viaja en un USB de
        un monitor grande a un portatil, y la medida guardada puede no caber."""
        pantalla = self.screen() or QApplication.primaryScreen()
        if pantalla is None:
            return
        zona = pantalla.availableGeometry()
        g = self.geometry()
        ancho = min(g.width(), zona.width())
        alto = min(g.height(), zona.height() - 40)   # la barra de titulo, encima
        x = min(max(g.x(), zona.left()), zona.right() + 1 - ancho)
        y = min(max(g.y(), zona.top() + 30), zona.bottom() + 1 - alto)
        if (x, y, ancho, alto) != (g.x(), g.y(), g.width(), g.height()):
            self.setGeometry(x, y, ancho, alto)

    def closeEvent(self, e):
        self._closing = True
        self._drop_panel(guardar=True)              # lo dibujado en la previa, guardado
        for d in list(self._editors.values()):      # los editores abiertos se van con ella
            # lo dibujado en ellos se guarda: es una receta, se puede deshacer
            if d.is_dirty():
                d.accept()
            else:
                d.reject()
        if self.mcp is not None:                # ya no se atiende a ninguna IA
            self.mcp.stop()
        self.tracker.flush()                    # lo que iba contando, apuntado
        self.tracker.timer.stop()
        self.commit_note()
        self._save_timer.stop()
        self.save_state()
        if self.bank_window is not None:        # se queda apuntado si estaba abierta
            self.bank_window.close()
            self.bank_window.deleteLater()
        self.preview.stop_video()
        self.preview.stop_gif()
        if self.model.videos is not None:
            self.model.videos.clear()
        # sin esto, una miniatura a medio cargar emite sobre un objeto ya muerto
        for pool in (self.model.pool, self.preview._pool, self._prune_pool):
            pool.clear()
            pool.waitForDone(3000)
        super().closeEvent(e)


# --------------------------------------------------------------------------- #
#  MCP: que una IA maneje DriloBoard
#
#  Dos piezas. La app, abierta, escucha en un socket local (QLocalServer: un
#  socket de Unix o una tuberia con nombre de Windows, solo para este usuario;
#  no abre ningun puerto de red) y atiende llamadas a herramientas en el hilo
#  de la interfaz, por los mismos caminos que los botones: lo que cambia se
#  deshace con Ctrl+Z. Y `DriloBoard --mcp` es un servidor MCP por stdio (lo
#  que hablan Claude, Cursor, VS Code, Codex, Gemini CLI...) que no crea
#  ventana: contesta el mismo a initialize y tools/list, y pasa cada tools/call
#  a la app, abriendola si hace falta. El puente solo usa la biblioteca estandar.
# --------------------------------------------------------------------------- #
MCP_FILE = DATA_DIR / "mcp.json"            # donde escucha la app abierta
MCP_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
MCP_LAUNCH_WAIT_S = 45                      # lo que se espera a que la app arranque
MCP_VIEW_SIDE = (256, 1024, 2048)           # lado de lo que se ensena: minimo, normal, maximo
MCP_FRAMES_MAX = 8                          # fotogramas de un video por llamada
MCP_SHAPES = {"arrow": "flecha", "line": "linea", "rect": "rect", "ellipse": "elipse",
              "stroke": "trazo", "text": "texto"}
MCP_INSTRUCTIONS = (
    "DriloBoard is a teacher's board for reviewing images and videos: folders on the left "
    "(each folder is a student; a class folder holds one subfolder per student), thumbnails "
    "in the middle, categories on the right. Every file can carry a grade (0 to 10) and a "
    "comment, each student a general comment, each video comments and drawings on single "
    "frames. DriloBoard never modifies the files on disk: categories, edits and drawings "
    "are instructions kept in its library, and every change you make is one step the user "
    "can undo (the undo tool, or Ctrl+Z). Only the export_* tools write files, and they "
    "never replace an existing one unless told to. Start with get_status and list_folders; "
    "use view_file to actually look at a piece of work before judging it. Paths are "
    "absolute. The window is live: the user sees what you do. If get_status says "
    "blind_marking is on, the user is grading without knowing whose work it is: do not "
    "tell them file or student names.")


def _mcp_tool(nombre: str, texto: str, props: dict | None = None, required=(),
              lee: bool = False) -> dict:
    return {"name": nombre, "description": " ".join(texto.split()),
            "inputSchema": {"type": "object", "properties": props or {},
                            "required": list(required)},
            "annotations": {"readOnlyHint": lee, "destructiveHint": False,
                            "openWorldHint": False}}


def _mcp_tools() -> list[dict]:
    ruta = {"type": "string", "description": "Absolute path of the file."}
    rutas = {"type": "array", "items": {"type": "string"},
             "description": "Absolute paths of the files."}
    pisar = {"type": "boolean",
             "description": "Replace the destination if it already exists (default false)."}
    formas = {
        "type": "array",
        "description": "Drawings. Points are fractions of what view_file shows: [0,0] is the "
                       "top left corner and [1,1] the bottom right.",
        "items": {"type": "object", "required": ["type", "points"], "properties": {
            "type": {"type": "string", "enum": list(MCP_SHAPES)},
            "points": {"type": "array", "items": {"type": "array", "items": {"type": "number"}},
                       "description": "arrow and line: start and end (the arrow points at the "
                                      "end). rect and ellipse: two opposite corners. stroke: "
                                      "the path. text: where the text starts (its baseline)."},
            "text": {"type": "string", "description": "What a 'text' drawing says."},
            "color": {"type": "string", "description": "CSS colour, default #e6542f."},
            "width": {"type": "number", "description": "Pen size from 1 to 5 (default 2); "
                                                       "for text, its size."}}}}
    return [
        # ---- mirar --------------------------------------------------------- #
        _mcp_tool("get_status", """What DriloBoard has open right now: version, library
                  file, options (subfolders, videos, grades shown, blind marking, theme),
                  what the window shows (selected folders, category filter, search, the
                  file in the preview, the selected files), marking progress and the last
                  step that can be undone.""", lee=True),
        _mcp_tool("list_folders", """The folders in the library with their file counts,
                  how many files are graded, the average grade, whether the folder is
                  ticked as done and the student's general comment. With 'Include
                  subfolders' on, each folder comes with its subfolders.""", lee=True),
        _mcp_tool("list_files", """Files with their grade, comment, categories and whether
                  they are edited. Without 'folder' or 'category' it lists what the grid
                  shows now. 'folder' lists everything under that folder.""", {
            "folder": {"type": "string", "description": "A library folder or one below it."},
            "category": {"type": "string",
                         "description": "Category name (its subcategories are included)."},
            "search": {"type": "string",
                       "description": "Words that the file or folder name must contain."},
            "graded": {"type": "string", "enum": ["any", "graded", "ungraded"]},
            "kind": {"type": "string", "enum": ["any", "image", "video"]},
            "include_removed": {"type": "boolean",
                                "description": "Also the files removed from DriloBoard."},
            "limit": {"type": "integer", "description": "Default 200."},
            "offset": {"type": "integer"}}, lee=True),
        _mcp_tool("get_file", """Everything DriloBoard knows about one file: grade,
                  comment, categories, size, the edit recipe, keyframes and frame
                  comments of a video, the student folder and its general comment, and
                  the marking time.""", {"path": ruta}, ["path"], lee=True),
        _mcp_tool("view_file", """Look at a file: returns the picture itself. An image
                  comes with its edits and drawings applied (original=true for the
                  untouched file). For a video give time_ms (one time or up to 8) and you
                  get those frames with their annotations drawn on, plus the duration and
                  the frame rate; time_ms -1 is the last frame.""", {
            "path": ruta,
            "time_ms": {"description": "Video only: a time in milliseconds, or a list of "
                                       "up to 8. Default 0.",
                        "anyOf": [{"type": "number"},
                                  {"type": "array", "items": {"type": "number"}}]},
            "original": {"type": "boolean",
                         "description": "Without edits, drawings or annotations."},
            "max_side": {"type": "integer",
                         "description": "Longest side in pixels, 256 to 2048 (default 1024)."}},
                  ["path"], lee=True),
        _mcp_tool("screenshot", """A picture of the DriloBoard window as the user sees
                  it now.""", {"max_side": {"type": "integer",
                                            "description": "Default 1600."}}, lee=True),
        _mcp_tool("list_categories", """The category tree: name, colour and how many
                  files each one holds.""", lee=True),
        _mcp_tool("list_phrases", """The user's comment bank: the ready-made phrases they
                  use when writing comments. Useful to write in their voice.""", lee=True),
        _mcp_tool("get_marking_time", """The time the user has spent marking, per student
                  and per file (only if they track it).""", lee=True),
        # ---- moverse por la ventana ---------------------------------------- #
        _mcp_tool("show", """Drive the window: choose folders in the left column, filter
                  by a category, search, and select files in the grid (the first one
                  opens in the preview). Only the keys you give change.""", {
            "folders": {"type": "array", "items": {"type": "string"},
                        "description": "Folders to select; an empty list shows them all."},
            "category": {"type": ["string", "null"],
                         "description": "Show only this category; null or '' removes the "
                                        "filter."},
            "uncategorised_only": {"type": "boolean"},
            "search": {"type": "string", "description": "'' clears the search."},
            "files": {"type": "array", "items": {"type": "string"},
                      "description": "Files to select in the grid."}}),
        _mcp_tool("compare", """Put two images in the preview as A and B, cross-faded, to
                  compare them. stop=true ends the comparison.""", {
            "a": {"type": "string"}, "b": {"type": "string"}, "stop": {"type": "boolean"}}),
        _mcp_tool("set_options", """Switch options of the window. Only the keys you give
                  change.""", {
            "include_subfolders": {"type": "boolean"},
            "show_videos": {"type": "boolean",
                            "description": "Videos are only listed when this is on."},
            "show_grades": {"type": "boolean",
                            "description": "Off hides grades and comments everywhere."},
            "blind_marking": {"type": "boolean", "description": "Hide the file names."},
            "preview": {"type": "boolean", "description": "The preview below the grid."},
            "track_time": {"type": "boolean"},
            "theme": {"type": "string", "enum": ["dark", "light"]}}),
        # ---- carpetas ------------------------------------------------------ #
        _mcp_tool("add_folders", "Add folders to the library.",
                  {"paths": {"type": "array", "items": {"type": "string"}}}, ["paths"]),
        _mcp_tool("remove_folders", """Take top-level folders out of the library. Nothing
                  is deleted from the disk, and their grades stay stored.""",
                  {"paths": {"type": "array", "items": {"type": "string"}}}, ["paths"]),
        _mcp_tool("refresh", "Re-read the folders from the disk."),
        _mcp_tool("set_folder_done", "Tick or untick a folder as done (marked).", {
            "folder": {"type": "string"}, "done": {"type": "boolean"}}, ["folder", "done"]),
        # ---- notas y comentarios ------------------------------------------- #
        _mcp_tool("set_notes", """Set the grade and/or the comment of one or many files,
                  as a single undo step. Leave a key out to keep what the file has.""", {
            "notes": {"type": "array", "items": {
                "type": "object", "required": ["path"], "properties": {
                    "path": ruta,
                    "grade": {"type": ["number", "null"],
                              "description": "0 to 10, two decimals at most; null clears it."},
                    "comment": {"type": ["string", "null"],
                                "description": "The whole comment; '' or null clears it."},
                    "append": {"type": "boolean",
                               "description": "Add the comment below the one it has."}}}}},
                  ["notes"]),
        _mcp_tool("set_student_comment", """The general comment of a student (of a
                  folder), the one that heads their PDF. '' clears it.""", {
            "folder": {"type": "string",
                       "description": "The student's folder, or any file or folder in it."},
            "comment": {"type": "string"}}, ["folder", "comment"]),
        # ---- categorias ---------------------------------------------------- #
        _mcp_tool("create_category", "Create a category (names are unique in the tree).", {
            "name": {"type": "string"},
            "parent": {"type": "string", "description": "Make it a subcategory of this one."},
            "color": {"type": "string", "description": "CSS colour; by default the next "
                                                       "one of the palette."}}, ["name"]),
        _mcp_tool("rename_category", "Rename a category.", {
            "name": {"type": "string"}, "new_name": {"type": "string"}}, ["name", "new_name"]),
        _mcp_tool("delete_category", """Delete a category and its subcategories. No file
                  is deleted.""", {"name": {"type": "string"}}, ["name"]),
        _mcp_tool("assign_category", """Put files in a category (a file can be in several),
                  or take them out with remove=true.""", {
            "category": {"type": "string"}, "paths": rutas,
            "remove": {"type": "boolean"}}, ["category", "paths"]),
        _mcp_tool("remove_files", """Hide files from DriloBoard (they stay on the disk),
                  or bring them back with restore=true.""", {
            "paths": rutas, "restore": {"type": "boolean"}}, ["paths"]),
        # ---- editar y anotar ----------------------------------------------- #
        _mcp_tool("edit_image", """Change the non-destructive edit of an image. Only the
                  keys you give change; reset=true starts from the untouched image.""", {
            "path": ruta,
            "reset": {"type": "boolean", "description": "Drop every edit and drawing first."},
            "rotation": {"type": "integer", "enum": [0, 90, 180, 270],
                         "description": "Quarter turns, clockwise."},
            "angle": {"type": "number", "description": "Free straighten angle in degrees."},
            "flip_h": {"type": "boolean"}, "flip_v": {"type": "boolean"},
            "gray": {"type": "boolean"},
            "brightness": {"type": "integer", "description": "-100 to 100."},
            "contrast": {"type": "integer", "description": "-100 to 100."},
            "hue": {"type": "integer", "description": "-180 to 180."},
            "saturation": {"type": "integer", "description": "-100 to 100."},
            "lightness": {"type": "integer", "description": "-100 to 100."},
            "blur": {"type": "integer", "description": "0 to 50."},
            "crop": {"description": "[x, y, width, height] as fractions (0 to 1) of the "
                                    "ORIGINAL image, the one view_file gives with "
                                    "original=true; null removes the crop.",
                     "anyOf": [{"type": "array", "items": {"type": "number"}},
                               {"type": "null"}]},
            "clear_drawings": {"type": "boolean"}}, ["path"]),
        _mcp_tool("annotate_image", """Draw on an image: arrows, lines, rectangles,
                  ellipses, freehand strokes and text. The drawings are added to the ones
                  it has (replace=true drops those first) and can be moved or deleted
                  later in the editor.""", {
            "path": ruta, "shapes": formas,
            "replace": {"type": "boolean"}}, ["path", "shapes"]),
        _mcp_tool("annotate_video", """Comment and/or draw on one frame of a video. The
                  time snaps to the frame it falls in; giving a frame that already has an
                  annotation changes it. delete=true removes the annotation of that
                  frame.""", {
            "path": ruta,
            "time_ms": {"type": "number"},
            "comment": {"type": "string", "description": "The whole comment of the frame."},
            "shapes": formas,
            "replace": {"type": "boolean",
                        "description": "Drop the drawings the frame already has."},
            "hold": {"description": "How long it stays on screen: a number of frames "
                                    "(default 1) or 'next' (until the next annotation).",
                     "anyOf": [{"type": "integer"}, {"type": "string", "enum": ["next"]}]},
            "delete": {"type": "boolean"}}, ["path", "time_ms"]),
        _mcp_tool("set_keyframes", """Set the keyframes of a video (the marks on its time
                  bar), replacing the ones it has. An empty list clears them.""", {
            "path": ruta,
            "times_ms": {"type": "array", "items": {"type": "number"}}}, ["path", "times_ms"]),
        _mcp_tool("undo", "Undo the last change (yours or the user's)."),
        _mcp_tool("redo", "Redo what was just undone."),
        # ---- exportar ------------------------------------------------------ #
        _mcp_tool("export_grades", """Write the grades and comments to a document: .pdf
                  (with thumbnails), .csv or .docx, chosen by the extension. Without
                  'paths', the files the grid shows.""", {
            "destination": {"type": "string"}, "paths": rutas, "overwrite": pisar},
                  ["destination"]),
        _mcp_tool("export_pdf", """One PDF with a page per file: the picture with its
                  edits, the grade and the comment (videos give their annotated
                  frames).""", {
            "paths": rutas, "destination": {"type": "string"},
            "before_after": {"type": "boolean",
                             "description": "Edited images next to their original."},
            "overwrite": pisar}, ["paths", "destination"]),
        _mcp_tool("export_student_pdfs", """One PDF per student folder, named after the
                  folder, into a directory. Without 'paths', the files the grid
                  shows.""", {
            "directory": {"type": "string"}, "paths": rutas,
            "prefix": {"type": "string"}, "suffix": {"type": "string"},
            "before_after": {"type": "boolean"}, "overwrite": pisar}, ["directory"]),
        _mcp_tool("export_image", """Write a copy of an image with its edits and drawings
                  applied, at full resolution.""", {
            "path": ruta, "destination": {"type": "string"}, "overwrite": pisar},
                  ["path", "destination"]),
        _mcp_tool("export_video", """Write the review of a video: a .pdf with a page per
                  annotated frame, or a .mp4 copy with the annotations burnt in (this
                  one takes about as long as the video lasts).""", {
            "path": ruta, "destination": {"type": "string"}, "overwrite": pisar},
                  ["path", "destination"]),
    ]


MCP_TOOLS = _mcp_tools()
MCP_TOOL_NAMES = {t["name"] for t in MCP_TOOLS}
MCP_READ_ONLY = {t["name"] for t in MCP_TOOLS if t["annotations"]["readOnlyHint"]}


class McpError(Exception):
    """Lo que la IA pidio mal: vuelve como texto para que lo corrija."""


class McpOut:
    """Lo que devuelve una herramienta cuando ademas de datos lleva imagenes."""

    def __init__(self, datos, imagenes=()):
        self.datos = datos
        self.imagenes = list(imagenes)


def _mcp_image_block(img: QImage) -> dict:
    """La imagen como la quiere MCP: JPEG en base64 (PNG si lleva transparencia)."""
    for formato, tipo, calidad in (("JPEG", "image/jpeg", 85), ("PNG", "image/png", -1)):
        if formato == "JPEG" and img.hasAlphaChannel():
            continue
        datos = QByteArray()
        buf = QBuffer(datos)
        buf.open(QBuffer.OpenModeFlag.WriteOnly)
        bien = img.save(buf, formato, calidad)
        buf.close()
        if bien:
            return {"type": "image", "mimeType": tipo,
                    "data": base64.b64encode(bytes(datos)).decode("ascii")}
    raise McpError("Could not encode the picture.")


def _mcp_fit(img: QImage, lado: int) -> QImage:
    if max(img.width(), img.height()) > lado:
        return img.scaled(lado, lado, Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
    return img


class McpTools:
    """Las herramientas, una por metodo t_<nombre>. Todo pasa por los mismos
    caminos que la interfaz (sin dialogos) y en su hilo."""

    def __init__(self, win: "MainWindow"):
        self.win = win
        self._videos: dict[str, tuple] = {}     # ruta -> (mtime, us por fotograma, ms que dura)

    def call(self, nombre: str, a: dict):
        fn = getattr(self, "t_" + nombre, None)
        if fn is None or nombre not in MCP_TOOL_NAMES:
            raise McpError("Unknown tool: %s" % nombre)
        return fn(a if isinstance(a, dict) else {})

    # ---------------- lo que entra ---------------------------------------- #
    @staticmethod
    def _p(valor, que: str = "path") -> str:
        if not isinstance(valor, str) or not valor.strip():
            raise McpError("'%s' must be an absolute path." % que)
        return canon_path(os.path.normpath(os.path.abspath(os.path.expanduser(valor.strip()))))

    def _file(self, valor, que: str = "path") -> str:
        """Un archivo que DriloBoard sabe ensenar y que existe (o del que ya guarda algo)."""
        win, p = self.win, self._p(valor, que)
        if os.path.splitext(p)[1].lower() not in (win.image_exts | VIDEO_EXTS):
            raise McpError("Not an image or a video DriloBoard can show: %s" % p)
        if not os.path.isfile(p) and p not in win.notes and p not in win.edits \
                and p not in win.video_reviews:
            raise McpError("No such file: %s" % p)
        return p

    def _files(self, a: dict, clave: str = "paths") -> list[str]:
        v = a.get(clave)
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, list) or not v:
            raise McpError("'%s' must be a list of file paths." % clave)
        return list(dict.fromkeys(self._file(x, clave) for x in v))

    def _image(self, valor, que: str = "path") -> str:
        p = self._file(valor, que)
        if is_video(p):
            raise McpError("That is a video; this works with images: %s" % p)
        return p

    def _video(self, valor) -> str:
        p = self._file(valor)
        if not is_video(p):
            raise McpError("That is not a video: %s" % p)
        if not HAS_VIDEO:
            raise McpError("This copy of DriloBoard has no video support.")
        if not os.path.isfile(p):
            raise McpError("No such file: %s" % p)
        return p

    def _in_library(self, carpeta: str) -> bool:
        return any(carpeta == r or carpeta.startswith(r.rstrip(os.sep) + os.sep)
                   for r in self.win.folders)

    def _folder(self, valor, que: str = "folder") -> str:
        f = self._p(valor, que)
        if not self._in_library(f):
            raise McpError("That folder is not in DriloBoard (add_folders adds it): %s" % f)
        return f

    def _cat(self, nombre) -> dict:
        c = self.win.cat_by_name(nombre) if isinstance(nombre, str) else None
        if c is None:
            raise McpError("There is no category named %r; list_categories shows them."
                           % (nombre,))
        return c

    @staticmethod
    def _dest(a: dict, exts: tuple, clave: str = "destination") -> str:
        v = a.get(clave)
        if not isinstance(v, str) or not v.strip():
            raise McpError("'%s' must be the path of the file to write." % clave)
        d = os.path.normpath(os.path.abspath(os.path.expanduser(v.strip())))
        if os.path.splitext(d)[1].lower() not in exts:
            raise McpError("The destination must end in %s." % " or ".join(exts))
        if not os.path.isdir(os.path.dirname(d)):
            raise McpError("The folder to write into does not exist: %s" % os.path.dirname(d))
        if os.path.exists(d) and not a.get("overwrite"):
            raise McpError("That file already exists (overwrite=true replaces it): %s" % d)
        return d

    @staticmethod
    def _number(v, que: str, minimo: float, maximo: float) -> float:
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) \
                or not minimo <= v <= maximo:
            raise McpError("'%s' must be a number from %g to %g." % (que, minimo, maximo))
        return v

    # ---------------- lo que sale ----------------------------------------- #
    def _entry(self, p: str) -> dict:
        win = self.win
        d = {"path": p, "name": os.path.basename(p),
             "kind": "video" if is_video(p) else "image"}
        n = win.notes.get(p) or {}
        if n.get("grade") is not None:
            d["grade"] = n["grade"]
        if n.get("comment"):
            d["comment"] = n["comment"]
        cats = [c["name"] for c in win.cats_for_path(p)]
        if cats:
            d["categories"] = cats
        if win.is_edited(p):
            d["edited"] = True
        if win.video_reviews.get(p):
            d["frame_comments"] = len(win.video_reviews[p])
        if p in win.removed:
            d["removed"] = True
        return d

    def _view(self) -> dict:
        win, tree = self.win, self.win.folder_tree
        pv = win.preview
        return {
            "selected_folders": [it.data(0, Qt.ItemDataRole.UserRole)
                                 for it in tree.all_items() if it.isSelected()],
            "category_filter": (win.current_category() or {}).get("name")
            if win.chk_only_cat.isChecked() else None,
            "uncategorised_only": win.chk_unassigned.isChecked(),
            "search": win.search_box.text(),
            "files_in_view": win.model.rowCount(),
            "selected_files": win.selected_images(),
            "preview": [pv.path, pv.path_b] if pv.comparing else pv.path,
        }

    def _options(self) -> dict:
        win = self.win
        return {"include_subfolders": win.recursive, "show_videos": win.show_videos,
                "video_support": HAS_VIDEO, "show_grades": win.show_notes,
                "blind_marking": _blind, "preview": win.chk_preview.isChecked(),
                "track_time": win.tracker.enabled, "theme": _theme}

    # ---------------- mirar ------------------------------------------------ #
    def t_get_status(self, a):
        win = self.win
        return {"app": APP_NAME, "version": VERSION, "library_file": str(STATE_FILE),
                "folders": len(win.folders), "categories": len(win.flat_cats()),
                "files_with_a_note": len(win.notes),
                "options": self._options(), "window": self._view(),
                "progress": win.marking_progress(),
                "can_undo": shown_text(win._undo[-1][0]) if win._undo else None,
                "can_redo": shown_text(win._redo[-1][0]) if win._redo else None}

    def t_list_folders(self, a):
        win = self.win

        def nodo(n: dict, raiz: bool) -> dict:
            f = n["path"]
            archivos = [p for p in win.files_of(f) if p not in win.removed]
            st = grade_stats(archivos, win.notes)
            d = {"path": f, "name": n["name"], "files": len(archivos),
                 "graded": st["graded"], "done": f in win.folders_done}
            if st["avg"] is not None:
                d["average"] = round(st["avg"], 2)
            if raiz and not os.path.isdir(f):
                d["missing"] = True             # el disco sin enchufar, la nube sin bajar
            if win.folder_comments.get(f):
                d["general_comment"] = win.folder_comments[f]
            if win.recursive and n["children"]:
                d["subfolders"] = [nodo(k, False) for k in n["children"]]
            return d
        return {"include_subfolders": win.recursive, "show_videos": win.show_videos,
                "folders": [nodo(win.tree_of(f), True) for f in win.folders]}

    def t_list_files(self, a):
        win = self.win
        if a.get("folder"):
            paths = scan_folder(self._folder(a["folder"]), True, win.exts)
        elif a.get("category"):
            paths = subtree_images(self._cat(a["category"]))
            if not win.show_videos:
                paths = [p for p in paths if not is_video(p)]
        else:
            paths = list(win.model.paths())
        if not a.get("include_removed"):
            paths = [p for p in paths if p not in win.removed]
        terms = search_terms(a["search"]) if isinstance(a.get("search"), str) else []
        if terms:
            paths = [p for p in paths if matches_search(p, terms)]
        if a.get("graded") in ("graded", "ungraded"):
            quiero = a["graded"] == "graded"
            paths = [p for p in paths
                     if ((win.notes.get(p) or {}).get("grade") is not None) == quiero]
        if a.get("kind") in ("image", "video"):
            paths = [p for p in paths if is_video(p) == (a["kind"] == "video")]
        desde = max(0, int(a.get("offset") or 0))
        cuantos = max(1, min(2000, int(a.get("limit") or 200)))
        trozo = paths[desde:desde + cuantos]
        out = {"total": len(paths), "offset": desde,
               "files": [self._entry(p) for p in trozo]}
        if desde + len(trozo) < len(paths):
            out["next_offset"] = desde + len(trozo)
        if not win.show_videos:
            out["note"] = "Videos are not listed: set_options show_videos=true lists them."
        return out

    def _source_size(self, path: str) -> tuple[int, int]:
        """La medida del original tal como se ve (con el giro que diga su EXIF)."""
        r = QImageReader(path)
        r.setAutoTransform(True)
        tam = r.size()
        if not tam.isValid():
            img = r.read()
            if img.isNull():
                raise McpError("Could not read the image: %s" % path)
            return img.width(), img.height()
        try:
            t = r.transformation()
            tumbada = bool(int(getattr(t, "value", t)) & 4)     # TransformationRotate90
        except (TypeError, ValueError):
            tumbada = False
        return (tam.height(), tam.width()) if tumbada else (tam.width(), tam.height())

    def t_get_file(self, a):
        win = self.win
        p = self._file(a.get("path"))
        d = self._entry(p)
        d["exists"] = os.path.isfile(p)
        if self._in_library(os.path.dirname(p)):
            alumno = win.student_of(p)
            d["student_folder"] = alumno
            if win.folder_comments.get(alumno):
                d["student_general_comment"] = win.folder_comments[alumno]
        if is_video(p):
            d["keyframes_ms"] = win.marks_of(p)
            d["frame_comments"] = [
                dict({"time_ms": x["ms"], "stamp": review_stamp(x["ms"], x.get("frame", 0)),
                      "comment": x.get("comment", ""), "drawings": len(x.get("draw") or [])},
                     **({"hold": x["hold"]} if x.get("hold") else {}))
                for x in win.reviews_of(p)]
        elif d["exists"]:
            w, h = self._source_size(p)
            d["size"] = [w, h]
            edit = win.edits.get(p)
            if not is_empty_edit(edit):
                base = empty_edit()
                d["edit"] = {k: v for k, v in edit.items()
                             if k in base and k not in ("draw", "capas") and v != base[k]}
                d["drawings"] = len(edit.get("draw") or [])
                d["size_edited"] = list(edited_size(edit, w, h))
        segundos = time_total(win.times.get(p))
        if segundos:
            d["marking_seconds"] = segundos
        return d

    # los videos: cuanto dura un fotograma y cuanto dura el video se saben al
    # abrirlo; se apunta para no abrirlo dos veces por llamada
    def _grab(self, path: str, mss: list) -> tuple[list, list, float]:
        g = FrameGrabber(path, self.win)
        try:
            frames = g.grab(list(mss))
            return frames, list(g.times_ms), (g.frame_us or 40000.0)
        finally:
            g.deleteLater()

    def _video_info(self, path: str) -> tuple[float, int]:
        """(microsegundos por fotograma, ms que dura)."""
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            mtime = 0
        visto = self._videos.get(path)
        if visto and visto[0] == mtime:
            return visto[1], visto[2]
        frames, tiempos, fus = self._grab(path, [FrameGrabber.LAST])
        if not frames or frames[0].isNull():
            raise McpError("Could not read the video: %s" % path)
        dura = int(round(tiempos[0] + fus / 1000))
        self._videos[path] = (mtime, fus, dura)
        return fus, dura

    def _frames(self, path: str, mss: list) -> tuple[list[tuple], float, int]:
        """[(imagen, ms en que empieza su fotograma, numero de fotograma)]."""
        fus, dura = self._video_info(path)
        ultimo = max(0, int(round(dura * 1000 / fus)) - 1)
        indices = [ultimo if m < 0 else min(ultimo, int(m * 1000 / fus + 1e-6)) for m in mss]
        tiempos = [int(round(i * fus / 1000)) for i in indices]
        frames, _t, _f = self._grab(path, tiempos)
        if any(f.isNull() for f in frames):
            raise McpError("Could not read that frame of the video.")
        return list(zip(frames, tiempos, indices)), fus, dura

    def t_view_file(self, a):
        win = self.win
        p = self._file(a.get("path"))
        if not os.path.isfile(p):
            raise McpError("No such file: %s" % p)
        lado = int(a.get("max_side") or MCP_VIEW_SIDE[1])
        lado = max(MCP_VIEW_SIDE[0], min(MCP_VIEW_SIDE[2], lado))
        original = bool(a.get("original"))
        info = self._entry(p)
        if not is_video(p):
            img = pdf_page_image(p, None if original else win.edits.get(p), lado)
            if img.isNull():
                raise McpError("Could not read the image: %s" % p)
            info["shown"] = "original" if original or not win.is_edited(p) else "edited"
            info["size_shown"] = [img.width(), img.height()]
            return McpOut(info, [img])
        self._video(p)
        mss = a.get("time_ms", 0)
        mss = mss if isinstance(mss, list) else [mss]
        if not mss or len(mss) > MCP_FRAMES_MAX:
            raise McpError("Give from 1 to %d times in time_ms." % MCP_FRAMES_MAX)
        mss = [self._number(m, "time_ms", -1, 10 ** 9) for m in mss]
        frames, fus, dura = self._frames(p, mss)
        lista = win.reviews_of(p)
        info.update(duration_ms=dura, fps=round(1_000_000 / fus, 3), frames=[])
        info.pop("frame_comments", None)
        imagenes = []
        for img, ms, n in frames:
            visto = None if original else review_shown(lista, ms, fus / 1000.0, dura)
            nota = lista[visto] if visto is not None else None
            imagenes.append(_mcp_fit(review_frame_image(img, nota), lado))
            f = {"time_ms": ms, "frame": n, "stamp": review_stamp(ms, n)}
            if nota is not None:
                f["annotation"] = {"time_ms": nota["ms"], "comment": nota.get("comment", ""),
                                   "drawings": len(nota.get("draw") or [])}
            info["frames"].append(f)
        info["size_shown"] = [imagenes[0].width(), imagenes[0].height()]
        return McpOut(info, imagenes)

    def t_screenshot(self, a):
        win = self.win
        img = win.grab().toImage()
        if img.isNull():
            raise McpError("The window could not be captured.")
        return McpOut({"window": [win.width(), win.height()], "minimized": win.isMinimized()},
                      [_mcp_fit(img, max(400, min(3000, int(a.get("max_side") or 1600))))])

    def t_list_categories(self, a):
        def nodo(c: dict) -> dict:
            d = {"name": c["name"], "color": c["color"], "files": len(c["images"])}
            if c["children"]:
                d["files_with_subcategories"] = len(subtree_images(c))
                d["subcategories"] = [nodo(k) for k in c["children"]]
            return d
        return {"categories": [nodo(c) for c in self.win.categories]}

    def t_list_phrases(self, a):
        banco = self.win.bank_store
        return {"bank": banco.name, "banks": banco.names(),
                "phrases": [dict({"label": f.get("plano", ""), "text": f.get("texto", "")},
                                 **({"tag": f["tag"]} if f.get("tag") else {}))
                            for f in banco.phrases]}

    def t_get_marking_time(self, a):
        win = self.win
        datos = time_dataset(folder_groups(sorted(win.times), win.folders), win.times, win.notes)
        return {"tracking": win.tracker.enabled,
                "counting_now": {"path": win.tracker.path,
                                 "seconds_not_yet_added": int(win.tracker.live())}
                if win.tracker.path and win.tracker.counting() else None,
                "total_seconds": sum(d["seconds"] for d in datos),
                "students": [{"student": d["name"], "folder": d["folder"],
                              "seconds": d["seconds"],
                              "files": [{"path": f["path"], "seconds": f["seconds"],
                                         "grade": f["grade"]} for f in d["files"]]}
                             for d in datos]}

    # ---------------- moverse por la ventana ------------------------------ #
    def t_show(self, a):
        win = self.win
        win.commit_note()
        if "folders" in a:
            quiero = [self._p(f, "folders") for f in (a["folders"] or [])]
            tree = win.folder_tree
            items = {it.data(0, Qt.ItemDataRole.UserRole): it for it in tree.all_items()}
            faltan = [f for f in quiero if f not in items]
            if faltan:
                raise McpError(
                    "Not in the folders column: %s. Top-level folders come from add_folders; "
                    "subfolders only show with set_options include_subfolders=true."
                    % ", ".join(faltan))
            tree.blockSignals(True)
            tree.clearSelection()
            for f in quiero:
                items[f].setSelected(True)
                padre = items[f].parent()
                while padre is not None:            # que se vea lo elegido
                    padre.setExpanded(True)
                    padre = padre.parent()
            tree.blockSignals(False)
        if "category" in a:
            if a["category"]:
                c = self._cat(a["category"])
                tree = win.cat_tree
                tree.blockSignals(True)
                for it in tree.all_items():
                    if tree.name_of(it) == c["name"]:
                        tree.setCurrentItem(it)
                        it.setSelected(True)
                tree.blockSignals(False)
            win.chk_only_cat.blockSignals(True)
            win.chk_only_cat.setChecked(bool(a["category"]))
            win.chk_only_cat.blockSignals(False)
        if "uncategorised_only" in a:
            win.chk_unassigned.blockSignals(True)
            win.chk_unassigned.setChecked(bool(a["uncategorised_only"]))
            win.chk_unassigned.blockSignals(False)
        if "search" in a:
            if a["search"] and _blind:
                raise McpError("Blind marking is on, and it turns the search off.")
            win.search_box.setText(str(a["search"] or ""))
            win._search_timer.stop()
        win.refresh_images()
        out = {}
        if "files" in a:
            quiero = [self._p(f, "files") for f in (a["files"] or [])]
            estan = [p for p in quiero if p in win.model._row]
            sm = win.view.selectionModel()
            sm.clearSelection()
            if estan:
                if not win.chk_preview.isChecked():
                    win.chk_preview.setChecked(True)
                idx = win.model.index(win.model._row[estan[0]])
                win.view.setCurrentIndex(idx)
                win.reselect(set(estan), estan[0])
                win.view.scrollTo(idx)
            fuera = [p for p in quiero if p not in estan]
            if fuera:
                out["not_in_view"] = fuera
        out["window"] = self._view()
        return out

    def t_compare(self, a):
        win = self.win
        if a.get("stop"):
            win.clear_marks()
            return "Comparison ended."
        pa, pb = self._image(a.get("a"), "a"), self._image(a.get("b"), "b")
        if pa == pb:
            raise McpError("A and B are the same file.")
        win.mark_a, win.mark_b = pa, pb
        win.update_marks(compare=True)
        return "Comparing A (%s) and B (%s) in the preview." % (os.path.basename(pa),
                                                             os.path.basename(pb))

    def t_set_options(self, a):
        win = self.win
        win.commit_note()
        if "include_subfolders" in a:
            win.chk_recursive.setChecked(bool(a["include_subfolders"]))
        if "show_videos" in a:
            if a["show_videos"] and not HAS_VIDEO:
                raise McpError("This copy of DriloBoard has no video support.")
            win.chk_videos.setChecked(bool(a["show_videos"]))
        if "show_grades" in a:
            win.set_show_notes(bool(a["show_grades"]))
        if "blind_marking" in a:
            win.set_blind(bool(a["blind_marking"]))
        if "preview" in a:
            win.chk_preview.setChecked(bool(a["preview"]))
        if "track_time" in a:
            win.act_track.setChecked(bool(a["track_time"]))
        if "theme" in a:
            if a["theme"] not in ("dark", "light"):
                raise McpError("theme is 'dark' or 'light'.")
            win.set_theme(a["theme"])
        return {"options": self._options()}

    # ---------------- carpetas -------------------------------------------- #
    def t_add_folders(self, a):
        win = self.win
        v = a.get("paths")
        v = [v] if isinstance(v, str) else v
        if not isinstance(v, list) or not v:
            raise McpError("'paths' must be a list of folders.")
        carpetas = [self._p(f, "paths") for f in v]
        faltan = [f for f in carpetas if not os.path.isdir(f)]
        if faltan:
            raise McpError("Not a folder: %s" % ", ".join(faltan))
        nuevas = [f for f in dict.fromkeys(carpetas) if f not in win.folders]
        win.add_folders(carpetas)
        return {"added": nuevas, "already_there": [f for f in carpetas if f not in nuevas],
                "folders": len(win.folders)}

    def t_remove_folders(self, a):
        win = self.win
        v = a.get("paths")
        v = [v] if isinstance(v, str) else v
        if not isinstance(v, list) or not v:
            raise McpError("'paths' must be a list of folders.")
        pedidas = {self._p(f, "paths") for f in v}
        fuera = [f for f in win.folders if f in pedidas]
        if not fuera:
            raise McpError("None of those is a top-level folder of the library.")
        win.commit_note()
        win.push_undo("remove %d folder(s)" % len(fuera))
        for f in fuera:
            win.folders.remove(f)
            win._tree_cache.pop(f, None)
        win.refresh_folders()
        win.refresh_images()
        win.touch()
        return {"removed": fuera, "folders": len(win.folders)}

    def t_refresh(self, a):
        self.win.rescan()
        return {"files_in_view": self.win.model.rowCount()}

    def t_set_folder_done(self, a):
        win = self.win
        f = self._folder(a.get("folder"))
        on = bool(a.get("done"))
        if on != (f in win.folders_done):
            win.folders_auto.add(f)             # decidido a mano: ya no se marca sola
            (win.folders_done.add if on else win.folders_done.discard)(f)
            win.refresh_folders()
            win.touch()
        return {"folder": f, "done": on}

    # ---------------- notas y comentarios --------------------------------- #
    def t_set_notes(self, a):
        win = self.win
        pedidas = a.get("notes")
        if not isinstance(pedidas, list) or not pedidas:
            raise McpError("'notes' must be a list of {path, grade, comment}.")
        win.commit_note()
        nuevas: dict[str, dict] = {}
        for it in pedidas:
            if not isinstance(it, dict):
                raise McpError("Each note is an object: {path, grade, comment}.")
            p = self._file(it.get("path"))
            n = dict(nuevas.get(p, win.notes.get(p) or {}))
            if "grade" in it:
                if it["grade"] is None:
                    n.pop("grade", None)
                else:
                    n["grade"] = round(float(self._number(it["grade"], "grade", 0, GRADE_MAX)), 2)
            if "comment" in it:
                c = it["comment"] if it["comment"] is not None else ""
                if not isinstance(c, str):
                    raise McpError("'comment' must be text.")
                if it.get("append") and n.get("comment") and c.strip():
                    c = n["comment"].rstrip() + "\n" + c
                if c.strip():
                    n["comment"] = c.rstrip()
                else:
                    n.pop("comment", None)
            nuevas[p] = n
        cambian = {p: n for p, n in nuevas.items() if n != (win.notes.get(p) or {})}
        if not cambian:
            return {"changed": 0}
        primero = next(iter(cambian))
        win.push_undo(with_name("grade and comment", primero) if len(cambian) == 1
                      else "grades and comments of %d files" % len(cambian))
        for p, n in cambian.items():
            if n:
                win.notes[p] = n
            else:
                win.notes.pop(p, None)
        for ed in win.live_note_editors():
            if ed.path in cambian:
                ed.load(ed.path)
        win.refresh_note_views()
        return {"changed": len(cambian), "progress": win.marking_progress()}

    def t_set_student_comment(self, a):
        win = self.win
        f = self._p(a.get("folder"), "folder")
        if os.path.isfile(f):
            f = os.path.dirname(f)
        if not self._in_library(f):
            raise McpError("That folder is not in DriloBoard (add_folders adds it): %s" % f)
        texto = a.get("comment")
        if not isinstance(texto, str):
            raise McpError("'comment' must be text ('' clears it).")
        win.commit_note()
        alumno = win.student_of_folder(f)
        win.store_folder_comment(alumno, texto.rstrip())
        return {"student_folder": alumno, "general_comment": win.folder_comment_of(alumno)}

    # ---------------- categorias ------------------------------------------ #
    def t_create_category(self, a):
        win = self.win
        nombre = a.get("name").strip() if isinstance(a.get("name"), str) else ""
        if not nombre:
            raise McpError("'name' is missing.")
        if win.cat_by_name(nombre):
            raise McpError("A category named %r already exists (names are unique)." % nombre)
        padre = self._cat(a["parent"]) if a.get("parent") else None
        color = PALETTE[len(win.flat_cats()) % len(PALETTE)]
        if a.get("color"):
            c = QColor(str(a["color"]))
            if not c.isValid():
                raise McpError("Not a colour: %r" % (a["color"],))
            color = c.name()
        win.push_undo("create category '%s'" % nombre)
        (padre["children"] if padre else win.categories).append(
            {"name": nombre, "color": color, "images": [], "children": []})
        win.refresh_categories()
        win.touch()
        return {"name": nombre, "color": color, "parent": padre["name"] if padre else None}

    def t_rename_category(self, a):
        win = self.win
        c = self._cat(a.get("name"))
        nuevo = a.get("new_name").strip() if isinstance(a.get("new_name"), str) else ""
        if not nuevo:
            raise McpError("'new_name' is missing.")
        if nuevo != c["name"]:
            if win.cat_by_name(nuevo):
                raise McpError("A category named %r already exists." % nuevo)
            win.push_undo("rename '%s'" % c["name"])
            c["name"] = nuevo
            win.refresh_categories()
            win.touch()
        return {"name": nuevo}

    def t_delete_category(self, a):
        win = self.win
        c = self._cat(a.get("name"))
        hijas = len(list(iter_cats(c["children"])))
        win.push_undo("delete category '%s'" % c["name"])
        loc = locate_cat(win.categories, c["name"])
        if loc:
            loc[0].pop(loc[1])
        win.refresh_categories()
        win.refresh_images()
        win.touch()
        return {"deleted": c["name"], "subcategories_deleted": hijas}

    def t_assign_category(self, a):
        win = self.win
        c = self._cat(a.get("category"))
        paths = self._files(a)
        antes = len(c["images"])
        if a.get("remove"):
            if set(paths) & set(c["images"]):
                win.unassign_paths(c["name"], paths)
        else:
            win.assign_paths(c["name"], paths)
        return {"category": c["name"], "files": len(c["images"]),
                "changed": abs(len(c["images"]) - antes)}

    def t_remove_files(self, a):
        win = self.win
        paths = self._files(a)
        antes = len(win.removed)
        if a.get("restore"):
            win.restore_removed(paths)
        else:
            win.remove_selected(paths)
        return {"changed": abs(len(win.removed) - antes), "removed_files": len(win.removed)}

    # ---------------- editar y anotar ------------------------------------- #
    def _shapes(self, crudo, mapa, alto: float) -> list[dict]:
        """Los dibujos que manda la IA, al formato de la biblioteca. mapa lleva
        un punto dado en fracciones de lo que se ve a las coordenadas del dibujo."""
        if not isinstance(crudo, list) or not crudo:
            raise McpError("'shapes' must be a list of drawings.")
        out = []
        for s in crudo:
            if not isinstance(s, dict) or s.get("type") not in MCP_SHAPES:
                raise McpError("Each drawing needs a 'type': %s." % ", ".join(MCP_SHAPES))
            tipo = MCP_SHAPES[s["type"]]
            pts = s.get("points")
            if isinstance(pts, list) and len(pts) == 2 and all(
                    isinstance(v, (int, float)) and not isinstance(v, bool) for v in pts):
                pts = [pts]                     # un solo punto, dado sin su lista
            if not isinstance(pts, list) or not pts or not all(
                    isinstance(q, (list, tuple)) and len(q) == 2 and all(
                        isinstance(v, (int, float)) and not isinstance(v, bool)
                        and math.isfinite(v) for v in q) for q in pts):
                raise McpError("'points' must be a list of [x, y] pairs, as fractions from "
                               "0 to 1 of the picture.")
            if tipo not in ("texto", "trazo") and len(pts) < 2:
                raise McpError("A %s needs two points." % s["type"])
            if any(not -0.5 <= v <= 1.5 for q in pts for v in q):
                raise McpError("Points are fractions of the picture, from 0 to 1 (not pixels).")
            f = {"tipo": tipo,
                 "puntos": [[round(x, 1), round(y, 1)] for x, y in (mapa(*q) for q in pts)],
                 "color": REVIEW_COLORS[0],
                 "grosor": review_pen(self._number(s.get("width", 2), "width", 0.2, 20), alto)}
            if s.get("color"):
                c = QColor(str(s["color"]))
                if not c.isValid():
                    raise McpError("Not a colour: %r" % (s["color"],))
                f["color"] = c.name()
            if tipo == "texto":
                if not isinstance(s.get("text"), str) or not s["text"].strip():
                    raise McpError("A text drawing needs its 'text'.")
                f["texto"] = s["text"]
            out.append(f)
        return out

    def _editable(self, valor) -> str:
        p = self._image(valor)
        if is_gif(p):
            raise McpError("GIFs cannot be edited or drawn on.")
        if not os.path.isfile(p):
            raise McpError("No such file: %s" % p)
        return p

    def t_edit_image(self, a):
        win = self.win
        p = self._editable(a.get("path"))
        w, h = self._source_size(p)
        e = empty_edit() if a.get("reset") else dict(empty_edit(),
                                                     **copy.deepcopy(win.edits.get(p) or {}))
        if "rotation" in a:
            if a["rotation"] not in (0, 90, 180, 270):
                raise McpError("rotation is 0, 90, 180 or 270.")
            e["rot"] = int(a["rotation"])
        if "angle" in a:
            e["angle"] = round(float(self._number(a["angle"], "angle", -180, 180)), 2)
        for k in ("flip_h", "flip_v", "gray"):
            if k in a:
                e[k] = bool(a[k])
        for clave, mia in (("brightness", "bright"), ("contrast", "contrast"), ("hue", "hue"),
                           ("saturation", "sat"), ("lightness", "light"), ("blur", "blur")):
            if clave in a:
                lo, hi = next((lo, hi) for k, _r, lo, hi in ADJUST_SLIDERS if k == mia)
                e[mia] = int(round(self._number(a[clave], clave, lo, hi)))
        if "crop" in a:
            if a["crop"] is None:
                e["crop"] = None
            else:
                c = a["crop"]
                if not isinstance(c, list) or len(c) != 4:
                    raise McpError("crop is [x, y, width, height] in fractions, or null.")
                x, y, cw, ch = (self._number(v, "crop", 0, 1) for v in c)
                if cw <= 0 or ch <= 0 or x + cw > 1.0001 or y + ch > 1.0001:
                    raise McpError("The crop must stay inside the image.")
                sw, sh = straightened_size(e, w, h)
                e["crop"] = [int(x * sw), int(y * sh),
                             max(1, int(round(cw * sw))), max(1, int(round(ch * sh)))]
        if a.get("clear_drawings"):
            e["draw"], e["capas"] = [], []
        if edit_signature(e) == edit_signature(win.edits.get(p)):
            return {"changed": False}
        win.set_edit(p, None if is_empty_edit(e) else e)
        return {"changed": True, "edited": win.is_edited(p),
                "size_edited": list(edited_size(win.edits.get(p), w, h))}

    def t_annotate_image(self, a):
        win = self.win
        p = self._editable(a.get("path"))
        w, h = self._source_size(p)
        e = dict(empty_edit(), **copy.deepcopy(win.edits.get(p) or {}))
        vw, vh = edited_size(e, w, h)
        inversa, bien = source_to_display_transform(e, w, h).inverted()
        if not bien:
            raise McpError("This image's edit cannot be drawn on.")

        def mapa(fx, fy):
            q = inversa.map(QPointF(fx * vw, fy * vh))
            return q.x(), q.y()
        nuevas = self._shapes(a.get("shapes"), mapa, h)
        if a.get("replace"):
            e["draw"], e["capas"] = [], []
        e["draw"] = list(e.get("draw") or []) + nuevas
        win.set_edit(p, e)
        return {"drawings": len(e["draw"]), "added": len(nuevas)}

    def _video_changed(self, path: str):
        pv = self.win.preview
        if pv.showing_video and pv.loaded_path == path:
            pv.refresh_marks()
        self.win.view.viewport().update()

    def t_annotate_video(self, a):
        win = self.win
        p = self._video(a.get("path"))
        ms = self._number(a.get("time_ms"), "time_ms", -1, 10 ** 9)
        win.commit_note()
        (img, ms, n), = self._frames(p, [ms])[0]
        fus, _dura = self._video_info(p)
        lista = [dict(x) for x in win.reviews_of(p)]
        i = review_index(lista, ms, fus / 2000.0)
        if a.get("delete"):
            if i is None:
                raise McpError("There is no annotation on frame %d." % n)
            lista.pop(i)
            win.set_video_reviews(p, lista, "delete annotation on frame %d" % n)
            self._video_changed(p)
            return {"deleted": True, "frame": n, "frame_comments": len(lista)}
        if i is None:
            pv = win.preview
            caja = pv._video_box() if pv.showing_video and pv.loaded_path == p else QSizeF()
            if not caja.isValid() or caja.isEmpty():
                caja = QSizeF(img.width(), img.height())
            item = {"ms": ms, "frame": n, "w": int(caja.width()), "h": int(caja.height()),
                    "comment": "", "draw": []}
        else:
            item = lista.pop(i)
        if "comment" in a:
            if not isinstance(a["comment"], str):
                raise McpError("'comment' must be text.")
            item["comment"] = a["comment"].rstrip()
        if a.get("replace"):
            item["draw"] = []
        if "shapes" in a:
            w = item.get("w") or img.width()
            h = item.get("h") or img.height()
            item["w"], item["h"] = w, h
            item["draw"] = list(item.get("draw") or []) + self._shapes(
                a["shapes"], lambda fx, fy: (fx * w, fy * h), h)
        if "hold" in a:
            item.pop("hold", None)
            if clean_hold(a["hold"]) != 1:
                item["hold"] = clean_hold(a["hold"])
        if not item["comment"].strip() and not item["draw"]:
            raise McpError("Give a comment or some shapes (delete=true removes an annotation).")
        lista.append(item)
        lista.sort(key=lambda x: x["ms"])
        win.set_video_reviews(p, lista, "annotation on frame %d" % n)
        self._video_changed(p)
        return {"time_ms": ms, "frame": n, "stamp": review_stamp(ms, n),
                "comment": item["comment"], "drawings": len(item["draw"]),
                "frame_comments": len(lista)}

    def t_set_keyframes(self, a):
        win = self.win
        p = self._video(a.get("path"))
        v = a.get("times_ms")
        if not isinstance(v, list):
            raise McpError("'times_ms' must be a list of times in milliseconds.")
        marcas = sorted({int(self._number(m, "times_ms", 0, 10 ** 9)) for m in v})
        if marcas:
            marcas = sorted({t for _i, t, _n in self._frames(p, marcas)[0]})
        if marcas != win.marks_of(p):
            win.set_video_marks(p, marcas, "set keyframes")
            self._video_changed(p)
        return {"keyframes_ms": win.marks_of(p)}

    def t_undo(self, a):
        win = self.win
        win.commit_note()
        win._commit_panel()
        if not win._undo:
            return "Nothing to undo."
        que = shown_text(win._undo[-1][0])
        win.undo()
        return "Undone: %s" % que

    def t_redo(self, a):
        win = self.win
        win.commit_note()
        win._commit_panel()
        if not win._redo:
            return "Nothing to redo."
        que = shown_text(win._redo[-1][0])
        win.redo()
        return "Redone: %s" % que

    # ---------------- exportar -------------------------------------------- #
    def _shown_files(self, a: dict) -> list[str]:
        paths = self._files(a) if a.get("paths") else list(self.win.model.paths())
        return [p for p in paths if p not in self.win.removed]

    def t_export_grades(self, a):
        win = self.win
        destino = self._dest(a, (".pdf", ".csv", ".docx"))
        win.commit_note()
        filas = notes_rows(self._shown_files(a), win.notes)
        if not filas:
            raise McpError("None of those files has a grade or a comment.")
        try:
            win.write_notes(filas, destino)
        except (OSError, zipfile.BadZipFile) as e:
            raise McpError("Could not write the document: %s" % e)
        return {"written": destino, "summary": notes_summary(filas)}

    def t_export_pdf(self, a):
        win = self.win
        destino = self._dest(a, (".pdf",))
        win.commit_note()
        paths = [p for p in self._files(a) if os.path.isfile(p)]
        if not paths:
            raise McpError("None of those files is on the disk.")
        try:
            win.write_selection_pdf(paths, destino, before_after=bool(a.get("before_after")),
                                    labels=tuple(win.pdf_before_after["labels"]))
        except OSError as e:
            raise McpError("Could not write the PDF: %s" % e)
        return {"written": destino, "files": len(paths)}

    def t_export_student_pdfs(self, a):
        win = self.win
        v = a.get("directory")
        if not isinstance(v, str) or not v.strip():
            raise McpError("'directory' must be the folder to write the PDFs into.")
        carpeta = os.path.normpath(os.path.abspath(os.path.expanduser(v.strip())))
        if not os.path.isdir(carpeta):
            raise McpError("That folder does not exist: %s" % carpeta)
        win.commit_note()
        paths = [p for p in self._shown_files(a) if os.path.isfile(p)]
        plan = win.folder_pdf_plan(paths, str(a.get("prefix") or ""), str(a.get("suffix") or ""))
        if not plan:
            raise McpError("There are no files to export.")
        ya = [n + ".pdf" for n, _c, _p in plan if os.path.exists(os.path.join(carpeta, n + ".pdf"))]
        if ya and not a.get("overwrite"):
            raise McpError("These PDFs already exist there (overwrite=true replaces them): %s"
                           % ", ".join(ya))
        try:
            hechos = win.write_folder_pdfs(plan, carpeta,
                                           before_after=bool(a.get("before_after")),
                                           labels=tuple(win.pdf_before_after["labels"]))
        except OSError as e:
            raise McpError("Could not write the PDFs: %s" % e)
        return {"written": hechos}

    def t_export_image(self, a):
        win = self.win
        p = self._image(a.get("path"))
        destino = self._dest(a, tuple(sorted(
            "." + bytes(f).decode().lower() for f in QImageWriter.supportedImageFormats())))
        bien, texto = export_edited(p, win.edits.get(p), destino)
        if not bien:
            raise McpError("Could not write the image: %s" % texto)
        return {"written": texto}

    def t_export_video(self, a):
        win = self.win
        p = self._video(a.get("path"))
        destino = self._dest(a, (".pdf", ".mp4"))
        win.commit_note()
        if destino.lower().endswith(".pdf"):
            try:
                fallidos = win.write_video_review(p, destino, con_progreso=False)
            except OSError as e:
                raise McpError("Could not write the PDF: %s" % e)
            return {"written": destino, "frames_not_read": fallidos or 0}
        bien, texto = win.write_video_annotated(p, destino, con_progreso=False)
        if not bien:
            raise McpError("Could not write the video: %s" % (texto or "unknown reason"))
        return {"written": destino}


def mcp_socket_name() -> str:
    """Donde escucha esta copia de DriloBoard: un nombre por carpeta de datos,
    asi dos copias (la del Dock y la del USB) no se pisan."""
    marca = hashlib.sha1(str(DATA_DIR).encode("utf-8")).hexdigest()[:12]
    if sys.platform.startswith("win"):
        return "\\\\.\\pipe\\driloboard-%s" % marca
    ruta = os.path.join(tempfile.gettempdir(), "driloboard-%s.sock" % marca)
    if len(ruta.encode("utf-8")) > 100:         # un socket de Unix no admite rutas largas
        ruta = "/tmp/driloboard-%d-%s.sock" % (os.getuid(), marca)
    return ruta


class McpServer(QObject):
    """La app escuchando al puente: una linea de JSON por llamada y otra por
    respuesta. Atiende en el hilo de la interfaz y de una en una: una
    herramienta que espera dentro de un bucle de eventos (leer un fotograma de
    un video) no se cruza con la siguiente."""
    changed = Signal()

    def __init__(self, win: "MainWindow", direccion: str | None = None):
        super().__init__(win)
        self.win = win
        self.tools = McpTools(win)
        self.address = direccion or mcp_socket_name()
        self.calls = 0                          # llamadas atendidas en esta sesion
        self.last = ""                          # la ultima, para la ventana de conexion
        self.problem = ""                       # por que no escucha, si no escucha
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_connection)
        self._bufs: dict = {}                   # conexion -> lo que lleva sin terminar
        self._cola: deque = deque()
        self._busy = False

    def listening(self) -> bool:
        return self._server.isListening()

    def clients(self) -> int:
        return len(self._bufs)

    def start(self) -> bool:
        if self._server.isListening():
            return True
        if mcp_alive(self.address):             # otra ventana de esta misma copia ya atiende
            self.problem = "another DriloBoard window is already listening"
            return False
        QLocalServer.removeServer(self.address)     # el resto de un cierre a la fuerza
        if not self._server.listen(self.address):
            self.problem = self._server.errorString()
            return False
        self.problem = ""
        self.address = self._server.fullServerName()
        try:
            MCP_FILE.write_text(json.dumps({"socket": self.address, "pid": os.getpid(),
                                            "version": VERSION}), encoding="utf-8")
        except OSError:
            pass                                # el puente sabe calcular la direccion
        self.changed.emit()
        return True

    def stop(self):
        if not self._server.isListening():
            return
        self._server.close()
        for s in list(self._bufs):
            s.disconnectFromServer()
        self._bufs.clear()
        self._cola.clear()
        try:
            if json.loads(MCP_FILE.read_text(encoding="utf-8")).get("pid") == os.getpid():
                MCP_FILE.unlink()
        except (OSError, ValueError, AttributeError):
            pass
        self.changed.emit()

    def _on_connection(self):
        while self._server.hasPendingConnections():
            s = self._server.nextPendingConnection()
            self._bufs[s] = bytearray()
            s.readyRead.connect(lambda s=s: self._on_ready(s))
            s.disconnected.connect(lambda s=s: self._on_gone(s))
        self.changed.emit()

    def _on_gone(self, s):
        if self._bufs.pop(s, None) is not None:
            try:
                s.deleteLater()
            except RuntimeError:                # Qt ya se la llevo (al cerrar la app)
                return
            self.changed.emit()

    def _on_ready(self, s):
        buf = self._bufs.get(s)
        if buf is None:
            return
        buf += bytes(s.readAll())
        while True:
            corte = buf.find(b"\n")
            if corte < 0:
                break
            linea = bytes(buf[:corte]).strip()
            del buf[:corte + 1]
            if linea:
                self._cola.append((s, linea))
        self._pump()

    def _pump(self):
        if self._busy:
            return
        self._busy = True
        try:
            while self._cola:
                s, linea = self._cola.popleft()
                respuesta = self._answer(linea)
                if s in self._bufs:             # sigue ahi (no se fue mientras tanto)
                    s.write((json.dumps(respuesta) + "\n").encode("utf-8"))
                    s.flush()
        finally:
            self._busy = False

    def _answer(self, linea: bytes) -> dict:
        try:
            msg = json.loads(linea.decode("utf-8"))
            ident, nombre = msg.get("id"), msg.get("tool")
            args = msg.get("arguments") or {}
        except (ValueError, AttributeError):
            return {"id": None, "result": mcp_text("Bad request.", True)}
        return {"id": ident, "result": self.run(nombre, args)}

    def run(self, nombre, args) -> dict:
        """Una llamada, ya como resultado de MCP: {content, isError}."""
        win = self.win
        if not win.ai_control:
            return mcp_text("AI control is switched off in DriloBoard. The user can switch it "
                            "on in Help ▸ Connect an AI (MCP)…", True)
        if win._closing:
            return mcp_text("DriloBoard is closing.", True)
        self.calls += 1
        self.last = str(nombre)
        if nombre not in MCP_READ_ONLY:
            win.statusBar().showMessage("AI ▸ %s" % nombre, 4000)
        try:
            out = self.tools.call(nombre, args)
        except McpError as e:
            resultado = mcp_text(str(e), True)
        except Exception as e:                  # noqa: BLE001 - un fallo no tumba la app
            log_errors(type(e), e, e.__traceback__)
            resultado = mcp_text("DriloBoard failed inside %s: %s: %s"
                                 % (nombre, type(e).__name__, e), True)
        else:
            imagenes = out.imagenes if isinstance(out, McpOut) else []
            datos = out.datos if isinstance(out, McpOut) else out
            texto = datos if isinstance(datos, str) else json.dumps(datos, ensure_ascii=False)
            resultado = {"content": [{"type": "text", "text": texto}]
                         + [_mcp_image_block(i) for i in imagenes], "isError": False}
        self.changed.emit()
        return resultado


def mcp_text(texto: str, error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": texto}], "isError": error}


# ---- el puente: `DriloBoard --mcp`, sin ventana y sin Qt ------------------- #
class _McpWire:
    """Un socket de Unix o una tuberia con nombre de Windows, leidos por lineas."""

    def __init__(self, direccion: str):
        self._sock = self._pipe = None
        self._resto = b""
        if sys.platform.startswith("win"):
            self._pipe = open(direccion, "r+b", buffering=0)
        else:
            self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                self._sock.connect(direccion)
            except OSError:
                self._sock.close()
                raise

    def send(self, datos: bytes):
        if self._sock is not None:
            self._sock.sendall(datos)
        else:
            self._pipe.write(datos)

    def readline(self) -> bytes:
        while b"\n" not in self._resto:
            trozo = self._sock.recv(1 << 16) if self._sock is not None \
                else self._pipe.read(1 << 16)
            if not trozo:
                raise OSError("DriloBoard closed the connection")
            self._resto += trozo
        linea, _sep, self._resto = self._resto.partition(b"\n")
        return linea

    def close(self):
        for c in (self._sock, self._pipe):
            try:
                if c is not None:
                    c.close()
            except OSError:
                pass


def mcp_address() -> str:
    """Donde escucha la app: lo que ella dejo apuntado o, si no, lo calculado."""
    try:
        d = json.loads(MCP_FILE.read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("socket"), str) and d["socket"]:
            return d["socket"]
    except (OSError, ValueError):
        pass
    return mcp_socket_name()


def mcp_alive(direccion: str) -> bool:
    try:
        _McpWire(direccion).close()
        return True
    except OSError:
        return False


def mcp_command() -> list[str]:
    """La orden que arranca el puente con ESTA copia de DriloBoard."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--mcp"]
    return [sys.executable, os.path.abspath(__file__), "--mcp"]


def mcp_launch_app():
    """Abre DriloBoard (sin heredar la entrada ni la salida del puente, que son
    el canal de MCP)."""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        if MAC and exe.parent.name == "MacOS" and exe.parents[2].suffix == ".app":
            args = ["open", str(exe.parents[2])]        # como desde el Finder
        else:
            args = [str(exe)]
    else:
        args = [sys.executable, os.path.abspath(__file__)]
    extra = {"creationflags": 0x00000008 | 0x00000200} if sys.platform.startswith("win") \
        else {"start_new_session": True}        # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, **extra)


class McpLink:
    """El puente hablando con la app: la abre si no esta y reconecta si la
    cierran y la vuelven a abrir."""

    def __init__(self, direccion: str | None = None, launch=mcp_launch_app,
                 espera_s: float = MCP_LAUNCH_WAIT_S):
        self._fija = direccion                  # las pruebas dan la suya
        self._launch = launch
        self._espera = espera_s
        self._wire: _McpWire | None = None
        self._n = 0

    def _connect(self):
        if self._wire is not None:
            return
        try:
            self._wire = _McpWire(self._fija or mcp_address())
            return
        except OSError:
            pass
        if self._launch is None:
            raise OSError("DriloBoard is not open")
        self._launch()
        limite = time.time() + self._espera
        while time.time() < limite:
            time.sleep(0.25)
            try:
                self._wire = _McpWire(self._fija or mcp_address())
                return
            except OSError:
                continue
        raise OSError("DriloBoard did not answer in %d seconds (if its window is already "
                      "open it may be an older copy, or a second window: close it and try "
                      "again)" % self._espera)

    def close(self):
        if self._wire is not None:
            self._wire.close()
            self._wire = None

    def call(self, nombre: str, args: dict) -> dict:
        self._n += 1
        pedido = (json.dumps({"id": self._n, "tool": nombre, "arguments": args})
                  + "\n").encode("utf-8")
        for intento in (0, 1):
            try:
                self._connect()
                self._wire.send(pedido)
                break
            except OSError as e:
                # la app se cerro desde la ultima llamada: se vuelve a conectar
                # (abriendola) una vez. Aun no le habia llegado nada: no se repite nada
                self.close()
                if intento:
                    return mcp_text("Could not reach DriloBoard: %s." % e, True)
        try:
            return json.loads(self._wire.readline().decode("utf-8"))["result"]
        except (OSError, ValueError, KeyError) as e:
            self.close()
            return mcp_text("DriloBoard went away before answering (%s). The change may or "
                            "may not have been made: check with get_status." % e, True)


def mcp_handle(msg, link: McpLink) -> dict | None:
    """Un mensaje JSON-RPC de MCP -> su respuesta (None si no lleva)."""
    if not isinstance(msg, dict) or not isinstance(msg.get("method"), str):
        return None                             # una respuesta del cliente: nada que hacer
    if "id" not in msg:
        return None                             # un aviso (notifications/initialized...)
    ident, metodo = msg["id"], msg["method"]
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    def ok(resultado):
        return {"jsonrpc": "2.0", "id": ident, "result": resultado}

    def mal(codigo, texto):
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": codigo, "message": texto}}
    if metodo == "initialize":
        pedida = params.get("protocolVersion")
        return ok({"protocolVersion": pedida if pedida in MCP_PROTOCOLS else MCP_PROTOCOLS[0],
                   "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": "driloboard", "title": APP_NAME, "version": VERSION},
                   "instructions": MCP_INSTRUCTIONS})
    if metodo == "ping":
        return ok({})
    if metodo == "tools/list":
        return ok({"tools": MCP_TOOLS})
    if metodo == "tools/call":
        nombre = params.get("name")
        if nombre not in MCP_TOOL_NAMES:
            return mal(-32602, "Unknown tool: %s" % nombre)
        args = params.get("arguments")
        return ok(link.call(nombre, args if isinstance(args, dict) else {}))
    return mal(-32601, "Method not found: %s" % metodo)


def mcp_bridge() -> int:
    """`DriloBoard --mcp`: servidor MCP por la entrada y la salida estandar,
    un mensaje JSON por linea. Lo arranca el cliente de IA, no el usuario."""
    try:
        entrada = sys.stdin.buffer if sys.stdin is not None else os.fdopen(0, "rb")
        salida = sys.stdout.buffer if sys.stdout is not None else os.fdopen(1, "wb")
    except OSError:
        return 1                                # sin entrada ni salida no hay con quien hablar
    link = McpLink()

    def manda(obj):
        salida.write((json.dumps(obj) + "\n").encode("utf-8"))
        salida.flush()
    try:
        for cruda in iter(entrada.readline, b""):
            linea = cruda.strip()
            if not linea:
                continue
            try:
                msg = json.loads(linea.decode("utf-8"))
            except ValueError:
                manda({"jsonrpc": "2.0", "id": None,
                       "error": {"code": -32700, "message": "Parse error"}})
                continue
            if isinstance(msg, list):           # un lote (protocolo 2025-03-26)
                respuestas = [r for r in (mcp_handle(m, link) for m in msg) if r is not None]
                if respuestas:
                    manda(respuestas)
                continue
            respuesta = mcp_handle(msg, link)
            if respuesta is not None:
                manda(respuesta)
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    finally:
        link.close()
    return 0


def mcp_config_text() -> str:
    """Lo que se pega en la configuracion de un cliente de IA."""
    orden = mcp_command()
    return ('{\n  "mcpServers": {\n    "driloboard": {\n      "command": %s,\n'
            '      "args": %s\n    }\n  }\n}' % (json.dumps(orden[0]), json.dumps(orden[1:])))


def mcp_shell_text() -> str:
    orden = mcp_command()
    if sys.platform.startswith("win"):
        return subprocess.list2cmdline(orden)
    import shlex
    return " ".join(shlex.quote(x) for x in orden)


class McpDialog(QDialog):
    """Help > Connect an AI: como conectar un cliente de IA y si se le deja."""

    def __init__(self, win: "MainWindow"):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("%s — Connect an AI (MCP)" % APP_NAME)
        self.resize(700, 660)
        self.setMinimumSize(520, 640)
        intro = QLabel(
            "DriloBoard can be driven by an AI assistant (Claude, Cursor, VS Code, Codex, "
            "Gemini CLI… anything that speaks <b>MCP</b>): it can look at the work, "
            "set grades and comments, sort files into categories, draw on images and video "
            "frames and export the documents. It works on this window, so you see what it "
            "does, and every change is one step of <b>%s</b>. Your files are never "
            "modified.<br><br>Nothing is opened to the network: the assistant talks to "
            "DriloBoard through a local channel that only your user can use."
            % keys_text("Ctrl+Z"))
        intro.setWordWrap(True)
        self.chk = QCheckBox("Let AI assistants control DriloBoard on this computer")
        self.chk.setChecked(win.ai_control)
        self.chk.toggled.connect(win.set_ai_control)
        self.lbl_estado = QLabel()
        self.lbl_estado.setWordWrap(True)

        def bloque(titulo: str, texto: str, alto: int) -> QVBoxLayout:
            caja = QPlainTextEdit(texto)
            caja.setReadOnly(True)
            caja.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            caja.setFixedHeight(alto)
            f = QFont("Menlo" if MAC else "Consolas")
            f.setStyleHint(QFont.StyleHint.Monospace)
            caja.setFont(f)
            copiar = QPushButton("Copy")
            copiar.clicked.connect(lambda: (QGuiApplication.clipboard().setText(texto),
                                            copiar.setText("Copied")))
            fila = QHBoxLayout()
            fila.addWidget(QLabel(titulo), 1)
            fila.addWidget(copiar)
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addLayout(fila)
            col.addWidget(caja)
            return col
        cerrar = QPushButton("Close")
        cerrar.clicked.connect(self.close)
        pie = QHBoxLayout()
        pie.addStretch(1)
        pie.addWidget(cerrar)
        lay = QVBoxLayout(self)
        lay.addWidget(intro)
        lay.addWidget(self.chk)
        lay.addWidget(self.lbl_estado)
        lay.addSpacing(6)
        lay.addLayout(bloque("<b>Claude Desktop, Cursor, VS Code…</b> — add this to "
                             "the client's MCP configuration:", mcp_config_text(), 168))
        lay.addLayout(bloque("<b>Claude Code</b> — run this in a terminal:",
                             "claude mcp add driloboard -- " + mcp_shell_text(), 58))
        lay.addLayout(bloque("<b>Any other client</b> — the command of the MCP server "
                             "(stdio):", mcp_shell_text(), 58))
        lay.addStretch(1)
        lay.addLayout(pie)
        if win.mcp is not None:
            win.mcp.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        srv = self.win.mcp
        if not self.win.ai_control:
            texto = "Off: assistants that try are told it is switched off."
        elif srv is None or not srv.listening():
            texto = "Not listening%s." % (": " + srv.problem if srv is not None and srv.problem
                                          else "")
        else:
            n = srv.clients()
            texto = "Ready. %s%s" % (
                "%d assistant%s connected" % (n, "" if n == 1 else "s") if n
                else "No assistant connected right now",
                "  ·  %d call%s this session (last: %s)."
                % (srv.calls, "" if srv.calls == 1 else "s", srv.last) if srv.calls else ".")
        self.lbl_estado.setText("<span style='color:%s'>%s</span>" % (theme_color("dim"), texto))


def selftest() -> int:
    """Comprueba que el programa YA EMPAQUETADO levanta entero.

    Se lanza con:  DriloBoard.exe --selftest
    Vale para saber si al empaquetar se ha quedado fuera alguna pieza de Qt,
    cosa que ejecutando desde el codigo fuente nunca se veria. Devuelve 0 si
    todo va bien: el ejecutable no tiene consola, asi que lo que cuenta es el
    codigo de salida, no lo que imprima.
    """
    global STATE_FILE
    STATE_FILE = Path(tempfile.gettempdir()) / "driloboard-selftest.json"
    fallos = []
    try:
        win = MainWindow()
        win.show()
        QApplication.processEvents()
        if not win.b_help.isVisible():
            fallos.append("falta el boton de ayuda")
        win.show_help()
        QApplication.processEvents()
        texto = win._help.findChild(QTextBrowser).toPlainText()
        if len(texto) < 2500:
            fallos.append("la guia no se pinta (%d caracteres)" % len(texto))
        for pieza, cond in (
                ("iconos", not tool_icon("pencil").isNull()),
                ("icono de la app", not app_icon().isNull()),
                ("lectura de imagenes", {".jpg", ".png"} <= supported_exts()),
                ("escritura de imagenes",
                 b"png" in QImageWriter.supportedImageFormats()),
                ("dialogo del editor", EditorDialog is not None),
                ("giro libre", rotate_free(QImage(40, 20, QImage.Format.Format_RGB32),
                                           90).size() == QSize(20, 40))):
            if not cond:
                fallos.append("no funciona: %s" % pieza)
        # el paquete tiene que llevar el video: el modulo y el FFmpeg de Qt, que
        # sin su plugin no sabe abrir nada. Desde el codigo fuente es opcional
        if getattr(sys, "frozen", False):
            if not HAS_VIDEO:
                fallos.append("falta QtMultimedia (%s)" % VIDEO_IMPORT_ERROR)
            else:
                from PySide6.QtMultimedia import QMediaFormat
                formatos = QMediaFormat().supportedFileFormats(
                    QMediaFormat.ConversionMode.Decode)
                if QMediaFormat.FileFormat.MPEG4 not in formatos:
                    fallos.append("el video no decodifica mp4 (falta el plugin FFmpeg)")
                # exportar un video con sus anotaciones: las entradas de grabacion
                # de Qt y algun codificador de video para MP4
                if not HAS_VIDEO_EXPORT:
                    fallos.append("no se puede exportar video (faltan las entradas de grabacion)")
                else:
                    mp4 = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
                    modo = QMediaFormat.ConversionMode.Encode
                    if QMediaFormat.FileFormat.MPEG4 not in QMediaFormat().supportedFileFormats(modo) \
                            or not mp4.supportedVideoCodecs(modo):
                        fallos.append("el video no se puede codificar en mp4")
        # el boton de traducir habla HTTPS: sin el plugin de TLS de Qt no puede
        if getattr(sys, "frozen", False) and not QSslSocket.supportsSsl():
            fallos.append("falta el plugin de TLS de Qt (el boton de traducir no funcionaria)")
        # el cambio de tema, que depende del estilo de Qt que lleve el paquete
        antes = _theme
        for nombre in ("light", "dark"):
            win.set_theme(nombre)
            QApplication.processEvents()
            oscura = QApplication.instance().palette().window().color().lightness() < 128
            if oscura != (nombre == "dark"):
                fallos.append("el tema %s no se aplica" % nombre)
        win.set_theme(antes)
        win._help.close()
        win.close()
    except Exception as e:                       # noqa: BLE001
        fallos.append("excepcion: %r" % e)
    print("%s %s selftest: %s" % (APP_NAME, VERSION,
                                  "OK" if not fallos else "; ".join(fallos)))
    return 0 if not fallos else 1


ERROR_LOG = "errores.log"


def log_errors(tipo, valor, tb):
    """Un fallo por dentro no debe pasar en silencio: va a errores.log, junto a
    la biblioteca, y la ventana avisa. Empaquetada, la app no tiene consola."""
    import traceback
    texto = "".join(traceback.format_exception(tipo, valor, tb))
    if sys.__stderr__:
        sys.__stderr__.write(texto)
    try:
        with open(DATA_DIR / ERROR_LOG, "a", encoding="utf-8") as f:
            f.write("--- %s  DriloBoard %s\n%s\n" % (
                datetime.datetime.now().isoformat(timespec="seconds"), VERSION, texto))
    except OSError:
        pass
    for w in QApplication.topLevelWidgets():
        if isinstance(w, MainWindow):
            w.statusBar().showMessage("Something went wrong inside DriloBoard: the details "
                                      "are in %s, next to the library." % ERROR_LOG, 10000)


def relaunch():
    """Vuelve a abrir la aplicacion (tras cambiar el tamano de la interfaz)."""
    if getattr(sys, "frozen", False):
        args = [sys.executable] + sys.argv[1:]
    else:
        args = [sys.executable, os.path.abspath(sys.argv[0])] + sys.argv[1:]
    subprocess.Popen(args, start_new_session=True, close_fds=True)


def main():
    if "--mcp" in sys.argv:                 # el puente de MCP: sin ventana, antes de Qt
        sys.exit(mcp_bridge())
    sys.excepthook = log_errors
    # el factor de escala solo vale antes de crear la aplicacion; lo que ya
    # venga puesto en el entorno manda
    esc = load_ui_scale()
    if esc != 1.0 and "QT_SCALE_FACTOR" not in os.environ:
        os.environ["QT_SCALE_FACTOR"] = str(esc)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(app_icon())
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    win = MainWindow()
    area = app.primaryScreen().availableGeometry()
    win.resize(*fit_to_screen(win.width(), win.height(), (area.width(), area.height())))
    win.show()
    win.mcp = McpServer(win)                # a partir de aqui una IA puede manejarla
    win.mcp.start()
    codigo = app.exec()
    if _restart_requested:
        relaunch()
    sys.exit(codigo)


if __name__ == "__main__":
    main()
