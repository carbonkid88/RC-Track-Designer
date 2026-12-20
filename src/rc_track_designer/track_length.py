"""Exact centreline length and lap classification for road layouts."""

from math import fsum, radians

from .model import ConnectorRef, TrackProject


def track_length(project: TrackProject) -> tuple[float, bool]:
    """Return the laid road length and whether it forms one closed circuit."""
    roads = {element.id: element for element in project.elements
             if element.element_type == "track"}
    length = fsum(
        element.length if element.kind == "straight"
        else element.radius * radians(element.angle_deg)
        for element in roads.values()
    )
    if not roads:
        return length, False

    peers = {}
    for connection in project.connections:
        first, second = connection.first, connection.second
        if first.element_id in roads and second.element_id in roads:
            if first.endpoint not in {"start", "end"} or second.endpoint not in {"start", "end"}:
                return length, False
            if first in peers or second in peers:
                return length, False
            peers[first] = second
            peers[second] = first
    if len(peers) != 2 * len(roads):
        return length, False

    start = current = ConnectorRef(next(iter(roads)), "start")
    visited = set()
    while current.element_id not in visited:
        visited.add(current.element_id)
        exit_name = "end" if current.endpoint == "start" else "start"
        current = peers[ConnectorRef(current.element_id, exit_name)]
    return length, current == start and len(visited) == len(roads)
