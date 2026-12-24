from __future__ import annotations

import csv
import io
import math
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_all, read_text

_FILENAME = "activities.csv"
_REQUIRED = {"Activity ID", "Activity Date", "Activity Name", "Activity Type"}
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_TIME = r"(?P<hour>\d{1,2}):(?P<minute>\d{2}):(?P<second>\d{2})(?:\s*(?P<ampm>[AP]M))?"
_DATES = [
    # "May 12, 2025, 8:54:00 AM" (US) and "22 May 2024, 08:19:26" (UK, Australia)
    re.compile(rf"(?P<month>[A-Za-z]+)\s+(?P<day>\d{{1,2}}),\s*(?P<year>\d{{4}}),\s*{_TIME}", re.I),
    re.compile(rf"(?P<day>\d{{1,2}})\s+(?P<month>[A-Za-z]+)\s+(?P<year>\d{{4}}),\s*{_TIME}", re.I),
]


def _rows(source: Path) -> Iterator[dict[str, list[str]]]:
    """Yield rows as {column: [values]}.

    The file repeats some column names (`Distance`, `Elapsed Time`, ...), so
    csv.DictReader would silently drop the first value of each.
    """
    reader = csv.reader(io.StringIO(read_text(source), newline=""))
    header = [name.strip() for name in next(reader, [])]
    for values in reader:
        row: dict[str, list[str]] = {}
        for name, value in zip(header, values):
            row.setdefault(name, []).append(value.strip())
        yield row


def _source(path: Path) -> Path | None:
    if path.is_file():
        candidates = [path] if path.name == _FILENAME else []
    else:
        candidates = find_all(path, [_FILENAME, f"*/{_FILENAME}", f"*/*/{_FILENAME}"])
    for candidate in candidates:
        header = next(csv.reader(io.StringIO(read_text(candidate), newline="")), [])
        if _REQUIRED <= {name.strip() for name in header}:
            return candidate
    return None


def _text(row: dict[str, list[str]], name: str) -> str:
    """Last non-empty value: the repeated column is the more precise one."""
    return next((value for value in reversed(row.get(name, [])) if value), "")


def _number(value: str) -> float | None:
    """Parse a number; blank, invalid and zero ("not recorded") become None."""
    try:
        number = float(value)
    except ValueError:
        return None
    return number if number and math.isfinite(number) else None


def _distance_m(row: dict[str, list[str]], activity_type: str) -> float | None:
    """Distance in meters.

    The second `Distance` column is always meters. The first is a rounded
    summary in kilometers, except for swims, where it is meters too.
    """
    first, *rest = row.get("Distance") or [""]
    meters = _number(rest[0]) if rest else None
    if meters is not None:
        return meters
    summary = _number(first)
    if summary is None:
        return None
    return summary if activity_type == "Swim" else summary * 1000


def _iso_date(value: str) -> str | None:
    """Parse the export's UTC dates without strptime, whose %b and %p use the locale."""
    match = next((m for m in (p.fullmatch(value) for p in _DATES) if m), None)
    if match is None:
        return None
    hour = int(match["hour"])
    if match["ampm"]:
        hour = hour % 12 + (12 if match["ampm"].upper() == "PM" else 0)
    try:
        return datetime(
            int(match["year"]),
            _MONTHS.index(match["month"][:3].lower()) + 1,
            int(match["day"]),
            hour,
            int(match["minute"]),
            int(match["second"]),
            tzinfo=timezone.utc,
        ).isoformat()
    except ValueError:
        return None


def _duration(seconds: float) -> str:
    minutes, secs = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


@register
class StravaExtractor:
    name = "strava"
    description = "Strava activities from a bulk account export (activities.csv)"
    homepage = "https://support.strava.com/en-us/articles/15401919-how-do-i-export-my-strava-data"
    how_to_export = (
        "Strava → Settings → My Account → Download or Delete Your Account → "
        "Request your archive. Reads `activities.csv` (English exports)."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        return _source(path) is not None

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        source = _source(path)
        if source is None:
            return
        for row in _rows(source):
            activity_id = _text(row, "Activity ID")
            if not activity_id:
                continue
            activity_type = _text(row, "Activity Type")
            raw_date = _text(row, "Activity Date")
            created_at = _iso_date(raw_date)
            numbers = {
                "distance_m": _distance_m(row, activity_type),
                "moving_time_s": _number(_text(row, "Moving Time")),
                "elapsed_time_s": _number(_text(row, "Elapsed Time")),
                "average_speed_mps": _number(_text(row, "Average Speed")),
                "elevation_gain_m": _number(_text(row, "Elevation Gain")),
                "average_heart_rate_bpm": _number(_text(row, "Average Heart Rate")),
                "max_heart_rate_bpm": _number(_text(row, "Max Heart Rate")),
                "calories_kcal": _number(_text(row, "Calories")),
                "relative_effort": _number(_text(row, "Relative Effort")),
            }

            def show(key: str, template: str, scale: float = 1) -> str:
                value = numbers[key]
                return "" if value is None else template.format(value * scale)

            if activity_type == "Swim":
                distance = show("distance_m", "{:.0f} m")
            else:
                distance = show("distance_m", "{:.2f} km", 1 / 1000)
            moving, elapsed = numbers["moving_time_s"], numbers["elapsed_time_s"]
            date = f"{created_at[:10]} {created_at[11:16]} UTC" if created_at else raw_date
            facts = [
                ("Type", activity_type),
                ("Date", date),
                ("Distance", distance),
                ("Moving time", _duration(moving) if moving else ""),
                ("Elapsed time", _duration(elapsed) if elapsed else ""),
                ("Average speed", show("average_speed_mps", "{:.1f} km/h", 3.6)),
                ("Elevation gain", show("elevation_gain_m", "{:.0f} m")),
                ("Average heart rate", show("average_heart_rate_bpm", "{:.0f} bpm")),
                ("Max heart rate", show("max_heart_rate_bpm", "{:.0f} bpm")),
                ("Calories", show("calories_kcal", "{:.0f} kcal")),
                ("Relative effort", show("relative_effort", "{:.0f}")),
                ("Gear", _text(row, "Activity Gear")),
            ]
            parts = ["\n".join(f"- **{label}:** {value}" for label, value in facts if value)]
            for heading, column in (
                ("Description", "Activity Description"),
                ("Private note", "Activity Private Note"),
            ):
                if text := _text(row, column).replace("\r\n", "\n"):
                    parts.append(f"## {heading}\n\n{text}")

            metadata = {
                "activity_type": activity_type,
                "gear": _text(row, "Activity Gear"),
                "file": _text(row, "Filename"),
                **numbers,
            }
            yield Item(
                source=cls.name,
                kind="activity",
                title=_text(row, "Activity Name") or activity_type or "Strava activity",
                body="\n\n".join(part for part in parts if part),
                created_at=created_at,
                metadata={key: value for key, value in metadata.items() if value},
                item_id=activity_id,
            )
