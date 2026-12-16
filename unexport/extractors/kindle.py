from __future__ import annotations

import csv
import io
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_first, read_text

_PATTERNS = [
    "Kindle_readings.csv",
    "library.csv",
    "My Clippings.txt",
    "*/Kindle_readings.csv",
    "*/library.csv",
    "*/My Clippings.txt",
    "*/*/Kindle_readings.csv",
    "*/*/library.csv",
    "*/*/My Clippings.txt",
]


def _source(path: Path) -> Path | None:
    if path.is_file() and path.name in ("Kindle_readings.csv", "library.csv", "My Clippings.txt"):
        return path
    return find_first(path, _PATTERNS)


def _pick(row: dict, *keys: str) -> str:
    lowered = {k.lower().strip(): (v or "").strip() for k, v in row.items() if k}
    for key in keys:
        if lowered.get(key):
            return lowered[key]
    return ""


def _csv_books(source: Path) -> dict[str, dict]:
    books: dict[str, dict] = {}
    reader = csv.DictReader(io.StringIO(read_text(source)))
    for row in reader:
        title = _pick(row, "title", "book title", "book", "name")
        if not title:
            continue
        book = books.setdefault(title, {"author": "", "lines": [], "date": None})
        book["author"] = book["author"] or _pick(row, "author", "authors")
        highlight = _pick(row, "highlight", "highlight text", "annotation", "note", "text", "quote")
        location = _pick(row, "location", "page", "position")
        if highlight:
            suffix = f" (location {location})" if location else ""
            book["lines"].append(f"> {highlight}{suffix}")
        date = _pick(row, "date", "added on", "last read", "created")
        if date and not book["date"]:
            book["date"] = date
    return books


def _clippings_books(source: Path) -> dict[str, dict]:
    books: dict[str, dict] = {}
    for block in read_text(source).split("=========="):
        lines = [line.strip() for line in block.strip().splitlines() if line.strip()]
        if len(lines) < 3:
            continue
        heading, meta, text = lines[0], lines[1], " ".join(lines[2:])
        title, author = heading, ""
        if heading.endswith(")") and "(" in heading:
            title, author = heading.rsplit("(", 1)
            title, author = title.strip(), author.rstrip(")").strip()
        book = books.setdefault(title, {"author": author, "lines": [], "date": None})
        book["lines"].append(f"> {text}\n>\n> — {meta}")
    return books


@register
class KindleExtractor:
    name = "kindle"
    description = "Kindle library and highlights from an Amazon data export (CSV / My Clippings)"
    homepage = "https://www.amazon.com/hz/mycd/myx"
    how_to_export = (
        "amazon.com → Account → Manage Your Content and Devices → Preferences → "
        "Request My Data, or copy `My Clippings.txt` from the Kindle. "
        "Reads `Kindle_readings.csv` / `library.csv` or `My Clippings.txt`."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        source = _source(path)
        if source is None:
            return False
        try:
            text = read_text(source)[:4096].lower()
        except Exception:
            return False
        if source.suffix == ".csv":
            return "title" in text and ("author" in text or "highlight" in text)
        return "==========" in text and ("highlight" in text or "note" in text)

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        source = _source(path)
        if source is None:
            return
        books = _clippings_books(source) if source.suffix == ".txt" else _csv_books(source)
        for title in sorted(books):
            book = books[title]
            parts = []
            if book["author"]:
                parts.append(f"**Author:** {book['author']}")
            parts.extend(book["lines"] or ["*(no highlights)*"])
            yield Item(
                source=cls.name,
                kind="saved",
                title=title,
                body="\n\n".join(parts),
                created_at=None,
                metadata={"author": book["author"] or None, "highlights": len(book["lines"])},
                item_id=title,
            )
