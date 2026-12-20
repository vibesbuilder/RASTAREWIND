"""
Fixtures.

``tones`` makes three short recordings once per test session.  They stand for
hour recordings around 12:00 UTC on the test day - short, so that the tests
are fast, but placed in time like real ones:

* ``13-00``    11:58:00 - 12:00:00   the end of an hour
* ``14-00``    12:00:00 - 12:02:30   the next hour, cut short by a restart
* ``14-00.2``  12:03:30 - 12:05:00   the continuation after the restart

Between the second and the third lies a hole of 60 seconds.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pytest
from helpers import at

from rastarewind import publish, store, testdata
from rastarewind.config import Config
from rastarewind.store import Store


@dataclass(frozen=True)
class Tone:
    name: str
    path: Path
    start: datetime
    seconds: float

    @property
    def end(self) -> datetime:
        return self.start + timedelta(seconds=self.seconds)


@pytest.fixture(scope="session")
def ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if not found:
        pytest.skip("ffmpeg not found")
    return found


@pytest.fixture(scope="session")
def ffprobe() -> str:
    found = shutil.which("ffprobe")
    if not found:
        pytest.skip("ffprobe not found")
    return found


@pytest.fixture(scope="session")
def tones(tmp_path_factory, ffmpeg) -> dict[str, Tone]:
    folder = tmp_path_factory.mktemp("tones")
    made = {}
    for name, start, seconds in (
        ("2026-06-05 13-00.mp3", at(11, 58), 120.0),
        ("2026-06-05 14-00.mp3", at(12, 0), 150.0),
        ("2026-06-05 14-00.2.mp3", at(12, 3, 30), 90.0),
    ):
        path = folder / name
        testdata.make_recording(path, start, seconds, ffmpeg)
        made[name] = Tone(name, path, start, seconds)
    return made


A, B, C = "2026-06-05 13-00.mp3", "2026-06-05 14-00.mp3", "2026-06-05 14-00.2.mp3"

SHOWS = [{"id": 1, "name": "Morning Show"}, {"id": 2, "name": "Example Magazine"}]
#: 10 lies across two recordings, 11 across the hole, 12 where nothing was recorded
EPISODES = {
    10: (1, at(11, 59), at(12, 1)),
    11: (2, at(12, 2), at(12, 4, 30)),
    12: (1, at(12, 6), at(12, 8)),
}
NOW = at(12, 10)
#: an episode still running at 12:01 - across all three recordings and the hole
RUNNING = {20: (1, at(11, 58, 30), at(12, 5))}


def episode_rows(episodes: dict, local_day: Optional[str] = None) -> list[dict]:
    return [
        {
            "id": episode_id,
            "show_id": show_id,
            "starts_utc": starts.isoformat(),
            "ends_utc": ends.isoformat(),
            "local_day": local_day,
        }
        for episode_id, (show_id, starts, ends) in episodes.items()
    ]


class World:
    """A data folder with the three recordings and a small programme in its state."""

    def __init__(self, folder: Path, tones: dict[str, Tone]) -> None:
        self.data = folder / "data"
        self.tones = tones
        self.settings = {"enabled": True, "min_audio_seconds": 10.0}
        cfg = self.cfg()
        publish.ensure_folders(cfg)
        store = Store(cfg.db_path)
        for tone in tones.values():
            store.upsert_raw_file(
                tone.name, str(tone.path), tone.path.stat().st_size, tone.start, tone.end, NOW
            )
        store.set_instant(publish.COMPLETE_UNTIL, at(12, 9))
        store.close()
        self.programme(EPISODES)

    def cfg(self, **changes) -> Config:
        return Config(data_dir=self.data, **{**self.settings, **changes})

    def store(self) -> Store:
        return Store(self.cfg().db_path)

    def programme(
        self, episodes: dict, shows: list[dict] = SHOWS, local_day: Optional[str] = None
    ) -> None:
        opened = self.store()
        opened.apply_programme(shows, episode_rows(episodes, local_day), at(11), at(13))
        opened.close()

    def station(self, day: str, day_ends: datetime) -> None:
        """The day of the station as RASTATIME reported it, and the midnight that ends it."""
        opened = self.store()
        opened.set_meta(store.STATION_DAY, day)
        opened.set_instant(store.STATION_DAY_ENDS, day_ends)
        opened.close()

    def complete_until(self, moment: datetime) -> None:
        """All recordings up to ``moment`` have arrived."""
        opened = self.store()
        opened.set_instant(publish.COMPLETE_UNTIL, moment)
        opened.close()

    def run(self, now: datetime = NOW, **changes) -> publish.RunResult:
        return publish.run_once(self.cfg(**changes), now)

    def row(self, episode_id: int):
        store = self.store()
        try:
            return store.publication(episode_id)
        finally:
            store.close()

    def online(self) -> list[str]:
        """Names of the published files."""
        folder = self.cfg().public_dir
        return sorted(p.name for p in folder.iterdir() if publish.TOKEN_FILE.match(p.name))


@pytest.fixture
def world(tmp_path, tones) -> World:
    return World(tmp_path, tones)


@pytest.fixture
def short_step(monkeypatch):
    """The recordings of the tests are minutes long, not hours."""
    monkeypatch.setattr(publish, "PARTIAL_STEP", timedelta(seconds=30))
