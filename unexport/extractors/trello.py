from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_all, iso_from_unix

_PATTERNS = ["*.json", "*/*.json", "*/*/*.json"]
_LIST_KEYS = ("cards", "lists", "checklists", "labels")
_BOARD_KEYS = ("idOrganization", "shortLink", "shortUrl")


def _load_board(file: Path) -> dict | None:
    """Return the parsed board, or None when `file` is not a Trello export."""
    try:
        raw = file.read_bytes()
        # Exports are named after the board, so every JSON file is a candidate.
        # This skips parsing the ones that cannot match.
        if b'"checklists"' not in raw:
            return None
        data = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("name"), str):
        return None
    if not all(isinstance(data.get(key), list) for key in _LIST_KEYS):
        return None
    return data if any(key in data for key in _BOARD_KEYS) else None


def _boards(path: Path) -> Iterator[dict]:
    if path.is_file():
        files = [path] if path.suffix.lower() == ".json" else []
    else:
        files = find_all(path, _PATTERNS)
    for file in files:
        board = _load_board(file)
        if board is not None:
            yield board


def _dicts(value) -> list[dict]:
    return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []


def _by_id(value) -> dict[str, dict]:
    return {entry["id"]: entry for entry in _dicts(value) if isinstance(entry.get("id"), str)}


def _by_pos(entries: list[dict]) -> list[dict]:
    return sorted(entries, key=lambda e: e["pos"] if isinstance(e.get("pos"), (int, float)) else 0)


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _created_at(card_id) -> str | None:
    """Trello ids are Mongo ObjectIDs: the first 8 hex digits are a unix timestamp."""
    if not isinstance(card_id, str) or not re.fullmatch(r"[0-9a-fA-F]{24}", card_id):
        return None
    return iso_from_unix(int(card_id[:8], 16))


def _labels(card: dict, board_labels: dict[str, dict]) -> list[str]:
    # Cards normally embed their labels too; fall back to those when an id is unknown.
    known = {**_by_id(card.get("labels")), **board_labels}
    ids = card.get("idLabels")
    if not isinstance(ids, list):
        ids = list(_by_id(card.get("labels")))
    found = [known[i] for i in ids if isinstance(i, str) and i in known]
    names = [_text(label.get("name")) or _text(label.get("color")) for label in found]
    return [name for name in names if name]


def _members(card: dict, members: dict[str, dict]) -> list[str]:
    ids = card.get("idMembers")
    found = [members[i] for i in ids if isinstance(i, str) and i in members] if isinstance(ids, list) else []
    names = [_text(member.get("fullName")) or _text(member.get("username")) for member in found]
    return [name for name in names if name]


def _checklist_block(checklist: dict) -> str:
    lines = [
        f"- [{'x' if entry.get('state') == 'complete' else ' '}] {_text(entry.get('name'))}"
        for entry in _by_pos(_dicts(checklist.get("checkItems")))
    ]
    return "\n".join([f"## {_text(checklist.get('name')) or 'Checklist'}", "", *lines]).rstrip()


def _attachment_line(attachment: dict) -> str:
    url = _text(attachment.get("url"))
    name = _text(attachment.get("name")) or url or "attachment"
    return f"- [{name}]({url})" if url else f"- {name}"


def _comments(board: dict) -> dict[str, list[str]]:
    """Comments as Markdown, oldest first, grouped by card id."""
    grouped: dict[str, list[str]] = {}
    actions = [a for a in _dicts(board.get("actions")) if a.get("type") == "commentCard"]
    for action in sorted(actions, key=lambda a: _text(a.get("date"))):
        data = action.get("data") if isinstance(action.get("data"), dict) else {}
        card = data.get("card") if isinstance(data.get("card"), dict) else {}
        text = _text(data.get("text"))
        if not text or not isinstance(card.get("id"), str):
            continue
        author = action.get("memberCreator") if isinstance(action.get("memberCreator"), dict) else {}
        name = _text(author.get("fullName")) or _text(author.get("username")) or "Unknown"
        date = _text(action.get("date"))
        header = f"**{name}**" + (f" · {date}" if date else "")
        quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in text.splitlines())
        grouped.setdefault(card["id"], []).append(f"{header}\n{quoted}")
    return grouped


@register
class TrelloExtractor:
    name = "trello"
    description = "Trello board export, one note per card (board JSON)"
    homepage = "https://support.atlassian.com/trello/docs/exporting-data-from-trello/"
    how_to_export = (
        "Open the board → **Menu → Print, export, and share → Export as JSON**. "
        "Save the `.json` file (any name) and point unexport at it or at its folder. "
        "Trello only includes the board's 1000 most recent actions, so older comments may be missing."
    )

    @classmethod
    def detect(cls, path: Path) -> bool:
        return next(_boards(path), None) is not None

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        for board in _boards(path):
            lists = _by_id(board["lists"])
            labels = _by_id(board["labels"])
            members = _by_id(board.get("members"))
            comments = _comments(board)
            checklists: dict[str, list[dict]] = {}
            for checklist in _by_pos(_dicts(board["checklists"])):
                if isinstance(checklist.get("idCard"), str):
                    checklists.setdefault(checklist["idCard"], []).append(checklist)

            for card in _dicts(board["cards"]):
                card_id = card.get("id") if isinstance(card.get("id"), str) else None
                yield cls._card_to_item(
                    card,
                    card_id,
                    board_name=_text(board["name"]) or "Untitled board",
                    card_list=lists.get(card["idList"], {}) if isinstance(card.get("idList"), str) else {},
                    labels=_labels(card, labels),
                    members=_members(card, members),
                    checklists=checklists.get(card_id, []),
                    comments=comments.get(card_id, []),
                )

    @classmethod
    def _card_to_item(
        cls,
        card: dict,
        card_id: str | None,
        board_name: str,
        card_list: dict,
        labels: list[str],
        members: list[str],
        checklists: list[dict],
        comments: list[str],
    ) -> Item:
        list_name = _text(card_list.get("name")) or None
        due = _text(card.get("due")) or None
        attachments = _dicts(card.get("attachments"))
        # Archiving a list hides its cards without marking each card as closed.
        archived = bool(card.get("closed") or card_list.get("closed"))

        facts = [f"**Board:** {board_name}"]
        if list_name:
            facts.append(f"**List:** {list_name}")
        if labels:
            facts.append(f"**Labels:** {', '.join(labels)}")
        if due:
            facts.append(f"**Due:** {due}" + (" (done)" if card.get("dueComplete") else ""))
        if archived:
            facts.append("**Archived**")

        parts = [" · ".join(facts)]
        if _text(card.get("desc")):
            parts.append(_text(card.get("desc")))
        parts.extend(_checklist_block(checklist) for checklist in checklists)
        if attachments:
            parts.append("## Attachments\n\n" + "\n".join(_attachment_line(a) for a in attachments))
        if comments:
            parts.append("## Comments\n\n" + "\n\n".join(comments))

        return Item(
            source=cls.name,
            kind="note",
            title=" ".join(_text(card.get("name")).split()) or "Untitled card",
            body="\n\n".join(parts),
            created_at=_created_at(card_id),
            metadata={
                "board": board_name,
                "list": list_name,
                "labels": labels,
                "members": members,
                "due": due,
                "archived": archived,
                "comments": len(comments),
                "attachments": len(attachments),
                "url": _text(card.get("shortUrl")) or _text(card.get("url")) or None,
            },
            item_id=card_id,
        )
