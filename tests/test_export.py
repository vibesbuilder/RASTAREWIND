"""The files of the RASTATIME export: meta file and data extract."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from rastarewind.export import (
    KIND_MAX,
    ContractError,
    UnknownVersion,
    instant,
    kind_of,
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
        "type": None,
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


def test_a_show_says_what_type_it_has_at_the_studio(tmp_path):
    data = extract()
    data["shows"][0]["type"] = {"code": "repeat", "name": " Repeat ", "counts_as_repeat": True}
    data["shows"][1]["type"] = {"code": "live"}
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    # its code and its name, as they are written; one of the two is enough
    assert found.shows[0]["type"] == ("repeat", "Repeat")
    assert found.shows[1]["type"] == ("live", "")
    data["shows"][1]["type"] = {"name": "Live", "code": None}
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert found.shows[1]["type"] == ("", "Live")
    # no more of a word than a type has letters
    long = {"code": "c" * 200, "name": "n" * 200}
    assert kind_of(long) == ("c" * KIND_MAX, "n" * KIND_MAX)


@pytest.mark.parametrize(
    "said",
    [
        None,
        "repeat",
        7,
        [],
        {},
        {"code": 7},
        {"code": "", "name": "  "},
        {"code": "re\npeat", "name": "Repeat"},
        {"name": None},
    ],
)
def test_a_type_that_cannot_be_read_is_none_and_the_extract_counts(tmp_path, said):
    data = extract()
    data["shows"][0]["type"] = said
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert found.shows[0]["type"] is None
    assert len(found.shows) == 2 and len(found.episodes) == 2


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


# ---------------------------------------------------------------------------
# what is planned for the days ahead (docs/RASTAREWIND_EXPORT_UPCOMING.md)
# ---------------------------------------------------------------------------


def planned(**changes) -> dict:
    entry = {
        "id": 4790,
        "show_id": 12,
        "starts": "2026-12-07T08:00:00.000+01:00",
        "ends": "2026-12-07T10:00:00.000+01:00",
        "description": None,
    }
    entry.update(changes)
    return {key: value for key, value in entry.items() if value is not ...}


def upcoming(*episodes, end="2027-01-06T00:00:00.000+01:00") -> dict:
    return {"end": end, "episodes": list(episodes)}


def test_extract_from_before_the_addition_says_nothing_about_the_days_ahead(tmp_path):
    found = read_extract(write(tmp_path / "e.json", extract()), NOW)
    assert (found.upcoming_end, found.upcoming, found.upcoming_left_out) == (None, (), 0)


def test_extract_says_what_is_planned_for_the_days_ahead(tmp_path):
    tonight = planned(
        id=4791,
        show_id=13,
        starts="2026-12-06T23:00:00.000+01:00",
        ends="2026-12-07T01:00:00.000+01:00",
        description="Late.",
    )
    data = extract(upcoming=upcoming(planned(), tonight))
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert found.upcoming_end == datetime(2027, 1, 5, 23, tzinfo=UTC)
    assert found.upcoming_left_out == 0
    # the soonest first, whatever the order of the list; rows like those of the window
    assert [row["id"] for row in found.upcoming] == [4791, 4790]
    assert found.upcoming[0] == {
        "id": 4791,
        "show_id": 13,
        "starts_utc": "2026-12-06T22:00:00.000Z",
        "ends_utc": "2026-12-07T00:00:00.000Z",
        "description": "Late.",
        "local_day": "2026-12-06",
        "utc_offset": 60,
    }
    # the episodes of the window are what they were
    assert [row["id"] for row in found.episodes] == [4711, 4712]


def test_a_date_after_a_clock_change_carries_the_offset_of_its_day(tmp_path):
    summer = planned(starts="2027-03-28T08:00:00.000+02:00", ends="2027-03-28T10:00:00.000+02:00")
    data = extract(upcoming=upcoming(summer, end="2027-04-06T00:00:00.000+02:00"))
    (row,) = read_extract(write(tmp_path / "e.json", data), NOW).upcoming
    assert (row["starts_utc"], row["local_day"]) == ("2027-03-28T06:00:00.000Z", "2027-03-28")
    assert row["utc_offset"] == 120


def test_nothing_planned_is_not_the_same_as_nothing_said(tmp_path):
    found = read_extract(write(tmp_path / "e.json", extract(upcoming=upcoming())), NOW)
    assert found.upcoming_end is not None and found.upcoming == ()


@pytest.mark.parametrize(
    "said",
    [
        None,
        "soon",
        [],
        {},
        {"episodes": []},
        {"end": "2027-01-06T00:00:00.000+01:00"},
        {"end": "2027-01-06T00:00:00.000+01:00", "episodes": {}},
        {"end": "2027-01-06T00:00:00.000", "episodes": []},
        {"end": 5, "episodes": []},
        # not later than the extract itself
        {"end": "2026-12-06T18:05:12.000+01:00", "episodes": []},
    ],
)
def test_a_key_that_is_not_what_the_addition_describes_counts_as_missing(tmp_path, said):
    found = read_extract(write(tmp_path / "e.json", extract(upcoming=said)), NOW)
    assert (found.upcoming_end, found.upcoming, found.upcoming_left_out) == (None, (), 0)
    # the extract is an extract all the same
    assert len(found.episodes) == 2


@pytest.mark.parametrize(
    "wrong",
    [
        "not an entry",
        planned(id=...),
        planned(id="4790"),
        planned(id=True),
        planned(show_id=...),
        planned(show_id=99),  # a show the extract does not name
        planned(starts=...),
        planned(starts="2026-12-07T08:00:00"),
        planned(ends="tomorrow"),
        planned(ends="2026-12-07T08:00:00.000+01:00"),  # ends as it starts
        planned(ends="2026-12-07T07:00:00.000+01:00"),
        planned(starts="9999-12-31T23:00:00.000-12:00", ends="9999-12-31T23:30:00.000-12:00"),
    ],
)
def test_a_date_that_cannot_be_read_is_left_out_and_the_others_count(tmp_path, wrong):
    data = extract(upcoming=upcoming(wrong, planned(id=4800)))
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert [row["id"] for row in found.upcoming] == [4800]
    assert found.upcoming_left_out == 1
    assert len(found.episodes) == 2


def test_a_date_that_is_listed_twice_counts_once(tmp_path):
    again = planned(starts="2026-12-08T08:00:00.000+01:00", ends="2026-12-08T10:00:00.000+01:00")
    data = extract(upcoming=upcoming(planned(), again))
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert [row["local_day"] for row in found.upcoming] == ["2026-12-07"]
    assert found.upcoming_left_out == 1


def test_an_episode_is_in_one_list_only_and_what_has_begun_wins(tmp_path):
    data = extract(upcoming=upcoming(planned(id=4711), planned()))
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert [row["id"] for row in found.upcoming] == [4790]
    # no mistake of the list: the clock went on between the two
    assert found.upcoming_left_out == 0


def test_a_date_of_a_show_without_a_name_is_left_out_with_the_show(tmp_path):
    data = extract(
        shows=[{"id": 12}, {"id": 13, "name": "Night Mix"}],
        upcoming=upcoming(planned(), planned(id=4791, show_id=13)),
    )
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert [row["id"] for row in found.upcoming] == [4791]
    assert (found.unnamed_shows, found.upcoming_left_out) == ((12,), 0)


def test_a_show_may_have_dates_and_nothing_in_the_window(tmp_path):
    data = extract()
    data["shows"].append({"id": 14, "name": "Sunday Special"})
    data["upcoming"] = upcoming(planned(id=4795, show_id=14))
    found = read_extract(write(tmp_path / "e.json", data), NOW)
    assert [show["id"] for show in found.shows] == [12, 13, 14]
    assert [row["show_id"] for row in found.upcoming] == [14]
