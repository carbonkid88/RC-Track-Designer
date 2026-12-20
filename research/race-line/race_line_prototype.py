"""Standalone experimental Track Mode racing line. No editor integration."""

from bisect import bisect_right
from dataclasses import dataclass
from math import ceil, radians

from rc_track_designer.model import Point, TrackProject
from race_line import (
    RaceLineTopologyError, _clearance_for_width, _distance,
    _distance_to_element_centerline, _element_route_points,
    _lerp, _ordered_track_elements, _triangle_curvature, build_reference_track,
    polyline_length,
)


@dataclass(frozen=True)
class Bend:
    start: float
    end: float
    turn: float
    width: float


@dataclass(frozen=True)
class Prototype:
    controls: tuple[Point, ...]
    samples: tuple[Point, ...]
    groups: tuple[tuple[Bend, ...], ...]
    score: float


def _route_sections(project):
    sections = []
    station = 0.0
    ordered, closed = _ordered_track_elements(project)
    for element, reverse in ordered:
        end = station + polyline_length(_element_route_points(element, reverse))
        turn = (0.0 if element.kind == "straight" else
                radians(element.signed_angle_deg) * (-1 if reverse else 1))
        sections.append((Bend(station, end, turn, element.width), element))
        station = end
    return sections, closed


def _groups(sections, closed):
    bends = []
    total = sections[-1][0].end
    for section, _ in sections:
        if not section.turn:
            continue
        if (bends and bends[-1].turn * section.turn > 0
                and abs(bends[-1].end - section.start) < 1e-6):
            previous = bends.pop()
            section = Bend(previous.start, section.end, previous.turn + section.turn,
                           min(previous.width, section.width))
        bends.append(section)
    if not bends:
        return ()
    groups = [[bends[0]]]
    for bend in bends[1:]:
        previous = groups[-1][-1]
        if bend.start - previous.end <= 1.5 * min(bend.width, previous.width):
            groups[-1].append(bend)
        else:
            groups.append([bend])
    if closed and total - bends[-1].end + bends[0].start <= 1.5 * min(
            bends[0].width, bends[-1].width):
        if len(groups) > 1:
            groups = groups[1:-1] + [groups[-1] + groups[0]]
    return tuple(tuple(group) for group in groups)


def _guides(group, style, total):
    depth, apex_fraction, outside = style
    unwrapped = []
    shift = 0.0
    for bend in group:
        if unwrapped and bend.start + shift < unwrapped[-1].start:
            shift += total
        unwrapped.append(Bend(bend.start + shift, bend.end + shift, bend.turn, bend.width))
    for i, bend in enumerate(unwrapped):
        sign = 1 if bend.turn > 0 else -1
        room = bend.width / 2 - _clearance_for_width(bend.width)
        if i == 0:
            yield bend.start - 0.6 * bend.width, -sign * outside * room
        yield bend.start + apex_fraction * (bend.end - bend.start), sign * depth * room
        if i + 1 == len(unwrapped):
            yield bend.end + 0.6 * bend.width, -sign * outside * room
        else:
            following = unwrapped[i + 1]
            if following.turn * bend.turn < 0:
                yield (bend.end + following.start) / 2, 0.0


def metric_samples(points, step=0.15):
    length = polyline_length(points)
    count = max(1, ceil(length / step))
    result = [points[0]]
    travelled = 0.0
    for first, last in zip(points, points[1:]):
        span = _distance(first, last)
        while len(result) < count and length * len(result) / count <= travelled + span:
            target = length * len(result) / count
            result.append(_lerp(first, last, (target - travelled) / span))
        travelled += span
    return result + [points[-1]]


def generate_prototype(project: TrackProject) -> Prototype:
    if project.editor_mode != "normal":
        raise RaceLineTopologyError("The prototype requires Track Mode.")
    sections, closed = _route_sections(project)
    groups = _groups(sections, closed)
    reference = build_reference_track(project)
    total = reference.length
    refs = list(reference.samples)
    stations = [sample.s for sample in refs]
    ends = [section.end for section, _ in sections]
    if closed:
        refs.append(refs[0])
        stations.append(total)

    def world(s, offset):
        i = min(len(stations) - 2, bisect_right(stations, s) - 1)
        fraction = (s - stations[i]) / (stations[i + 1] - stations[i])
        point = _lerp(refs[i].point, refs[i + 1].point, fraction)
        normal = _lerp(refs[i].normal, refs[i + 1].normal, fraction)
        return Point(point.x + normal.x * offset, point.y + normal.y * offset)

    def candidate(styles):
        guides = {}
        for group, style in zip(groups, styles):
            for s, offset in _guides(group, style, total):
                if closed:
                    s %= total
                elif not 0 < s < total:
                    continue
                key = round(s, 7) if not closed else round(s, 7) % total
                if key not in guides or abs(offset) > abs(guides[key]):
                    guides[key] = offset
        if not closed:
            guides.update({0.0: 0.0, total: 0.0})
        elif len(guides) < 3:
            for fraction in (0, 1/3, 2/3):
                guides.setdefault(total * fraction, 0.0)
        knots = sorted(guides)
        controls = tuple(world(s, guides[s]) for s in knots)
        samples = []
        targets = knots[1:] + ([knots[0]] if closed else [])
        for start, target in zip(knots, targets):
            first = guides[start]
            last = guides[target]
            end = target + total if target < start else target
            count = max(1, ceil((end - start) / 0.035))
            for i in range(count):
                fraction = i / count
                s = (start + (end - start) * fraction)
                if closed:
                    s %= total
                blend = fraction * fraction * (3 - 2 * fraction)
                point = world(s, first + blend * (last - first))
                index = min(len(sections) - 1, bisect_right(ends, s))
                section, element = sections[index]
                allowed = section.width / 2 - _clearance_for_width(section.width)
                if _distance_to_element_centerline(point, element) > allowed + 1e-6:
                    return None
                samples.append(point)
        samples.append(samples[0] if closed else controls[-1])
        length = polyline_length(samples)
        metric = metric_samples(samples)
        if closed:
            metric.append(metric[1])
        curvature = [_triangle_curvature(a, b, c)
                     for a, b, c in zip(metric, metric[1:], metric[2:])]
        step = length / (len(metric) - 1 - int(closed))
        score = length + step * sum(
            0.07 * k ** 2 + 0.12 * max(0, abs(k) - 1.0) ** 2 for k in curvature
        )
        previous = curvature[-1:] + curvature[:-1] if closed else curvature[:-1]
        following = curvature if closed else curvature[1:]
        score += 0.012 * sum((a - b) ** 2 / step for a, b in zip(previous, following))
        return Prototype(controls, tuple(samples), groups, score)

    styles = [(0.70, 0.50, 0.12), (0.55, 0.42, 0.03), (0.55, 0.58, 0.03),
              (0.38, 0.50, 0.0), (0.16, 0.50, 0.0)]
    starts = [[style] * len(groups) for style in styles]
    feasible = [(result, choices) for choices in starts
                if (result := candidate(choices)) is not None]
    if not feasible:
        raise RaceLineTopologyError("No prototype candidate satisfies the local track corridor.")
    best, choices = min(feasible, key=lambda item: item[0].score)
    for index in range(len(groups)):
        for style in styles:
            trial = choices.copy()
            trial[index] = style
            result = candidate(trial)
            if result is not None and result.score < best.score - 1e-6:
                best, choices = result, trial
    return best
