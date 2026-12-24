from pathlib import Path

from unexport.core import registry
from unexport.extractors.goodreads import GoodreadsExtractor

FIXTURE = Path(__file__).parent / "fixtures" / "goodreads"


def test_detected():
    assert GoodreadsExtractor.detect(FIXTURE)
    assert GoodreadsExtractor.detect(FIXTURE / "goodreads_library_export.csv")
    assert "goodreads" in registry()


def test_ignores_other_csv_files(tmp_path):
    other = tmp_path / "library.csv"
    other.write_bytes((FIXTURE / "goodreads_library_export.csv").read_bytes())
    assert not GoodreadsExtractor.detect(tmp_path)
    (tmp_path / "goodreads_library_export.csv").write_text("Title,Author\nA,B\n", encoding="utf-8")
    assert not GoodreadsExtractor.detect(tmp_path)


def test_extracts_read_book():
    book = list(GoodreadsExtractor.extract(FIXTURE))[0]
    assert book.source == "goodreads"
    assert book.kind == "saved"
    assert book.title == "The Paper Lighthouse (Harbor, #1)"
    assert book.created_at == "2024-01-15"
    assert book.item_id == "1001"
    assert book.metadata == {
        "author": "Jane Example",
        "rating": 4,
        "shelves": ["read", "favorites", "sci-fi"],
        "date_read": "2024-02-10",
        "isbn13": "9780000000001",
        "pages": 312,
    }
    assert "- **My rating:** 4/5" in book.body
    assert "Loved the ending.\n\nTom & Ada were great." in book.body
    assert "## Private notes\n\nLent to Sam" in book.body


def test_unrated_unread_book_has_no_empty_fields():
    books = list(GoodreadsExtractor.extract(FIXTURE))
    assert len(books) == 2
    book = books[1]
    assert book.metadata["rating"] is None
    assert book.metadata["isbn13"] is None
    assert book.metadata["shelves"] == ["to-read"]
    assert "rating" not in book.body
    assert "Date read" not in book.body
    assert "## " not in book.body
