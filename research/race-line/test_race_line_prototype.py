import pytest

from rc_track_designer.model import ConnectorRef, Point, TrackElement, TrackProject
from race_line import RaceLineTopologyError, build_reference_track, polyline_length
from race_line_prototype import generate_prototype


@pytest.mark.parametrize("bends,gap,width,closed", [
    ((90,), 6, 2, False),
    ((180,), 6, 2, False),
    ((90, -90), 0, 2, False),
    ((45, -90, 45), .2, .8, False),
    ((45, 45), .5, 1.4, False),
    ((90, 90, 90, 90), 6, 2, True),
])
def test_prototype_geometries(bends, gap, width, closed):
    elements = []
    point, heading = Point(10, 10), 0

    def add(kind, **dimensions):
        nonlocal point, heading
        element = TrackElement(kind, point, heading_deg=heading, **dimensions)
        elements.append(element)
        point, heading = element.end_pose.point, element.end_pose.heading_deg

    for i, turn in enumerate(bends):
        if i == 0 or gap:
            add("straight", length=gap if closed or i else 6, width=width)
        add("left" if turn > 0 else "right", radius=3, angle_deg=abs(turn),
            width=width if closed or i % 2 == 0 else width * .8)
    if not closed:
        add("straight", length=6, width=width)
    project = TrackProject(50, 50, elements, editor_mode="normal")
    peers = elements[1:] + (elements[:1] if closed else [])
    for a, b in zip(elements, peers):
        project.connect(ConnectorRef(a.id, "end"), ConnectorRef(b.id, "start"))
    result = generate_prototype(project)
    assert result == generate_prototype(project)
    assert project.legacy_race_line is None
    assert result.groups
    assert (result.samples[0] == result.samples[-1]) == closed
    assert len(result.controls) < len(result.samples)
    assert polyline_length(result.samples) < build_reference_track(project).length


def test_prototype_refuses_indoor_mode():
    with pytest.raises(RaceLineTopologyError, match="Track Mode"):
        generate_prototype(TrackProject(editor_mode="indoor"))
