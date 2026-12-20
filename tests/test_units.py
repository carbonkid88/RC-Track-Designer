import json

import pytest
from PySide6.QtCore import QRectF, QSettings, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from rc_track_designer import ui
from rc_track_designer.model import Point, TrackElement, TrackProject
from rc_track_designer.printing import (PrintOptions, pdf_printer, render_project,
                                        render_project_to_printer)
from rc_track_designer.storage import load_project, save_project
from rc_track_designer.units import convert


@pytest.fixture(scope="module", autouse=True)
def application():
    yield QApplication.instance() or QApplication([])


def test_conversion_constants():
    assert convert(1, "in", "m") == .0254
    assert convert(1, "ft", "m") == .3048
    assert convert(12, "in", "ft") == pytest.approx(1)
    assert convert(2.54, "cm", "in") == pytest.approx(1)


@pytest.mark.parametrize("mode,language", [("normal", "en"), ("indoor", "de")])
def test_global_units_preserve_geometry_and_support_undo(tmp_path, monkeypatch,
                                                         mode, language):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("language", language)
    monkeypatch.setattr(ui, "QSettings", lambda: settings)
    window = ui.MainWindow()
    canvas = window.canvas
    element = TrackElement("straight", Point(2.123456789, 3), length=3.123456789,
                           width=.1 if mode == "indoor" else 2,
                           element_type="boundary" if mode == "indoor" else "track")
    project = TrackProject(elements=[element], editor_mode=mode)
    canvas.set_project(project)
    window._apply_mode_ui()
    canvas.selected = element
    window._selection_changed(element)
    path = tmp_path / "layout.rct.json"
    save_project(project, path)
    before = json.loads(path.read_text(encoding="utf-8"))
    spin = window.property_spins["length"]
    for theme in ("light", "dark"):
        window.theme = theme
        window.apply_appearance()
        for system in ("imperial", "metric"):
            window.set_unit_system(system)
            spin.interpretText()
            dialog = ui.NewProjectDialog(window.tr_text, window)
            dialog.length.interpretText()
            dialog.reject()
            assert dialog.length.value() == 30
            assert canvas.undo_stack.count() == 0
            assert not window.dirty
    save_project(canvas.project, path)
    assert json.loads(path.read_text(encoding="utf-8")) == before
    window.set_unit_system("imperial")
    assert window.hall_length_spin.suffix() == " ft"
    assert window.width_spin.suffix() == " in"
    assert spin.suffix() == (" in" if mode == "indoor" else " ft")
    assert window.track_length_label.isHidden() == (mode == "indoor")
    if mode == "normal":
        assert window.track_length_label.text().endswith("10.25 ft")
    canvas.measurement.start = Point(0, 0)
    canvas.measurement.end = Point(.3048, 0)
    canvas.update_measurement_status()
    assert window.statusBar().currentMessage().endswith(
        "12,00 in" if language == "de" else "12.00 in")
    spin.lineEdit().selectAll()
    QTest.keyClicks(spin.lineEdit(), "120,00" if mode == "indoor" else "12.00")
    QTest.keyClick(spin.lineEdit(), Qt.Key.Key_Return)
    assert canvas.project.elements[0].length == pytest.approx(
        3.048 if mode == "indoor" else 3.6576)
    canvas.undo_stack.undo()
    assert canvas.project.elements[0].length == before["elements"][0]["length"]
    canvas.undo_stack.redo()
    save_project(canvas.project, path)
    assert load_project(path) == canvas.project
    settings.sync()
    assert QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat).value("unit_system") == "imperial"
    window.dirty = False
    window.close()


def test_print_converts_labels_without_rescaling(tmp_path):
    project = TrackProject(hall_length=30.48, hall_width=15.24)
    headers = []

    def tr(key, **values):
        label = key.format(**values)
        if key.startswith("Track area:"):
            headers.append(label)
        return label

    metrics = []
    for system in ("metric", "imperial"):
        image = QImage(900, 600, QImage.Format.Format_RGB32)
        painter = QPainter(image)
        try:
            metrics.append(render_project(painter, QRectF(0, 0, 900, 600),
                                          project, PrintOptions(), tr=tr,
                                          unit_system=system))
        finally:
            painter.end()
    assert metrics[0] == metrics[1]
    assert headers == ["Track area: 30.48 m × 15.24 m",
                       "Track area: 100.00 ft × 50.00 ft"]
    path = tmp_path / "imperial.pdf"
    options = PrintOptions()
    render_project_to_printer(pdf_printer(path, options), project, options,
                              unit_system="imperial", tr=tr)
    assert headers[-1] == headers[-2]
    assert path.read_bytes().startswith(b"%PDF")
