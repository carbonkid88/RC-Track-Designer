import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from rc_track_designer import ui
from rc_track_designer.canvas import TrackCanvas
from rc_track_designer.model import PlanningObject, Point, TrackProject
from rc_track_designer.restricted import polygon_from_world
from rc_track_designer.storage import load_project, save_project


@pytest.fixture(scope="module", autouse=True)
def application():
    yield QApplication.instance() or QApplication([])


@pytest.mark.parametrize("mode", ["normal", "indoor"])
@pytest.mark.parametrize("outcome", ["save", "discard", "cancel", "file_cancel", "failure"])
def test_mode_switch_decisions(monkeypatch, tmp_path, mode, outcome):
    window = ui.MainWindow()
    project = TrackProject(25, 12, editor_mode=mode, guides_x=[3])
    window.canvas.set_project(project)
    window._apply_mode_ui()
    window.dirty = True
    target = "normal" if mode == "indoor" else "indoor"
    path = tmp_path / "saved.rct.json"
    buttons = QMessageBox.StandardButton
    decision = {"discard": buttons.Discard, "cancel": buttons.Cancel}.get(outcome, buttons.Save)

    def answer(box):
        assert box.standardButtons() == buttons.Save | buttons.Discard | buttons.Cancel
        return decision.value

    monkeypatch.setattr(QMessageBox, "exec", answer)
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *args: ("" if outcome == "file_cancel" else str(path), ""))
    if outcome == "failure":
        def fail(*args):
            raise OSError("test failure")
        monkeypatch.setattr(ui, "save_project", fail)
        monkeypatch.setattr(QMessageBox, "critical", lambda *args: None)

    window.mode_combo.setCurrentIndex(window.mode_combo.findData(target))
    if outcome in {"save", "discard"}:
        assert window.canvas.project.editor_mode == target
        assert window.canvas.project.guides_x == []
        assert not window.dirty
    else:
        assert window.canvas.project is project
        assert window.mode_combo.currentData() == mode
        assert window.dirty
    assert path.exists() == (outcome == "save")
    if path.exists():
        assert load_project(path) == project
    window.dirty = False
    window.close()


@pytest.mark.parametrize("kind", ["drivers_stand", "restricted_rectangle",
                                  "restricted_circle", "restricted_polygon"])
@pytest.mark.parametrize("mode,system", [("normal", "metric"), ("indoor", "imperial")])
def test_drag_stops_at_edges_and_slides(kind, mode, system):
    canvas = TrackCanvas()
    canvas.resize(900, 650)
    area = (polygon_from_world([Point(13, 9), Point(17, 9), Point(15, 11)])
            if kind == "restricted_polygon" else
            PlanningObject(kind, Point(15, 10), length=4, width=2, heading_deg=35))
    canvas.set_project(TrackProject(30, 20, editor_mode=mode, planning_objects=[area]))
    canvas.unit_system = system
    canvas.show()
    QApplication.processEvents()
    start = canvas.world_to_screen(area.center).toPoint()
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
    for target, edge, expected in ((Point(-2, 10), 0, 0), (Point(-2, 15), 0, 0),
                                   (Point(-2, 25), 3, 20), (Point(34, 25), 2, 30),
                                   (Point(34, -3), 1, 0)):
        QTest.mouseMove(canvas, canvas.world_to_screen(target).toPoint())
        assert area.fits_hall(30, 20)
        assert area.bounds()[edge] == pytest.approx(expected)
        if target.y == 15:
            assert area.center.y == pytest.approx(15, abs=.08)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton,
                       pos=canvas.world_to_screen(Point(34, -3)).toPoint())
    center = canvas.project.planning_objects[0].center
    assert canvas.undo_stack.count() == 1
    canvas.undo_stack.undo()
    assert canvas.project.planning_objects[0].center != center
    canvas.undo_stack.redo()
    assert canvas.project.planning_objects[0].center == center
    canvas.close()


def test_numeric_position_size_rotation_and_legacy_load(tmp_path):
    item = PlanningObject("drivers_stand", Point(2, 2), length=4, width=2)
    canvas = TrackCanvas()
    canvas.set_project(TrackProject(planning_objects=[item]))
    canvas.selected_planning = item
    for changes in (dict(x=1), dict(length=5), dict(heading_deg=20)):
        canvas.change_selected("Edit", **changes)
        assert canvas.selected_planning.center == Point(2, 2)
        assert canvas.selected_planning.length == 4
        assert canvas.selected_planning.heading_deg == 0
        assert canvas.undo_stack.count() == 0
    canvas.selected_planning.center = Point(-1, 2)
    path = tmp_path / "legacy.rct.json"
    save_project(canvas.project, path)
    assert load_project(path).planning_objects[0].center == Point(-1, 2)
    canvas.close()
