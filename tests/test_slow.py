"""
Real lengths: two hours of generated recordings, cut like a day at the studio.

Takes a minute or two (the audio has to be made first), so it only runs when
asked for::

    pytest -m slow
"""

from __future__ import annotations

import json
import os
from datetime import timedelta, timezone

import pytest
from helpers import at, position_of

from rastarewind import devload, publish, testdata
from rastarewind.config import Config
from rastarewind.store import Store

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(os.name != "nt", reason="creation time can only be set on Windows"),
]


def test_two_hours_with_a_restart(tmp_path, ffmpeg):
    top = at(14)  # recordings 12:00-13:00 and 13:00-14:00, the second one broken
    programme = testdata.build_demo(tmp_path / "demo", ffmpeg, 2, top + timedelta(minutes=5))
    cfg = Config(data_dir=tmp_path / "data", enabled=True)
    publish.ensure_folders(cfg)
    now = top + timedelta(minutes=5)
    store = Store(cfg.db_path)
    assert devload.load_recordings(store, tmp_path / "demo" / "recordings", now) == (3, 0)
    assert devload.load_programme(store, programme) == (3, 3)
    store.set_instant(publish.COMPLETE_UNTIL, top)
    store.close()

    result = publish.run_once(cfg, now)
    assert result.ok
    assert result.published == 3

    store = Store(cfg.db_path)
    rows = {row["episode_id"]: row for row in store.publications()}
    spans = {row["name"]: row for row in store.raw_files()}
    store.close()
    assert all(row["anchor"] == "created" and row["note"] == "" for row in spans.values())

    # 12:00 - 12:30, inside the first hour
    assert rows[1001]["duration"] == pytest.approx(1800.0, abs=0.15)
    assert rows[1001]["missing"] == pytest.approx(0.0, abs=0.1)
    # 13:30 - 14:00, inside the continuation after the restart
    assert rows[1003]["duration"] == pytest.approx(1800.0, abs=0.15)

    # 12:30 - 13:30: across the hour, and across the restart at 13:20:00 - 13:21:30
    row = rows[1002]
    starts = at(12, 30)
    assert row["duration"] == pytest.approx(3510.0, abs=0.2)
    assert row["missing"] == pytest.approx(90.0, abs=0.2)
    timeline = json.loads(row["timeline"])
    assert [entry["t"] for entry in timeline] == [0.0, 1800.0, 3090.0]

    samples = testdata.decode(cfg.public_dir / f"{row['token']}.mp3", ffmpeg)
    for moment in (
        at(12, 30, 1),
        at(12, 59, 58),  # the last seconds of the first hour file
        at(13, 0, 1),  # the first seconds of the next one
        at(13, 19, 57),  # before the restart
        at(13, 21, 31),  # after it
        at(13, 29, 57),
    ):
        position = position_of(timeline, starts, moment)
        assert testdata.plays(samples, position, moment), moment
    assert position_of(timeline, starts, at(13, 20, 30)) is None


@pytest.mark.parametrize("minutes", [15, 10])
def test_two_hours_delivered_in_pieces(tmp_path, ffmpeg, minutes):
    """The same two hours, through the inbox, in pieces shorter than an hour."""
    top = at(14)
    now = top + timedelta(minutes=5)
    cfg = Config(data_dir=tmp_path / "data", enabled=True)
    publish.ensure_folders(cfg)
    cfg.inbox_dir.mkdir()
    zone = timezone(timedelta(hours=2))
    # every piece one file, and one more where the recorder restarted inside
    # a piece (with ten minutes the restart falls on a boundary)
    parts = 120 // minutes + (1 if minutes == 15 else 0)
    assert testdata.export_demo(cfg.inbox_dir, ffmpeg, 2, now, zone, minutes=minutes) == parts

    result = publish.run_once(cfg, now)
    assert result.ok
    assert (result.received, result.rejected, result.inbox_waiting) == (parts, 0, 0)
    assert result.published == 3

    store = Store(cfg.db_path)
    rows = {row["episode_id"]: row for row in store.publications()}
    names = sorted(row["name"] for row in store.raw_files())
    store.close()
    assert names[1] == f"2026-06-05 14-{minutes:02d}.mp3"

    assert rows[1001]["duration"] == pytest.approx(1800.0, abs=0.15)
    assert rows[1001]["missing"] == pytest.approx(0.0, abs=0.1)
    assert rows[1003]["duration"] == pytest.approx(1800.0, abs=0.15)

    # 12:30 - 13:30: across the joins of the pieces and across the restart
    row = rows[1002]
    starts = at(12, 30)
    assert row["duration"] == pytest.approx(3510.0, abs=0.3)
    assert row["missing"] == pytest.approx(90.0, abs=0.3)
    timeline = json.loads(row["timeline"])
    step = minutes * 60.0
    joins = [number * step for number in range(int(3600 / step)) if number * step != 3000.0]
    # every piece begins on the clock, but for the one after the restart
    assert [entry["t"] for entry in timeline] == sorted([*joins, 3090.0])

    samples = testdata.decode(cfg.public_dir / f"{row['token']}.mp3", ffmpeg)
    moments = [at(12, 30, 1), at(13, 19, 57), at(13, 21, 31), at(13, 29, 57)]
    for join in joins[1:]:
        moments += [
            starts + timedelta(seconds=join - 2),  # the last seconds of a piece
            starts + timedelta(seconds=join + 1),  # the first of the next
        ]
    for moment in moments:
        position = position_of(timeline, starts, moment)
        assert testdata.plays(samples, position, moment), moment
    assert position_of(timeline, starts, at(13, 20, 30)) is None
