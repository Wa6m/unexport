import json
from pathlib import Path

from unexport.core import detect, registry
from unexport.extractors.spotify import SpotifyExtractor

FIXTURE = Path(__file__).parent / "fixtures" / "spotify"


def test_detected():
    assert SpotifyExtractor.detect(FIXTURE)
    assert SpotifyExtractor.detect(FIXTURE / "StreamingHistory_music_0.json")
    assert "spotify" in registry()
    assert SpotifyExtractor.name in [d.extractor.name for d in detect(FIXTURE)]


def test_extracts_items():
    items = list(SpotifyExtractor.extract(FIXTURE))
    assert len(items) == 2
    for item in items:
        assert item.source == "spotify"
        assert item.kind == "activity"
        assert item.title.startswith("Spotify streaming — ")
        assert item.body.strip()
        assert item.created_at
        assert item.metadata["streams"] == len(item.body.splitlines())

    jan, feb = items
    assert "2026-01" in jan.title
    assert "Made-Up Song" in jan.body
    assert "Example Artist" in jan.body
    assert "3:21" in jan.body
    assert jan.created_at == "2026-01-02T14:22:00"
    assert jan.metadata["month"] == "2026-01"
    assert jan.metadata["total_ms_played"] == 381000

    assert "2026-02" in feb.title
    assert "Pretend Track" in feb.body
    assert feb.created_at == "2026-02-01T20:15:00"


def test_newer_history_format(tmp_path):
    record = {
        "ts": "2025-06-10 11:30",
        "master_metadata_track_name": "Made-Up Song",
        "master_metadata_album_artist_name": "Example Artist",
        "master_metadata_album_album_name": "Fake Album",
        "spotify_track_uri": "spotify:track:0000000000000000000000",
        "ms_played": 120000,
        "platform": "Linux",
    }
    source = tmp_path / "StreamingHistory_music_0.json"
    source.write_text(json.dumps([record]), encoding="utf-8")
    assert SpotifyExtractor.detect(tmp_path)
    items = list(SpotifyExtractor.extract(tmp_path))
    assert len(items) == 1
    assert items[0].created_at == "2025-06-10T11:30:00"
    assert "Made-Up Song" in items[0].body
    assert "Example Artist" in items[0].body
    assert "2:00" in items[0].body


def test_no_false_positives(tmp_path):
    (tmp_path / "StreamingHistory_music_0.json").write_text(
        json.dumps([{"foo": "bar"}]), encoding="utf-8"
    )
    assert not SpotifyExtractor.detect(tmp_path)
    assert not SpotifyExtractor.detect(FIXTURE.parent / "chatgpt")
