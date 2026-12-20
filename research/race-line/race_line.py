"""Pure metric geometry for Race Lines, independent of canvas zoom and pixels."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, ceil, cos, hypot, pi, radians, sin

from rc_track_designer.model import ConnectorRef, Point, TrackElement, TrackProject

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).with_name("manual-snapshot")))
from legacy_line import RaceLine


class RaceLineTopologyError(ValueError):
    """Raised when a unique automatic Track Mode route cannot be derived."""


@dataclass(frozen=True)
class RaceLineAnalysis:
    samples: tuple[Point, ...]
    length: float
    status: str
    invalid_segments: tuple[int, ...] = ()


@dataclass(frozen=True)
class ReferenceSample:
    """One metric station of an ordered Track Mode reference route."""

    s: float
    point: Point
    tangent: Point
    normal: Point
    curvature: float
    width: float
    minimum_offset: float
    maximum_offset: float


@dataclass(frozen=True)
class ReferenceTrack:
    samples: tuple[ReferenceSample, ...]
    closed: bool
    length: float


def _distance(first: Point, second: Point) -> float:
    return hypot(second.x - first.x, second.y - first.y)


def _lerp(first: Point, second: Point, amount: float) -> Point:
    return Point(first.x + (second.x - first.x) * amount,
                 first.y + (second.y - first.y) * amount)


def _catmull_point(p0: Point, p1: Point, p2: Point, p3: Point,
                   amount: float) -> Point:
    """Evaluate one centripetal Catmull-Rom span from ``p1`` to ``p2``."""
    def next_time(value: float, first: Point, second: Point) -> float:
        return value + max(_distance(first, second), 1e-9) ** 0.5

    t0 = 0.0
    t1 = next_time(t0, p0, p1)
    t2 = next_time(t1, p1, p2)
    t3 = next_time(t2, p2, p3)
    value = t1 + (t2 - t1) * amount

    def timed_lerp(first: Point, second: Point,
                   first_time: float, second_time: float) -> Point:
        if abs(second_time - first_time) <= 1e-12:
            return first
        return _lerp(first, second,
                     (value - first_time) / (second_time - first_time))

    a1 = timed_lerp(p0, p1, t0, t1)
    a2 = timed_lerp(p1, p2, t1, t2)
    a3 = timed_lerp(p2, p3, t2, t3)
    b1 = timed_lerp(a1, a2, t0, t2)
    b2 = timed_lerp(a2, a3, t1, t3)
    return timed_lerp(b1, b2, t1, t2)


def _reflected(anchor: Point, neighbour: Point) -> Point:
    return Point(2 * anchor.x - neighbour.x, 2 * anchor.y - neighbour.y)


def smoothed_points(line: RaceLine, maximum_step: float = 0.04) -> list[Point]:
    """Return deterministic centripetal Catmull-Rom samples in metres.

    Centripetal parameterisation is used because it is substantially less
    prone to loops and overshoot than uniform Catmull-Rom for unevenly spaced
    user points. Every control point is interpolated.
    """
    points = [line.points[0]]
    points.extend(point for point in line.points[1:]
                  if _distance(point, points[-1]) > 1e-9)
    if line.closed and len(points) > 1 and _distance(points[0], points[-1]) <= 1e-9:
        points.pop()
    minimum = 3 if line.closed else 2
    if len(points) < minimum:
        return points
    if len(points) == 2:
        count = max(1, int(ceil(_distance(*points) / maximum_step)))
        return [_lerp(points[0], points[1], index / count)
                for index in range(count + 1)]

    segment_count = len(points) if line.closed else len(points) - 1
    result: list[Point] = []
    for index in range(segment_count):
        p1 = points[index]
        p2 = points[(index + 1) % len(points)]
        if line.closed:
            p0 = points[(index - 1) % len(points)]
            p3 = points[(index + 2) % len(points)]
        else:
            p0 = points[index - 1] if index else _reflected(p1, p2)
            p3 = (points[index + 2] if index + 2 < len(points)
                  else _reflected(p2, p1))
        count = min(250, max(8, int(ceil(_distance(p1, p2) / maximum_step))))
        for sample in range(count):
            result.append(_catmull_point(p0, p1, p2, p3, sample / count))
    result.append(result[0] if line.closed else points[-1])
    return result


def _hermite_point(first: Point, second: Point, first_tangent: Point,
                   second_tangent: Point, amount: float) -> Point:
    """Evaluate a cubic Hermite span with tangents in world metres."""
    squared = amount * amount
    cubed = squared * amount
    h00 = 2 * cubed - 3 * squared + 1
    h10 = cubed - 2 * squared + amount
    h01 = -2 * cubed + 3 * squared
    h11 = cubed - squared
    return Point(
        h00 * first.x + h10 * first_tangent.x
        + h01 * second.x + h11 * second_tangent.x,
        h00 * first.y + h10 * first_tangent.y
        + h01 * second.y + h11 * second_tangent.y,
    )


def _control_tangents(points: list[Point], closed: bool) -> list[Point]:
    """Create shared, length-limited tangents for a C1-continuous curve."""
    tangents: list[Point] = []
    count = len(points)
    for index, point in enumerate(points):
        if not closed and index == 0:
            previous, following = point, points[1]
            length = _distance(point, following)
        elif not closed and index == count - 1:
            previous, following = points[-2], point
            length = _distance(previous, point)
        else:
            previous = points[(index - 1) % count]
            following = points[(index + 1) % count]
            length = min(_distance(previous, point),
                         _distance(point, following))
        dx, dy = following.x - previous.x, following.y - previous.y
        magnitude = hypot(dx, dy)
        if magnitude <= 1e-12:
            tangents.append(Point(0.0, 0.0))
        else:
            # The conservative magnitude prevents distant or uneven controls
            # from dominating an otherwise short neighbouring span.
            tangents.append(Point(dx / magnitude * length,
                                  dy / magnitude * length))
    return tangents


def _hermite_samples(points: list[Point], closed: bool,
                     tangents: list[Point], scales: list[float],
                     maximum_step: float) -> tuple[list[Point], list[int]]:
    """Return samples and their originating control-span indices."""
    span_count = len(points) if closed else len(points) - 1
    result: list[Point] = []
    spans: list[int] = []
    for index in range(span_count):
        following = (index + 1) % len(points)
        first, second = points[index], points[following]
        count = min(250, max(8, int(ceil(
            _distance(first, second) / maximum_step
        ))))
        first_tangent = Point(tangents[index].x * scales[index],
                              tangents[index].y * scales[index])
        second_tangent = Point(tangents[following].x * scales[following],
                               tangents[following].y * scales[following])
        for sample in range(count):
            result.append(_hermite_point(
                first, second, first_tangent, second_tangent, sample / count,
            ))
            spans.append(index)
    result.append(result[0] if closed else points[-1])
    spans.append(span_count - 1)
    return result, spans


def corridor_smoothed_points(line: RaceLine, elements: list[TrackElement],
                             maximum_step: float = 0.04) -> list[Point]:
    """Smooth a Track Mode line while retaining track-edge clearance.

    Tangents are shared by adjacent spans.  When a sampled span leaves the
    driveable corridor, only tangents influencing that local span are reduced.
    This avoids both Catmull-Rom overshoot and point-wise projection kinks.
    """
    points = [line.points[0]]
    points.extend(point for point in line.points[1:]
                  if _distance(point, points[-1]) > 1e-9)
    if line.closed and len(points) > 1 and _distance(points[0], points[-1]) <= 1e-9:
        points.pop()
    minimum = 3 if line.closed else 2
    if len(points) < minimum:
        return points
    tangents = _control_tangents(points, line.closed)
    scales = [1.0] * len(points)
    previous_invalid: set[int] | None = None
    for _iteration in range(14):
        samples, spans = _hermite_samples(
            points, line.closed, tangents, scales, maximum_step,
        )
        invalid_spans = {
            span for point, span in zip(samples, spans)
            if not _point_has_track_clearance(point, elements)
        }
        if not invalid_spans:
            return samples
        affected: set[int] = set()
        for span in invalid_spans:
            affected.add(span)
            affected.add((span + 1) % len(points))
        for index in affected:
            scales[index] *= 0.55
        if invalid_spans == previous_invalid and all(
                scales[index] < 0.002 for index in affected):
            break
        previous_invalid = invalid_spans
    # Return the controlled limiting curve. Analysis will report any conflict
    # if even straight chords between the user's controls leave the corridor.
    return _hermite_samples(
        points, line.closed, tangents, scales, maximum_step,
    )[0]


def project_race_line_samples(project: TrackProject,
                              maximum_step: float = 0.04) -> list[Point]:
    """Samples exactly as displayed and measured for the current project."""
    line = project.race_line
    if line is None:
        return []
    if project.editor_mode == "normal" and line.source == "manual":
        elements = [item for item in project.elements
                    if item.element_type == "track"]
        if elements:
            return corridor_smoothed_points(line, elements, maximum_step)
    if project.editor_mode == "normal" and line.source == "automatic":
        try:
            reference = build_reference_track(project)
            controls: dict[int, float] = {}
            for point in line.points:
                index = min(
                    range(len(reference.samples)),
                    key=lambda item: _distance(point, reference.samples[item].point),
                )
                sample = reference.samples[index]
                controls[index] = (
                    (point.x - sample.point.x) * sample.normal.x
                    + (point.y - sample.point.y) * sample.normal.y
                )
            if not reference.closed:
                controls.setdefault(0, 0.0)
                controls.setdefault(len(reference.samples) - 1, 0.0)
            indices = sorted(controls)
            if len(indices) >= (3 if reference.closed else 2):
                offsets = _interpolate_station_offsets(
                    reference, indices, [controls[index] for index in indices],
                )
                points = _offset_positions(reference, offsets)
                if reference.closed:
                    points.append(points[0])
                return points
        except RaceLineTopologyError:
            pass
    return smoothed_points(line, maximum_step)


def polyline_length(points: list[Point] | tuple[Point, ...]) -> float:
    return sum(_distance(first, second)
               for first, second in zip(points, points[1:]))


def race_line_length(line: RaceLine) -> float:
    return polyline_length(smoothed_points(line))


def _ordered_track_elements(
    project: TrackProject,
) -> tuple[list[tuple[TrackElement, bool]], bool]:
    """Return the one unambiguous element chain and its closed state."""
    elements = [item for item in project.elements if item.element_type == "track"]
    if not elements:
        raise RaceLineTopologyError("No track elements are available.")
    element_ids = {item.id for item in elements}
    connector_peer: dict[ConnectorRef, ConnectorRef] = {}
    neighbours: dict[str, set[str]] = {item.id: set() for item in elements}
    for connection in project.connections:
        if (connection.first.element_id not in element_ids
                or connection.second.element_id not in element_ids):
            continue
        if (connection.first.endpoint not in {"start", "end"}
                or connection.second.endpoint not in {"start", "end"}):
            raise RaceLineTopologyError("The track topology is ambiguous.")
        connector_peer[connection.first] = connection.second
        connector_peer[connection.second] = connection.first
        neighbours[connection.first.element_id].add(connection.second.element_id)
        neighbours[connection.second.element_id].add(connection.first.element_id)

    visited: set[str] = set()
    pending = [elements[0].id]
    while pending:
        element_id = pending.pop()
        if element_id in visited:
            continue
        visited.add(element_id)
        pending.extend(neighbours[element_id] - visited)
    if visited != element_ids:
        raise RaceLineTopologyError("The track contains gaps or disconnected sections.")
    if any(len(items) > 2 for items in neighbours.values()):
        raise RaceLineTopologyError("The track contains a branch.")

    free_connectors = [
        ConnectorRef(item.id, endpoint)
        for item in elements
        for endpoint in ("start", "end")
        if ConnectorRef(item.id, endpoint) not in connector_peer
    ]
    closed = not free_connectors
    if not closed and len(free_connectors) != 2:
        raise RaceLineTopologyError("The track topology is ambiguous.")
    current = (free_connectors[0] if free_connectors
               else ConnectorRef(elements[0].id, "start"))
    ordered: list[tuple[TrackElement, bool]] = []
    traversed: set[str] = set()
    while True:
        element = project.element_by_id(current.element_id)
        if element is None or element.id in traversed:
            break
        traversed.add(element.id)
        reverse = current.endpoint == "end"
        ordered.append((element, reverse))
        exit_endpoint = "start" if reverse else "end"
        peer = connector_peer.get(ConnectorRef(element.id, exit_endpoint))
        if peer is None:
            break
        current = peer
    if traversed != element_ids:
        raise RaceLineTopologyError("The track order cannot be determined uniquely.")
    return ordered, closed


def _element_route_points(element: TrackElement, reverse: bool,
                          spacing: float = 0.45) -> list[Point]:
    """Return dense metric calculation samples, never editing controls."""
    if element.kind == "straight":
        count = max(1, int(ceil(element.length / spacing)))
        points = [_lerp(element.start, element.end_pose.point, index / count)
                  for index in range(count + 1)]
    else:
        arc_length = element.radius * radians(element.angle_deg)
        count = max(2, int(ceil(arc_length / spacing)),
                    int(ceil(element.angle_deg / 5.0)))
        turn = 1 if element.kind == "left" else -1
        heading = radians(element.heading_deg)
        center = Point(
            element.start.x - turn * element.radius * sin(heading),
            element.start.y + turn * element.radius * cos(heading),
        )
        start_radial = heading - turn * pi / 2
        points = []
        for index in range(count + 1):
            radial = start_radial + radians(element.signed_angle_deg) * index / count
            points.append(Point(center.x + element.radius * cos(radial),
                                center.y + element.radius * sin(radial)))
    return list(reversed(points)) if reverse else points


def _triangle_curvature(first: Point, middle: Point, last: Point) -> float:
    a, b, c = _distance(first, middle), _distance(middle, last), _distance(first, last)
    if min(a, b, c) <= 1e-9:
        return 0.0
    cross = ((middle.x - first.x) * (last.y - middle.y)
             - (middle.y - first.y) * (last.x - middle.x))
    return 2.0 * cross / (a * b * c)


def build_reference_track(project: TrackProject,
                          spacing: float = 0.45) -> ReferenceTrack:
    """Build a pixel-independent Frenet-like reference route in metres."""
    ordered_elements, closed = _ordered_track_elements(project)
    points: list[Point] = []
    widths: list[float] = []
    for element, reverse in ordered_elements:
        route = _element_route_points(element, reverse, spacing)
        if points and _distance(points[-1], route[0]) <= 1e-6:
            widths[-1] = min(widths[-1], element.width)
            route = route[1:]
        points.extend(route)
        widths.extend([element.width] * len(route))
    if closed and len(points) > 1 and _distance(points[0], points[-1]) <= 1e-6:
        widths[0] = min(widths[0], widths[-1])
        points.pop()
        widths.pop()
    if len(points) < (3 if closed else 2):
        raise RaceLineTopologyError("The track is too short for a Race Line.")

    stations = [0.0]
    for first, second in zip(points, points[1:]):
        stations.append(stations[-1] + _distance(first, second))
    total = stations[-1] + (_distance(points[-1], points[0]) if closed else 0.0)
    samples: list[ReferenceSample] = []
    count = len(points)
    for index, point in enumerate(points):
        previous = points[(index - 1) % count] if closed or index else points[index]
        following = (points[(index + 1) % count]
                     if closed or index + 1 < count else points[index])
        dx, dy = following.x - previous.x, following.y - previous.y
        magnitude = hypot(dx, dy)
        if magnitude <= 1e-12:
            tangent = Point(1.0, 0.0)
        else:
            tangent = Point(dx / magnitude, dy / magnitude)
        normal = Point(-tangent.y, tangent.x)
        curvature = (0.0 if (not closed and index in {0, count - 1})
                     else _triangle_curvature(previous, point, following))
        clearance = min(0.15, max(0.05, widths[index] * 0.05))
        lateral = max(0.0, widths[index] / 2 - clearance)
        samples.append(ReferenceSample(
            stations[index], point, tangent, normal, curvature, widths[index],
            -lateral, lateral,
        ))
    return ReferenceTrack(tuple(samples), closed, total)


def _simplification_distance(point: Point, first: Point, second: Point) -> float:
    dx, dy = second.x - first.x, second.y - first.y
    length_squared = dx * dx + dy * dy
    if length_squared <= 1e-15:
        return _distance(point, first)
    amount = max(0.0, min(1.0, (
        (point.x - first.x) * dx + (point.y - first.y) * dy
    ) / length_squared))
    return _distance(point, Point(first.x + amount * dx,
                                  first.y + amount * dy))


def _simplify_open(points: list[Point], tolerance: float) -> list[Point]:
    """Ramer-Douglas-Peucker simplification in metric world coordinates."""
    if len(points) <= 2:
        return list(points)
    first, last = points[0], points[-1]
    distances = [
        _simplification_distance(point, first, last)
        for point in points[1:-1]
    ]
    largest = max(distances, default=0.0)
    if largest <= tolerance:
        return [first, last]
    split = distances.index(largest) + 1
    return (_simplify_open(points[:split + 1], tolerance)[:-1]
            + _simplify_open(points[split:], tolerance))


def _simplify_route(points: list[Point], closed: bool,
                    tolerance: float) -> list[Point]:
    """Simplify an open path or a closed ring without losing its seam."""
    if not closed:
        return _simplify_open(points, tolerance)
    ring = list(points)
    if len(ring) > 1 and _distance(ring[0], ring[-1]) <= 1e-6:
        ring.pop()
    if len(ring) <= 3:
        return ring
    # A closed RDP path cannot use identical first/last endpoints. Split the
    # ring at the point farthest from a deterministic seam and simplify both
    # halves independently.
    split = max(range(1, len(ring)), key=lambda index: _distance(ring[0], ring[index]))
    first_half = _simplify_open(ring[:split + 1], tolerance)
    second_half = _simplify_open(ring[split:] + [ring[0]], tolerance)
    return first_half[:-1] + second_half[:-1]


def _offset_positions(reference: ReferenceTrack,
                      offsets: list[float]) -> list[Point]:
    return [Point(sample.point.x + sample.normal.x * offset,
                  sample.point.y + sample.normal.y * offset)
            for sample, offset in zip(reference.samples, offsets)]


def _curvature_energy(reference: ReferenceTrack,
                      offsets: list[float]) -> float:
    """Deterministic geometric objective; lower means wider and smoother."""
    points = _offset_positions(reference, offsets)
    count = len(points)
    indices = range(count) if reference.closed else range(1, count - 1)
    curvatures: list[tuple[int, float, float]] = []
    energy = 0.0
    for index in indices:
        previous = points[(index - 1) % count]
        current = points[index]
        following = points[(index + 1) % count]
        local_length = (_distance(previous, current)
                        + _distance(current, following)) / 2
        curvature = _triangle_curvature(previous, current, following)
        curvatures.append((index, curvature, local_length))
        energy += curvature * curvature * max(local_length, 0.05)
    for item, previous_item in zip(curvatures[1:], curvatures[:-1]):
        delta = item[1] - previous_item[1]
        energy += 0.18 * delta * delta / max(
            (item[2] + previous_item[2]) / 2, 0.05
        )
    if reference.closed and len(curvatures) > 1:
        delta = curvatures[0][1] - curvatures[-1][1]
        energy += 0.18 * delta * delta / max(
            (curvatures[0][2] + curvatures[-1][2]) / 2, 0.05
        )
    # A small second-difference term suppresses alternating lateral movement
    # without forcing the solution back onto the centreline.
    for index in indices:
        second_difference = (
            offsets[(index - 1) % count] - 2 * offsets[index]
            + offsets[(index + 1) % count]
        )
        energy += 0.012 * second_difference * second_difference
    return energy


def _offset_point(reference: ReferenceTrack, offsets: list[float],
                  index: int) -> Point:
    sample = reference.samples[index % len(reference.samples)]
    offset = offsets[index % len(offsets)]
    return Point(sample.point.x + sample.normal.x * offset,
                 sample.point.y + sample.normal.y * offset)


def _curvature_component(reference: ReferenceTrack, offsets: list[float],
                         index: int) -> tuple[float, float] | None:
    count = len(reference.samples)
    if not reference.closed and not 0 < index < count - 1:
        return None
    previous = _offset_point(reference, offsets, index - 1)
    current = _offset_point(reference, offsets, index)
    following = _offset_point(reference, offsets, index + 1)
    local_length = (_distance(previous, current)
                    + _distance(current, following)) / 2
    return _triangle_curvature(previous, current, following), local_length


def _local_curvature_energy(reference: ReferenceTrack, offsets: list[float],
                            center: int) -> float:
    """Energy terms affected by one offset, evaluated in constant time."""
    count = len(reference.samples)
    if reference.closed:
        indices = sorted({(center + delta) % count for delta in range(-3, 4)})
    else:
        indices = list(range(max(0, center - 3), min(count, center + 4)))
    components = {
        index: _curvature_component(reference, offsets, index)
        for index in indices
    }
    energy = 0.0
    for index, component in components.items():
        if component is None:
            continue
        curvature, local_length = component
        energy += curvature * curvature * max(local_length, 0.05)
        previous_index = (index - 1) % count
        previous = components.get(previous_index)
        if previous is None:
            previous = _curvature_component(reference, offsets, previous_index)
        if previous is not None:
            delta = curvature - previous[0]
            energy += 0.18 * delta * delta / max(
                (local_length + previous[1]) / 2, 0.05
            )
        if reference.closed or 0 < index < count - 1:
            second_difference = (
                offsets[(index - 1) % count] - 2 * offsets[index]
                + offsets[(index + 1) % count]
            )
            energy += 0.012 * second_difference * second_difference
    return energy


def _optimisation_station_indices(reference: ReferenceTrack) -> list[int]:
    """Choose 20-50 controls, biased towards curvature transitions."""
    count = len(reference.samples)
    target = max(20, min(28, int(ceil(reference.length / 2.0))))
    target = min(target, count)
    mandatory = {0}
    if not reference.closed:
        mandatory.add(count - 1)
    for index in range(1, count - 1):
        before = reference.samples[index - 1].curvature
        current = reference.samples[index].curvature
        following = reference.samples[index + 1].curvature
        if ((abs(current) > 1e-4) != (abs(before) > 1e-4)
                or current * before < -1e-6
                or abs(following - before) > 0.08):
            mandatory.add(index)
    scores = []
    for index, sample in enumerate(reference.samples):
        previous = reference.samples[(index - 1) % count].curvature
        score = 1.0 + 7.0 * abs(sample.curvature) + 5.0 * abs(sample.curvature - previous)
        scores.append(score)
    cumulative = [0.0]
    for score in scores[1:]:
        cumulative.append(cumulative[-1] + score)
    total = cumulative[-1] or 1.0
    for station in range(target):
        wanted = total * station / max(1, target - (0 if reference.closed else 1))
        mandatory.add(min(range(count), key=lambda index: abs(cumulative[index] - wanted)))
    indices = sorted(mandatory)
    if len(indices) > target:
        protected = {0, count - 1} if not reference.closed else {0}
        optional = [item for item in indices if item not in protected]
        optional.sort(key=lambda item: scores[item], reverse=True)
        indices = sorted(protected | set(optional[:target - len(protected)]))
    return indices


def _interpolate_station_offsets(reference: ReferenceTrack,
                                 indices: list[int],
                                 values: list[float]) -> list[float]:
    """Interpolate station offsets continuously and within local bounds."""
    count = len(reference.samples)
    result = [0.0] * count
    spans = len(indices) if reference.closed else len(indices) - 1
    def station_slope(position: int) -> float:
        if not reference.closed and position == 0:
            return ((values[1] - values[0])
                    / max(1, indices[1] - indices[0]))
        if not reference.closed and position == len(indices) - 1:
            return ((values[-1] - values[-2])
                    / max(1, indices[-1] - indices[-2]))
        previous_position = (position - 1) % len(indices)
        following_position = (position + 1) % len(indices)
        previous_index = indices[previous_position]
        following_index = indices[following_position]
        if reference.closed:
            if previous_position > position:
                previous_index -= count
            if following_position < position:
                following_index += count
        return ((values[following_position] - values[previous_position])
                / max(1, following_index - previous_index))

    for position in range(spans):
        first = indices[position]
        second = indices[(position + 1) % len(indices)]
        distance = (second - first) % count if reference.closed else second - first
        if distance <= 0:
            distance += count
        for step_index in range(distance + 1):
            index = (first + step_index) % count
            amount = step_index / distance
            squared, cubed = amount * amount, amount * amount * amount
            first_value = values[position]
            second_value = values[(position + 1) % len(values)]
            first_tangent = station_slope(position) * distance
            second_tangent = station_slope(
                (position + 1) % len(values)
            ) * distance
            value = ((2 * cubed - 3 * squared + 1) * first_value
                     + (cubed - 2 * squared + amount) * first_tangent
                     + (-2 * cubed + 3 * squared) * second_value
                     + (cubed - squared) * second_tangent)
            sample = reference.samples[index]
            result[index] = max(sample.minimum_offset,
                                min(sample.maximum_offset, value))
    return result


def _race_geometry_objective(reference: ReferenceTrack,
                             offsets: list[float]) -> float:
    """Score actual geometry: peaks dominate, then bending and variation."""
    points = _offset_positions(reference, offsets)
    count = len(points)
    indices = range(count) if reference.closed else range(1, count - 1)
    curvatures: list[tuple[float, float]] = []
    for index in indices:
        previous = points[(index - 1) % count]
        following = points[(index + 1) % count]
        local_length = (_distance(previous, points[index])
                        + _distance(points[index], following)) / 2
        curvatures.append((
            _triangle_curvature(previous, points[index], following),
            max(local_length, 0.05),
        ))
    if not curvatures:
        return 0.0
    absolute = sorted(abs(value) for value, _length in curvatures)
    high = absolute[max(0, int(len(absolute) * 0.9) - 1)]
    peak = absolute[-1]
    bending = sum(value * value * length for value, length in curvatures)
    variation = sum(
        (second[0] - first[0]) ** 2 / max((first[1] + second[1]) / 2, 0.05)
        for first, second in zip(curvatures, curvatures[1:])
    )
    if reference.closed:
        first, second = curvatures[-1], curvatures[0]
        variation += ((second[0] - first[0]) ** 2
                      / max((first[1] + second[1]) / 2, 0.05))
    direction_changes = sum(
        1 for first, second in zip(curvatures, curvatures[1:])
        if first[0] * second[0] < -1e-4
    )
    return (60.0 * peak * peak + 20.0 * high * high
            + bending + 0.20 * variation + 0.015 * direction_changes)


def optimise_lateral_offsets(reference: ReferenceTrack) -> list[float]:
    """Deterministic station/block optimisation of the interpolated geometry."""
    count = len(reference.samples)
    seed = [0.0] * count
    signs = [1 if sample.curvature > 1e-4
             else -1 if sample.curvature < -1e-4 else 0
             for sample in reference.samples]
    runs: list[list[int]] = []
    index = 0
    while index < count:
        if signs[index] == 0:
            index += 1
            continue
        sign = signs[index]
        run: list[int] = []
        while index < count and signs[index] == sign:
            run.append(index)
            index += 1
        runs.append(run)
    if (reference.closed and len(runs) > 1 and runs[0][0] == 0
            and runs[-1][-1] == count - 1
            and signs[runs[0][0]] == signs[runs[-1][0]]):
        runs[0] = runs[-1] + runs[0]
        runs.pop()
    for run in runs:
        sign = signs[run[0]]
        full_loop = reference.closed and len(run) == count
        for position, sample_index in enumerate(run):
            sample = reference.samples[sample_index]
            lateral = (sample.maximum_offset - sample.minimum_offset) / 2
            if full_loop:
                profile = -1.0
            else:
                amount = position / max(1, len(run) - 1)
                profile = -cos(2 * pi * amount)
            seed[sample_index] = sign * profile * 0.78 * lateral
    seed_peak = max((abs(value) for value in seed), default=0.0)
    for _pass in range(10):
        spread = list(seed)
        spreadable = range(count) if reference.closed else range(1, count - 1)
        for sample_index in spreadable:
            spread[sample_index] = (
                seed[(sample_index - 1) % count] + 2 * seed[sample_index]
                + seed[(sample_index + 1) % count]
            ) / 4
        seed = spread
    spread_peak = max((abs(value) for value in seed), default=0.0)
    if spread_peak > 1e-9 and seed_peak > spread_peak:
        scale = seed_peak / spread_peak
        seed = [
            max(sample.minimum_offset, min(sample.maximum_offset, value * scale))
            for sample, value in zip(reference.samples, seed)
        ]
    radius_seed: list[float] = []
    for sample in reference.samples:
        influence = 0.0
        for curved in reference.samples:
            sign = (1.0 if curved.curvature > 1e-4
                    else -1.0 if curved.curvature < -1e-4 else 0.0)
            if sign == 0.0:
                continue
            distance = abs(sample.s - curved.s)
            if reference.closed:
                distance = min(distance, reference.length - distance)
            influence += sign * pow(2.718281828, -(distance / 4.0) ** 2)
        direction = -1.0 if influence > 1e-6 else 1.0 if influence < -1e-6 else 0.0
        lateral = (sample.maximum_offset - sample.minimum_offset) / 2
        radius_seed.append(direction * 0.78 * lateral)
    indices = _optimisation_station_indices(reference)
    initialisations = [
        [0.0] * len(indices),
        [seed[index] for index in indices],
        [-seed[index] for index in indices],
        [radius_seed[index] for index in indices],
    ]
    candidates = []
    for values in initialisations:
        offsets = _interpolate_station_offsets(reference, indices, values)
        candidates.append((_race_geometry_objective(reference, offsets), values))
    _energy, stations = min(candidates, key=lambda item: item[0])
    stations = list(stations)
    maximum_lateral = max(
        (sample.maximum_offset - sample.minimum_offset) / 2
        for sample in reference.samples
    )
    step = min(0.35, max(0.04, maximum_lateral * 0.45))
    best_offsets = _interpolate_station_offsets(reference, indices, stations)
    best_energy = _race_geometry_objective(reference, best_offsets)
    adjustable = range(len(indices))
    for _iteration in range(6):
        improved = False
        # Single stations and overlapping three-station blocks allow both
        # local apex changes and coherent corner-entry/exit movement.
        blocks = [[index] for index in adjustable]
        blocks += [
            [((center + delta) % len(indices)) for delta in (-1, 0, 1)]
            for center in adjustable
        ]
        for block in blocks:
            if not reference.closed:
                block = [item for item in block if 0 <= item < len(indices)]
            if not block:
                continue
            original = [stations[item] for item in block]
            accepted = None
            for direction in (-1.0, 1.0):
                for item, value in zip(block, original):
                    sample = reference.samples[indices[item]]
                    stations[item] = max(
                        sample.minimum_offset,
                        min(sample.maximum_offset, value + direction * step),
                    )
                offsets = _interpolate_station_offsets(reference, indices, stations)
                energy = _race_geometry_objective(reference, offsets)
                if energy < best_energy - 1e-7:
                    accepted = ([stations[item] for item in block], offsets, energy)
                for item, value in zip(block, original):
                    stations[item] = value
            if accepted is not None:
                values, best_offsets, best_energy = accepted
                for item, value in zip(block, values):
                    stations[item] = value
                improved = True
        step *= 0.68 if improved else 0.5
        if step < 0.006:
            break
    return best_offsets


def _simplify_open_indices(points: list[Point], first: int, last: int,
                           tolerance: float) -> list[int]:
    if last - first <= 1:
        return [first, last]
    distances = [
        _simplification_distance(points[index], points[first], points[last])
        for index in range(first + 1, last)
    ]
    largest = max(distances, default=0.0)
    if largest <= tolerance:
        return [first, last]
    split = distances.index(largest) + first + 1
    return (_simplify_open_indices(points, first, split, tolerance)[:-1]
            + _simplify_open_indices(points, split, last, tolerance))


def _simplified_control_indices(points: list[Point], closed: bool,
                                tolerance: float) -> list[int]:
    if not closed:
        return _simplify_open_indices(points, 0, len(points) - 1, tolerance)
    split = max(range(1, len(points)),
                key=lambda index: _distance(points[0], points[index]))
    first = _simplify_open_indices(points, 0, split, tolerance)
    wrapped = points[split:] + [points[0]]
    second_local = _simplify_open_indices(wrapped, 0, len(wrapped) - 1, tolerance)
    second = [split + index for index in second_local[:-1]]
    return sorted(set(first[:-1] + second))


def _clearance_for_width(width: float) -> float:
    return min(0.15, max(0.05, width * 0.05))


def _point_has_track_clearance(point: Point,
                               elements: list[TrackElement]) -> bool:
    return any(
        _distance_to_element_centerline(point, element)
        <= element.width / 2 - _clearance_for_width(element.width) + 1e-6
        for element in elements
    )


def _invalid_control_spans(line: RaceLine,
                           elements: list[TrackElement]) -> set[int]:
    points = line.points
    count = len(points)
    span_count = count if line.closed else count - 1
    invalid: set[int] = set()
    samples = smoothed_points(line)
    offset = 0
    for index in range(span_count):
        amount = min(250, max(8, int(ceil(
            _distance(points[index], points[(index + 1) % count]) / 0.04
        ))))
        if any(not _point_has_track_clearance(point, elements)
               for point in samples[offset:offset + amount + 1]):
            invalid.add(index)
        offset += amount
    return invalid


def _refine_controls_locally(points: list[Point], closed: bool,
                             elements: list[TrackElement],
                             tolerance: float = 0.14) -> RaceLine | None:
    indices = _simplified_control_indices(points, closed, tolerance)
    minimum = 3 if closed else 2
    if len(indices) < minimum:
        indices = list(range(minimum))
    for _iteration in range(20):
        indices = sorted(set(indices))
        line = RaceLine([points[index] for index in indices], closed=closed,
                        source="automatic")
        invalid_spans = _invalid_control_spans(line, elements)
        if not invalid_spans:
            return line
        additions: set[int] = set()
        for span in invalid_spans:
            first = indices[span]
            second = indices[(span + 1) % len(indices)]
            if second > first:
                if second - first > 1:
                    additions.add((first + second) // 2)
            elif closed:
                distance = len(points) - first + second
                if distance > 1:
                    additions.add((first + distance // 2) % len(points))
        if not additions:
            return None
        indices.extend(additions)
    return None


def automatic_race_line(project: TrackProject) -> RaceLine:
    """Optimise a smooth editable line within one unique Track Mode chain."""
    elements = [item for item in project.elements if item.element_type == "track"]
    reference = build_reference_track(project)
    offsets = optimise_lateral_offsets(reference)
    optimised = _offset_positions(reference, offsets)
    candidate = _refine_controls_locally(
        optimised, reference.closed, elements,
        tolerance=max(0.14, min(0.24, min(item.width for item in elements) * 0.12)),
    )
    if candidate is None:
        raise RaceLineTopologyError(
            "The optimized Race Line could not be simplified without leaving the track corridor."
        )
    return candidate


def _distance_to_segment(point: Point, first: Point, second: Point) -> float:
    dx, dy = second.x - first.x, second.y - first.y
    length_squared = dx * dx + dy * dy
    if length_squared <= 1e-15:
        return _distance(point, first)
    amount = max(0.0, min(1.0, (
        (point.x - first.x) * dx + (point.y - first.y) * dy
    ) / length_squared))
    return _distance(point, Point(first.x + amount * dx, first.y + amount * dy))


def _distance_to_element_centerline(point: Point, element: TrackElement) -> float:
    if element.kind == "straight":
        return _distance_to_segment(point, element.start, element.end_pose.point)
    heading = radians(element.heading_deg)
    turn = 1 if element.kind == "left" else -1
    center = Point(
        element.start.x - turn * element.radius * sin(heading),
        element.start.y + turn * element.radius * cos(heading),
    )
    start_radial = heading - turn * pi / 2
    radial = atan2(point.y - center.y, point.x - center.x)
    progress = ((radial - start_radial) % (2 * pi)
                if turn > 0 else (start_radial - radial) % (2 * pi))
    if progress <= radians(element.angle_deg) + 1e-12:
        return abs(hypot(point.x - center.x, point.y - center.y)
                   - element.radius)
    return min(_distance(point, element.start),
               _distance(point, element.end_pose.point))


def _inside_track_element(point: Point, element: TrackElement) -> bool:
    return _distance_to_element_centerline(point, element) <= element.width / 2 + 1e-6


def _inside_polygon(point: Point, polygon: list[Point]) -> bool:
    inside = False
    previous = polygon[-1]
    for current in polygon:
        if ((current.y > point.y) != (previous.y > point.y)
                and point.x < (previous.x - current.x)
                * (point.y - current.y) / (previous.y - current.y) + current.x):
            inside = not inside
        previous = current
    return inside


def _inside_restricted(point: Point, item) -> bool:
    angle = radians(-item.heading_deg)
    dx, dy = point.x - item.center.x, point.y - item.center.y
    local = Point(dx * cos(angle) - dy * sin(angle),
                  dx * sin(angle) + dy * cos(angle))
    if item.kind == "restricted_circle":
        return hypot(local.x, local.y) < item.length / 2 - 1e-6
    if item.kind == "restricted_rectangle":
        return (abs(local.x) < item.length / 2 - 1e-6
                and abs(local.y) < item.width / 2 - 1e-6)
    if item.kind == "restricted_polygon":
        return _inside_polygon(local, item.points)
    return False


def analyse_race_line(project: TrackProject) -> RaceLineAnalysis | None:
    line = project.race_line
    if line is None:
        return None
    samples = project_race_line_samples(project)
    invalid: set[int] = set()
    if project.editor_mode == "normal":
        tracks = [item for item in project.elements if item.element_type == "track"]
        for index, point in enumerate(samples[:-1]):
            if not _point_has_track_clearance(point, tracks):
                invalid.add(index)
        status = "invalid" if invalid else "valid"
    else:
        areas = [item for item in project.planning_objects
                 if item.kind.startswith("restricted_")]
        boundaries = [item for item in project.elements
                      if item.element_type == "boundary"]
        for index, point in enumerate(samples[:-1]):
            if any(_inside_restricted(point, area) for area in areas):
                invalid.add(index)
                continue
            for boundary in boundaries:
                if (_distance_to_element_centerline(point, boundary)
                        <= boundary.width / 2):
                    invalid.add(index)
                    break
        # Barrier chains do not necessarily describe a unique inside/outside
        # region. We can prove collisions, but otherwise deliberately report
        # that complete containment has not been established.
        status = "invalid" if invalid else "unchecked"
    return RaceLineAnalysis(tuple(samples), polyline_length(samples), status,
                            tuple(sorted(invalid)))
