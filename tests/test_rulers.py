import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QFont, QFontMetrics, QImage, QPainter
from PySide6.QtWidgets import QApplication

from rc_track_designer.canvas import TrackCanvas
from rc_track_designer.model import TrackProject
from rc_track_designer.units import convert, display_unit


@pytest.fixture(scope="module", autouse=True)
def application():
    yield QApplication.instance() or QApplication([])


def test_imperial_grid_uses_feet_as_its_base():
    canvas = TrackCanvas()
    canvas.scale = 30
    assert canvas._grid_step() == 0.5
    canvas.unit_system = "imperial"
    assert canvas._grid_step() == 2
    assert convert(canvas._grid_step(), "ft", "m") == .6096
    assert canvas._snap_guide(1.3) == 1.5


@pytest.mark.parametrize("system,language", [("imperial", "de"), ("metric", "en")])
@pytest.mark.parametrize("size,scale,font_size", [(320, 3, 18), (1200, 30, 12), (640, 200, 22)])
def test_ruler_labels_are_measured_and_do_not_overlap(system, language, size, scale, font_size):
    canvas = TrackCanvas()
    canvas.project = TrackProject(hall_length=40, hall_width=25)
    canvas.unit_system = system
    canvas._language = language
    canvas.scale = scale
    font = QFont()
    font.setPixelSize(font_size)
    metrics = QFontMetrics(font)
    area = QRectF(155, 50, 40 * scale, 25 * scale)
    top, left = canvas._ruler_rects(area, metrics)
    spacing = scale * convert(1, display_unit(system), "m")
    for horizontal, bar, origin, increment, total in (
        (True, top, area.left(), spacing, 40),
        (False, left, area.bottom(), -spacing, 25),
    ):
        visible = bar.intersected(QRectF(0, 0, size, size))
        marks = canvas._axis_marks(visible, origin, increment,
                                   convert(total, "m", display_unit(system)),
                                   canvas._grid_step(), metrics, horizontal)
        labels = [(text, box) for _, text, box in marks if box is not None]
        assert labels
        for index, (text, box) in enumerate(labels):
            assert box.width() >= metrics.horizontalAdvance(text)
            assert visible.contains(box)
            assert all(not box.intersects(other) for _, other in labels[:index])
    assert canvas._ruler_number(20) == "20"
    assert canvas._ruler_number(.25) == ("0,25" if language == "de" else "0.25")


@pytest.mark.parametrize("mode,system,dpr", [("normal", "imperial", 1.5),
                                            ("indoor", "metric", 2)])
def test_canvas_renders_rulers_at_device_scale(mode, system, dpr):
    canvas = TrackCanvas()
    canvas.resize(540, 380)
    project = TrackProject(editor_mode=mode, guides_x=[1.234])
    canvas.set_project(project)
    canvas.unit_system = system
    image = QImage(round(540*dpr), round(380*dpr), QImage.Format.Format_RGB32)
    image.setDevicePixelRatio(dpr)
    painter = QPainter(image)
    try:
        canvas.render(painter.device())
    finally:
        painter.end()
    assert project.guides_x == [1.234]
    assert canvas.undo_stack.count() == 0
