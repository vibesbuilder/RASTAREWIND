"""Names, file times, cue sidecars and the frame count of hour recordings."""

from __future__ import annotations

import importlib.util
import json
import os
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from helpers import at

from rastarewind import testdata
from rastarewind.recordings import (
    AUDIO_FORMATS,
    ProbeError,
    begins_piece,
    is_sidecar_name,
    parse_audio_name,
    parse_sidecar_name,
    probe,
    read_sidecar,
    resolve_start,
)

# ---------------------------------------------------------------------------
# names
# ---------------------------------------------------------------------------


def test_name_of_a_full_hour():
    name = parse_audio_name("2026-06-05 14-00.mp3")
    assert (name.day, name.hour, name.part, name.ext) == ("2026-06-05", 14, 1, "mp3")


def test_name_of_a_continuation_part():
    assert parse_audio_name("2026-06-05 14-00.2.mp3").part == 2
    assert parse_audio_name("2026-06-05 00-00.9.mp3").part == 9


@pytest.mark.parametrize(
    "name",
    [
        "2026-06-05 24-00.mp3",  # no such hour
        "2026-02-30 14-00.mp3",  # no such day
        "2026-06-05 14-07.mp3",  # no piece begins at that minute
        "2026-06-05 14-25.mp3",
        "2026-06-05 14-60.mp3",  # no such minute
        "2026-06-05 14-5.mp3",
        "2026-06-05 14-00.1.mp3",  # the first part has no number
        "2026-06-05 14-00.10.mp3",
        "2026-06-05 14-00.ogg",
        "2026-06-05 14-00.mp3.part",
        "2026-06-05 14-00.cues.json",
        "x2026-06-05 14-00.mp3",
        "../2026-06-05 14-00.mp3",
        "",
    ],
)
def test_other_names_are_not_recordings(name):
    assert parse_audio_name(name) is None


@pytest.mark.parametrize("minute", [0, 10, 15, 20, 30, 40, 45, 50])
def test_name_of_a_piece_tells_the_minute_it_begins_at(minute):
    name = parse_audio_name(f"2026-06-05 14-{minute:02d}.mp3")
    assert (name.day, name.hour, name.minute, name.part) == ("2026-06-05", 14, minute, 1)
    assert parse_audio_name(f"2026-06-05 14-{minute:02d}.2.mp3").part == 2
    cue = parse_sidecar_name(f"2026-06-05 14-{minute:02d}.cues.json")
    assert (cue.hour, cue.minute, cue.part) == (14, minute, 1)


def test_where_a_piece_can_begin():
    assert [m for m in range(60) if begins_piece(m, 60)] == [0]
    assert [m for m in range(60) if begins_piece(m, 30)] == [0, 30]
    assert [m for m in range(60) if begins_piece(m, 15)] == [0, 15, 30, 45]
    assert [m for m in range(60) if begins_piece(m, 10)] == [0, 10, 20, 30, 40, 50]
    # a length the recorder does not have, and a minute no hour has
    assert not begins_piece(0, 20)
    assert not begins_piece(60, 10)


def test_other_formats_only_when_asked_for():
    assert parse_audio_name("2026-06-05 14-00.opus") is None
    for ext in AUDIO_FORMATS:
        name = parse_audio_name(f"2026-06-05 14-00.2.{ext}", AUDIO_FORMATS)
        assert (name.hour, name.part, name.ext) == (14, 2, ext)
    assert parse_audio_name("2026-06-05 14-00.wav", AUDIO_FORMATS) is None
    assert parse_audio_name("2026-06-05 14-00.mp3", ("ogg",)) is None


def test_sidecar_name_tells_its_hour():
    name = parse_sidecar_name("2026-10-25 02-00.2.cues.json")
    assert (name.day, name.hour, name.part) == ("2026-10-25", 2, 2)
    assert parse_sidecar_name("2026-06-05 14-00.cues.json").part == 1
    assert parse_sidecar_name("2026-06-05 14-00.mp3") is None


def test_sidecar_names():
    assert is_sidecar_name("2026-06-05 14-00.cues.json")
    assert is_sidecar_name("2026-10-25 02-00.2.cues.json")
    assert not is_sidecar_name("2026-06-05 14-00.mp3")
    assert not is_sidecar_name("2026-06-05 25-00.cues.json")
    assert not is_sidecar_name("2026-06-05 14-00.cues.json.tmp")


# ---------------------------------------------------------------------------
# where a recording begins
# ---------------------------------------------------------------------------


def test_times_that_agree_give_the_creation_time():
    found = resolve_start(at(14), at(15), 3600.03)
    assert (found.start, found.anchor, found.note) == (at(14), "created", "")


def test_file_times_are_only_good_to_a_second_or_so():
    # 3 s more audio than time between the two file times: still fine
    assert resolve_start(at(14), at(15), 3603.0).anchor == "created"


def test_less_audio_than_time_keeps_the_beginning_and_says_so():
    found = resolve_start(at(14), at(15), 3500.0)
    assert (found.start, found.anchor) == (at(14), "created")
    assert found.note == "shorter than its file times"


def test_copied_file_counts_back_from_its_end():
    # a copy: created now, modification time kept from the original
    found = resolve_start(at(20), at(15), 3600.0)
    assert (found.start, found.anchor) == (at(14), "modified")
    assert found.note == "creation time unusable"


def test_more_audio_than_time_counts_back_from_its_end():
    # the creation time lies inside the recording: it cannot be the beginning
    found = resolve_start(at(14, 30), at(15), 3600.0)
    assert (found.start, found.anchor) == (at(14), "modified")


def test_no_creation_time_counts_back_from_its_end():
    found = resolve_start(None, at(15), 1800.0)
    assert (found.start, found.anchor, found.note) == (at(14, 30), "modified", "no creation time")


def test_partial_hour_after_a_restart():
    # named 14-00, but begun at 14:21:30
    found = resolve_start(at(14, 21, 30), at(15), 2310.0)
    assert found.start == at(14, 21, 30)


# ---------------------------------------------------------------------------
# cue sidecars
# ---------------------------------------------------------------------------


def write(path: Path, data) -> Path:
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def test_sidecar_with_parts(tmp_path):
    path = write(
        tmp_path / "2026-06-05 14-00.cues.json",
        {
            "version": 1,
            "recording": "2026-06-05 14-00.mp3",
            "hour_start": "2026-06-05T14:00:00",
            "hour_start_utc": "2026-06-05T12:00:00+00:00",
            "utc_offset": "+02:00",
            "audio_start": "2026-06-05T14:00:00",
            "audio_start_offset": 0.0,
            "parts": [
                {"file": "2026-06-05 14-00.mp3", "start": "2026-06-05T14:00:00", "offset": 0.0},
                {"file": "2026-06-05 14-00.2.mp3", "offset": 1290.0},
            ],
            "marks": [
                {"t": 0.0, "kind": "show", "event": "start", "name": "Morning Show"},
                {"t": 0.0, "kind": "track", "event": "start", "title": "Example Title"},
                "not a mark",
            ],
        },
    )
    sidecar = read_sidecar(path)
    assert sidecar.recording == "2026-06-05 14-00.mp3"
    assert sidecar.hour_start_utc == at(12)
    assert sidecar.part_start("2026-06-05 14-00.mp3") == at(12)
    assert sidecar.part_start("2026-06-05 14-00.2.mp3") == at(12, 21, 30)
    assert sidecar.part_start("2026-06-05 15-00.mp3") is None
    assert len(sidecar.marks) == 2
    assert sidecar.version == 1


def cue_of_a_piece(tmp_path, **more):
    return write(
        tmp_path / "2026-06-05 14-15.cues.json",
        {
            "version": 1,
            "recording": "2026-06-05 14-15.mp3",
            "hour_start": "2026-06-05T14:15:00",
            "hour_start_utc": "2026-06-05T12:15:00+00:00",
            "parts": [{"file": "2026-06-05 14-15.mp3", "offset": 2.5}],
            "marks": [],
            **more,
        },
    )


@pytest.mark.parametrize("minutes", [60, 30, 15, 10])
def test_sidecar_says_how_long_its_piece_is(tmp_path, minutes):
    sidecar = read_sidecar(cue_of_a_piece(tmp_path, segment_minutes=minutes))
    assert sidecar.minutes == minutes
    # the key kept its name: it is the beginning of the piece
    assert sidecar.hour_start_utc == at(12, 15)
    assert sidecar.part_start("2026-06-05 14-15.mp3") == at(12, 15, 2.5)
    assert sidecar.ends == at(12, 15) + timedelta(minutes=minutes)


def test_sidecar_that_does_not_say_it_describes_an_hour(tmp_path):
    sidecar = read_sidecar(cue_of_a_piece(tmp_path))
    assert sidecar.minutes == 60
    assert sidecar.ends == at(13, 15)


@pytest.mark.parametrize("value", [20, 0, -15, "15", 15.0, True, [15]])
def test_sidecar_with_a_length_nobody_knows_tells_no_end(tmp_path, value):
    sidecar = read_sidecar(cue_of_a_piece(tmp_path, segment_minutes=value))
    assert sidecar.minutes is None
    assert sidecar.ends is None
    assert sidecar.part_start("2026-06-05 14-15.mp3") == at(12, 15, 2.5)


def test_sidecar_from_before_the_parts_list(tmp_path):
    path = write(
        tmp_path / "2026-06-05 04-00.cues.json",
        {
            "version": 1,
            "recording": "2026-06-05 04-00.mp3",
            "hour_start": "2026-06-05T04:00:00",
            "hour_start_utc": "2026-06-05T02:00:00+00:00",
            "audio_start_offset": 12.5,
            "marks": [],
        },
    )
    assert read_sidecar(path).part_start("2026-06-05 04-00.mp3") == at(2, 0, 12.5)


def test_sidecar_without_utc_cannot_be_placed(tmp_path):
    path = write(
        tmp_path / "2026-06-05 14-00.cues.json",
        {
            "version": 1,
            "recording": "2026-06-05 14-00.mp3",
            "hour_start": "2026-06-05T14:00:00",
            "parts": [{"file": "2026-06-05 14-00.mp3", "offset": 0.0}],
            "marks": [{"t": 1.0, "kind": "track", "event": "end"}],
        },
    )
    sidecar = read_sidecar(path)
    assert sidecar.hour_start_utc is None
    assert sidecar.part_start("2026-06-05 14-00.mp3") is None
    assert len(sidecar.marks) == 1


def test_unusable_sidecars(tmp_path):
    assert read_sidecar(tmp_path / "missing.cues.json") is None
    assert read_sidecar(write(tmp_path / "a.cues.json", "{ not json")) is None
    assert read_sidecar(write(tmp_path / "b.cues.json", ["a", "list"])) is None
    assert read_sidecar(write(tmp_path / "c.cues.json", {"version": 1})) is None


def test_sidecar_with_broken_entries(tmp_path):
    path = write(
        tmp_path / "2026-06-05 14-00.cues.json",
        {
            "recording": "2026-06-05 14-00.mp3",
            "hour_start_utc": "not a time",
            "parts": [{"file": "x.mp3"}, {"offset": 3}, {"file": "y.mp3", "offset": "7.5"}],
            "marks": [],
        },
    )
    sidecar = read_sidecar(path)
    assert sidecar.hour_start_utc is None
    assert sidecar.parts == {"y.mp3": 7.5}


# -- against the program that writes the sidecars ----------------------------

CUE_WRITER = (
    Path(__file__).resolve().parents[1]
    / "RASTATIME"
    / "backend"
    / "playout"
    / "rastatime_playout"
    / "cue_writer.py"
)


@pytest.fixture
def cue_writer_module():
    if not CUE_WRITER.is_file():
        pytest.skip("no RASTATIME checkout next to the tests")
    spec = importlib.util.spec_from_file_location("cue_writer_under_test", CUE_WRITER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reads_what_the_cue_writer_writes(tmp_path, cue_writer_module):
    # the writer takes the zone of its machine for the zone of the station;
    # so does this test, whatever zone it runs in
    moment = at(12, 0, 3).astimezone()
    hour = moment.replace(minute=0, second=0, microsecond=0)
    past_the_hour = (moment - hour).total_seconds()
    clock = [moment]
    writer = cue_writer_module.CueWriter(
        lambda: {"enabled": True, "folder": str(tmp_path), "format": "mp3"},
        now_fn=lambda: clock[0],
    )
    day = tmp_path / f"{hour:%Y-%m-%d}"
    day.mkdir()
    name = f"{hour:%Y-%m-%d %H}-00"
    audio = day / f"{name}.mp3"
    audio.write_bytes(b"x")
    testdata.set_file_times(audio, hour, hour + timedelta(seconds=1))

    writer.item_start("track", show="Morning Show", title="Example Title", artist="Example Artist")
    clock[0] = moment + timedelta(seconds=187)
    writer.item_end("track", item=7)

    sidecar = read_sidecar(day / f"{name}.cues.json")
    assert sidecar.recording == f"{name}.mp3"
    assert sidecar.hour_start_utc == hour
    assert [(m["t"], m["kind"], m["event"]) for m in sidecar.marks] == [
        (past_the_hour, "show", "start"),
        (past_the_hour, "track", "start"),
        (past_the_hour + 187, "track", "end"),
    ]
    if os.name == "nt":
        # the writer notes the creation time of the audio file
        assert sidecar.part_start(f"{name}.mp3") == hour


def test_reads_both_sidecars_of_the_repeated_hour(tmp_path, cue_writer_module):
    # 2026-10-25: 02:xx summer time, then 02:xx again in winter time
    clock = [datetime(2026, 10, 25, 2, 10, tzinfo=timezone(timedelta(hours=2)))]
    writer = cue_writer_module.CueWriter(
        lambda: {"enabled": True, "folder": str(tmp_path), "format": "mp3"},
        now_fn=lambda: clock[0],
    )
    writer.item_start("track", show="Night Mix", title="First Pass")
    clock[0] = datetime(2026, 10, 25, 2, 10, tzinfo=timezone(timedelta(hours=1)))
    writer.item_start("track", show="Night Mix", title="Second Pass")

    day = tmp_path / "2026-10-25"
    first = read_sidecar(day / "2026-10-25 02-00.cues.json")
    second = read_sidecar(day / "2026-10-25 02-00.2.cues.json")
    assert first.hour_start_utc == datetime(2026, 10, 25, 0, tzinfo=UTC)
    assert second.hour_start_utc == datetime(2026, 10, 25, 1, tzinfo=UTC)
    assert [m.get("title") for m in first.marks if m["kind"] == "track"] == ["First Pass"]
    assert [m.get("title") for m in second.marks if m["kind"] == "track"] == ["Second Pass"]


# ---------------------------------------------------------------------------
# counting the audio
# ---------------------------------------------------------------------------


def test_probe_counts_the_frames(tones, ffprobe):
    tone = tones["2026-06-05 13-00.mp3"]
    found = probe(tone.path, ffprobe)
    assert (found.codec, found.sample_rate, found.channels) == ("mp3", 44100, 2)
    assert found.frame_seconds == pytest.approx(1152 / 44100)
    # whole frames: never shorter than what went in, at most a few frames longer
    assert tone.seconds <= found.duration < tone.seconds + 0.1


def test_probe_refuses_what_is_not_audio(tmp_path, ffprobe):
    with pytest.raises(ProbeError):
        probe(write(tmp_path / "text.mp3", "no audio in here"), ffprobe)
    with pytest.raises(ProbeError):
        probe(tmp_path / "missing.mp3", ffprobe)
    (tmp_path / "empty.mp3").write_bytes(b"")
    with pytest.raises(ProbeError):
        probe(tmp_path / "empty.mp3", ffprobe)


def test_probe_without_the_tool(tmp_path):
    with pytest.raises(ProbeError):
        probe(tmp_path / "any.mp3", str(tmp_path / "no-ffprobe-here.exe"))
