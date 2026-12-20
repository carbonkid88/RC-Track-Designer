"""Reproduce the prototype comparison without writing any project files."""

import argparse
from pathlib import Path
from statistics import mean
from time import perf_counter

from race_line import (
    RaceLine, _element_route_points, _triangle_curvature, automatic_race_line,
    build_reference_track, polyline_length, project_race_line_samples,
)
from race_line_prototype import generate_prototype, metric_samples
from rc_track_designer.storage import load_project


def write_svg(path, project, lines):
    def trace(points, color, width, dash=""):
        coords = " ".join(f"{p.x:.4f},{project.hall_width - p.y:.4f}" for p in points)
        return (f'<polyline points="{coords}" fill="none" stroke="{color}" '
                f'stroke-width="{width}" stroke-dasharray="{dash or "none"}"/>')

    content = [trace(_element_route_points(e, False, spacing=0.05), "#c3c6c8", e.width)
               for e in project.elements]
    content += [trace(*line) for line in lines]
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" '
        f'viewBox="-0.5 -0.5 {project.hall_length + 1} {project.hall_width + 1}">'
        '<rect x="-100" y="-100" width="2000" height="2000" fill="#fafafa"/>'
        + "\n".join(content) + "</svg>", encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    project = load_project(args.project)
    project.race_line = RaceLine.from_dict(project.legacy_race_line)
    manual = project_race_line_samples(project)
    manual_count = len(project.race_line.points)
    reference = build_reference_track(project)
    center = [s.point for s in reference.samples]
    if reference.closed:
        center.append(center[0])
    start = perf_counter()
    project.race_line = automatic_race_line(project)
    auto = project_race_line_samples(project)
    auto_time = perf_counter() - start
    start = perf_counter()
    prototype = generate_prototype(project)
    prototype_time = perf_counter() - start
    args.output.mkdir(parents=True, exist_ok=True)
    lines = [(center, "#565b60", .045, ".19 .12"), (auto, "#f18a13", .075),
             (manual, "#299ee5", .075), (prototype.samples, "#148449", .075)]
    for name, selection in (("compare", lines), ("manual", lines[2:3]),
                            ("prototype", lines[3:])):
        write_svg(args.output / f"{name}.svg", project, selection)
    for name, points, count, elapsed in (
        ("center", center, 0, 0), ("auto", auto, len(project.race_line.points), auto_time),
        ("manual", manual, manual_count, 0),
        ("prototype", prototype.samples, len(prototype.controls), prototype_time),
    ):
        grid = metric_samples(points)
        if reference.closed:
            grid.append(grid[1])
        curvature = [_triangle_curvature(a, b, c)
                     for a, b, c in zip(grid, grid[1:], grid[2:])]
        offsets = []
        for point in grid:
            s = min(reference.samples, key=lambda s:
                    (s.point.x - point.x) ** 2 + (s.point.y - point.y) ** 2)
            offsets.append(abs((point.x - s.point.x) * s.normal.x
                               + (point.y - s.point.y) * s.normal.y))
        print(f"{name}: length={polyline_length(points):.2f} controls={count} "
              f"offset mean/max={mean(offsets):.3f}/{max(offsets):.3f} "
              f"curvature rms/peak={mean(k*k for k in curvature)**.5:.3f}/"
              f"{max(map(abs, curvature)):.3f} seconds={elapsed:.3f}")


if __name__ == "__main__":
    main()
