from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from ..core import register
from ..models import Item
from .base import read_text

# Notion appends a 32-character hex id to exported file names:
# "Project Plan 0123456789abcdef0123456789abcdef.md"
_HASH_SUFFIX = re.compile(r"^(?P<title>.+?)\s+(?P<hash>[0-9a-fA-F]{32})$")
_SKIP_PARTS = {"__MACOSX"}


def _split_name(stem: str) -> tuple[str, str | None]:
    match = _HASH_SUFFIX.match(stem.strip())
    if not match:
        return stem.strip(), None
    return match.group("title").strip(), match.group("hash").lower()


def _files(path: Path, suffix: str) -> list[Path]:
    if path.is_file():
        return [path] if path.suffix.lower() == suffix else []
    found: list[Path] = []
    for file in sorted(path.rglob("*")):
        if not file.is_file() or file.suffix.lower() != suffix:
            continue
        relative = file.relative_to(path)
        if any(part in _SKIP_PARTS or part.startswith(".") for part in relative.parts):
            continue
        found.append(file)
    return found


def _has_heading(file: Path) -> bool:
    try:
        text = read_text(file).lstrip("\ufeff \t\r\n")
    except OSError:
        return False
    return text.startswith("# ")


def _iso(value: str) -> str | None:
    text = value.strip()
    if not text:
        return None
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return text


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\r\n", "\n").replace("\n", "<br>").strip()


def _created_column(header: list[str]) -> int | None:
    for index, name in enumerate(header):
        if name.strip().lower() in ("created time", "created_time", "created"):
            return index
    return None


def _database(file: Path) -> tuple[str, str | None, list[str], int] | None:
    try:
        rows = list(csv.reader(io.StringIO(read_text(file))))
    except (OSError, csv.Error):
        return None
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        return None
    header, body_rows = rows[0], rows[1:]
    if not any(cell.strip() for cell in header):
        return None
    columns = [cell.strip() for cell in header]
    lines = [
        "| " + " | ".join(_cell(cell) for cell in header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for row in body_rows:
        padded = list(row) + [""] * (len(header) - len(row))
        lines.append("| " + " | ".join(_cell(cell) for cell in padded[: len(header)]) + " |")
    created_index = _created_column(header)
    created_at = None
    if created_index is not None and body_rows and created_index < len(body_rows[0]):
        created_at = _iso(body_rows[0][created_index])
    return "\n".join(lines), created_at, columns, len(body_rows)


@register
class NotionExtractor:
    name = "notion"
    description = "Notion workspace export: Markdown pages and CSV databases"
    homepage = "https://www.notion.so/"
    how_to_export = (
        "In Notion, open Settings → Import & export → Export all workspace content and choose "
        "**Markdown & CSV**. Point unexport at the zip or the extracted folder."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        for file in _files(path, ".md"):
            stem = file.stem
            if _split_name(stem)[1] is None:
                continue
            if _has_heading(file):
                return True
        return False

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        entries: list[tuple[str, Path]] = []
        for file in _files(path, ".md") + _files(path, ".csv"):
            relative = file.name if path.is_file() else file.relative_to(path).as_posix()
            entries.append((relative, file))
        for relative, file in sorted(entries):
            title, page_id = _split_name(file.stem)
            if file.suffix.lower() == ".csv":
                database = _database(file)
                if database is None:
                    continue
                body, created_at, columns, row_count = database
                if not title:
                    title = "Untitled database"
                metadata = {
                    "path": relative,
                    "columns": columns,
                    "row_count": row_count,
                }
                if page_id:
                    metadata["page_id"] = page_id
                parent = Path(relative).parent.as_posix()
                if parent not in ("", "."):
                    metadata["parent"] = parent
                yield Item(
                    source=cls.name,
                    kind="note",
                    title=title,
                    body=body,
                    created_at=created_at,
                    metadata=metadata,
                    item_id=page_id or relative,
                )
                continue

            body = read_text(file).replace("\r\n", "\n").strip()
            if not body:
                continue
            if not title:
                heading = next((line[2:].strip() for line in body.splitlines() if line.startswith("# ")), "")
                title = heading or "Untitled"
            metadata = {"path": relative}
            if page_id:
                metadata["page_id"] = page_id
            parent = Path(relative).parent.as_posix()
            if parent not in ("", "."):
                metadata["parent"] = parent
            yield Item(
                source=cls.name,
                kind="note",
                title=title,
                body=body,
                created_at=None,
                metadata=metadata,
                item_id=page_id or relative,
            )
