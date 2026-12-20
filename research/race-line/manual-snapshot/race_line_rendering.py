"""Qt rendering and hit testing for the metric Race Line geometry."""

from __future__ import annotations

from collections.abc import Callable
from math import hypot

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPen

from .model import Point, TrackProject
from .race_line import RaceLineAnalysis, analyse_race_line


PointMapper = Callable[[Point], QPointF]


def race_line_path(analysis: RaceLineAnalysis, map_point: PointMapper) -> QPainterPath:
    path = QPainterPath()
    if not analysis.samples:
        return path
    path.moveTo(map_point(analysis.samples[0]))
    for point in analysis.samples[1:]:
        path.lineTo(map_point(point))
    return path


def draw_race_line(
    painter: QPainter,
    project: TrackProject,
    map_point: PointMapper,
    units_per_metre: float,
    *,
    selected: bool = False,
    show_controls: bool = False,
    grayscale: bool = False,
) -> RaceLineAnalysis | None:
    line = project.race_line
    if line is None or not line.visible:
        return None
    analysis = analyse_race_line(project)
    if analysis is None or len(analysis.samples) < 2:
        return analysis
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    path = race_line_path(analysis, map_point)
    color = QColor("#303030" if grayscale else "#69c9ff")
    glow = QColor("#707070" if grayscale else "#2b9ed8")
    glow.setAlpha(90)
    width = max(1.5, min(4.0, units_per_metre * 0.045))
    painter.setPen(QPen(glow, width + 3.0, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(path)
    painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(path)
    if analysis.invalid_segments:
        painter.setPen(QPen(QColor("#d72d35"), width + 1.5,
                            Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        for index in analysis.invalid_segments:
            if index + 1 < len(analysis.samples):
                painter.drawLine(map_point(analysis.samples[index]),
                                 map_point(analysis.samples[index + 1]))
    if selected:
        painter.setPen(QPen(QColor("#ffb020"), width + 2,
                            Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(path)
    if show_controls:
        painter.setPen(QPen(QColor("#101214"), 1))
        painter.setBrush(QColor("#69c9ff"))
        for point in line.points:
            painter.drawEllipse(map_point(point), 4.5, 4.5)
    painter.restore()
    return analysis


def race_line_hit_test(project: TrackProject, position: QPointF,
                       map_point: PointMapper, tolerance_px: float = 7.0) -> bool:
    analysis = analyse_race_line(project)
    if analysis is None or not project.race_line or not project.race_line.visible:
        return False
    path = race_line_path(analysis, map_point)
    stroker = QPainterPathStroker()
    stroker.setWidth(tolerance_px * 2)
    return stroker.createStroke(path).contains(position)


def race_line_control_at(project: TrackProject, position: QPointF,
                         map_point: PointMapper,
                         tolerance_px: float = 9.0) -> int | None:
    line = project.race_line
    if line is None or not line.visible:
        return None
    candidates = [
        (hypot(map_point(point).x() - position.x(),
               map_point(point).y() - position.y()), index)
        for index, point in enumerate(line.points)
    ]
    candidates = [item for item in candidates if item[0] <= tolerance_px]
    return min(candidates)[1] if candidates else None
