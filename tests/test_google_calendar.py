from pathlib import Path

import pytest

from unexport.core import registry
from unexport.extractors.google_calendar import GoogleCalendarExtractor as Calendar

FIXTURE = Path(__file__).parent / "fixtures" / "google_calendar"
SOURCE = FIXTURE / "Takeout" / "Calendar" / "Workshop.ics"


@pytest.mark.parametrize("path", [FIXTURE, SOURCE.parent.parent, SOURCE.parent, SOURCE])
def test_takeout_and_standalone_calendar(path):
    assert Calendar.detect(path)
    assert "google-calendar" in registry()
    meeting, holiday = Calendar.extract(path)
    assert (meeting.source, meeting.kind) == ("google-calendar", "activity")
    assert meeting.item_id == "planning@example.org"
    assert meeting.title == "Planning, round two"
    assert meeting.created_at == "2026-05-02T17:00:00+00:00"
    assert meeting.metadata["start"] == "2026-05-12T09:00:00"
    assert meeting.metadata["end"] == "2026-05-12T10:00:00"
    assert meeting.metadata["start_tzid"] == "Europe/Paris"
    assert meeting.metadata["location"] == "Room 2, Workshop"
    assert meeting.metadata["attendees"] == ["north@example.org", "south@example.org"]
    assert meeting.metadata["description"] == "Bring the poster and the folded map.\nBudget; check with the team."
    for text in ("Europe/Paris", "Room 2, Workshop", "north@example.org", "folded map."):
        assert text in meeting.body
    assert "Alarm text" not in meeting.body
    assert holiday.metadata["start"] == "2026-05-15"
    assert holiday.metadata["end"] == "2026-05-16"
    assert holiday.created_at == "2026-05-15"
    assert "2026-05-15" in holiday.body
    assert "exclusive" in holiday.body


def test_more_than_one_calendar_and_utf8_fold(tmp_path):
    (tmp_path / "one.ics").write_bytes(SOURCE.read_bytes())
    (tmp_path / "two.ics").write_bytes(
        b"\xef\xbb\xbfBEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20260401T100000Z\r\n"
        b"SUMMARY:Caf\xc3\r\n\t\xa9\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    *others, event = Calendar.extract(tmp_path)
    assert len(others) == 2
    assert event.title == "Café"
    assert event.created_at == "2026-04-01T10:00:00+00:00"


def test_recurrence_override_is_a_separate_event(tmp_path):
    path = tmp_path / "team.ics"
    path.write_text(
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:meet\nDTSTART:20260601T090000Z\n"
        "RRULE:FREQ=WEEKLY;COUNT=4\nEND:VEVENT\n"
        "BEGIN:VEVENT\nUID:meet\nRECURRENCE-ID:20260608T090000Z\n"
        "DTSTART:20260608T110000Z\nEND:VEVENT\nEND:VCALENDAR\n"
    )
    series, moved = Calendar.extract(path)
    assert series.item_id == "meet"
    assert series.metadata["rrule"] == "FREQ=WEEKLY;COUNT=4"
    assert moved.item_id == "meet/20260608T090000Z"
    assert moved.metadata["start"] == "2026-06-08T11:00:00+00:00"
    assert moved.title == "Untitled event"


@pytest.mark.parametrize("data", [
    "BEGIN:VEVENT\nSUMMARY:Orphan\nEND:VEVENT",
    "BEGIN:VCALENDAR\nBEGIN:VTODO\nSUMMARY:Buy tea\nEND:VTODO\nEND:VCALENDAR",
    "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Truncated",
    "BEGIN:VCALENDAR\nBEGIN:VEVENT\nEND:VEVENT\nEND:VCALENDAR",
])
def test_unrelated_or_incomplete_file(tmp_path, data):
    (tmp_path / "example.ics").write_text(data)
    (tmp_path / "other.txt").write_bytes(SOURCE.read_bytes())
    assert not Calendar.detect(tmp_path)
    assert list(Calendar.extract(tmp_path)) == []
    assert not Calendar.detect(tmp_path / "other.txt")
