from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_all, read_json


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _timestamp(value) -> str | None:
    text = _text(value)
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return text


def _task_lists(path: Path) -> Iterator[tuple[dict, list[dict]]]:
    files = [path] if path.is_file() else find_all(
        path, ["Tasks.json", "Tasks/Tasks.json", "*/Tasks/Tasks.json"]
    )
    for file in files:
        if file.name != "Tasks.json":
            continue
        try:
            data = read_json(file)
        except (OSError, ValueError, RecursionError):
            continue

        # Some Takeout archives name both levels "items". Require the Tasks
        # discriminator so unrelated collections of items do not match.
        key = "tasks"
        if isinstance(data, dict) and data.get("kind") == "tasks#taskLists":
            data, key = data.get("items"), "items"
        if not isinstance(data, list):
            continue
        for group in data:
            if not isinstance(group, dict) or not isinstance(group.get(key), list):
                continue
            tasks = [
                task for task in group[key]
                if isinstance(task, dict) and (_text(task.get("title")) or _text(task.get("notes")))
            ]
            if tasks:
                yield group, tasks


@register
class GoogleTasksExtractor:
    name = "google-tasks"
    description = "Google Tasks lists from Google Takeout, one Markdown checklist per list"
    homepage = "https://takeout.google.com/"
    how_to_export = (
        "In Google Takeout, deselect all, select **Tasks** and export as JSON. "
        "Point unexport at the zip, the extracted folder or `Tasks/Tasks.json`."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        return next(_task_lists(path), None) is not None

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        for group, tasks in _task_lists(path):
            lines = []
            completed_count = 0
            for task in tasks:
                title = " ".join(_text(task.get("title")).split()) or "Untitled task"
                completed = _timestamp(task.get("completed"))
                done = task.get("status") == "completed" or (
                    not task.get("status") and completed is not None
                )
                if done:
                    completed_count += 1
                line = f"- [{'x' if done else ' '}] {title}"
                if due := _timestamp(task.get("due")):
                    line += f" (due {due[:10]})"
                if done and completed:
                    line += f" (completed {completed})"
                lines.append(line)
                lines.extend(f"  {note}" for note in _text(task.get("notes")).splitlines())

            # Takeout often supplies only the list's last update.
            updated = _timestamp(group.get("updated"))
            yield Item(
                source=cls.name,
                kind="note",
                title=_text(group.get("title")) or "Untitled task list",
                body="\n".join(lines),
                created_at=_timestamp(group.get("created")) or updated,
                metadata={
                    "task_count": len(tasks),
                    "completed_count": completed_count,
                    "updated_at": updated,
                },
                item_id=_text(group.get("id")) or None,
            )
