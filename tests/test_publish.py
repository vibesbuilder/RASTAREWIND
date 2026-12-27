"""
The run: what goes online, what goes offline, and what is left alone.

The world of these tests (see conftest): three short recordings around 12:00
with a hole of 60 seconds, and three episodes - 10 across two recordings,
11 across the hole, 12 where nothing was recorded.  "Now" is 12:10.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import EPISODES, NOW, RUNNING, A, B
from helpers import at, position_of

from rastarewind import cutter, publish, testdata
from rastarewind.timeutil import from_iso

WEEK = timedelta(days=7)
#: without the day of the station an episode stays this long after it began
LONGEST = timedelta(days=8, hours=1)


# ---------------------------------------------------------------------------
# publishing
# ---------------------------------------------------------------------------


def test_nothing_is_published_while_switched_off(world):
    result = world.run(enabled=False)
    assert (result.published, result.no_audio, result.failed) == (0, 0, 0)
    assert result.ok
    assert world.online() == []
    assert world.row(10) is None


def test_due_episodes_are_published(world, ffmpeg):
    result = world.run()
    assert (result.published, result.no_audio, result.failed) == (2, 1, 0)
    assert result.ok
    assert len(world.online()) == 2

    row = world.row(10)
    assert row["state"] == publish.PUBLISHED
    assert world.cfg().public_dir.joinpath(f"{row['token']}.mp3").stat().st_size == row["bytes"]
    assert row["duration"] == pytest.approx(120.0, abs=0.15)
    assert row["missing"] == pytest.approx(0.0, abs=0.1)
    assert row["starts_utc"] == "2026-06-05T11:59:00.000Z"
    assert row["published_utc"] == "2026-06-05T12:10:00.000Z"
    assert row["expires_utc"] == "2026-06-13T12:59:00.000Z"
    assert row["attempts"] == 1


def test_published_file_holds_the_episode(world, ffmpeg):
    world.run()
    row = world.row(10)
    samples = testdata.decode(world.cfg().public_dir / f"{row['token']}.mp3", ffmpeg)
    timeline = json.loads(row["timeline"])
    starts = EPISODES[10][1]
    for moment in (at(11, 59, 2), at(11, 59, 58), at(12, 0, 1), at(12, 0, 57)):
        assert testdata.plays(samples, position_of(timeline, starts, moment), moment), moment


def test_episode_with_a_hole_is_published_with_what_was_recorded(world):
    world.run()
    row = world.row(11)
    assert row["state"] == publish.PUBLISHED
    assert row["duration"] == pytest.approx(90.0, abs=0.15)
    assert row["missing"] == pytest.approx(60.0, abs=0.15)
    timeline = json.loads(row["timeline"])
    assert [entry["t"] for entry in timeline] == [0.0, 90.0]
    assert timeline[1]["pos"] == pytest.approx(30.0, abs=0.1)


def test_episode_without_audio_is_not_published(world):
    world.run()
    row = world.row(12)
    assert row["state"] == publish.NO_AUDIO
    assert row["token"] is None
    assert row["missing"] == 120.0


def test_episode_with_too_little_audio_is_not_published(world):
    # 12:04:55 - 12:07:00 holds 5 seconds of the last recording
    world.programme({13: (1, at(12, 4, 55), at(12, 7))})
    world.run()
    assert world.row(13)["state"] == publish.NO_AUDIO
    assert world.online() == []
    assert "5 s" in world.row(13)["message"]


def test_second_run_changes_nothing(world):
    world.run()
    before = (world.online(), world.row(10)["token"], world.row(12)["attempts"])
    result = world.run(now=NOW + timedelta(minutes=5))
    assert (result.published, result.no_audio, result.failed, result.removed) == (0, 0, 0, 0)
    assert (world.online(), world.row(10)["token"], world.row(12)["attempts"]) == before


def test_names_tell_nothing(world):
    world.run()
    names = world.online()
    assert all(publish.TOKEN_FILE.match(name) for name in names)
    assert len(set(names)) == 2
    # a fresh world publishes the same episodes under other names
    tokens = {world.row(10)["token"], world.row(11)["token"]}
    world.run(enabled=False)
    world.run()
    assert tokens.isdisjoint({world.row(10)["token"], world.row(11)["token"]})


def test_public_folder_holds_the_player_and_what_is_online(world):
    world.run()
    names = {entry.name for entry in world.cfg().public_dir.iterdir()}
    # nothing else: no list of the folder, no file that tells more than the player shows
    player = {"index.html", "player.css", "player.js", "embed.js", "lead.js", "theme.css"}
    assert names == player | {"programme.json"} | set(world.online())
    # with the address of the player, the cards of the episodes - a folder, and nothing else
    world.run(public_base_url="https://rewind.example.org/")
    more = {entry.name for entry in world.cfg().public_dir.iterdir()}
    assert more == names | {"e"}


def test_raw_folder_is_not_the_public_folder(world):
    cfg = world.cfg()
    assert cfg.public_dir not in cfg.raw_dir.parents
    assert cfg.raw_dir not in cfg.public_dir.parents
    world.run()
    public = sorted(p.name for p in cfg.public_dir.iterdir())
    assert not any(name.startswith("2026-") for name in public)


# ---------------------------------------------------------------------------
# when an episode is due
# ---------------------------------------------------------------------------


def test_episode_waits_until_its_recordings_are_complete(world):
    store = world.store()
    store.set_instant(publish.COMPLETE_UNTIL, at(12, 0, 30))  # before episode 10 ends
    store.close()
    assert world.run().published == 0
    assert world.row(10) is None

    store = world.store()
    store.set_instant(publish.COMPLETE_UNTIL, at(12, 1))  # exactly its end
    store.close()
    assert world.run().published == 1
    assert world.row(10)["state"] == publish.PUBLISHED
    assert world.row(11) is None


def test_nothing_is_due_without_a_completeness_mark(world):
    store = world.store()
    store.set_meta(publish.COMPLETE_UNTIL, None)
    store.close()
    result = world.run()
    assert (result.published, result.no_audio) == (0, 0)


def test_running_episode_is_not_published(world):
    result = world.run(now=at(12, 0, 30))  # episode 10 ends at 12:01
    assert result.published == 0
    assert world.row(10) is None


def test_episode_older_than_the_window_is_not_published(world):
    result = world.run(now=EPISODES[10][1] + LONGEST)
    assert world.row(10) is None
    assert world.row(11)["state"] == publish.PUBLISHED
    assert result.published == 1


def test_newest_first_and_not_more_than_the_limit(world):
    result = world.run(max_episodes_per_run=1)
    assert (result.published, result.no_audio, result.waiting) == (0, 1, 2)
    assert world.row(12) is not None  # the newest one, although it has no audio
    result = world.run(max_episodes_per_run=1)
    assert (result.published, result.waiting) == (1, 1)
    assert world.row(11)["state"] == publish.PUBLISHED
    assert world.row(10) is None


# ---------------------------------------------------------------------------
# taking down
# ---------------------------------------------------------------------------


def test_episode_expires_to_the_second(world):
    world.run()
    token = world.row(10)["token"]
    expires = EPISODES[10][1] + LONGEST

    result = world.run(now=expires - timedelta(seconds=1))
    assert result.expired == 0
    assert f"{token}.mp3" in world.online()

    result = world.run(now=expires)
    assert result.expired == 1
    assert f"{token}.mp3" not in world.online()
    row = world.row(10)
    assert (row["state"], row["token"]) == (publish.EXPIRED, None)
    assert row["removed_utc"] == "2026-06-13T12:59:00.000Z"


def test_shorter_window_takes_effect_with_the_next_run(world):
    world.run()
    four_days_later = NOW + timedelta(days=4)
    assert world.run(now=four_days_later).expired == 0
    result = world.run(now=four_days_later, publish_days=2)
    assert result.expired == 2
    assert world.online() == []


def test_longer_window_keeps_published_episodes_longer(world):
    world.run()
    nine_days_later = NOW + timedelta(days=9)
    result = world.run(now=nine_days_later - timedelta(days=2), publish_days=10)
    assert result.expired == 0
    assert world.row(10)["expires_utc"] == "2026-06-16T12:59:00.000Z"
    assert world.run(now=nine_days_later, publish_days=10).expired == 0
    assert len(world.online()) == 2


def test_expired_episode_stays_gone(world):
    world.run()
    later = at(12, 10) + timedelta(days=9)
    assert world.run(now=later).expired == 2
    result = world.run(now=later + timedelta(minutes=5))
    assert (result.published, result.expired) == (0, 0)
    assert world.online() == []
    assert world.row(10)["state"] == publish.EXPIRED


def test_expired_episode_comes_back_when_the_window_is_made_longer(world):
    world.run()
    first = world.row(10)["token"]
    later = at(12, 10) + timedelta(days=9)
    world.run(now=later)
    assert world.online() == []

    result = world.run(now=later, publish_days=28)
    assert (result.published, result.no_audio, result.expired) == (2, 0, 0)
    assert result.ok
    row = world.row(10)
    assert row["state"] == publish.PUBLISHED
    # under a new name: the old one is gone for good
    assert row["token"] and row["token"] != first
    assert f"{row['token']}.mp3" in world.online()
    assert row["duration"] == pytest.approx(120.0, abs=0.15)
    assert (row["published_utc"], row["removed_utc"]) == ("2026-06-14T12:10:00.000Z", None)
    assert row["expires_utc"] == "2026-07-04T12:59:00.000Z"
    # the episode nothing was recorded of stays what it was
    assert world.row(12)["state"] == publish.NO_AUDIO

    # ... and it goes again when these days are over
    result = world.run(now=EPISODES[10][1] + timedelta(days=29, hours=1), publish_days=28)
    assert result.expired == 1
    assert world.row(10)["state"] == publish.EXPIRED


def test_expired_episode_comes_back_only_with_its_recordings(world):
    world.run()
    later = at(12, 10) + timedelta(days=9)
    # the run that takes the episodes down also forgets their recordings
    result = world.run(now=later, raw_retention_days=5)
    assert result.expired == 2
    opened = world.store()
    assert opened.raw_files() == []
    opened.close()

    result = world.run(now=later, publish_days=28, raw_retention_days=30)
    assert (result.published, result.no_audio, result.failed) == (0, 0, 0)
    assert world.row(10)["state"] == publish.EXPIRED
    assert world.online() == []

    # the studio delivers them once more
    opened = world.store()
    for tone in world.tones.values():
        opened.upsert_raw_file(
            tone.name, str(tone.path), tone.path.stat().st_size, tone.start, tone.end, later
        )
    opened.close()
    result = world.run(now=later, publish_days=28, raw_retention_days=30)
    assert (result.published, result.no_audio) == (2, 0)
    assert len(world.online()) == 2


def test_expiry_also_works_while_switched_off(world):
    world.run()
    world.run(now=at(12, 10) + timedelta(days=9), enabled=False)
    assert world.online() == []


# -- by the calendar of the station ------------------------------------------
# The station of these tests lies two hours east of UTC: its day ends at
# 22:00 UTC.  All three episodes began on its 5th of June.


def by_calendar(world, local_day="2026-06-05"):
    world.programme(EPISODES, local_day=local_day)
    world.station("2026-06-05", at(22))


def test_episode_goes_at_the_midnight_of_the_station(world):
    by_calendar(world)
    world.run()
    assert world.row(10)["expires_utc"] == "2026-06-12T22:00:00.000Z"
    midnight = at(22) + WEEK

    assert world.run(now=midnight - timedelta(seconds=1)).expired == 0
    assert len(world.online()) == 2
    # nothing new came from the studio in that week: the clock alone decides
    assert world.run(now=midnight).expired == 2
    assert world.online() == []


def test_a_newer_report_of_the_same_calendar_changes_nothing(world):
    by_calendar(world)
    world.run()
    world.station("2026-06-11", at(22) + timedelta(days=6))
    assert world.run(now=at(22) + timedelta(days=6)).expired == 0
    assert world.row(10)["expires_utc"] == "2026-06-12T22:00:00.000Z"
    world.station("2026-06-12", at(22) + WEEK)
    assert world.run(now=at(22) + WEEK - timedelta(seconds=1)).expired == 0
    assert world.run(now=at(22) + WEEK).expired == 2


def test_report_after_a_clock_change_moves_the_midnight(world):
    by_calendar(world)
    world.run()
    # the clocks went back in that week: the last day ends an hour later
    world.station("2026-06-12", at(23) + WEEK)
    assert world.run(now=at(22) + WEEK).expired == 0
    assert world.row(10)["expires_utc"] == "2026-06-12T23:00:00.000Z"
    assert world.run(now=at(23) + WEEK).expired == 2


def test_episode_of_the_day_before_goes_a_day_earlier(world):
    # the same instants, but the station counts them to its 4th of June
    by_calendar(world, local_day="2026-06-04")
    world.run()
    assert world.row(10)["expires_utc"] == "2026-06-11T22:00:00.000Z"
    assert world.run(now=at(22) + timedelta(days=6)).expired == 2


def test_shorter_window_counts_calendar_days_too(world):
    by_calendar(world)
    world.run()
    assert world.run(now=at(22) + timedelta(days=2), publish_days=3).expired == 0
    assert world.row(10)["expires_utc"] == "2026-06-08T22:00:00.000Z"
    assert world.run(now=at(22) + timedelta(days=2), publish_days=2).expired == 2


def test_expired_episode_comes_back_for_a_day_more(world):
    by_calendar(world)
    world.run()
    midnight = at(22) + WEEK
    assert world.run(now=midnight).expired == 2
    result = world.run(now=midnight + timedelta(minutes=5), publish_days=8)
    assert result.published == 2
    assert world.row(10)["expires_utc"] == "2026-06-13T22:00:00.000Z"


def test_expired_episode_does_not_come_back_for_the_hour_of_a_clock_change(world):
    by_calendar(world)
    world.run()
    midnight = at(22) + WEEK
    assert world.run(now=midnight).expired == 2
    # the studio was silent across a clock change and now says that the day
    # ends an hour later: nothing is cut again for the rest of that hour
    world.station("2026-06-12", at(23) + WEEK)
    result = world.run(now=midnight + timedelta(minutes=5))
    assert (result.published, result.expired) == (0, 0)
    assert world.row(10)["state"] == publish.EXPIRED
    assert world.online() == []


def test_the_clock_limits_what_a_wrong_calendar_says(world):
    # a day that cannot be right must not keep an episode online
    by_calendar(world, local_day="2026-06-20")
    world.run()
    assert world.row(10)["expires_utc"] == "2026-06-13T12:59:00.000Z"
    assert world.run(now=EPISODES[10][1] + LONGEST).expired == 1


def test_episode_whose_day_has_gone_is_not_published(world):
    by_calendar(world)
    result = world.run(now=at(22) + WEEK)
    assert (result.published, result.no_audio) == (0, 0)
    assert world.row(10) is None
    result = world.run(now=at(22) + WEEK - timedelta(seconds=1))
    assert result.published == 2


def test_switching_off_takes_everything_down(world):
    world.run()
    result = world.run(enabled=False)
    assert result.removed == 2
    assert world.online() == []
    assert world.row(10) is None
    # and switching on again publishes what is still inside the window
    assert world.run().published == 2


def test_excluded_show_is_never_published(world):
    result = world.run(exclude_show_ids=frozenset({1}))
    assert result.published == 1
    assert world.row(10) is None
    assert world.row(11)["state"] == publish.PUBLISHED


def test_show_excluded_by_name(world):
    world.run(exclude_show_names=frozenset({"example magazine"}))
    assert world.row(11) is None
    assert world.row(10)["state"] == publish.PUBLISHED


def test_excluding_a_show_takes_its_episodes_down(world):
    world.run()
    token = world.row(11)["token"]
    result = world.run(exclude_show_ids=frozenset({2}))
    assert result.removed == 1
    assert world.online() == [f"{world.row(10)['token']}.mp3"]
    assert world.row(11) is None
    assert f"{token}.mp3" not in world.online()


def test_episode_removed_in_rastatime_goes_offline(world):
    world.run()
    world.programme({10: EPISODES[10]})  # 11 and 12 are no longer reported
    result = world.run()
    assert result.removed == 1
    assert world.row(11) is None
    assert len(world.online()) == 1


def test_changed_episode_is_cut_again(world):
    world.run()
    old = world.row(10)
    world.programme({**EPISODES, 10: (1, at(11, 59, 30), at(12, 1))})
    result = world.run()
    assert (result.removed, result.published) == (1, 1)
    new = world.row(10)
    assert new["token"] != old["token"]
    assert f"{old['token']}.mp3" not in world.online()
    assert new["duration"] == pytest.approx(90.0, abs=0.15)
    assert new["starts_utc"] == "2026-06-05T11:59:30.000Z"


def test_changed_times_give_an_empty_episode_a_new_chance(world):
    world.run()
    assert world.row(12)["state"] == publish.NO_AUDIO
    world.programme({**EPISODES, 12: (1, at(12, 3, 40), at(12, 4, 40))})
    world.run()
    assert world.row(12)["state"] == publish.PUBLISHED


# ---------------------------------------------------------------------------
# the sweep
# ---------------------------------------------------------------------------


def test_orphans_are_deleted_and_foreign_files_left_alone(world):
    world.run()
    public = world.cfg().public_dir
    orphan = public / ("0123456789abcdef" * 2 + ".mp3")
    orphan.write_bytes(b"left behind")
    foreign = [
        public / "player.js",
        public / "notes.mp3",
        public / ("FEDCBA9876543210" * 2 + ".mp3"),  # not how this program names files
        public / ("0123456789abcdef" * 2 + ".mp3.bak"),
    ]
    for path in foreign:
        path.write_bytes(b"not ours")
    (public / "folder").mkdir()
    leftover = world.cfg().work_dir / "abc.mp3.part"
    leftover.write_bytes(b"half a cut")

    result = world.run()
    assert result.swept == 1
    assert not orphan.exists()
    assert not leftover.exists()
    assert all(path.exists() for path in foreign)
    assert (public / "folder").is_dir()
    assert len(world.online()) == 2


def test_file_lost_from_the_public_folder_is_not_made_up(world):
    world.run()
    row = world.row(10)
    (world.cfg().public_dir / f"{row['token']}.mp3").unlink()
    result = world.run()
    # the run does not fail over it and expiry still closes the row
    assert result.ok
    world.run(now=at(12, 10) + timedelta(days=9))
    assert world.row(10)["state"] == publish.EXPIRED


@pytest.mark.skipif(os.name != "nt", reason="an open file can be deleted elsewhere")
def test_file_that_cannot_be_deleted_is_emptied_and_swept_later(world):
    world.run()
    token = world.row(10)["token"]
    path = world.cfg().public_dir / f"{token}.mp3"
    expired = at(12, 10) + timedelta(days=9)
    with open(path, "rb"):  # a download in progress
        result = world.run(now=expired)
        assert result.ok  # no error of a run: it ends when the download does
        assert held(result) == [path.name]
        assert world.row(10)["state"] == publish.EXPIRED
        assert path.stat().st_size == 0  # nothing left to fetch
        # and none in the runs after it, for as long as the download lasts
        result = world.run(now=expired)
        assert result.ok
        assert result.swept == 0
        assert held(result) == [path.name]
        assert path.stat().st_size == 0
    result = world.run(now=expired)
    assert result.swept == 1
    assert not path.exists()
    assert result.ok
    assert held(result) == []


def held(result) -> list[str]:
    """The files a run says another program holds."""
    tail = ": held by another program, emptied, not deleted yet"
    return [note[: -len(tail)] for note in result.notes if note.endswith(tail)]


def refusing_unlink(self, missing_ok=False):
    raise PermissionError(13, "another program has the file open")


def refusing_open(*args, **kwargs):
    raise PermissionError(13, "the file must not be written")


def test_file_another_program_holds_is_emptied_and_said_quietly(tmp_path, monkeypatch, caplog):
    path = tmp_path / ("0123456789abcdef" * 2 + ".mp3")
    path.write_bytes(b"an episode")
    monkeypatch.setattr(Path, "unlink", refusing_unlink)
    with caplog.at_level(logging.INFO, logger="rastarewind"):
        assert publish.take_offline(path) == publish.HELD
        assert path.stat().st_size == 0
        assert publish.take_offline(path) == publish.HELD  # a run later: still held
    # a warning when it is emptied, and no more than a line while it waits
    assert [record.levelname for record in caplog.records] == ["WARNING", "INFO"]
    monkeypatch.undo()
    assert publish.take_offline(path) == publish.GONE
    assert not path.exists()
    assert publish.take_offline(path) == publish.GONE  # nothing there is gone, too


def test_file_that_can_be_neither_deleted_nor_emptied_is_said_as_an_error(
    tmp_path, monkeypatch, caplog
):
    path = tmp_path / ("0123456789abcdef" * 2 + ".mp3")
    path.write_bytes(b"an episode")
    monkeypatch.setattr(Path, "unlink", refusing_unlink)
    monkeypatch.setattr(publish, "open", refusing_open, raising=False)
    with caplog.at_level(logging.INFO, logger="rastarewind"):
        assert publish.take_offline(path) == publish.STUCK
    assert [record.levelname for record in caplog.records] == ["ERROR", "ERROR"]
    assert path.read_bytes() == b"an episode"


def test_held_files_do_not_fail_a_run(world, monkeypatch):
    world.run()
    online = len(world.online())
    monkeypatch.setattr(publish, "take_offline", lambda path: publish.HELD)
    result = world.run(now=at(12, 10) + timedelta(days=9))
    assert result.ok
    assert result.errors == []
    assert result.expired == online
    assert result.swept == 0
    assert len(held(result)) == online


def test_stuck_files_fail_a_run(world, monkeypatch):
    world.run()
    monkeypatch.setattr(publish, "take_offline", lambda path: publish.STUCK)
    result = world.run(now=at(12, 10) + timedelta(days=9))
    assert not result.ok
    assert any("file could not be deleted" in error for error in result.errors)
    assert any(error.startswith("orphan ") for error in result.errors)
    assert held(result) == []


# ---------------------------------------------------------------------------
# when something goes wrong
# ---------------------------------------------------------------------------


def test_failed_cut_is_tried_again_later(world, monkeypatch):
    real_cut = cutter.cut
    calls = []

    def failing_cut(pieces, target, ffmpeg, **more):
        calls.append(target.name)
        raise cutter.CutError("disk full")

    monkeypatch.setattr(cutter, "cut", failing_cut)
    result = world.run()
    assert result.failed == 2
    assert not result.ok
    row = world.row(10)
    assert (row["state"], row["attempts"], row["message"]) == (publish.FAILED, 1, "disk full")
    assert world.online() == []
    assert list(world.cfg().work_dir.iterdir()) == []

    # too early: not tried
    world.run(now=NOW + timedelta(minutes=4))
    assert len(calls) == 2

    monkeypatch.setattr(cutter, "cut", real_cut)
    result = world.run(now=NOW + timedelta(minutes=5))
    assert result.published == 2
    row = world.row(10)
    assert (row["state"], row["attempts"], row["message"]) == (publish.PUBLISHED, 2, "")


def test_failing_episode_is_given_up_after_some_attempts(world, monkeypatch):
    def failing_cut(pieces, target, ffmpeg, **more):
        raise cutter.CutError("broken")

    monkeypatch.setattr(cutter, "cut", failing_cut)
    now = NOW
    for _ in range(publish.MAX_ATTEMPTS + 3):
        world.run(now=now)
        now += timedelta(hours=5)
    assert world.row(10)["attempts"] == publish.MAX_ATTEMPTS
    assert world.row(10)["state"] == publish.FAILED


def test_result_that_fails_the_check_is_not_published(world, monkeypatch):
    def wrong_result(target, pieces, ffprobe):
        raise cutter.CutError("result is 3.00 s long, planned 120.00 s")

    monkeypatch.setattr(cutter, "verify", wrong_result)
    result = world.run()
    assert result.failed == 2
    assert world.online() == []
    assert list(world.cfg().work_dir.iterdir()) == []


def test_unreadable_recording_counts_as_missing_audio(world, tmp_path):
    broken = tmp_path / B
    broken.write_text("this is no audio", encoding="utf-8")
    store = world.store()
    store.upsert_raw_file(B, str(broken), broken.stat().st_size, at(12), at(12, 2, 30), NOW)
    store.close()

    result = world.run()
    assert result.ok
    store = world.store()
    note = store.raw_file(B)["note"]
    store.close()
    assert note.startswith("unreadable")
    # episode 10 keeps the minute the first recording holds
    row = world.row(10)
    assert row["state"] == publish.PUBLISHED
    assert row["duration"] == pytest.approx(60.0, abs=0.15)
    assert row["missing"] == pytest.approx(60.0, abs=0.15)


def test_empty_recording_counts_as_missing_audio(world, tmp_path):
    empty = tmp_path / A
    empty.write_bytes(b"")
    store = world.store()
    store.upsert_raw_file(A, str(empty), 0, at(11, 58), at(12), NOW)
    store.close()
    world.run()
    store = world.store()
    assert store.raw_file(A)["note"] == "empty file"
    store.close()
    assert world.row(10)["missing"] == pytest.approx(60.0, abs=0.15)


def test_copied_recording_is_placed_by_its_end(world, tmp_path):
    # a copy keeps the modification time but is "created" when it was copied
    store = world.store()
    tone = world.tones[A]
    store.upsert_raw_file(A, str(tone.path), tone.path.stat().st_size, at(12, 9), tone.end, NOW)
    store.close()
    world.run()
    store = world.store()
    row = store.raw_file(A)
    store.close()
    assert row["anchor"] == "modified"
    assert row["note"] == "creation time unusable"
    # the frames hold a little more than two minutes; counting back from the
    # end puts the beginning that little bit early
    early = (at(11, 58) - from_iso(row["start_utc"])).total_seconds()
    assert 0.0 < early < 0.1
    assert world.row(10)["state"] == publish.PUBLISHED
    assert world.row(10)["missing"] == pytest.approx(0.0, abs=0.1)


def test_missing_ffmpeg_is_reported_and_nothing_is_marked(world, tmp_path):
    result = world.run(ffmpeg_dir=str(tmp_path))
    assert not result.ok
    assert "not found" in result.errors[0]
    assert world.row(10) is None
    # once the tool is there, the episodes are published
    assert world.run().published == 2


def test_only_one_run_at_a_time(world):
    lock = publish._Lock(world.cfg().lock_path)
    assert lock.acquire()
    try:
        result = world.run()
        assert result.skipped
        assert world.row(10) is None
    finally:
        lock.release()
    assert world.run().published == 2


def test_run_is_remembered(world):
    world.run()
    store = world.store()
    summary = json.loads(store.get_meta(publish.LAST_RUN))
    store.close()
    assert summary["at"] == "2026-06-05T12:10:00.000Z"
    assert (summary["published"], summary["no_audio"], summary["errors"]) == (2, 1, [])


# ---------------------------------------------------------------------------
# retention of the hour recordings
# ---------------------------------------------------------------------------


def test_old_recordings_are_deleted_from_the_raw_folder_only(world):
    cfg = world.cfg()
    inside = cfg.raw_dir / A
    shutil.copyfile(world.tones[A].path, inside)
    store = world.store()
    store.upsert_raw_file(A, str(inside), inside.stat().st_size, at(11, 58), at(12), NOW)
    store.close()
    outside = world.tones[B].path

    result = world.run(now=at(12) + timedelta(days=10))
    assert result.raw_deleted == 0
    assert inside.exists()

    result = world.run(now=at(12, 3) + timedelta(days=10))
    assert result.raw_deleted == 1
    assert not inside.exists()
    assert outside.exists()  # was only pointed at: the row goes, the file stays
    store = world.store()
    assert [row["name"] for row in store.raw_files()] == ["2026-06-05 14-00.2.mp3"]
    store.close()


def test_retention_also_runs_while_switched_off(world):
    result = world.run(now=at(12) + timedelta(days=30), enabled=False)
    assert result.ok
    store = world.store()
    assert store.raw_files() == []
    store.close()
    assert all(tone.path.exists() for tone in world.tones.values())


# ---------------------------------------------------------------------------
# an episode that is still running
# ---------------------------------------------------------------------------

# RUNNING (conftest): 11:58:30 - 12:05:00, across all three recordings and the hole


def complete_until(world, moment):
    world.complete_until(moment)


def replaced(world) -> list[str]:
    store = world.store()
    try:
        return [row["name"] for row in store.superseded()]
    finally:
        store.close()


def test_running_episode_is_published_as_far_as_the_recordings_go(world, short_step, ffmpeg):
    world.programme(RUNNING)
    complete_until(world, at(12))
    result = world.run(now=at(12, 1))
    assert (result.published, result.ok) == (1, True)
    row = world.row(20)
    assert row["state"] == publish.PUBLISHED
    assert (row["covered_utc"], row["ends_utc"]) == (
        "2026-06-05T12:00:00.000Z",
        "2026-06-05T12:05:00.000Z",
    )
    assert row["duration"] == pytest.approx(90.0, abs=0.15)
    # what is not there yet is not missing
    assert row["missing"] == pytest.approx(0.0, abs=0.1)
    samples = testdata.decode(world.cfg().public_dir / f"{row['token']}.mp3", ffmpeg)
    assert testdata.plays(samples, 60.0, at(11, 59, 30))


def test_running_episode_waits_until_enough_of_it_is_there(world, short_step):
    world.programme(RUNNING)
    complete_until(world, at(11, 58, 50))
    assert world.run(now=at(11, 59)).published == 0
    assert world.row(20) is None


def test_running_episode_grows_and_the_shorter_file_stays_a_while(world, short_step):
    world.programme(RUNNING)
    complete_until(world, at(12))
    world.run(now=at(12, 1))
    first = world.row(20)["token"]

    complete_until(world, at(12, 2, 30))
    result = world.run(now=at(12, 3))
    assert result.published == 1
    second = world.row(20)
    assert second["token"] != first
    assert second["duration"] == pytest.approx(240.0, abs=0.2)
    assert second["covered_utc"] == "2026-06-05T12:02:30.000Z"
    # both are online: somebody may be listening to the shorter one
    assert world.online() == sorted([f"{first}.mp3", f"{second['token']}.mp3"])
    assert replaced(world) == [f"{first}.mp3"]

    # the episode has ended and all of it is there
    complete_until(world, at(12, 9))
    result = world.run(now=at(12, 10))
    assert result.published == 1
    whole = world.row(20)
    assert whole["covered_utc"] == whole["ends_utc"]
    assert whole["duration"] == pytest.approx(330.0, abs=0.3)
    assert whole["missing"] == pytest.approx(60.0, abs=0.3)
    assert len(world.online()) == 3

    # nothing more to do, and the sweep leaves the replaced files alone
    result = world.run(now=at(12, 30))
    assert (result.published, result.swept) == (0, 0)
    assert len(world.online()) == 3

    # an hour after each was replaced it goes
    world.run(now=at(12, 3) + publish.SUPERSEDED_STAYS)
    assert world.online() == sorted([f"{second['token']}.mp3", f"{whole['token']}.mp3"])
    world.run(now=at(12, 10) + publish.SUPERSEDED_STAYS)
    assert world.online() == [f"{whole['token']}.mp3"]
    assert replaced(world) == []


def test_a_little_more_is_not_worth_a_new_cut(world, short_step):
    world.programme(RUNNING)
    complete_until(world, at(12))
    world.run(now=at(12, 1))
    token = world.row(20)["token"]
    complete_until(world, at(12, 0, 20))
    assert world.run(now=at(12, 1)).published == 0
    assert world.row(20)["token"] == token


def test_running_episode_without_audio_so_far_is_tried_again(world, short_step):
    # 12:02:35 - 12:05:00 begins in the hole
    world.programme({21: (1, at(12, 2, 35), at(12, 5))})
    complete_until(world, at(12, 3, 20))
    result = world.run(now=at(12, 3, 30))
    assert result.no_audio == 1
    assert world.row(21)["state"] == publish.NO_AUDIO
    complete_until(world, at(12, 9))
    assert world.run(now=at(12, 10)).published == 1
    row = world.row(21)
    assert row["state"] == publish.PUBLISHED
    assert row["duration"] == pytest.approx(90.0, abs=0.15)
    assert row["missing"] == pytest.approx(55.0, abs=0.2)


def test_taking_an_episode_down_takes_its_replaced_files_too(world, short_step):
    world.programme(RUNNING)
    complete_until(world, at(12))
    world.run(now=at(12, 1))
    complete_until(world, at(12, 2, 30))
    world.run(now=at(12, 3))
    assert len(world.online()) == 2
    result = world.run(now=at(12, 4), enabled=False)
    assert result.removed == 1
    assert world.online() == []
    assert replaced(world) == []


def test_excluding_a_show_takes_its_replaced_files_too(world, short_step):
    world.programme(RUNNING)
    complete_until(world, at(12))
    world.run(now=at(12, 1))
    complete_until(world, at(12, 2, 30))
    world.run(now=at(12, 3))
    world.run(now=at(12, 4), exclude_show_names=frozenset({"morning show"}))
    assert world.online() == []


def test_failed_longer_cut_leaves_the_shorter_one_online(world, short_step, monkeypatch):
    world.programme(RUNNING)
    complete_until(world, at(12))
    world.run(now=at(12, 1))
    token = world.row(20)["token"]

    real_cut = cutter.cut

    def failing_cut(pieces, target, ffmpeg, **more):
        raise cutter.CutError("disk full")

    monkeypatch.setattr(cutter, "cut", failing_cut)
    complete_until(world, at(12, 2, 30))
    result = world.run(now=at(12, 3))
    assert (result.failed, result.ok) == (1, False)
    row = world.row(20)
    assert (row["state"], row["token"], row["message"]) == (publish.PUBLISHED, token, "disk full")
    assert world.online() == [f"{token}.mp3"]

    # not at once again, but after the wait
    monkeypatch.setattr(cutter, "cut", real_cut)
    assert world.run(now=at(12, 4)).published == 0
    assert world.run(now=at(12, 8)).published == 1
    row = world.row(20)
    assert row["token"] != token
    assert row["message"] == ""
    assert row["covered_utc"] == "2026-06-05T12:02:30.000Z"


def test_replaced_file_that_cannot_be_deleted_is_emptied(world, short_step):
    if os.name != "nt":
        pytest.skip("an open file can be deleted elsewhere")
    world.programme(RUNNING)
    complete_until(world, at(12))
    world.run(now=at(12, 1))
    first = world.cfg().public_dir / f"{world.row(20)['token']}.mp3"
    complete_until(world, at(12, 2, 30))
    world.run(now=at(12, 3))
    late = at(12, 3) + publish.SUPERSEDED_STAYS
    with open(first, "rb"):  # somebody is still fetching it
        result = world.run(now=late)
        assert result.ok  # the listener is no error of a run
        assert held(result) == [first.name]
        assert first.stat().st_size == 0
    result = world.run(now=late)
    assert result.swept == 1
    assert not first.exists()
