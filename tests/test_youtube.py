import json
from pathlib import Path

import pytest

from unexport.core import detect, extract, registry
from unexport.extractors.youtube import YoutubeExtractor

FIXTURE = Path(__file__).parent / "fixtures" / "youtube"
HISTORY = FIXTURE / "Takeout" / "YouTube and YouTube Music" / "history" / "watch-history.json"


def _write(folder, data):
    file = folder / "watch-history.json"
    file.write_text(json.dumps(data), encoding="utf-8")
    return file


def _entry(**fields):
    return {"header": "YouTube", "title": "Watched Clip", "time": "2024-03-12T14:22:01.456Z", **fields}


def test_detected():
    assert "youtube" in registry()
    assert [d.extractor for d in detect(FIXTURE)] == [YoutubeExtractor]


@pytest.mark.parametrize("path", [HISTORY, HISTORY.parent, HISTORY.parents[1], HISTORY.parents[2]])
def test_detected_at_every_level(path):
    assert YoutubeExtractor.detect(path)
    assert len(list(extract(path))) == 2


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"header": "YouTube"},
        [{"title": "Some Show: Episode 1", "date": "2024-03-12"}],
        [{"header": "Search", "title": "Searched for x", "time": "2024-03-12T14:22:01Z", "products": ["Search"]}],
    ],
)
def test_other_exports_not_detected(tmp_path, data):
    assert not YoutubeExtractor.detect(_write(tmp_path, data))


def test_other_filenames_not_detected(tmp_path):
    file = tmp_path / "search-history.json"
    file.write_text(json.dumps([_entry()]), encoding="utf-8")
    assert not YoutubeExtractor.detect(file)
    assert not YoutubeExtractor.detect(tmp_path)


def test_monthly_digests():
    march, april = YoutubeExtractor.extract(FIXTURE)
    assert march.source == "youtube"
    assert march.kind == "activity"
    assert march.title == "YouTube watch history — 2024-03"
    assert march.created_at == "2024-03-12T14:22:01+00:00"
    assert march.metadata == {"period": "2024-03", "entries": 2, "channels": 2, "ads": 0}
    assert march.body == (
        "## 2024-03-12\n\n"
        "- 14:22 · [How to bake example bread](https://www.youtube.com/watch?v=EXAMPLE0001)"
        " — [Example Kitchen](https://www.youtube.com/channel/UCexample0000000000000001)\n"
        "- 20:05 · [Example Song \\[Live\\]](https://music.youtube.com/watch?v=EXAMPLE0002)"
        " — [Example Band - Topic](https://www.youtube.com/channel/UCexample0000000000000002) · YouTube Music"
    )
    # Removed video: no titleUrl, no subtitles.
    assert april.body == "## 2024-04-02\n\n- 07:15 · a video that has been removed"


@pytest.mark.parametrize(
    "time, created_at",
    [
        ("2024-03-12T14:22:01Z", "2024-03-12T14:22:01+00:00"),
        ("2024-03-12T14:22:01.4Z", "2024-03-12T14:22:01+00:00"),
        ("2024-03-12 14:22:01 UTC", "2024-03-12T14:22:01+00:00"),
        ("2024-04-01T01:00:00+02:00", "2024-03-31T23:00:00+00:00"),
        ("2024-03-31T23:00:00-0530", "2024-04-01T04:30:00+00:00"),
        ("2024-13-45T14:22:01Z", None),
        ("yesterday", None),
        (None, None),
    ],
)
def test_timestamp_formats(tmp_path, time, created_at):
    (item,) = YoutubeExtractor.extract(_write(tmp_path, [_entry(time=time)]))
    assert item.created_at == created_at
    assert item.metadata["period"] == (created_at[:7] if created_at else "undated")
    assert "Clip" in item.body


def test_ads_are_marked(tmp_path):
    (item,) = YoutubeExtractor.extract(_write(tmp_path, [_entry(details=[{"name": "From Google Ads"}])]))
    assert item.body.endswith("· ad")
    assert item.metadata["ads"] == 1
