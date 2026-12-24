from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_all, read_json

_PATTERNS = [
    "StreamingHistory_music_*.json",
    "*/StreamingHistory_music_*.json",
    "*/*/StreamingHistory_music_*.json",
    "*/*/*/StreamingHistory_music_*.json",
]

_HISTORY_KEYS = frozenset(
    {
        "endTime",
        "ts",
        "msPlayed",
        "ms_played",
        "trackName",
        "master_metadata_track_name",
    }
)


def _sources(path: Path) -> list[Path]:
    if path.is_file():
        if path.name.startswith("StreamingHistory_music_") and path.suffix.lower() == ".json":
            return [path]
        return []
    return find_all(path, _PATTERNS)


def _is_history(data: object) -> bool:
    if not isinstance(data, list) or not data:
        return False
    return any(
        isinstance(row, dict) and _HISTORY_KEYS.intersection(row)
        for row in data[:10]
    )


def _iso_timestamp(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace(" ", "T")
    if len(text) == 16:  # YYYY-MM-DDTHH:MM
        text += ":00"
    return text


def _duration(ms: object) -> str:
    if not isinstance(ms, (int, float)) or ms < 0:
        return ""
    total = int(ms // 1000)
    return f"{total // 60}:{total % 60:02d}"


def _pick(row: dict, *keys: str) -> object:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


@register
class SpotifyExtractor:
    name = "spotify"
    description = "Spotify listening history from a Download your data export"
    homepage = "https://www.spotify.com/account/privacy/"
    how_to_export = (
        "Spotify → Account → Privacy settings → Download your data → wait for the email "
        "and unzip it. Reads `StreamingHistory_music_*.json`, one note per month."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        sources = _sources(path)
        if not sources:
            return False
        try:
            return _is_history(read_json(sources[0]))
        except Exception:
            return False

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        months: dict[str, list[str]] = defaultdict(list)
        first_seen: dict[str, str] = {}
        total_ms: dict[str, int] = defaultdict(int)

        for source in _sources(path):
            try:
                data = read_json(source)
            except Exception:
                continue
            if not isinstance(data, list):
                continue
            for row in data:
                if not isinstance(row, dict):
                    continue
                stamp = _iso_timestamp(_pick(row, "endTime", "ts"))
                if stamp is None or len(stamp) < 7:
                    continue
                month = stamp[:7]
                track = str(
                    _pick(row, "trackName", "master_metadata_track_name", "episode_name")
                    or "Unknown track"
                )
                artist = _pick(
                    row, "artistName", "master_metadata_album_artist_name", "episode_show_name"
                )
                ms = _pick(row, "msPlayed", "ms_played")
                bits = [f"- {stamp[11:16]} · **{track}**" if len(stamp) >= 16 else f"- **{track}**"]
                if artist:
                    bits.append(f" — {artist}")
                duration = _duration(ms)
                if duration:
                    bits.append(f" ({duration})")
                months[month].append("".join(bits))
                first_seen.setdefault(month, stamp)
                if isinstance(ms, (int, float)) and ms > 0:
                    total_ms[month] += int(ms)

        for month in sorted(months):
            yield Item(
                source=cls.name,
                kind="activity",
                title=f"Spotify streaming — {month}",
                body="\n".join(months[month]),
                created_at=first_seen[month],
                metadata={
                    "month": month,
                    "streams": len(months[month]),
                    "total_ms_played": total_ms[month],
                },
                item_id=f"streaming-{month}",
            )
