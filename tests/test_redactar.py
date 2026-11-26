# -*- coding: utf-8 -*-
"""Boton de redactar el comentario (dictado -> formal) con Claude, contra un
`claude` falso.

Nunca se llama a Claude de verdad: redaccion.json apunta (claude_path) a un
programa de pruebas que apunta lo que recibe y contesta lo que se le pida.
"""
import json
import os
import shutil
import stat
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "redactar"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QImage

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.REWRITE_FILE = TMP / "redaccion.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"

# --- el claude de mentira ------------------------------------------------------
MODO = TMP / "modo.json"            # que contesta: {"salida", "error", "codigo", "espera"}
LLAMADAS = TMP / "llamadas.jsonl"   # una linea por llamada: argumentos y entrada
FALSO = TMP / ("claude_falso.py" if sys.platform.startswith("win") else "claude")
FALSO.write_text("""#!%s
import json, sys, time
modo = json.load(open(%r, encoding="utf-8"))
entrada = sys.stdin.buffer.read().decode("utf-8")
with open(%r, "a", encoding="utf-8") as f:
    f.write(json.dumps({"args": sys.argv[1:], "entrada": entrada}) + "\\n")
time.sleep(modo.get("espera", 0))
sys.stdout.buffer.write(modo.get("salida", "").encode("utf-8"))
sys.stderr.buffer.write(modo.get("error", "").encode("utf-8"))
sys.exit(modo.get("codigo", 0))
""" % (sys.executable, str(MODO), str(LLAMADAS)), encoding="utf-8")
FALSO.chmod(FALSO.stat().st_mode | stat.S_IEXEC)
if sys.platform.startswith("win"):            # en Windows, un .cmd que lo lanza
    lanzador = TMP / "claude.cmd"
    lanzador.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, FALSO), encoding="utf-8")
    FALSO = lanzador


def modo(**k):
    MODO.write_text(json.dumps(dict({"salida": "", "error": "", "codigo": 0,
                                     "espera": 0}, **k)), encoding="utf-8")


def llamadas():
    if not LLAMADAS.exists():
        return []
    return [json.loads(l) for l in LLAMADAS.read_text(encoding="utf-8").splitlines() if l]


def ajustes():
    return json.loads(visor.REWRITE_FILE.read_text(encoding="utf-8"))


def espera(cond, ms=15000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.005)
    return cond()


print("0. LAS PIEZAS SUELTAS")
assert visor.clean_rewrite("  Texto formal.  ") == "Texto formal."
assert visor.clean_rewrite("```\nTexto formal.\n```") == "Texto formal."
assert visor.clean_rewrite("```text\nUno.\n\nDos.\n```") == "Uno.\n\nDos."
assert visor.clean_rewrite("<comentario_redactado>\nHola.\n</comentario_redactado>") == "Hola."
assert visor.clean_rewrite("“Hola.”") == "Hola."
assert visor.clean_rewrite('Dijo "hola" y ya.') == 'Dijo "hola" y ya.'
pr = visor.rewrite_prompt("eh bueno el fondo no", "INSTR",
                          [{"plano": "Fondo", "texto": "El fondo  necesita\nmás trabajo."},
                           {"plano": "", "texto": ""}], "Dibujo I", "Estimado alumno: ...")
assert "<instrucciones>\nINSTR\n</instrucciones>" in pr, pr
assert '<tabla_de_comentarios nombre="Dibujo I">\n- Fondo: El fondo necesita más trabajo.\n' \
    '</tabla_de_comentarios>' in pr, pr
assert "<ejemplo_de_estilo>\nEstimado alumno: ...\n</ejemplo_de_estilo>" in pr
assert pr.index("<comentario_dictado>\neh bueno el fondo no\n</comentario_dictado>") \
    > pr.index("<ejemplo_de_estilo>")
sin = visor.rewrite_prompt("hola", "INSTR")
assert "tabla" not in sin and "ejemplo" not in sin, sin
orden, args = visor.claude_command("/x/claude", "sonnet")
assert orden == "/x/claude" and args[:1] == ["-p"]
for bandera in ("--tools", "--strict-mcp-config", "--no-session-persistence"):
    assert bandera in args, args
assert args[args.index("--tools") + 1] == "" and args[args.index("--model") + 1] == "sonnet"
assert "--bare" not in args, "--bare no lee el Llavero: se perderia la sesion de Claude"
assert visor.rewrite_model({}) == "sonnet" and visor.rewrite_model({"model": "x"}) == "sonnet"
assert visor.rewrite_model({"model": "opus"}) == "opus"
assert visor.rewrite_instructions({}) == visor.REWRITE_DEFAULT_INSTRUCTIONS
assert visor.rewrite_instructions({"instructions": "  "}) == visor.REWRITE_DEFAULT_INSTRUCTIONS
print("   limpieza de la respuesta, mensaje con sus etiquetas y orden sin --bare")

carpeta = TMP / "entregas"
carpeta.mkdir()
for i, color in enumerate(("#c0392b", "#2980b9")):
    im = QImage(120, 90, QImage.Format.Format_RGB32)
    im.fill(QColor(color))
    assert im.save(str(carpeta / ("alumno%d.png" % i)))
p0, p1 = (visor.canon_path(str(carpeta / ("alumno%d.png" % i))) for i in range(2))

w = visor.MainWindow()
w.resize(1300, 850)
w.show()
app.processEvents()
w.add_folders([str(carpeta)])
app.processEvents()
ed = w.note_editor
w.bank_store.banks = [{"name": "Lamina 3", "phrases": [
    {"plano": "Encaje", "texto": "El encaje de las figuras es correcto.", "tag": "",
     "col": 1, "color": "white"}]}]
w.bank_store.current = 0

AVISOS = []
ed._warn = AVISOS.append
ed._ask_rewrite_notice = lambda: True
visor.save_rewrite_settings({"claude_path": str(FALSO)})
modo(salida="El encaje es correcto, pero el fondo necesita más trabajo.\n")


def redacta():
    n = len(llamadas())
    ed.b_rewrite.click()
    assert espera(lambda: ed._rewriting is None), "la redaccion no termino"
    return len(llamadas()) - n


print("\n1. EL BOTON SIGUE AL ARCHIVO Y AL TEXTO")
assert not ed.b_rewrite.isEnabled(), "sin archivo deberia estar apagado"
w.view.setCurrentIndex(w.model.index(0))
app.processEvents()
assert ed.path == p0 and not ed.b_rewrite.isEnabled(), "sin texto deberia estar apagado"
ed.txt.setPlainText("  ")
assert not ed.b_rewrite.isEnabled()
DICTADO = "bueno pues el encaje esta bien pero el fondo eh se te ha ido"
ed.txt.setPlainText(DICTADO)
assert ed.b_rewrite.isEnabled() and ed.b_rewrite.text().strip() == "Rewrite formally"
print("   apagado sin archivo ni texto, encendido con las dos cosas")

print("\n2. REDACTA TODO EL COMENTARIO")
assert redacta() == 1
assert ed.txt.toPlainText() == "El encaje es correcto, pero el fondo necesita más trabajo.", \
    ed.txt.toPlainText()
q = llamadas()[-1]
assert "<comentario_dictado>\n%s\n</comentario_dictado>" % DICTADO in q["entrada"], q
assert visor.REWRITE_DEFAULT_INSTRUCTIONS.strip() in q["entrada"]
assert "- Encaje: El encaje de las figuras es correcto." in q["entrada"], q["entrada"]
assert 'nombre="Lamina 3"' in q["entrada"]
assert DICTADO not in " ".join(q["args"]), "el texto no debe ir en la linea de ordenes"
assert q["args"][q["args"].index("--model") + 1] == "sonnet"
assert ajustes().get("notice_accepted") is True
ed.commit()
assert w.notes[p0]["comment"].startswith("El encaje es correcto")
assert ed.b_rewrite.isEnabled() and ed.b_rewrite.text().strip() == "Rewrite formally"
print("   texto por la entrada, con instrucciones y banco; sustituido y guardado")

print("\n3. CTRL+Z DEVUELVE LO DICTADO")
ed.txt.undo()
assert ed.txt.toPlainText() == DICTADO, ed.txt.toPlainText()
ed.commit()
assert w.notes[p0]["comment"] == DICTADO
print("   el dictado vuelve a la caja y a la biblioteca")

print("\n4. SOLO LA SELECCION")
ed.txt.setPlainText("Primera parte. eh la segunda")
c = ed.txt.textCursor()
c.setPosition(15)
c.setPosition(len("Primera parte. eh la segunda"), c.MoveMode.KeepAnchor)
ed.txt.setTextCursor(c)
modo(salida="La segunda.")
assert redacta() == 1
assert "<comentario_dictado>\neh la segunda\n</comentario_dictado>" in llamadas()[-1]["entrada"]
assert ed.txt.toPlainText() == "Primera parte. La segunda.", ed.txt.toPlainText()
print("   se envia y se sustituye solo lo seleccionado")

print("\n5. PREFERENCIAS: EJEMPLO, INSTRUCCIONES, MODELO Y BANCO")
ed._rewrite_settings_dialog = lambda a: {"instructions": "Hazlo breve.",
                                         "example": "Estimada Ana: buen trabajo.",
                                         "use_bank": False, "model": "opus"}
ed.rewrite_settings()
a = ajustes()
assert a["claude_path"] == str(FALSO) and a["notice_accepted"], "lo demas se conserva"
modo(salida="Breve.")
ed.txt.setPlainText("algo dictado")
assert redacta() == 1
q = llamadas()[-1]
assert "<instrucciones>\nHazlo breve.\n</instrucciones>" in q["entrada"]
assert "<ejemplo_de_estilo>\nEstimada Ana: buen trabajo.\n</ejemplo_de_estilo>" in q["entrada"]
assert "tabla_de_comentarios" not in q["entrada"], "sin banco si se desmarca"
assert q["args"][q["args"].index("--model") + 1] == "opus"
d = visor.RewriteSettingsDialog({}, "Lamina 3", ed)
assert d.values() == {"instructions": "", "example": "", "use_bank": True, "model": "sonnet"}
d.txt_instr.setPlainText("Otra cosa")
assert d.values()["instructions"] == "Otra cosa"
d.deleteLater()
print("   se mandan las que elijas, y el dialogo da las de fabrica sin tocarlo")

print("\n6. LO ESCRITO MIENTRAS ESPERA NO SE PISA")
modo(salida="Formal.", espera=0.6)
ed.txt.setPlainText("version uno")
ed.b_rewrite.click()
assert ed._rewriting is not None and not ed.b_rewrite.isEnabled()
assert ed.b_rewrite.text().strip() == "Rewriting…"
ed.txt.setPlainText("version uno y mas")
assert espera(lambda: ed._rewriting is None)
assert ed.txt.toPlainText() == "version uno y mas", ed.txt.toPlainText()
ed.txt.setPlainText("otra vez")
ed.b_rewrite.click()
ed.set_path(p1)                             # cambia de archivo a mitad de espera
assert espera(lambda: ed._rewriting is None)
ed.set_path(p0)
assert ed.txt.toPlainText() != "Formal." and w.notes.get(p1, {}).get("comment") != "Formal."
print("   si el texto o el archivo cambian, se descarta lo redactado")

print("\n7. ERRORES")
modo(error="Invalid API key · Please run /login\n", codigo=1)
ed.txt.setPlainText("texto de prueba")
AVISOS.clear()
assert redacta() == 1
assert len(AVISOS) == 1 and "sign in" in AVISOS[0], AVISOS
assert ed.txt.toPlainText() == "texto de prueba" and ed.b_rewrite.isEnabled()
modo(salida="", codigo=0)
AVISOS.clear()
assert redacta() == 1
assert len(AVISOS) == 1 and ed.txt.toPlainText() == "texto de prueba", AVISOS
buscar = visor.find_claude
visor.find_claude = lambda: None
AVISOS.clear()
n = len(llamadas())
ed.b_rewrite.click()
assert espera(lambda: ed._rewriting is None)
assert len(llamadas()) == n and len(AVISOS) == 1 and "not installed" in AVISOS[0], AVISOS
visor.find_claude = buscar
viejo = visor.REWRITE_TIMEOUT_MS
visor.REWRITE_TIMEOUT_MS = 300
modo(salida="tarde", espera=5)
AVISOS.clear()
inicio = time.time()
ed.b_rewrite.click()
assert espera(lambda: ed._rewriting is None)
assert time.time() - inicio < 4, "deberia cortar al pasarse de tiempo"
assert len(AVISOS) == 1 and "did not answer" in AVISOS[0], AVISOS
assert ed.txt.toPlainText() == "texto de prueba"
visor.REWRITE_TIMEOUT_MS = viejo
print("   sin sesion, sin respuesta, sin claude o tarde: avisa y no toca el texto")

print("\n8. EL AVISO DE PRIVACIDAD")
a = ajustes()
a.pop("notice_accepted")
visor.save_rewrite_settings(a)
ed._ask_rewrite_notice = lambda: False
modo(salida="no deberia llegar")
n = len(llamadas())
ed.b_rewrite.click()
app.processEvents()
assert len(llamadas()) == n and ed._rewriting is None and "notice_accepted" not in ajustes()
print("   si dices que no, no sale nada")

print("\n9. LA AYUDA")
html = visor.help_html()
assert '<a name="rewrite"></a>' in html and "Rewrite formally" in html
w.show_help("rewrite")
app.processEvents()
assert w._help.isVisible() and w._help.texto.verticalScrollBar().value() > 0, \
    "deberia abrir la guia por la seccion de redactar"
w._help.close()
print("   seccion propia, y 'How it works' abre la guia por ella")

w.close()
print("\nTODO OK")
