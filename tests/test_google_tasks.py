import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from unexport.core import extract, registry
from unexport.extractors.google_tasks import GoogleTasksExtractor

FIXTURE = Path(__file__).parent / "fixtures" / "google_tasks"
SOURCE = FIXTURE / "Takeout" / "Tasks" / "Tasks.json"


def test_detected():
    assert registry()["google-tasks"] is GoogleTasksExtractor
    for path in (FIXTURE, SOURCE.parent.parent, SOURCE.parent, SOURCE):
        assert GoogleTasksExtractor.detect(path)


def test_one_checklist_per_list(tmp_path):
    archive = tmp_path / "export.zip"
    with ZipFile(archive, "w") as export:
        export.write(SOURCE, "Takeout/Tasks/Tasks.json")
    first, second = extract(archive)
    assert [first, second] == list(GoogleTasksExtractor.extract(SOURCE))
    assert (first.source, first.kind) == ("google-tasks", "note")
    assert (first.title, first.item_id) == ("Model planets", "list-orbit")
    assert first.created_at == "2028-02-10T16:00:00Z"
    assert first.metadata["task_count"] == 2
    assert first.metadata["completed_count"] == 1
    assert first.body.splitlines() == [
        "- [ ] Paint Saturn (due 2028-02-14)",
        "  Use gold paint.",
        "  Leave space for rings.",
        "- [x] Cut out the Sun (completed 2028-02-09T12:34:00Z)",
    ]
    assert second.title == "Paper kites"
    assert second.body == "- [x] Fold the wings"
    assert second.created_at is None


def test_takeout_items_wrapper(tmp_path):
    task = {"kind": "tasks#task", "title": "Glue the tail", "completed": "2028-03-10T10:00:00Z"}
    task_list = {"kind": "tasks#tasks", "title": "Kites", "items": [task]}
    data = {"kind": "tasks#taskLists", "items": [task_list]}
    (tmp_path / "Tasks.json").write_text(json.dumps(data), encoding="utf-8")
    assert GoogleTasksExtractor.detect(tmp_path)
    (item,) = GoogleTasksExtractor.extract(tmp_path)
    assert item.title == "Kites"
    assert item.body == "- [x] Glue the tail (completed 2028-03-10T10:00:00Z)"


def test_reopened_task_keeps_its_notes_and_local_due_date(tmp_path):
    task = {
        "notes": "Check the string length",
        "status": "needsAction",
        "completed": "2028-02-01T18:20:00Z",
        "due": "2028-03-01T00:00:00+10:00",
    }
    path = tmp_path / "Tasks.json"
    path.write_text(json.dumps([{"tasks": [task]}]), encoding="utf-8")
    (item,) = GoogleTasksExtractor.extract(path)
    assert item.title == "Untitled task list"
    assert item.body == "- [ ] Untitled task (due 2028-03-01)\n  Check the string length"
    assert item.metadata["completed_count"] == 0


def test_skips_bad_records_without_losing_valid_tasks(tmp_path):
    valid = {"title": "Trim the paper", "notes": 42, "due": "not a date"}
    data = [
        None,
        {"tasks": []},
        {"tasks": "wrong"},
        {
            "title": "Tools",
            "created": "2028-03-01",
            "updated": "2028-03-03",
            "tasks": [None, {}, {"title": 3}, valid],
        },
    ]
    (tmp_path / "Tasks.json").write_text(json.dumps(data), encoding="utf-8")
    (item,) = GoogleTasksExtractor.extract(tmp_path)
    assert item.body == "- [ ] Trim the paper"
    assert item.metadata["task_count"] == 1
    assert item.created_at == "2028-03-01"
    assert item.metadata["updated_at"] == "2028-03-03"


@pytest.mark.parametrize(
    "contents",
    [
        "{",
        '{"tasks": []}',
        '[{"title": "Other", "tasks": ["one"]}]',
        '{"items": [{"title": "Other", "items": [{"title": "Something"}]}]}',
    ],
)
def test_unrelated_or_malformed_tasks_json(tmp_path, contents):
    (tmp_path / "Tasks.json").write_text(contents, encoding="utf-8")
    (tmp_path / "Other.json").write_bytes(SOURCE.read_bytes())
    assert not GoogleTasksExtractor.detect(tmp_path)
    assert not GoogleTasksExtractor.detect(tmp_path / "Other.json")
    assert list(GoogleTasksExtractor.extract(tmp_path)) == []
