# -*- coding: utf-8 -*-
r"""Pasa todas las suites de DriloBoard sin abrir ninguna ventana.

    .venv\Scripts\python.exe tests\correr_tests.py

Cada suite se ejecuta en su propio proceso: si una revienta, las demas siguen.
El estado real (biblioteca.json) se respalda y se restaura al terminar.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SUITES = ["test_bug_zoom.py", "test_edicion.py", "test_dibujo.py",
          "test_general.py", "test_rendimiento.py", "test_importar.py", "test_ayuda.py",
          "test_tema.py", "test_angulo.py", "test_video.py", "test_fotogramas.py",
          "test_portable.py", "test_atajos.py", "test_gif.py", "test_notas.py",
          "test_bucle.py", "test_exportar_notas.py", "test_ciego.py",
          "test_pdf_reencuadre.py", "test_capas.py",
          "test_banco.py", "test_tiempo.py", "test_trazo.py", "test_quitar.py", "test_quitados.py",
          "test_traduccion.py", "test_buscador_escala.py", "test_paneles.py",
          "test_anotar.py", "test_check_carpetas.py", "test_ventana_editor.py",
          "test_auditoria.py", "test_modo_editar.py", "test_pincel.py",
          "test_pdf_videos.py", "test_temblor.py", "test_clic_video.py", "test_comentario_letra.py",
          "test_progreso.py", "test_comentario_general.py", "test_fluidez.py",
          "test_aguantar.py", "test_vertical.py", "test_mcp.py", "test_redactar.py",
          "test_resetear_nota.py", "test_rubricas.py", "test_sonidos.py", "test_ajustes.py",
          "test_vacios.py", "test_borrar_fotogramas.py", "test_cabecera.py", "test_ipad.py",
          "test_barra_video.py", "test_tipos.py",
          "test_carpetas_virtuales.py", "test_laser_arcos.py",
          "test_auditoria_p0.py", "test_ia_y_mcp_rapido.py", "test_optimizacion_core.py",
          "test_optimizacion_media.py", "test_filtros_orden_stats.py", "test_ab_lotes_mcp.py",
          "test_hover_y_ease.py", "test_borrar_parrafo.py",
          "test_renombrar_carpetas.py", "test_fecha_pie.py",
          "test_avance.py", "test_sincronizar.py"]

entorno = dict(os.environ, QT_QPA_PLATFORM="offscreen")
entorno.setdefault("SCRATCH", str(RAIZ / "tests" / "_tmp"))

estado = RAIZ / "biblioteca.json"
copia = estado.read_bytes() if estado.exists() else None

TOPE_S = 120        # una suite que tarde mas se da por colgada

fallos = []
for suite in SUITES:
    inicio = time.time()
    ruta = str(RAIZ / "tests" / suite)
    # si se cuelga, faulthandler vuelca la pila de cada hilo y la corta: asi
    # no bloquea las demas y se sabe donde se quedo
    envoltorio = ("import faulthandler, runpy, sys;"
                  "faulthandler.dump_traceback_later(%d, exit=True);"
                  "sys.argv = [%r];"
                  "runpy.run_path(%r, run_name='__main__')" % (TOPE_S, ruta, ruta))
    r = subprocess.run([sys.executable, "-c", envoltorio],
                       capture_output=True, text=True, env=entorno, cwd=str(RAIZ))
    salida = (r.stdout or "").strip().splitlines()
    ultima = salida[-1] if salida else "(sin salida)"
    marca = "OK  " if r.returncode == 0 else "FALLO"
    print("%-5s %-18s %5.1fs  %s" % (marca, suite, time.time() - inicio, ultima))
    if r.returncode != 0:
        fallos.append(suite)
        print("\n".join(salida[-12:]))
        print((r.stderr or "").strip()[-1500:])

if copia is not None:
    estado.write_bytes(copia)
elif estado.exists():
    estado.unlink()

print()
if fallos:
    print("HAY FALLOS EN: %s" % ", ".join(fallos))
    sys.exit(1)
print("Las %d suites pasan." % len(SUITES))
