import json
from math import pi

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from rc_track_designer.model import ConnectorRef, Point, TrackElement, TrackProject
from rc_track_designer.storage import load_project, save_project
from rc_track_designer.track_length import track_length
from rc_track_designer.ui import MainWindow


def circle(x):
    elements = []
    point = Point(x, 5)
    for angle in range(0, 360, 90):
        element = TrackElement("left", point, heading_deg=angle, radius=2,
                               angle_deg=90)
        elements.append(element)
        point = element.end_pose.point
    connections = [(ConnectorRef(a.id, "end"), ConnectorRef(b.id, "start"))
                   for a, b in zip(elements, elements[1:] + elements[:1])]
    return elements, connections


def test_exact_open_length():
    project = TrackProject(elements=[
        TrackElement("straight", Point(1, 2), length=3.25),
        TrackElement("left", Point(7, 5), radius=2, angle_deg=90),
        TrackElement("right", Point(12, 4), radius=4, angle_deg=45),
        TrackElement("straight", Point(1, 9), length=2, element_type="boundary"),
    ])
    length, closed = track_length(project)
    assert length == pytest.approx(3.25 + 2 * pi)
    assert not closed


def test_single_closed_loop_and_two_disconnected_loops():
    elements, connections = circle(5)
    project = TrackProject(elements=elements)
    for a, b in connections:
        project.connect(a, b)
    assert track_length(project) == (pytest.approx(4 * pi), True)
    elements, connections = circle(15)
    project.elements.extend(elements)
    for a, b in connections:
        project.connect(a, b)
    assert track_length(project) == (pytest.approx(8 * pi), False)


@pytest.mark.parametrize("source", ["manual", "automatic", "future"])
def test_saved_race_line_survives_as_opaque_data(tmp_path, source):
    path = tmp_path / "layout.rct.json"
    save_project(TrackProject(), path)
    data = json.loads(path.read_text(encoding="utf-8"))
    payload = {"points": [{"x": 1.125, "y": 2, "extra": None}],
               "source": source, "closed": False, "visible": True,
               "extensions": [{"value": "custom"}]}
    data["race_line"] = payload
    path.write_text(json.dumps(data), encoding="utf-8")
    project = load_project(path)
    save_project(project, path)
    assert json.loads(path.read_text(encoding="utf-8"))["race_line"] == payload


@pytest.mark.parametrize("language,expected", [
    ("de", ("Streckenlänge: 5,00 m", "Streckenlänge: 7,50 m", "Rundenlänge: 12,57 m")),
    ("en", ("Track length: 5.00 m", "Track length: 7.50 m", "Lap length: 12.57 m")),
])
def test_length_status_follows_edit_undo_redo_load_and_mode(tmp_path, monkeypatch,
                                                           language, expected):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.translations.set_language(language)
    window.retranslate_ui()
    canvas = window.canvas
    label = window.track_length_label
    assert label.isHidden()
    straight = TrackElement("straight", Point(3, 5), length=5)
    canvas.set_project(TrackProject(elements=[straight]))
    window._apply_mode_ui()
    assert not label.isHidden()
    assert label.text() == expected[0]
    canvas.selected = straight
    window._property_changed("length", 7.5)
    assert label.text() == expected[1]
    canvas.undo_stack.undo()
    assert label.text() == expected[0]
    canvas.undo_stack.redo()
    assert label.text() == expected[1]

    elements, connections = circle(5)
    project = TrackProject(elements=elements)
    for a, b in connections:
        project.connect(a, b)
    path = tmp_path / "loop.rct.json"
    save_project(project, path)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))
    window.dirty = False
    window.open_project()
    assert label.text() == expected[2]
    for theme in ("light", "dark"):
        window.theme = theme
        window.apply_appearance()
        assert label.text() == expected[2]
    canvas.set_project(TrackProject(editor_mode="indoor"))
    window._apply_mode_ui()
    assert label.isHidden()
    window.close()
