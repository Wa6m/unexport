from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_all, read_text

# Columns that set Reddit's files apart from any other `posts.csv` / `comments.csv`.
_COLUMNS = {
    "posts.csv": {"id", "permalink", "date", "subreddit", "title", "url", "body"},
    "comments.csv": {"id", "permalink", "date", "subreddit", "link", "parent", "body"},
}
_PLACEHOLDERS = {"[deleted]", "[removed]", "[deleted by user]"}


def _reader(file: Path) -> csv.DictReader:
    return csv.DictReader(io.StringIO(read_text(file), newline=""))


def _sources(path: Path, name: str) -> list[Path]:
    """Files called `name` that really have Reddit's columns."""
    if path.is_file():
        files = [path] if path.name == name else []
    else:
        files = find_all(path, [name, f"*/{name}", f"*/*/{name}"])
    return [f for f in files if _COLUMNS[name] <= set(_reader(f).fieldnames or [])]


def _text(row: dict, key: str) -> str:
    """A cell with normalized newlines; empty when Reddit blanked it out."""
    value = (row.get(key) or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    return "" if value in _PLACEHOLDERS else value


def _url(row: dict, key: str) -> str:
    value = _text(row, key)
    return f"https://www.reddit.com{value}" if value.startswith("/") else value


def _reddit_time(value: str) -> str | None:
    try:
        dt = datetime.strptime(value, "%Y-%m-%d %H:%M:%S UTC")
    except ValueError:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat()


def _comment_title(body: str, subreddit: str) -> str:
    """First line the user wrote themselves, skipping quoted text."""
    for line in body.splitlines():
        line = line.strip()
        if line and not line.startswith(">"):
            return line[:80]
    return f"Comment in r/{subreddit}"


def _metadata(row: dict) -> dict:
    # The `ip` column is left out on purpose: it has no place in shareable notes.
    gildings = _text(row, "gildings")
    return {
        "subreddit": _text(row, "subreddit") or None,
        "permalink": _url(row, "permalink") or None,
        "gildings": int(gildings) if gildings.isdecimal() else 0,
    }


def _post(row: dict) -> Item | None:
    post_id, title, text = _text(row, "id"), _text(row, "title"), _text(row, "body")
    if not title and not text:
        return None
    subreddit, permalink, url = _text(row, "subreddit"), _url(row, "permalink"), _url(row, "url")
    if url == permalink or (post_id and f"/comments/{post_id}/" in f"{url}/"):
        url = ""  # text posts can link to themselves
    parts = [text] if text else []
    if url:
        parts.append(f"**Link:** <{url}>")
    where = f"[r/{subreddit}]({permalink})" if permalink else f"r/{subreddit}"
    parts.append(f"*posted in {where}*")
    return Item(
        source="reddit",
        kind="post",
        title=" ".join(title.split()) or text.splitlines()[0][:80],
        body="\n\n".join(parts),
        created_at=_reddit_time(_text(row, "date")),
        metadata={**_metadata(row), "url": url or None},
        item_id=post_id or None,
    )


def _comment(row: dict) -> Item | None:
    text, media = _text(row, "body"), _text(row, "media")
    if not text and not media:
        return None
    subreddit, link = _text(row, "subreddit"), _url(row, "link")
    parts = [text] if text else []
    if media:
        parts.append(f"**Media:** {media}")
    where = f"[a post]({link}) in r/{subreddit}" if link else f"a post in r/{subreddit}"
    parts.append(f"*commented on {where}*")
    return Item(
        source="reddit",
        kind="comment",
        title=_comment_title(text, subreddit),
        body="\n\n".join(parts),
        created_at=_reddit_time(_text(row, "date")),
        metadata={**_metadata(row), "post": link or None, "parent": _text(row, "parent") or None},
        item_id=_text(row, "id") or None,
    )


@register
class RedditExtractor:
    name = "reddit"
    description = "Your posts and comments from a Reddit data request (posts.csv / comments.csv)"
    homepage = "https://www.reddit.com/settings/data-request"
    how_to_export = (
        "Open **reddit.com/settings/data-request**, request your data and wait for the message "
        "with the download link. Point unexport at the zip; it reads `posts.csv` and `comments.csv`."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        return any(_sources(path, name) for name in _COLUMNS)

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        for name, build in (("posts.csv", _post), ("comments.csv", _comment)):
            for file in _sources(path, name):
                for row in _reader(file):
                    item = build(row)
                    if item is not None:
                        yield item
