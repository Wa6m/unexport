from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_all


def _date(value: str) -> str | None:
    try:
        if len(value) == 8:
            return datetime.strptime(value, "%Y%m%d").date().isoformat()
        stamp = datetime.strptime(value.removesuffix("Z"), "%Y%m%dT%H%M%S")
        if value.endswith("Z"):
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.isoformat()
    except ValueError:
        return None


def _text(value: str) -> str:
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m[1] in "nN" else m[1], value)


def _events(path: Path) -> Iterator[dict]:
    files = [path] if path.is_file() else find_all(path, ["*.ics", "Calendar/*.ics", "*/Calendar/*.ics"])
    for file in files:
        if file.suffix.lower() != ".ics":
            continue
        try:
            # Unfold before decoding in case a line break splits a UTF-8 character.
            raw = re.sub(rb"\r?\n[ \t]", b"", file.read_bytes()).decode("utf-8-sig")
        except (OSError, UnicodeError):
            continue
        stack = []
        event = {}
        for line in raw.splitlines():
            # A quoted parameter such as CN="Team: North" may contain a colon.
            header, _, value = line.partition(":")
            if header.count('"') % 2:
                match = re.match(r'((?:[^":]|"[^"]*")*):(.*)', line)
                if not match:
                    continue
                header, value = match.groups()
            key = header.split(";", 1)[0].upper()
            if key == "BEGIN":
                stack.append(value.upper())
                if stack == ["VCALENDAR", "VEVENT"]:
                    event = {"attendees": []}
            elif key == "END":
                if not stack or stack[-1] != value.upper():
                    stack.clear()
                    continue
                if stack == ["VCALENDAR", "VEVENT"] and (event.get("start") or event.get("summary")):
                    yield event
                stack.pop()
            elif stack == ["VCALENDAR", "VEVENT"]:
                if key in ("SUMMARY", "DESCRIPTION", "LOCATION", "UID", "RECURRENCE-ID", "RRULE"):
                    event[key.lower()] = _text(value)
                elif key in ("DTSTART", "DTEND", "CREATED"):
                    field = {"DTSTART": "start", "DTEND": "end", "CREATED": "created"}[key]
                    event[field] = _date(value)
                    if tz := re.search(r';TZID=("[^"]*"|[^;]+)', header, re.I):
                        event[field + "_tzid"] = tz[1].strip('"')
                elif key == "ATTENDEE" and value:
                    event["attendees"].append(re.sub("^mailto:", "", value, flags=re.I))


@register
class GoogleCalendarExtractor:
    name = "google-calendar"
    description = "Google Calendar events from Takeout, one Markdown note per event"
    homepage = "https://takeout.google.com/"
    how_to_export = (
        "In Google Takeout, select **Calendar** and create an export. "
        "Point unexport at the zip, extracted folder or an individual .ics file."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        return next(_events(path), None) is not None

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        for event in _events(path):
            title = " ".join(event.pop("summary", "").split()) or "Untitled event"
            lines = []
            for field in ("start", "end"):
                if value := event.get(field):
                    zone = event.get(field + "_tzid")
                    label = "End (exclusive)" if field == "end" and len(value) == 10 else field.title()
                    lines.append(f"**{label}:** {value}" + (f" ({zone})" if zone else ""))
            if location := event.get("location"):
                lines.append(f"**Location:** {location}")
            if event["attendees"]:
                lines.append("**Attendees:** " + ", ".join(event["attendees"]))
            if description := event.get("description"):
                lines.append(description)
            uid = event.get("uid")
            if uid and event.get("recurrence-id"):
                uid += "/" + event["recurrence-id"]
            yield Item(
                source=cls.name,
                kind="activity",
                title=title,
                body="\n\n".join(lines) or title,
                created_at=event.pop("created", None) or event.get("start"),
                metadata=event,
                item_id=uid,
            )
