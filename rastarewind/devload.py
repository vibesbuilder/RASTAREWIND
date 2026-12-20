"""
Development input.

Until the receiver for the RASTATIME export exists, this fills the state
from what is at hand: a folder of hour recordings (read where they lie, with
the file times of this disk) and a JSON file with the programme.

Not for production: file times on this machine are only the studio's times
when the recordings were written here.  A copied file has a new creation
time; the cut then counts back from the modification time (see
``recordings.resolve_start``).

Programme file::

    {
      "window":   {"from_utc": "2026-06-05T00:00:00Z", "to_utc": "2026-06-06T00:00:00Z"},
      "shows":    [{"id": 1, "name": "Morning Show", "colour": "c2410c"}],
      "episodes": [{"id": 10, "show_id": 1,
                    "starts_utc": "2026-06-05T06:00:00Z", "ends_utc": "2026-06-05T08:00:00Z"}]
    }

Inside the window the list of episodes is complete: an episode known from an
earlier load that lies in the window and is missing now counts as removed.
``colour`` is the one the show has in the calendar of the station (six hex
digits); it may be left out.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Optional

from .recordings import parse_audio_name
from .store import Store
from .timeutil import from_iso

#: a recording changed less than this many seconds ago may still be written
SETTLE_SECONDS = 60


class LoadError(Exception):
    """The input is not what the loader expects."""


def file_times(path: Path) -> tuple[Optional[datetime], datetime]:
    """Creation time (None where the platform has none) and modification time of a file."""
    st = os.stat(path)
    birth = getattr(st, "st_birthtime_ns", None)
    if birth is None and os.name == "nt":
        # before Python 3.12 the creation time on Windows is st_ctime
        birth = st.st_ctime_ns
    created = datetime.fromtimestamp(birth / 1_000_000_000, UTC) if birth is not None else None
    return created, datetime.fromtimestamp(st.st_mtime_ns / 1_000_000_000, UTC)


def load_recordings(store: Store, folder: Path, now: datetime) -> tuple[int, int]:
    """
    Note every hour recording below ``folder``.  Returns (noted, left out
    because it may still be written).
    """
    folder = Path(folder)
    if not folder.is_dir():
        raise LoadError(f"not a folder: {folder}")
    noted = skipped = 0
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or parse_audio_name(path.name) is None:
            continue
        created, modified = file_times(path)
        if (now - modified).total_seconds() < SETTLE_SECONDS:
            skipped += 1
            continue
        store.upsert_raw_file(
            path.name, str(path.resolve()), path.stat().st_size, created, modified, now
        )
        noted += 1
    return noted, skipped


def load_programme(store: Store, path: Path) -> tuple[int, int]:
    """Take over shows and episodes from a programme file.  Returns their numbers."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LoadError(f"cannot read {path}: {exc}") from exc
    try:
        window_from = from_iso(data["window"]["from_utc"])
        window_to = from_iso(data["window"]["to_utc"])
        shows = list(data["shows"])
        episodes = list(data["episodes"])
        for show in shows:
            int(show["id"])
            str(show["name"])
        for episode in episodes:
            int(episode["id"])
            int(episode["show_id"])
            from_iso(episode["starts_utc"])
            from_iso(episode["ends_utc"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LoadError(f"{path}: not a programme file ({exc!r})") from exc
    if window_to <= window_from:
        raise LoadError(f"{path}: the window ends before it begins")
    store.apply_programme(shows, episodes, window_from, window_to)
    return len(shows), len(episodes)
