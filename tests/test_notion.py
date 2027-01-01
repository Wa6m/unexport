from pathlib import Path
from zipfile import ZipFile

from unexport.core import extract, registry
from unexport.extractors.notion import NotionExtractor, _split_name

FIXTURE = Path(__file__).parent / "fixtures" / "notion"
EXPORT = FIXTURE / "Export"
PAGE = EXPORT / "Project Plan 0123456789abcdef0123456789abcdef.md"


def test_detected():
    assert registry()["notion"] is NotionExtractor
    assert NotionExtractor.detect(FIXTURE)
    assert NotionExtractor.detect(EXPORT)
    assert NotionExtractor.detect(PAGE)


def test_split_name_strips_only_notion_hash():
    assert _split_name("Project Plan 0123456789ABCDEF0123456789abcdef") == (
        "Project Plan",
        "0123456789abcdef0123456789abcdef",
    )
    assert _split_name("Plain note") == ("Plain note", None)
    assert _split_name("Short hash 1234abcd") == ("Short hash 1234abcd", None)


def test_extracts_pages_and_database():
    items = {item.title: item for item in NotionExtractor.extract(FIXTURE)}
    assert set(items) == {"Project Plan", "Meeting Notes", "Reading List"}

    page = items["Project Plan"]
    assert (page.source, page.kind) == ("notion", "note")
    assert page.body.startswith("# Project Plan\n\nShip the **first release** in May.")
    assert page.created_at is None
    assert page.item_id == "0123456789abcdef0123456789abcdef"
    assert page.metadata == {
        "path": "Export/Project Plan 0123456789abcdef0123456789abcdef.md",
        "page_id": "0123456789abcdef0123456789abcdef",
        "parent": "Export",
    }

    nested = items["Meeting Notes"]
    assert nested.item_id == "fedcba9876543210fedcba9876543210"
    assert nested.metadata["parent"] == "Export/Project Plan"
    assert "<aside>" in nested.body

    database = items["Reading List"]
    assert database.kind == "note"
    assert database.created_at == "2026-02-10T16:00:00.000Z"
    assert database.metadata["columns"] == ["Name", "Created time", "Tags", "Notes"]
    assert database.metadata["row_count"] == 2
    assert database.metadata["parent"] == "Export"
    assert database.body.splitlines() == [
        "| Name | Created time | Tags | Notes |",
        "| --- | --- | --- | --- |",
        "| Book one | 2026-02-10T16:00:00.000Z | classic | A \\| B |",
        "| Book two | 2026-02-11T09:30:00.000Z | scifi | Line one<br>Line two |",
    ]


def test_reads_zip_export(tmp_path):
    archive = tmp_path / "notion-export.zip"
    with ZipFile(archive, "w") as export:
        for file in EXPORT.rglob("*"):
            if file.is_file():
                export.write(file, file.relative_to(FIXTURE).as_posix())
    from_zip = {item.title: item for item in extract(archive)}
    from_dir = {item.title: item for item in NotionExtractor.extract(FIXTURE)}
    assert from_zip == from_dir


def test_detection_needs_a_hash_name_and_a_heading(tmp_path):
    assert not NotionExtractor.detect(tmp_path)
    (tmp_path / "notes.md").write_text("# Plain markdown\n\nNo Notion id here.\n", encoding="utf-8")
    assert not NotionExtractor.detect(tmp_path)
    (tmp_path / "Page 0123456789abcdef0123456789abcdef.md").write_text("No heading, just text.\n", encoding="utf-8")
    assert not NotionExtractor.detect(tmp_path)
    (tmp_path / "Scratch 0123456789abcdef0123456789abcdef.txt").write_text("# Wrong extension\n", encoding="utf-8")
    assert not NotionExtractor.detect(tmp_path)
    nested = tmp_path / "Export" / "Section"
    nested.mkdir(parents=True)
    (nested / "Real Page 00112233445566778899aabbccddeeff.md").write_text("# Real Page\n\nBody.\n", encoding="utf-8")
    assert NotionExtractor.detect(tmp_path)


def test_skips_empty_pages_and_blank_database(tmp_path):
    (tmp_path / "Empty 0123456789abcdef0123456789abcdef.md").write_text("   \n", encoding="utf-8")
    (tmp_path / "Blank 1123456789abcdef0123456789abcdef.csv").write_text("\n\n", encoding="utf-8")
    (tmp_path / "Kept 2123456789abcdef0123456789abcdef.md").write_text("# Kept\n\nUseful text.\n", encoding="utf-8")
    (items,) = list(NotionExtractor.extract(tmp_path))
    assert items.title == "Kept"
    assert items.body == "# Kept\n\nUseful text."


def test_database_without_created_time_or_iso_date(tmp_path):
    (tmp_path / "Tasks 0123456789abcdef0123456789abcdef.csv").write_text(
        "Name,Status\nWrite docs,Done\n", encoding="utf-8"
    )
    (tmp_path / "Log 1123456789abcdef0123456789abcdef.csv").write_text(
        "Name,Created time\nEntry,last Tuesday\n", encoding="utf-8"
    )
    (tmp_path / "Empty Table 2123456789abcdef0123456789abcdef.csv").write_text(
        "Name,Owner\n", encoding="utf-8"
    )
    items = {item.title: item for item in NotionExtractor.extract(tmp_path)}
    assert items["Tasks"].created_at is None
    assert items["Tasks"].body.splitlines() == [
        "| Name | Status |",
        "| --- | --- |",
        "| Write docs | Done |",
    ]
    assert items["Log"].created_at is None
    assert items["Empty Table"].created_at is None
    assert items["Empty Table"].metadata["row_count"] == 0
    assert items["Empty Table"].body.splitlines() == ["| Name | Owner |", "| --- | --- |"]


def test_page_without_hash_uses_heading(tmp_path):
    (tmp_path / "Scratchpad.md").write_text("# Scratchpad\n\nLoose note.\n", encoding="utf-8")
    (item,) = list(NotionExtractor.extract(tmp_path))
    assert item.title == "Scratchpad"
    assert item.metadata == {"path": "Scratchpad.md"}
    assert item.item_id == "Scratchpad.md"
