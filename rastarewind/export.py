"""
What RASTATIME sends, read and checked: the meta file of an audio part and
the data extract.  The interface is ``docs/RASTAREWIND_EXPORT.md`` (contract
version 1).

Nothing here touches the inbox; ``receiver`` does.  A file that is not what
the contract describes raises ``ContractError`` and is never half used: a
programme with a broken entry is refused as a whole, because the entries it
does not name count as removed.  What is planned for the days ahead is read
with more patience: nothing is cut from a date, so one that is wrong is left
out and the others count.

Times in these files carry the UTC offset of the station.  The offset is
kept: it is the only thing that tells RASTAREWIND the calendar day of the
station, and no time zone database is needed for it.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Optional

from .recordings import PIECE_MINUTES, piece_minutes
from .timeutil import to_iso

SCHEMA_VERSION = 1
EXTRACT_NAME = "rastatime-export.json"
META_SUFFIX = ".meta.json"
PART_SUFFIX = ".part"
#: the folder in the inbox with the pictures of shows and tracks
IMAGES_NAME = "images"
#: a picture is called after its content: SHA-256 and what it is
_PICTURE = re.compile(r"^[0-9a-f]{64}\.(jpg|png|webp)$")
#: the folder in the inbox with what the studio may fetch, and the sums in it
OUTBOX_NAME = "outbox"
STATS_NAME = "stats.json"

#: the longest code or name of a type of show that is taken
KIND_MAX = 64
MAX_META_BYTES = 64 * 1024
MAX_EXTRACT_BYTES = 64 * 1024 * 1024
#: how far ahead of this machine's clock the studio's clock may be
FUTURE_TOLERANCE = timedelta(minutes=10)

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ContractError(Exception):
    """A delivered file is not what the contract describes."""


class UnknownVersion(ContractError):
    """A delivered file states a schema version this program does not know."""


# ---------------------------------------------------------------------------
# values
# ---------------------------------------------------------------------------


def instant(value, what: str) -> datetime:
    """An RFC 3339 time with its UTC offset; the offset stays on the result."""
    if not isinstance(value, str):
        raise ContractError(f"{what}: not a time")
    try:
        moment = datetime.fromisoformat(value.strip())
    except ValueError:
        raise ContractError(f"{what}: not a time") from None
    if moment.tzinfo is None:
        raise ContractError(f"{what}: time without UTC offset")
    return moment


def _whole(value, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ContractError(f"{what}: not a whole number")
    return value


def _text(value) -> Optional[str]:
    return value if isinstance(value, str) else None


def kind_of(value) -> Optional[tuple[str, str]]:
    """
    The type a show has at the studio, as its code and its name - one of
    the two may be missing.  None for anything else: the key is an
    addition, and what it says wrong costs a show its type, not the
    extract.
    """
    if not isinstance(value, dict):
        return None
    code, name = (
        word.strip()[:KIND_MAX] if isinstance(word, str) else ""
        for word in (value.get("code"), value.get("name"))
    )
    if any(ord(letter) < 32 for letter in code + name):
        return None
    return (code, name) if code or name else None


def _load(path: Path, limit: int) -> dict:
    path = Path(path)
    try:
        if path.stat().st_size > limit:
            raise ContractError(f"larger than {limit} bytes")
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ContractError(f"cannot be read ({exc})") from exc
    except ValueError:
        raise ContractError("not JSON") from None
    if not isinstance(data, dict):
        raise ContractError("not a JSON object")
    return data


def _check_version(data: dict) -> None:
    version = data.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise ContractError("schema_version missing")
    if version != SCHEMA_VERSION:
        raise UnknownVersion(f"schema version {version}, this program knows {SCHEMA_VERSION}")


# ---------------------------------------------------------------------------
# meta file
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Meta:
    file: str
    size: int
    sha256: str
    #: the recorder opened the file: the audio begins here
    created: datetime
    #: the recorder closed the file: the audio ends here
    modified: datetime
    #: length of the piece the part belongs to, in minutes: what the meta
    #: file states, an hour when it states nothing (a sender from before
    #: revision g of the contract), None when it states a length this
    #: program does not know
    segment_minutes: Optional[int] = PIECE_MINUTES[0]


def read_meta(path: Path, audio_name: str) -> Meta:
    """
    The meta file of the audio part ``audio_name`` (contract section 6).

    Of the piece only its length is read.  Where the piece begins is told by
    the name of the part and the UTC offset of ``created``: ``segment_start``
    names the earlier pass of the hour the autumn clock change repeats, also
    for a part of the later one.  A length that is none of the contract's
    does not make the file a wrong one - the audio is placed by its file
    times; the piece then tells nothing about what has been delivered.
    """
    data = _load(path, MAX_META_BYTES)
    _check_version(data)
    if data.get("file") != audio_name:
        raise ContractError("names another file")
    size = _whole(data.get("size"), "size")
    if size < 0:
        raise ContractError("size: negative")
    sha256 = data.get("sha256")
    if not isinstance(sha256, str) or not _SHA256.match(sha256):
        raise ContractError("sha256: not 64 lowercase hex digits")
    created = instant(data.get("created"), "created")
    modified = instant(data.get("modified"), "modified")
    if modified < created:
        raise ContractError("modified lies before created")
    return Meta(
        audio_name, size, sha256, created, modified, piece_minutes(data.get("segment_minutes"))
    )


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# data extract
# ---------------------------------------------------------------------------


def picture_name(value) -> Optional[str]:
    """The name of a picture as the contract writes it; None for anything else."""
    return value if isinstance(value, str) and _PICTURE.match(value) else None


@dataclass(frozen=True)
class Extract:
    generated: datetime
    window_start: datetime
    window_end: datetime
    station_name: str
    timezone: str
    #: rows for ``Store.apply_programme``
    shows: tuple[dict, ...]
    episodes: tuple[dict, ...]
    #: every recording that ended before this instant has been delivered;
    #: None when RASTATIME does not say (the key is not part of contract 1)
    delivered_until: Optional[datetime]
    #: ids of shows that came without a name; they and their episodes are
    #: left out
    unnamed_shows: tuple[int, ...] = ()
    #: the picture of the station, and the covers the played tracks have
    station_image: Optional[str] = None
    track_images: tuple[str, ...] = ()
    #: what is planned for the days ahead: the instant up to which the
    #: studio has looked - None when it says nothing about them -, rows
    #: like those of ``episodes``, and how many entries could not be read
    upcoming_end: Optional[datetime] = None
    upcoming: tuple[dict, ...] = ()
    upcoming_left_out: int = 0

    @property
    def day(self) -> date:
        """The calendar day of the station at the moment the extract was made."""
        return self.generated.date()

    @property
    def day_ends(self) -> datetime:
        """
        The midnight that ends ``day``, taken with the offset of ``generated``.
        A clock change lies hours after midnight, so the offset holds - except
        in an extract made on the day of a change before the change, and the
        extract of the next hour corrects that long before midnight.
        """
        midnight = datetime.combine(self.day + timedelta(days=1), time(0), self.generated.tzinfo)
        return midnight.astimezone(UTC)


def _shows(data: dict) -> tuple[tuple[dict, ...], set[int]]:
    """The shows with a name, and the ids of those without one."""
    listed = data.get("shows")
    if not isinstance(listed, list):
        raise ContractError("shows: not a list")
    shows = {}
    unnamed = set()
    for entry in listed:
        if not isinstance(entry, dict):
            raise ContractError("shows: an entry is not an object")
        show_id = _whole(entry.get("id"), "shows.id")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            # the exclusion list goes by name: a show without one is never
            # published.  It is left out with its episodes; the others count.
            unnamed.add(show_id)
            shows.pop(show_id, None)
            continue
        unnamed.discard(show_id)
        shows[show_id] = {
            "id": show_id,
            "name": name,
            "description": _text(entry.get("description")),
            "genre": _text(entry.get("genre")),
            "url": _text(entry.get("url")),
            # the colour of the show in the calendar of the station; the
            # colour of the writing on it (``color``) is not used
            "colour": _text(entry.get("background_color")),
            # the name of its picture in the folder of the pictures, or None
            "image": picture_name(entry.get("image")),
            # the type it has at the studio - its code and its name - or None
            "type": kind_of(entry.get("type")),
        }
    return tuple(shows.values()), unnamed


def _row(episode_id: int, show_id: int, starts: datetime, ends: datetime, entry: dict) -> dict:
    """An episode as the state keeps it."""
    return {
        "id": episode_id,
        "show_id": show_id,
        "starts_utc": to_iso(starts),
        "ends_utc": to_iso(ends),
        "description": _text(entry.get("description")),
        # the calendar day of the station on which the episode began,
        # and how far its clock was ahead of UTC then (minutes)
        "local_day": starts.date().isoformat(),
        "utc_offset": starts.utcoffset() // timedelta(minutes=1),
    }


def _episodes(data: dict, show_ids: set[int], unnamed: set[int]) -> tuple[dict, ...]:
    listed = data.get("episodes")
    if not isinstance(listed, list):
        raise ContractError("episodes: not a list")
    episodes = {}
    for entry in listed:
        if not isinstance(entry, dict):
            raise ContractError("episodes: an entry is not an object")
        episode_id = _whole(entry.get("id"), "episodes.id")
        what = f"episode {episode_id}"
        show_id = _whole(entry.get("show_id"), f"{what}: show_id")
        if show_id in unnamed:
            continue
        if show_id not in show_ids:
            # without its show an episode cannot be held against the
            # exclusion list by name
            raise ContractError(f"{what}: show {show_id} is not among the shows")
        starts = instant(entry.get("starts"), f"{what}: starts")
        ends = instant(entry.get("ends"), f"{what}: ends")
        if episode_id in episodes:
            raise ContractError(f"{what}: listed twice")
        episodes[episode_id] = _row(episode_id, show_id, starts, ends, entry)
    return tuple(episodes.values())


def _upcoming(
    data: dict, show_ids: set[int], unnamed: set[int], begun: set[int], generated: datetime
) -> tuple[Optional[datetime], tuple[dict, ...], int]:
    """
    What is planned for the days ahead
    (``docs/RASTAREWIND_EXPORT_UPCOMING.md``): the instant up to which the
    studio has looked, the episodes that have not begun - the soonest
    first -, and how many entries could not be read.

    Nothing here refuses an extract: the recordings do not wait for the
    dates.  A key that is not what the addition describes counts as
    missing, an entry that is wrong is left out.  ``begun`` are the ids of
    the episodes of the window: an episode is in one list only, and what
    has begun wins.
    """
    said = data.get("upcoming")
    if not isinstance(said, dict) or not isinstance(said.get("episodes"), list):
        return None, (), 0
    try:
        end = instant(said.get("end"), "upcoming.end")
    except ContractError:
        return None, (), 0
    if end <= generated:
        return None, (), 0
    ahead: dict[int, dict] = {}
    left_out = 0
    for entry in said["episodes"]:
        try:
            if not isinstance(entry, dict):
                raise ContractError("not an object")
            episode_id = _whole(entry.get("id"), "id")
            show_id = _whole(entry.get("show_id"), "show_id")
            if show_id in unnamed or episode_id in begun:
                # a show without a name is left out with all it has
                continue
            starts = instant(entry.get("starts"), "starts")
            ends = instant(entry.get("ends"), "ends")
            if show_id not in show_ids or not starts < ends or episode_id in ahead:
                raise ContractError("not a date")
            row = _row(episode_id, show_id, starts, ends, entry)
        except (ContractError, OverflowError, ValueError):
            left_out += 1
            continue
        ahead[episode_id] = row
    rows = sorted(ahead.values(), key=lambda row: (row["starts_utc"], row["id"]))
    return end, tuple(rows), left_out


def read_extract(path: Path, now: datetime) -> Extract:
    """The data extract (contract section 7).  Of ``history`` only the covers are read."""
    data = _load(path, MAX_EXTRACT_BYTES)
    _check_version(data)
    generated = instant(data.get("generated"), "generated")
    if generated > now + FUTURE_TOLERANCE:
        raise ContractError("generated lies in the future - is the clock of the studio right?")
    window = data.get("window")
    if not isinstance(window, dict):
        raise ContractError("window missing")
    window_start = instant(window.get("start"), "window.start")
    window_end = instant(window.get("end"), "window.end")
    if not window_start < window_end <= generated + FUTURE_TOLERANCE:
        raise ContractError("window: start, end and generated are not in this order")
    station = data.get("station")
    if not isinstance(station, dict):
        station = {}
    shows, unnamed = _shows(data)
    episodes = _episodes(data, {show["id"] for show in shows}, unnamed)
    if "history" in data and not isinstance(data["history"], list):
        raise ContractError("history: not a list")
    # of what was played, only the covers are read so far: to keep them
    covers = {
        picture_name(entry.get("image"))
        for entry in data.get("history") or []
        if isinstance(entry, dict)
    }
    delivered_until = None
    if "delivered_until" in data:
        try:
            delivered_until = instant(data["delivered_until"], "delivered_until")
        except ContractError:
            delivered_until = None
        if delivered_until is not None and delivered_until > generated:
            delivered_until = None
    upcoming_end, upcoming, left_out = _upcoming(
        data,
        {show["id"] for show in shows},
        unnamed,
        {episode["id"] for episode in episodes},
        generated,
    )
    return Extract(
        generated=generated,
        window_start=window_start,
        window_end=window_end,
        station_name=_text(station.get("name")) or "",
        timezone=_text(station.get("timezone")) or "",
        shows=shows,
        episodes=episodes,
        delivered_until=delivered_until,
        unnamed_shows=tuple(sorted(unnamed)),
        station_image=picture_name(station.get("image")),
        track_images=tuple(sorted(cover for cover in covers if cover)),
        upcoming_end=upcoming_end,
        upcoming=upcoming,
        upcoming_left_out=left_out,
    )
