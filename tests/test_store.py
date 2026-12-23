"""The state file."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

import pytest
from helpers import at

from rastarewind.store import SCHEMA_VERSION, UPCOMING_END, Store, StoreError
from rastarewind.timeutil import to_iso


@pytest.fixture
def store(tmp_path):
    opened = Store(tmp_path / "state.sqlite")
    yield opened
    opened.close()


def episode(episode_id, show_id, starts, ends, **more) -> dict:
    return {
        "id": episode_id,
        "show_id": show_id,
        "starts_utc": starts.isoformat(),
        "ends_utc": ends.isoformat(),
        **more,
    }


SHOWS = [{"id": 1, "name": "Morning Show", "description": "News", "genre": "Talk"}]


def test_single_values(store):
    assert store.get_meta("missing") is None
    store.set_meta("key", "one")
    store.set_meta("key", "two")
    assert store.get_meta("key") == "two"
    store.set_meta("key", None)
    assert store.get_meta("key") is None


def test_instants_come_back_as_they_went_in(store):
    moment = at(12, 30, 15.25)
    store.set_instant("mark", moment)
    assert store.get_instant("mark") == moment
    assert store.get_meta("mark") == "2026-06-05T12:30:15.250Z"
    assert store.get_instant("missing") is None


def test_state_survives_reopening(tmp_path):
    first = Store(tmp_path / "state.sqlite")
    first.set_meta("key", "kept")
    first.upsert_raw_file("2026-06-05 14-00.mp3", "/raw/a.mp3", 100, at(12), at(13), at(13, 5))
    first.close()
    second = Store(tmp_path / "state.sqlite")
    assert second.get_meta("key") == "kept"
    assert second.raw_file("2026-06-05 14-00.mp3")["bytes"] == 100
    second.close()


def test_state_file_of_another_layout_is_refused(tmp_path):
    first = Store(tmp_path / "state.sqlite")
    first.set_meta("schema_version", "99")
    first.close()
    with pytest.raises(StoreError):
        Store(tmp_path / "state.sqlite")


def test_recording_keeps_its_measured_span_while_unchanged(store):
    name = "2026-06-05 14-00.mp3"
    store.upsert_raw_file(name, "/raw/a.mp3", 100, at(12), at(13), at(13, 5))
    store.set_raw_span(name, 3600.0, at(12), "created", "")
    store.upsert_raw_file(name, "/raw/a.mp3", 100, at(12), at(13), at(14))
    row = store.raw_file(name)
    assert (row["duration"], row["start_utc"], row["anchor"]) == (
        3600.0,
        "2026-06-05T12:00:00.000Z",
        "created",
    )
    assert row["added_utc"] == "2026-06-05T13:05:00.000Z"


def test_changed_recording_is_measured_again(store):
    name = "2026-06-05 14-00.mp3"
    store.upsert_raw_file(name, "/raw/a.mp3", 100, at(12), at(13), at(13, 5))
    store.set_raw_span(name, 3600.0, at(12), "created", "")
    store.upsert_raw_file(name, "/raw/a.mp3", 200, at(12), at(13), at(14))
    row = store.raw_file(name)
    assert (row["bytes"], row["duration"], row["start_utc"]) == (200, None, None)


def test_recording_with_another_checksum_is_measured_again(store):
    name = "2026-06-05 14-00.mp3"
    store.upsert_raw_file(name, "/raw/a.mp3", 100, at(12), at(13), at(13, 5), sha256="a" * 64)
    store.set_raw_span(name, 3600.0, at(12), "created", "")
    store.upsert_raw_file(name, "/raw/a.mp3", 100, at(12), at(13), at(14), sha256="a" * 64)
    assert store.raw_file(name)["duration"] == 3600.0
    store.upsert_raw_file(name, "/raw/a.mp3", 100, at(12), at(13), at(14), sha256="b" * 64)
    row = store.raw_file(name)
    assert (row["sha256"], row["duration"]) == ("b" * 64, None)


def test_moved_recording_keeps_its_span(store):
    name = "2026-06-05 14-00.mp3"
    store.upsert_raw_file(name, "/raw/a.mp3", 100, None, at(13), at(13, 5))
    store.set_raw_span(name, 3600.0, at(12), "modified", "no creation time")
    store.upsert_raw_file(name, "/elsewhere/a.mp3", 100, None, at(13), at(14))
    row = store.raw_file(name)
    assert (row["path"], row["duration"], row["created_utc"]) == ("/elsewhere/a.mp3", 3600.0, None)


def test_recordings_near_an_episode(store):
    for hour in range(10, 18):
        name = f"2026-06-05 {hour:02d}-00.mp3"
        store.upsert_raw_file(name, f"/raw/{name}", 1, at(hour), at(hour + 1), at(20))
    names = [row["name"] for row in store.raw_files_near(at(13, 30), at(14, 30))]
    # the hours that hold the episode, and generously the one after
    assert "2026-06-05 13-00.mp3" in names
    assert "2026-06-05 14-00.mp3" in names
    assert "2026-06-05 12-00.mp3" not in names
    assert "2026-06-05 16-00.mp3" not in names


def test_old_recordings(store):
    store.upsert_raw_file("2026-06-05 10-00.mp3", "/raw/a", 1, at(10), at(11), at(20))
    store.upsert_raw_file("2026-06-05 12-00.mp3", "/raw/b", 1, at(12), at(13), at(20))
    assert [r["name"] for r in store.raw_files_older_than(at(12))] == ["2026-06-05 10-00.mp3"]
    store.delete_raw_file("2026-06-05 10-00.mp3")
    assert [r["name"] for r in store.raw_files()] == ["2026-06-05 12-00.mp3"]


def test_programme_is_taken_over_and_updated(store):
    store.apply_programme(SHOWS, [episode(10, 1, at(6), at(8))], at(0), at(24))
    assert store.show(1)["name"] == "Morning Show"
    assert store.episode(10)["ends_utc"] == "2026-06-05T08:00:00.000Z"
    assert store.count_episodes() == 1

    renamed = [{"id": 1, "name": "Early Show"}]
    store.apply_programme(renamed, [episode(10, 1, at(6), at(9), repeat=True)], at(0), at(24))
    assert store.show(1)["name"] == "Early Show"
    assert store.show(1)["genre"] is None
    row = store.episode(10)
    assert (row["ends_utc"], row["repeat"], row["present"]) == ("2026-06-05T09:00:00.000Z", 1, 1)


def test_colours_of_the_shows(store):
    assert store.show_colours() == {}
    shows = [
        {"id": 1, "name": "Morning Show", "colour": "3366CC"},
        {"id": 2, "name": "Example Magazine", "colour": "#a1b2c3"},
        {"id": 3, "name": "Night Mix", "colour": "red"},
        {"id": 4, "name": "Late Show"},
    ]
    store.apply_programme(shows, [], at(0), at(24))
    # six hex digits, lower case; what is no colour is none
    assert store.show_colours() == {1: "3366cc", 2: "a1b2c3"}

    # a show that is not reported keeps its colour; one reported without loses it
    store.apply_programme([{"id": 2, "name": "Example Magazine"}], [], at(0), at(24))
    assert store.show_colours() == {1: "3366cc"}
    store.apply_programme([{"id": 1, "name": "Morning Show", "colour": "000000"}], [], at(0), at(24))
    assert store.show_colours() == {1: "000000"}


def test_colours_that_cannot_be_read_are_none(store):
    store.set_meta("show_colours", "not json")
    assert store.show_colours() == {}
    store.set_meta("show_colours", '{"1": "3366cc", "x": "3366cc", "2": "url(evil)", "3": 7}')
    assert store.show_colours() == {1: "3366cc"}
    store.set_meta("show_colours", "[1, 2]")
    assert store.show_colours() == {}
    # the next report puts it right
    store.apply_programme([{"id": 5, "name": "Night Mix", "colour": "ff8800"}], [], at(0), at(24))
    assert store.show_colours() == {5: "ff8800"}


def test_types_of_the_shows(store):
    assert store.show_types() == {}
    shows = [
        {"id": 1, "name": "Morning Show", "type": ("live", "Live")},
        {"id": 2, "name": "Example Magazine", "type": ("repeat", "Repeat")},
        {"id": 3, "name": "Night Mix", "type": None},
        {"id": 4, "name": "Late Show"},
    ]
    store.apply_programme(shows, [], at(0), at(24))
    assert store.show_types() == {1: ("live", "Live"), 2: ("repeat", "Repeat")}

    # a show that is not reported keeps its type; one reported without loses it
    store.apply_programme([{"id": 2, "name": "Example Magazine"}], [], at(0), at(24))
    assert store.show_types() == {1: ("live", "Live")}
    other = [{"id": 1, "name": "Morning Show", "type": ("", "Music")}]
    store.apply_programme(other, [], at(0), at(24))
    assert store.show_types() == {1: ("", "Music")}


def test_types_that_cannot_be_read_are_none(store):
    store.set_meta("show_types", "not json")
    assert store.show_types() == {}
    store.set_meta(
        "show_types",
        '{"1": ["live", "Live"], "x": ["a", "b"], "2": "live", "3": ["a"], '
        '"4": [1, 2], "5": ["", ""]}',
    )
    assert store.show_types() == {1: ("live", "Live")}
    store.set_meta("show_types", "[1, 2]")
    assert store.show_types() == {}
    # the next report puts it right
    store.apply_programme([{"id": 5, "name": "Night Mix", "type": ("news", "")}], [], at(0), at(24))
    assert store.show_types() == {5: ("news", "")}


def test_episode_missing_from_the_report_is_gone(store):
    both = [episode(10, 1, at(6), at(8)), episode(11, 1, at(8), at(9))]
    store.apply_programme(SHOWS, both, at(0), at(24))
    store.apply_programme(SHOWS, both[:1], at(0), at(24))
    assert store.episode(10)["present"] == 1
    assert store.episode(11)["present"] == 0
    assert store.count_episodes() == 1
    # and back again when RASTATIME reports it once more
    store.apply_programme(SHOWS, both, at(0), at(24))
    assert store.episode(11)["present"] == 1


def test_episode_outside_the_window_is_left_alone(store):
    store.apply_programme(SHOWS, [episode(10, 1, at(6), at(8))], at(0), at(24))
    # the next report covers only the afternoon
    store.apply_programme(SHOWS, [episode(12, 1, at(14), at(15))], at(12), at(24))
    assert store.episode(10)["present"] == 1


def test_episode_reaching_into_the_window_counts_as_inside(store):
    store.apply_programme(SHOWS, [episode(10, 1, at(11), at(13))], at(0), at(24))
    store.apply_programme(SHOWS, [], at(12), at(24))
    assert store.episode(10)["present"] == 0


def test_episodes_begun_in_a_stretch(store):
    rows = [
        episode(10, 1, at(6), at(8)),
        episode(11, 1, at(8), at(9)),
        episode(12, 2, at(9), at(10)),
        episode(13, 1, at(10), at(11)),
    ]
    store.apply_programme(SHOWS, rows, at(0), at(24))
    found = store.episodes_begun(at(6), at(10))
    # newest first; both ends of the stretch are exclusive
    assert [row["id"] for row in found] == [12, 11]
    # an episode that has begun counts, whether it has ended or not
    assert [row["id"] for row in store.episodes_begun(at(6), at(8, 1))] == [11]
    assert found[1]["show_name"] == "Morning Show"
    assert found[0]["show_name"] is None


def test_episode_keeps_the_day_of_the_station(store):
    rows = [episode(10, 1, at(6), at(8), local_day="2026-06-05"), episode(11, 1, at(8), at(9))]
    store.apply_programme(SHOWS, rows, at(0), at(24))
    assert store.episode(10)["local_day"] == "2026-06-05"
    assert store.episode(11)["local_day"] is None
    # the station may count an episode to another day after a correction
    rows[0]["local_day"] = "2026-06-04"
    store.apply_programme(SHOWS, rows, at(0), at(24))
    assert store.episode(10)["local_day"] == "2026-06-04"


def test_episode_keeps_the_offset_of_the_station(store):
    rows = [episode(10, 1, at(6), at(8)), episode(11, 1, at(8), at(9))]
    rows[0]["utc_offset"] = 120
    store.apply_programme(SHOWS, rows, at(0), at(24))
    assert store.episode(10)["utc_offset"] == 120
    assert store.episode(11)["utc_offset"] is None


def test_rows_of_episodes_that_share_time_with_a_recording(store):
    for episode_id, starts, ends in ((10, at(6), at(8)), (11, at(8), at(9)), (12, at(9), at(10))):
        store.save_publication(
            episode_id, state="published", starts_utc=to_iso(starts), ends_utc=to_iso(ends),
            attempts=1, updated_utc="x",
        )  # fmt: skip
    found = store.publications_over(at(8), at(9))
    # touching is not sharing
    assert [row["episode_id"] for row in found] == [11]
    assert [row["episode_id"] for row in store.publications_over(at(7, 59), at(9, 1))] == [
        10,
        11,
        12,
    ]


def test_publication_rows(store):
    store.save_publication(
        10, state="failed", starts_utc="a", ends_utc="b", attempts=1, updated_utc="c"
    )
    store.save_publication(
        10, state="published", token="t" * 32, ext="mp3", starts_utc="a", ends_utc="b",
        attempts=2, updated_utc="d",
    )  # fmt: skip
    row = store.publication(10)
    assert (row["state"], row["attempts"], row["token"]) == ("published", 2, "t" * 32)
    store.update_publication(10, state="expired", token=None)
    assert store.publication(10)["token"] is None
    assert [r["episode_id"] for r in store.publications("expired")] == [10]
    assert store.publications("published") == []
    assert len(store.publications()) == 1
    store.delete_publication(10)
    assert store.publication(10) is None


def test_a_longer_cut_takes_the_place_of_a_published_file(store):
    common = {"starts_utc": "a", "ends_utc": "b", "attempts": 1, "updated_utc": "c"}
    store.save_publication(10, state="published", token="1" * 32, ext="mp3", **common)
    store.replace_publication(
        10, "1" * 32 + ".mp3", at(13), state="published", token="2" * 32, ext="mp3", **common
    )
    assert store.publication(10)["token"] == "2" * 32
    old = store.superseded()
    assert [(row["name"], row["episode_id"]) for row in old] == [("1" * 32 + ".mp3", 10)]
    assert old[0]["remove_utc"] == to_iso(at(13))
    store.delete_superseded("1" * 32 + ".mp3")
    assert store.superseded() == []


def test_old_rows_are_dropped_but_never_a_published_one(store):
    rows = [episode(n, 1, at(n), at(n + 1)) for n in (1, 2, 3, 20)]
    store.apply_programme(SHOWS, rows, at(0), at(24))
    common = {"starts_utc": "x", "attempts": 1, "updated_utc": "x"}
    store.save_publication(1, state="expired", ends_utc=store.episode(1)["ends_utc"], **common)
    store.save_publication(2, state="published", ends_utc=store.episode(2)["ends_utc"], **common)
    store.prune(at(12) + timedelta(seconds=0))
    assert store.publication(1) is None
    assert store.episode(1) is None
    assert store.publication(2)["state"] == "published"
    assert store.episode(2) is not None
    assert store.episode(3) is None
    assert store.episode(20) is not None


# ---------------------------------------------------------------------------
# what is planned for the days ahead
# ---------------------------------------------------------------------------


def test_what_is_planned_is_kept_with_its_show(store):
    store.apply_programme(SHOWS, [], at(0), at(12))
    late = episode(31, 1, at(20), at(21), local_day="2026-06-05", utc_offset=120, description="x")
    store.set_upcoming([late, episode(30, 1, at(14), at(15))], at(24))
    assert store.get_instant(UPCOMING_END) == at(24)
    rows = store.upcoming_rows(at(12))
    # the soonest first
    assert [row["id"] for row in rows] == [30, 31]
    assert (rows[0]["show_name"], rows[0]["show_description"]) == ("Morning Show", "News")
    assert (rows[0]["show_genre"], rows[0]["show_url"]) == ("Talk", None)
    assert rows[1]["starts_utc"] == "2026-06-05T20:00:00.000Z"
    assert (rows[1]["local_day"], rows[1]["utc_offset"], rows[1]["description"]) == (
        "2026-06-05",
        120,
        "x",
    )
    # only what begins after the moment asked for
    assert [row["id"] for row in store.upcoming_rows(at(14))] == [31]
    assert store.upcoming_rows(at(20)) == []


def test_the_list_of_the_report_before_goes_as_a_whole(store):
    store.apply_programme(SHOWS, [], at(0), at(12))
    store.set_upcoming([episode(30, 1, at(14), at(15)), episode(31, 1, at(20), at(21))], at(24))
    store.set_upcoming([episode(32, 1, at(16), at(17))], at(23))
    assert [row["id"] for row in store.upcoming_rows(at(12))] == [32]
    assert store.get_instant(UPCOMING_END) == at(23)
    # a report that says nothing about the days ahead ends the dates
    store.set_upcoming([episode(33, 1, at(18), at(19))], None)
    assert store.upcoming_rows(at(12)) == []
    assert store.get_meta(UPCOMING_END) is None


def test_an_episode_the_programme_knows_as_begun_is_no_date(store):
    store.apply_programme(SHOWS, [episode(30, 1, at(11), at(13))], at(0), at(12))
    store.set_upcoming([episode(30, 1, at(14), at(15)), episode(31, 1, at(20), at(21))], at(24))
    assert [row["id"] for row in store.upcoming_rows(at(12))] == [31]


def test_a_date_of_a_show_the_state_does_not_know_is_not_told(store):
    store.set_upcoming([episode(30, 9, at(14), at(15))], at(24))
    assert store.upcoming_rows(at(12)) == []


def test_the_dates_are_a_table_more_and_no_new_layout_of_the_file(tmp_path):
    # a program from before does not look at the table, and this one makes
    # it in a state file from before
    assert SCHEMA_VERSION == 3
    path = tmp_path / "state.sqlite"
    Store(path).close()
    older = sqlite3.connect(path)
    older.execute("DROP TABLE upcoming")
    older.commit()
    older.close()
    opened = Store(path)
    opened.set_upcoming([episode(30, 1, at(14), at(15))], at(24))
    assert opened.get_instant(UPCOMING_END) == at(24)
    opened.close()
