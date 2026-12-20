"""The files of the RASTATIME export: meta file and data extract."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from rastarewind.export import (
    ContractError,
    UnknownVersion,
    instant,
    picture_name,
    read_extract,
    read_meta,
    sha256_of,
)

WINTER = timezone(timedelta(hours=1))
NAME = "2026-12-06 14-00.mp3"
NOW = datetime(2026, 12, 6, 17, 10, tzinfo=UTC)


def write(path, data):
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# times
# ---------------------------------------------------------------------------


def test_time_keeps_its_offset():
    moment = instant("2026-12-06T14:00:00.142+01:00", "created")
    assert moment == datetime(2026, 12, 6, 13, 0, 0, 142000, tzinfo=UTC)
    assert moment.utcoffset() == timedelta(hours=1)
    assert moment.date() == date(2026, 12, 6)


@pytest.mark.parametrize("value", ["2026-12-06T14:00:00", "yesterday", "", None, 1733490000, []])
def test_time_without_offset_or_no_time_at_all(value):
    with pytest.raises(ContractError):
        instant(value, "created")


# ---------------------------------------------------------------------------
# meta file
# ---------------------------------------------------------------------------


def meta(**changes) -> dict:
    data = {
        "schema_version": 1,
        "file": NAME,
        "size": 57600670,
        "sha256": "3f5a" * 16,
        "created": "2026-12-06T14:00:00.142+01:00",
        "modified": "2026-12-06T15:00:00.020+01:00",
    }
    data.update(changes)
    return {key: value for key, value in data.items() if value is not ...}


def test_meta_file(tmp_path):
    found = read_meta(write(tmp_path / "m.json", meta(later_addition="ignored")), NAME)
    assert (found.file, found.size, found.sha256) == (NAME, 57600670, "3f5a" * 16)
    assert found.created == datetime(2026, 12, 6, 13, 0, 0, 142000, tzinfo=UTC)
    assert found.modified == datetime(2026, 12, 6, 14, 0, 0, 20000, tzinfo=UTC)
    assert found.created.utcoffset() == timedelta(hours=1)


def test_meta_file_from_before_the_pieces_speaks_of_an_hour(tmp_path):
    assert read_meta(write(tmp_path / "m.json", meta()), NAME).segment_minutes == 60


@pytest.mark.parametrize("minutes", [60, 30, 15, 10])
def test_meta_file_says_how_long_its_piece_is(tmp_path, minutes):
    data = meta(segment_start="2026-12-06T14:00:00.000+01:00", segment_minutes=minutes)
    assert read_meta(write(tmp_path / "m.json", data), NAME).segment_minutes == minutes


@pytest.mark.parametrize("value", [20, 0, "15", 15.0, True])
def test_meta_file_with_a_length_nobody_knows_is_still_a_meta_file(tmp_path, value):
    found = read_meta(write(tmp_path / "m.json", meta(segment_minutes=value)), NAME)
    assert found.segment_minutes is None
    assert found.size == 57600670


@pytest.mark.parametrize(
    "changes",
    [
        {"file": "2026-12-06 15-00.mp3"},
        {"file": ...},
        {"size": -1},
        {"size": "57600670"},
        {"size": True},
        {"size": 1.5},
        {"sha256": "3F5A" * 16},
        {"sha256": "3f5a"},
        {"sha256": None},
        {"created": "2026-12-06T14:00:00"},
        {"modified": ...},
        {"created": "2026-12-06T15:00:01+01:00"},  # after modified
        {"schema_version": ...},
        {"schema_version": "1"},
    ],
)
def test_meta_file_that_is_not_one(tmp_path, changes):
    with pytest.raises(ContractError) as caught:
        read_meta(write(tmp_path / "m.json", meta(**changes)), NAME)
    assert not isinstance(caught.value, UnknownVersion)


def test_meta_file_of_a_later_version_is_told_apart(tmp_path):
    with pytest.raises(UnknownVersion):
        read_meta(write(tmp_path / "m.json", meta(schema_version=2)), NAME)


def test_meta_file_that_cannot_be_read(tmp_path):
    for content in ("{ not json", "[1, 2]", "x" * 70000):
        with pytest.raises(ContractError):
            read_meta(write(tmp_path / "m.json", content), NAME)
    with pytest.raises(ContractError):
        read_meta(tmp_path / "missing.json", NAME)


def test_checksum_of_a_file(tmp_path):
    audio = tmp_path / NAME
    audio.write_bytes(b"audio" * 1000000)
    assert sha256_of(audio) == hashlib.sha256(b"audio" * 1000000).hexdigest()


# ---------------------------------------------------------------------------
# data extract
# ---------------------------------------------------------------------------


def extract(**changes) -> dict:
    data = {
        "schema_version": 1,
        "generated": "2026-12-06T18:05:12.000+01:00",
        "window": {
            "start": "2026-11-29T00:00:00.000+01:00",
            "end": "2026-12-06T18:05:12.000+01:00",
        },
        "station": {"name": "Example Radio", "timezone": "Europe/Berlin"},
        "shows": [
            {
                "id": 12,
                "name": "Morning Show",
                "description": "News, music and guests.",
                "genre": "Talk",
                "url": "https://example.org/morning",
                "color": "ffffff",
                "background_color": "3366cc",
            },
            {"id": 13, "name": "Night Mix", "description": None, "genre": None, "url": None},
        ],
        "episodes": [
            {
                "id": 4711,
                "show_id": 12,
                "starts": "2026-12-06T08:00:00.000+01:00",
                "ends": "2026-12-06T10:00:00.000+01:00",
                "description": "With a guest from the city council.",
            },
            {
                "id": 4712,
                "show_id": 13,
                "starts": "2026-12-06T00:30:00.000+01:00",
                "ends": "2026-12-06T02:00:00.000+01:00",
                "description": None,
            },
        ],
        "history": [{"id": 98765, "starts": "2026-12-06T08:03:12.500+01:00", "title": "x"}],
    }
    data.update(changes)
    return {key: value for key, value in data.items() if value is not ...}


def test_extract(tmp_path):
    found = read_extract(write(tmp_path / "e.json", extract()), NOW)
    assert found.generated == datetime(2026, 12, 6, 17, 5, 12, tzinfo=UTC)
    assert found.window_start == datetime(2026, 11, 28, 23, tzinfo=UTC)
    assert (found.station_name, found.timezone) == ("Example Radio", "Europe/Berlin")
    assert found.delivered_until is None
    assert found.unnamed_shows == ()
    assert found.shows[0] == {
        "id": 12,
        "name": "Morning Show",
        "description": "News, music and guests.",
        "genre": "Talk",
        "url": "https://example.org/morning",
        # the colour of the show in the calendar, not that of the writing on it
        "colour": "3366cc",
        "image": None,
    }
    assert found.shows[1]["colour"] is None
    assert (found.station_image, found.track_images) == (None, ())
    assert found.episodes[0] == {
        "id": 4711,
        "show_id": 12,
        "starts_utc": "2026-12-06T07:00:00.000Z",
        "ends_utc": "2026-12-06T09:00:00.000Z",
        "description": "With a guest from the city council.",
        "local_day": "2026-12-06",
        "utc_offset": 60,
    }


def test_day_of_the_station_comes_from_the_offsets(tmp_path):
    found = read_extract(write(tmp_path / "e.json", extract()), NOW)
    assert found.day == date(2026, 12, 6)
    # midnight in the station's zone, not in UTC
    assert found.day_ends == datetime(2026, 12, 6, 23, tzinfo=UTC)
    # 00:30 local is still the 5th in UTC, but the 6th at the station
    assert found.episodes[1]["starts_utc"] == "2026-12-05T23:30:00.000Z"
    assert found.episodes[1]["local_day"] == "2026-12-06"


def test_extract_with_the_delivered_until_addition(tmp_path):
    data = extract(delivered_until="2026-12-06T18:00:00.000+01:00")
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert found.delivered_until == datetime(2026, 12, 6, 17, tzinfo=UTC)
    # one that cannot be right is left out, the extract still counts
    for value in ("2026-12-06T19:00:00.000+01:00", "soon", 5):
        found = read_extract(write(tmp_path / "e.json", extract(delivered_until=value)), NOW)
        assert found.delivered_until is None


def test_show_without_a_name_is_left_out_with_its_episodes(tmp_path):
    # the exclusion list goes by name; the rest of the extract still counts
    for nameless in ({"id": 12}, {"id": 12, "name": "  "}, {"id": 12, "name": 7}):
        data = extract(shows=[nameless, {"id": 13, "name": "Night Mix"}])
        found = read_extract(write(tmp_path / "e.json", data), NOW)
        assert [show["id"] for show in found.shows] == [13]
        assert [episode["id"] for episode in found.episodes] == [4712]
        assert found.unnamed_shows == (12,)


def test_extract_without_episodes_is_an_extract(tmp_path):
    found = read_extract(write(tmp_path / "e.json", extract(shows=[], episodes=[])), NOW)
    assert found.shows == () and found.episodes == ()


def episodes_with(**changes) -> list[dict]:
    entry = dict(extract()["episodes"][0])
    entry.update(changes)
    return [{key: value for key, value in entry.items() if value is not ...}]


@pytest.mark.parametrize(
    "changes",
    [
        {"generated": "2026-12-06T18:05:12"},
        {"generated": "2026-12-06T18:30:00.000+01:00"},  # 20 minutes ahead of this machine
        {"window": ...},
        {"window": {"start": "2026-11-29T00:00:00.000+01:00"}},
        {"window": {"start": "2026-12-07T00:00:00+01:00", "end": "2026-12-06T18:05:12+01:00"}},
        {"shows": ...},
        {"shows": {"12": "Morning Show"}},
        {"shows": [{"id": "12", "name": "Morning Show"}]},
        {"shows": [{"id": 12, "name": "Morning Show"}]},  # episode 4712 has no show
        {"episodes": ...},
        {"episodes": "none"},
        {"episodes": episodes_with(id="4711")},
        {"episodes": episodes_with(show_id=None)},
        {"episodes": episodes_with(show_id=99)},
        {"episodes": episodes_with(starts="2026-12-06T08:00:00")},
        {"episodes": episodes_with(ends=...)},
        {"episodes": episodes_with() + episodes_with()},
        {"history": {}},
    ],
)
def test_extract_that_is_not_one(tmp_path, changes):
    with pytest.raises(ContractError) as caught:
        read_extract(write(tmp_path / "e.json", extract(**changes)), NOW)
    assert not isinstance(caught.value, UnknownVersion)


def test_extract_of_a_later_version_is_told_apart(tmp_path):
    with pytest.raises(UnknownVersion):
        read_extract(write(tmp_path / "e.json", extract(schema_version=2)), NOW)


def test_unknown_keys_and_odd_optional_values_are_ignored(tmp_path):
    data = extract(segments=[{"anything": 1}], station="unnamed")
    data["shows"][0]["description"] = 17
    data["episodes"][0]["new_key"] = True
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert found.shows[0]["description"] is None
    assert found.station_name == ""
    assert len(found.episodes) == 2


def test_pictures_are_named_by_what_their_content_is(tmp_path):
    one, two, three = "a" * 64 + ".jpg", "b" * 64 + ".png", "c" * 64 + ".webp"
    data = extract()
    data["station"]["image"] = two
    data["shows"][0]["image"] = one
    data["shows"][1]["image"] = "../" + one
    data["history"] = [
        {"id": 1, "image": three},
        {"id": 2, "image": three},
        {"id": 3, "image": "cover.jpg"},
        {"id": 4, "image": None},
        {"id": 5},
        "not an entry",
    ]
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert [show["image"] for show in found.shows] == [one, None]
    assert (found.station_image, found.track_images) == (two, (three,))
    for wrong in ("A" * 64 + ".jpg", "a" * 63 + ".jpg", "a" * 64 + ".gif", "a" * 64, 7, None):
        assert picture_name(wrong) is None
