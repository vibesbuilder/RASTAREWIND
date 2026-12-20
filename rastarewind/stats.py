"""
Counting: who listened to what, read from the access log of the web server.

The player counts nothing.  What a web server writes down anyway - one line
per request - is read by every run from where the last one stopped, and
added up.  Only sums are kept:

* A **play** is what one device fetches of one episode, with no pause longer
  than half an hour, once it amounts to half a minute of audio.  A device is
  the address as the log has it (cut short, if the station set its web
  server up that way) together with what the browser calls itself.
* The **seconds** of a play are the audio that was sent: the bytes, at the
  bit rate of the file, and never more than the episode is long.  That is an
  upper bound of what was heard - a browser fetches ahead of what it plays,
  and some fetch a whole episode at once.
* The web server writes a request down when it has ended.  A play begins
  when its first request began, and one that is still being sent is not in
  the sums yet.
* **Listeners** of a day are the devices with a play, **visitors** those
  that fetched the list of the programme - which the script of the player
  does, and a program that only knocks does not.
* Requests of programs that say what they are (search engines, monitors,
  command line tools) are left out.  One that pretends to be a browser is
  counted.

What leads back to a device is kept for two days at most, and only as a
value that cannot be turned back into an address; after that a day is a
number.  The sums lie in a file of their own (``stats.sqlite``), so the state
file stays as it is, and deleting the sums costs nothing but the sums.

A file name is random and gone when its episode expires.  So a request is
matched to its episode while the episode is online; a log read later than
that counts nothing for it.

The log is the JSON access log of Caddy.  A log that was rolled over since
the last run is read to its end first, compressed or not.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import re
import secrets
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from . import export
from .config import Config
from .store import Store
from .timeutil import as_utc, from_iso, to_iso

logger = logging.getLogger("rastarewind")

SCHEMA_VERSION = 1
#: a pause longer than this ends a play
PLAY_GAP = timedelta(minutes=30)
#: less audio than this is a look, not a play
MIN_PLAY_SECONDS = 30.0
#: what leads back to a device is kept for the day itself and this many more
DEVICE_DAYS = 1
#: the list of the programme, as the player fetches it
PROGRAMME = "/programme.json"
#: at most this much of a first line tells one log file from another
HEAD_BYTES = 4096
#: the file the studio may fetch
STUDIO_FORMAT = "rastarewind-stats"
STUDIO_VERSION = 1

#: programs that say what they are
_BOT = re.compile(
    r"bot\b|bot/|crawl|spider|slurp|scan|curl|wget|python|go-http|java/|okhttp|libwww|"
    r"httpclient|headless|monitor|uptime|check|feed|preview|facebookexternalhit|whatsapp|"
    r"telegram|lighthouse|phantom|selenium|playwright|puppeteer",
    re.IGNORECASE,
)
_MOBILE = re.compile(r"Mobile|Android|iPhone|iPad|iPod", re.IGNORECASE)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- what an episode was, kept with the sums: the state file forgets it
CREATE TABLE IF NOT EXISTS episode (
    id         INTEGER PRIMARY KEY,
    show_id    INTEGER NOT NULL,
    show_name  TEXT NOT NULL,
    starts_utc TEXT NOT NULL,
    ends_utc   TEXT NOT NULL,
    local_day  TEXT NOT NULL
);
-- plays that may still go on; a row is gone half an hour after its last request
CREATE TABLE IF NOT EXISTS open_play (
    key        TEXT PRIMARY KEY,
    episode_id INTEGER NOT NULL,
    day        TEXT NOT NULL,
    hour       INTEGER NOT NULL,
    mobile     INTEGER NOT NULL,
    last_ts    REAL NOT NULL,
    bytes      INTEGER NOT NULL,
    seconds    REAL NOT NULL,
    counted    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS play_day (
    day        TEXT NOT NULL,
    episode_id INTEGER NOT NULL,
    plays      INTEGER NOT NULL DEFAULT 0,
    seconds    REAL NOT NULL DEFAULT 0,
    mobile     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, episode_id)
);
CREATE TABLE IF NOT EXISTS hour_day (
    day   TEXT NOT NULL,
    hour  INTEGER NOT NULL,
    plays INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, hour)
);
-- the devices of a day ('v' visited, 'l' listened), until the day is a number
CREATE TABLE IF NOT EXISTS device_day (
    day    TEXT NOT NULL,
    device TEXT NOT NULL,
    kind   TEXT NOT NULL,
    PRIMARY KEY (day, device, kind)
);
CREATE TABLE IF NOT EXISTS day (
    day       TEXT PRIMARY KEY,
    visitors  INTEGER NOT NULL DEFAULT 0,
    listeners INTEGER NOT NULL DEFAULT 0
);
"""


class StatsError(Exception):
    """The sums cannot be used, or the log cannot be read."""


@dataclass
class Counted:
    #: lines of the log read by this run
    lines: int = 0
    #: of these, requests for audio of an episode that is online
    audio: int = 0
    #: plays that reached half a minute in this run
    plays: int = 0
    #: lines that are no JSON
    unreadable: int = 0
    problems: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# the file with the sums
# ---------------------------------------------------------------------------


def open_sums(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(str(path), timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript(_SCHEMA)
    found = db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    if found is None:
        db.execute("INSERT INTO meta (key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
        db.execute("INSERT INTO meta (key, value) VALUES ('salt', ?)", (secrets.token_hex(16),))
        db.commit()
    elif found["value"] != str(SCHEMA_VERSION):
        db.close()
        raise StatsError(
            f"{path}: the sums have layout {found['value']}, this program knows {SCHEMA_VERSION}"
        )
    return db


def _get(db: sqlite3.Connection, key: str) -> Optional[str]:
    row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _set(db: sqlite3.Connection, key: str, value: str) -> None:
    db.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


# ---------------------------------------------------------------------------
# reading the log from where the last run stopped
# ---------------------------------------------------------------------------


def _open(path: Path):
    return gzip.open(path, "rb") if path.suffix == ".gz" else open(path, "rb")


def _head(path: Path) -> str:
    """What tells this log file from another: its first line, as a checksum."""
    try:
        with _open(path) as handle:
            first = handle.readline(HEAD_BYTES)
    except (OSError, EOFError):
        return ""
    if not first.endswith(b"\n") and len(first) < HEAD_BYTES:
        return ""  # the first line is still being written
    return hashlib.sha256(first).hexdigest()[:32]


def _lines_from(path: Path, offset: int) -> tuple[list[bytes], int]:
    """The complete lines after ``offset``, and where the last of them ends."""
    lines: list[bytes] = []
    with _open(path) as handle:
        if path.suffix == ".gz":
            left = offset  # a compressed file has no places to jump to
            while left > 0:
                skipped = handle.read(min(left, 1 << 20))
                if not skipped:
                    break
                left -= len(skipped)
        else:
            handle.seek(offset)
        for line in handle:
            if not line.endswith(b"\n"):
                break  # the web server is still writing it
            lines.append(line)
            offset += len(line)
    return lines, offset


def _rolled(path: Path, head: str) -> Optional[Path]:
    """The file the log was before it was rolled over: the one that begins the same."""
    stem = path.name[: -len(path.suffix)] if path.suffix else path.name
    try:
        found = [
            entry
            for entry in path.parent.iterdir()
            if entry.is_file() and entry != path and entry.name.startswith(stem + "-")
        ]
    except OSError:
        return None
    for entry in sorted(found, key=lambda item: item.stat().st_mtime, reverse=True):
        if _head(entry) == head:
            return entry
    return None


def new_lines(path: Path, position: dict) -> tuple[list[bytes], dict]:
    """
    What the log has got since ``position`` (``{"head": ..., "offset": ...}``,
    empty at the first time), and the position after it.
    """
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise StatsError(f"the access log cannot be read: {type(exc).__name__}") from None
    head = _head(path)
    known, offset = str(position.get("head") or ""), int(position.get("offset") or 0)
    lines: list[bytes] = []
    try:
        if known and (head != known or size < offset):
            # another file lies there now: first the rest of the one that was read
            old = _rolled(path, known)
            if old is not None:
                lines, _ = _lines_from(old, offset)
            offset = 0
        elif not known:
            offset = 0
        if head:
            more, offset = _lines_from(path, offset)
            lines += more
        else:
            offset = 0
    except (OSError, EOFError) as exc:
        raise StatsError(f"the access log cannot be read: {type(exc).__name__}") from None
    return lines, {"head": head, "offset": offset}


# ---------------------------------------------------------------------------
# one run
# ---------------------------------------------------------------------------


def _local(ts: float, offset_minutes: int) -> datetime:
    return datetime.fromtimestamp(ts, timezone.utc) + timedelta(minutes=offset_minutes)


def _add_play_time(db, day: str, episode_id: int, plays: int, seconds: float, mobile: int):
    db.execute(
        "INSERT INTO play_day (day, episode_id, plays, seconds, mobile) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (day, episode_id) DO UPDATE SET plays = plays + excluded.plays, "
        "seconds = seconds + excluded.seconds, mobile = mobile + excluded.mobile",
        (day, episode_id, plays, seconds, mobile),
    )


def count(cfg: Config, store: Store, now: datetime) -> Counted:
    """Read what is new in the log and add it to the sums.  Raises StatsError."""
    now = as_utc(now)
    got = Counted()
    files = {row["name"]: row for row in store.published_files()}
    # the clock of the station, as its newest episode has it
    newest = max(files.values(), key=lambda row: row["starts_utc"], default=None)
    station_offset = int(newest["utc_offset"] or 0) if newest is not None else 0

    db = open_sums(cfg.stats_path)
    try:
        salt = _get(db, "salt") or ""
        position = json.loads(_get(db, "position") or "{}")
        if position.get("log") != str(cfg.stats.access_log):
            position = {}  # another log than last time: from its beginning
        lines, position = new_lines(cfg.stats.access_log, position)
        position["log"] = str(cfg.stats.access_log)

        for row in files.values():
            db.execute(
                "INSERT INTO episode (id, show_id, show_name, starts_utc, ends_utc, local_day) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET "
                "show_id = excluded.show_id, show_name = excluded.show_name, "
                "starts_utc = excluded.starts_utc, ends_utc = excluded.ends_utc, "
                "local_day = excluded.local_day",
                (
                    row["episode_id"],
                    row["show_id"],
                    row["show_name"] or "",
                    row["starts_utc"],
                    row["ends_utc"],
                    row["local_day"]
                    or _local(from_iso(row["starts_utc"]).timestamp(), station_offset)
                    .date()
                    .isoformat(),
                ),
            )

        gap = PLAY_GAP.total_seconds()
        for raw in lines:
            got.lines += 1
            try:
                entry = json.loads(raw)
                request = entry["request"]
                ts = float(entry["ts"])
                took = min(max(float(entry.get("duration") or 0.0), 0.0), 86400.0)
                status = int(entry.get("status") or 0)
                size = int(entry.get("size") or 0)
                path = str(request.get("uri") or "").partition("?")[0]
                headers = request.get("headers") or {}
                agent = str((headers.get("User-Agent") or [""])[0])
                client = str(request.get("client_ip") or request.get("remote_ip") or "")
                method = str(request.get("method") or "")
            except (ValueError, KeyError, TypeError, AttributeError, IndexError):
                got.unreadable += 1
                continue
            if method != "GET" or not agent or _BOT.search(agent):
                continue
            device = hashlib.sha256(f"{salt}\n{client}\n{agent}".encode()).hexdigest()[:20]

            if path == PROGRAMME:
                if status in (200, 304):
                    day = _local(ts, station_offset).date().isoformat()
                    db.execute(
                        "INSERT OR IGNORE INTO device_day (day, device, kind) VALUES (?, ?, 'v')",
                        (day, device),
                    )
                continue

            found = files.get(path.rsplit("/", 1)[-1])
            if found is None or status not in (200, 206) or size <= 0:
                continue
            got.audio += 1
            episode_id = found["episode_id"]
            key = hashlib.sha256(f"{device}\n{episode_id}".encode()).hexdigest()[:24]
            # the line was written when the request ended; it began earlier
            began = ts - took
            row = db.execute("SELECT * FROM open_play WHERE key = ?", (key,)).fetchone()
            play = dict(row) if row is not None and began - row["last_ts"] <= gap else None
            if play is None:
                local = _local(began, station_offset)
                play = {
                    "day": local.date().isoformat(),
                    "hour": local.hour,
                    "mobile": 1 if _MOBILE.search(agent) else 0,
                    "bytes": 0,
                    "seconds": 0.0,
                    "counted": 0,
                }
            sent = play["bytes"] + size
            length = float(found["duration"] or 0.0)
            per_byte = length / found["bytes"] if found["bytes"] and length else 0.0
            # never more than the episode is long: jumping back fetches twice
            seconds = min(sent * per_byte, length) if per_byte else 0.0
            counted = play["counted"]
            if not counted and seconds >= MIN_PLAY_SECONDS:
                counted = 1
                got.plays += 1
                _add_play_time(db, play["day"], episode_id, 1, seconds, play["mobile"])
                db.execute(
                    "INSERT INTO hour_day (day, hour, plays) VALUES (?, ?, 1) "
                    "ON CONFLICT (day, hour) DO UPDATE SET plays = plays + 1",
                    (play["day"], play["hour"]),
                )
                db.execute(
                    "INSERT OR IGNORE INTO device_day (day, device, kind) VALUES (?, ?, 'l')",
                    (play["day"], device),
                )
            elif counted:
                _add_play_time(db, play["day"], episode_id, 0, seconds - play["seconds"], 0)
            db.execute(
                "INSERT OR REPLACE INTO open_play (key, episode_id, day, hour, mobile, "
                "last_ts, bytes, seconds, counted) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    key, episode_id, play["day"], play["hour"], play["mobile"],
                    max(ts, play.get("last_ts", ts)), sent, seconds, counted,
                ),
            )

        # plays nobody goes on with
        db.execute("DELETE FROM open_play WHERE last_ts < ?", (now.timestamp() - gap,))
        # a day becomes a number; what led to it goes after the day that follows
        for row in db.execute(
            "SELECT day, SUM(kind = 'v') AS visitors, SUM(kind = 'l') AS listeners "
            "FROM device_day GROUP BY day"
        ).fetchall():
            db.execute(
                "INSERT INTO day (day, visitors, listeners) VALUES (?, ?, ?) "
                "ON CONFLICT (day) DO UPDATE SET visitors = excluded.visitors, "
                "listeners = excluded.listeners",
                (row["day"], row["visitors"], row["listeners"]),
            )
        today = _local(now.timestamp(), station_offset).date()
        db.execute(
            "DELETE FROM device_day WHERE day < ?",
            ((today - timedelta(days=DEVICE_DAYS)).isoformat(),),
        )
        # sums that are older than the station wants to keep
        oldest = (today - timedelta(days=cfg.stats.keep_days)).isoformat()
        for table in ("play_day", "hour_day", "day"):
            db.execute(f"DELETE FROM {table} WHERE day < ?", (oldest,))
        db.execute("DELETE FROM episode WHERE id NOT IN (SELECT episode_id FROM play_day)")
        if _get(db, "since") is None:
            # a log that was there before the counting: from its first day on
            found = db.execute(
                "SELECT MIN(day) FROM (SELECT day FROM play_day UNION ALL SELECT day FROM day)"
            ).fetchone()[0]
            _set(db, "since", min(found or today.isoformat(), today.isoformat()))
        _set(db, "position", json.dumps(position))
        _set(db, "counted_utc", to_iso(now))
        _set(db, "station_offset", str(station_offset))
        db.commit()
    except sqlite3.Error as exc:
        raise StatsError(f"the sums cannot be written: {exc}") from None
    finally:
        db.close()
    if got.unreadable:
        got.problems.append(f"{got.unreadable} line(s) of the access log are no JSON")
    return got


# ---------------------------------------------------------------------------
# the sums, for a report
# ---------------------------------------------------------------------------


def summary(cfg: Config, now: datetime, days: int = 30) -> dict:
    """
    The sums of the last ``days`` days of the station (today included), as
    plain values: for the page of the report and for the file RASTATIME
    fetches.  Empty lists where nothing was counted.
    """
    now = as_utc(now)
    db = open_sums(cfg.stats_path)
    try:
        offset = int(_get(db, "station_offset") or 0)
        today = _local(now.timestamp(), offset).date()
        first = today - timedelta(days=days - 1)
        span = (first.isoformat(), today.isoformat())
        per_day = {
            row["day"]: row
            for row in db.execute(
                "SELECT day, SUM(plays) AS plays, SUM(seconds) AS seconds, SUM(mobile) AS mobile "
                "FROM play_day WHERE day BETWEEN ? AND ? GROUP BY day",
                span,
            )
        }
        devices = {
            row["day"]: row
            for row in db.execute("SELECT * FROM day WHERE day BETWEEN ? AND ?", span)
        }
        day_rows = []
        for step in range(days):
            day = (first + timedelta(days=step)).isoformat()
            plays, people = per_day.get(day), devices.get(day)
            day_rows.append(
                {
                    "day": day,
                    "plays": int(plays["plays"]) if plays else 0,
                    "seconds": round(plays["seconds"]) if plays else 0,
                    "mobile": int(plays["mobile"]) if plays else 0,
                    "listeners": int(people["listeners"]) if people else 0,
                    "visitors": int(people["visitors"]) if people else 0,
                }
            )
        episodes = [
            {
                "day": row["day"],
                "episode_id": row["episode_id"],
                "show_id": row["show_id"],
                "show": row["show_name"],
                "starts": row["starts_utc"],
                "local_day": row["local_day"],
                "plays": int(row["plays"]),
                "seconds": round(row["seconds"]),
            }
            for row in db.execute(
                "SELECT p.day, p.episode_id, p.plays, p.seconds, e.show_id, e.show_name, "
                "e.starts_utc, e.local_day FROM play_day p JOIN episode e ON e.id = p.episode_id "
                "WHERE p.day BETWEEN ? AND ? AND p.plays > 0 ORDER BY p.day, e.starts_utc, e.id",
                span,
            )
        ]
        hours = [0] * 24
        for row in db.execute(
            "SELECT hour, SUM(plays) AS plays FROM hour_day WHERE day BETWEEN ? AND ? "
            "GROUP BY hour",
            span,
        ):
            if 0 <= row["hour"] < 24:
                hours[row["hour"]] = int(row["plays"])
        return {
            "generated": to_iso(now),
            "utc_offset": offset,
            "since": _get(db, "since") or "",
            "counted": _get(db, "counted_utc") or "",
            "first_day": span[0],
            "last_day": span[1],
            "days": day_rows,
            "plays": episodes,
            "hours": hours,
        }
    finally:
        db.close()


def for_studio(sums: dict) -> dict:
    """
    The sums as the studio gets them: numbers and the ids RASTATIME gave,
    no names - it knows its shows.  Days from before the counting began are
    left out: nothing was counted there, which is not the same as nothing.
    """
    since = sums.get("since") or ""
    return {
        "format": STUDIO_FORMAT,
        "version": STUDIO_VERSION,
        "generated": sums["generated"],
        "counted_until": sums.get("counted") or sums["generated"],
        "counted_since": since,
        "first_day": max(sums["first_day"], since),
        "last_day": sums["last_day"],
        "utc_offset": sums["utc_offset"],
        "rules": {
            "play_gap_seconds": int(PLAY_GAP.total_seconds()),
            "play_min_seconds": int(MIN_PLAY_SECONDS),
        },
        "days": [
            {
                "day": day["day"],
                "plays": day["plays"],
                "seconds": day["seconds"],
                "mobile_plays": day["mobile"],
                "listeners": day["listeners"],
                "visitors": day["visitors"],
            }
            for day in sums["days"]
            if day["day"] >= since
        ],
        "episodes": [
            {
                "day": play["day"],
                "episode_id": play["episode_id"],
                "show_id": play["show_id"],
                "starts": play["starts"],
                "plays": play["plays"],
                "seconds": play["seconds"],
            }
            for play in sums["plays"]
        ],
        "hours": list(sums["hours"]),
    }


def write_for_studio(cfg: Config, sums: dict) -> Path:
    """
    Put the sums where the export of the studio may fetch them: complete
    under their name at every moment, as the studio delivers its own files.
    """
    target = cfg.outbox_dir / export.STATS_NAME
    held = target.with_name(target.name + export.PART_SUFFIX)
    try:
        cfg.outbox_dir.mkdir(parents=True, exist_ok=True)
        text = json.dumps(for_studio(sums), ensure_ascii=False, separators=(",", ":"))
        held.write_text(text + "\n", encoding="utf-8", newline="\n")
        os.replace(held, target)
    except OSError as exc:
        # most likely somebody is fetching it right now; the next run writes it
        raise StatsError(
            f"the file for the studio cannot be written: {type(exc).__name__}"
        ) from None
    return target


def remove_for_studio(cfg: Config) -> None:
    """The station no longer hands the sums out: an old file must not stand for them."""
    target = cfg.outbox_dir / export.STATS_NAME
    try:
        target.unlink(missing_ok=True)
        target.with_name(target.name + export.PART_SUFFIX).unlink(missing_ok=True)
        if cfg.outbox_dir.is_dir() and not any(cfg.outbox_dir.iterdir()):
            cfg.outbox_dir.rmdir()
    except OSError as exc:
        raise StatsError(
            f"the file for the studio cannot be removed: {type(exc).__name__}"
        ) from None


def age_in_days(play_day: str, local_day: str) -> int:
    """How many days after its broadcast an episode was played."""
    try:
        return max(0, (date.fromisoformat(play_day) - date.fromisoformat(local_day)).days)
    except ValueError:
        return 0
