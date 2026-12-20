"""Development input: a folder of recordings and a programme file."""

from __future__ import annotations

import json
import os
import shutil

import pytest
from conftest import A, B
from helpers import at

from rastarewind import devload, testdata
from rastarewind.store import Store

needs_creation_time = pytest.mark.skipif(
    os.name != "nt", reason="creation time can only be set on Windows"
)
BACKWARDS = {"from_utc": "2026-06-06T00:00:00Z", "to_utc": "2026-06-05T00:00:00Z"}
NO_TIMES = {"id": 10, "show_id": 1, "starts_utc": "?", "ends_utc": "?"}


@pytest.fixture
def store(tmp_path):
    opened = Store(tmp_path / "state.sqlite")
    yield opened
    opened.close()


@needs_creation_time
def test_file_times_are_read_from_the_disk(tmp_path):
    path = tmp_path / "2026-06-05 14-00.mp3"
    path.write_bytes(b"x")
    testdata.set_file_times(path, at(12, 0, 0.5), at(13, 0, 0.25))
    assert devload.file_times(path) == (at(12, 0, 0.5), at(13, 0, 0.25))


@needs_creation_time
def test_recordings_are_noted_with_their_times(tmp_path, tones, store):
    folder = tmp_path / "recordings" / "2026-06-05"
    folder.mkdir(parents=True)
    for name in (A, B):
        shutil.copyfile(tones[name].path, folder / name)
        testdata.set_file_times(folder / name, tones[name].start, tones[name].end)
    (folder / "2026-06-05 14-00.cues.json").write_text("{}", encoding="utf-8")
    (folder / "notes.txt").write_text("not a recording", encoding="utf-8")

    assert devload.load_recordings(store, tmp_path / "recordings", at(13)) == (2, 0)
    rows = {row["name"]: row for row in store.raw_files()}
    assert set(rows) == {A, B}
    assert rows[A]["created_utc"] == "2026-06-05T11:58:00.000Z"
    assert rows[A]["modified_utc"] == "2026-06-05T12:00:00.000Z"
    assert rows[A]["bytes"] == tones[A].path.stat().st_size
    assert rows[A]["duration"] is None  # measured when an episode needs it


def test_recording_that_may_still_be_written_is_left_out(tmp_path, store):
    path = tmp_path / "2026-06-05 14-00.mp3"
    path.write_bytes(b"x")
    testdata.set_file_times(path, at(12), at(12, 30))
    assert devload.load_recordings(store, tmp_path, at(12, 30, 20)) == (0, 1)
    assert devload.load_recordings(store, tmp_path, at(12, 31, 1)) == (1, 0)


def test_missing_folder(tmp_path, store):
    with pytest.raises(devload.LoadError):
        devload.load_recordings(store, tmp_path / "missing", at(13))


def programme(**changes) -> dict:
    data = {
        "window": {"from_utc": "2026-06-05T00:00:00Z", "to_utc": "2026-06-06T00:00:00Z"},
        "shows": [{"id": 1, "name": "Morning Show"}],
        "episodes": [
            {
                "id": 10,
                "show_id": 1,
                "starts_utc": "2026-06-05T06:00:00Z",
                "ends_utc": "2026-06-05T08:00:00Z",
            }
        ],
    }
    data.update(changes)
    return data


def test_programme_file_is_taken_over(tmp_path, store):
    path = tmp_path / "programme.json"
    path.write_text(json.dumps(programme()), encoding="utf-8")
    assert devload.load_programme(store, path) == (1, 1)
    assert store.show(1)["name"] == "Morning Show"
    assert store.episode(10)["starts_utc"] == "2026-06-05T06:00:00.000Z"


def test_programme_file_may_name_the_colour_of_a_show(tmp_path, store):
    assert store.show_colours() == {}
    shows = [
        {"id": 1, "name": "Morning Show", "colour": "C2410C"},
        {"id": 2, "name": "Example Magazine"},
        {"id": 3, "name": "Night Mix", "colour": "orange"},
    ]
    path = tmp_path / "programme.json"
    path.write_text(json.dumps(programme(shows=shows)), encoding="utf-8")
    devload.load_programme(store, path)
    assert store.show_colours() == {1: "c2410c"}
    # a file without the colour takes it away again
    path.write_text(json.dumps(programme()), encoding="utf-8")
    devload.load_programme(store, path)
    assert store.show_colours() == {}


def test_programme_times_with_an_offset_are_understood(tmp_path, store):
    data = programme()
    data["episodes"][0]["starts_utc"] = "2026-06-05T08:00:00+02:00"
    path = tmp_path / "programme.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    devload.load_programme(store, path)
    assert store.episode(10)["starts_utc"] == "2026-06-05T06:00:00.000Z"


@pytest.mark.parametrize(
    "broken",
    [
        "not json",
        json.dumps({"shows": [], "episodes": []}),
        json.dumps(programme(shows=[{"name": "Morning Show"}])),
        json.dumps(programme(episodes=[{"id": 10, "show_id": 1}])),
        json.dumps(programme(episodes=[NO_TIMES])),
        json.dumps(programme(window=BACKWARDS)),
    ],
)
def test_broken_programme_file_changes_nothing(tmp_path, store, broken):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(programme()), encoding="utf-8")
    devload.load_programme(store, good)
    path = tmp_path / "programme.json"
    path.write_text(broken, encoding="utf-8")
    with pytest.raises(devload.LoadError):
        devload.load_programme(store, path)
    assert store.episode(10)["present"] == 1


def test_missing_programme_file(tmp_path, store):
    with pytest.raises(devload.LoadError):
        devload.load_programme(store, tmp_path / "missing.json")

