"""
State: one SQLite file.

* ``raw_file``    - the recordings RASTAREWIND holds, with their studio
                    file times and, once measured, their place on the time axis
* ``show``, ``episode`` - the programme as RASTATIME last reported it
* ``upcoming``    - the episodes RASTATIME says are planned for the days
                    ahead; the whole list goes with every report.  A table
                    more is no new layout of the file: a program from before
                    does not look at it
* ``publication`` - what was done with an episode: published, expired, ...
* ``superseded``  - published files that a newer cut of their episode has
                    replaced and that stay online a little longer
* ``meta``        - single values (completeness mark, the day of the station,
                    last run), and the colours of the shows: one value, so
                    that the layout of the file stays what it is

Instants are stored as ISO 8601 text in UTC (see ``timeutil``).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .timeutil import from_iso, to_iso

SCHEMA_VERSION = 3

# -- keys of single values ---------------------------------------------------
#: every recording that ended before this instant has arrived
COMPLETE_UNTIL = "recordings_complete_until"
#: the calendar day of the station when RASTATIME last reported (YYYY-MM-DD) ...
STATION_DAY = "station_day"
#: ... and the midnight at which that day ends
STATION_DAY_ENDS = "station_day_ends"
STATION_NAME = "station_name"
STATION_TIMEZONE = "station_timezone"
#: when the last accepted data extract was made, and the window it covers
EXTRACT_GENERATED = "extract_generated"
WINDOW_START = "window_start"
LAST_RUN = "last_run"
#: the colour each show has in the calendar of the station: a JSON object,
#: id of the show -> six hex digits.  Kept here and not in ``show`` because a
#: column would be a new layout of the file; it moves there with the next one.
SHOW_COLOURS = "show_colours"
#: the picture each show has, by its name in the folder of the pictures (a
#: JSON object like the colours); the picture of the station; the covers of
#: the tracks the extract names (a JSON list)
SHOW_PICTURES = "show_pictures"
#: the type each show has at the studio (a JSON object like the colours:
#: id of the show -> its code and its name)
SHOW_TYPES = "show_types"
STATION_PICTURE = "station_picture"
TRACK_PICTURES = "track_pictures"
#: the logo the configuration names, called after its content like a
#: delivered picture; it comes before the picture of the station
STATION_LOGO = "station_logo"
#: what the symbols of the app were made from: the kind of the picture
#: ("icon" or "logo") and a mark of its content and the colour
APP_ICON = "app_icon"
#: a mark of the picture the symbol for the tab of a browser was made from;
#: with a "!" before it: of one that no symbol could be made from
TAB_ICON = "tab_icon"
#: the instant up to which RASTATIME has looked ahead in its calendar;
#: nothing where it says nothing about the days ahead
UPCOMING_END = "upcoming_end"

_COLOUR = re.compile(r"#?([0-9A-Fa-f]{6})$")


def colour_of(value) -> Optional[str]:
    """A colour as six lower-case hex digits; None for anything else."""
    if not isinstance(value, str):
        return None
    found = _COLOUR.match(value.strip())
    return found.group(1).lower() if found else None


_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_file (
    name         TEXT PRIMARY KEY,
    path         TEXT NOT NULL,
    bytes        INTEGER NOT NULL,
    created_utc  TEXT,
    modified_utc TEXT NOT NULL,
    duration     REAL,
    start_utc    TEXT,
    anchor       TEXT,
    note         TEXT NOT NULL DEFAULT '',
    added_utc    TEXT NOT NULL,
    sha256       TEXT
);
CREATE INDEX IF NOT EXISTS raw_file_modified ON raw_file (modified_utc);
CREATE TABLE IF NOT EXISTS show (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT,
    genre       TEXT,
    url         TEXT
);
CREATE TABLE IF NOT EXISTS episode (
    id          INTEGER PRIMARY KEY,
    show_id     INTEGER NOT NULL,
    starts_utc  TEXT NOT NULL,
    ends_utc    TEXT NOT NULL,
    description TEXT,
    repeat      INTEGER NOT NULL DEFAULT 0,
    present     INTEGER NOT NULL DEFAULT 1,
    local_day   TEXT,
    utc_offset  INTEGER
);
CREATE INDEX IF NOT EXISTS episode_starts ON episode (starts_utc);
CREATE INDEX IF NOT EXISTS episode_ends ON episode (ends_utc);
CREATE TABLE IF NOT EXISTS publication (
    episode_id    INTEGER PRIMARY KEY,
    state         TEXT NOT NULL,
    token         TEXT,
    ext           TEXT,
    starts_utc    TEXT NOT NULL,
    ends_utc      TEXT NOT NULL,
    duration      REAL,
    bytes         INTEGER,
    missing       REAL,
    timeline      TEXT,
    published_utc TEXT,
    expires_utc   TEXT,
    removed_utc   TEXT,
    attempts      INTEGER NOT NULL DEFAULT 0,
    message       TEXT NOT NULL DEFAULT '',
    updated_utc   TEXT NOT NULL,
    covered_utc   TEXT,
    tried_utc     TEXT
);
CREATE TABLE IF NOT EXISTS superseded (
    name       TEXT PRIMARY KEY,
    episode_id INTEGER NOT NULL,
    remove_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS upcoming (
    id          INTEGER PRIMARY KEY,
    show_id     INTEGER NOT NULL,
    starts_utc  TEXT NOT NULL,
    ends_utc    TEXT NOT NULL,
    description TEXT,
    local_day   TEXT,
    utc_offset  INTEGER
);
"""

#: a recording is at most an hour long, plus the two minutes the recorder
#: may run past the top of the hour, plus slack
MAX_RECORDING_SECONDS = 3600 + 120 + 180


class StoreError(Exception):
    """The state file cannot be used."""


class Store:
    def __init__(self, path: Path | str) -> None:
        self.db = sqlite3.connect(str(path), timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(_SCHEMA)
        found = self.get_meta("schema_version")
        if found is None:
            self.set_meta("schema_version", str(SCHEMA_VERSION))
        elif found != str(SCHEMA_VERSION):
            self.db.close()
            raise StoreError(
                f"{path}: state file has layout {found}, this program knows {SCHEMA_VERSION}"
            )
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    # -- single values -------------------------------------------------------

    def get_meta(self, key: str) -> Optional[str]:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set_meta(self, key: str, value: Optional[str]) -> None:
        if value is None:
            self.db.execute("DELETE FROM meta WHERE key = ?", (key,))
        else:
            self.db.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
        self.db.commit()

    def get_instant(self, key: str) -> Optional[datetime]:
        value = self.get_meta(key)
        return from_iso(value) if value else None

    def set_instant(self, key: str, moment: Optional[datetime]) -> None:
        self.set_meta(key, to_iso(moment) if moment else None)

    # -- recordings ----------------------------------------------------------

    def upsert_raw_file(
        self,
        name: str,
        path: str,
        size: int,
        created: Optional[datetime],
        modified: datetime,
        now: datetime,
        sha256: Optional[str] = None,
    ) -> None:
        """
        Note a recording.  When its size, times or checksum differ from what
        is stored, the measured duration is dropped and measured again.
        """
        created_text = to_iso(created) if created else None
        modified_text = to_iso(modified)
        row = self.db.execute("SELECT * FROM raw_file WHERE name = ?", (name,)).fetchone()
        if row is None:
            self.db.execute(
                "INSERT INTO raw_file (name, path, bytes, created_utc, modified_utc, added_utc, "
                "sha256) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, path, size, created_text, modified_text, to_iso(now), sha256),
            )
        elif (row["bytes"], row["created_utc"], row["modified_utc"], row["sha256"]) != (
            size,
            created_text,
            modified_text,
            sha256,
        ):
            self.db.execute(
                "UPDATE raw_file SET path = ?, bytes = ?, created_utc = ?, modified_utc = ?, "
                "sha256 = ?, duration = NULL, start_utc = NULL, anchor = NULL, note = '' "
                "WHERE name = ?",
                (path, size, created_text, modified_text, sha256, name),
            )
        elif row["path"] != path:
            self.db.execute("UPDATE raw_file SET path = ? WHERE name = ?", (path, name))
        self.db.commit()

    def set_raw_span(
        self, name: str, duration: float, start: Optional[datetime], anchor: str, note: str
    ) -> None:
        self.db.execute(
            "UPDATE raw_file SET duration = ?, start_utc = ?, anchor = ?, note = ? WHERE name = ?",
            (duration, to_iso(start) if start else None, anchor, note, name),
        )
        self.db.commit()

    def raw_files_near(self, starts: datetime, ends: datetime) -> list[sqlite3.Row]:
        """
        The recordings that can hold audio of ``starts`` .. ``ends``: closed
        after the episode began and not much later than a recording can be
        long after it ended.  Generous on purpose; the cut plan decides.
        """
        low = to_iso(starts - timedelta(seconds=60))
        high = to_iso(ends + timedelta(seconds=MAX_RECORDING_SECONDS))
        return self.db.execute(
            "SELECT * FROM raw_file WHERE modified_utc >= ? AND modified_utc <= ? "
            "ORDER BY modified_utc, name",
            (low, high),
        ).fetchall()

    def raw_file(self, name: str) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM raw_file WHERE name = ?", (name,)).fetchone()

    def raw_files(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM raw_file ORDER BY modified_utc, name").fetchall()

    def raw_files_older_than(self, moment: datetime) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM raw_file WHERE modified_utc < ? ORDER BY modified_utc",
            (to_iso(moment),),
        ).fetchall()

    def delete_raw_file(self, name: str) -> None:
        self.db.execute("DELETE FROM raw_file WHERE name = ?", (name,))
        self.db.commit()

    # -- programme -----------------------------------------------------------

    def apply_programme(
        self,
        shows: Iterable[dict],
        episodes: Iterable[dict],
        window_from: datetime,
        window_to: datetime,
    ) -> None:
        """
        Take over the programme as RASTATIME reports it.  Inside the window
        the report is complete: an episode known from before that lies in the
        window and is not in the report has been removed there, and is marked
        as no longer present.

        An episode may carry ``local_day``, the calendar day of the station
        on which it began (YYYY-MM-DD), and ``utc_offset``, the minutes the
        clock of the station was ahead of UTC at that moment.

        A show may carry ``colour``, six hex digits; a show that is reported
        without one, or with something else, has none from then on.  The
        same goes for ``image``, the name of its picture, and for ``type``,
        the type it has at the studio (its code and its name).
        """
        colours = {str(key): value for key, value in self.show_colours().items()}
        pictures = {str(key): value for key, value in self.show_pictures().items()}
        kinds = {str(key): list(value) for key, value in self.show_types().items()}
        for show in shows:
            if show.get("type"):
                kinds[str(int(show["id"]))] = [str(word) for word in show["type"]][:2]
            else:
                kinds.pop(str(int(show["id"])), None)
            colour = colour_of(show.get("colour"))
            if colour:
                colours[str(int(show["id"]))] = colour
            else:
                colours.pop(str(int(show["id"])), None)
            if show.get("image"):
                pictures[str(int(show["id"]))] = str(show["image"])
            else:
                pictures.pop(str(int(show["id"])), None)
            self.db.execute(
                "INSERT INTO show (id, name, description, genre, url) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET name = excluded.name, "
                "description = excluded.description, genre = excluded.genre, url = excluded.url",
                (
                    int(show["id"]),
                    str(show["name"]),
                    show.get("description"),
                    show.get("genre"),
                    show.get("url"),
                ),
            )
        # with the rest, in one piece: no commit before the episodes are in
        self.db.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (SHOW_COLOURS, json.dumps(colours, sort_keys=True)),
        )
        self.db.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (SHOW_PICTURES, json.dumps(pictures, sort_keys=True)),
        )
        self.db.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (SHOW_TYPES, json.dumps(kinds, sort_keys=True)),
        )
        # everything in the window counts as gone until the report names it
        self.db.execute(
            "UPDATE episode SET present = 0 WHERE ends_utc > ? AND starts_utc < ?",
            (to_iso(window_from), to_iso(window_to)),
        )
        for episode in episodes:
            self.db.execute(
                "INSERT INTO episode (id, show_id, starts_utc, ends_utc, description, repeat, "
                "local_day, utc_offset, present) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1) "
                "ON CONFLICT (id) DO UPDATE SET show_id = excluded.show_id, "
                "starts_utc = excluded.starts_utc, ends_utc = excluded.ends_utc, "
                "description = excluded.description, repeat = excluded.repeat, "
                "local_day = excluded.local_day, utc_offset = excluded.utc_offset, present = 1",
                (
                    int(episode["id"]),
                    int(episode["show_id"]),
                    to_iso(from_iso(episode["starts_utc"])),
                    to_iso(from_iso(episode["ends_utc"])),
                    episode.get("description"),
                    1 if episode.get("repeat") else 0,
                    episode.get("local_day"),
                    episode.get("utc_offset"),
                ),
            )
        self.db.commit()

    def set_upcoming(self, episodes: Iterable[dict], end: Optional[datetime]) -> None:
        """
        What is planned for the days ahead, as the report in use says it:
        the list of the report before goes as a whole.  ``end`` is the
        instant up to which the studio has looked; None when it says
        nothing about the days ahead - then nothing is kept.
        """
        self.db.execute("DELETE FROM upcoming")
        for episode in episodes if end is not None else ():
            self.db.execute(
                "INSERT OR REPLACE INTO upcoming (id, show_id, starts_utc, ends_utc, "
                "description, local_day, utc_offset) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    int(episode["id"]),
                    int(episode["show_id"]),
                    to_iso(from_iso(episode["starts_utc"])),
                    to_iso(from_iso(episode["ends_utc"])),
                    episode.get("description"),
                    episode.get("local_day"),
                    episode.get("utc_offset"),
                ),
            )
        # in one piece with the list
        if end is None:
            self.db.execute("DELETE FROM meta WHERE key = ?", (UPCOMING_END,))
        else:
            self.db.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (UPCOMING_END, to_iso(end)),
            )
        self.db.commit()

    def upcoming_rows(self, after: datetime) -> list[sqlite3.Row]:
        """
        The planned episodes that begin after ``after``, the soonest first,
        each with its show.  An episode that the programme knows as begun
        is not among them, whatever the list says.
        """
        return self.db.execute(
            "SELECT u.id, u.show_id, u.starts_utc, u.ends_utc, u.description, u.local_day, "
            "u.utc_offset, s.name AS show_name, s.description AS show_description, "
            "s.genre AS show_genre, s.url AS show_url "
            "FROM upcoming u JOIN show s ON s.id = u.show_id "
            "WHERE u.starts_utc > ? AND u.id NOT IN (SELECT id FROM episode WHERE present = 1) "
            "ORDER BY u.starts_utc, u.id",
            (to_iso(after),),
        ).fetchall()

    def prune(self, before: datetime) -> None:
        """Drop the rows of episodes that ended before ``before`` and are not online."""
        text = to_iso(before)
        self.db.execute(
            "DELETE FROM publication WHERE ends_utc < ? AND state != 'published'", (text,)
        )
        self.db.execute(
            "DELETE FROM episode WHERE ends_utc < ? "
            "AND id NOT IN (SELECT episode_id FROM publication)",
            (text,),
        )
        self.db.commit()

    def show(self, show_id: int) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM show WHERE id = ?", (show_id,)).fetchone()

    def show_colours(self) -> dict[int, str]:
        """The colour of every show that has one, as six lower-case hex digits."""
        try:
            stored = json.loads(self.get_meta(SHOW_COLOURS) or "{}")
        except ValueError:
            return {}
        colours = {}
        if isinstance(stored, dict):
            for key, value in stored.items():
                colour = colour_of(value)
                try:
                    show_id = int(key)
                except ValueError:
                    continue
                if colour:
                    colours[show_id] = colour
        return colours

    def show_types(self) -> dict[int, tuple[str, str]]:
        """The type of every show that has one at the studio: its code and its name."""
        try:
            stored = json.loads(self.get_meta(SHOW_TYPES) or "{}")
        except ValueError:
            return {}
        kinds = {}
        if isinstance(stored, dict):
            for key, value in stored.items():
                try:
                    show_id = int(key)
                except ValueError:
                    continue
                if (
                    isinstance(value, list)
                    and len(value) == 2
                    and all(isinstance(word, str) for word in value)
                    and any(value)
                ):
                    kinds[show_id] = (value[0], value[1])
        return kinds

    def show_pictures(self) -> dict[int, str]:
        """The name of the picture of every show that has one."""
        try:
            stored = json.loads(self.get_meta(SHOW_PICTURES) or "{}")
        except ValueError:
            return {}
        pictures = {}
        if isinstance(stored, dict):
            for key, value in stored.items():
                try:
                    show_id = int(key)
                except ValueError:
                    continue
                if isinstance(value, str) and value:
                    pictures[show_id] = value
        return pictures

    def track_pictures(self) -> set[str]:
        """The covers of tracks the extract in use names."""
        try:
            stored = json.loads(self.get_meta(TRACK_PICTURES) or "[]")
        except ValueError:
            return set()
        if not isinstance(stored, list):
            return set()
        return {value for value in stored if isinstance(value, str)}

    def episode(self, episode_id: int) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM episode WHERE id = ?", (episode_id,)).fetchone()

    def count_episodes(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM episode WHERE present = 1").fetchone()[0]

    def episodes_begun(self, after: datetime, before: datetime) -> list[sqlite3.Row]:
        """Present episodes that began after ``after`` and before ``before`` - ended
        or still running -, newest first."""
        return self.db.execute(
            "SELECT e.*, s.name AS show_name FROM episode e LEFT JOIN show s ON s.id = e.show_id "
            "WHERE e.present = 1 AND e.starts_utc > ? AND e.starts_utc < ? "
            "ORDER BY e.starts_utc DESC, e.id DESC",
            (to_iso(after), to_iso(before)),
        ).fetchall()

    def programme_rows(self, after: datetime, before: datetime) -> list[sqlite3.Row]:
        """
        Present episodes that began after ``after`` and before ``before``,
        oldest first, each with its show and with what was done with it
        (the publication columns are NULL when nothing was done yet).
        """
        return self.db.execute(
            "SELECT e.id, e.show_id, e.starts_utc, e.ends_utc, e.description, e.local_day, "
            "e.utc_offset, s.name AS show_name, s.description AS show_description, "
            "s.genre AS show_genre, s.url AS show_url, p.state, p.token, p.ext, p.duration, "
            "p.bytes, p.missing, p.timeline, p.covered_utc, p.tried_utc, p.attempts, "
            "p.starts_utc AS cut_starts_utc, p.ends_utc AS cut_ends_utc "
            "FROM episode e LEFT JOIN show s ON s.id = e.show_id "
            "LEFT JOIN publication p ON p.episode_id = e.id "
            "WHERE e.present = 1 AND e.starts_utc > ? AND e.starts_utc < ? "
            "ORDER BY e.starts_utc, e.id",
            (to_iso(after), to_iso(before)),
        ).fetchall()

    # -- publications --------------------------------------------------------

    def publication(self, episode_id: int) -> Optional[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM publication WHERE episode_id = ?", (episode_id,)
        ).fetchone()

    def publications(self, state: Optional[str] = None) -> list[sqlite3.Row]:
        if state is None:
            return self.db.execute("SELECT * FROM publication ORDER BY episode_id").fetchall()
        return self.db.execute(
            "SELECT * FROM publication WHERE state = ? ORDER BY episode_id", (state,)
        ).fetchall()

    def publications_over(self, starts: datetime, ends: datetime) -> list[sqlite3.Row]:
        """The rows of episodes that share time with ``starts`` .. ``ends``."""
        return self.db.execute(
            "SELECT * FROM publication WHERE starts_utc < ? AND ends_utc > ? ORDER BY episode_id",
            (to_iso(ends), to_iso(starts)),
        ).fetchall()

    def save_publication(self, episode_id: int, **values) -> None:
        """Insert or replace the publication row of an episode."""
        columns = ["episode_id", *values]
        marks = ",".join("?" * len(columns))
        self.db.execute(
            f"INSERT OR REPLACE INTO publication ({', '.join(columns)}) VALUES ({marks})",
            (episode_id, *values.values()),
        )
        self.db.commit()

    def update_publication(self, episode_id: int, **values) -> None:
        assignments = ", ".join(f"{column} = ?" for column in values)
        self.db.execute(
            f"UPDATE publication SET {assignments} WHERE episode_id = ?",
            (*values.values(), episode_id),
        )
        self.db.commit()

    def delete_publication(self, episode_id: int) -> None:
        self.db.execute("DELETE FROM publication WHERE episode_id = ?", (episode_id,))
        self.db.commit()

    def replace_publication(
        self, episode_id: int, old_name: str, remove_at: datetime, **values
    ) -> None:
        """
        A newer cut takes the place of the published file ``old_name``, which
        stays online until ``remove_at``.  Both in one step: there is no
        moment at which a file is online that nothing stands for.
        """
        columns = ["episode_id", *values]
        marks = ",".join("?" * len(columns))
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO superseded (name, episode_id, remove_utc) VALUES (?, ?, ?)",
                (old_name, episode_id, to_iso(remove_at)),
            )
            self.db.execute(
                f"INSERT OR REPLACE INTO publication ({', '.join(columns)}) VALUES ({marks})",
                (episode_id, *values.values()),
            )

    def published_files(self) -> list[sqlite3.Row]:
        """
        Every file name that stands for an episode - the published file and
        the replaced ones that are still online -, with the episode, its show
        and the length and size of the published file.
        """
        columns = (
            "e.id AS episode_id, e.show_id, s.name AS show_name, e.starts_utc, e.ends_utc, "
            "e.local_day, e.utc_offset, p.duration, p.bytes"
        )
        return self.db.execute(
            f"SELECT p.token || '.' || p.ext AS name, {columns} FROM publication p "
            "JOIN episode e ON e.id = p.episode_id LEFT JOIN show s ON s.id = e.show_id "
            "WHERE p.token IS NOT NULL AND p.ext IS NOT NULL "
            f"UNION ALL SELECT u.name AS name, {columns} FROM superseded u "
            "JOIN episode e ON e.id = u.episode_id LEFT JOIN show s ON s.id = e.show_id "
            "LEFT JOIN publication p ON p.episode_id = e.id "
            "ORDER BY name"
        ).fetchall()

    # -- replaced files that are still online ---------------------------------

    def superseded(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM superseded ORDER BY name").fetchall()

    def delete_superseded(self, name: str) -> None:
        self.db.execute("DELETE FROM superseded WHERE name = ?", (name,))
        self.db.commit()
