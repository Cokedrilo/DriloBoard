# -*- coding: utf-8 -*-
"""Sincronizar entre ordenadores: dos DriloBoard con su biblioteca y su nube,
que se llama distinto en cada uno. llevar() hace de OneDrive: copia de una nube
a la otra los archivos de la carpeta "DriloBoard sync" y nada mas. Todo es
inventado y vive en la carpeta temporal de las pruebas.
"""
import gzip
import hashlib
import json
import os
import random
import shutil
import sys
import time
import unicodedata
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "sincronizar"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication(sys.argv)
import driloboard as visor

visor.UI_SCALE_FILE = TMP / "interfaz.json"
visor.CACHE_DIR = TMP / "cache"
visor.CACHE_DIR.mkdir(parents=True, exist_ok=True)
QMessageBox.open = lambda self, *a: None        # el aviso de biblioteca danada
C = visor.canon_path
NUBES = {"uno_": ("OneDrive-CentroA", "OneDrive - Centro A"),
         "dos_": ("OneDrive-CentroB", "OneDrive - Centro B")}
ENTREGAS = {"uno_": ("CLASS/PINBALL/Ana García/e0.png", "CLASS/PINBALL/Ana García/e1.png",
                     "CLASS/PINBALL/Luis/e0.png", "CLASS/PINBALL/Marta/e0.png"),
            "dos_": ("GRUPOS/LAYOUT/Pedro/p0.png",)}


class Equipo:
    """Un ordenador: su carpeta del programa, sus nubes y su ventana."""

    def __init__(self, n: int, zona: str):
        self.zona = TMP / zona
        self.casa = self.zona / ("equipo%d" % n)
        self.casa.mkdir(parents=True)
        self.nube = {k: self.casa / v[n] for k, v in NUBES.items()}
        for k, rutas in ENTREGAS.items():
            for r in rutas:
                f = self.nube[k] / r
                f.parent.mkdir(parents=True, exist_ok=True)
                im = QImage(40, 30, QImage.Format.Format_RGB32)
                im.fill(QColor("#336699"))
                assert im.save(str(f))
        self.datos = self.casa / "software"
        self.datos.mkdir()
        self.nombre = "Equipo %d" % n
        self.w = None

    def usar(self):
        visor.STATE_FILE = self.datos / "biblioteca.json"
        visor.BANK_FILE = self.datos / "frases.json"
        visor.RUBRIC_FILE = self.datos / "rubricas.json"
        return self.w

    def abrir(self):
        self.usar()
        self.w = visor.MainWindow()
        # el tema, una vez: repintarlo con cada ventana era casi todo lo que tardaba
        visor.apply_theme = lambda *a, **k: None
        self.w.show()
        app.processEvents()
        return self.w

    def cerrar(self):
        self.usar()
        self.w.close()
        self.w.deleteLater()
        app.processEvents()
        self.w = None

    def encender(self, *nubes):
        self.usar()
        self.w.sync.configure(True, [str(self.nube[k]) for k in nubes or NUBES], self.nombre)
        self.w.sync.timer.stop()                # aqui los turnos los llevan las pruebas
        return self.w.sync.run_now()

    def sincronizar(self) -> int:
        self.usar()
        return self.w.sync.run_now()

    def ruta(self, rel: str, nube="uno_") -> str:
        return C(os.path.normpath(str(self.nube[nube] / rel)))

    def nota(self, rel, nube="uno_"):
        return self.w.notes.get(self.ruta(rel, nube))

    def pon(self, rel, nube="uno_", **que):
        """Como lo hace un editor: la nota nueva, con su paso de deshacer."""
        self.usar()
        p = self.ruta(rel, nube)
        n = dict(self.w.notes.get(p) or {})
        for k, v in que.items():
            n.pop(k, None)
            if v is not None:
                n[k] = v
        self.w.store_note(p, n)
        self.w.reload_note_editors()


def llevar(de: Equipo, a: Equipo):
    for k in NUBES:
        origen, destino = de.nube[k] / visor.SYNC_DIR, a.nube[k] / visor.SYNC_DIR
        if not origen.is_dir():
            continue
        destino.mkdir(exist_ok=True)
        propio = a.w.sync.device if a.w is not None else ""
        for f in origen.glob("*" + visor.SYNC_EXT):
            if f.stem != propio:
                shutil.copy2(f, destino / f.name)


def vuelta(a: Equipo, b: Equipo, veces=2):
    """Lo que pasa al ir de uno a otro con la nube al dia."""
    for _ in range(veces):
        a.sincronizar()
        llevar(a, b)
        b.sincronizar()
        llevar(b, a)
    a.sincronizar()


def foto(e: Equipo) -> dict:
    """Todo lo que se sincroniza, sin rutas de este ordenador."""
    e.usar()
    cual = dict({C(str(v)): k for k, v in e.nube.items()}, **{"": "comun"})
    return {cual[r]: sorted((visor.sync_plain([*k, v]) for k, v in d.items()),
                            key=lambda x: json.dumps(x, sort_keys=True))
            for r, d in e.w.sync._live(e.w.sync.roots).items()}


def iguales(a, b):
    fa, fb = foto(a), foto(b)
    assert set(fa) == set(fb)
    for k in fa:
        da, db = fa[k], fb[k]
        assert da == db, "\nsolo en A: %s\nsolo en B: %s" % (
            [x for x in da if x not in db][:5], [x for x in db if x not in da][:5])


def huella(e: Equipo) -> dict:
    """Las entregas: ni una se toca."""
    return {str(f.relative_to(e.casa)): (hashlib.sha1(f.read_bytes()).hexdigest(),
                                         f.stat().st_mtime_ns)
            for r in e.nube.values() for f in sorted(r.rglob("*"))
            if f.is_file() and visor.SYNC_DIR not in f.parts}


ANA0, ANA1, LUIS, MARTA = ENTREGAS["uno_"]
PEDRO = ENTREGAS["dos_"][0]
dibujo = {"tipo": "flecha", "puntos": [[1, 1], [20, 20]], "color": "#e81123", "grosor": 5,
          "alpha": 255}


def fotograma(ms, texto):
    return {"ms": ms, "comment": texto, "draw": [], "frame": ms // 40, "w": 40, "h": 30}


# ------------------------------------------------------------------ 1
print("1. DE UN ORDENADOR A OTRO QUE EMPIEZA VACIO")
a, b = Equipo(0, "uno"), Equipo(1, "uno")
antes_a, antes_b = huella(a), huella(b)
w = a.abrir()
w.chk_recursive.setChecked(True)
w.save_state()
assert not w.sync.enabled and not (a.datos / "sincro.json").exists()
assert "sync_rev" not in json.loads((a.datos / "biblioteca.json").read_text("utf-8"))
print("   apagada de serie: no escribe nada")
clase, grupo = a.ruta("CLASS/PINBALL"), a.ruta("GRUPOS/LAYOUT", "dos_")
w.add_folders([clase, grupo])
a.pon(ANA0, grade=8.0, comment="Buen peso.\nCuida los arcos.")
a.pon(LUIS, grade=0.0)
a.pon(PEDRO, "dos_", grade=6.5, comment="Pedro: revisa la cámara")
w.set_edit(a.ruta(ANA1), dict(visor.empty_edit(), rot=90, draw=[dibujo]))
ana, luis = a.ruta("CLASS/PINBALL/Ana García"), a.ruta("CLASS/PINBALL/Luis")
w.folder_comments[ana] = "Gran trimestre"
w.folder_grades[ana] = 9.0
w.folders_done.add(luis)
w.folders_auto.add(luis)
w.removed.add(a.ruta(MARTA))
falta = a.ruta("CLASS/PINBALL/Luis/Ejercicio 3" + visor.EMPTY_EXT)
w.empties.add(falta)
w.notes[falta] = {"grade": 0.0}
w.video_reviews[a.ruta("CLASS/PINBALL/Luis/v.mp4")] = [fotograma(80, "aquí")]
w.video_marks[a.ruta("CLASS/PINBALL/Luis/v.mp4")] = [0, 80]
w.times[a.ruta(ANA0)] = [[1_790_000_000, 60], [1_790_001_000, 300, "m"], [1_790_001_000, -30, "m"]]
w.folder_colors[clase] = "#aa3300"
w.virtual_folders = [{"id": "vfolder:x1", "name": "Animación", "color": "#112233", "items": [
    {"id": "vfolder:x2", "name": "2.º", "color": "", "items": [clase]}]}]
w.categories.append({"name": "Ejemplos", "color": "#123456", "images": [a.ruta(ANA0)],
                     "children": [{"name": "Buenos", "color": "#456789",
                                   "images": [a.ruta(LUIS)], "children": []}]})
rub = visor.clean_rubric({"name": "Pinball", "criteria": [{"name": "Peso", "levels": [
    {"name": "Bien", "points": 10}, {"name": "Mal", "points": 0}]}]})
w.rubric_store.put(rub)
rub = w.rubric_store.rubrics[0]
crit = rub["criteria"][0]
w.folder_rubrics[clase] = {"rubric": rub["id"], "scope": "file"}
w.folder_rubrics = visor.clean_folder_rubrics(w.folder_rubrics)
w.rubric_marks[a.ruta(ANA0)] = {"rubric": rub["id"], "levels": {crit["id"]: crit["levels"][0]["id"]}}
w.bank_store.banks = [{"name": "ESP", "phrases": [visor.clean_phrase({"plano": "Arcos"})]}]
w.bank_store._done()
w.refresh_folders()
a.encender()

b.abrir()
b.w.chk_recursive.setChecked(True)
b.encender("uno_", "dos_")
llevar(a, b)
assert b.sincronizar() > 20
assert b.nota(ANA0) == {"grade": 8.0, "comment": "Buen peso.\nCuida los arcos."}
assert b.nota(LUIS) == {"grade": 0.0} and b.nota(PEDRO, "dos_")["grade"] == 6.5
assert b.w.edits[b.ruta(ANA1)]["rot"] == 90 and len(b.w.edits[b.ruta(ANA1)]["draw"]) == 1
assert set(b.w.folders) == {b.ruta("CLASS/PINBALL"), b.ruta("GRUPOS/LAYOUT", "dos_")}
assert b.w.folder_comments == {b.ruta("CLASS/PINBALL/Ana García"): "Gran trimestre"}
assert b.w.folder_grades == {b.ruta("CLASS/PINBALL/Ana García"): 9.0}
assert b.ruta("CLASS/PINBALL/Luis") in b.w.folders_done and b.ruta(MARTA) in b.w.removed
assert b.w.video_reviews[b.ruta("CLASS/PINBALL/Luis/v.mp4")][0]["comment"] == "aquí"
assert visor.time_total(b.w.times[b.ruta(ANA0)]) == 330
assert b.w.virtual_folders[0]["name"] == "Animación" and \
    b.w.virtual_folders[0]["items"][0]["items"] == [b.ruta("CLASS/PINBALL")]
assert visor.find_cat(b.w.categories, "Buenos")["images"] == [b.ruta(LUIS)]
assert visor.locate_cat(b.w.categories, "Buenos")[0] is b.w.categories[0]["children"]
assert b.w.rubric_store.rubrics == [rub] and b.w.rubric_marks[b.ruta(ANA0)]["rubric"] == rub["id"]
assert [x["name"] for x in b.w.bank_store.banks if x["phrases"]] == ["ESP"]
assert not any(str(a.casa) in json.dumps(x) for x in (b.w.notes, b.w.folders, b.w.times))
llevar(b, a)
a.sincronizar()
iguales(a, b)
print("   notas, dibujos, rubricas, frases, tiempos, carpetas y categorias: OK")

# ------------------------------------------------------------------ 2
print("2. CADA CENTRO EN SU NUBE, Y SIN MAREAR A ONEDRIVE")


def texto(e, k):
    return gzip.decompress((e.nube[k] / visor.SYNC_DIR / (
        e.w.sync.device + visor.SYNC_EXT)).read_bytes()).decode("utf-8")


for e in (a, b):
    assert "Pedro" not in texto(e, "uno_") and "LAYOUT" not in texto(e, "uno_")
    assert "Ana" not in texto(e, "dos_") and "PINBALL" not in texto(e, "dos_")
    assert str(TMP) not in texto(e, "uno_") + texto(e, "dos_"), "hay rutas de un ordenador"


def marcas():
    return [f.stat().st_mtime_ns for e in (a, b) for r in e.nube.values()
            for f in (r / visor.SYNC_DIR).glob("*")]


vuelta(a, b)
quietas = marcas()
for e in (a, b, a, b):
    e.w.sync.dirty = True
    assert e.sincronizar() == 0
assert marcas() == quietas, "sin cambios no se vuelve a subir nada"
print("   nada de una nube en la otra; sin cambios no se escribe: OK")

# ------------------------------------------------------------------ 3
print("3. LOS DOS A LA VEZ")
a.pon(ANA0, comment="Comentario desde A")
b.pon(ANA0, grade=9.5)
b.w.video_reviews[b.ruta("CLASS/PINBALL/Luis/v.mp4")] = [fotograma(80, "aquí"), fotograma(400, "B")]
a.w.video_reviews[a.ruta("CLASS/PINBALL/Luis/v.mp4")] = [fotograma(80, "aquí"), fotograma(200, "A")]
vuelta(a, b)
iguales(a, b)
assert a.nota(ANA0) == {"grade": 9.5, "comment": "Comentario desde A"}
assert [x["ms"] for x in a.w.video_reviews[a.ruta("CLASS/PINBALL/Luis/v.mp4")]] == [80, 200, 400]
assert not a.w.sync.replaced(), "no se ha perdido nada"
print("   la nota en uno y el comentario en otro: se quedan los dos: OK")
a.pon(LUIS, grade=5.0)
a.sincronizar()
time.sleep(0.01)
b.pon(LUIS, grade=7.0)
b.sincronizar()
vuelta(a, b)
iguales(a, b)
assert a.nota(LUIS)["grade"] == b.nota(LUIS)["grade"] == 7.0, "gana la mas reciente"
for e in (a, b):
    assert [(r["key"][0], r["value"]) for r in e.w.sync.replaced()] == [("grade", 5.0)]
print("   la misma nota en los dos: gana la ultima y la otra se guarda en ambos: OK")
a.usar()
assert a.w.sync.put_back(a.w.sync.replaced()[0]) and a.nota(LUIS)["grade"] == 5.0
vuelta(a, b)
assert b.nota(LUIS)["grade"] == 5.0
a.usar()
a.w.undo()
assert a.nota(LUIS)["grade"] == 7.0
vuelta(a, b)
assert b.nota(LUIS)["grade"] == 7.0
print("   recuperar la otra, y deshacerlo, tambien viaja: OK")

# ------------------------------------------------------------------ 4
print("4. BORRAR")
a.pon(ANA0, comment=None)
vuelta(a, b)
assert b.nota(ANA0) == {"grade": 9.5}
a.pon(ANA0, grade=None)
b.pon(ANA0, grade=9.0)                          # B no ha visto el borrado
vuelta(a, b)
iguales(a, b)
assert a.nota(ANA0) == {"grade": 9.0}, "un borrado no gana a un cambio que no vio"
print("   lo borrado se borra en el otro, salvo que alli haya cambiado: OK")

# ------------------------------------------------------------------ 5
print("5. DESHACER NO SE LLEVA LO DEL OTRO")
a.pon(LUIS, comment="mio, y lo voy a deshacer")
b.pon(MARTA, grade=4.0, comment="esto es de B")
b.w.folder_comments[b.ruta("CLASS/PINBALL/Marta")] = "general de B"
vuelta(a, b)
assert a.nota(MARTA)["grade"] == 4.0
a.usar()
a.w.undo()
assert "comment" not in a.nota(LUIS)
assert a.nota(MARTA) == {"grade": 4.0, "comment": "esto es de B"}, a.nota(MARTA)
assert a.w.folder_comments[a.ruta("CLASS/PINBALL/Marta")] == "general de B"
vuelta(a, b)
iguales(a, b)
assert b.nota(MARTA)["grade"] == 4.0 and "comment" not in b.nota(LUIS)
a.usar()
a.w.redo()
assert a.nota(LUIS)["comment"].startswith("mio") and a.nota(MARTA)["grade"] == 4.0
a.w.undo()
print("   Ctrl+Z y Ctrl+Y solo tocan lo de aqui: OK")

# ------------------------------------------------------------------ 6
print("6. UNA COPIA VIEJA O UNA BIBLIOTECA DANADA NO BORRAN NADA")
vuelta(a, b)
buena = foto(b)
a.cerrar()
vieja = (a.datos / "biblioteca.json").read_bytes()
a.abrir()
a.pon(ANA1, grade=10.0, comment="posterior a la copia")
vuelta(a, b)
a.cerrar()
llevar(a, b)
b.sincronizar()
buena = foto(b)
(a.datos / "biblioteca.json").write_bytes(vieja)
a.abrir()
assert a.nota(ANA1) is None
vuelta(a, b)
assert a.nota(ANA1) == b.nota(ANA1) == {"grade": 10.0, "comment": "posterior a la copia"}
assert foto(b) == buena
print("   copia de otro dia restaurada: se pone al dia: OK")
a.cerrar()
(a.datos / "biblioteca.json").write_text("{esto no es", encoding="utf-8")
a.abrir()
assert not a.w.notes
vuelta(a, b)
assert foto(b) == buena and a.nota(ANA1)["grade"] == 10.0
iguales(a, b)
print("   biblioteca danada: se recupera entera: OK")
a.cerrar()
(a.datos / "sincro.estado").write_bytes(b"roto")
a.abrir()
vuelta(a, b)
iguales(a, b)
assert foto(b) == buena
# un corte justo despues de meter lo de B: la biblioteca guardada, el estado no
b.pon(ANA1, grade=3.0)
b.sincronizar()
llevar(b, a)
a.usar()
guarda, a.w.sync._save_state = a.w.sync._save_state, lambda: (_ for _ in ()).throw(OSError("corte"))
a.sincronizar()
assert "corte" in a.w.sync.problem
a.w._closing = True
a.w.sync.timer.stop()
a.w = None
a.abrir()
vuelta(a, b)
iguales(a, b)
assert a.nota(ANA1)["grade"] == 3.0
print("   estado roto y corte a medias: OK")

# ------------------------------------------------------------------ 7
print("7. ARCHIVOS DE LA NUBE A MEDIO BAJAR, DE OTRA VERSION O CON BASURA")
b.pon(LUIS, comment="llega cuando baje entero")
b.sincronizar()
llevar(b, a)
suyo = a.nube["uno_"] / visor.SYNC_DIR / (b.w.sync.device + visor.SYNC_EXT)
entero = suyo.read_bytes()
suyo.write_bytes(entero[:len(entero) // 2])
antes = foto(a)
assert a.sincronizar() == 0 and "Could not read" in a.w.sync.problem and foto(a) == antes
d = visor.json.loads(gzip.decompress(entero))
visor.write_gz(suyo, dict(d, format=99))
assert a.sincronizar() == 0 and "newer" in a.w.sync.problem and foto(a) == antes
malas = [["grade", "../../fuera.png", "", {"z": 9}, 5], ["grade", "/etc/x", "", {"z": 9}, 5],
         ["grade", LUIS, "", {"z": 9 ** 15}, "diez"], ["nada", LUIS, "", {"z": 1}, 1], ["corta"], 7]
visor.write_gz(suyo, dict(d, entries=d["entries"] + malas))
a.sincronizar()
assert a.nota(LUIS)["comment"] == "llega cuando baje entero" and a.nota(LUIS)["grade"] == 7.0
assert not any("fuera" in p or "etc" in p for p in a.w.notes)
suyo.write_bytes(entero)
print("   se espera, se avisa y no entra nada raro: OK")

# ------------------------------------------------------------------ 8
print("8. EN SEGUNDO PLANO, SIN MOLESTAR, Y AL CERRAR")
visor.SYNC_IDLE_S, visor.SYNC_LOOK_S = 0, 0.05


def espera(cond, s=8):
    fin = time.time() + s
    while not cond() and time.time() < fin:
        app.processEvents()
        time.sleep(0.01)
    return cond()


c, d2 = Equipo(0, "dos"), Equipo(1, "dos")
c.abrir()
c.w.chk_recursive.setChecked(True)
c.w.add_folders([c.ruta("CLASS/PINBALL")])
c.pon(ANA0, grade=6.0)
c.encender("uno_")
d2.abrir()
d2.w.chk_recursive.setChecked(True)
d2.encender("uno_")
llevar(c, d2)
d2.w.sync.timer.setInterval(20)
d2.w._activity._ultimo = time.time() + 1         # tecleando: espera
d2.w.sync.start()
assert espera(lambda: d2.w.sync._inbox) and d2.nota(ANA0) is None
assert espera(lambda: d2.nota(ANA0) == {"grade": 6.0}), "llega solo cuando paras"
d2.w.sync.timer.stop()
d2.pon(ANA0, comment="justo antes de cerrar")
d2.cerrar()
llevar(d2, c)
c.sincronizar()
assert c.nota(ANA0) == {"grade": 6.0, "comment": "justo antes de cerrar"}
print("   entra solo, espera si tecleas y al cerrar queda subido: OK")

# ------------------------------------------------------------------ 9
print("9. LOS DOS TENIAN YA SUS NOTAS")
e1, e2 = Equipo(0, "tres"), Equipo(1, "tres")
ahora = int(time.time())
for e, nota, cuando in ((e1, 5.0, ahora - 90000), (e2, 8.0, ahora - 500)):
    e.abrir()
    e.w.chk_recursive.setChecked(True)
    e.w.add_folders([e.ruta("CLASS/PINBALL")])
    e.pon(ANA0, grade=nota)
    e.w.times[e.ruta(ANA0)] = [[cuando, 60]]
    e.w.bank_store.banks = [{"name": "ESP", "phrases": [
        visor.clean_phrase({"plano": "común"}), visor.clean_phrase({"plano": "de %s" % e.nombre})]}]
e1.pon(LUIS, grade=4.0)
e2.pon(MARTA, grade=9.0)
e1.encender("uno_")
e2.encender("uno_")
vuelta(e1, e2)
iguales(e1, e2)
assert e1.nota(ANA0)["grade"] == 8.0, "vale la que se corrigio despues"
assert e1.nota(LUIS)["grade"] == 4.0 and e1.nota(MARTA)["grade"] == 9.0
assert [r["value"] for r in e1.w.sync.replaced()] == [5.0]
assert sorted(f["plano"] for f in e2.w.bank_store.banks[0]["phrases"]) == \
    ["común", "de Equipo 0", "de Equipo 1"]
assert len(e1.w.times[e1.ruta(ANA0)]) == 2, "el tiempo de los dos se suma"
print("   se juntan sin perder nada: OK")
# la carpeta del programa, copiada tal cual a otro ordenador
for f in ("sincro.json", "sincro.estado", "biblioteca.json"):
    shutil.copy2(e1.datos / f, TMP / "tres" / f)
visor.STATE_FILE = TMP / "tres" / "biblioteca.json"
otra = visor.MainWindow()
assert otra.sync.device != e1.w.sync.device and not otra.sync.spaces
otra.sync.enabled = False
otra.close()
print("   copiar el programa a otro equipo no suplanta al primero: OK")

# ------------------------------------------------------------------ 10
print("10. LAS TILDES DE UN MAC EN WINDOWS")
nfd = unicodedata.normalize("NFD", "Ana García")
f1, f2 = Equipo(0, "cuatro"), Equipo(1, "cuatro")
mac, existe = visor.MAC, os.path.exists


def estricto(p):
    """El disco del Mac da por iguales las dos formas; el de Windows, no."""
    p = os.path.normpath(str(p))
    return existe(p) and (p.isascii() or p == os.path.dirname(p) or (
        os.path.basename(p) in os.listdir(os.path.dirname(p)) and estricto(os.path.dirname(p))))


f1.abrir()
f1.pon(ANA0, grade=7.0)
f1.encender("uno_")
clase2 = f2.nube["uno_"] / "CLASS" / "PINBALL"
os.rename(clase2 / "Ana García", clase2 / "x")
os.rename(clase2 / "x", clase2 / nfd)
assert nfd in os.listdir(clase2)
if mac:
    visor.MAC, os.path.exists = False, estricto
try:
    f2.abrir()
    f2.encender("uno_")
    llevar(f1, f2)
    f2.sincronizar()
    en_disco = os.path.normpath(str(clase2 / nfd / "e0.png"))
    assert f2.w.notes == {en_disco: {"grade": 7.0}}, list(f2.w.notes)
    # la nota llega antes que la entrega: se queda esperando y luego la encuentra
    f1.pon("CLASS/PINBALL/Iván/e0.png", grade=5.0)
    f1.sincronizar()
    llevar(f1, f2)
    f2.sincronizar()
    ivan = clase2 / unicodedata.normalize("NFD", "Iván")
    ivan.mkdir()
    shutil.copy2(clase2 / "Luis" / "e0.png", ivan / "e0.png")
    f2.sincronizar()
    ivan = os.path.normpath(str(ivan / "e0.png"))
    assert f2.w.notes.get(ivan) == {"grade": 5.0} and len(f2.w.notes) == 2, list(f2.w.notes)
    # y lo que se cambia alli vuelve con su nombre de aqui
    f2.w.notes[ivan] = {"grade": 6.0}
    f2.sincronizar()
finally:
    visor.MAC, os.path.exists = mac, existe
llevar(f2, f1)
f1.sincronizar()
assert f1.nota("CLASS/PINBALL/Iván/e0.png") == {"grade": 6.0} and len(f1.w.notes) == 2
f1.cerrar()
f2.cerrar()
print("   la nota encuentra su carpeta, aunque llegue antes que ella: OK")

# ------------------------------------------------------------------ 11
print("11. EL DIALOGO")
e1.usar()
dlg = visor.SyncDialog(e1.w)
assert dlg.old.topLevelItemCount() == 1 and "Ana" in dlg.old.topLevelItem(0).text(1)
assert str(e1.nube["uno_"]) in [os.path.normpath(x) for x in dlg.ticked()]
assert "Equipo 1" in dlg.lbl.text()
e1.w.set_blind(True)
dlg.refresh()
assert "Ana" not in dlg.old.topLevelItem(0).text(1), "a ciegas no se dicen nombres"
e1.w.set_blind(False)
dlg.chk.setChecked(False)
assert dlg.apply() and not e1.w.sync.enabled and not e1.w.sync.timer.isActive()
e1.pon(LUIS, grade=1.0)
assert e1.sincronizar() == 0
dlg.chk.setChecked(True)
assert dlg.apply() and e1.w.sync.enabled
e1.w.sync.timer.stop()
vuelta(e1, e2)
assert e2.nota(LUIS)["grade"] == 1.0, "lo hecho con ella apagada llega al encenderla"
dlg.close()
print("   encender, apagar y ver lo reemplazado: OK")

# ------------------------------------------------------------------ 12
print("12. AL AZAR: 150 CAMBIOS CON LA NUBE A SU AIRE")
azar = random.Random(7)
todos = [e1, e2]
rels = [ANA0, ANA1, LUIS, MARTA]
for paso in range(150):
    e = azar.choice(todos)
    e.usar()
    que = azar.randrange(9)
    rel = azar.choice(rels)
    if que == 0:
        e.pon(rel, grade=float(azar.randrange(11)))
    elif que == 1:
        e.pon(rel, comment="c%d" % paso)
    elif que == 2:
        e.pon(rel, grade=None)
    elif que == 3 and e.w._undo:
        e.w.undo()
    elif que == 4 and e.w._redo:
        e.w.redo()
    elif que == 5:
        e.w.push_undo("x")
        e.w.folder_comments[os.path.dirname(e.ruta(rel))] = "g%d" % paso
    elif que == 6:
        e.w.set_video_reviews(e.ruta("CLASS/PINBALL/Luis/v.mp4"), [
            fotograma(ms, "f%d" % paso) for ms in azar.sample(range(0, 400, 40), 3)], "x")
    elif que == 7:
        e.sincronizar()
    else:
        llevar(*azar.sample(todos, 2))
vuelta(e1, e2, 3)
iguales(e1, e2)
print("   los dos acaban iguales: OK")

for e, antes in ((a, antes_a), (b, antes_b)):
    assert huella(e) == antes, "se ha tocado una entrega"
for e in (a, b, c, e1, e2):
    e.cerrar()
assert not list(TMP.rglob("errores.log"))
print("\nSINCRONIZAR OK")
