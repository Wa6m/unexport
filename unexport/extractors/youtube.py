from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_first, read_json

_FILENAME = "watch-history.json"
# Folder names are localized by Takeout, so only the filename is matched.
_PATTERNS = [_FILENAME, f"*/{_FILENAME}", f"*/*/{_FILENAME}", f"*/*/*/{_FILENAME}"]

_TIME = re.compile(
    r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)(?:[.,]\d+)?\s*(?:Z|UTC|([+-])(\d\d):?(\d\d))?",
    re.IGNORECASE,
)


def _source(path: Path) -> Path | None:
    if path.is_file():
        return path if path.name == _FILENAME else None
    return find_first(path, _PATTERNS)


def _is_watch_entry(entry: object) -> bool:
    if not isinstance(entry, dict) or "title" not in entry or "time" not in entry:
        return False
    return str(entry.get("header") or "").startswith("YouTube") or "YouTube" in (entry.get("products") or [])


def _parse_time(value: object) -> datetime | None:
    """Parse a Takeout timestamp to UTC (no offset means UTC); None if unreadable.

    `datetime.fromisoformat` rejects "Z" and odd fraction lengths on Python 3.10.
    """
    match = _TIME.fullmatch(str(value or "").strip())
    if not match:
        return None
    date, clock, sign, hours, minutes = match.groups()
    try:
        moment = datetime.fromisoformat(f"{date}T{clock}").replace(tzinfo=timezone.utc)
        if sign:
            offset = timedelta(hours=int(hours), minutes=int(minutes))
            moment += offset if sign == "-" else -offset
    except (OverflowError, ValueError):
        return None
    return moment


def _link(text: object, url: object) -> str:
    label = re.sub(r"([\\\[\]*_`<])", r"\\\1", " ".join(str(text).split()))
    return f"[{label}]({url})" if url else label


def _title(entry: dict) -> str:
    title = " ".join(str(entry.get("title") or "").split())
    return title.removeprefix("Watched ") or "Untitled video"


def _channel(entry: dict) -> dict:
    """The channel ({"name", "url"}); missing on removed and private videos."""
    for subtitle in entry.get("subtitles") or []:
        if isinstance(subtitle, dict) and subtitle.get("name"):
            return subtitle
    return {}


def _is_ad(entry: dict) -> bool:
    return any(isinstance(d, dict) and "Google Ads" in str(d.get("name")) for d in entry.get("details") or [])


def _entry_line(entry: dict, moment: datetime | None) -> str:
    line = _link(_title(entry), entry.get("titleUrl"))
    channel = _channel(entry)
    if channel:
        line += f" — {_link(channel['name'], channel.get('url'))}"
    if entry.get("header") == "YouTube Music":
        line += " · YouTube Music"
    if _is_ad(entry):
        line += " · ad"
    return f"- {moment:%H:%M} · {line}" if moment else f"- {line}"


@register
class YoutubeExtractor:
    name = "youtube"
    description = "YouTube watch history from a Google Takeout archive (watch-history.json)"
    homepage = "https://support.google.com/youtube/answer/9315727"
    how_to_export = (
        "takeout.google.com → deselect all → select **YouTube and YouTube Music** → "
        "**Multiple formats** → set **history** to **JSON** (the default is HTML) → export. "
        "The file is `Takeout/YouTube and YouTube Music/history/watch-history.json`. "
        "Point unexport at the zip or folder."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        source = _source(path)
        if source is None:
            return False
        try:
            data = read_json(source)
        except (OSError, ValueError):
            return False
        return isinstance(data, list) and any(_is_watch_entry(entry) for entry in data)

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        """Yield one digest per month (UTC); histories can hold many thousands of entries."""
        source = _source(path)
        if source is None:
            return
        months: dict[str, list[tuple[datetime, dict]]] = defaultdict(list)
        undated: list[dict] = []
        for entry in read_json(source):
            if not _is_watch_entry(entry):
                continue
            moment = _parse_time(entry["time"])
            if moment is None:
                undated.append(entry)
            else:
                months[f"{moment:%Y-%m}"].append((moment, entry))

        for month in sorted(months):
            watched = sorted(months[month], key=lambda pair: pair[0])
            lines: list[str] = []
            day = None
            for moment, entry in watched:
                if moment.date() != day:
                    day = moment.date()
                    lines += ["", f"## {day}", ""]
                lines.append(_entry_line(entry, moment))
            yield cls._digest(month, lines, [entry for _, entry in watched], watched[0][0].isoformat())

        if undated:
            yield cls._digest("undated", [_entry_line(entry, None) for entry in undated], undated, None)

    @classmethod
    def _digest(cls, period: str, lines: list[str], entries: list[dict], created_at: str | None) -> Item:
        channels = {_channel(entry).get("name") for entry in entries} - {None}
        return Item(
            source=cls.name,
            kind="activity",
            title=f"YouTube watch history — {period}",
            body="\n".join(lines).strip(),
            created_at=created_at,
            metadata={
                "period": period,
                "entries": len(entries),
                "channels": len(channels),
                "ads": sum(_is_ad(entry) for entry in entries),
            },
            item_id=period,
        )
