# -*- coding: utf-8 -*-
"""Settings: colores y partes de la ventana, que se recuerdan y se pueden deshacer
con "Restore defaults"."""
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
TMP = Path(os.environ.get("SCRATCH", APP / "tests" / "_tmp")) / "ajustes"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)

from PySide6.QtGui import QColor, QImage, QPalette
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
import driloboard as visor

# Las pruebas NUNCA tocan la biblioteca real: se les da su propio archivo.
visor.STATE_FILE = TMP / "biblioteca_de_pruebas.json"

carpeta = TMP / "clase"
carpeta.mkdir()
fija = QImage(80, 60, QImage.Format.Format_RGB32)
fija.fill(QColor("#8e6cd0"))
assert fija.save(str(carpeta / "lamina.png"))

assert visor.clean_ui(None) == {"accent": None, "canvas": None, "grid": None, "hidden": []}
assert visor.clean_ui({"accent": "red; }", "grid": "#ABCDEF", "hidden": ["x", "edit"]}) == {
    "accent": None, "canvas": None, "grid": "#abcdef", "hidden": ["edit"]}
assert set(visor.UI_PART_KEYS) and len(set(visor.UI_PART_KEYS)) == len(visor.UI_PART_KEYS)


def abrir():
    w = visor.MainWindow()
    w.resize(1400, 850)
    w.show()
    app.processEvents()
    return w


def resalte() -> str:
    return app.palette().color(QPalette.ColorRole.Highlight).name()


print("1. LA VENTANA DE AJUSTES")
w = abrir()
w.add_folders([str(carpeta)])
w.set_theme("dark")
w.show_settings()
d = w._settings
app.processEvents()
assert d.isVisible() and not d.isModal()
assert set(w._part_widgets()) | {"progress", "note_panel"} == set(visor.UI_PART_KEYS)
assert d.b_defaults.isVisible() and w.b_settings.isVisible()
print("   se abre desde el boton y no bloquea la ventana")

print("2. COLORES")
de_fabrica = resalte()
w.set_ui_color("accent", "#3b9dff")
assert resalte() == "#3b9dff" and visor.theme_color("select") == "#3b9dff"
assert "#3b9dff" in app.styleSheet()
w.set_ui_color("grid", "#ffffff")
w.set_ui_color("canvas", "#000000")
assert visor.theme_color("grid") == "#ffffff" and visor.theme_color("grid_text") == "#1b1b1d"
assert w.preview.view.backgroundBrush().color().name() == "#000000"
assert "#ffffff" in w.view.styleSheet()
w.set_theme("light")
assert resalte() == "#3b9dff", "el color elegido vale para los dos temas"
w.set_theme("dark")
assert any(b.isChecked() and c == "#3b9dff" for b, c in d.swatches["accent"])
w.set_ui_color("accent", "#123456")
assert d.custom["accent"].isChecked()
print("   acento y fondos cambian al momento, en los dos temas")

print("3. ESCONDER PARTES")
w.chk_unassigned.setChecked(True)
w.set_ui_part("unassigned", False)
assert not w.chk_unassigned.isVisible() and not w.chk_unassigned.isChecked(), \
    "un filtro escondido no puede seguir puesto"
for clave in visor.UI_PART_KEYS:
    w.set_ui_part(clave, False)
app.processEvents()
for pieza in (w.size_box, w.b_edit, w.b_assign, w.chk_recursive,
              w.lbl_progress, w.search_box, w.cat_tree, w.note_panel):
    assert not pieza.isVisible(), pieza
# las casillas van dentro del desplegable Filters: escondidas, aunque se abra
assert w.chk_images.isHidden()
assert w.model.rowCount() == 1, "esconder mandos no quita archivos"
w.set_show_notes(False)
w.set_show_notes(True)
w.add_folders([str(carpeta)])
w.update_progress()
assert not w.note_panel.isVisible() and not w.lbl_progress.isVisible(), "vuelven solos"
w.focus_search()
assert "hidden" in w.statusBar().currentMessage()
assert not d.checks["edit"].isChecked()
print("   cada casilla quita su parte y nada la trae de vuelta por su cuenta")

print("4. SE RECUERDA")
w.set_ui_color("accent", "#3fbf6f")
w.save_state()
w.close()
visor.set_theme_colors(visor.clean_ui({}))      # como un arranque en frio
w = abrir()
assert resalte() == "#3fbf6f" and visor.theme_color("grid") == "#ffffff"
assert not w.b_edit.isVisible() and not w.search_box.isVisible()
print("   al volver a abrir sigue igual")

print("5. COMO DE FABRICA")
w.show_settings()
w._settings.b_defaults.click()
app.processEvents()
assert resalte() == de_fabrica and w.ui == visor.clean_ui({})
assert visor.theme_color("grid") == visor.BASE_THEMES["dark"]["grid"]
for pieza in (w.b_edit, w.search_box, w.cat_tree, w.note_panel, w.lbl_progress):
    assert pieza.isVisible(), pieza
for pieza in (w.chk_images, w.chk_unassigned):     # en el desplegable Filters
    assert not pieza.isHidden(), pieza
w._settings.chk_left.setChecked(False)
assert not w.side_left.abierto
w._settings.chk_left.setChecked(True)
assert w.side_left.abierto
w.close()

print("\nAJUSTES OK")
