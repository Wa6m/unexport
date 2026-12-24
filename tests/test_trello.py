import json
from pathlib import Path

import pytest

from unexport.core import detect, registry
from unexport.extractors.trello import TrelloExtractor

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE = FIXTURES / "trello"
OTHER_FIXTURES = sorted(p for p in FIXTURES.iterdir() if p.is_dir() and p.name != "trello")


def _board(**changes):
    board = json.loads((FIXTURE / "garden-shed.json").read_text(encoding="utf-8"))
    board.update(changes)
    return board


def _write(folder, data):
    file = folder / "any name.json"
    file.write_text(json.dumps(data), encoding="utf-8")
    return file


def test_detected():
    assert TrelloExtractor.detect(FIXTURE)
    assert TrelloExtractor.detect(FIXTURE / "garden-shed.json")
    assert "trello" in registry()
    assert [d.extractor.name for d in detect(FIXTURE)] == ["trello"]


@pytest.mark.parametrize("folder", OTHER_FIXTURES, ids=lambda p: p.name)
def test_other_exports_not_detected(folder):
    assert "trello" not in [d.extractor.name for d in detect(folder)]


@pytest.mark.parametrize(
    "content",
    [
        "[]",
        '["checklists"]',
        '{"checklists": ',
        '{"name": "x", "cards": [], "lists": [], "checklists": []}',
        '{"name": "x", "cards": [], "lists": [], "labels": [], "checklists": []}',
        '{"name": "x", "shortLink": "y", "cards": {}, "lists": [], "labels": [], "checklists": []}',
    ],
)
def test_unrelated_json_not_detected(tmp_path, content):
    (tmp_path / "board.json").write_text(content, encoding="utf-8")
    assert not TrelloExtractor.detect(tmp_path)
    assert list(TrelloExtractor.extract(tmp_path)) == []


def test_card_content():
    first, _ = TrelloExtractor.extract(FIXTURE)
    assert (first.source, first.kind, first.title) == ("trello", "note", "Fix the roof")
    assert first.item_id == "6593d200aaaaaaaaaaaaaa31"
    assert first.created_at == "2024-01-02T09:06:08+00:00"
    assert first.metadata["board"] == "Garden shed"
    assert first.metadata["list"] == "Doing"
    assert first.metadata["labels"] == ["Outdoor", "red"]
    assert first.metadata["members"] == ["Alex Example"]
    assert first.metadata["archived"] is False
    assert "Two panels are **loose** after the storm." in first.body
    assert "**Due:** 2024-01-10T12:00:00.000Z (done)" in first.body
    assert "## Materials\n\n- [x] Nails\n- [ ] Sealant" in first.body
    assert "- [roof-sketch.png](https://example.com/roof-sketch.png)" in first.body
    assert "> Bought them.\n>\n> Receipt is in the drawer." in first.body
    assert first.body.index("**Sam Sample**") < first.body.index("**Alex Example**")


def test_archived_card_without_description():
    _, second = TrelloExtractor.extract(FIXTURE)
    assert second.metadata["archived"] is True
    assert second.body == "**Board:** Garden shed · **List:** Done · **Archived**"


def test_card_in_archived_list_is_archived(tmp_path):
    board = _board()
    board["lists"][0]["closed"] = True
    first = next(TrelloExtractor.extract(_write(tmp_path, board)))
    assert first.metadata["archived"] is True


def test_missing_references(tmp_path):
    card = {"id": "not-an-object-id", "name": "Loose card", "idList": "gone", "idLabels": ["gone"], "idMembers": ["gone"]}
    board = _board(cards=[card, "junk"], lists=[], labels=[], checklists=[])
    del board["members"], board["actions"]
    (item,) = TrelloExtractor.extract(_write(tmp_path, board))
    assert item.title == "Loose card"
    assert item.created_at is None
    assert item.metadata["list"] is None
    assert item.metadata["labels"] == []
    assert item.body == "**Board:** Garden shed"


def test_every_board_in_a_folder(tmp_path):
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        _write(tmp_path / name, _board(name=name))
    assert {i.metadata["board"] for i in TrelloExtractor.extract(tmp_path)} == {"one", "two"}
