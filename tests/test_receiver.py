"""
The inbox: what is taken over, what waits, what is refused.

The studio of these tests lies two hours east of UTC, so the three short
recordings of the fixtures carry the names of its hours 13 and 14:

* ``13-00``    11:58:00 - 12:00:00 UTC
* ``14-00``    12:00:00 - 12:02:30 UTC
* ``14-00.2``  12:03:30 - 12:05:00 UTC

"Now" is 12:10 UTC unless a test says otherwise; hour 14 is over at 13:00.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta, timezone

import pytest
from conftest import EPISODES, NOW, SHOWS, A, B, C
from helpers import at, position_of

from rastarewind import export, publish, receiver, store, testdata
from rastarewind.config import Config
from rastarewind.store import Store

ZONE = timezone(timedelta(hours=2))
DAY = "2026-06-05"
LATER = at(13, 5)
PROGRAMME = [(number, show, begin, end) for number, (show, begin, end) in EPISODES.items()]


def meta_name(name: str) -> str:
    return name + ".meta.json"


def cue_name(hour: int) -> str:
    return f"{DAY} {hour:02d}-00.cues.json"


def make_old(path, hours: float = 25.0) -> None:
    """Give a file the age of ``hours`` at the "now" of these tests."""
    stamp = (NOW - timedelta(hours=hours)).timestamp()
    os.utime(path, (stamp, stamp))


class Box:
    """A data folder with an inbox, and a studio that delivers into it."""

    def __init__(self, folder, tones) -> None:
        self.data = folder / "data"
        self.tones = tones
        self.settings = {"enabled": True, "min_audio_seconds": 10.0}
        cfg = self.cfg()
        publish.ensure_folders(cfg)
        cfg.inbox_dir.mkdir()
        self.inbox = cfg.inbox_dir
        self.day = self.inbox / DAY

    def cfg(self, **changes) -> Config:
        return Config(data_dir=self.data, **{**self.settings, **changes})

    # -- the studio ----------------------------------------------------------

    def audio(self, name: str) -> None:
        testdata.upload(self.day, name, self.tones[name].path)

    def meta(self, name: str, **changes) -> None:
        tone = self.tones[name]
        meta = testdata.meta_of(tone.path, name, tone.start, tone.end, ZONE)
        meta.update(changes)
        testdata.upload(self.day, meta_name(name), json.dumps(meta).encode())

    def part(self, name: str) -> None:
        tone = self.tones[name]
        number = 2 if ".2." in name else 1
        delivered = testdata.deliver_part(
            self.inbox, tone.path, tone.start, tone.end, ZONE, number
        )
        assert delivered == name

    def cue(self, hour_utc: datetime, parts) -> str:
        return testdata.deliver_cue(self.inbox, hour_utc, ZONE, parts)

    def extract(self, generated: datetime, episodes=PROGRAMME, shows=SHOWS, **more) -> None:
        data = testdata.extract_of(generated, ZONE, shows, episodes, **more)
        testdata.deliver_extract(self.inbox, data)

    def whole_delivery(self) -> None:
        """Everything of hours 13 and 14, in the order of the export."""
        self.part(A)
        self.cue(at(11), [(A, 3480.0)])
        self.part(B)
        self.part(C)
        self.cue(at(12), [(B, 0.0), (C, 210.0)])
        self.extract(at(13, 4))

    # -- this side -----------------------------------------------------------

    def store(self) -> Store:
        return Store(self.cfg().db_path)

    def receive(self, now: datetime = NOW, **changes) -> receiver.Received:
        opened = self.store()
        try:
            return receiver.receive(self.cfg(**changes), opened, now)
        finally:
            opened.close()

    def run(self, now: datetime = LATER, **changes) -> publish.RunResult:
        return publish.run_once(self.cfg(**changes), now)

    def value(self, key: str):
        opened = self.store()
        try:
            return opened.get_meta(key)
        finally:
            opened.close()

    def mark(self):
        opened = self.store()
        try:
            return opened.get_instant(store.COMPLETE_UNTIL)
        finally:
            opened.close()

    def row(self, name: str):
        opened = self.store()
        try:
            return opened.raw_file(name)
        finally:
            opened.close()

    def episode(self, episode_id: int):
        opened = self.store()
        try:
            return opened.episode(episode_id)
        finally:
            opened.close()

    def published(self, episode_id: int):
        opened = self.store()
        try:
            return opened.publication(episode_id)
        finally:
            opened.close()

    def raw(self) -> list[str]:
        return sorted(path.name for path in self.cfg().raw_dir.iterdir())

    def left(self) -> list[str]:
        """What still lies in the day folder of the inbox."""
        return sorted(path.name for path in self.day.iterdir()) if self.day.is_dir() else []

    def refused(self) -> list[str]:
        folder = self.cfg().rejected_dir
        return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


@pytest.fixture
def box(tmp_path, tones) -> Box:
    return Box(tmp_path, tones)


# ---------------------------------------------------------------------------
# taking over
# ---------------------------------------------------------------------------


def test_part_is_taken_when_its_meta_file_is_there(box):
    box.part(A)
    got = box.receive()
    assert (got.taken, got.rejected, got.waiting, got.errors) == (1, 0, 0, [])
    assert box.raw() == [A]
    assert box.left() == []
    row = box.row(A)
    assert row["path"] == str(box.cfg().raw_dir / A)
    assert row["bytes"] == box.tones[A].path.stat().st_size
    assert row["sha256"] == export.sha256_of(box.tones[A].path)
    assert row["duration"] is None  # counted when an episode needs it


def test_file_times_come_from_the_meta_file_not_from_this_disk(box):
    box.part(B)
    box.receive()
    on_disk = datetime.fromtimestamp((box.cfg().raw_dir / B).stat().st_mtime, UTC)
    assert on_disk > at(24)  # the upload happened when this test ran
    row = box.row(B)
    assert (row["created_utc"], row["modified_utc"]) == (
        "2026-06-05T12:00:00.000Z",
        "2026-06-05T12:02:30.000Z",
    )


def test_audio_waits_for_its_meta_file(box):
    box.audio(A)
    got = box.receive()
    assert (got.taken, got.waiting, got.errors) == (0, 1, [])
    assert (box.raw(), box.left()) == ([], [A])

    box.meta(A)
    assert box.receive().taken == 1
    assert (box.raw(), box.left()) == ([A], [])


def test_audio_whose_meta_file_never_comes_is_refused(box):
    box.audio(A)
    make_old(box.day / A, hours=23)
    assert box.receive().waiting == 1
    make_old(box.day / A, hours=25)
    got = box.receive()
    assert (got.rejected, got.waiting) == (1, 0)
    assert "never came" in got.errors[0]
    assert (box.left(), box.refused()) == ([], [A])


def test_meta_file_whose_audio_is_nowhere_waits_and_then_goes(box):
    box.meta(A)
    got = box.receive()
    assert (got.taken, got.waiting) == (0, 1)
    make_old(box.day / meta_name(A))
    got = box.receive()
    assert (got.rejected, got.waiting) == (1, 0)
    assert box.left() == []
    assert box.row(A) is None


def test_upload_in_progress_is_not_touched(box):
    box.day.mkdir()
    (box.day / (A + ".part")).write_bytes(b"half a recording")
    (box.inbox / "rastatime-export.json.part").write_bytes(b"half an extract")
    got = box.receive()
    assert (got.taken, got.waiting, got.foreign, got.extract, got.errors) == (0, 0, 0, False, [])
    assert box.left() == [A + ".part"]
    assert (box.inbox / "rastatime-export.json.part").exists()


def test_upload_that_was_given_up_is_deleted(box):
    box.day.mkdir()
    for path in (box.day / (A + ".part"), box.inbox / "rastatime-export.json.part"):
        path.write_bytes(b"half")
        make_old(path)
    assert box.receive().errors == []
    assert box.left() == []
    assert not (box.inbox / "rastatime-export.json.part").exists()


def test_file_of_another_size_than_its_meta_file_says_is_refused(box):
    box.part(A)
    with open(box.day / A, "ab") as handle:
        handle.write(b"x")
    got = box.receive()
    assert (got.taken, got.rejected) == (0, 1)
    assert "bytes" in got.errors[0]
    assert (box.raw(), box.left()) == ([], [])
    assert box.refused() == [A, meta_name(A)]
    assert box.row(A) is None


def test_file_with_another_checksum_is_refused(box):
    box.part(A)
    with open(box.day / A, "r+b") as handle:
        handle.seek(5000)
        byte = handle.read(1)
        handle.seek(5000)
        handle.write(bytes([byte[0] ^ 0xFF]))
    got = box.receive()
    assert (got.taken, got.rejected) == (0, 1)
    assert "checksum" in got.errors[0]
    assert box.raw() == []  # the copy that showed it is gone too
    assert box.refused() == [A, meta_name(A)]


@pytest.mark.parametrize(
    "changes",
    [
        {"file": "2026-06-05 15-00.mp3"},
        {"sha256": "abc"},
        {"created": "2026-06-05T13:58:00"},  # no offset: the instant is unknown
        {"size": "many"},
    ],
)
def test_meta_file_that_is_not_one_is_refused_with_its_audio(box, changes):
    box.audio(A)
    box.meta(A, **changes)
    got = box.receive()
    assert (got.taken, got.rejected, got.waiting) == (0, 1, 0)
    assert got.errors[0].startswith(meta_name(A))
    assert (box.raw(), box.left()) == ([], [])
    assert box.refused() == [A, meta_name(A)]


def test_meta_file_of_a_later_version_stays_and_nothing_passes_it(box):
    box.audio(A)
    box.meta(A, schema_version=2)
    box.part(B)
    got = box.receive()
    assert (got.taken, got.waiting, got.rejected) == (1, 1, 0)
    assert "schema version" in got.errors[0]
    assert box.left() == [A, meta_name(A)]
    assert box.raw() == [B]
    assert box.mark() is None


def test_repeated_delivery_is_dropped(box):
    box.part(A)
    box.receive()
    opened = box.store()
    opened.set_raw_span(A, 120.0, at(11, 58), "created", "")
    opened.close()

    box.part(A)
    got = box.receive()
    assert (got.taken, got.repeated, got.errors, got.again) == (0, 1, [], [])
    assert (box.raw(), box.left()) == ([A], [])
    assert box.row(A)["duration"] == 120.0


def test_delivery_with_other_content_replaces_the_first(box):
    box.part(A)
    box.receive()
    opened = box.store()
    opened.set_raw_span(A, 120.0, at(11, 58), "created", "")
    opened.close()

    other = box.tones[B].path
    testdata.upload(box.day, A, other)
    meta = testdata.meta_of(other, A, at(11, 58), at(12), ZONE)
    testdata.upload(box.day, meta_name(A), json.dumps(meta).encode())
    got = box.receive()
    assert (got.taken, got.repeated) == (1, 0)
    assert got.again == [(at(11, 58), at(12), True)]
    row = box.row(A)
    assert row["sha256"] == export.sha256_of(other)
    assert row["duration"] is None
    assert (box.cfg().raw_dir / A).stat().st_size == other.stat().st_size


def test_recording_in_another_format_is_taken_and_not_cut(box):
    name = f"{DAY} 13-00.ogg"
    testdata.upload(box.day, name, b"OggS, not looked at")
    meta = testdata.meta_of(box.day / name, name, at(11), at(12), ZONE)
    testdata.upload(box.day, meta_name(name), json.dumps(meta).encode())
    got = box.receive()
    assert (got.taken, got.errors) == (1, [])
    row = box.row(name)
    assert (row["duration"], row["start_utc"]) == (0.0, None)
    assert row["note"] == "format ogg is not published"


def test_files_that_are_not_part_of_the_export_are_left_alone(box):
    box.day.mkdir()
    strangers = [
        box.inbox / "notes.txt",
        box.day / "cover.jpg",
        box.day / "2026-06-06 13-00.mp3",  # lies in the folder of another day
        box.day / "2026-06-05 13-07.mp3",  # no piece of the recording begins there
        box.day / "2026-06-05 13-00.mp3.meta.json.bak",
    ]
    for path in strangers:
        path.write_bytes(b"not ours")
    (box.day / "folder").mkdir()
    (box.inbox / "other").mkdir()
    # the outbox is no stranger: there lies what the studio may fetch
    (box.inbox / "outbox").mkdir()
    (box.inbox / "outbox" / "stats.json").write_text("{}", encoding="utf-8")
    got = box.receive()
    assert (got.taken, got.waiting, got.rejected, got.errors) == (0, 0, 0, [])
    assert got.foreign == 7
    assert (box.inbox / "outbox" / "stats.json").is_file()
    assert all(path.exists() for path in strangers)
    assert box.raw() == []


def test_empty_day_folder_goes_when_its_day_is_long_gone(box):
    days = ("2026-05-20", "2026-05-21", "2026-06-01")
    long_gone, young, recent = (box.inbox / day for day in days)
    for folder in (long_gone, young, recent):
        folder.mkdir()
    make_old(long_gone)
    make_old(recent)
    assert box.receive().errors == []
    assert not long_gone.exists()
    assert young.is_dir()  # just made: RASTATIME may be about to fill it
    assert recent.is_dir()  # a day RASTATIME still delivers


# -- a run that died half way -------------------------------------------------


def test_run_that_died_while_copying_is_finished(box):
    box.part(A)
    raw = box.cfg().raw_dir
    (raw / (A + receiver.COPYING)).write_bytes(b"half a copy")
    got = box.receive()
    assert (got.taken, got.errors) == (1, [])
    assert box.raw() == [A]
    assert box.row(A)["sha256"] == export.sha256_of(raw / A)


def test_run_that_died_after_copying_is_finished(box):
    box.part(A)
    (box.cfg().raw_dir / A).write_bytes(box.tones[A].path.read_bytes())
    got = box.receive()
    assert (got.taken, got.repeated, got.again, got.errors) == (1, 0, [], [])
    assert box.row(A)["sha256"] == export.sha256_of(box.tones[A].path)
    assert box.left() == []
    assert box.mark() == at(11)


def test_run_that_died_before_deleting_the_meta_file_is_finished(box):
    box.part(A)
    box.receive()
    opened = box.store()
    opened.set_meta(store.COMPLETE_UNTIL, None)
    opened.close()
    box.meta(A)
    got = box.receive()
    assert (got.taken, got.repeated, got.waiting, got.errors) == (0, 0, 0, [])
    assert box.left() == []
    assert box.mark() == at(11)


# ---------------------------------------------------------------------------
# when everything is there
# ---------------------------------------------------------------------------


def test_audio_of_an_hour_completes_the_hours_before_it(box):
    box.part(A)
    box.receive()
    assert box.mark() == at(11)  # the top of its own hour, 13:00 at the studio
    box.part(B)
    box.receive()
    assert box.mark() == at(12)


def test_cue_file_completes_its_hour(box):
    box.part(A)
    name = box.cue(at(11), [(A, 3480.0)])
    got = box.receive()
    assert (got.taken, got.cues) == (1, 1)
    assert box.mark() == at(12)
    assert box.raw() == sorted([A, name])
    assert box.left() == []


def test_cue_file_alone_completes_its_hour(box):
    # the recorder was off, the playout ran
    box.cue(at(11), [])
    assert box.receive().cues == 1
    assert box.mark() == at(12)


# -- pieces shorter than an hour ----------------------------------------------


def piece(box, begin: datetime, minutes: int, seconds: float = 120.0, number: int = 1) -> str:
    """
    A part that began at ``begin`` and ran ``seconds``, delivered as a part
    of the piece of ``minutes`` minutes it lies in.  What it sounds like
    does not matter to the inbox: the audio is that of a fixture.
    """
    return testdata.deliver_part(
        box.inbox,
        box.tones[A].path,
        begin,
        begin + timedelta(seconds=seconds),
        ZONE,
        number,
        minutes,
    )


@pytest.mark.parametrize("minutes", [30, 15, 10])
def test_pieces_shorter_than_an_hour_are_taken(box, minutes):
    step = timedelta(minutes=minutes)
    names = [piece(box, at(12) + step * number, minutes) for number in range(3)]
    assert names[1] == f"{DAY} 14-{minutes:02d}.mp3"
    got = box.receive(now=LATER)
    assert (got.taken, got.waiting, got.foreign, got.rejected, got.errors) == (3, 0, 0, 0, [])
    assert box.raw() == sorted(names)
    assert box.left() == []
    # the audio of a piece completes the pieces before it, not its own
    assert box.mark() == at(12) + step * 2


def test_cue_file_of_a_piece_completes_its_piece_not_its_hour(box):
    name = piece(box, at(12), 15)
    testdata.deliver_cue(box.inbox, at(12), ZONE, [(name, 0.0)], minutes=15)
    got = box.receive(now=LATER)
    assert (got.taken, got.cues) == (1, 1)
    assert box.mark() == at(12, 15)


def test_cue_file_alone_completes_its_piece(box):
    cue = testdata.deliver_cue(box.inbox, at(12, 30), ZONE, [], minutes=10)
    assert cue == f"{DAY} 14-30.cues.json"
    assert box.receive(now=LATER).cues == 1
    assert box.mark() == at(12, 40)


def test_cue_file_with_a_length_nobody_knows_is_taken_and_tells_no_end(box):
    box.day.mkdir()
    cue = {"version": 1, "hour_start_utc": "2026-06-05T12:00:00+00:00", "marks": []}
    (box.day / cue_name(14)).write_text(
        json.dumps({**cue, "segment_minutes": 20}), encoding="utf-8"
    )
    got = box.receive(now=LATER)
    assert (got.cues, got.rejected, got.errors) == (1, 0, [])
    assert box.mark() is None


def test_both_parts_of_a_piece_the_recorder_restarted_in(box):
    first = piece(box, at(12, 15), 15, seconds=120.0)
    second = piece(box, at(12, 19), 15, seconds=90.0, number=2)
    assert (first, second) == (f"{DAY} 14-15.mp3", f"{DAY} 14-15.2.mp3")
    testdata.deliver_cue(box.inbox, at(12, 15), ZONE, [(first, 0.0), (second, 240.0)], minutes=15)
    got = box.receive(now=LATER)
    assert (got.taken, got.cues, got.errors) == (2, 1, [])
    assert box.mark() == at(12, 30)


def test_length_of_the_pieces_may_change_at_a_full_hour(box):
    # hour 13 of the studio as one piece, hour 14 in quarters
    box.part(A)
    box.cue(at(11), [(A, 3480.0)])
    names = [piece(box, at(12), 15), piece(box, at(12, 15), 15)]
    got = box.receive(now=LATER)
    assert (got.taken, got.cues, got.foreign, got.errors) == (3, 1, 0, [])
    assert box.raw() == sorted([A, cue_name(13), *names])
    assert box.mark() == at(12, 15)


def test_meta_file_of_an_older_export_does_not_fit_a_piece_and_tells_nothing(box, caplog):
    # a name of a quarter, and a meta file that says nothing about pieces: an hour
    name = f"{DAY} 14-15.mp3"
    testdata.upload(box.day, name, box.tones[A].path)
    meta = testdata.meta_of(box.tones[A].path, name, at(12, 15), at(12, 17), ZONE)
    testdata.upload(box.day, meta_name(name), json.dumps(meta).encode())
    got = box.receive(now=LATER)
    # the audio is what it is: taken, and placed by its file times
    assert (got.taken, got.rejected, got.errors) == (1, 0, [])
    assert box.row(name)["created_utc"] == "2026-06-05T12:15:00.000Z"
    assert box.mark() is None
    assert "do not go together" in caplog.text


@pytest.mark.parametrize("value", [20, "15", None])
def test_meta_file_with_a_length_that_cannot_be_used_tells_nothing(box, value):
    name = f"{DAY} 14-20.mp3"
    testdata.upload(box.day, name, box.tones[A].path)
    meta = testdata.meta_of(box.tones[A].path, name, at(12, 20), at(12, 22), ZONE)
    meta["segment_minutes"] = value
    testdata.upload(box.day, meta_name(name), json.dumps(meta).encode())
    got = box.receive(now=LATER)
    assert (got.taken, got.rejected, got.errors) == (1, 0, [])
    assert box.mark() is None


def test_part_opened_outside_the_piece_of_its_name_tells_nothing(box):
    # named after the quarter from 14:15, opened at 14:40
    name = f"{DAY} 14-15.mp3"
    testdata.upload(box.day, name, box.tones[A].path)
    meta = testdata.meta_of(box.tones[A].path, name, at(12, 40), at(12, 42), ZONE, minutes=15)
    meta["segment_start"] = "2026-06-05T14:15:00.000+02:00"
    testdata.upload(box.day, meta_name(name), json.dumps(meta).encode())
    assert box.receive(now=LATER).taken == 1
    assert box.mark() is None


def test_extract_says_how_far_the_pieces_are_delivered(box):
    piece(box, at(12), 10)
    piece(box, at(12, 10), 10)
    box.extract(at(12, 22), delivered_until=testdata.rfc3339(at(12, 20), ZONE))
    box.receive(now=at(12, 23))
    # no cue file came: the extract says the second piece is in as well
    assert box.mark() == at(12, 20)


def test_hour_that_is_not_over_here_does_not_count_as_complete(box):
    box.part(B)
    name = box.cue(at(12), [(B, 0.0)])
    box.receive(now=at(12, 10))
    # hour 14 ends at 13:00; a clock that says so at 12:10 is not believed
    assert box.mark() == at(12)
    assert name in box.raw()


def test_mark_does_not_pass_audio_that_waits(box):
    box.audio(A)  # its meta file is still on the way
    box.part(B)
    box.part(C)
    name = box.cue(at(12), [(B, 0.0), (C, 210.0)])
    got = box.receive(now=LATER)
    assert (got.taken, got.waiting, got.cues) == (2, 1, 0)
    assert box.mark() is None
    assert box.left() == [A, name]

    box.meta(A)
    got = box.receive(now=LATER)
    assert (got.taken, got.waiting, got.cues) == (1, 0, 1)
    assert box.mark() == at(13)
    assert box.left() == []


def test_mark_only_moves_forward(box):
    box.part(B)
    box.receive()
    assert box.mark() == at(12)
    box.part(A)
    got = box.receive()
    assert box.mark() == at(12)
    # and the recording that came after a later one is told to the run
    assert got.again == [(at(11, 58), at(12), False)]


def test_extract_may_say_how_far_it_has_delivered(box):
    box.extract(at(12, 9), delivered_until=testdata.rfc3339(at(12, 5), ZONE))
    box.receive()
    assert box.mark() == at(12, 5)


def test_extract_is_not_believed_past_audio_that_waits(box):
    box.audio(A)
    box.extract(at(12, 9), delivered_until=testdata.rfc3339(at(12, 5), ZONE))
    got = box.receive()
    assert (got.extract, got.waiting) == (True, 1)
    assert box.mark() is None


# ---------------------------------------------------------------------------
# the data extract
# ---------------------------------------------------------------------------


def test_extract_brings_the_programme_and_the_day_of_the_station(box):
    box.extract(at(12, 9))
    got = box.receive()
    assert (got.extract, got.errors) == (True, [])
    assert not (box.inbox / export.EXTRACT_NAME).exists()
    assert (box.cfg().extract_dir / export.EXTRACT_NAME).is_file()

    episode = box.episode(10)
    assert (episode["starts_utc"], episode["ends_utc"]) == (
        "2026-06-05T11:59:00.000Z",
        "2026-06-05T12:01:00.000Z",
    )
    assert (episode["local_day"], episode["present"]) == (DAY, 1)
    assert box.value(store.STATION_DAY) == DAY
    assert box.value(store.STATION_DAY_ENDS) == "2026-06-05T22:00:00.000Z"
    assert box.value(store.WINDOW_START) == "2026-05-28T22:00:00.000Z"
    assert box.value(store.EXTRACT_GENERATED) == "2026-06-05T12:09:00.000Z"
    assert box.value(store.STATION_NAME) == "Example Radio"


def test_extract_brings_the_colours_of_the_shows(box):
    shows = [
        {"id": 1, "name": "Morning Show", "color": "ffffff", "background_color": "3366CC"},
        {"id": 2, "name": "Example Magazine", "color": "000000", "background_color": None},
    ]
    box.extract(at(12, 9), shows=shows)
    box.receive()
    assert json.loads(box.value(store.SHOW_COLOURS)) == {"1": "3366cc"}


def test_extract_brings_the_types_of_the_shows(box):
    shows = [
        {"id": 1, "name": "Morning Show", "type": {"code": "live", "name": "Live"}},
        {"id": 2, "name": "Example Magazine", "type": "repeat"},
    ]
    box.extract(at(12, 9), shows=shows)
    box.receive()
    assert json.loads(box.value(store.SHOW_TYPES)) == {"1": ["live", "Live"]}


def test_episode_after_the_midnight_of_the_station_belongs_to_the_next_day(box):
    # 22:30 UTC is half past midnight at the studio
    late = [(20, 1, at(22, 30), at(23))]
    box.extract(at(23, 5), episodes=late)
    box.receive(now=at(23, 6))
    assert box.episode(20)["local_day"] == "2026-06-06"
    assert box.value(store.STATION_DAY) == "2026-06-06"
    assert box.value(store.STATION_DAY_ENDS) == "2026-06-06T22:00:00.000Z"


def test_episode_missing_from_a_newer_extract_is_gone(box):
    box.extract(at(12, 8))
    box.receive()
    box.extract(at(12, 9), episodes=PROGRAMME[:1])
    box.receive()
    assert box.episode(10)["present"] == 1
    assert box.episode(11)["present"] == 0


def test_older_extract_is_left_out(box):
    box.extract(at(12, 9))
    box.receive()
    box.extract(at(12, 5), episodes=PROGRAMME[:1])
    got = box.receive()
    assert (got.extract, got.errors) == (False, [])
    assert box.episode(11)["present"] == 1
    assert box.value(store.EXTRACT_GENERATED) == "2026-06-05T12:09:00.000Z"


@pytest.mark.parametrize(
    ("content", "said"),
    [
        (b'{"schema_version": 1, "shows": []}', "generated"),
        (b"{ not json", "JSON"),
        (b'{"schema_version": 2}', "schema version 2"),
    ],
)
def test_extract_that_is_not_one_changes_nothing(box, content, said):
    box.extract(at(12, 8))
    box.receive()
    testdata.upload(box.inbox, export.EXTRACT_NAME, content)
    got = box.receive()
    assert (got.extract, got.rejected) == (False, 1)
    assert said in got.errors[0]
    assert box.refused() == [export.EXTRACT_NAME]
    assert box.episode(11)["present"] == 1
    assert box.value(store.EXTRACT_GENERATED) == "2026-06-05T12:08:00.000Z"
    # the one in use is still the one that is kept
    kept = json.loads((box.cfg().extract_dir / export.EXTRACT_NAME).read_text(encoding="utf-8"))
    assert kept["generated"] == testdata.rfc3339(at(12, 8), ZONE)


def test_extract_from_a_clock_that_runs_ahead_is_refused(box):
    box.extract(at(12, 30))
    got = box.receive(now=at(12, 10))
    assert (got.extract, got.rejected) == (False, 1)
    assert "future" in got.errors[0]
    assert box.value(store.STATION_DAY) is None


def test_extract_taken_out_by_a_run_that_died_is_used(box):
    box.extract(at(12, 9))
    held = box.cfg().extract_dir / receiver.INCOMING
    held.parent.mkdir()
    os.replace(box.inbox / export.EXTRACT_NAME, held)
    assert box.receive().extract
    assert box.episode(10) is not None
    assert not held.exists()


# ---------------------------------------------------------------------------
# cue files
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("content", ["{}", "{ not json", '{"version": 2, "marks": []}'])
def test_cue_file_that_is_not_one_is_refused(box, content):
    box.day.mkdir()
    (box.day / cue_name(13)).write_text(content, encoding="utf-8")
    got = box.receive()
    assert (got.cues, got.rejected) == (0, 1)
    assert box.refused() == [cue_name(13)]
    assert box.mark() is None


def test_both_cue_files_of_the_repeated_hour(box):
    # 2026-10-25, a studio in central Europe: 02:xx summer time, then 02:xx again
    summer, winter = timezone(timedelta(hours=2)), timezone(timedelta(hours=1))
    first = datetime(2026, 10, 25, 0, tzinfo=UTC)
    testdata.deliver_cue(box.inbox, first, summer, [])
    testdata.deliver_cue(box.inbox, first + timedelta(hours=1), winter, [], number=2)
    got = box.receive(now=datetime(2026, 10, 25, 2, 5, tzinfo=UTC))
    assert got.cues == 2
    assert box.raw() == ["2026-10-25 02-00.2.cues.json", "2026-10-25 02-00.cues.json"]
    assert box.mark() == datetime(2026, 10, 25, 2, tzinfo=UTC)


# ---------------------------------------------------------------------------
# through the whole run
# ---------------------------------------------------------------------------


def test_delivery_is_published(box, ffmpeg):
    box.whole_delivery()
    result = box.run()
    assert result.ok
    assert (result.received, result.rejected, result.inbox_waiting) == (3, 0, 0)
    assert (result.published, result.no_audio) == (2, 1)
    assert sorted(path.name for path in box.inbox.iterdir()) == [DAY]
    assert box.left() == []
    assert box.raw() == sorted([A, B, C, cue_name(13), cue_name(14)])

    row = box.published(10)
    assert row["duration"] == pytest.approx(120.0, abs=0.15)
    assert row["missing"] == pytest.approx(0.0, abs=0.1)
    # until the midnight of the station that ends its seventh day after the broadcast
    assert row["expires_utc"] == "2026-06-12T22:00:00.000Z"
    samples = testdata.decode(box.cfg().public_dir / f"{row['token']}.mp3", ffmpeg)
    timeline = json.loads(row["timeline"])
    for moment in (at(11, 59, 2), at(11, 59, 58), at(12, 0, 1), at(12, 0, 57)):
        assert testdata.plays(samples, position_of(timeline, at(11, 59), moment), moment), moment


def test_delivery_in_pieces_is_published(box, ffmpeg):
    # the three recordings as parts of quarters: 13-45, 14-00 and 14-00.2
    names = []
    for tone, number in ((A, 1), (B, 1), (C, 2)):
        found = box.tones[tone]
        names.append(
            testdata.deliver_part(box.inbox, found.path, found.start, found.end, ZONE, number, 15)
        )
    assert names == [f"{DAY} 13-45.mp3", f"{DAY} 14-00.mp3", f"{DAY} 14-00.2.mp3"]
    cue = testdata.deliver_cue(
        box.inbox, at(12), ZONE, [(names[1], 0.0), (names[2], 210.0)], minutes=15
    )
    box.extract(at(12, 17), delivered_until=testdata.rfc3339(at(12, 15), ZONE))

    result = box.run(now=at(12, 18))
    assert result.ok
    assert (result.received, result.rejected, result.inbox_waiting) == (3, 0, 0)
    # three minutes after the quarter ended, not after the hour
    assert (result.published, result.no_audio) == (2, 1)
    assert box.left() == []
    assert box.raw() == sorted([*names, cue])

    row = box.published(10)
    assert row["duration"] == pytest.approx(120.0, abs=0.15)
    assert row["missing"] == pytest.approx(0.0, abs=0.1)
    samples = testdata.decode(box.cfg().public_dir / f"{row['token']}.mp3", ffmpeg)
    timeline = json.loads(row["timeline"])
    # across the join of the two quarters
    for moment in (at(11, 59, 2), at(11, 59, 58), at(12, 0, 1), at(12, 0, 57)):
        assert testdata.plays(samples, position_of(timeline, at(11, 59), moment), moment), moment


def test_nothing_is_published_before_the_hour_is_complete(box):
    box.part(A)
    box.part(B)
    box.extract(at(12, 9))
    result = box.run(now=at(12, 10))
    # hour 14 is still running: episode 10 ends at 12:01, inside it
    assert (result.received, result.published) == (2, 0)
    assert box.mark() == at(12)


def test_delivery_goes_at_the_midnight_of_the_station(box):
    box.whole_delivery()
    box.run()
    midnight = at(22) + timedelta(days=7)
    assert box.run(now=midnight - timedelta(seconds=1)).expired == 0
    assert box.run(now=midnight).expired == 2


def test_recording_that_comes_late_fills_the_hole(box):
    box.part(A)
    box.cue(at(11), [(A, 3480.0)])
    box.part(C)
    box.cue(at(12), [(C, 210.0)])
    box.extract(at(13, 4))
    result = box.run()
    assert (result.published, result.again) == (2, 0)
    before = box.published(10)
    assert before["missing"] == pytest.approx(60.0, abs=0.15)

    box.part(B)
    result = box.run(now=at(13, 10))
    assert result.ok
    assert (result.received, result.again, result.published) == (1, 2, 2)
    after = box.published(10)
    assert after["missing"] == pytest.approx(0.0, abs=0.1)
    assert after["token"] != before["token"]
    public = box.cfg().public_dir
    assert not (public / f"{before['token']}.mp3").exists()
    assert (public / f"{after['token']}.mp3").is_file()
    assert box.published(11)["missing"] == pytest.approx(60.0, abs=0.15)


def test_late_recording_leaves_a_complete_episode_alone(box):
    box.whole_delivery()
    box.run()
    token = box.published(10)["token"]
    # as if hour 13 had come after hour 14: nothing is missing in episode 10
    opened = box.store()
    opened.delete_raw_file(A)
    opened.close()
    os.remove(box.cfg().raw_dir / A)
    box.part(A)
    result = box.run(now=at(13, 10))
    assert (result.received, result.again) == (1, 0)
    assert box.published(10)["token"] == token


def test_receiving_also_works_while_switched_off(box):
    box.whole_delivery()
    result = box.run(enabled=False)
    assert result.ok
    assert (result.received, result.published) == (3, 0)
    assert box.left() == []
    assert box.episode(10) is not None


def test_refused_delivery_makes_the_run_fail_once(box):
    box.audio(A)
    box.meta(A, size=1)
    result = box.run()
    assert not result.ok
    assert (result.received, result.rejected) == (0, 1)
    assert box.run().ok


def test_inbox_that_is_not_there(box, tmp_path):
    os.rmdir(box.inbox)
    # the folder below the data folder is optional (trials without a studio) ...
    assert box.run().ok
    # ... one that was set must be there
    result = box.run(inbox=tmp_path / "elsewhere")
    assert not result.ok
    assert "inbox folder not found" in result.errors[0]


def test_inbox_at_another_place(box, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    tone = box.tones[A]
    testdata.deliver_part(elsewhere, tone.path, tone.start, tone.end, ZONE)
    result = box.run(inbox=elsewhere)
    assert (result.ok, result.received) == (True, 1)
    assert box.raw() == [A]


# ---------------------------------------------------------------------------
# keeping and deleting
# ---------------------------------------------------------------------------


def test_cue_files_and_refused_files_go_with_the_recordings(box):
    box.whole_delivery()
    box.audio(A)
    box.meta(A, size=1)
    box.run(enabled=False)
    for path in box.cfg().rejected_dir.iterdir():
        os.utime(path, (at(13).timestamp(), at(13).timestamp()))
    assert len(box.refused()) == 2

    # ten days of retention: the recordings of the 5th go on the 15th ...
    box.run(now=at(13, 5) + timedelta(days=10), enabled=False)
    assert box.raw() == [cue_name(13), cue_name(14)]
    assert box.refused() == []
    # ... and the cue files of that day when it is over everywhere
    box.run(now=at(13, 5) + timedelta(days=11), enabled=False)
    assert box.raw() == [cue_name(13), cue_name(14)]
    box.run(now=at(0) + timedelta(days=12), enabled=False)
    assert box.raw() == []


def test_recording_no_row_stands_for_goes_with_the_retention(box):
    stray = box.cfg().raw_dir / A
    half = box.cfg().raw_dir / (B + receiver.COPYING)
    other = box.cfg().raw_dir / "notes.txt"
    for path in (stray, half, other):
        path.write_bytes(b"left behind")
        os.utime(path, (at(12).timestamp(), at(12).timestamp()))
    box.run(now=at(12) + timedelta(days=9), enabled=False)
    assert stray.exists() and half.exists()
    box.run(now=at(12, 1) + timedelta(days=10), enabled=False)
    assert not stray.exists() and not half.exists()
    assert other.exists()  # not ours


# ---------------------------------------------------------------------------
# what is planned for the days ahead
# ---------------------------------------------------------------------------

AHEAD = [(30, 1, at(14), at(15)), (31, 2, at(20), at(21))]


def dates(box) -> list[int]:
    opened = box.store()
    try:
        return [row["id"] for row in opened.upcoming_rows(at(12, 9))]
    finally:
        opened.close()


def test_extract_brings_what_is_planned_for_the_days_ahead(box, caplog):
    caplog.set_level("INFO", logger="rastarewind")
    box.extract(at(12, 9), upcoming=testdata.upcoming_of(at(12, 9), ZONE, 30, AHEAD))
    assert box.receive().extract is True
    assert dates(box) == [30, 31]
    # up to the end of the thirtieth day after the day of the station
    assert box.value(store.UPCOMING_END) == "2026-07-05T22:00:00.000Z"
    assert "2 episode(s) planned up to 2026-07-05T22:00:00.000Z" in caplog.text


def test_only_the_list_of_the_latest_extract_counts(box):
    box.extract(at(12, 9), upcoming=testdata.upcoming_of(at(12, 9), ZONE, 30, AHEAD))
    box.receive()
    box.extract(at(12, 10), upcoming=testdata.upcoming_of(at(12, 10), ZONE, 30, AHEAD[1:]))
    box.receive(now=at(12, 11))
    assert dates(box) == [31]
    # an extract without the key: the studio tells no dates any more
    box.extract(at(12, 12))
    box.receive(now=at(12, 13))
    assert dates(box) == []
    assert box.value(store.UPCOMING_END) is None


def test_a_date_that_cannot_be_read_does_not_stop_the_extract(box, caplog):
    said = testdata.upcoming_of(at(12, 9), ZONE, 30, AHEAD)
    said["episodes"][0]["starts"] = "tomorrow"
    said["episodes"].append({**said["episodes"][1], "id": 32, "show_id": 99})
    box.extract(at(12, 9), upcoming=said)
    got = box.receive()
    assert (got.extract, got.errors, box.refused()) == (True, [], [])
    assert dates(box) == [31]
    assert "2 planned episode(s) cannot be read; left out" in caplog.text
    # the programme of the window is in the state all the same
    assert box.episode(10) is not None


def test_the_generated_delivery_can_say_what_is_planned():
    # 14:09 at the station: the rest of the day, and two days after it
    planned = testdata.demo_upcoming(at(12, 9), ZONE, 2)
    assert [begin.astimezone(ZONE).hour for _, _, begin, _ in planned] == [21, 7, 12, 21, 7, 12, 21]
    assert len({number for number, *_ in planned}) == 7
    said = testdata.upcoming_of(at(12, 9), ZONE, 2)
    assert said["end"] == "2026-06-08T00:00:00.000+02:00"
    assert len(said["episodes"]) == 7
    assert said["episodes"][0]["starts"] == "2026-06-05T21:00:00.000+02:00"
