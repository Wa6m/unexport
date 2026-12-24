from pathlib import Path

import pytest

from unexport.core import detect, registry
from unexport.extractors.strava import StravaExtractor, _iso_date

FIXTURE = Path(__file__).parent / "fixtures" / "strava"


def _write(tmp_path, *lines):
    (tmp_path / "activities.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return tmp_path


def test_detected():
    assert StravaExtractor.detect(FIXTURE)
    assert StravaExtractor.detect(FIXTURE / "activities.csv")
    assert "strava" in registry()
    assert [d.extractor for d in detect(FIXTURE)] == [StravaExtractor]


def test_does_not_claim_other_files(tmp_path):
    _write(tmp_path, "id,date,name", "1,2025-01-01,Something else")
    assert not StravaExtractor.detect(tmp_path)
    header = (FIXTURE / "activities.csv").read_text(encoding="utf-8")
    other = tmp_path / "other.csv"
    other.write_text(header, encoding="utf-8")
    assert not StravaExtractor.detect(other)


def test_extracts_items():
    items = list(StravaExtractor.extract(FIXTURE))
    assert [i.title for i in items] == ["Riverside Test Run", "Pool Practice", "Morning Stretch"]
    assert all(i.source == "strava" and i.kind == "activity" for i in items)
    run = items[0]
    assert run.item_id == "1000000001"
    assert run.created_at == "2025-05-12T20:54:00+00:00"
    assert "Easy loop, felt good.\nSecond lap was faster." in run.body
    assert "## Private note\n\nTry the blue shoes next time." in run.body


def test_units_of_repeated_columns():
    run, swim, _ = StravaExtractor.extract(FIXTURE)
    # The run is 4.21 (km) in the first Distance column and 4210.5 (m) in the second.
    assert run.metadata["distance_m"] == 4210.5
    assert "- **Distance:** 4.21 km" in run.body
    assert "- **Moving time:** 0:23:20" in run.body
    assert "- **Elapsed time:** 0:23:50" in run.body
    assert "- **Average speed:** 10.8 km/h" in run.body
    assert "- **Elevation gain:** 35 m" in run.body
    # Swims have meters in both columns.
    assert swim.metadata["distance_m"] == 1000
    assert "- **Distance:** 1000 m" in swim.body


@pytest.mark.parametrize(
    "activity_type, summary, meters", [("Ride", "12.5", 12500), ("Swim", "400.0", 400)]
)
def test_falls_back_to_summary_distance(tmp_path, activity_type, summary, meters):
    _write(
        tmp_path,
        "Activity ID,Activity Date,Activity Name,Activity Type,Distance,Distance",
        f'1,"May 1, 2025, 7:00:00 AM",Test,{activity_type},{summary},',
    )
    (item,) = StravaExtractor.extract(tmp_path)
    assert item.metadata["distance_m"] == meters


def test_empty_fields_are_left_out():
    yoga = list(StravaExtractor.extract(FIXTURE))[2]
    for label in ("Distance", "heart rate", "Calories", "Gear", "Description", "Private note"):
        assert label not in yoga.body
    assert set(yoga.metadata) == {"activity_type", "moving_time_s", "elapsed_time_s"}


@pytest.mark.parametrize(
    "value, expected",
    [
        ("May 14, 2025, 12:05:09 AM", "2025-05-14T00:05:09+00:00"),
        ("May 14, 2025, 12:05:09 PM", "2025-05-14T12:05:09+00:00"),
        ("May 14, 2025, 8:05:09\u202fPM", "2025-05-14T20:05:09+00:00"),
        ("Nov 12, 2022, 11:30:21", "2022-11-12T11:30:21+00:00"),
        ("22 May 2024, 08:19:26", "2024-05-22T08:19:26+00:00"),
        ("5 Sept 2024, 18:00:00", "2024-09-05T18:00:00+00:00"),
        ("Feb 31, 2025, 8:00:00 AM", None),
        ("not a date", None),
        ("", None),
    ],
)
def test_dates(value, expected):
    assert _iso_date(value) == expected
