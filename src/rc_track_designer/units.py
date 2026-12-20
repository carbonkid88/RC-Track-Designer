"""Presentation units. Geometry and persistence use metres."""

METRES_PER_INCH = 0.0254
METRES_PER_FOOT = 0.3048
METRES_PER_UNIT = {"m": 1.0, "cm": 0.01,
                   "in": METRES_PER_INCH, "ft": METRES_PER_FOOT}


def display_unit(system: str, metric: str = "m", imperial: str = "ft") -> str:
    return imperial if system == "imperial" else metric


def convert(value: float, source: str, target: str) -> float:
    if source == target:
        return value
    return value * METRES_PER_UNIT[source] / METRES_PER_UNIT[target]


def dimension(metres: float, system: str, imperial: str = "ft",
              *, language: str = "en", compact: bool = False) -> str:
    unit = display_unit(system, imperial=imperial)
    if compact and unit == "m":
        number = f"{metres:g}"
    else:
        number = f"{convert(metres, 'm', unit):.2f}"
    if language == "de":
        number = number.replace(".", ",")
    return f"{number} {unit}"
