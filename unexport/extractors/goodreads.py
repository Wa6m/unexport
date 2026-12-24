from __future__ import annotations

import csv
import html
import io
import re
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_first, read_text

# The trailing * also matches browser re-downloads: "goodreads_library_export (1).csv".
_FILENAME = "goodreads_library_export*.csv"


def _source(path: Path) -> Path | None:
    if path.is_file():
        return path if path.match(_FILENAME) else None
    return find_first(path, [_FILENAME, f"*/{_FILENAME}"])


def _iso_date(value: str) -> str | None:
    try:
        return datetime.strptime(value, "%Y/%m/%d").date().isoformat()
    except ValueError:
        return None


def _int(value: str) -> int | None:
    return int(value) if value.isdigit() else None


def _text(value: str) -> str:
    """Reviews are exported with <br/> line breaks and HTML entities."""
    return html.unescape(re.sub(r"<br\s*/?>", "\n", value)).strip()


@register
class GoodreadsExtractor:
    name = "goodreads"
    description = "Goodreads library export (books, ratings, shelves, reviews)"
    homepage = "https://www.goodreads.com/review/import"
    how_to_export = (
        "goodreads.com → My Books → Import/Export → Export Library. "
        "Reads `goodreads_library_export.csv`."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        source = _source(path)
        if source is None:
            return False
        header = next(csv.reader(io.StringIO(read_text(source))), [])
        return "Book Id" in header and "Exclusive Shelf" in header

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        source = _source(path)
        if source is None:
            return
        for raw in csv.DictReader(io.StringIO(read_text(source), newline="")):
            row = {key: (value or "").strip() for key, value in raw.items() if key}
            title = row.get("Title")
            if not title:
                continue

            author = row.get("Author", "")
            rating = _int(row.get("My Rating", "")) or None  # 0 means "not rated"
            # "Bookshelves" leaves out the exclusive shelf when that shelf is "read".
            names = [row.get("Exclusive Shelf", ""), *row.get("Bookshelves", "").split(",")]
            shelves = list(dict.fromkeys(name.strip() for name in names if name.strip()))
            date_read = _iso_date(row.get("Date Read", ""))
            date_added = _iso_date(row.get("Date Added", ""))

            facts = [
                ("Author", author),
                ("My rating", f"{rating}/5" if rating else None),
                ("Shelves", ", ".join(shelves)),
                ("Date read", date_read),
                ("Date added", date_added),
            ]
            parts = ["\n".join(f"- **{label}:** {value}" for label, value in facts if value)]
            for heading, column in (("My review", "My Review"), ("Private notes", "Private Notes")):
                text = _text(row.get(column, ""))
                if text:
                    parts.append(f"## {heading}\n\n{text}")
            body = "\n\n".join(part for part in parts if part)
            if not body:
                continue

            yield Item(
                source=cls.name,
                kind="saved",
                title=title,
                body=body,
                created_at=date_added,
                metadata={
                    "author": author or None,
                    "rating": rating,
                    "shelves": shelves,
                    "date_read": date_read,
                    # ISBNs are wrapped as ="..." so spreadsheets keep leading zeros.
                    "isbn13": row.get("ISBN13", "").strip('="') or None,
                    "pages": _int(row.get("Number of Pages", "")),
                },
                item_id=row.get("Book Id") or None,
            )
