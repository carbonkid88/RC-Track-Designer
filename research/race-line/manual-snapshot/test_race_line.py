import os
import json
from math import cos, hypot, pi, sin

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from rc_track_designer.canvas import TrackCanvas
from rc_track_designer.i18n import TranslationManager
from rc_track_designer.model import (
    ConnectorRef, PlanningObject, Point, RaceLine, TrackElement, TrackProject,
)
from rc_track_designer.printing import (
    PrintOptions, pdf_printer, render_project, render_project_to_printer,
)
from rc_track_designer.race_line import (
    _distance_to_element_centerline, analyse_race_line, corridor_smoothed_points,
    project_race_line_samples, race_line_length,
    smoothed_points,
)
from rc_track_designer.storage import FORMAT_VERSION, load_project, save_project
from rc_track_designer.ui import MainWindow


@pytest.fixture(scope="module", autouse=True)
def application():
    yield QApplication.instance() or QApplication([])


def _open_track() -> TrackProject:
    first = TrackElement("straight", Point(2, 5), heading_deg=0,
                         length=5, width=2)
    second = TrackElement("straight", Point(7, 5), heading_deg=0,
                          length=5, width=2)
    project = TrackProject(20, 12, [first, second], editor_mode="normal")
    project.connect(ConnectorRef(first.id, "end"),
                    ConnectorRef(second.id, "start"))
    return project


def _closed_circle_track() -> TrackProject:
    elements = []
    start = Point(10, 5)
    heading = 0.0
    for _ in range(4):
        element = TrackElement("left", start, heading_deg=heading,
                               radius=5, angle_deg=90, width=2)
        elements.append(element)
        start = element.end_pose.point
        heading = element.end_pose.heading_deg
    project = TrackProject(20, 20, elements, editor_mode="normal")
    for first, second in zip(elements, elements[1:]):
        project.connect(ConnectorRef(first.id, "end"),
                        ConnectorRef(second.id, "start"))
    project.connect(ConnectorRef(elements[-1].id, "end"),
                    ConnectorRef(elements[0].id, "start"))
    return project


def test_open_straight_length_is_metric_and_zoom_independent():
    line = RaceLine([Point(1, 2), Point(11, 2)])
    assert race_line_length(line) == pytest.approx(10, abs=1e-9)
    assert smoothed_points(line)[0] == Point(1, 2)
    assert smoothed_points(line)[-1] == Point(11, 2)


def test_closed_circle_control_points_have_accurate_smoothed_length():
    radius = 5
    line = RaceLine([
        Point(10 + radius * cos(2 * pi * index / 24),
              10 + radius * sin(2 * pi * index / 24))
        for index in range(24)
    ], closed=True)
    assert race_line_length(line) == pytest.approx(2 * pi * radius, rel=.006)
    samples = smoothed_points(line)
    assert samples[0] == samples[-1]
    first_tangent = Point(samples[1].x - samples[0].x,
                          samples[1].y - samples[0].y)
    last_tangent = Point(samples[-1].x - samples[-2].x,
                         samples[-1].y - samples[-2].y)
    dot = (first_tangent.x * last_tangent.x
           + first_tangent.y * last_tangent.y)
    lengths = ((first_tangent.x ** 2 + first_tangent.y ** 2) ** .5
               * (last_tangent.x ** 2 + last_tangent.y ** 2) ** .5)
    assert dot / lengths > .995


def test_manual_closed_line_near_edge_is_smoothed_inside_track_corridor():
    project = _closed_circle_track()
    controls = [
        Point(10 + 5.89 * cos(angle * pi / 180),
              10 + 5.89 * sin(angle * pi / 180))
        for angle in (0, 5, 40, 92, 143, 181, 233, 279, 333)
    ]
    project.race_line = RaceLine(controls, closed=True, source="manual")
    raw = smoothed_points(project.race_line)
    corrected = project_race_line_samples(project)

    assert any(
        min(_distance_to_element_centerline(point, element)
            for element in project.elements) > .9
        for point in raw
    )
    assert corrected == corridor_smoothed_points(
        project.race_line, project.elements,
    )
    assert analyse_race_line(project).status == "valid"
    assert all(
        min(_distance_to_element_centerline(point, element)
            for element in project.elements) <= .9 + 1e-6
        for point in corrected
    )
    assert corrected[0] == corrected[-1]


def test_indoor_manual_line_keeps_existing_catmull_rom_smoothing():
    project = TrackProject(20, 12, editor_mode="indoor", race_line=RaceLine([
        Point(2, 2), Point(8, 3), Point(12, 8), Point(3, 9),
    ], closed=True, source="manual"))
    assert project_race_line_samples(project) == smoothed_points(project.race_line)


def test_track_mode_validation_and_indoor_partial_validation():
    project = _open_track()
    project.race_line = RaceLine([Point(2, 5), Point(12, 5)])
    assert analyse_race_line(project).status == "valid"
    project.race_line.points[1] = Point(12, 9)
    assert analyse_race_line(project).status == "invalid"

    indoor = TrackProject(20, 12, editor_mode="indoor", race_line=RaceLine([
        Point(2, 2), Point(18, 2),
    ]))
    assert analyse_race_line(indoor).status == "unchecked"
    indoor.planning_objects.append(
        PlanningObject("restricted_rectangle", Point(10, 2), 4, 2)
    )
    analysis = analyse_race_line(indoor)
    assert analysis.status == "invalid"
    assert analysis.invalid_segments


def test_race_line_roundtrip_visibility_and_format_version(tmp_path):
    project = _open_track()
    project.race_line = RaceLine([Point(2, 5), Point(7, 5), Point(12, 5)],
                                 visible=False, source="automatic")
    path = tmp_path / "race-line.rct.json"
    save_project(project, path)
    loaded = load_project(path)
    assert loaded.race_line == project.race_line
    assert FORMAT_VERSION == 7


def test_format_6_project_loads_without_inventing_race_line(tmp_path):
    project = _open_track()
    path = tmp_path / "legacy-v6.rct.json"
    save_project(project, path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["format_version"] = 6
    raw.pop("race_line", None)
    path.write_text(json.dumps(raw), encoding="utf-8")
    loaded = load_project(path)
    assert loaded.race_line is None
    assert len(loaded.elements) == 2


def test_canvas_manual_creation_editing_visibility_and_undo():
    canvas = TrackCanvas()
    canvas.set_project(TrackProject(20, 12, editor_mode="indoor"))
    assert canvas.start_manual_race_line()
    canvas.race_line_creation.extend([Point(2, 2), Point(8, 3), Point(12, 7)])
    assert canvas.finish_race_line_creation(closed=False)
    assert canvas.project.race_line is not None
    assert not canvas.project.race_line.closed
    canvas.undo_stack.undo()
    assert canvas.project.race_line is None
    canvas.undo_stack.redo()
    assert canvas.project.race_line is not None

    canvas.race_line_selected = True
    assert canvas.insert_race_line_point(Point(10, 5))
    assert len(canvas.project.race_line.points) == 4
    assert canvas.remove_race_line_point(1)
    assert len(canvas.project.race_line.points) == 3
    canvas.set_race_line_visible(False)
    assert not canvas.project.race_line.visible
    canvas.undo_stack.undo()
    assert canvas.project.race_line.visible
    canvas.close()


def test_track_mode_can_create_manual_line_and_marks_outside_part_invalid():
    canvas = TrackCanvas()
    canvas.set_project(_open_track())
    assert canvas.start_manual_race_line()
    canvas.race_line_creation.extend([
        Point(2, 5), Point(7, 5), Point(12, 9),
    ])
    assert canvas.finish_race_line_creation(closed=False)
    assert canvas.project.race_line.source == "manual"
    assert analyse_race_line(canvas.project).status == "invalid"
    canvas.undo_stack.undo()
    assert canvas.project.race_line is None
    canvas.undo_stack.redo()
    assert canvas.project.race_line.source == "manual"
    canvas.close()


def test_canvas_mouse_creation_point_drag_whole_move_and_escape():
    canvas = TrackCanvas()
    canvas.resize(900, 650)
    canvas.set_project(TrackProject(20, 12, editor_mode="indoor"))
    canvas.show()
    QApplication.processEvents()
    canvas.start_manual_race_line()
    for point in (Point(3, 3), Point(8, 4), Point(13, 7)):
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton,
                         pos=canvas.world_to_screen(point).toPoint())
    assert canvas.finish_race_line_creation(False)

    # First click selects the line; the second drag targets its visible handle.
    middle = canvas.project.race_line.points[1]
    middle_screen = canvas.world_to_screen(middle).toPoint()
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=middle_screen)
    target = middle_screen + QPoint(20, -10)
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=middle_screen)
    QTest.mouseMove(canvas, target)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=target)
    moved = canvas.project.race_line.points[1]
    assert moved != middle
    canvas.undo_stack.undo()
    assert canvas.project.race_line.points[1] == middle

    before_points = list(canvas.project.race_line.points)
    samples = smoothed_points(canvas.project.race_line)
    body = canvas.world_to_screen(samples[len(samples) // 4]).toPoint()
    body_target = body + QPoint(12, 8)
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=body)
    QTest.mouseMove(canvas, body_target)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=body_target)
    assert canvas.project.race_line.points != before_points
    canvas.undo_stack.undo()
    assert canvas.project.race_line.points == before_points

    canvas.start_manual_race_line()
    QTest.keyClick(canvas, Qt.Key.Key_Escape)
    assert canvas.race_line_creation is None
    canvas.close()


def test_track_mode_line_body_selects_but_does_not_move_whole_line():
    canvas = TrackCanvas()
    canvas.resize(900, 650)
    project = _open_track()
    project.race_line = RaceLine([Point(2, 5), Point(12, 5)])
    canvas.set_project(project)
    canvas.show()
    QApplication.processEvents()

    before = list(project.race_line.points)
    samples = smoothed_points(project.race_line)
    body = canvas.world_to_screen(samples[len(samples) // 2]).toPoint()
    target = body + QPoint(40, 30)
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=body)
    QTest.mouseMove(canvas, target)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=target)
    assert canvas.race_line_selected
    assert project.race_line.points == before

    # Individual control points remain editable in Track Mode.
    handle = canvas.world_to_screen(project.race_line.points[0]).toPoint()
    handle_target = handle + QPoint(0, -12)
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=handle)
    QTest.mouseMove(canvas, handle_target)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=handle_target)
    assert project.race_line.points[0] != before[0]
    canvas.close()


def test_manual_creation_reports_open_line_length_in_ui():
    window = MainWindow()
    window.canvas.set_project(_open_track())
    window._apply_mode_ui()
    window.manual_race_line_action.trigger()
    window.canvas.race_line_creation.extend([Point(2, 5), Point(12, 5)])
    assert window.canvas.finish_race_line_creation()
    assert "Linienlänge:" in window.race_line_status_label.text()
    assert "Streckenlänge:" not in window.race_line_status_label.text()
    window.dirty = False
    window.close()


def test_race_line_status_terms_are_localized_and_distinguish_open_lines():
    de = TranslationManager("de")
    en = TranslationManager("en")
    assert de.tr("Race Line") == "Race Line"
    assert de.tr("Track Length: {length} m").startswith("Streckenlänge:")
    assert de.tr("Line Length: {length} m").startswith("Linienlänge:")
    assert en.tr("Track Length: {length} m").startswith("Track Length:")
    assert en.tr("Line Length: {length} m").startswith("Line Length:")


def test_race_line_controls_fit_toolbar_and_survive_both_themes():
    window = MainWindow()
    window.resize(1200, 800)
    window.show()
    QApplication.processEvents()
    assert window.race_line_button.isVisible()
    assert window.race_line_button.text() == "Raceline"
    assert window.race_line_button.menu() is None
    assert window.race_line_button.defaultAction() is window.manual_race_line_action
    for language, label in (("en", "Draw Race Line manually"),
                            ("de", "Race Line manuell zeichnen")):
        window.translations.set_language(language)
        window.retranslate_ui()
        assert window.manual_race_line_action.text() == label
        assert window.race_line_button.text() == "Raceline"
    for project in (window.canvas.project, _open_track()):
        window.canvas.set_project(project)
        window._apply_mode_ui()
        assert window.manual_race_line_action.isEnabled()
        window.race_line_button.click()
        assert window.canvas.race_line_creation == []
        window.canvas.cancel_race_line_creation()
    assert window.race_line_button.width() == window.start_finish_button.width()
    button_right = window.race_line_button.mapTo(
        window, QPoint(window.race_line_button.width(), 0)
    ).x()
    assert button_right <= window.width()
    if window.logo_panel.isVisible():
        assert button_right <= window.logo_panel.geometry().left()
    window.canvas.project.race_line = RaceLine([Point(2, 2), Point(8, 5)])
    for theme in ("light", "dark"):
        window.theme = theme
        window.apply_appearance()
        window.canvas.repaint()
        QApplication.processEvents()
        assert window.canvas.project.race_line is not None
    window.dirty = False
    window.close()


def test_race_line_is_rendered_to_pdf_without_editor_handles(tmp_path):
    project = _closed_circle_track()
    project.race_line = RaceLine([element.start for element in project.elements], closed=True)
    path = tmp_path / "race-line.pdf"
    render_project_to_printer(pdf_printer(path, PrintOptions()), project,
                              PrintOptions())
    assert path.read_bytes().startswith(b"%PDF")
    assert path.stat().st_size > 1000


def test_print_visibility_and_grayscale_are_respected():
    project = _open_track()
    project.race_line = RaceLine([Point(2, 5), Point(12, 5)])

    def render(grayscale=False):
        image = QImage(800, 500, QImage.Format.Format_ARGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        metrics = render_project(
            painter, QRectF(image.rect()), project,
            PrintOptions(show_grid=False, show_title=False,
                         show_dimensions=False, grayscale=grayscale),
        )
        painter.end()
        center = QPoint(
            round(metrics.layout_rect.left() + 7 * metrics.units_per_metre),
            round(metrics.layout_rect.top()
                  + (project.hall_width - 5) * metrics.units_per_metre),
        )
        return image.pixelColor(center)

    color = render()
    assert color.blue() > color.red()
    grayscale = render(True)
    assert abs(grayscale.red() - grayscale.blue()) <= 2
    project.race_line.visible = False
    hidden = render()
    assert hidden != color

def test_legacy_automatic_project_can_be_loaded_edited_and_saved(tmp_path):
    project = _open_track()
    project.race_line = RaceLine([Point(2, 5), Point(7, 5), Point(12, 5)],
                                 source="automatic")
    path = tmp_path / "legacy.rct.json"
    save_project(project, path)
    loaded = load_project(path)
    assert project_race_line_samples(loaded) == project_race_line_samples(project)
    canvas = TrackCanvas()
    canvas.set_project(loaded)
    assert canvas.remove_race_line_point(1)
    assert len(loaded.race_line.points) == 2
    save_project(loaded, path)
    assert load_project(path).race_line == loaded.race_line
    canvas.close()
