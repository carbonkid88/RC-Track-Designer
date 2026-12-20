from __future__ import annotations

from dataclasses import dataclass
from rc_track_designer.model import Point


@dataclass
class RaceLine:
    """Persistent, metre-based control points for a smoothed Race Line."""

    points: list[Point]
    closed: bool = False
    visible: bool = True
    source: str = "manual"
    smoothing: str = "centripetal_catmull_rom"

    def __post_init__(self) -> None:
        minimum = 3 if self.closed else 2
        if len(self.points) < minimum:
            raise ValueError("A Race Line has too few control points")
        if self.source not in {"manual", "automatic"}:
            raise ValueError("Unknown Race Line source")
        if self.smoothing != "centripetal_catmull_rom":
            raise ValueError("Unknown Race Line smoothing method")

    def to_dict(self) -> dict:
        return {
            "points": [{"x": point.x, "y": point.y} for point in self.points],
            "closed": self.closed,
            "visible": self.visible,
            "source": self.source,
            "smoothing": self.smoothing,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "RaceLine":
        return cls(
            points=[Point(float(point["x"]), float(point["y"]))
                    for point in data["points"]],
            closed=bool(data.get("closed", False)),
            visible=bool(data.get("visible", True)),
            source=str(data.get("source", "manual")),
            smoothing=str(data.get("smoothing", "centripetal_catmull_rom")),
        )
