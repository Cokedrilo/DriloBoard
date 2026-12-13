# -*- coding: utf-8 -*-
"""Pruebas de memoria de carpetas desplegadas, carpetas virtuales anidadas y colores."""
import json
import os
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import driloboard as db

app = QApplication.instance() or QApplication([])
TMP = RAIZ / "tests" / "_tmp" / "vfolders"


def _make_img(ruta: Path, color: str = "#cc4422"):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(32, 32, QImage.Format.Format_RGB32)
    img.fill(QColor(color))
    assert img.save(str(ruta))


def _item_by_key(tree, key: str):
    for it in tree.all_items():
        if it.data(0, Qt.ItemDataRole.UserRole) == key:
            return it
    return None


def main():
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True)

    f_a = TMP / "ClaseA"
    f_b = TMP / "ClaseB"
    _make_img(f_a / "Alumno1" / "a1.png", "#ff0000")
    _make_img(f_a / "Alumno2" / "a2.png", "#00ff00")
    _make_img(f_b / "Alumno3" / "b1.png", "#0000ff")

    sa, sb = db.canon_path(str(f_a)), db.canon_path(str(f_b))
    estado_orig = db.STATE_FILE
    db.STATE_FILE = TMP / "biblioteca_test.json"

    try:
        # 1. CREAR CARPETAS VIRTUALES ANIDADAS, METER CARPETAS Y COLORES
        w = db.MainWindow()
        w.chk_recursive.setChecked(True)
        w.add_folders([sa, sb])

        vf1 = w.create_virtual_folder("Animacion 3D", color="#ff9500")
        assert vf1 is not None
        vf2 = w.create_virtual_folder("Retakes", color="#5856d6", parent_id=vf1["id"])
        assert vf2 is not None
        assert not (TMP / "Animacion 3D").exists(), "no debe crear carpetas en disco"

        # Meter ClaseA en vf1 y ClaseB en vf2 (anidado)
        w.reorder_folders([sa], vf1["id"], "on")
        w.reorder_folders([sb], vf2["id"], "on")
        assert sa in w.folders and sb in w.folders
        assert db.vfolder_real_folders(w.virtual_folders[0]) == [sb, sa]

        # Proteccion anti-ciclos: no puede meter vf1 dentro de su hija vf2
        w.reorder_folders([vf1["id"]], vf2["id"], "on")
        assert len(w.virtual_folders) == 1 and w.virtual_folders[0]["id"] == vf1["id"]

        # Seleccionar carpeta virtual muestra todas las imagenes de dentro
        w.folder_tree.clearSelection()
        it_vf1 = _item_by_key(w.folder_tree, vf1["id"])
        assert it_vf1 is not None
        it_vf1.setSelected(True)
        assert set(w.selected_folders()) == {sa, sb}
        w.refresh_images()
        assert len(w.model.paths()) == 3

        # Colores en carpeta real y en carpeta virtual + renombrar
        w.set_folder_color([sa], "#3fa34d")
        w.set_folder_color([vf1["id"]], "#e6542f")
        w.rename_virtual_folder(vf2["id"], "Correcciones")
        assert w.folder_colors[sa] == "#3fa34d"
        assert db.find_vfolder(w.virtual_folders, vf1["id"])["color"] == "#e6542f"
        assert db.find_vfolder(w.virtual_folders, vf2["id"])["name"] == "Correcciones"
        print("   1. carpetas virtuales anidadas, seleccion y colores OK")

        # 2. MEMORIA DE CARPETAS DESPLEGADAS / PLEGADAS
        # Dejamos vf1 desplegada, vf2 plegada y sa plegada
        _item_by_key(w.folder_tree, vf1["id"]).setExpanded(True)
        _item_by_key(w.folder_tree, vf2["id"]).setExpanded(False)
        _item_by_key(w.folder_tree, sa).setExpanded(False)
        w.save_state()
        w.close()

        # Reabrir DriloBoard en una ventana nueva y comprobar memoria exacta
        w2 = db.MainWindow()
        assert _item_by_key(w2.folder_tree, vf1["id"]).isExpanded() is True, "vf1 debia abrir desplegada"
        assert _item_by_key(w2.folder_tree, vf2["id"]).isExpanded() is False, "vf2 debia abrir plegada"
        assert _item_by_key(w2.folder_tree, sa).isExpanded() is False, "ClaseA debia abrir plegada"
        assert w2.folder_colors.get(sa) == "#3fa34d"

        # Ahora plegar TODAS y reabrir -> ninguna desplegada
        _item_by_key(w2.folder_tree, vf1["id"]).setExpanded(False)
        w2.save_state()
        w2.close()

        w3 = db.MainWindow()
        assert _item_by_key(w3.folder_tree, vf1["id"]).isExpanded() is False, "todas debian abrir plegadas"
        print("   2. memoria de carpetas desplegadas entre sesiones OK")

        # 3. BORRAR CARPETA VIRTUAL CONSERVA LAS CARPETAS REALES + UNDO
        w3.delete_virtual_folders([vf1["id"]])
        assert sa in w3.folders and sb in w3.folders
        assert f_a.is_dir() and f_b.is_dir(), "el disco queda intacto"
        assert db.find_vfolder(w3.virtual_folders, vf1["id"]) is None
        assert db.find_vfolder(w3.virtual_folders, vf2["id"]) is not None, "subgrupo sube a raiz"

        w3.undo()
        assert db.find_vfolder(w3.virtual_folders, vf1["id"]) is not None
        print("   3. borrar carpeta virtual sin tocar disco y Ctrl+Z OK")

        # 4. EXPORTAR E IMPORTAR PORTABLE
        datos = db.build_export(w3.folders, w3.categories, w3.edits)
        datos.update(w3.extras_export(datos["raiz"]))
        assert "virtual_folders" in datos and "folder_colors" in datos
        w4 = db.MainWindow()
        w4.apply_import(datos, datos["raiz"], reemplazar=True)
        assert len(w4.virtual_folders) == 1
        assert w4.folder_colors.get(sa) == "#3fa34d"
        w3.close()
        w4.close()
        print("   4. exportar e importar carpetas virtuales y colores OK")

        # 5. REGRESION: PADRE + SUBCARPETA AMBAS EN FOLDERS -> CREAR GRUPO NO DESPLIEGA OTRAS
        sub_a1 = db.canon_path(str(f_a / "Alumno1"))
        _make_img(f_a / "Alumno1" / "Sub" / "s1.png", "#123456")
        db.STATE_FILE.unlink(missing_ok=True)
        w5 = db.MainWindow()
        w5.chk_recursive.setChecked(True)
        w5.add_folders([sa, sub_a1])
        # Desplegamos el hijo sub_a1 dentro de sa, y luego plegamos sa y la raiz sub_a1
        it_sa = next(w5.folder_tree.topLevelItem(i) for i in range(w5.folder_tree.topLevelItemCount())
                     if w5.folder_tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole) == sa)
        it_hijo = next(it_sa.child(i) for i in range(it_sa.childCount())
                       if it_sa.child(i).data(0, Qt.ItemDataRole.UserRole) == sub_a1)
        it_raiz_sub = next(w5.folder_tree.topLevelItem(i) for i in range(w5.folder_tree.topLevelItemCount())
                           if w5.folder_tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole) == sub_a1)
        it_hijo.setExpanded(True)
        it_sa.setExpanded(False)
        it_raiz_sub.setExpanded(False)
        # Al crear una carpeta virtual, ninguna otra carpeta raiz debe desplegarse
        w5.create_virtual_folder("SoloGrupo")
        for i in range(w5.folder_tree.topLevelItemCount()):
            top = w5.folder_tree.topLevelItem(i)
            assert not top.isExpanded(), f"no debia desplegarse {top.text(0)}"
        w5.close()
        print("   5. crear carpeta virtual no despliega otras carpetas OK")
    finally:
        db.STATE_FILE = estado_orig
        shutil.rmtree(TMP, ignore_errors=True)

    print("CARPETAS VIRTUALES Y MEMORIA OK")


if __name__ == "__main__":
    main()
