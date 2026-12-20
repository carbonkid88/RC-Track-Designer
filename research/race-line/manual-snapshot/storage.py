"""Versionierte JSON-Projektspeicherung."""

from __future__ import annotations

import json
from pathlib import Path

from . import __project_version__
from .model import (
    ConnectorRef, PlanningObject, RaceLine, RestrictedAttachment, TrackConnection,
    TrackElement, TrackProject,
)

FORMAT_VERSION = 7


def _load_valid_connections(elements: list[TrackElement], raw_connections: list[dict]) -> list[TrackConnection]:
    """Keep usable saved links without making the entire project unloadable.

    Some early editor versions could leave a stale connection behind after a
    geometry edit. Elements are more valuable than that derived link, so an
    invalid link is released while every element remains untouched.
    """
    project = TrackProject(elements=elements)
    occupied: set[ConnectorRef] = set()
    valid: list[TrackConnection] = []
    for raw in raw_connections:
        try:
            connection = TrackConnection.from_dict(raw)
            first, second = connection.first, connection.second
            first_element = project.element_by_id(first.element_id)
            second_element = project.element_by_id(second.element_id)
            if (first_element is None or second_element is None
                    or first.element_id == second.element_id
                    or first_element.element_type != second_element.element_type
                    or (first in occupied and not project.is_multi_connection_connector(first))
                    or (second in occupied and not project.is_multi_connection_connector(second))):
                continue
            distance, angle = project.connector_alignment_error(first, second)
            if distance > 1e-6:
                continue
            if first_element.element_type == "track" and angle > 1e-6:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        valid.append(connection)
        occupied.update((first, second))
    return valid


def save_project(project: TrackProject, path: str | Path) -> None:
    data = {
        "format": "rc-track-designer", "format_version": FORMAT_VERSION,
        "app_version": __project_version__,
        "editor_mode": project.editor_mode,
        "hall": {"length": project.hall_length, "width": project.hall_width},
        "elements": [element.to_dict() for element in project.elements],
        "connections": [connection.to_dict() for connection in project.connections],
        "guides": {"x": project.guides_x, "y": project.guides_y},
        "planning_objects": [item.to_dict() for item in project.planning_objects],
        "restricted_attachments": [item.to_dict()
                                   for item in project.restricted_attachments],
        "race_line": project.race_line.to_dict() if project.race_line else None,
    }
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_project(path: str | Path) -> TrackProject:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    version = data.get("format_version")
    if data.get("format") != "rc-track-designer" or version not in {1, 2, 3, 4, 5, 6, FORMAT_VERSION}:
        raise ValueError("Nicht unterstütztes Projektformat")
    hall = data["hall"]
    guides = data.get("guides", {})
    elements = [TrackElement.from_dict(item) for item in data.get("elements", [])]
    connections = (_load_valid_connections(elements, data.get("connections", []))
                   if version >= 2 else [])
    planning_objects = (
        [PlanningObject.from_dict(item) for item in data.get("planning_objects", [])]
        if version >= 6 else []
    )
    element_ids = {item.id for item in elements}
    area_ids = {item.id for item in planning_objects
                if item.kind.startswith("restricted_")}
    restricted_attachments = []
    for raw in data.get("restricted_attachments", []):
        try:
            attachment = RestrictedAttachment.from_dict(raw)
            if (attachment.connector.element_id in element_ids
                    and attachment.area_id in area_ids):
                restricted_attachments.append(attachment)
        except (KeyError, TypeError, ValueError):
            continue
    race_line = None
    if version >= 7 and data.get("race_line") is not None:
        try:
            race_line = RaceLine.from_dict(data["race_line"])
        except (KeyError, TypeError, ValueError):
            race_line = None
    return TrackProject(
        float(hall["length"]), float(hall["width"]),
        elements,
        connections,
        [float(value) for value in guides.get("x", [])],
        [float(value) for value in guides.get("y", [])],
        str(data.get("editor_mode", "normal")),
        planning_objects,
        restricted_attachments,
        race_line,
    )
