from pathlib import Path

from unexport.core import registry
from unexport.extractors.kindle import KindleExtractor

FIXTURE = Path(__file__).parent / "fixtures" / "kindle"


def test_detected():
    assert KindleExtractor.detect(FIXTURE)
    assert "kindle" in registry()


def test_extracts_items():
    items = list(KindleExtractor.extract(FIXTURE))
    assert items, "fixture produced no items"
    first = items[0]
    assert first.source == "kindle"
    assert first.title
    assert first.body.strip()
