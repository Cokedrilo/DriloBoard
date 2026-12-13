# -*- coding: utf-8 -*-
"""Pruebas del Bloque 2:
1. Arranque ligero de `driloboard.py --mcp` (subproceso y wrapper runpy sin PySide6 ni numpy).
2. ClaudeRewriter 100 % asincrono (sin waitForStarted bloqueante): exito, error, cancelacion y timeout.
3. DeepL Free vs Pro (deepl_url) y selector de idiomas destino/origen (incl. auto-detect).
4. Perfiles de estilo por banco de frases en Rewrite with Claude (redaccion.json y dialogo).
"""
import inspect
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
SCRIPT = APP / "driloboard.py"
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "ia_y_mcp_rapido"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)


# =========================================================================== #
# 1. ARRANQUE LIGERO DE `--mcp` SIN CARGAR PySide6 NI numpy
# =========================================================================== #
print("1. ARRANQUE LIGERO DE driloboard.py --mcp")

mensajes_mcp = "\n".join([
    json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "test-rapido", "version": "1"}}}),
    json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
    json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
    json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
]) + "\n"

# 1a. Subproceso directo `python driloboard.py --mcp`
t0 = time.monotonic()
res = subprocess.run(
    [sys.executable, str(SCRIPT), "--mcp"],
    input=mensajes_mcp.encode("utf-8"),
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    timeout=15,
    check=False,
)
dt = time.monotonic() - t0
assert res.returncode == 0, (res.returncode, res.stderr.decode("utf-8", "replace"))
lineas = [json.loads(l) for l in res.stdout.decode("utf-8").splitlines() if l.strip()]
assert len(lineas) == 3, lineas
assert lineas[0]["id"] == 1 and lineas[0]["result"]["serverInfo"]["name"] == "driloboard"
assert lineas[0]["result"]["protocolVersion"] == "2025-06-18"
assert lineas[1]["id"] == 2 and lineas[1]["result"] == {}
assert lineas[2]["id"] == 3 and len(lineas[2]["result"]["tools"]) >= 30
print("   subproceso directo: initialize, ping y tools/list (%d herramientas) en %.3fs"
      % (len(lineas[2]["result"]["tools"]), dt))

# 1b. Wrapper runpy en subproceso limpio verificando que ni PySide6 ni numpy entran en sys.modules
informe_modulos = TMP / "mcp_modules.json"
wrapper = TMP / "run_mcp_wrapper.py"
wrapper.write_text(
    "import json, runpy, sys\n"
    "sys.argv = [%r, '--mcp']\n"
    "codigo = None\n"
    "try:\n"
    "    runpy.run_path(%r, run_name='__main__')\n"
    "except SystemExit as e:\n"
    "    codigo = e.code\n"
    "cargados = sorted(m for m in sys.modules if m == 'PySide6' or m.startswith('PySide6.') "
    "or m == 'numpy' or m.startswith('numpy.'))\n"
    "open(%r, 'w', encoding='utf-8').write(json.dumps({'codigo': codigo, 'cargados': cargados}))\n"
    % (str(SCRIPT), str(SCRIPT), str(informe_modulos)),
    encoding="utf-8",
)
res_wrap = subprocess.run(
    [sys.executable, str(wrapper)],
    input=mensajes_mcp.encode("utf-8"),
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    timeout=15,
    check=False,
)
assert res_wrap.returncode == 0, (res_wrap.returncode, res_wrap.stderr.decode("utf-8", "replace"))
info = json.loads(informe_modulos.read_text(encoding="utf-8"))
assert info["codigo"] == 0, info
assert info["cargados"] == [], "No deben cargarse PySide6 ni numpy en --mcp: %s" % info["cargados"]
lineas_wrap = [json.loads(l) for l in res_wrap.stdout.decode("utf-8").splitlines() if l.strip()]
assert len(lineas_wrap) == 3 and lineas_wrap[2]["id"] == 3
print("   wrapper runpy: exit 0 y 0 modulos de PySide6/numpy en sys.modules")


# =========================================================================== #
# A partir de aqui cargamos Qt y el modulo driloboard completo
# =========================================================================== #
sys.path.insert(0, str(APP))
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
import driloboard as visor

visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"
visor.TRANSLATE_FILE = TMP / "traduccion.json"
visor.REWRITE_FILE = TMP / "redaccion.json"
visor.BANK_FILE = TMP / "frases_de_pruebas.json"


def espera(cond, ms=10000):
    limite = time.time() + ms / 1000
    while not cond() and time.time() < limite:
        app.processEvents()
        time.sleep(0.005)
    return cond()


# =========================================================================== #
# 2. ClaudeRewriter 100 % ASINCRONO (SIN waitForStarted BLOQUEANTE)
# =========================================================================== #
print("\n2. ClaudeRewriter 100 % ASINCRONO")

fuente_rewrite = inspect.getsource(visor.ClaudeRewriter.rewrite)
assert "waitForStarted" not in fuente_rewrite, "ClaudeRewriter.rewrite no debe bloquear con waitForStarted"

MODO_CLAUDE = TMP / "claude_modo.json"
LLAMADAS_CLAUDE = TMP / "claude_llamadas.jsonl"
FALSO_CLAUDE = TMP / ("claude_falso.py" if sys.platform.startswith("win") else "claude_falso")
FALSO_CLAUDE.write_text("""#!%s
import json, sys, time
modo = json.load(open(%r, encoding="utf-8"))
entrada = sys.stdin.buffer.read().decode("utf-8")
with open(%r, "a", encoding="utf-8") as f:
    f.write(json.dumps({"args": sys.argv[1:], "entrada": entrada}) + "\\n")
espera_s = modo.get("espera", 0)
if espera_s:
    time.sleep(espera_s)
sys.stdout.buffer.write(modo.get("salida", "").encode("utf-8"))
sys.stderr.buffer.write(modo.get("error", "").encode("utf-8"))
sys.exit(modo.get("codigo", 0))
""" % (sys.executable, str(MODO_CLAUDE), str(LLAMADAS_CLAUDE)), encoding="utf-8")
FALSO_CLAUDE.chmod(FALSO_CLAUDE.stat().st_mode | stat.S_IEXEC)
if sys.platform.startswith("win"):
    lanzador = TMP / "claude_falso.cmd"
    lanzador.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, FALSO_CLAUDE), encoding="utf-8")
    FALSO_CLAUDE = lanzador


def set_modo(**k):
    MODO_CLAUDE.write_text(
        json.dumps(dict({"salida": "", "error": "", "codigo": 0, "espera": 0}, **k)),
        encoding="utf-8",
    )


rew = visor.ClaudeRewriter()
ok_res = []
err_res = []
rew.rewritten.connect(ok_res.append)
rew.failed.connect(err_res.append)

# 2a. Exito asincrono: rewrite() vuelve sin bloquear y escribe stdin tras started
set_modo(salida="Comentario pulido y claro.\n", espera=0.05)
t_ini = time.monotonic()
rew.rewrite("PROMPT_DE_PRUEBA_ASYNC_123", "sonnet", programa=str(FALSO_CLAUDE))
t_llamada = time.monotonic() - t_ini
assert rew.busy(), "debe quedar ocupado mientras arranca y corre"
assert t_llamada < 0.5, "rewrite() bloqueo el hilo grafico: %.3fs" % t_llamada
assert espera(lambda: not rew.busy()), "no termino el proceso"
assert ok_res == ["Comentario pulido y claro."] and not err_res, (ok_res, err_res)
registros = [json.loads(l) for l in LLAMADAS_CLAUDE.read_text(encoding="utf-8").splitlines() if l]
assert registros[-1]["entrada"] == "PROMPT_DE_PRUEBA_ASYNC_123", registros[-1]
print("   exito: retorna sin bloquear (%.3fs) y envia stdin al dispararse started" % t_llamada)

# 2b. Error de ejecucion (codigo != 0)
ok_res.clear()
err_res.clear()
set_modo(error="fallo simulado de claude\n", codigo=2)
rew.rewrite("PROMPT_ERR", "sonnet", programa=str(FALSO_CLAUDE))
assert espera(lambda: not rew.busy())
assert not ok_res and len(err_res) == 1 and "fallo simulado" in err_res[0], (ok_res, err_res)

# 2c. Error de arranque (ejecutable inexistente -> FailedToStart)
ok_res.clear()
err_res.clear()
rew.rewrite("PROMPT_NO_EXISTE", "sonnet", programa=str(TMP / "no_existe_binario_claude"))
assert espera(lambda: not rew.busy())
assert not ok_res and len(err_res) == 1 and "Could not start" in err_res[0], (ok_res, err_res)
print("   errores (exit!=0 y FailedToStart): notificados limpiamente sin colgarse")

# 2d. Cancelacion inmediata (antes de terminar) + segunda ejecucion sin senales tardias
ok_res.clear()
err_res.clear()
set_modo(salida="NO DEBE LLEGAR", espera=3.0)
rew.rewrite("PROMPT_CANCEL_1", "sonnet", programa=str(FALSO_CLAUDE))
assert rew.busy()
rew.cancel()
assert not rew.busy()
# Esperamos unos ticks de eventos para comprobar que no llega ninguna senal tardia
for _ in range(20):
    app.processEvents()
    time.sleep(0.01)
assert not ok_res and not err_res, "cancel() no debe emitir senales tardias: %r %r" % (ok_res, err_res)

# Y una nueva peticion inmediatamente despues funciona bien
set_modo(salida="Segunda tras cancelar.")
rew.rewrite("PROMPT_DESPUES_CANCEL", "sonnet", programa=str(FALSO_CLAUDE))
assert espera(lambda: not rew.busy())
assert ok_res == ["Segunda tras cancelar."] and not err_res, (ok_res, err_res)
print("   cancelacion: corta sin fugas ni senales tardias; siguiente peticion limpia")

# 2e. Timeout corto
ok_res.clear()
err_res.clear()
set_modo(salida="TARDE", espera=5.0)
t0 = time.monotonic()
rew.rewrite("PROMPT_TIMEOUT", "sonnet", programa=str(FALSO_CLAUDE), timeout=250)
assert espera(lambda: not rew.busy())
assert time.monotonic() - t0 < 3.5
assert not ok_res and len(err_res) == 1 and "did not answer" in err_res[0], (ok_res, err_res)
print("   timeout: aborta el proceso y avisa")


# =========================================================================== #
# 3. DeepL Free vs Pro Y SELECTOR DE IDIOMAS
# =========================================================================== #
print("\n3. DeepL Pro Y SELECTOR DE IDIOMAS")

assert visor.deepl_url("mi-clave-free:fx") == visor.DEEPL_URL
assert visor.deepl_url("  mi-clave-free:fx  ") == visor.DEEPL_URL
assert visor.deepl_url("mi-clave-pro-sin-sufijo") == visor.DEEPL_PRO_URL
assert visor.deepl_url("") == visor.DEEPL_PRO_URL

PETICIONES = []


class DeepLFalso(BaseHTTPRequestHandler):
    def do_POST(self):
        cuerpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        PETICIONES.append({
            "path": self.path,
            "auth": self.headers.get("Authorization"),
            "cuerpo": cuerpo,
        })
        destino = cuerpo.get("target_lang", "?")
        origen = cuerpo.get("source_lang", "AUTO")
        datos = {"translations": [{"text": "[%s->%s] %s" % (origen, destino, cuerpo["text"][0])}]}
        crudo = json.dumps(datos).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(crudo)))
        self.end_headers()
        self.wfile.write(crudo)

    def log_message(self, *_):
        pass


srv = HTTPServer(("127.0.0.1", 0), DeepLFalso)
threading.Thread(target=srv.serve_forever, daemon=True).start()
puerto = srv.server_address[1]
orig_free, orig_pro = visor.DEEPL_URL, visor.DEEPL_PRO_URL
visor.DEEPL_URL = "http://127.0.0.1:%d/free/translate" % puerto
visor.DEEPL_PRO_URL = "http://127.0.0.1:%d/pro/translate" % puerto

try:
    dl = visor.DeepL()
    recibidos = []
    fallos_dl = []
    dl.translated.connect(recibidos.append)
    dl.failed.connect(lambda msg, cod: fallos_dl.append((msg, cod)))

    # 3a. Llamada retrocompatible de 2 argumentos con clave Free (:fx)
    dl.translate("Hola mundo", "KEY-FREE:fx")
    assert espera(lambda: len(recibidos) == 1), fallos_dl
    assert PETICIONES[-1]["path"] == "/free/translate", PETICIONES[-1]
    assert PETICIONES[-1]["cuerpo"]["source_lang"] == "ES"
    assert PETICIONES[-1]["cuerpo"]["target_lang"] == "EN-US"
    assert recibidos[-1] == "[ES->EN-US] Hola mundo"

    # 3b. Clave Pro + idioma destino FR + origen Auto-detect ("") -> omite source_lang
    dl.translate("Buen ritmo", "KEY-PRO-12345", target_lang="FR", source_lang="")
    assert espera(lambda: len(recibidos) == 2), fallos_dl
    assert PETICIONES[-1]["path"] == "/pro/translate", PETICIONES[-1]
    assert PETICIONES[-1]["auth"] == "DeepL-Auth-Key KEY-PRO-12345"
    assert PETICIONES[-1]["cuerpo"]["target_lang"] == "FR"
    assert "source_lang" not in PETICIONES[-1]["cuerpo"], PETICIONES[-1]["cuerpo"]
    assert recibidos[-1] == "[AUTO->FR] Buen ritmo"

    # 3c. source_lang=None tambien omite source_lang
    dl.translate("Hola", "KEY-PRO-12345", target_lang="DE", source_lang=None)
    assert espera(lambda: len(recibidos) == 3), fallos_dl
    assert "source_lang" not in PETICIONES[-1]["cuerpo"]
    assert PETICIONES[-1]["cuerpo"]["target_lang"] == "DE"
    print("   deepl_url (Free/Pro) y DeepL.translate (target_lang y omision de source_lang) ok")

    # 3d. Menu y botones en NoteEditor (principal + compacto en ImageViewer)
    carpeta = TMP / "entregas"
    carpeta.mkdir()
    im = QImage(80, 60, QImage.Format.Format_RGB32)
    im.fill(QColor("#2980b9"))
    img_path = carpeta / "a0.png"
    assert im.save(str(img_path))

    w = visor.MainWindow()
    w.resize(1200, 800)
    w.show()
    app.processEvents()
    w.add_folders([str(carpeta)])
    app.processEvents()
    w.view.setCurrentIndex(w.model.index(0))
    app.processEvents()

    grande = visor.ImageViewer(w.model.paths(), 0, w)
    grande.show()
    app.processEvents()

    ed = w.note_editor
    compactos = [e for e in w.note_editors if e.compact]
    assert compactos, "se esperaba al menos un editor compacto"
    ed_compacto = compactos[0]

    assert ed.b_translate.text().strip() == "Translate to EN"
    assert ed_compacto.b_translate.text() == ""

    menu = ed._build_translate_menu()
    submenus = {a.text(): a.menu() for a in menu.actions() if a.menu() is not None}
    assert "Target language" in submenus and "Source language" in submenus, submenus

    acc_dest = {a.text(): a for a in submenus["Target language"].actions()}
    acc_orig = {a.text(): a for a in submenus["Source language"].actions()}
    assert acc_dest["English (US)"].isChecked()
    assert acc_orig["Spanish"].isChecked()

    # Cambiar destino a English (UK)
    acc_dest["English (UK)"].trigger()
    assert ed.b_translate.text().strip() == "Translate to EN (UK)", ed.b_translate.text()
    assert ed_compacto.b_translate.text() == ""
    assert "English (UK)" in ed_compacto.b_translate.toolTip()
    assert json.loads(visor.TRANSLATE_FILE.read_text(encoding="utf-8"))["target_lang"] == "EN-GB"

    # Cambiar destino a Spanish
    acc_dest["Spanish"].trigger()
    assert ed.b_translate.text().strip() == "Translate to ES", ed.b_translate.text()

    # Cambiar destino a French y origen a Auto-detect
    acc_dest["French"].trigger()
    acc_orig["Auto-detect"].trigger()
    assert ed.b_translate.text().strip() == "Translate to FR", ed.b_translate.text()
    saved_tr = json.loads(visor.TRANSLATE_FILE.read_text(encoding="utf-8"))
    assert saved_tr["target_lang"] == "FR" and saved_tr["source_lang"] == "", saved_tr

    # Traducir desde el boton con clave Pro -> usa endpoint Pro, target FR y sin source_lang
    ed._ask_notice = lambda: True
    ed._ask_key = lambda: "PRO-CLAVE-UI"
    ed.txt.setPlainText("Muy buena linea.")
    n_antes = len(PETICIONES)
    ed.b_translate.click()
    assert espera(lambda: ed._translating is None), "la traduccion no termino"
    assert len(PETICIONES) == n_antes + 1
    assert PETICIONES[-1]["path"] == "/pro/translate"
    assert PETICIONES[-1]["cuerpo"]["target_lang"] == "FR"
    assert "source_lang" not in PETICIONES[-1]["cuerpo"]
    assert ed.txt.toPlainText() == "[AUTO->FR] Muy buena linea."
    assert ed.b_translate.text().strip() == "Translate to FR"

    # Nuevo NoteEditor hereda la configuracion persistida en traduccion.json
    ed2 = visor.NoteEditor(w, compact=False)
    assert ed2.b_translate.text().strip() == "Translate to FR"
    ed2.deleteLater()
    grande.close()
    app.processEvents()
    print("   menu contextual, etiquetas en todos los editores y persistencia en traduccion.json ok")
finally:
    visor.DEEPL_URL, visor.DEEPL_PRO_URL = orig_free, orig_pro
    srv.shutdown()


# =========================================================================== #
# 4. PERFILES DE ESTILO POR BANCO DE FRASES EN redaccion.json
# =========================================================================== #
print("\n4. PERFILES DE ESTILO POR BANCO EN Rewrite with Claude")

# 4a. Helpers puros rewrite_profile / save_rewrite_profile
base = {"instructions": "Instruccion global.", "example": "Ejemplo global.", "model": "sonnet"}
assert visor.rewrite_profile(base, "Dibujo I") == {
    "instructions": "Instruccion global.",
    "example": "Ejemplo global.",
}

con_a = visor.save_rewrite_profile(base, "Dibujo I", "Solo para Dibujo I.", "Ejemplo Dibujo I.",
                                   per_bank=True)
# El global no se modifica al guardar perfil por banco
assert con_a["instructions"] == "Instruccion global."
assert con_a["example"] == "Ejemplo global."
assert visor.rewrite_profile(con_a, "Dibujo I") == {
    "instructions": "Solo para Dibujo I.",
    "example": "Ejemplo Dibujo I.",
}
assert visor.rewrite_profile(con_a, "Animacion II") == {
    "instructions": "Instruccion global.",
    "example": "Ejemplo global.",
}

con_ab = visor.save_rewrite_profile(con_a, "Animacion II", "Solo para Animacion.", "Ejemplo Anim.",
                                    per_bank=True)
assert visor.rewrite_profile(con_ab, "Dibujo I")["instructions"] == "Solo para Dibujo I."
assert visor.rewrite_profile(con_ab, "Animacion II")["instructions"] == "Solo para Animacion."
assert visor.rewrite_profile(con_ab, "Otro Banco")["instructions"] == "Instruccion global."

# Perfil parcial (solo instructions) hace fallback del example al global
parcial = {"instructions": "Global.", "example": "Ej global.",
           "bank_profiles": {"Parcial": {"instructions": "Solo instr."}}}
assert visor.rewrite_profile(parcial, "Parcial") == {
    "instructions": "Solo instr.",
    "example": "Ej global.",
}

# Desactivar perfil de Dibujo I -> borra solo Dibujo I y conserva Animacion II
sin_a = visor.save_rewrite_profile(con_ab, "Dibujo I", "Instruccion global.", "Ejemplo global.",
                                   per_bank=False)
assert "Dibujo I" not in sin_a.get("bank_profiles", {})
assert "Animacion II" in sin_a.get("bank_profiles", {})
assert visor.rewrite_profile(sin_a, "Dibujo I")["instructions"] == "Instruccion global."

# Borrar el ultimo perfil limpia la clave bank_profiles
sin_ninguno = visor.save_rewrite_profile(sin_a, "Animacion II", "Instruccion global.",
                                         "Ejemplo global.", per_bank=False)
assert "bank_profiles" not in sin_ninguno
print("   helpers rewrite_profile y save_rewrite_profile (aislamiento, fallback y borrado) ok")

# 4b. Flujo completo con RewriteSettingsDialog y NoteEditor
w.bank_store.banks = [
    {"name": "Dibujo I", "phrases": [
        {"plano": "Linea", "texto": "Cuida la calidad de linea.", "tag": "", "col": 1, "color": "white"}]},
    {"name": "Animacion II", "phrases": [
        {"plano": "Timing", "texto": "El timing es demasiado uniforme.", "tag": "", "col": 1, "color": "white"}]},
]
w.bank_store.current = 0
visor.save_rewrite_settings({"instructions": "Tono global.", "example": "Ejemplo global.",
                             "use_bank": True, "model": "sonnet"})

# Abrir dialogo en Dibujo I: casilla desmarcada por defecto y values() compatible (4 claves)
d = visor.RewriteSettingsDialog(visor.load_rewrite_settings(), "Dibujo I", ed)
assert not d.chk_bank_profile.isChecked()
assert "Save instructions and style example specifically for this phrase bank (“Dibujo I”)" \
    == d.chk_bank_profile.text()
assert set(d.values()) == {"instructions", "example", "use_bank", "model"}

# Marcar casilla, poner instrucciones/ejemplo propios y guardar via NoteEditor.rewrite_settings()
d.chk_bank_profile.setChecked(True)
d.txt_instr.setPlainText("Instrucciones exclusivas de Dibujo I.")
d.txt_example.setPlainText("Ejemplo exclusivo de Dibujo I.")
valores_dibujo = d.values()
assert valores_dibujo["per_bank"] is True
d.deleteLater()

ed._rewrite_settings_dialog = lambda _a: valores_dibujo
ed.rewrite_settings()

guardado = json.loads(visor.REWRITE_FILE.read_text(encoding="utf-8"))
assert guardado["instructions"] == "Tono global."
assert guardado["example"] == "Ejemplo global."
assert guardado["bank_profiles"]["Dibujo I"] == {
    "instructions": "Instrucciones exclusivas de Dibujo I.",
    "example": "Ejemplo exclusivo de Dibujo I.",
}

# Prompt con Dibujo I activo -> usa el perfil de Dibujo I
prompt_dib, _ = ed.rewrite_prompt_now("comentario dictado")
assert "Instrucciones exclusivas de Dibujo I." in prompt_dib
assert "Ejemplo exclusivo de Dibujo I." in prompt_dib

# Cambiar a Animacion II -> fallback al global
w.bank_store.current = 1
prompt_anim_fb, _ = ed.rewrite_prompt_now("comentario dictado")
assert "Tono global." in prompt_anim_fb and "Ejemplo global." in prompt_anim_fb
assert "Instrucciones exclusivas de Dibujo I." not in prompt_anim_fb

# Guardar perfil propio para Animacion II
d2 = visor.RewriteSettingsDialog(visor.load_rewrite_settings(), "Animacion II", ed)
assert not d2.chk_bank_profile.isChecked()
d2.chk_bank_profile.setChecked(True)
d2.txt_instr.setPlainText("Instrucciones exclusivas de Animacion II.")
d2.txt_example.setPlainText("Ejemplo exclusivo de Animacion II.")
valores_anim = d2.values()
d2.deleteLater()

ed._rewrite_settings_dialog = lambda _a: valores_anim
ed.rewrite_settings()

prompt_anim, _ = ed.rewrite_prompt_now("comentario dictado")
assert "Instrucciones exclusivas de Animacion II." in prompt_anim
assert "Ejemplo exclusivo de Animacion II." in prompt_anim

# Volver a Dibujo I: al abrir el dialogo la casilla aparece marcada con su perfil
w.bank_store.current = 0
d3 = visor.RewriteSettingsDialog(visor.load_rewrite_settings(), "Dibujo I", ed)
assert d3.chk_bank_profile.isChecked()
assert d3.txt_instr.toPlainText() == "Instrucciones exclusivas de Dibujo I."
assert d3.txt_example.toPlainText() == "Ejemplo exclusivo de Dibujo I."

# Desmarcar la casilla -> vuelve a mostrar el global y al guardar borra solo el perfil de Dibujo I
d3.chk_bank_profile.setChecked(False)
assert d3.txt_instr.toPlainText() == "Tono global."
assert d3.txt_example.toPlainText() == "Ejemplo global."
valores_volver = d3.values()
assert valores_volver["per_bank"] is False
d3.deleteLater()

ed._rewrite_settings_dialog = lambda _a: valores_volver
ed.rewrite_settings()

guardado2 = json.loads(visor.REWRITE_FILE.read_text(encoding="utf-8"))
assert "Dibujo I" not in guardado2.get("bank_profiles", {})
assert guardado2["bank_profiles"]["Animacion II"]["instructions"] == "Instrucciones exclusivas de Animacion II."
prompt_dib_global, _ = ed.rewrite_prompt_now("comentario dictado")
assert "Tono global." in prompt_dib_global and "Ejemplo global." in prompt_dib_global

w.close()
print("   dialogo, persistencia por banco, aislamiento entre bancos y vuelta al global ok")
print("\nIA Y MCP RAPIDO: TODO OK")
